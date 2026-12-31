"""What must hold at every moment of a life.

The truth is the alert service's own (``feed.py``). Home Assistant may be late,
by no more than the limits below; it may never show a map that did not exist,
or go back to an older one.
"""

from __future__ import annotations

import asyncio
import importlib
import json
from collections import Counter
from datetime import datetime
from functools import partial
from itertools import pairwise
from typing import Any
from zoneinfo import ZoneInfo

from homeassistant.helpers import entity_registry

from .feed import THREATS, TREE, Feed, covered, picture
from .world import World

KYIV = ZoneInfo("Europe/Kyiv")
# Seconds in which a change must show: pushed over a healthy stream; after any
# trouble has ended; through the volunteer proxy alone, whose maps carry no
# number; and over an open connection that went silent, which only a cross-check
# after 12 minutes of silence can notice.
PUSHED, RECOVERED, PROXY, SILENT = 3.0, 150.0, 420.0, 960.0
# A server that answered with errors is asked every five minutes at most.
SPARED = 420.0
STALE = 900.0
# A map numbered lower than one just read waits a minute, and for the poll after it.
HELD_BACK = 90.0
# So long after a numbered map a copy from the proxy, which has no number, is held back.
UNNUMBERED = 120.0
# The proxy is asked every minute and its copy may be two minutes old.
BEHIND = 210.0
# Staleness is looked at once a minute.
TICK = 75.0
# Files are written every five minutes; a crash loses the rest.
SAVED = 330.0
RESTORABLE = 6 * 3600.0
DAY = 86400.0
COLOURS = {"none": 0, "unrecognized": 1, "yellow": 2, "red": 3}
MAP_RANKS = {"none": 0, "alert": 1, "yellow": 2, "red": 3}
# The same kind of failure is told this many times in one life.
REPEATS = 3


def wall(text: Any) -> float | None:
    """A time as Home Assistant or the integration writes it."""
    try:
        return datetime.fromisoformat(text).timestamp()
    except (TypeError, ValueError):
        return None


def overlap(spans: list[tuple[float, float]], lo: float, hi: float) -> float:
    return sum(max(0.0, min(end, hi) - max(start, lo)) for start, end in spans)


class Judge:
    """Knows the truth, looks at Home Assistant and collects every broken rule."""

    def __init__(self, world: World, plan: dict[str, Any]) -> None:
        self.world, self.plan = world, plan
        self.feed: Feed = world.feed
        self.clock = world.clock
        self.failures: list[dict[str, Any]] = []
        self.trace: list[list[Any]] = []
        self.snapshots: list[dict[str, Any]] = []
        self.frames: list[dict[str, Any]] = []
        self.at = -1
        self.front: set[str] = set()
        self.removed = False
        self.spoiled: set[str] = set()
        self._pictures: dict[tuple[int, str], dict[str, Any]] = {}
        # When something last kept, or may have kept, Home Assistant from the truth.
        now = self.now
        self.trouble = now
        self.skewed: float | None = None
        # When the integration last took a map, as of the last stop.
        self.taken: float | None = None
        # When the disk last broke or was mended, and when that trouble began.
        self.disk_trouble = self.disk_began = -1e9
        # When the site began its numbers again: its next messages look older than the known map.
        self.recounts: list[float] = []
        self.refused_at = self.streamless = -1e9
        # Spans without Home Assistant; a crash also loses what was not saved yet.
        self.off: list[tuple[float, float]] = []
        # Spans from the last map taken to a stop: the answers in between were not used.
        self.untaken: list[tuple[float, float]] = []
        # Runs that ended with a journal that could not be read.
        self.unkept: list[tuple[float, float]] = []
        self.first_data: dict[str, float] = {}
        # One run of the integration: since a start, a reload or another choice of regions.
        self.session = now
        self.runs = 0
        self.first_good = self.first_note = 0
        self.low = 0
        self.low_threat: dict[str, int] = {}
        self.unavailable_since: float | None = None
        self.told: Counter = Counter()
        self.silent_from: float | None = None
        self.muted = False
        self.damage_seen = 0
        # Events and notifications.
        self.seen_ids: set[str] = set()
        self.events: list[tuple[float, int, str, dict[str, Any]]] = []
        self.last_event: dict[str, dict[str, Any]] = {}
        # The run each region last spoke in, and when one learnt of a district that its list had lacked.
        self.running: dict[str, Any] = {}
        self.completed: list[float] = []
        self.colour: dict[str, str] = {}
        self.air_since: dict[str, float | None] = {}
        self.country_events: dict[str, list[str]] = {}
        self.seen_changes = self.seen_writes = self.seen_logs = 0
        self.judging = self.changing = False
        # Regions nobody watched for a while: (region, since, until).
        self.unwatched: list[tuple[str, float, float]] = []
        self.absent: dict[str, float] = {}
        # Episodes the journal held, by region: it may not lose them.
        self.episodes: dict[str, set[str]] = {}
        self.wrote_map: list[float] = []
        self.wrote_journal = -1e9
        world.on_change = self._changed
        self.feed.changed = self._published

    # -- notes

    @property
    def now(self) -> float:
        return self.clock.monotonic()

    def say(self, *what: Any) -> None:
        self.trace.append([self.clock.minutes, *what])

    def fail(self, kind: str, *detail: Any) -> None:
        self.told[kind] += 1
        if self.told[kind] > REPEATS:
            return
        self.failures.append(
            {"kind": kind, "minute": self.clock.minutes, "step": self.at, "detail": list(detail)}
        )
        self.say("FAIL", kind, *detail)

    def note_trouble(self) -> None:
        """Something is wrong from now on, or has just ended."""
        self.trouble = self.now
        if self.feed.http != "ok" or self.feed.siren != "ok":
            self.refused_at = self.now

    def _in_trouble(self) -> bool:
        feed = self.feed
        return (feed.net, feed.ws, feed.http, feed.siren) != ("ok",) * 4 or any(
            socket.mute and not socket.closed for socket in feed.sockets
        )

    def _published(self) -> None:
        """A new truth. A damaged publication is a trouble of its own."""
        if self.feed.damage not in (None, "twice"):
            self.note_trouble()

    # -- the truth

    def picture(self, index: int, rid: str) -> dict[str, Any]:
        key = index, rid
        if key not in self._pictures:
            self._pictures[key] = picture(self.feed.versions[index].alerts, rid)
        return self._pictures[key]

    @property
    def newest(self) -> int:
        return len(self.feed.versions) - 1

    def changed_at(self, rid: str) -> float:
        """When the region last changed."""
        index = self.newest
        while index and self.picture(index - 1, rid) == self.picture(index, rid):
            index -= 1
        return self.feed.versions[index].at

    def spans(self, rid: str) -> list[tuple[float, float]]:
        """Every time the region was under alert, as (start, end or now)."""
        found, start = [], None
        for index, version in enumerate(self.feed.versions):
            active = self.picture(index, rid)["active"]
            if active and start is None:
                start = version.at
            elif not active and start is not None:
                found.append((start, version.at))
                start = None
        if start is not None:
            found.append((start, self.now))
        return found

    def limit(self) -> float | None:
        """How late a change may show now; None when nothing can bring it."""
        feed = self.feed
        if feed.net != "ok":
            return None
        by_http = RECOVERED if feed.http == "ok" else PROXY if feed.siren == "ok" else None
        if by_http == RECOVERED and self.good and self.good[-1][2] == "siren":
            by_http = BEHIND  # In use until the official map is asked again.
        if by_http and self.refused_at > self.trouble - SPARED:
            by_http = SPARED
        quiet = feed.ws == "silent" or any(s.mute and not s.closed for s in feed.sockets) or self._lost()
        if quiet:
            if by_http is None:
                return None
            if self.silent_from is None:
                self.silent_from = min(self.now, self.trouble)
            # A change that the reads after connecting still found does not show that the stream is silent.
            missed = next((
                v.at for v in feed.versions if v.at > max(self.silent_from, self.session) and self._next_map(v.at) - v.at > RECOVERED
            ), None)
            exposed = missed is not None and feed.ws == "silent" and self.now > missed + SILENT + RECOVERED
            return by_http if exposed else SILENT + by_http - RECOVERED
        self.silent_from = None
        if feed.ws != "ok":
            return by_http
        if self.now - self.trouble > RECOVERED and self._pushed_newest():
            return PUSHED if by_http in (RECOVERED, BEHIND) or self._pushed_since_trouble() else None
        return by_http

    def _lost(self) -> bool:
        """A publication vanished on its way, and no later map has arrived."""
        lost, by = self.feed.lost, self.feed.lost_by
        if lost is None or by is None or by.closed:
            return False
        return not any(index >= lost for _, index, _ in self.good[-50:])

    def _pushed_newest(self) -> bool:
        """The last change was made while the stream was open."""
        return any(
            s.subscribed and not s.closed and not s.mute and s.since < self.feed.versions[-1].at
            for s in self.feed.sockets
        )

    def _stream_open(self) -> bool:
        return any(s.subscribed and not s.closed and not s.mute for s in self.feed.sockets)

    def _pushed_since_trouble(self) -> bool:
        return bool(self.good) and self.good[-1][2] == "websocket" and self.good[-1][0] > self.trouble

    @property
    def good(self) -> list[tuple[float, int, str]]:
        """The usable maps that reached this run of the integration."""
        return self.feed.good[self.first_good:]

    @property
    def well(self) -> bool:
        """Nothing is wrong, and nothing was for long enough to have settled."""
        return (
            self.world.loaded and not self._in_trouble() and self.feed.tree == "ok"
            and self._stream_open() and self.now - max(self.trouble, self.session) > RECOVERED
            and self.now - self.refused_at > SPARED
            and self.world.disk and self.world.readable
            and self.now - self.disk_trouble > 2 * SAVED and not self._lost()
        )

    def until_settled(self) -> float:
        limit = self.limit() or RECOVERED
        if limit == RECOVERED:
            limit = BEHIND  # Whichever map is in use: two versions live through the same times.
        late = max(self.changed_at(rid) for rid in self.world.regions)
        return max(max(late, self.trouble, self.session) + max(limit, PUSHED) + 5 - self.now, 5.0)

    # -- lives of Home Assistant

    async def before_stop(self) -> None:
        self.taken = None
        if not self.world.loaded:
            return
        said = getattr(self.world.entry.runtime_data, "last_push", None)
        self.taken = said and self._moment(said.isoformat())
        for rid in self.world.regions:
            answer = await self.world.ask("get_history", region_id=rid, limit=100)
            if answer is not None:
                self.episodes[rid] = {
                    row["observed_started_at"] for row in answer["episodes"] if row["observed_cleared_at"]
                }

    def after_stop(self, *, crash: bool) -> None:
        self.look()
        self.stopped = self.now
        kept = self.now - SAVED if crash else self.now
        self.off.append((kept, self.now))
        if not self.world.readable:
            # A journal whose file cannot be read is not written either.
            self.unkept.append((self.session, self.now))
        if self.taken and self.good and self.good[-1][2] != "websocket" and self.taken < self.good[-1][0] - 1:
            # A new connection starts its own reads: the answer to the one before it
            # is not used, so the journal vouches only for the map taken last.
            self.untaken.append((self.taken, self.now))
        # A copy from the proxy soon after a numbered map may be older: it is held back.
        rows = [
            (at, index, source) for at, index, source in self.good if at <= kept and not (
                source == "siren"
                and any(at - UNNUMBERED < one <= at and other != "siren" for one, _, other in self.good)
            ) and not self._held_back(at)
        ]
        safe = (self.disk_trouble < self.session or self.now - self.disk_trouble > 2 * SAVED) and self.world.disk
        if rows and safe:
            # A clean stop also keeps what was on show.
            self.low = max(0 if crash else self.low, *(index for _, index, _ in rows))
            # The first and the last moment the saved map may have been confirmed at.
            self.confirmed = rows[-1][0], self.good[-1][0]
        elif self.good:
            self.low, self.confirmed = 0, (-1e9, self.good[-1][0])
        else:
            # Nothing came in this run: what was saved before it still stands.
            self.confirmed = getattr(self, "confirmed", None)
            self.low = self.low if safe else 0
        if not self.world.disk or (crash and self.now - self.disk_trouble < SAVED and self.disk_began > 0):
            # Nothing was kept since the disk broke; mended, it still waits for the next write.
            self.off.append((self.disk_began - SAVED, self.now))
        if crash or not safe:
            self.episodes = {
                rid: {at for at in found if safe and (wall(at) or 0) < self.clock.time() - DAY / 4}
                for rid, found in self.episodes.items()
            }

    def before_start(self) -> None:
        self.session = self.trouble = self.now
        self.runs += 1
        if not self.world.readable or "snapshot" in self.spoiled:
            # Nothing tells a new run that a cached map is older than what it knew.
            self.low = 0
        self.first_good, self.first_note = len(self.feed.good), len(self.feed.good_notes)
        self.low_threat, self.last_event, self.colour = {}, {}, {}
        self.air_since, self.country_events = {}, {}
        self.unavailable_since = None
        self.seen_changes = len(self.world.changes)
        self.wrote_map = []
        self.wrote_journal = -1e9

    def after_start(self) -> None:
        self.trouble = self.now
        self.changing = False
        for rid in self.first_data:
            if rid not in self.world.regions:
                self.absent.setdefault(rid, self.off[-1][0])
            elif rid in self.absent:
                self.unwatched.append((rid, self.absent.pop(rid), self.now))
        self._judge_restored()

    def _judge_restored(self) -> None:
        confirmed = getattr(self, "confirmed", None)
        if not self.world.loaded or self.good or confirmed is None or self.skewed or not self.world.readable:
            return
        first, last = confirmed
        shown = self.world.value(f"binary_sensor.uap_{self.world.regions[0]}_alert")
        if self.now - last > RESTORABLE + 60 and shown in ("on", "off"):
            self.fail("a map older than six hours came back", round((self.now - last) / 60))
        if self.now - first < RESTORABLE - 60 and shown not in ("on", "off") and "snapshot" not in self.spoiled:
            self.fail("a recent map did not come back", round((self.now - first) / 60))

    # -- each change

    def _changed(self, entity_id: str) -> None:
        if self.changing:
            return
        if entity_id.startswith("binary_sensor.") and entity_id.endswith("_alert"):
            # An automation that starts here reads the other entities at once.
            rid = entity_id.split("_")[2]
            alert, threat = self.world.value(entity_id), self.world.value(f"sensor.uap_{rid}_threat")
            known = alert in ("on", "off") and threat not in (None, "unavailable", "unknown")
            if known and self.good and (alert == "on") != (threat != "none"):
                self.fail("the threat lags behind the alert", rid, alert, threat)
        if not self.judging:
            self.judging = True
            asyncio.get_running_loop().call_soon(self._judge_soon)

    def _judge_soon(self) -> None:
        self.judging = False
        if self.world.loaded and not self.changing:
            self.judge_map()
            self.judge_threats()
            self.judge_events()

    def shown(self, rid: str) -> dict[str, Any] | None:
        """What the entities of a region say; None while they say nothing."""
        world = self.world
        alert = world.state(f"binary_sensor.uap_{rid}_alert")
        threat = world.state(f"sensor.uap_{rid}_threat")
        if alert is None or alert.state not in ("on", "off") or threat is None:
            return None
        said = threat.attributes
        found = {
            "active": alert.state == "on", "threat": threat.state,
            "types": [kind for kind in said.get("active_threat_types", "").split(",") if kind],
            "count": said.get("active_alert_count"),
        }
        listed = said.get("active_alerts", ())
        if len(listed) == found["count"]:
            found["listed"] = sorted([row["region_id"], row["type"]] for row in listed)
        since = [wall(row["since"]) or 0 for row in listed]
        if since != sorted(since, reverse=True):
            self.fail("active alerts out of order", rid)
        if "coverage" in said:
            found["coverage"] = said["coverage"]
            found["coverage_by_type"] = said["coverage_by_type"]
            found["declared_by"] = sorted(row["region_id"] for row in said["affected_regions"])
        level = world.state(f"sensor.uap_{rid}_air_alert_level")
        if level is not None and level.state not in ("unknown", "unavailable"):
            found["level"] = level.state
            found["reasons"] = sorted(level.attributes.get("reasons", ()))
        started = world.state(f"sensor.uap_{rid}_alert_started")
        if started is not None and started.state != "unavailable":
            found["since"] = wall(started.state)
        return found

    def _agrees(self, key: str, said: Any, true: Any, rid: str) -> bool:
        if key == "since":
            return said == true if said is None or true is None else abs(said - true) <= 1.5
        if key in ("coverage", "coverage_by_type") and said != true and not self._tree_known():
            # Without the list of regions nobody can tell a whole from its parts.
            return said == "partial" if key == "coverage" else said.keys() == true.keys()
        return said == true

    def _tree_known(self) -> bool:
        """A whole list of regions was saved before, or has arrived."""
        served = self.feed.tree_at
        return self.plan.get("saved_tree", True) or (served is not None and self.now - served > PUSHED)

    def judge_map(self) -> None:
        """The regions together must show one map that was true, and never an older one."""
        shown = {rid: self.shown(rid) for rid in self.world.regions}
        if any(said is None for said in shown.values()):
            self._judge_silence(shown)
            return
        self.unavailable_since = None

        def fits(index: int, keys: tuple[str, ...]) -> bool:
            return all(
                self._agrees(key, said[key], self.picture(index, rid)[key], rid)
                for rid, said in shown.items() for key in keys if key in said
            )

        base = "active", "threat"
        found = [index for index in range(self.low, self.newest + 1) if fits(index, base)]
        if not found:
            before = any(fits(index, base) for index in range(self.low))
            kind = "an older map came back" if before else "a map that never was"
            self.fail(kind, {rid: said["threat"] for rid, said in shown.items()}, "after", self.low)
            self.low = 0
            return
        for key in ("types", "count", "listed", "since", "level", "reasons", "declared_by", "coverage", "coverage_by_type"):
            narrowed = [index for index in found if fits(index, (key,))]
            if narrowed:
                found = narrowed
                continue
            for rid, said in shown.items():
                true = self.picture(found[-1], rid)
                if key in said and not self._agrees(key, said[key], true[key], rid):
                    self.fail(f"wrong {key}", rid, said[key], "is", true[key])
                    break
        self.low = found[0]
        if self.good:
            for rid in shown:
                self.first_data.setdefault(rid, self.good[0][0])

    def _judge_silence(self, shown: dict[str, Any]) -> None:
        if self.unavailable_since is None:
            self.unavailable_since = self.now
        if self.good and self.now - max(self.good[0][0], self.unavailable_since) > PUSHED:
            self.fail("unavailable with data", [rid for rid, said in shown.items() if said is None])

    # -- each wait

    def look(self) -> None:
        """Everything that must hold at any moment."""
        muted = any(socket.mute and not socket.closed for socket in self.feed.sockets) or self._lost()
        if self.muted and not muted and self.world.loaded:
            self.note_trouble()
        self.muted = muted
        if self.world.hass is None or not self.world.loaded or self.removed:
            return
        self.judge_map()
        self.judge_threats()
        self.judge_events()
        self._judge_lateness()
        self._judge_freshness()
        self._judge_writes()
        self._judge_logs()
        self._judge_manners()
        self.world.retry_cards()

    def _judge_lateness(self) -> None:
        limit = self.limit()
        if limit is None:
            return
        for rid in self.world.regions:
            changed = max(self.changed_at(rid), self.trouble, self.session)
            waited, allowed = self.now - changed, limit
            if limit == PUSHED and any(changed < s.since for s in self.feed.sockets if s.subscribed and not s.closed):
                # The stream opened after this change: the next push brings it, and that is the newest one.
                allowed = max(self.feed.versions[-1].at - changed, 0) + PUSHED
            if self._recounted(changed) and self._number_is_new(changed):
                allowed = max(allowed, HELD_BACK)
            if waited <= allowed:
                continue
            said, true = self.shown(rid), self.picture(self.newest, rid)
            if said is None:
                self.fail("no state at all", rid, round(waited))
                continue
            for key, value in said.items():
                if not self._agrees(key, value, true[key], rid):
                    name = "the alert" if key in ("active", "threat") else key
                    self.fail(f"late: {name}", rid, value, "is", true[key], f"after {waited:.0f} s")
                    break

    def _judge_freshness(self) -> None:
        world, now = self.world, self.now
        stale = world.value("binary_sensor.uap_data_stale")
        since = self.good[-1][0] if self.good else None
        restored = since is None and self.feed.good and self.shown(world.regions[0]) is not None
        age = now - (self.feed.good[-1][0] if restored else self.session if since is None else since)
        if stale == "off" and (since is None and not restored or age > STALE + TICK):
            self.fail("old data is called fresh", round(age))
        # An answer of the HTTP map may be refused for a newer one, at most two minutes old.
        # That one may also be the map restored after a restart: a copy of the proxy has no number.
        restored_at = (getattr(self, "confirmed", None) or (-1e9, -1e9))[1]
        usable = any(
            source != "siren" or self.feed.asked_at[at] - restored_at > UNNUMBERED + 1 for at, _, source in self.good
        )
        if stale == "on" and usable and age > PUSHED and age < STALE - RECOVERED:
            self.fail("fresh data is called stale", round(age))
        if stale == "on" and self.well and now - self.trouble > STALE:
            self.fail("stale while all is well")
        issues = world.issues()
        if "feed_unavailable" in issues and age > PUSHED and age < STALE and since is not None:
            self.fail("a repair issue while data arrives", round(age))
        if min(age, now - self.session) > STALE + 2 * TICK and "feed_unavailable" not in issues:
            self.fail("no repair issue without data", round(age))
        if "websocket_unavailable" in issues:
            self.fail("a repair issue while data arrives", "websocket")
        updated = wall(world.value("sensor.uap_last_update"))
        if updated is not None and since is not None and self.skewed is None:
            # An unchanged map moves this clock at the next look of the entity, once a minute.
            # An HTTP map that could be older than the one before it may be refused,
            # and one of the proxy, which has no number, for longer.
            late = {"websocket": 0, "siren": PROXY}
            due = next((at for at, _, source in reversed(self.good)
                        if at < now - TICK - late.get(source, RECOVERED) and not self._held_back(at)), None)
            if updated > self.feed.wall() - age + 1 or (
                due is not None and updated < self.feed.wall() - (now - due) - 60
            ):
                self.fail("wrong last update", round(updated - self.feed.wall()))
        self._judge_transport()

    def _judge_transport(self) -> None:
        mode = self.world.value("sensor.uap_transport")
        if self.well and self._pushed_since_trouble() and mode != "websocket":
            self.fail("polling while the stream works")
        feed = self.feed
        if self._stream_open() or (
            # Nothing tells a silent connection from a calm sky until its watch runs out.
            self.now - self.trouble <= SILENT and any(s.subscribed and not s.closed for s in feed.sockets)
        ):
            self.streamless = self.now
        if feed.net == "ok" and feed.ws in ("refused", "changed") and (
            self.now - max(self.trouble, self.session, self.streamless) > 300
        ):
            if mode != "polling":
                self.fail("no polling without the stream")
            elif feed.http == "ok" and self.now - self.trouble > 800 and self._source() not in (None, "official_http"):
                self.fail("the proxy is asked while the official map works")

    def _source(self) -> str | None:
        state = self.world.state("sensor.uap_transport")
        return state and state.attributes.get("source")

    def _judge_writes(self) -> None:
        """Nothing is written, to the database or the disk, without news."""
        quiet = self.now - max(self.feed.versions[-1].at, self.trouble, self.session, self.feed.tree_at or 0)
        calm = self.well and quiet > 2 * RECOVERED
        for at, entity_id, old, new in self.world.changes[self.seen_changes:]:
            if calm and old is not None and new is not None and at > self.now - quiet + 2 * RECOVERED:
                back = entity_id == "sensor.uap_transport" and new.attributes.get("source") == "official_http"
                own = "last_update", "percentage", *THREATS, "mig", *(("cleared",) if self.skewed is not None else ())
                if not back and not any(word in entity_id for word in own):
                    changed = {
                        name: [old.attributes.get(name), value] for name, value in new.attributes.items()
                        if old.attributes.get(name) != value
                    }
                    self.fail("a database row without news", entity_id, old.state, new.state, changed)
        self.seen_changes = len(self.world.changes)
        for at, key in self.world.writes[self.seen_writes:]:
            if ".snapshot" in key and "confirmation" not in key:
                # Once more is fair: the stream names regions it has just cleared, the others do not.
                # The news is the arrival of the last map, not the moment it changed.
                came = next((one for one, index, _ in self.feed.good if index == self.newest), at)
                news = max(came, self.trouble, self.session)
                self.wrote_map = [one for one in self.wrote_map if one > news] + [at]
                # So do the two HTTP maps from each other.
                sources = {source for one, _, source in self.feed.good if one >= came}
                if len(self.wrote_map) > max(len(sources), 2) and self.world.disk:
                    self.fail("an unchanged map was written again", round(at - self.wrote_map[0]))
            elif ".history" in key:
                if self._journal_unchanged(self.wrote_journal, at):
                    self.fail("an unchanged journal was written again", round(at - self.wrote_journal))
                self.wrote_journal = at
        self.seen_writes = len(self.world.writes)

    def _journal_unchanged(self, last: float, at: float) -> bool:
        if self.skewed is not None:
            return False  # The next message corrects the start of an alert that lies ahead of the clock.
        if last < max(self.trouble, self.session) + 2 * RECOVERED:
            return False
        heard = max((t for t, _, _ in self.feed.good if t <= at), default=-1e9)
        if at - heard > STALE:
            return False  # A gap in the data began.
        times = [t for t, _, _ in self.feed.good if t <= at]
        if any(b - a > STALE and b > last - PUSHED for a, b in pairwise([-1e9, *times])):
            return False  # A gap in the data ended.
        if any(last - PUSHED < t <= at for t in self.completed):
            return False  # A region learnt of a district: what it said before is a gap.
        first, final = (
            max((index for t, index, _ in self.feed.good if t <= moment), default=0) for moment in (last - PUSHED, at)
        )
        days = [datetime.fromtimestamp(self.clock.time() - self.now + t, KYIV).date() for t in (last, at)]
        utc = [int((self.clock.time() - self.now + t) // DAY) for t in (last, at)]
        return days[0] == days[1] and utc[0] == utc[1] and all(
            self.picture(index, rid)[key] == self.picture(first, rid)[key]
            for rid in self.world.regions for index in range(first, final + 1)
            for key in ("active", "types", "level", "since")
        )

    def _judge_logs(self) -> None:
        for at, level, text in self.world.log.rows[self.seen_logs:]:
            if any(cause in text for cause in ("no space left", "input/output error", "still unreadable")):
                if self.now - self.disk_trouble > 2 * SAVED and self.world.disk and self.world.readable:
                    self.fail("the disk is well and still blamed", text[:200])
            elif level != "WARNING":
                self.fail("an error in the log", text[:200])
            elif self.well and at - self.trouble > RECOVERED and "Unrecognized alert type" not in text:
                self.fail("a warning while all is well", text[:200])
        self.seen_logs = len(self.world.log.rows)

    def _judge_manners(self) -> None:
        """The services belong to others: few requests, and one connection."""
        hour = [kind for at, kind in self.feed.requests[-400:] if at > self.now - 3600]
        maps = Counter(hour)
        if maps["official"] > 90 or maps["siren"] > 90 or maps["ws"] > 150:
            self.fail("asks too often", dict(maps))
        open_ones = [socket for socket in self.feed.sockets if not socket.closed]
        if len(open_ones) > 1 and self.now - max(self.trouble, self.session) > 10:
            self.fail("a connection was left open", len(open_ones))
        for kind in ("official", "siren"):
            # Without a network the answer that asks to wait never arrives.
            if self.feed.net == "ok" and getattr(self.feed, "http" if kind == "official" else kind) == "limited":
                asked = [at for at, what in self.feed.requests[-60:]
                         if what == kind and at > max(self.trouble, self.session)]
                if any(later - earlier < 115 for earlier, later in pairwise(asked)):
                    self.fail("asks again before Retry-After", kind)

    # -- country threats

    def judge_threats(self) -> None:
        rows = self.feed.good_notes[self.first_note:]
        mode = self.world.value("sensor.uap_transport")
        for key in (*THREATS, "mig"):
            state = self.world.state("sensor.uap_mig_status" if key == "mig" else f"sensor.uap_{key}")
            if state is None:
                continue
            said = {"takeoff": "active"}.get(state.state, state.state)
            if said in ("unknown", "unavailable"):
                fresh = rows and rows[-1][2] is None and PUSHED < self.now - rows[-1][0] < STALE
                fresh = fresh and not self._recounted(rows[-1][0])
                if fresh and self.well and self.trouble < rows[-1][0] and mode == "websocket":
                    self.fail("a country threat is unknown", key)
                continue
            if mode == "polling" and self.now - self.trouble > PUSHED:
                self.fail("a country threat known without the stream", key, said)
            if not rows:
                self.fail("a country threat known without data", key, said)
                continue
            at, last, damage = rows[-1]
            true = self.feed.versions[last].threats[key]
            if damage and key != "mig" and self.now - at > PUSHED and self._flag_lost(key, true, damage):
                self.fail("a country threat known without its flag", key, said)
            fits = [
                index for index in range(self.low_threat.get(key, 0), last + 1)
                if self.feed.versions[index].threats[key].status == said
            ]
            if not fits and not (damage and key == "mig"):
                self.fail("a country threat that never was", key, said)
                self.low_threat[key] = 0
            elif fits:
                self.low_threat[key] = fits[0]
            if damage is None and self.now - at > PUSHED and not self._recounted(at):
                if said != true.status:
                    self.fail("wrong country threat", key, said, "is", true.status)
                elif true.since and abs((wall(state.attributes.get("since")) or true.since) - true.since) > 1.5:
                    self.fail("wrong since of a country threat", key, state.attributes["since"])

    @staticmethod
    def _flag_lost(key: str, true: Any, damage: str) -> bool:
        if damage == "no_launch_flags":
            return true.status != "none" and THREATS[key][1] is not None
        return damage in ("empty", "no_flags", "bare_flight")

    # -- events

    def judge_events(self) -> None:
        for at, entity_id, _old, new in self.world.changes[getattr(self, "seen_events", 0):]:
            if not entity_id.startswith("event.") or new is None or new.state in ("unknown", "unavailable"):
                continue
            said = dict(new.attributes)
            if entity_id in ("event.uap_mig_event", "event.uap_country_threat_event"):
                self._judge_country_event("mig" if "mig" in entity_id else said.get("threat"), said, new)
            elif said.get("transition_id") not in self.seen_ids:
                self.seen_ids.add(said.get("transition_id"))
                self.events.append((at, self.runs, said["region_id"], said))
                self._judge_event(at, said["region_id"], said)
        self.seen_events = len(self.world.changes)

    def _judge_country_event(self, key: str | None, said: dict[str, Any], new: Any) -> None:
        if key is None or new.state in self.seen_ids:
            return  # A restored event, not a new one.
        self.seen_ids.add(new.state)
        rows = self.feed.good_notes[self.first_note:]
        if not rows:
            return
        kinds = {"active": "takeoff" if key == "mig" else "started", "launch": "launch", "none": "cleared"}
        heard = self.country_events.setdefault(key, [])
        heard.append(said["event_type"])
        states = [v.threats[key].status for v in self.feed.versions[rows[0][1]: rows[-1][1] + 1]]
        if rows[0][2] and states[0] == "launch":
            states.insert(0, "active")  # The first frame of the run did not tell of the launch.
        real = iter(kinds[new] for old, new in pairwise(states) if old != new)
        if not all(kind in real for kind in heard):
            self.fail("a country threat announced twice", key, heard, "of", states[-6:])

    def _judge_event(self, at: float, rid: str, said: dict[str, Any]) -> None:
        kind, current, previous = said["event_type"], said["current"], said["previous"]
        last = self.last_event.get(rid)
        self.last_event[rid] = said
        self._forget_colour(rid)
        self._judge_duration(rid, said)
        run = self.world.entry.runtime_data
        if last is not None and self.running.get(rid) is not run:
            self.fail("reloaded by itself", rid)
            last = None
        self.running[rid] = run
        if last is None:
            if kind != "resynced":
                self.fail("a start announced as an event", rid, kind)
            self._remember(rid, current)
            return
        if kind == "data_stale":
            if last["event_type"] == "data_stale":
                self.fail("stale data announced twice", rid)
            return
        if previous != last["current"]:
            self.fail("an event forgot the one before it", rid, kind)
        times = [t for t, _, _ in self.good if t <= at]
        gap = len(times) > 1 and times[-1] - times[-2] > STALE + 5
        if gap or last["event_type"] == "data_stale":
            if said["origin"] == "live":
                self.fail("a gap announced as live", rid, kind)
        elif said["origin"] == "recovery" and at - PUSHED <= (self.feed.tree_at or -1e9) <= at:
            self.completed.append(at)
        elif said["origin"] == "live" and previous:
            expected = self._expected(rid, previous, current)
            if kind != expected:
                self.fail(f"announced as {kind}, not {expected}", rid, previous["air_level"], current["air_level"])
        self._remember(rid, current)

    def _remember(self, rid: str, current: dict[str, Any]) -> None:
        if current["air_level"] in ("yellow", "red"):
            self.colour[rid] = current["air_level"]
        elif current["air_level"] == "none":
            self.colour.pop(rid, None)

    def _expected(self, rid: str, previous: dict[str, Any], current: dict[str, Any]) -> str:
        if previous["active"] != current["active"]:
            return "started" if current["active"] else "cleared"
        known = COLOURS[self.colour.get(rid, previous["air_level"])]
        if previous["air_level"] != "none" and COLOURS[current["air_level"]] > max(known, 1):
            return "escalated"
        return "threat_added" if set(current["threat_types"]) - set(previous["threat_types"]) else "updated"

    def _forget_colour(self, rid: str) -> None:
        """Another declaration, also one found after a gap: the colour of the one before says nothing about it."""
        since = self._air_since(rid)
        if since and self.air_since.get(rid) and since != self.air_since[rid]:
            self.colour.pop(rid, None)
        self.air_since[rid] = since

    def _air_since(self, rid: str) -> float | None:
        area = {rid, *TREE[rid].above, *TREE[rid].below}
        alerts = self.feed.versions[self.low].alerts
        return min((a.since for (r, kind), a in alerts.items() if kind == "AIR" and r in area), default=None)

    def _judge_duration(self, rid: str, said: dict[str, Any]) -> None:
        begun, seen = wall(said.get("observed_active_since")), wall(said.get("observed_at"))
        if begun is None or seen is None or not said.get("active_since_known"):
            return
        if begun > seen:
            self.fail("a negative duration", rid, round(seen - begun))
        if said["event_type"] != "cleared" or self.skewed is not None:
            return
        moment = self.now - (self.clock.time() - begun)
        starts = [start for start, end in self.spans(rid) if end >= moment - PROXY]
        true = max((start for start in starts if start <= self.now), default=None)
        off = [start for start, _ in self.spans(rid) if abs(start - moment) <= SILENT + RECOVERED]
        ended = [
            end for _, end in self.spans(rid) if moment < end < self.now - 2 * RECOVERED
            # Nobody could see an end that another alert followed before the next map.
            and not any(end <= start <= self._next_map(end) for start, _ in self.spans(rid))
        ]
        if true is None or not off or (ended and self.now - ended[0] > STALE):
            self.fail("an observed duration across a gap", rid, round(self.now - moment))
        elif self._replaced_unseen(rid, moment):
            self.fail("an observed duration across a gap", rid, round(self.now - moment), "replaced")

    def _next_map(self, at: float) -> float:
        """When a map that knows of this change arrived; caches may serve older ones first."""
        return next((t for t, index, _ in self.feed.good if self.feed.versions[index].at >= at), self.now)

    def _replaced_unseen(self, rid: str, moment: float) -> bool:
        """Since this moment nobody saw one alert of the region end and another begin."""
        area = {rid, *TREE[rid].above, *TREE[rid].below}
        unseen = self._merged(self._unseen(rid))

        def declared(version: Any) -> set[tuple[Any, ...]]:
            return {(*key, alert.since) for key, alert in version.alerts.items() if key[0] in area}

        return any(
            declared(before) and declared(after) and not declared(before) & declared(after)
            and any(start < after.at < end - PUSHED for start, end in unseen)
            # A copy older than the change, but read after it, still showed the first alert.
            and not any(at >= after.at and index < number for at, index, _ in self.feed.good)
            for number, (before, after) in enumerate(pairwise(self.feed.versions), 1) if after.at > moment + PUSHED
        )

    # -- the strict look

    async def look_closely(self) -> None:
        if not self.world.loaded or self.removed:
            return
        self.look()
        self._judge_last_events()
        self._judge_notices()
        self._judge_cards()
        for rid in self.world.regions:
            await self._judge_journal(rid)

    def _judge_last_events(self) -> None:
        if not self.good:
            return
        for rid in self.world.regions:
            if self.world.state(f"event.uap_{rid}_event") is None:
                return
            said, last = self.shown(rid), self.last_event.get(rid)
            if said is None or last is None or "level" not in said:
                if said is not None and last is None:
                    self.fail("no event for the first data", rid)
                continue
            current = last["current"]
            if (current["active"], current["air_level"]) != (said["active"], said["level"]):
                self.fail("a change without an event", rid, last["event_type"], current["air_level"], said["level"])

    def _judge_notices(self) -> None:
        if not self.plan.get("notify"):
            return
        sent = Counter(note["sent_for"] for _, note in self.world.notices)
        for one, times in sent.items():
            if times > 1:
                self.fail("the same notification twice", one)
        kinds = {"threat_added": "escalated"}
        for at, _run, rid, said in self.events:
            if rid not in self.plan["regions"]:
                continue  # The automations were made for the first choice.
            kind, origin = said["event_type"], said["origin"]
            known = kind != "updated" and not (kind == "resynced" and origin == "bootstrap")
            told = sent[said["transition_id"]]
            if known and not told and self.now - at > PUSHED:
                self.fail("an event without its notification", rid, kind)
            if told and not known:
                self.fail("a notification without news", rid, kind)
            for _, note in self.world.notices if told else ():
                if note["sent_for"] == said["transition_id"] and note["kind"] != kinds.get(kind, kind):
                    self.fail("the wrong notification", kind, note["kind"])
        if any("None" in note["message"] or not note["message"].strip() for _, note in self.world.notices):
            self.fail("an empty notification")

    # -- cards

    def _judge_cards(self) -> None:
        """What an open card was sent last must be the truth of now."""
        limit = self.limit()
        late = max((version.at for version in self.feed.versions[-1:]), default=0.0)
        if limit is None or self.now - max(late, self.trouble, self.session) < limit + 2 or not self.good:
            return
        if self.world.value("binary_sensor.uap_data_stale") != "off" or self.feed.tree != "ok":
            return
        alerts = self.feed.versions[-1].alerts
        if self.world.map is not None:
            sent = self.world.map.last
            if sent is None:
                self.fail("the country map was never sent", str(self.world.map.error))
            else:
                self._judge_country(sent, alerts)
        for rid, card in self.world.nearby.items() if self.skewed is None else ():
            if card.last is None:
                self.fail("nearby alerts were never sent", rid, str(card.error))
                continue
            said = {row["id"] for row in card.last["nearby"]}
            true = {one for one in self._around(rid) if self._recent(alerts, one)}
            # An alert turns a day old without any news to send.
            old = {one for one in said - true if self._alerted(alerts, one)}
            if said - old != true:
                self.fail("wrong nearby alerts", rid, sorted(said ^ true))

    def _judge_country(self, sent: dict[str, Any], alerts: dict[tuple[str, str], Any]) -> None:
        if not alerts:
            return
        if not sent["available"] or sent.get("incomplete"):
            self.fail("the country map says it is not complete")
        ranks, peak, whole = MAP_RANKS, partial(self._peak, alerts=alerts), partial(self._whole, alerts=alerts)
        for tile in sent["tiles"]:
            level = ranks[tile["level"]]
            said = level, ranks[tile.get("whole_level", tile["level"] if tile["coverage"] == "whole" else "none")]
            if said != (peak(tile["id"]), whole(tile["id"])):
                self.fail("wrong country map", tile["id"], said, "is", (peak(tile["id"]), whole(tile["id"])))
            for part in tile.get("districts", ()):
                if ranks[part["level"]] != peak(part["id"]):
                    self.fail("wrong district on the map", part["id"], part["level"])

    @staticmethod
    def _rank(kind: str, alert: Any) -> int:
        return max([1, *(MAP_RANKS.get(colour, 1) for colour, _, _ in alert.levels)]) if kind == "AIR" else 1

    def _peak(self, rid: str, alerts: dict[tuple[str, str], Any]) -> int:
        area = {rid, *TREE[rid].above, *TREE[rid].below}
        return max((self._rank(kind, a) for (r, kind), a in alerts.items() if r in area), default=0)

    def _whole(self, rid: str, alerts: dict[tuple[str, str], Any]) -> int:
        """The level that holds in every part of the region."""
        return max((
            level for level in (1, 2, 3)
            if covered(TREE[rid], {r for (r, kind), a in alerts.items() if self._rank(kind, a) >= level})
        ), default=0)

    @staticmethod
    def _around(rid: str) -> set[str]:
        """The neighbours of a region, by the integration's own table of borders."""
        table = importlib.import_module("custom_components.ukraine_alarm_pro.neighbours").NEIGHBOURS
        region = TREE[rid]
        if rid in table:
            return set(table[rid])
        for above in region.above:
            if above in table:
                return {above, *table[above]}
        inside = set(region.below) & table.keys()
        return {other for one in inside for other in table[one]} - inside

    def _alerted(self, alerts: dict[tuple[str, str], Any], rid: str) -> bool:
        return any(r in {rid, *TREE[rid].above, *TREE[rid].below} for r, _ in alerts)

    def _recent(self, alerts: dict[tuple[str, str], Any], rid: str) -> bool:
        area = {rid, *TREE[rid].above, *TREE[rid].below}
        return any(self.feed.wall() - alert.since <= DAY for (r, _), alert in alerts.items() if r in area)

    # -- the journal

    async def _judge_journal(self, rid: str) -> None:
        if rid not in self.first_data or self.skewed is not None:
            return
        history = await self.world.ask("get_history", region_id=rid, limit=100)
        summary = await self.world.ask("get_summary", region_id=rid)
        if history is None or summary is None:
            return
        self._judge_episodes(rid, history["episodes"])
        self._judge_cleared(rid)
        if "rolling_24h" in summary:
            self._judge_share(rid, summary["rolling_24h"], DAY, "24h")
            self._judge_share(rid, summary["rolling_7d"], 7 * DAY, "7d")
        if "calendar" in summary:
            self._judge_calendar(rid, summary["calendar"])
        self._judge_days(rid, summary)
        if (typical := summary.get("typical")) is not None:
            self._judge_typical(rid, typical)

    def _moment(self, text: Any) -> float | None:
        at = wall(text)
        return None if at is None else self.now - (self.clock.time() - at)

    def _doubt(self, rid: str, lo: float, hi: float) -> float:
        """Seconds in which the journal may be wrong about the region."""
        return overlap(self._merged(self._unseen(rid) + self._lags()), lo, hi)

    def _unseen(self, rid: str, *, surely: bool = False) -> list[tuple[float, float]]:
        """Spans nobody watched: from one map to the next after a pause or a restart.

        `surely`: a restart counts from when Home Assistant last kept its files,
        not from the map before: an open stream was quiet between the two.
        """
        times = [at for at, _, _ in self.feed.good] + [self.now]
        found = [(a, b) for a, b in pairwise(times) if b - a > STALE]
        absent = [(start, end) for one, start, end in self.unwatched if one == rid]
        for start, end in self.off + absent:
            after = next((at for at in times if at > end), self.now)
            found.append((start if surely else max((at for at in times if at <= start), default=start), after))
        for start, end in absent:
            # A change of the region made before, whose map came once it was gone, was not watched either.
            known = max((index for at, index, _ in self.feed.good if at <= start), default=0)
            found += [
                (version.at, end) for index, version in enumerate(self.feed.versions)
                if index > known and version.at <= start and self.picture(index, rid) != self.picture(index - 1, rid)
            ]
        # What came before the journal last took a map was watched, whatever became of the time after it.
        return found + [(start + PUSHED + 0.1, end) for start, end in self.untaken]

    def _recounted(self, at: float) -> bool:
        """A lower number shows with the first change after it, and holds the messages back for a while."""
        firsts = (next((v.at for v in self.feed.versions if v.at > start), start) for start in self.recounts)
        return any(0 <= at - first <= RECOVERED for first in firsts)

    def _number_is_new(self, at: float) -> bool:
        """This run had read the number in use then less than a minute before: a
        lower one looks like a cached map for that minute."""
        run = max((end for _, end in self.off if end <= at), default=-1e9)
        numbered = [(when, index) for when, index, source in self.feed.good if source != "siren" and run <= when < at]
        return bool(numbered) and at - min(when for when, index in numbered if index == numbered[-1][1]) < 60

    def _held_back(self, at: float) -> bool:
        """The map of this moment had a lower number than one first read less than
        a minute before, and may have been refused: only a later one brings its news."""
        run = max((end for _, end in self.off if end <= at), default=-1e9)
        number, since = None, -1e9
        for when, index, source in self.feed.good:
            if source == "siren" or not run <= when <= at or not self.feed.numbered:
                continue
            new = self.feed.versions[index].number
            held = number is not None and new < number and when - since < 60 + (
                PUSHED if source == "websocket" else 30)  # An HTTP answer is as old as its request.
            if when == at:
                return held
            if not held and new != number:
                number, since = new, when
        return False

    def _lags(self) -> list[tuple[float, float]]:
        """From each change to the map that brought it."""
        found, last = [], 0
        arrivals = list(self.feed.good)
        for at, index, source in arrivals:
            for version in self.feed.versions[last + 1 : index + 1]:
                # An answer that could be an older map is read once more later.
                sure = source == "websocket" and not self._recounted(at)
                told = at
                if self._held_back(at):
                    told = next((one for one, _, _ in arrivals if one >= at + 60), self.now)
                found.append((version.at, told + (0 if sure else RECOVERED)))
            last = max(last, index)
        return [*found, *((version.at, self.now) for version in self.feed.versions[last + 1 :])]

    @staticmethod
    def _merged(spans: list[tuple[float, float]]) -> list[tuple[float, float]]:
        merged: list[tuple[float, float]] = []
        for start, end in sorted(spans):
            if merged and start <= merged[-1][1]:
                merged[-1] = merged[-1][0], max(merged[-1][1], end)
            else:
                merged.append((start, end))
        return merged

    def _judge_episodes(self, rid: str, rows: list[dict[str, Any]]) -> None:
        if "history" in self.spoiled or "official" in str(rows):
            return
        lost = self.episodes.get(rid, set()) - {row["observed_started_at"] for row in rows}
        # The journal of before returns with the first save after its file can be read again.
        returned = self.world.readable and self.now - self.disk_trouble > 2 * SAVED
        if lost and len(rows) < 100 and returned:
            self.fail("the journal lost an alert", rid, len(lost))
        spans = [
            (self._moment(row["observed_started_at"]), self._moment(row["observed_cleared_at"]) or self.now)
            for row in reversed(rows)
        ]
        if any(later[0] < earlier[1] - 1 for earlier, later in pairwise(spans)):
            self.fail("alerts overlap in the journal", rid)
        if len(rows) < 100:
            self._judge_edges(rid, spans, -1e9 if returned else self.session)
            if returned:
                self._judge_announced(rid, spans)

    def _judge_announced(self, rid: str, spans: list[tuple[float, float]]) -> None:
        """What was announced as a start was watched, whatever became of the time after it."""
        for at, _run, one, said in self.events:
            if one != rid or said["event_type"] != "started" or any(
                start < at <= end for start, end in self.off + self.unkept
            ):
                continue  # Only a crash or a disk in trouble may lose it.
            if not any(abs(start - at) <= PUSHED for start, _ in spans):
                self.fail("the journal has not an alert that was announced", rid, round(self.now - at))

    def _judge_edges(self, rid: str, spans: list[tuple[float, float]], since: float) -> None:
        """Every start and end that was watched is in the journal, and nothing else is.

        `since`: when this run began, while its file with what came before cannot be read.
        """
        first, unseen, lags = max(self.first_data[rid], since), self._merged(self._unseen(rid)), self._lags()

        def near(at: float, others: list[float]) -> bool:
            """A change is told when its map arrives."""
            until = max((end for start, end in lags if start <= at <= end), default=at)
            return any(at - PUSHED <= other <= until + PUSHED for other in others)

        def watched(at: float) -> bool:
            return first + PUSHED < at < self.now - PUSHED and not any(
                start - PUSHED <= at <= end + PUSHED for start, end in unseen
            )

        true = [[span[side] for span in self.spans(rid)] for side in (0, 1)]
        told = [[span[side] for span in spans] for side in (0, 1)]
        for name, real, said in zip(("start", "end"), true, told, strict=True):
            for at in real:
                # An alert that came and went between two maps was never there to see.
                others = [*true[0], *true[1]]
                others.remove(at)  # Its other side can bear the same time: an alert of no length.
                brief = any(start - PUSHED <= at <= end and any(
                    start <= other <= end for other in others
                ) for start, end in lags)
                if watched(at) and not brief and not near(at, said):
                    self.fail(f"the journal has not the {name} of an alert", rid, round(self.now - at))
            for at in said:
                if watched(at) and not any(
                    other - PUSHED <= at <= max((e for s, e in lags if s <= other <= e), default=other) + PUSHED
                    for other in real
                ):
                    self.fail(f"the journal has the {name} of an alert that was not", rid, round(self.now - at))

    def _judge_cleared(self, rid: str) -> None:
        state = self.world.state(f"sensor.uap_{rid}_alert_cleared")
        if state is None or "history" in self.spoiled:
            return
        said = self._moment(state.state)
        ends = [end for _, end in self.spans(rid) if end < self.now - PUSHED and end > self.first_data[rid]]
        true = ends[-1] if ends else None
        if true is None or self._doubt(rid, true - 1, self.now) > 0:
            return
        if said is None or abs(said - true) > PUSHED:
            self.fail("wrong time of the all clear", rid, said and round(said - true))

    def _judge_share(self, rid: str, said: dict[str, Any] | None, window: float, name: str) -> None:
        entity = self.world.state(f"sensor.uap_{rid}_alert_percentage_{name}")
        first = self.first_data[rid]
        lo = max(self.now - window, first)
        doubt = self._doubt(rid, lo, self.now)
        shares = [said and said.get("percentage"), said and said.get("covered_percentage")]
        if entity is not None and entity.state not in ("unknown", "unavailable"):
            shares.append(float(entity.state))
        for share in shares:
            if share is not None and (not 0 <= share <= 100 or str(share).startswith("-")):
                self.fail("an impossible share", rid, name, share)
        if said is None or {"history", "snapshot"} & self.spoiled or self.disk_trouble > 0:
            return
        self._judge_cover(rid, said, lo, name)
        spans = self.spans(rid)
        true = overlap(spans, lo, self.now)
        changes = sum(1 for start, end in spans for at in (start, end) if at > lo)
        if abs(said["observed_duration_seconds"] - true) > doubt + 2 * changes + 330:
            self.fail(f"wrong time under alert in {name}", rid, said["observed_duration_seconds"], "is", round(true))
        elif (
            doubt <= RECOVERED and said["percentage"] is not None and self.now - first > window
            and abs(said["percentage"] - 100 * true / window) > 0.3 + 100 * RECOVERED / window
        ):
            self.fail(f"wrong share in {name}", rid, said["percentage"], "is", round(100 * true / window, 1))
        fresh = self.world.value("binary_sensor.uap_data_stale") == "off"
        unknown = fresh and self.now - first > window + 400 and said["percentage"] is None
        if unknown and self._gaps(rid, lo) < 0.009 * window:
            self.fail("a share unknown after a short gap", rid, name, said.get("quality"), round(self._gaps(rid, lo)))

    def _judge_cover(self, rid: str, said: dict[str, Any], lo: float, name: str) -> None:
        """No more of a period is called covered than somebody watched.

        Hole by hole: each is measured by its longest possible length, so two
        short ones together prove nothing.
        """
        holes = [overlap([span], lo, self.now) for span in self._merged(self._unseen(rid, surely=True))]
        if said.get("quality") == "complete" and (hole := max(holes, default=0)) > STALE + RECOVERED:
            self.fail("a period with a hole is called complete", rid, name, round(hole))

    def _gaps(self, rid: str, lo: float) -> float:
        """Time between two maps that the journal cannot vouch for."""
        return overlap(self._merged(self._unseen(rid)), lo, self.now)

    def _judge_calendar(self, rid: str, calendar: dict[str, Any]) -> None:
        now = datetime.fromtimestamp(self.clock.time(), KYIV)
        midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
        today, month = calendar["today"], calendar["month"]
        if wall(today["start"]) != midnight.timestamp() or wall(month["start"]) != midnight.replace(day=1).timestamp():
            self.fail("a day or a month begins at the wrong time", today["start"], month["start"])
        total = sum(day["observed_duration_seconds"] for day in month["daily"])
        if abs(total - month["observed_duration_seconds"]) > len(month["daily"]) + 1:
            self.fail("the days do not add up to the month", rid, total, month["observed_duration_seconds"])
        if abs(month["daily"][-1]["observed_duration_seconds"] - today["observed_duration_seconds"]) > 1:
            self.fail("today differs from the last day of the month", rid)
        for period in (today, month):
            share = period["percentage"]
            if share is not None and (not 0 <= share <= 100 or str(share).startswith("-")):
                self.fail("an impossible share", rid, period["percentage"])
        first = self.first_data[rid]
        lo = max(first, self.now - (self.clock.time() - midnight.timestamp()))
        true, doubt = overlap(self.spans(rid), lo, self.now), self._doubt(rid, lo, self.now)
        if self.disk_trouble > 0 or self.spoiled:
            return
        self._judge_cover(rid, today, lo, "today")
        if abs(today["observed_duration_seconds"] - true) > doubt + 330:
            self.fail("wrong time under alert today", rid, today["observed_duration_seconds"], "is", round(true))
        if doubt <= RECOVERED and today["percentage"] is not None and self.now - lo > 3600:
            share = 100 * true / (self.now - lo)
            if abs(today["percentage"] - share) > 1 + 100 * RECOVERED / (self.now - lo):
                self.fail("wrong share of today", rid, today["percentage"], "is", round(share, 1))

    def _judge_days(self, rid: str, summary: dict[str, Any]) -> None:
        now = datetime.fromtimestamp(self.clock.time(), KYIV)
        since = now.timestamp() - now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
        if summary["observed_duration_seconds"] > since + 1:
            self.fail("more alert than there was day", rid, summary["observed_duration_seconds"], round(since))

    def _judge_typical(self, rid: str, typical: dict[str, Any]) -> None:
        if self._doubt(rid, self.first_data[rid], self.now) > RECOVERED or self.runs > 1:
            return
        lengths = sorted(
            end - start for start, end in self.spans(rid) if end < self.now - PUSHED and start > self.first_data[rid]
        )
        if len(lengths) != typical["count"]:
            return
        middle = (lengths[(len(lengths) - 1) // 2] + lengths[len(lengths) // 2]) / 2
        if abs(middle - typical["median_seconds"]) > PUSHED:
            self.fail("wrong usual length", rid, typical["median_seconds"], "is", round(middle))

    # -- what two versions are compared by

    async def snapshot(self) -> None:
        if not self.world.loaded:
            return
        states = {}
        for entity_id, state in self.world.entities().items():
            if not entity_id.startswith("event."):
                states[entity_id] = state.state
                for name in ("coverage", "active_alert_count", "active_threat_types", "source", "quality"):
                    if name in state.attributes:
                        states[f"{entity_id} {name}"] = str(state.attributes[name])
        for name, card in {"map": self.world.map, **self.world.nearby}.items():
            if card is not None:
                states[f"card {name}"] = repr(card.last)
        if self.plan.get("frames"):
            self.frames.append(await self._frame())
        self.snapshots.append({"minute": self.clock.minutes, "states": states})

    async def _frame(self) -> dict[str, Any]:
        """All an open card gets, and the truth of that moment."""
        world, regions = self.world, self.world.regions
        registry = entity_registry.async_get(world.hass)
        journal = {}
        for rid in regions:
            journal[rid] = {"history": await world.ask("get_history", region_id=rid, limit=1)}
            for section in ("full", "timeline", "typical"):
                data = {} if section == "full" else {"selector": section}
                journal[rid][section] = await world.ask("get_summary", region_id=rid, days=7, **data)
        alerts = self.feed.versions[-1].alerts
        true = [self.picture(self.newest, rid) for rid in regions]
        status = [
            one["level"] if one["level"] in ("red", "yellow") else "alert" if one["active"] else "quiet" for one in true
        ]
        settled = (
            self.well and world.value("binary_sensor.uap_data_stale") == "off"
            and self.now - self.feed.versions[-1].at > (self.limit() or RECOVERED)
        )
        frame = {
            "step": self.at, "now": self.clock.time() * 1000, "regions": regions,
            "states": {entity_id: state.as_dict() for entity_id, state in world.entities().items()},
            "entities": {
                entity_id: {"entity_id": entity_id, "platform": row.platform, "translation_key": row.translation_key}
                for entity_id in world.entities() if (row := registry.async_get(entity_id)) is not None
            },
            "journal": journal, "map": world.map and world.map.last,
            "nearby": {rid: card.last for rid, card in world.nearby.items()},
            "truth": {
                "settled": settled, "status": status, "map": self._levels(alerts),
                "covered": true[0]["coverage"] if self._tree_known() else None,
                "even": self._tree_known() and all(
                    self._peak(rid, alerts) == self._whole(rid, alerts) for rid in TREE if not TREE[rid].above
                ),
            },
        }
        return json.loads(json.dumps(frame, default=str))

    def _levels(self, alerts: dict[tuple[str, str], Any]) -> dict[str, int]:
        """How many oblasts and cities the legend of the map counts at each level."""
        ranks = Counter(self._peak(rid, alerts) for rid, region in TREE.items() if region.parent is None and rid != "0")
        return {name: ranks[rank] for name, rank in MAP_RANKS.items() if rank and ranks[rank] or name in ("red", "yellow")}

    def story(self) -> list[list[Any]]:
        """The trace, with every request and every map that arrived."""
        def row(at: float, *what: Any) -> list[Any]:
            return [round((at - self.clock.monotonic() + self.clock.offset) / 60, 1), *what]

        rows = [row(at, "    asks", kind) for at, kind in self.feed.requests]
        rows += [row(at, "    gets map", index, source) for at, index, source in self.feed.good]
        return sorted([*self.trace, *rows], key=lambda row: row[0])

    def result(self) -> dict[str, Any]:
        return {
            "failures": self.failures, "frames": self.frames, "trace": self.story(), "snapshots": self.snapshots,
            "events": [[rid, said["event_type"]] for _, _, rid, said in self.events],
            "notices": [[note["region"], note["kind"]] for _, note in self.world.notices],
            "hours": round(self.clock.offset / 3600, 1),
            "requests": dict(Counter(kind for _, kind in self.feed.requests)),
        }


__all__ = ["Judge"]
