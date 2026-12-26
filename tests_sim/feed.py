"""The country's true alerts, and the three services that report them.

The truth is kept apart from every answer: an answer can be late, damaged, or
never come, and the truth does not change with it. What a region must show is
worked out here from the declared alerts alone, on purpose without one line of
the integration.
"""

from __future__ import annotations

import asyncio
import bisect
import json
import random
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import cached_property
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import aiohttp

TEXT, CLOSED = aiohttp.WSMsgType.TEXT, aiohttp.WSMsgType.CLOSED
# The official map answers from a cache measured up to 35 s behind the stream.
HTTP_LAG = 35.0
# The proxy says nothing about its delay: a minute as a rule, nearly two at times.
SIREN_LAG, SIREN_LAG_LONG = 60.0, 115.0
# A socket whose network is gone is given up after a missed heartbeat.
HEARTBEAT = 37.0
OBLAST, RAION, HROMADA = "State", "District", "Community"
SEVERITY = ("unrecognized", "air", "artillery", "urban_fights", "chemical", "nuclear")
KINDS = {
    "AIR": "air", "ARTILLERY": "artillery", "URBAN_FIGHTS": "urban_fights",
    "CHEMICAL": "chemical", "NUCLEAR": "nuclear",
}
# Country threat -> its flag, its launch flag and their times.
THREATS = {
    "ballistics": ("hasBallistics", None, "lastBallisticsUpdateTime", None),
    "strategic_aviation": (
        "hasStrategicAviation", "strategicAviationRockets",
        "lastStrategicAviationUpdateTime", "lastStrategicAviationRocketsUpdateTime",
    ),
    "tactical_aviation": (
        "hasTacticalAviation", "tacticalAviationRockets",
        "lastTacticalAviationUpdateTime", "lastTacticalAviationRocketsUpdateTime",
    ),
    "missile_carriers": ("hasBoats", "boatsRockets", "lastBoatsUpdateTime", "lastBoatsRocketsUpdateTime"),
}
NEVER = "0001-01-01T00:00:00"


class Region:
    """One region of the tree, with everything above and below it."""

    def __init__(self, rid: str, name: str, parent: Region | None) -> None:
        self.id, self.name, self.parent = rid, name, parent
        self.children: list[Region] = []
        self.above: list[str] = [parent.id, *parent.above] if parent else []

    @cached_property
    def below(self) -> list[str]:
        return [rid for child in self.children for rid in (child.id, *child.below)]

    @property
    def kind(self) -> str:
        return (OBLAST, RAION, HROMADA)[len(self.above)]


def load_tree() -> dict[str, Region]:
    tree: dict[str, Region] = {}
    path = Path(__file__).with_name("regions.json")
    for rid, name, parent in json.loads(path.read_text(encoding="utf-8")):
        region = tree[rid] = Region(rid, name, tree.get(parent))
        if region.parent:
            region.parent.children.append(region)
    return tree


TREE = load_tree()


def tree_answer(without: str | None = None, lost: str | None = None) -> dict[str, Any]:
    """The region list as the proxy serves it, without the insides of one oblast, or without one district."""

    def node(region: Region) -> dict[str, Any]:
        children = [] if region.id == without else region.children
        return {
            "regionId": region.id, "regionName": region.name, "regionType": region.kind,
            "regionChildIds": [node(child) for child in children if child.id != lost],
        }

    return {"states": [node(region) for region in TREE.values() if region.parent is None]}


@dataclass(frozen=True)
class Alert:
    """One declared alert. ``levels`` holds (colour, reason, declared at)."""

    since: float
    levels: tuple[tuple[str, str, float], ...] = ()


Alerts = dict[tuple[str, str], Alert]


@dataclass(frozen=True)
class Threat:
    status: str = "none"
    since: float | None = None
    airfield: str = ""


@dataclass(frozen=True)
class Version:
    """The truth between two changes."""

    at: float
    number: int
    alerts: Alerts
    threats: dict[str, Threat]


def covered(region: Region, declared: set[str]) -> bool:
    """Declared here or above, or in every part of the region."""
    if region.id in declared or declared.intersection(region.above):
        return True
    return bool(region.children) and all(covered(child, declared) for child in region.children)


def picture(alerts: Alerts, rid: str) -> dict[str, Any]:
    """What the entities of one region must say about these alerts."""
    region = TREE[rid]
    related = {rid, *region.above, *region.below}
    found = {key: alert for key, alert in alerts.items() if key[0] in related}
    kinds = {KINDS.get(kind, "unrecognized") for _, kind in found}
    colours, reasons = set(), set()
    for (_, kind), alert in found.items():
        if kind != "AIR":
            continue
        colours.update({colour for colour, _, _ in alert.levels} or {"unrecognized"})
        reasons.update(reason for _, reason, _ in alert.levels if reason)
    whole = {
        kind: covered(region, {r for r, k in found if KINDS.get(k, "unrecognized") == kind}) for kind in kinds
    }
    ranked = sorted(kinds, key=SEVERITY.index, reverse=True)
    return {
        "active": bool(found),
        "threat": ranked[0] if ranked else "none",
        "types": ranked,
        "level": next((c for c in ("red", "yellow", "unrecognized") if c in colours), "none"),
        "reasons": sorted(reasons),
        "since": min((alert.since for alert in found.values()), default=None),
        "count": len(found),
        "listed": sorted([rid, kind] for rid, kind in found),
        "declared_by": sorted({declared for declared, _ in found}),
        "coverage": "none" if not found else "whole" if any(whole.values()) else "partial",
        "coverage_by_type": {kind: "whole" if whole[kind] else "partial" for kind in ranked},
    }


def stamp(wall: float) -> str:
    """The site drops the zeros at the end of a fraction, and an empty fraction."""
    text = datetime.fromtimestamp(wall, UTC).strftime("%Y-%m-%dT%H:%M:%S.%f").rstrip("0").rstrip(".")
    return text + "Z"


class Reply:
    """An HTTP answer, as much of it as the integration reads."""

    def __init__(self, status: int, body: str = "", headers: dict[str, str] | None = None) -> None:
        self.status, self.headers, self._body = status, headers or {}, body

    async def json(self, **_kwargs) -> Any:
        return json.loads(self._body)

    async def text(self) -> str:
        return self._body

    def release(self) -> None:
        """Nothing to give back."""

    def raise_for_status(self) -> None:
        if self.status >= 400:
            info = SimpleNamespace(real_url="feed")
            raise aiohttp.ClientResponseError(info, (), status=self.status)


class Socket:
    """One WebSocket of the integration."""

    def __init__(self, feed: Feed) -> None:
        self.feed, self.closed, self.subscribed, self.mute = feed, False, False, False
        self.since = 0.0
        self._queue: asyncio.Queue = asyncio.Queue()
        self._last = 0.0

    async def send_str(self, text: str) -> None:
        command = json.loads(text)
        if command.get("method") == 1:
            self.subscribed, self.since = True, self.feed.clock.monotonic()
        result = {"publications": []} if command.get("method") == 6 else {}
        self._queue.put_nowait((TEXT, json.dumps({"id": command["id"], "result": result})))

    async def receive(self, timeout: float | None = None) -> Any:
        if self.closed:
            return SimpleNamespace(type=CLOSED, data=None)
        async with asyncio.timeout(timeout):
            kind, data, note = await self._queue_get()
        if note is not None and not self.closed:
            self.feed.received(*note)
        if kind is CLOSED:
            self.closed = True
        return SimpleNamespace(type=kind, data=data)

    async def _queue_get(self) -> tuple[Any, Any, Any]:
        row = await self._queue.get()
        return row if len(row) == 3 else (*row, None)

    def deliver(self, data: str, delay: float, note: tuple[Any, ...]) -> None:
        """Hand a frame over in order: one connection never reorders."""
        now = self.feed.clock.monotonic()
        self._last = max(self._last + 0.001, now + delay)

        def arrive() -> None:
            if self.feed.net != "ok":
                self.feed._missed(note[0], self)
            elif not self.closed:
                self._queue.put_nowait((TEXT, data, note))

        self.feed.later(self._last - now, arrive)

    def drop(self) -> None:
        if not self.closed:
            self._queue.put_nowait((CLOSED, None))

    async def close(self) -> None:
        if not self.closed:
            self.closed = True
            self._queue.put_nowait((CLOSED, None))


class Feed:
    """The alert service, and the session object the integration gets."""

    def __init__(self, clock: Any, plan: dict[str, Any]) -> None:
        self.clock, self.seed = clock, plan.get("seed", 0)
        # Traits: does the map carry numbers, do the parts repeat the alert of the whole.
        self.numbered = plan.get("numbered", True)
        # When a whole list of regions was last served.
        self.tree_at: float | None = None
        self.echo = plan.get("echo", False)
        self.siren_lag = plan.get("siren_lag", SIREN_LAG)
        self.net = self.ws = self.http = self.siren = self.tree = "ok"
        self.slow_until = -1.0
        # Damage waiting for the next publication, and how many messages share its frame.
        self.damage: str | None = None
        # The last publication that never came, and the connection that lost it.
        self.lost: int | None = None
        self.lost_by: Socket | None = None
        self.notes_damage: str | None = None
        self.batch = 0
        self._served: dict[str, int] = {}
        self.late = False
        self._recount = 0
        self.sockets: list[Socket] = []
        self.requests: list[tuple[float, str]] = []
        self.busy = 0
        self.asked = asyncio.Event()
        # (time, version index, source) of every usable map that reached the integration.
        self.good: list[tuple[float, int, str]] = []
        # When the HTTP answer of that time was asked for.
        self.asked_at: dict[float, float] = {}
        # The same for the country threats, with the damage of that frame.
        self.good_notes: list[tuple[float, int, str | None]] = []
        self.timers: set[asyncio.TimerHandle] = set()
        self.alerts: Alerts = {}
        self.threats = {key: Threat() for key in (*THREATS, "mig")}
        self.versions = [Version(clock.monotonic(), self._number(), {}, dict(self.threats))]
        self.changed: Callable[[], None] = lambda: None

    # -- the truth

    def _number(self) -> int:
        # Hundreds of nanoseconds since year 1, as the site counts.
        number = 639_000_000_000_000_000 + int(self.clock.monotonic() * 1e7) - self._recount
        last = self.versions[-1].number if getattr(self, "versions", None) else 0
        return number if number > last or self._recount else last + 1

    def wall(self) -> float:
        """The site's own clock; Home Assistant's may be wrong."""
        return self.clock.start + self.clock.offset

    def declare(self, rid: str, kind: str = "AIR", colour: str | None = "yellow", reason: str = "",
                whole_second: bool = False) -> None:
        """Declare an alert. A colour that rises is declared anew, with a new time."""
        now = float(int(self.wall())) if whole_second else round(self.wall(), 6)
        old = self.alerts.get((rid, kind))
        levels = ((colour, reason, now),) if colour else ()
        if old is not None and [row[:2] for row in old.levels] == [row[:2] for row in levels]:
            return
        rises = old is not None and colour == "red" and "red" not in [row[0] for row in old.levels]
        self.alerts[rid, kind] = Alert(now if old is None or rises else old.since, levels)

    def cancel(self, rid: str, kind: str = "AIR") -> None:
        self.alerts.pop((rid, kind), None)

    def threat(self, key: str, status: str, airfield: str = "") -> None:
        old = self.threats[key]
        if status == "launch" and key == "ballistics":
            status = "active"
        if old.status != status:
            begun = old.status == "none" or (status == "launch" and key != "mig")
            since = None if status == "none" else round(self.wall(), 6) if begun else old.since
            self.threats[key] = Threat(status, since, airfield or old.airfield)

    def commit(self) -> bool:
        """Make the declared state the truth and publish it."""
        last = self.versions[-1]
        if last.alerts == self.alerts and last.threats == self.threats:
            return False
        self.versions.append(
            Version(self.clock.monotonic(), self._number(), dict(self.alerts), dict(self.threats))
        )
        self.changed()
        self._publish()
        return True

    def version_at(self, moment: float) -> int:
        return max(bisect.bisect_right(self.versions, moment, key=lambda v: v.at) - 1, 0)

    def _missed(self, index: int, socket: Socket) -> None:
        """A publication that an open connection did not bring."""
        self.lost, self.lost_by = index, socket

    def recount(self) -> None:
        """The site counts its changes from a lower number."""
        self._recount += int(9e11)

    # -- what the services say

    def _records(self, index: int, *, cleared: bool = False) -> list[dict[str, Any]]:
        boxes: dict[str, list[dict[str, Any]]] = {}
        for (rid, kind), alert in self.versions[index].alerts.items():
            row = {
                "regionId": rid, "regionType": TREE[rid].kind, "type": kind,
                "lastUpdate": stamp(alert.since),
                "activeAlertLevels": [
                    {"alertLevel": colour.capitalize(), "reason": reason, "createdAt": stamp(at)}
                    for colour, reason, at in alert.levels
                ],
            }
            for box in (rid, *(TREE[rid].below if self.echo else ())):
                boxes.setdefault(box, []).append(row)
        if cleared and index:
            for rid, _ in self.versions[index - 1].alerts:
                boxes.setdefault(rid, [])
        return [
            {
                "regionId": rid, "regionType": TREE[rid].kind, "regionName": TREE[rid].name,
                "regionEngName": rid, "lastUpdate": rows[0]["lastUpdate"] if rows else "", "activeAlerts": rows,
            }
            for rid, rows in boxes.items()
        ]

    def boxes(self, index: int) -> int:
        """How many regions the map lists with an alert."""
        return sum(1 for record in self._records(index) if record["activeAlerts"])

    def _notes(self, index: int, damage: str | None) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        threats = self.versions[index].threats
        notes: dict[str, Any] = {}

        def when(threat: Threat) -> str:
            return NEVER if threat.since is None else stamp(threat.since)

        for key, (flag, launch, at, launch_at) in THREATS.items():
            threat = threats[key]
            notes[flag] = threat.status != "none"
            notes[at] = when(threat)
            if launch:
                notes[launch] = threat.status == "launch"
                notes[launch_at] = when(threat) if threat.status == "launch" else NEVER
        mig = threats["mig"]
        notes |= {
            "hasMig": mig.status != "none", "migRockets": mig.status == "launch",
            "migType": mig.airfield, "lastMigUpdateTime": when(mig),
        }
        flights = [] if mig.status == "none" else [{"type": mig.airfield, "startDate": when(mig)}]
        if damage == "empty":
            notes = {}
        elif damage == "bare_flight":
            notes, flights = {}, [{"type": flight["type"]} for flight in flights]
        elif damage == "no_mig_flag":
            notes, flights = {key: value for key, value in notes.items() if key != "hasMig"}, []
        elif damage == "no_flags":
            notes = {key: value for key, value in notes.items() if not key.startswith("has")}
        elif damage == "no_launch_flags":
            notes = {key: value for key, value in notes.items() if not key.endswith("Rockets")}
        return notes, flights

    def _map(self, index: int, damage: str | None = None, notes_damage: str | None = None) -> Any:
        records = self._records(index, cleared=True)
        if damage == "list":
            return []
        if damage == "no_alerts":
            records = None
        elif damage in ("record", "id"):
            broken = {"regionId": "22", "regionName": "", "activeAlerts": []}
            hit = next((row for row in records if row["activeAlerts"]), None)
            if hit is None:
                records.append(hit := broken)
            hit["activeAlerts" if damage == "record" else "regionId"] = None
        elif damage == "twice":
            records += [{**row, "activeAlerts": []} for row in records]
        notes, flights = self._notes(index, notes_damage)
        body = {"alerts": records, "migAlerts": flights, "mapNotifications": notes}
        if self.numbered:
            body["actionIndex"] = {"lastActionIndex": self.versions[index].number}
        return body

    def _chance(self, what: str, low: float, high: float) -> float:
        """The same moment of the same life always draws the same number."""
        moment = round(self.clock.monotonic(), 2)
        return random.Random(f"{self.seed} {what} {moment}").uniform(low, high)

    def _publish(self) -> None:
        index = len(self.versions) - 1
        damage, self.damage = self.damage, None
        notes_damage, self.notes_damage = self.notes_damage, None
        frame = json.dumps({"result": {"channel": "updateMap", "data": {
            "data": self._map(index, damage, notes_damage)}}})
        if damage == "json":
            frame = frame[: len(frame) // 2]
        usable = damage in (None, "twice")
        if damage == "lost":
            for socket in self.sockets:
                self._missed(index, socket)
            return
        together = False
        frames, old = [frame], json.dumps({"result": {"channel": "updateMap", "data": {"data": self._map(index - 1)}}})
        if self.batch and index:
            # Several messages in one frame: the map before this one, a ping, this one.
            together = self.batch > 2
            frames = [old, "{}", frame] if together else ["{}", frame]
            self.batch = 0
        if self.late and index and self.numbered and self.versions[index - 1].number < self.versions[index].number:
            # An older map overtaken by this one.
            self.late = False
            frames.append(old)
        delay = self._chance("push", 0.05, 0.5)
        for socket in self.sockets:
            if socket.closed or not socket.subscribed:
                continue
            if socket.mute or self.ws == "silent" or self.net != "ok":
                self._missed(index, socket)
                continue
            socket.deliver("\n".join(frames), delay, (index, usable, notes_damage, together))

    def received(self, index: int, usable: bool, notes_damage: str | None, together: bool) -> None:
        now = self.clock.monotonic()
        if together:
            self.good.append((now, index - 1, "websocket"))
            self.good_notes.append((now, index - 1, None))
        if usable:
            self.good.append((now, index, "websocket"))
            self.good_notes.append((now, index, notes_damage))

    # -- troubles

    def drop(self) -> None:
        for socket in self.sockets:
            socket.drop()

    def set_net(self, how: str) -> None:
        self.net = how
        if how != "ok":
            for socket in self.sockets:
                self.later(HEARTBEAT, socket.drop)

    def later(self, delay: float, call: Callable[[], None]) -> None:
        """A timer of the world: it survives the end of Home Assistant."""

        def fire() -> None:
            self.timers.discard(handle)
            call()

        handle = asyncio.get_running_loop().call_later(max(delay, 0.0), fire)
        self.timers.add(handle)

    # -- the session

    async def _travel(self, kind: str, timeout: Any) -> None:
        """The way there and back; ends in the error of a network that is gone."""
        self.requests.append((self.clock.monotonic(), kind))
        slow = self.clock.monotonic() < self.slow_until and kind in ("official", "siren")
        if self.net == "dark":
            # Nothing refuses the connection: the packets are swallowed.
            connect = getattr(timeout, "connect", None)
            await asyncio.sleep(connect or getattr(timeout, "total", None) or 30)
            raise aiohttp.ConnectionTimeoutError("no answer") if connect else TimeoutError
        await asyncio.sleep(self._chance(kind, 8, 25) if slow else self._chance(kind, 0.05, 0.6))
        if self.net != "ok":
            key = SimpleNamespace(host="feed", port=443, ssl=True)
            raise aiohttp.ClientConnectorDNSError(key, OSError(-3, "no network"))

    async def get(self, url: str, headers: dict[str, str] | None = None, timeout: Any = None, **_kwargs) -> Reply:
        if url.endswith(".com/"):
            return await self._page(timeout)
        if url.endswith("/regions"):
            return await self._region_list(timeout)
        if "mapUpdate" in url:
            return await self._map_answer("official", self.http, HTTP_LAG, headers, timeout)
        if url.endswith("/alerts"):
            return await self._map_answer("siren", self.siren, self.siren_lag, headers, timeout)
        await self._travel("other", timeout)
        return Reply(404)

    async def _page(self, timeout: Any) -> Reply:
        await self._travel("page", timeout)
        if self.ws == "refused":
            return Reply(502)
        if self.ws == "changed":
            return Reply(200, "<html>A new design</html>")
        return Reply(200, '<input id="centrifugo-token" value="t"/><input id="centrifugo-url" value="ws://feed"/>')

    async def _region_list(self, timeout: Any) -> Reply:
        await self._travel("regions", timeout)
        if self.tree == "error":
            return Reply(502)
        if self.tree == "ok":
            self.tree_at = self.clock.monotonic()
        return Reply(200, json.dumps(tree_answer(
            "22" if self.tree == "partial" else None, "124" if self.tree == "one_lost" else None)))

    async def _map_answer(self, kind: str, state: str, lag: float, headers: Any, timeout: Any) -> Reply:
        self.busy += 1
        self.asked.set()
        asked_at = self.clock.monotonic()
        try:
            # The server reads its cache when the request arrives, not when the answer does.
            index = self.version_at(self.clock.monotonic() - self._chance(f"{kind} lag", 0.3, lag))
            if kind == "siren" or not self.numbered:
                # Nobody could tell an older copy; these caches never go back.
                index = self._served[kind] = max(index, self._served.get(kind, 0))
            await self._travel(kind, timeout)
        finally:
            self.busy -= 1
            if not self.busy:
                self.asked.clear()
        if state == "error":
            return Reply(500)
        if state == "limited":
            return Reply(429, headers={"Retry-After": "120"})
        if state == "garbage":
            return Reply(200, "<html>busy</html>")
        if state == "list":
            return Reply(200, "[]" if kind == "official" else "{}")
        now = self.clock.monotonic()
        if index >= max((row[1] for row in self.good), default=0):
            self.good.append((now, index, kind))
            self.asked_at[now] = asked_at
        if kind == "official":
            body = self._map(index)
            body["mapNotifications"], body["migAlerts"] = {}, []
            return Reply(200, json.dumps(body))
        tag = f'"{index}"'
        if (headers or {}).get("If-None-Match") == tag:
            return Reply(304, headers={"ETag": tag})
        return Reply(200, json.dumps(self._records(index)), {"ETag": tag})

    async def ws_connect(self, _url: str, **_kwargs) -> Socket:
        await self._travel("ws", None)
        if self.ws == "refused":
            raise aiohttp.ClientConnectionError("refused")
        socket = Socket(self)
        self.sockets = [one for one in self.sockets if not one.closed]
        self.sockets.append(socket)
        return socket
