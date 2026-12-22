"""Snapshot model and threat resolution."""

from __future__ import annotations

import logging
from collections.abc import Iterable, Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from enum import Enum
from functools import cached_property
from typing import Any

_LOGGER = logging.getLogger(__name__)


class ThreatLevel(Enum):
    """Alert threat levels, ordered by ascending severity."""

    NONE = "none"
    # not "unknown": that string is HA's reserved STATE_UNKNOWN sentinel and
    # would make a real unrecognized-type alert look like "no data yet"
    UNKNOWN = "unrecognized"
    AIR = "air"
    ARTILLERY = "artillery"
    URBAN_FIGHTS = "urban_fights"
    CHEMICAL = "chemical"
    NUCLEAR = "nuclear"


_SEVERITY = {level: i for i, level in enumerate(ThreatLevel)}

_TYPE_MAP = {
    "AIR": ThreatLevel.AIR,
    "ARTILLERY": ThreatLevel.ARTILLERY,
    "URBAN_FIGHTS": ThreatLevel.URBAN_FIGHTS,
    "CHEMICAL": ThreatLevel.CHEMICAL,
    "NUCLEAR": ThreatLevel.NUCLEAR,
}

# An unrecognized type ranks below AIR, so on the enum sensor a concurrent
# air-raid alert masks it (the binary sensor and the attributes still show it).
# Warn once per new type so it gets mapped instead of sitting there unnoticed.
_WARNED_TYPES: set[str] = set()


def _warn_unrecognized(alert_type: str) -> None:
    if alert_type in _WARNED_TYPES:
        return
    _WARNED_TYPES.add(alert_type)
    _LOGGER.warning(
        "Unrecognized alert type %r from the alert feed — reported as "
        "'unrecognized'. Please report it so it can be mapped",
        alert_type,
    )


@dataclass(frozen=True, order=True)
class AlertLevel:
    """One active level; timestamps are kept off recorded entity attributes."""

    level: str
    reason: str = ""
    created_at: str = ""


def parse_alert_levels(raw: Any, *, stored: bool = False) -> tuple[AlertLevel, ...]:
    """Normalize the additive feed field, including old snapshots without it."""
    if not isinstance(raw, (list, tuple)):
        return ()
    levels = set()
    for item in raw:
        if not isinstance(item, dict):
            continue
        level = item.get("level" if stored else "alertLevel")
        if not isinstance(level, str) or not level.strip():
            continue
        reason = item.get("reason")
        stamp = item.get("created_at" if stored else "createdAt")
        levels.add(AlertLevel(
            level=level.strip().lower(),
            reason=reason.strip() if isinstance(reason, str) else "",
            created_at=stamp if isinstance(stamp, str) else "",
        ))
    return tuple(sorted(levels))


@dataclass(frozen=True)
class Alert:
    """One active alert, as declared by `region_id`.

    An affected region repeats its ancestor's alert verbatim, so the declaring
    region — not the region the alert was found under — is what identifies it.
    """

    type: str
    last_update: str
    region_id: str = ""
    region_type: str = ""
    levels: tuple[AlertLevel, ...] = ()

    @property
    def threat(self) -> ThreatLevel:
        level = _TYPE_MAP.get(self.type)
        if level is None:
            _warn_unrecognized(self.type)
            return ThreatLevel.UNKNOWN
        return level


@dataclass(frozen=True)
class MigState:
    """MiG-31K activity on the official map: none, takeoff or launch (Kinzhal)."""

    status: str = "none"
    airfield: str = ""
    since: str = ""


_MIG_AIRFIELDS = {"Savasleika": "savasleika", "Mozdok": "mozdok"}


def parse_mig(raw: Any) -> MigState | None:
    """Read a confirmed MiG status from the feed."""
    mig, launch_known = _parse_mig(raw)
    return mig if launch_known else None


def _parse_mig(raw: Any) -> tuple[MigState | None, bool]:
    """Read the MiG fields and whether the status is certain from this frame alone.

    Only the WebSocket feed carries them. Damage here must never cost the alert
    map, and must never read as a confirmed "no MiG" either.
    """
    alerts = raw.get("migAlerts") if isinstance(raw, dict) else None
    if not isinstance(alerts, list):
        return None, False
    notes = raw.get("mapNotifications")
    notes = notes if isinstance(notes, dict) else {}
    if not alerts:
        has_mig = notes.get("hasMig")
        if not isinstance(has_mig, bool):
            # No flag is no evidence: reading it as "no MiG" ended an ongoing
            # flight and announced it again on the next complete frame.
            return None, False
        if not has_mig:
            return MigState(), True
    rockets = notes.get("migRockets")
    launch_known = isinstance(rockets, bool)
    first = alerts[0] if alerts and isinstance(alerts[0], dict) else {}
    if not launch_known and not (first or notes.get("hasMig") is True):
        return None, False
    kind = first.get("type", notes.get("migType"))
    stamp = first.get("startDate", notes.get("lastMigUpdateTime"))
    # The feed marks "no time" with .NET's zero date.
    since = stamp if isinstance(stamp, str) and not stamp.startswith("0001-") else ""
    mig = MigState(
        status="launch" if rockets is True else "takeoff",
        airfield=_MIG_AIRFIELDS.get(kind, "unknown") if isinstance(kind, str) else "unknown",
        since=since,
    )
    return mig, launch_known


@dataclass(frozen=True)
class CountryThreat:
    """One country-wide threat on the official map: none, active or launch."""

    status: str = "none"
    since: str = ""


# Sensor key -> the feed's flag, its launch flag and their update stamps.
# Ballistics has no separate launch flag.
COUNTRY_THREATS: dict[str, tuple[str, str | None, str, str | None]] = {
    "ballistics": ("hasBallistics", None, "lastBallisticsUpdateTime", None),
    "strategic_aviation": (
        "hasStrategicAviation",
        "strategicAviationRockets",
        "lastStrategicAviationUpdateTime",
        "lastStrategicAviationRocketsUpdateTime",
    ),
    "tactical_aviation": (
        "hasTacticalAviation",
        "tacticalAviationRockets",
        "lastTacticalAviationUpdateTime",
        "lastTacticalAviationRocketsUpdateTime",
    ),
    "missile_carriers": (
        "hasBoats",
        "boatsRockets",
        "lastBoatsUpdateTime",
        "lastBoatsRocketsUpdateTime",
    ),
}


def _stamp(value: Any) -> str:
    # The feed marks "no time" with .NET's zero date.
    return value if isinstance(value, str) and not value.startswith("0001-") else ""


def parse_country(raw: Any) -> dict[str, CountryThreat] | None:
    """Read the country-wide threats; None means the feed says nothing about them.

    Only the WebSocket feed carries `mapNotifications`. As with the MiG, a
    launch flag counts only together with its threat. A missing or malformed
    threat flag is unknown, not an all clear; so is an active threat whose
    launch flag is missing. An empty object leaves every threat unknown.
    """
    notes = raw.get("mapNotifications") if isinstance(raw, dict) else None
    if not isinstance(notes, dict):
        return None
    threats = {}
    for key, (flag, rockets, stamp, rockets_stamp) in COUNTRY_THREATS.items():
        if notes.get(flag) is False:
            threats[key] = CountryThreat()
        elif notes.get(flag) is not True:
            continue
        elif rockets and not isinstance(notes.get(rockets), bool):
            continue  # Active, launch unknown: not a downgrade from a launch.
        elif rockets and notes.get(rockets) is True:
            threats[key] = CountryThreat(
                "launch", _stamp(notes.get(rockets_stamp)) or _stamp(notes.get(stamp))
            )
        else:
            threats[key] = CountryThreat("active", _stamp(notes.get(stamp)))
    return threats


@dataclass
class Snapshot:
    """Active alerts across all regions at one point in time."""

    regions: dict[str, list[Alert]] = field(default_factory=dict)
    # Region names as the feed spells them, for display in attributes. Both
    # transports carry them, so no separate region-tree request is needed.
    names: dict[str, str] = field(default_factory=dict)
    # None: this feed carries no MiG data (polling, a restored map).
    mig: MigState | None = None
    # None: this feed carries no country-wide threats (polling, a restored map).
    country: dict[str, CountryThreat] | None = None
    # A flight can be visible before its launch flag is available in this frame.
    mig_launch_known: bool = True
    # The official feed's number of the last change on the map; it only grows.
    # None: no number (the proxy, a restored map). Not part of the content.
    order: int | None = field(default=None, compare=False)

    @property
    def active_region_count(self) -> int:
        return sum(1 for alerts in self.regions.values() if alerts)

    @cached_property
    def active(self) -> dict[str, frozenset[Alert]]:
        """Comparable view of what is actually in alert.

        The two feeds describe the same map differently — the WebSocket may
        spell out regions it just cleared, the polling endpoint omits them, and
        neither guarantees an order — so only this view is safe to compare.
        """
        return {
            rid: frozenset(alerts) for rid, alerts in self.regions.items() if alerts
        }

    @cached_property
    def signature(self) -> dict[str, frozenset[tuple]]:
        """Content only, computed once: receipt/level clocks are diagnostics."""
        return {
            rid: frozenset((a.type, declared_at(a) or a.last_update, a.region_id, a.region_type,
                            tuple(sorted({(level.level, level.reason) for level in a.levels}))) for a in alerts)
            for rid, alerts in self.regions.items() if alerts
        }


def _region_id(raw: Any, *, where: str) -> str:
    """A usable region id as text; anything else rejects the snapshot."""
    # bool is an int subclass: True would otherwise become the region "True".
    if isinstance(raw, bool) or not isinstance(raw, (str, int)):
        raise ValueError(f"{where}: unusable region id ({type(raw).__name__})")  # noqa: TRY004
    text = str(raw).strip()
    if not text:
        raise ValueError(f"{where}: empty region id")
    return text


def _parse_alert(raw: Any, container: str, *, where: str) -> Alert:
    if not isinstance(raw, dict):
        raise ValueError(f"{where}: alert is {type(raw).__name__}, not an object")  # noqa: TRY004
    alert_type = raw.get("type")
    if alert_type is None:
        alert_type = ""
    if not isinstance(alert_type, str):
        raise ValueError(f"{where}: unusable alert type ({type(alert_type).__name__})")  # noqa: TRY004
    declaring = raw.get("regionId")
    stamp = raw.get("lastUpdate")
    region_type = raw.get("regionType")
    return Alert(
        # Missing or blank still means an active alert of unknown kind.
        type=alert_type.strip(),
        # An unusable stamp keeps the alert, with its declaration time unknown.
        last_update=stamp if isinstance(stamp, str) else "",
        # An alert with no region of its own was declared by its container.
        region_id=(
            container
            if declaring is None or declaring == ""
            else _region_id(declaring, where=where)
        ),
        region_type=region_type if isinstance(region_type, str) else "",
        levels=parse_alert_levels(raw.get("activeAlertLevels")),
    )


def _parse_order(raw: Any) -> int | None:
    """The map's order number; damage here must never cost the alert map."""
    index = raw.get("actionIndex") if isinstance(raw, dict) else None
    number = index.get("lastActionIndex") if isinstance(index, dict) else None
    if isinstance(number, bool) or not isinstance(number, int) or number <= 0:
        return None
    return number


def parse_alert_payload(raw: dict[str, Any] | list[dict[str, Any]]) -> Snapshot:
    """Normalize a WS publication ({"alerts": [...]}) or poll response ([...]).

    Raises ValueError on anything else. An unrecognized payload must never be
    read as "no alerts anywhere": that would silently clear every region — the
    one failure mode this integration cannot afford. The transports turn this
    into a TransportError, which reconnects or degrades instead.

    The feeds send full snapshots, so one damaged record rejects the whole
    snapshot: skipping it, or reading its alerts as `[]`, would clear the
    regions it covers. Errors name the position, never the payload itself.
    """
    items = raw.get("alerts") if isinstance(raw, dict) else raw
    if not isinstance(items, list):
        # ValueError, not TypeError: the transports already map it onto a
        # TransportError, which is the behavior every caller relies on.
        raise ValueError(  # noqa: TRY004
            f"unrecognized alert payload: {type(raw).__name__}"
        )
    regions: dict[str, list[Alert]] = {}
    names: dict[str, str] = {}
    for index, region in enumerate(items):
        where = f"record {index}"
        if not isinstance(region, dict):
            raise ValueError(  # noqa: TRY004
                f"{where} is {type(region).__name__}, not an object"
            )
        region_id = _region_id(region.get("regionId"), where=where)
        active = region.get("activeAlerts")
        if not isinstance(active, list):
            raise ValueError(  # noqa: TRY004
                f"{where}: activeAlerts is {type(active).__name__}, not a list"
            )
        name = region.get("regionName")
        if isinstance(name, str) and name:
            names[region_id] = name
        # A region listed twice keeps the alerts of both records: a later
        # empty duplicate must never erase a declared alert. Identical
        # declarations collapse when the region's alerts are read.
        regions.setdefault(region_id, []).extend(
            _parse_alert(alert, region_id, where=f"{where} alert {i}")
            for i, alert in enumerate(active)
        )
    mig, mig_launch_known = _parse_mig(raw)
    return Snapshot(
        regions=regions,
        names=names,
        mig=mig,
        country=parse_country(raw),
        mig_launch_known=mig_launch_known,
        order=_parse_order(raw),
    )


# Sorts an unparsable stamp oldest rather than dropping the alert.
_UNDATED = datetime.min.replace(tzinfo=UTC)


def declared_at(alert: Alert) -> datetime | None:
    """When the alert was declared, or None if the feed's stamp is unusable.

    Never compare these stamps as text: the feed mixes whole-second and
    microsecond precision within the same second, and "Z" sorts after ".", so
    the alert declared at the top of the second would rank as the newer one.
    """
    try:
        parsed = datetime.fromisoformat(alert.last_update)
    except (TypeError, ValueError):
        return None
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=UTC)


def region_alerts(
    snap: Snapshot,
    region_id: str,
    ancestors: Iterable[str] = (),
    descendants: Iterable[str] = (),
) -> list[Alert]:
    """Alerts affecting a region, deduplicated, newest declaration first.

    Alerts are published at whichever administrative level they were declared
    at, so a region is affected by its own alerts, by an ancestor's (an
    oblast-wide raid) *and* by a descendant's (one raion of the oblast under
    fire). One declared alert reaches a region through every descendant that
    repeats it, so the key is the *declaring* region: keying on the region it
    was found under counted a single raion-wide raid once per hromada below it.
    """
    merged: dict[tuple[str, str, datetime | str], Alert] = {}
    for rid in [region_id, *ancestors, *descendants]:
        for alert in snap.regions.get(rid, []):
            key = (alert.region_id, alert.type, declared_at(alert) or alert.last_update)
            if previous := merged.get(key):
                # An inherited copy can carry additional active levels. Keep
                # the union until the next full snapshot removes them, so an
                # iteration-order accident cannot hide a red alert.
                alert = replace(
                    alert,
                    levels=tuple(sorted(set(previous.levels) | set(alert.levels))),
                    region_type=max(previous.region_type, alert.region_type),
                )
            merged[key] = alert
    found = list(merged.values())
    # Newest first: the attribute list is capped, and a raid that just started
    # is what the cap must never drop.
    found.sort(
        key=lambda a: (declared_at(a) or _UNDATED, a.region_id, a.type, a.last_update),
        reverse=True,
    )
    return found


def region_threat(
    snap: Snapshot,
    region_id: str,
    ancestors: Iterable[str] = (),
    descendants: Iterable[str] = (),
) -> ThreatLevel:
    """Highest active threat for a region, from any administrative level."""
    found = region_alerts(snap, region_id, ancestors, descendants)
    if not found:
        return ThreatLevel.NONE
    return max((alert.threat for alert in found), key=_SEVERITY.__getitem__)


def threat_types(found: list[Alert]) -> list[str]:
    """Distinct threat types among alerts, most severe first."""
    uniq = {alert.threat for alert in found}
    return [
        level.value
        for level in sorted(uniq, key=_SEVERITY.__getitem__, reverse=True)
        if level is not ThreatLevel.NONE
    ]


AIR_LEVEL_OPTIONS = ("none", "yellow", "red", "unrecognized")


def air_alert_levels(found: list[Alert]) -> list[str]:
    """Distinct air levels, highest known first; other threat types stay separate."""
    levels = set()
    for alert in found:
        if alert.type != "AIR":
            continue
        if not alert.levels:
            levels.add("unrecognized")
        for level in alert.levels:
            levels.add(level.level if level.level in ("red", "yellow") else "unrecognized")
    return [level for level in ("red", "yellow", "unrecognized") if level in levels]


# Attributes land in the recorder on every state write; bounded like the alerts.
MAX_AFFECTED_REGIONS = 25

COVERAGE_NONE = "none"
COVERAGE_WHOLE = "whole"
COVERAGE_PARTIAL = "partial"
COVERAGE_UNRECOGNIZED = "unrecognized"
# An alert of unknown relation might cover the whole region, so it outranks
# partial — but a declaration that is known to cover it all settles it.
_COVERAGE_RANK = {
    COVERAGE_PARTIAL: 1,
    COVERAGE_UNRECOGNIZED: 2,
    COVERAGE_WHOLE: 3,
}


@dataclass(frozen=True)
class RegionView:
    """Everything the region entities show, computed once per map change.

    Immutable, holding no reference to the snapshot's mutable lists.
    """

    alerts: tuple[Alert, ...] = ()
    threat: ThreatLevel = ThreatLevel.NONE
    threat_types: tuple[str, ...] = ()
    started: datetime | None = None
    air_levels: tuple[str, ...] = ()
    air_reasons: tuple[str, ...] = ()
    # Whole/partial coverage explains the alert state; it never filters it.
    coverage: str = COVERAGE_NONE
    coverage_by_type: dict[str, str] = field(default_factory=dict)
    affected_regions: tuple[dict[str, str], ...] = ()
    affected_region_count: int = 0


def _coverage(alert: Alert, own: set[str], below: set[str]) -> str:
    if alert.region_id in own:
        return COVERAGE_WHOLE
    if alert.region_id in below:
        return COVERAGE_PARTIAL
    return COVERAGE_UNRECOGNIZED


def fully_covered(
    region_id: str, declared: AbstractSet[str], children: Mapping[str, Sequence[str]]
) -> bool:
    """The region declared it, or every region directly below is fully covered.

    The official map publishes an oblast-wide alert as one alert per raion.
    """
    if region_id in declared:
        return True
    below = children.get(region_id)
    return bool(below) and all(fully_covered(rid, declared, children) for rid in below)


def region_view(
    snap: Snapshot,
    region_id: str,
    ancestors: Iterable[str] = (),
    descendants: Iterable[str] = (),
    children: Mapping[str, Sequence[str]] | None = None,
) -> RegionView:
    """The one aggregation of a region's alerts every entity reads from.

    Coverage is "whole" when the region itself or an ancestor declared an
    active alert — a hromada repeating it does not make it partial — or when
    alerts of one type together cover every region below (known only with
    `children`). It is "partial" when only some descendants declared one.
    It does not say where the user is.
    """
    ancestors = tuple(ancestors)
    descendants = tuple(descendants)
    found = region_alerts(snap, region_id, ancestors, descendants)
    if not found:
        return RegionView()
    stamps = [d for alert in found if (d := declared_at(alert)) is not None]
    own = {region_id, *ancestors}
    below = set(descendants) - own
    by_type: dict[ThreatLevel, str] = {}
    for alert in found:
        cov = _coverage(alert, own, below)
        if _COVERAGE_RANK[cov] > _COVERAGE_RANK.get(by_type.get(alert.threat, ""), 0):
            by_type[alert.threat] = cov
    if children:
        for threat, cov in by_type.items():
            if cov != COVERAGE_WHOLE and fully_covered(
                region_id, {a.region_id for a in found if a.threat is threat}, children
            ):
                by_type[threat] = COVERAGE_WHOLE
    declaring = {alert.region_id for alert in found}
    affected = sorted(
        ({"region_id": rid, "region_name": snap.names.get(rid, "")} for rid in declaring),
        key=lambda item: (item["region_name"], item["region_id"]),
    )
    return RegionView(
        alerts=tuple(found),
        threat=max((alert.threat for alert in found), key=_SEVERITY.__getitem__),
        threat_types=tuple(threat_types(found)),
        started=min(stamps, default=None),
        air_levels=tuple(air_alert_levels(found)),
        air_reasons=tuple(sorted({
            level.reason
            for alert in found
            if alert.type == "AIR"
            for level in alert.levels
            if level.reason
        })),
        coverage=max(by_type.values(), key=_COVERAGE_RANK.__getitem__),
        coverage_by_type={
            level.value: by_type[level]
            for level in sorted(by_type, key=_SEVERITY.__getitem__, reverse=True)
        },
        affected_regions=tuple(affected[:MAX_AFFECTED_REGIONS]),
        affected_region_count=len(affected),
    )
