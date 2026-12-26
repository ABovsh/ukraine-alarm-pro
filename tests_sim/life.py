"""One life: a list of plain steps, played on a real Home Assistant.

A life is JSON, so it can be stored, shortened, run against an old release or
compared between two versions. A step that makes no sense at its moment (cancel
an alert that is not there) is skipped, so any part of a life is a life again.
What must hold at every moment is in ``rules.py``.
"""

from __future__ import annotations

import asyncio
import copy
import json
import signal
from typing import Any

from .feed import THREATS, TREE, Alert
from .rules import Judge
from .world import DOMAIN, World, run_world

# Home Assistant looks at its entities this often while a life waits.
CHUNK = 30.0
# Seconds of processor time that one step may take.
STUCK = 90.0
TROUBLES = {
    "net": ("refused", "dark", "ok"),
    "ws": ("refused", "changed", "silent", "ok"),
    "http": ("error", "limited", "garbage", "list", "ok"),
    "siren": ("error", "limited", "garbage", "list", "ok"),
    "tree": ("error", "partial", "one_lost", "ok"),
}
DAMAGE = ("json", "list", "no_alerts", "record", "id", "twice", "lost")
NOTES_DAMAGE = ("empty", "no_flags", "no_launch_flags", "no_mig_flag", "bare_flight")


class Life(Judge):
    """Plays the steps; the rules look on after each change and each wait."""

    # -- the country

    async def do_alert(self, rid: str, kind: str = "AIR", colour: str | None = "yellow", reason: str = "") -> None:
        self.feed.declare(rid, kind, colour, reason)
        self.feed.commit()

    async def do_two_at_once(self, first: str, second: str) -> None:
        """Two declarations within one second, the first at its very start."""
        self.feed.declare(first, whole_second=True)
        since = self.feed.alerts[first, "AIR"].since
        if (second, "AIR") not in self.feed.alerts:
            self.feed.alerts[second, "AIR"] = Alert(since + 0.25, (("yellow", "", since + 0.25),))
        self.feed.commit()

    async def do_cancel(self, rid: str, kind: str = "AIR") -> None:
        self.feed.cancel(rid, kind)
        self.feed.commit()

    async def do_replace(self, rid: str, colour: str | None = "yellow") -> None:
        """The alert ends and another begins between two updates of the map."""
        self.feed.cancel(rid)
        self.feed.declare(rid, "AIR", colour)
        self.feed.commit()

    async def do_parts(self, rid: str, colour: str | None = "yellow", but: int = 0) -> None:
        """The site declares a whole region district by district, maybe not all of them."""
        children = TREE[rid].children
        for child in children[: len(children) - but]:
            self.feed.declare(child.id, "AIR", colour)
        self.feed.commit()

    async def do_all_clear(self, rid: str | None = None) -> None:
        """Every alert ends, in one region or in the country."""
        area = None if rid is None else {rid, *TREE[rid].below, *TREE[rid].above}
        for key in list(self.feed.alerts):
            if key[0] not in self.front and (area is None or key[0] in area):
                self.feed.cancel(*key)
        self.feed.commit()

    async def do_threat(self, key: str, status: str) -> None:
        self.feed.threat(key, status, "Mozdok" if key == "mig" else "")
        self.feed.commit()

    # -- troubles

    async def do_trouble(self, what: str, how: str) -> None:
        if getattr(self.feed, what) == how:
            return
        if what == "net":
            self.feed.set_net(how)
        else:
            setattr(self.feed, what, how)
        if what == "ws" and how == "refused":
            self.feed.drop()
        self.note_trouble()

    async def do_drop(self) -> None:
        self.feed.drop()
        self.note_trouble()

    async def do_mute(self) -> None:
        """The open connection stays open and says nothing more."""
        for socket in self.feed.sockets:
            socket.mute = True
        self.note_trouble()

    async def do_damage(self, how: str) -> None:
        """The next publication is damaged; a new one is made at once if asked."""
        self.feed.damage = how

    async def do_notes_damage(self, how: str) -> None:
        self.feed.notes_damage = how

    async def do_batch(self, size: int) -> None:
        """The next map shares its frame with other messages."""
        self.feed.batch = size

    async def do_late(self) -> None:
        """The next publication overtakes the one before it."""
        self.feed.late = True

    async def do_slow(self, seconds: float) -> None:
        """The map takes long to download, though within the time limit."""
        self.feed.slow_until = self.clock.monotonic() + seconds
        self.note_trouble()

    async def do_recount(self) -> None:
        self.feed.recount()
        self.recounts.append(self.clock.monotonic())
        self.note_trouble()

    async def do_disk(self, works: bool) -> None:
        self._note_disk(works)
        self.world.disk = works

    async def do_readable(self, works: bool) -> None:
        self._note_disk(works)
        self.world.readable = works

    def _note_disk(self, works: bool) -> None:
        self.disk_trouble = self.clock.monotonic()
        if not works and self.world.disk and self.world.readable:
            self.disk_began = self.disk_trouble

    async def do_spoil(self, what: str, time: str = "yesterday") -> None:
        """A saved file holds an unreadable time."""
        data = self.world.saved(what)
        if data is None:
            return
        data = copy.deepcopy(data)
        if what == "snapshot":
            data["saved_at"] = data["confirmed_at"] = time
        else:
            data["created_at"] = time
            for episode in data.get("episodes", [])[:1]:
                episode["observed_started_at"] = time
        next(row for key, row in self.world.store.items() if what in key and "beat" not in key)["data"] = data
        self.spoiled.add(what)

    async def do_skew(self, seconds: float) -> None:
        """Home Assistant's clock is set, forward or back."""
        self.clock.skew += seconds
        self.skewed = self.clock.monotonic()
        self.note_trouble()

    # -- Home Assistant

    async def do_ha_down(self, crash: bool = False) -> None:
        if self.world.hass is None:
            return
        await self.before_stop()
        await self.world.stop(crash=crash)
        self.after_stop(crash=crash)

    async def do_ha_up(self) -> None:
        if self.world.hass is not None or self.removed:
            return
        self.before_start()
        if not await self.world.start():
            self.fail("setup failed", str(self.world.entry.reason))
        self.after_start()

    async def do_reload(self) -> None:
        if not self.world.loaded:
            return
        await self.before_stop()
        self.after_stop(crash=False)
        self.before_start()
        self.changing = True
        if not await self.world.reload():
            self.fail("setup failed", "reload")
        self.after_start()

    async def do_regions(self, regions: list[str]) -> None:
        """Another choice in Configure."""
        if not self.world.loaded:
            return
        await self.before_stop()
        as_it_was: dict[str, Any] = {}

        def submitted() -> None:
            """Until now, with the form open, the integration ran as before."""
            as_it_was.update(self.__dict__, off=list(self.off), untaken=list(self.untaken))
            self.after_stop(crash=False)
            self.before_start()
            self.changing = True

        same = set(regions) == set(self.world.regions)
        chosen = await self.world.choose(regions, submitted)
        if chosen != "saved" or same:
            # Nothing was saved, or nothing new: the integration runs on.
            self.__dict__.update(as_it_was)
        self.say("form", chosen)
        if not regions:
            if chosen == "saved":
                self.fail("an empty choice was accepted")
            return
        if chosen != "saved":
            # Without a whole list, now or saved, a refusal is right: the choice would miss districts.
            if self.feed.net == "ok" and (self.feed.tree == "ok" or self._tree_known() and self.world.readable):
                self.fail("the choice of regions was refused", chosen)
            return
        if not same:
            self.after_start()
        left = {eid.split("_")[1] for eid in self.world.entities()} & set(TREE)
        if left - set(regions):
            self.fail("entities of a region no longer chosen", sorted(left - set(regions)))

    async def do_remove(self) -> None:
        """The integration is deleted."""
        if not self.world.loaded:
            return
        await self.world.remove()
        self.removed = True
        left = [key for key in self.world.store if DOMAIN in key and not key.endswith(".regions")]
        if left:
            self.fail("files left after the integration was removed", left)
        await self.world.stop()

    # -- time

    async def do_wait(self, seconds: float) -> None:
        end = self.clock.monotonic() + seconds
        while (left := end - self.clock.monotonic()) > 0:
            await asyncio.sleep(min(left, CHUNK if left < 7200 else 4 * CHUNK))
            self.look()

    async def do_during_request(self, longest: float = 900.0) -> None:
        """Wait until an HTTP map is on its way, so that the next step meets it there."""
        try:
            async with asyncio.timeout(longest):
                await self.feed.asked.wait()
        except TimeoutError:
            return
        await asyncio.sleep(0.02)

    async def do_look_closely(self) -> None:
        await self.look_closely()

    async def do_check(self) -> None:
        """Wait until all must be right, then look at everything."""
        await self.do_wait(self.until_settled())
        await self.look_closely()
        await self.snapshot()

    # -- the whole life

    async def play(self) -> dict[str, Any]:
        front = self.plan.get("front", True)
        # Declared years ago and never cancelled, as in reality.
        for rid, kind in (("9999", "AIR"), ("16", "AIR"), ("56", "ARTILLERY")) if front else ():
            self.feed.declare(rid, kind, "red")
            self.front.add(rid)
        self.feed.commit()
        if self.plan.get("saved_tree", True):
            self.world.save_tree()
        # What is so before the integration starts for the first time, with nothing saved.
        before = self.plan.get("before", [])
        steps = [*before, ["ha_up"], *self.plan["steps"]]
        for self.at, (name, *args) in enumerate(steps, -1 - len(before)):
            self.say(name, *args)
            signal.setitimer(signal.ITIMER_VIRTUAL, STUCK)
            await getattr(self, f"do_{name}")(*args)
            await asyncio.sleep(0)
            self.look()
        self.at = len(self.plan["steps"]) - 1
        if self.world.loaded:
            await self.make_peace()
            await self.do_check()
        return self.result()

    async def make_peace(self) -> None:
        """Every trouble ends, so that the last look is a strict one."""
        for what in TROUBLES:
            await self.do_trouble(what, "ok")
        if not (self.world.disk and self.world.readable):
            await self.do_disk(True)
            await self.do_readable(True)


class Stuck(Exception):
    """A step that takes no time but never ends."""


def run_life(plan: dict[str, Any]) -> dict[str, Any]:
    """Live one plan and return its failures, checks, events and story."""

    def stuck(*_args) -> None:
        raise Stuck(f"a step took more than {STUCK:.0f} s of processor time")

    life: Life | None = None

    async def scenario(world: World) -> dict[str, Any]:
        nonlocal life
        life = Life(world, plan)
        return await life.play()

    before = signal.signal(signal.SIGVTALRM, stuck)
    try:
        return run_world(scenario, plan)
    except Exception as err:
        if life is None:
            raise
        life.fail("crashed", repr(err)[:300])
        return life.result()
    finally:
        signal.setitimer(signal.ITIMER_VIRTUAL, 0)
        signal.signal(signal.SIGVTALRM, before)


def threats() -> list[str]:
    return [*THREATS, "mig"]


__all__ = ["DAMAGE", "NOTES_DAMAGE", "TROUBLES", "json", "run_life", "threats"]
