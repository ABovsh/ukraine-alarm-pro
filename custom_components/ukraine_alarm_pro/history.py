"""Alert episode journal — observed periods of "any alert on" per region.

An episode is not a declaration: two overlapping alerts form one episode from
the first start to the last clear, which is why `alert_started` (the oldest
*still active* declaration) keeps its own meaning. Times are what the
integration observed; a gap is marked, never filled in.
"""

from __future__ import annotations

import asyncio
import itertools
import logging
import statistics
import uuid
from bisect import bisect_left, bisect_right
from collections.abc import Callable, Iterable
from copy import deepcopy
from datetime import datetime, timedelta
from functools import lru_cache
from itertools import pairwise
from typing import Any, NamedTuple

from homeassistant.util import dt as dt_util

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

HISTORY_STORAGE_VERSION = 1
MAX_HISTORY_DAYS = 90
MAX_HISTORY_EPISODES = 10000  # Per region; trimming also limits claimed coverage.
# Calls kept while the saved journal is unreadable; confirmations coalesce,
# so this covers weeks of alerts in a few MB at most.
MAX_REPLAY_CALLS = 20000
_AIR_RANK = {"none": 0, "unrecognized": 1, "yellow": 2, "red": 3}
_FIELDS = (
    "episode_id",
    "region_id",
    "observed_started_at",
    "declared_started_at",
    "observed_cleared_at",
    "active_types_seen",
    "maximum_air_level",
    "had_gap",
    "source_start_known",
    "start_origin",
)


# A gap this short with no alert edge at or across it hides nothing.
BRIDGEABLE_GAP_SECONDS = 300
# A rolling share is still reported when its gaps stay under this part of the window.
SMALL_GAP_SHARE = 0.01
ROLLING_WINDOWS = (86400, 604800)
# "Usually lasts": closed alerts of the last TYPICAL_DAYS, from TYPICAL_MIN_ALERTS on.
TYPICAL_DAYS = 90
TYPICAL_MIN_ALERTS = 10
# "Likely N more": elapsed times, in seconds, from which the rest is estimated:
# every 5 minutes up to 2 hours, then every 15 up to 12 hours.
REMAINING_STEPS = (*range(0, 7200, 300), *range(7200, 43201, 900))


def _remaining(lengths: list[float]) -> list[dict[str, int]]:
    """The middle half of what was left of alerts that had lasted this long.

    One row per step of elapsed time, while enough alerts lasted longer. The
    card looks up the row itself, so an ongoing alert needs no new request.
    """
    rows = []
    for start, end in itertools.pairwise(REMAINING_STEPS):
        left = [length - start for length in lengths if length > start]
        if len(left) < TYPICAL_MIN_ALERTS:
            break
        low, _, high = statistics.quantiles(left, n=4, method="inclusive")
        rows.append({
            "from": start, "to": end, "p25_seconds": round(low), "p75_seconds": round(high),
        })
    return rows
# The first snapshot after a gap stamps any transition at the gap's end.
_EDGE_TOLERANCE = timedelta(seconds=60)


class _WindowInputs(NamedTuple):
    spans: list[tuple[datetime, datetime]]
    gaps: list[tuple[datetime, datetime]]
    opened: datetime | None


def history_storage_key(entry_id: str) -> str:
    return f"{DOMAIN}.history.{entry_id}"


class HistoryUnreadableError(Exception):
    """The saved journal cannot be read yet; nothing was written."""


def _io_error(err: BaseException) -> bool:
    """An OSError anywhere in the cause chain: the file may read again later."""
    seen: BaseException | None = err
    while seen is not None:
        if isinstance(seen, OSError):
            return True
        seen = seen.__cause__
    return False


def heartbeat_storage_key(entry_id: str) -> str:
    return f"{DOMAIN}.heartbeat.{entry_id}"


@lru_cache(maxsize=32768)
def _parse_text(stamp: str) -> datetime | None:
    try:
        return dt_util.parse_datetime(stamp)
    except (ValueError, OverflowError):
        return None


def _parse(stamp: Any) -> datetime | None:
    # Every stamp this journal writes carries its offset; one without it is
    # damage, and comparing it with an aware time would fail the whole setup.
    # A stamp never changes, so a 90-day journal is parsed once, not per call.
    parsed = _parse_text(stamp) if isinstance(stamp, str) else None
    return parsed if parsed is not None and parsed.tzinfo is not None else None


def _valid(episode: Any) -> bool:
    return (
        isinstance(episode, dict)
        and all(key in episode for key in _FIELDS)
        and isinstance(episode["region_id"], str)
        and _parse(episode["observed_started_at"]) is not None
        and isinstance(episode["active_types_seen"], list)
        and all(isinstance(kind, str) for kind in episode["active_types_seen"])
        and isinstance(episode["maximum_air_level"], str)
        and isinstance(episode["had_gap"], bool)
        and isinstance(episode["source_start_known"], bool)
        and isinstance(episode["start_origin"], str)
        and (
            episode["observed_cleared_at"] is None
            or (
                _parse(episode["observed_cleared_at"]) is not None
                and _parse(episode["observed_cleared_at"])
                >= _parse(episode["observed_started_at"])
            )
        )
    )


class AlertHistory:
    """Builds episodes from alert events and keeps them in a bounded store."""

    def __init__(
        self,
        store: Any,
        *,
        now: Callable[[], datetime] = dt_util.utcnow,
        max_days: int = MAX_HISTORY_DAYS,
        max_episodes: int = MAX_HISTORY_EPISODES,
        heartbeat_store: Any = None,
    ) -> None:
        self._store = store
        # The "last confirmed" stamps move on every snapshot; kept in a small
        # store of their own so a quiet feed never rewrites the whole journal.
        self._beat_store = heartbeat_store
        self._beat_version = 0
        self._beat_saved = 0
        self._now = now
        self._max_age = timedelta(days=max_days)
        self._max_episodes = max_episodes
        self._active: dict[str, dict[str, Any]] = {}
        self._completed: list[dict[str, Any]] = []
        self._created_at: str | None = None
        # Set for journals created with per-region first sight: each region's
        # coverage then starts at its own first data, not at the journal's creation.
        self._live_since_complete = False
        self._version = 0
        self._saved_version = 0
        self._flush_lock = asyncio.Lock()
        self._index: dict[str, list[dict[str, Any]]] = {}
        # Only regions with ordered, non-overlapping closed episodes can
        # be sliced by both start and end. Keep the original order for all reads.
        self._ordered_regions: set[str] = set()
        self._last_prune_day = None
        self._live_since: dict[str, str] = {}
        self._confirmed: dict[str, str] = {}
        self._gaps: dict[str, list[tuple[str, str]]] = {}
        self._open_gaps: dict[str, str] = {}
        self._resync: set[str] = set()
        # The saved journal could not be read (an I/O error, not damage): never
        # overwrite it. This session's calls are recorded meanwhile; once the
        # file reads again it is loaded and they are replayed on top of it.
        self._unreadable = False
        self._replay: list[list[Any]] | None = None
        self._replay_ids: list[str] | None = None
        self._recording: list[Any] | None = None
        self.recovered = False
        self._retained_from: dict[str, str] = {}
        # Official history imported by 0.15.0 and earlier: read, never added to,
        # gone once it leaves the retention window.
        self._official_since: dict[str, str] = {}
        self._official_spans: dict[str, list[tuple[str, str]]] = {}

    @property
    def version(self) -> int:
        return self._version

    def _episodes(self, region_id: str) -> list[dict[str, Any]]:
        return [
            *self._index.get(region_id, []),
            *([self._active[region_id]] if region_id in self._active else []),
        ]

    async def async_load(self) -> None:
        """Read the journal; a damaged or unknown store starts a new one."""
        try:
            stored = await self._store.async_load()
        # A broken journal must never break the entry or the alert map.
        except Exception as err:  # noqa: BLE001
            if _io_error(err):
                _LOGGER.warning(
                    "Alert history unreadable (%s) — keeping the saved file, "
                    "this session's journal stays in memory until it reads again",
                    err,
                )
                self._unreadable = True
                self._replay = []
            else:
                _LOGGER.warning("Alert history unreadable (%s) — starting a new one", err)
            stored = None
        if isinstance(stored, dict):
            active = stored.get("active")
            if isinstance(active, dict):
                self._active = {
                    rid: ep
                    for rid, ep in active.items()
                    if _valid(ep) and ep["region_id"] == rid
                }
            episodes = stored.get("episodes")
            if isinstance(episodes, list):
                self._completed = [
                    ep
                    for ep in episodes
                    if _valid(ep) and _parse(ep["observed_cleared_at"]) is not None
                ]
            if _parse(stored.get("created_at")) is not None:
                self._created_at = stored["created_at"]
            self._live_since_complete = stored.get("live_since_complete") is True
            # Additive schema: v1 episodes stay readable. Old global coverage
            # did not tell imported air history from all threats, so it cannot
            # certify a new percentage sensor's denominator.
            for key, target in (
                ("live_since", self._live_since),
                ("confirmed", self._confirmed),
                ("retained_from", self._retained_from),
                ("official_since", self._official_since),
                ("open_gaps", self._open_gaps),
            ):
                raw = stored.get(key)
                if isinstance(raw, dict):
                    target.update(
                        {
                            str(rid): stamp
                            for rid, stamp in raw.items()
                            if _parse(stamp) is not None
                        }
                    )
            for key, target in (
                ("gaps", self._gaps),
                ("official_spans", self._official_spans),
            ):
                raw = stored.get(key)
                if isinstance(raw, dict):
                    for rid, spans in raw.items():
                        if isinstance(spans, list):
                            target[str(rid)] = [
                                (lo, hi)
                                for item in spans
                                if isinstance(item, (list, tuple)) and len(item) == 2
                                for lo, hi in [item]
                                if _parse(lo) is not None
                                and _parse(hi) is not None
                                and _parse(hi) > _parse(lo)
                            ]
            self._resync = set(self._confirmed)
        elif stored is not None:
            _LOGGER.warning("Alert history has an unknown format — starting a new one")
        if self._created_at is None:
            # History before this moment is unknown, not empty.
            self._created_at = self._now().isoformat()
            self._live_since_complete = True
            self._version += 1
        await self._async_load_heartbeat()
        self._index = {}
        self._ordered_regions.clear()
        for ep in self._completed:
            self._index.setdefault(ep["region_id"], []).append(ep)
        self._prune()

    async def _async_load_heartbeat(self) -> None:
        """Take each newer stamp; a damaged heartbeat only loses freshness."""
        if self._beat_store is None:
            return
        try:
            stored = await self._beat_store.async_load()
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Journal heartbeat unreadable: %s", err)
            return
        raw = stored.get("confirmed") if isinstance(stored, dict) else None
        if not isinstance(raw, dict):
            return
        for rid, stamp in raw.items():
            newer = _parse(stamp)
            if not isinstance(rid, str) or newer is None:
                continue
            if rid in self._confirmed and newer > _parse(self._confirmed[rid]):
                self._confirmed[rid] = stamp

    def confirm(self, region_ids: Iterable[str], at: datetime) -> None:
        """Confirm continuity, including unchanged/quiet snapshots.

        A restart or a stale feed leaves an explicit hole from its last real
        confirmation to recovery. Imported air-only history never closes that hole
        for the all-threat binary-sensor definition.
        """
        at = at.astimezone(dt_util.UTC)
        if self._replay is not None:
            self._record_confirm(tuple(region_ids), at)
        stamp = at.isoformat()
        changed = self._beat_store is None
        for rid in region_ids:
            previous = _parse(self._confirmed.get(rid))
            if rid in self._resync and previous is not None:
                self._open_gaps.setdefault(rid, previous.isoformat())
                self._resync.discard(rid)
            opened = _parse(self._open_gaps.pop(rid, None))
            if opened is not None and at > opened:
                self._gaps.setdefault(rid, []).append((opened.isoformat(), stamp))
            if previous is not None and at < previous:
                self._gaps.setdefault(rid, []).append((stamp, previous.isoformat()))
            # Only a moved stamp is heartbeat-only; anything else is content.
            changed |= opened is not None or previous is None or at < previous
            self._live_since.setdefault(rid, stamp)
            self._confirmed[rid] = stamp
        self._beat_version += 1
        if changed:
            self._version += 1

    def mark_gap(self, region_ids: Iterable[str]) -> None:
        """Keep gaps even when the last known state was quiet."""
        region_ids = tuple(region_ids)
        if self._replay is not None:
            self._record(["mark_gap", region_ids])
        for rid in region_ids:
            if rid in self._confirmed and rid not in self._open_gaps:
                self._open_gaps[rid] = self._confirmed[rid]
                self._version += 1

    def handle_event(self, event_type: str, payload: dict[str, Any]) -> None:
        entry = ["event", event_type, dict(payload), None]
        if self._replay is not None:
            self._record(entry)
        if self._replay is None:
            self._handle_event(event_type, payload)
            return
        # Calls made while handling the event are replayed by the event itself.
        replay, self._replay, self._recording = self._replay, None, entry
        try:
            self._handle_event(event_type, payload)
        finally:
            self._replay, self._recording = replay, None

    def _handle_event(self, event_type: str, payload: dict[str, Any]) -> None:
        region_id = payload["region_id"]
        current = payload["current"]
        at = payload["observed_at"]
        origin = payload["origin"]
        if event_type == "data_stale":
            self.mark_gap([region_id])
        else:
            self.confirm([region_id], _parse(at))
        episode = self._active.get(region_id)
        # What the journal keeps of an ongoing episode; a new reason or coverage
        # alone is not part of it and must not rewrite the whole file.
        kept = None if episode is None else (
            episode["observed_started_at"], episode["had_gap"],
            len(episode["active_types_seen"]), episode["maximum_air_level"],
        )
        if episode is not None and _parse(at) < _parse(episode["observed_started_at"]):
            # UTC can move backwards while an episode is open. Its old start
            # belongs to an uncertain clock: retain the episode without a
            # negative interval that the next restore would discard.
            episode["observed_started_at"] = at
            episode["had_gap"] = True
            episode["source_start_known"] = False
        if current["active"]:
            if episode is None:
                episode = self._active[region_id] = {
                    "episode_id": self._new_episode_id(),
                    "region_id": region_id,
                    "observed_started_at": at,
                    "declared_started_at": current.get("declared_started_at"),
                    "observed_cleared_at": None,
                    "active_types_seen": [],
                    "maximum_air_level": "none",
                    # Only a live clear→active transition shows when it began.
                    "had_gap": event_type != "started",
                    "source_start_known": event_type == "started",
                    "start_origin": origin,
                }
            elif origin != "live" or event_type == "data_stale":
                episode["had_gap"] = True
            for threat in current["threat_types"]:
                if threat not in episode["active_types_seen"]:
                    episode["active_types_seen"].append(threat)
            level = current.get("air_level", "none")
            if _AIR_RANK.get(level, 0) > _AIR_RANK.get(episode["maximum_air_level"], 0):
                episode["maximum_air_level"] = level
            if kept == (
                episode["observed_started_at"], episode["had_gap"],
                len(episode["active_types_seen"]), episode["maximum_air_level"],
            ):
                self._prune(region_id)
                return
        elif episode is not None:
            # After a gap the end was detected now; the exact moment is unknown.
            if origin != "live":
                episode["had_gap"] = True
            episode["observed_cleared_at"] = at
            finished = self._active.pop(region_id)
            self._completed.append(finished)
            episodes = self._index.setdefault(region_id, [])
            if not episodes:
                self._ordered_regions.add(region_id)
            elif _parse(episodes[-1]["observed_cleared_at"]) > _parse(finished["observed_started_at"]):
                self._ordered_regions.discard(region_id)
            episodes.append(finished)
        else:
            return
        self._version += 1
        self._prune(region_id)

    async def async_flush(self, _now: datetime | None = None) -> None:
        """Write pending changes; marked saved only after the write succeeded.

        Called on a fixed interval and at unload, never as a trailing debounce
        that a steady stream of events could postpone forever.
        """
        async with self._flush_lock:
            if self._unreadable:
                try:
                    await self._store.async_load()
                except Exception as err:
                    raise HistoryUnreadableError(f"saved journal still unreadable: {err}") from err
                await self._async_recover()
            # Daily retention; a feed with no news still has to trim old episodes.
            self._prune()
            if self._version == self._saved_version:
                if self._beat_store is not None and self._beat_version != self._beat_saved:
                    beat = self._beat_version
                    await self._beat_store.async_save({"confirmed": dict(self._confirmed)})
                    self._beat_saved = beat
                return
            version = self._version
            beat = self._beat_version
            await self._store.async_save(
                deepcopy(
                    {
                        "schema_version": 2,
                        "created_at": self._created_at,
                        "active": self._active,
                        "episodes": self._completed,
                        "live_since": self._live_since,
                        "confirmed": self._confirmed,
                        "gaps": self._gaps,
                        "open_gaps": self._open_gaps,
                        "retained_from": self._retained_from,
                        "official_since": self._official_since,
                        "official_spans": self._official_spans,
                        "live_since_complete": self._live_since_complete,
                    }
                )
            )
            self._saved_version = version
            # The journal carries the same stamps.
            self._beat_saved = beat

    def _record(self, entry: list[Any]) -> None:
        """Keep a call for replay while the saved journal is unreadable."""
        if self._replay is None:
            return
        if len(self._replay) >= MAX_REPLAY_CALLS:
            _LOGGER.warning(
                "Alert history unreadable for too long — this session's alerts "
                "will not be added to it when it reads again"
            )
            self._replay = None
            return
        self._replay.append(entry)

    def _new_episode_id(self) -> str:
        """A new id; a replayed episode keeps the one it was given first."""
        if self._replay_ids is not None:
            return self._replay_ids.pop(0) if self._replay_ids else uuid.uuid4().hex[:12]
        episode_id = uuid.uuid4().hex[:12]
        if self._recording is not None:
            self._recording[3] = episode_id
        return episode_id

    def _record_confirm(self, region_ids: tuple[str, ...], at: datetime) -> None:
        # A run of confirmations only moves the stamp: keep its first and last.
        last = self._replay[-1] if self._replay else None
        if last and last[0] == "confirm" and last[1] == region_ids and at >= last[3]:
            last[3] = at
        else:
            self._record(["confirm", region_ids, at, at])

    async def _async_recover(self) -> None:
        """Load the journal that reads again, then replay this session onto it.

        The result is what an uninterrupted journal would hold after a restart
        at this session's start: the time between its last confirmation and
        this session's first data is a gap, as after any restart.
        """
        fresh = AlertHistory(
            self._store,
            now=self._now,
            max_days=self._max_age.days,
            max_episodes=self._max_episodes,
            heartbeat_store=self._beat_store,
        )
        await fresh.async_load()
        if fresh._unreadable:
            raise HistoryUnreadableError("saved journal still unreadable")
        replay = self._replay or []
        for entry in replay:
            if entry[0] == "confirm":
                fresh.confirm(entry[1], entry[2])
                if entry[3] != entry[2]:
                    fresh.confirm(entry[1], entry[3])
            elif entry[0] == "mark_gap":
                fresh.mark_gap(entry[1])
            else:
                fresh._replay_ids = [entry[3]] if entry[3] else []
                fresh.handle_event(entry[1], entry[2])
                fresh._replay_ids = None
        state = dict(fresh.__dict__)
        state.pop("_flush_lock")
        version = max(self._version, fresh._version) + 1
        self.__dict__.update(state)
        self._version = version
        self._saved_version = 0
        self.recovered = True
        _LOGGER.warning(
            "The saved alert history is readable again — %d calls of this session added to it",
            len(replay),
        )

    def _prune(self, region_id: str | None = None) -> None:
        now = self._now()
        daily = self._last_prune_day != now.date()
        self._last_prune_day = now.date()
        cutoff = now - self._max_age
        changed = False
        for rid in list(self._index) if daily or region_id is None else [region_id]:
            previous = self._index.get(rid, [])
            if not daily and len(previous) <= self._max_episodes:
                continue
            episodes = (
                [ep for ep in previous if _parse(ep["observed_cleared_at"]) >= cutoff]
                if daily
                else list(previous)
            )
            episodes.sort(key=lambda ep: _parse(ep["observed_started_at"]))
            dropped = episodes[: -self._max_episodes]
            if dropped:
                self._retained_from[rid] = max(
                    _parse(self._retained_from.get(rid)) or cutoff,
                    max(_parse(ep["observed_cleared_at"]) for ep in dropped),
                ).isoformat()
            kept = episodes[-self._max_episodes :]
            self._index[rid] = kept
            if all(
                _parse(earlier["observed_cleared_at"]) <= _parse(later["observed_started_at"])
                for earlier, later in pairwise(kept)
            ):
                self._ordered_regions.add(rid)
            else:
                self._ordered_regions.discard(rid)
            changed |= len(kept) != len(previous)
        if daily:
            for target in (self._gaps, self._official_spans):
                for rid, spans in target.items():
                    remaining = [(lo, hi) for lo, hi in spans if _parse(hi) >= cutoff]
                    if len(remaining) > self._max_episodes:
                        self._retained_from[rid] = max(
                            _parse(self._retained_from.get(rid)) or cutoff,
                            max(_parse(hi) for _lo, hi in remaining[: -self._max_episodes]),
                        ).isoformat()
                        remaining = remaining[-self._max_episodes :]
                    changed |= len(remaining) != len(spans)
                    target[rid] = remaining
        if changed:
            self._version += 1
            self._completed = [
                ep for episodes in self._index.values() for ep in episodes
            ]

    def last_cleared(self, region_id: str) -> datetime | None:
        """When the latest finished alert in the region ended, journal or official."""
        ends = [_parse(ep["observed_cleared_at"]) for ep in self._episodes(region_id)]
        ends.extend(_parse(end) for _start, end in self._official_spans.get(region_id, []))
        now = self._now()
        return max((end for end in ends if end is not None and end <= now), default=None)

    def history(self, region_id: str, limit: int) -> list[dict[str, Any]]:
        """Newest first, the ongoing episode included."""
        episodes = self._episodes(region_id)
        episodes.sort(key=lambda ep: _parse(ep["observed_started_at"]), reverse=True)
        return [self._render(ep) for ep in episodes[:limit]]

    @staticmethod
    def _render(episode: dict[str, Any]) -> dict[str, Any]:
        started = _parse(episode["observed_started_at"])
        cleared = _parse(episode["observed_cleared_at"])
        return {
            **{key: episode[key] for key in _FIELDS},
            "active_types_seen": list(episode["active_types_seen"]),
            # Observed-to-observed; not an official duration.
            "observed_duration_seconds": (
                round((cleared - started).total_seconds()) if cleared else None
            ),
        }

    def summary(self, region_id: str, days: int) -> dict[str, Any]:
        """Episodes overlapping the last `days` local calendar days."""
        now = self._now()
        today = dt_util.as_local(now).date()
        # Per-day bounds from local midnights, so a DST day stays 23 or 25 h.
        bounds = [
            dt_util.start_of_local_day(today - timedelta(days=offset))
            for offset in range(days - 1, -1, -1)
        ]
        bounds.append(now)
        period_start = bounds[0]
        episodes = self._episodes(region_id)
        daily = [
            {
                "date": start.date().isoformat(),
                "count": 0,
                "observed_duration_seconds": 0.0,
            }
            for start in bounds[:-1]
        ]
        count = 0
        duration = 0.0
        longest = 0.0
        has_gaps = False
        for ep in episodes:
            start = _parse(ep["observed_started_at"])
            ongoing = ep["observed_cleared_at"] is None
            end = min(_parse(ep["observed_cleared_at"]) or now, now)
            if not self._overlaps(start, end, period_start, now, ongoing):
                continue
            overlap = max((end - max(start, period_start)).total_seconds(), 0)
            count += 1
            duration += overlap
            longest = max(longest, overlap)
            has_gaps = has_gaps or ep["had_gap"]
            for bucket, day_start, day_end in zip(
                daily, bounds, bounds[1:], strict=False
            ):
                if self._overlaps(start, end, day_start, day_end, ongoing):
                    bucket["count"] += 1
                    bucket["observed_duration_seconds"] += max(
                        min(end, day_end).timestamp()
                        - max(start, day_start).timestamp(),
                        0,
                    )
        for bucket in daily:
            bucket["observed_duration_seconds"] = round(
                bucket["observed_duration_seconds"]
            )
        has_gaps |= any(
            start < now and end > period_start
            for start, end in self._unbridged_gaps(region_id)
        )
        has_gaps |= region_id in self._open_gaps or region_id in self._resync
        return {
            "region_id": region_id,
            "days": days,
            "period_start": period_start.isoformat(),
            "count": count,
            "observed_duration_seconds": round(duration),
            "longest_duration_seconds": round(longest),
            "has_gaps": has_gaps,
            "daily": daily,
            # Before this the journal did not exist: incomplete, not zero.
            "coverage_start": self._official_since.get(region_id) or self._journal_start(region_id),
            "rolling": self.rolling(region_id, 86400 if days == 1 else 604800),
            "typical": self.typical(region_id, now=now),
        }

    def typical(self, region_id: str, *, now: datetime | None = None) -> dict[str, Any] | None:
        """Median and upper quartile of the closed alerts of the last 90 days.

        Built from the same union of journal and official intervals as the
        shares. An alert still running, or cut by the window's start, is left
        out: its length is not known yet.
        """
        now = (now or self._now()).astimezone(dt_util.UTC)
        lo = now - timedelta(days=TYPICAL_DAYS)
        window = self._window(region_id, lo, now, now=now, render=False)
        lengths = sorted(
            (end - start).total_seconds()
            for start, end in window["spans"]
            if start > lo and end < now
        )
        if len(lengths) < TYPICAL_MIN_ALERTS:
            return None
        floor = _parse(self._official_since.get(region_id) or self._journal_start(region_id))
        covered = (now - max(lo, floor or lo)).total_seconds()
        return {
            "count": len(lengths),
            "median_seconds": round(statistics.median(lengths)),
            "p75_seconds": round(
                statistics.quantiles(lengths, n=4, method="inclusive")[2]
            ),
            "days": max(1, round(covered / 86400)),
            "remaining": _remaining(lengths),
        }

    def rolling(
        self, region_id: str, window_seconds: int, *, now: datetime | None = None
    ) -> dict[str, Any]:
        """Fixed UTC-second window, union of intervals, honest quality metadata."""
        now = (now or self._now()).astimezone(dt_util.UTC)
        lo = now - timedelta(seconds=window_seconds)
        episodes = self._rolling_episodes(region_id, lo, now)
        shared = self._window_inputs(region_id, now, episodes)
        return self._rolling(region_id, window_seconds, now, episodes, shared)

    def rolling_pair(
        self, region_id: str, *, now: datetime
    ) -> dict[int, dict[str, Any]]:
        """Prepare the 24-hour and seven-day inputs at one instant."""
        now = now.astimezone(dt_util.UTC)
        episodes = self._rolling_episodes(
            region_id, now - timedelta(seconds=ROLLING_WINDOWS[-1]), now
        )
        shared = self._window_inputs(region_id, now, episodes)
        return {
            seconds: self._rolling(region_id, seconds, now, episodes, shared)
            for seconds in ROLLING_WINDOWS
        }

    def _rolling(
        self, region_id: str, window_seconds: int, now: datetime,
        episodes: list[dict[str, Any]], shared: _WindowInputs,
    ) -> dict[str, Any]:
        window = self._window(
            region_id, now - timedelta(seconds=window_seconds), now, now=now,
            shared=shared, episodes=episodes,
        )
        complete = window["coverage_complete"]
        gap = window["gap_seconds"]
        # A gap under 1 % of the window (a restart) cannot move the share by
        # more than that: report it over the covered time, quality stays "gaps".
        small_gap = window["only_gaps"] and gap < SMALL_GAP_SHARE * window_seconds
        percentage = window["percentage"] if complete or small_gap else None
        return {
            "region_id": region_id,
            "window_seconds": window_seconds,
            "percentage": percentage,
            "covered_percentage": window["percentage"],
            "coverage_complete": complete,
            "quality": window["quality"],
            # False when "gaps" also hides a shorter journal or a truncation.
            "only_gaps": window["only_gaps"],
            "threat_scope": "any_alert",
            "gap_seconds": window["gap_seconds"],
            "count": window["count"],
            "observed_duration_seconds": window["observed_duration_seconds"],
            "longest_duration_seconds": window["longest_duration_seconds"],
            "intervals": window["intervals"],
        }

    def calendar(self, region_id: str, *, now: datetime | None = None) -> dict[str, Any]:
        """Today and the current month in the local zone, cut at midnight.

        An alert across a boundary counts once in each period, with only its
        own part of the duration.
        """
        now = (now or self._now()).astimezone(dt_util.UTC)
        today = dt_util.as_local(now).date()
        day_start = dt_util.start_of_local_day(today)
        month_start = dt_util.start_of_local_day(today.replace(day=1))
        shared = self._window_inputs(region_id, now)
        month = self._window(region_id, month_start, now, now=now, render=False, shared=shared)
        bounds = [
            dt_util.start_of_local_day(month_start.date() + timedelta(days=offset))
            for offset in range((today - month_start.date()).days + 1)
        ]
        daily = [
            {"date": start.date().isoformat(), "count": 0, "observed_duration_seconds": 0}
            for start in bounds
        ]
        bounds.append(now)
        for start, end in month["spans"]:
            first = max(bisect_right(bounds, start) - 1, 0)
            for index in range(first, len(daily)):
                lo, hi = bounds[index], bounds[index + 1]
                if lo >= end:
                    break
                daily[index]["count"] += 1
                daily[index]["observed_duration_seconds"] += (
                    min(end, hi).timestamp() - max(start, lo).timestamp()
                )
        coverage_start = self._coverage_floor(region_id)
        retained = _parse(self._retained_from.get(region_id))
        confirmed = _parse(self._confirmed.get(region_id))
        gaps = shared.gaps
        for bucket, lo, hi in zip(daily, bounds, bounds[1:], strict=False):
            bucket["observed_duration_seconds"] = round(bucket["observed_duration_seconds"])
            if coverage_start is None or (lo < hi <= coverage_start):
                bucket["quality"] = "before_start"
            elif (
                lo < coverage_start
                or (retained is not None and lo < retained)
                or (confirmed is not None and confirmed > now and hi == now)
                or any(start < hi and end > lo for start, end in gaps)
            ):
                bucket["quality"] = "gaps"
            else:
                bucket["quality"] = "complete"
        return {
            "today": self._period(self._window(region_id, day_start, now, now=now, render=False, shared=shared), day_start, now),
            "month": {**self._period(month, month_start, now), "daily": daily},
        }

    @staticmethod
    def _period(window: dict[str, Any], start: datetime, end: datetime) -> dict[str, Any]:
        count = window["count"]
        duration = window["observed_duration_seconds"]
        return {
            "start": dt_util.as_local(start).isoformat(),
            "end": dt_util.as_local(end).isoformat(),
            "count": count,
            "observed_duration_seconds": duration,
            "longest_duration_seconds": window["longest_duration_seconds"],
            "average_duration_seconds": round(duration / count) if count else None,
            # Share of the time the journal covers, so a gap or a late start
            # does not read as quiet time; None when nothing is covered.
            "percentage": window["percentage"],
            "quality": window["quality"],
            "only_gaps": window["only_gaps"],
            "coverage_complete": window["coverage_complete"],
            "gap_seconds": window["gap_seconds"],
        }

    def _journal_start(self, region_id: str) -> str | None:
        """The journal's start, or a region's first sight if it was added later.

        With no official import, a region added through Configure has no record
        before it was first seen. Regions first seen with the earliest ones keep
        the journal's start, which predates per-region tracking.
        """
        own = _parse(self._live_since.get(region_id))
        if own is None and not (self._index.get(region_id) or region_id in self._active):
            return None
        if own is not None and self._live_since_complete:
            return self._live_since[region_id]
        first = min(filter(None, map(_parse, self._live_since.values())), default=None)
        if own is not None and first is not None and own > first:
            return self._live_since[region_id]
        return self._created_at

    def _coverage_floor(self, region_id: str) -> datetime | None:
        """First known coverage, including a journal from before per-region tracking."""
        return min(
            filter(None, (
                _parse(self._live_since.get(region_id)),
                _parse(self._official_since.get(region_id)),
                _parse(self._journal_start(region_id)),
            )),
            default=None,
        )

    def _rolling_episodes(
        self, region_id: str, lo: datetime, hi: datetime
    ) -> list[dict[str, Any]]:
        closed = self._index.get(region_id, [])
        if region_id in self._ordered_regions:
            # End rather than start determines the lower bound, including any
            # episode already underway when the window starts.
            first = bisect_right(closed, lo, key=lambda ep: _parse(ep["observed_cleared_at"]))
            stop = bisect_left(closed, hi, lo=first, key=lambda ep: _parse(ep["observed_started_at"]))
            selected = closed[first:stop]
        else:
            selected = [
                ep for ep in closed
                if _parse(ep["observed_started_at"]) < hi
                and _parse(ep["observed_cleared_at"]) > lo
            ]
        active = self._active.get(region_id)
        if active is not None and _parse(active["observed_started_at"]) < hi:
            selected.append(active)
        return selected

    def _spans(
        self, region_id: str, now: datetime, episodes: list[dict[str, Any]] | None = None
    ) -> list[tuple[datetime, datetime]]:
        """Journal episodes and official intervals; an open episode runs until `now`."""
        spans = [
            (_parse(ep["observed_started_at"]), _parse(ep["observed_cleared_at"]) or now)
            for ep in (self._episodes(region_id) if episodes is None else episodes)
        ]
        spans.extend(
            (_parse(a), _parse(b)) for a, b in self._official_spans.get(region_id, [])
        )
        return spans

    def _window_inputs(
        self, region_id: str, now: datetime, episodes: list[dict[str, Any]] | None = None
    ) -> _WindowInputs:
        spans = self._spans(region_id, now, episodes)
        gaps = self._unbridged_gaps(region_id)
        opened = _parse(self._open_gaps.get(region_id))
        if opened is not None:
            gaps.append((opened, now))
        elif region_id in self._resync:
            # Restored, no data yet: the time since the last confirmation is unseen.
            confirmed = _parse(self._confirmed.get(region_id))
            if confirmed is not None and confirmed < now:
                gaps.append((confirmed, now))
        return _WindowInputs(spans, gaps, opened)

    def _window(
        self,
        region_id: str,
        lo: datetime,
        hi: datetime,
        *,
        now: datetime,
        render: bool = True,
        shared: _WindowInputs | None = None,
        episodes: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Union of intervals within [lo, hi]; an open alert runs until `now`."""
        lo = lo.astimezone(dt_util.UTC)
        hi = hi.astimezone(dt_util.UTC)
        now = now.astimezone(dt_util.UTC)
        spans, gaps, opened = shared or self._window_inputs(region_id, now, episodes)
        intervals = _union(
            [
                (max(start, lo), min(end, hi))
                for start, end in spans
                if start < hi and end > lo
            ]
        )
        duration = sum((end - start).total_seconds() for start, end in intervals)
        holes = _union(
            [
                (max(start, lo), min(end, hi))
                for start, end in gaps
                if start < hi and end > lo
            ]
        )
        gap_seconds = sum((end - start).total_seconds() for start, end in holes)
        since = _parse(self._live_since.get(region_id))
        retained = _parse(self._retained_from.get(region_id))
        confirmed = _parse(self._confirmed.get(region_id))
        quality = "complete"
        if since is None or since > lo:
            quality = "incomplete"
        if retained is not None and retained > lo:
            quality = "truncated"
        # "gaps" outranks the two above in `quality`; remember it was the only doubt.
        only_gaps = bool(holes) and quality == "complete"
        if holes:
            quality = "gaps"
        if opened is not None or region_id in self._resync:
            quality = "stale"
        if confirmed is not None and confirmed > now:
            quality = "clock_jump"
        if any(start <= now < end for start, end in gaps):
            quality = "clock_jump" if opened is None else "stale"
        rendered = [
            {
                "start": start.isoformat(),
                "end": end.isoformat(),
                "maximum_air_level": "none",
                "had_gap": False,
                "ongoing": False,
            }
            for start, end in intervals
        ] if render else []
        starts = [start for start, _end in intervals]
        if render:
            episodes = self._episodes(region_id) if episodes is None else episodes
        for ep in episodes if render else ():
            start = max(_parse(ep["observed_started_at"]), lo)
            end = min(_parse(ep["observed_cleared_at"]) or now, hi)
            if start >= end or not starts:
                continue
            index = max(0, bisect_right(starts, start) - 1)
            row = rendered[index]
            if _AIR_RANK.get(ep["maximum_air_level"], 0) > _AIR_RANK.get(
                row["maximum_air_level"], 0
            ):
                row["maximum_air_level"] = ep["maximum_air_level"]
            row["had_gap"] |= ep["had_gap"]
            row["ongoing"] |= ep["observed_cleared_at"] is None
        floor = self._coverage_floor(region_id)
        return {
            "spans": intervals,
            "percentage": _covered_share(intervals, holes, max(lo, floor) if floor else hi, hi),
            "coverage_complete": quality == "complete",
            "quality": quality,
            "only_gaps": only_gaps and quality == "gaps",
            "gap_seconds": round(gap_seconds),
            "count": len(intervals),
            "observed_duration_seconds": round(duration),
            "longest_duration_seconds": round(
                max(
                    ((end - start).total_seconds() for start, end in intervals),
                    default=0,
                )
            ),
            "intervals": rendered,
        }

    def _unbridged_gaps(self, region_id: str) -> list[tuple[datetime, datetime]]:
        """Closed gaps that may hide an alert transition.

        A restart leaves a gap of seconds. When it is short and no alert
        started or ended at or across it, the state on both sides was the
        same and nothing is missing; counting it as unknown hid the 24 h
        share for a day and the 7 d share for a week after every restart.
        """
        closed = self._gaps.get(region_id)
        if not closed:
            return []
        edges = []
        for ep in self._episodes(region_id):
            edges.append(_parse(ep["observed_started_at"]))
            edges.append(_parse(ep["observed_cleared_at"]))
        for start, end in self._official_spans.get(region_id, []):
            edges.extend((_parse(start), _parse(end)))
        edges = sorted(edge for edge in edges if edge is not None)
        result = []
        for start, end in ((_parse(a), _parse(b)) for a, b in closed):
            if (end - start).total_seconds() <= BRIDGEABLE_GAP_SECONDS:
                # An edge at the gap's start is the last confirmed state itself.
                next_edge = bisect_right(edges, start)
                if next_edge == len(edges) or edges[next_edge] - end > _EDGE_TOLERANCE:
                    continue
            result.append((start, end))
        return result

    @staticmethod
    def _overlaps(
        start: datetime, end: datetime, lo: datetime, hi: datetime, ongoing: bool
    ) -> bool:
        if start > hi or (start == hi and not ongoing):
            return False
        # An ongoing episode that began this very moment still counts.
        return end > lo or (ongoing and end >= lo)


def _covered_share(
    alerts: list[tuple[datetime, datetime]],
    gaps: list[tuple[datetime, datetime]],
    start: datetime,
    end: datetime,
) -> float | None:
    """Alert share over known time. Both sets are already clipped to the window."""
    def seconds_since_start(spans: list[tuple[datetime, datetime]]) -> float:
        return sum((hi - max(lo, start)).total_seconds() for lo, hi in spans if hi > start)

    missing = seconds_since_start(gaps)
    covered = (end - start).total_seconds() - missing
    if covered <= 0:
        return None
    # The union counts a gap inside an episode once. Subtracting all gaps
    # leaves exactly the alert time that was actually covered.
    active = seconds_since_start(_union(alerts + gaps) if gaps else alerts) - missing
    # Two sums of the same seconds can differ in their last digit: never below zero.
    return round(100 * max(active, 0.0) / covered, 1)


def _union(spans: list[tuple[datetime, datetime]]) -> list[tuple[datetime, datetime]]:
    result: list[tuple[datetime, datetime]] = []
    for start, end in sorted(
        (a, b) for a, b in spans if a is not None and b is not None and b > a
    ):
        if result and start <= result[-1][1]:
            result[-1] = (result[-1][0], max(end, result[-1][1]))
        else:
            result.append((start, end))
    return result
