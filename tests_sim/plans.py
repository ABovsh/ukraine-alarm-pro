"""The author of random lives.

Most bugs users met had one shape: something happened (EVENTS) while something
was wrong (TROUBLES), and the regions stood in a certain way (STATES). Scenes go
through every pair of trouble and event in turn. A new line in one of the three
tables meets all the others by itself.
"""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

from .feed import SIREN_LAG, SIREN_LAG_LONG, THREATS, TREE

Step = list[Any]
KNOWN_BUGS = Path(__file__).with_name("known_bugs.json")

# Regions to watch: an oblast, its raion, a hromada, cities; alone and together.
CHOICES = (
    ["22", "124", "31"], ["22"], ["124"], ["1284", "124"], ["31", "27", "90"], ["27", "22", "1293"],
    ["90", "1283", "14"], ["12", "149", "564"],
)
# Ordinary days, days with 23 and 25 hours, and the last day of a month.
STARTS = (1_800_000_000, 1_800_000_000, 1_806_076_800, 1_824_825_600, 1_801_310_400)
DAMAGED_TIMES = ("yesterday", "2027-01-10T00:00:00", "2027-13-41T00:00:00+00:00")
REASONS = ("", "", "Дронова загроза", "Ракетна загроза", "Загроза балістики")


def around(rid: str) -> list[str]:
    """Regions whose alerts reach this one."""
    return [rid, *TREE[rid].above, *TREE[rid].below]


class Author:
    """Writes the steps of one life."""

    def __init__(self, seed: int) -> None:
        self.dice = random.Random(seed)
        self.seed = seed
        self.regions = list(self.dice.choice(CHOICES))

    def near(self) -> str:
        """A region that matters to the chosen ones, mostly."""
        if self.dice.random() < 0.15:
            return self.dice.choice([rid for rid in TREE if rid != "0"])
        return self.dice.choice(around(self.dice.choice(self.regions)))

    def whole(self) -> str:
        return self.dice.choice([rid for rid in TREE if TREE[rid].children and rid in {
            one for region in self.regions for one in (region, *TREE[region].above)}] or ["27"])

    def colour(self) -> str | None:
        return self.dice.choice(("yellow", "yellow", "red", "red", None))

    def pause(self, low: float, high: float) -> Step:
        return ["wait", round(self.dice.uniform(low, high), 1)]

    # -- how the regions stand

    def states(self) -> dict[str, list[Step]]:
        rid = self.dice.choice(self.regions)
        return {
            "quiet": [["all_clear"]],
            "yellow": [["alert", rid, "AIR", "yellow", "Дронова загроза"]],
            "red": [["alert", rid, "AIR", "red", "Ракетна загроза"]],
            "no colour": [["alert", rid, "AIR", None]],
            "parts": [["parts", self.whole(), "yellow", self.dice.choice((0, 1))]],
            "artillery": [["alert", rid, "ARTILLERY", None]],
            "both": [["alert", rid, "ARTILLERY", None], ["wait", 60], ["alert", rid, "AIR", "yellow"]],
            "country": [["threat", self.dice.choice(list(THREATS)), "active"], ["threat", "mig", "active"]],
            "launch": [["threat", "strategic_aviation", "active"], ["wait", 40],
                       ["threat", "strategic_aviation", "launch"], ["threat", "mig", "active"],
                       ["wait", 30], ["threat", "mig", "launch"]],
        }

    # -- what is wrong: (how it begins, how it ends)

    def troubles(self) -> dict[str, tuple[list[Step], list[Step]]]:
        def service(what: str, how: str) -> tuple[list[Step], list[Step]]:
            return [["trouble", what, how]], [["trouble", what, "ok"]]

        dice = self.dice
        gone = [["trouble", "net", dice.choice(("refused", "dark"))]]
        back = [["trouble", "net", "ok"]]
        no_stream = [["trouble", "ws", dice.choice(("refused", "changed"))]]
        stream = [["trouble", "ws", "ok"]]
        bad = dice.choice(("error", "limited", "garbage", "list"))
        return {
            "nothing": ([], []),
            "a dropped connection": ([["drop"]], []),
            "a flapping connection": ([["drop"], self.pause(5, 60), ["drop"], self.pause(5, 60), ["drop"]], []),
            "no network": (gone, back),
            "a long night without network": ([*gone, self.pause(3000, 30000)], back),
            "restarts all through an outage": (
                [*gone, *[step for _ in range(3) for step in (
                    self.pause(1000, 15000), ["ha_down"], self.pause(5, 200), ["ha_up"])]], back),
            "an outage that ends without launch flags": (
                [*gone, self.pause(1000, 4000)], [*back, ["notes_damage", "no_launch_flags"]]),
            "no stream": (no_stream, stream),
            "only the proxy": ([*no_stream, ["trouble", "http", bad], ["wait", 200]],
                               [["trouble", "http", "ok"], *stream]),
            "no source at all": ([*no_stream, ["trouble", "http", bad], ["trouble", "siren", bad]],
                                 [["trouble", "siren", "ok"], ["trouble", "http", "ok"], *stream]),
            "only the official map comes back": (
                [*no_stream, ["trouble", "http", bad], ["trouble", "siren", bad], self.pause(600, 9000)],
                [["trouble", "http", "ok"], ["wait", 700], ["trouble", "siren", "ok"], *stream]),
            "a silent stream": service("ws", "silent"),
            "a mute connection": ([["mute"]], []),
            "no map over HTTP": service("http", bad),
            "a slow map": ([["slow", 1500], ["drop"], ["during_request", 90]], []),
            "a request on its way": ([["during_request"]], []),
            "a damaged update": ([["damage", dice.choice(("json", "list", "no_alerts", "record", "id"))]], []),
            "a region listed twice": ([["damage", "twice"]], []),
            "a lost update": ([["damage", "lost"]], []),
            "updates in one frame": ([["batch", dice.choice((2, 3))]], []),
            "an overtaken update": ([["late"]], []),
            "no flags of country threats": ([["notes_damage", dice.choice(("no_flags", "empty", "no_mig_flag", "bare_flight"))]], []),
            "no launch flags": ([["notes_damage", "no_launch_flags"]], []),
            "numbers from the start": ([["recount"]], []),
            "a full disk": ([["disk", False]], [["wait", 700], ["disk", True], ["wait", 700]]),
            "a full disk before a power cut": (
                [["disk", False]],
                [["wait", 700], ["disk", True], self.pause(400, 2000), *gone, ["ha_down", True], self.pause(20, 900),
                 ["ha_up"], self.pause(100, 900), *back]),
            "an unreadable disk": ([["readable", False], ["ha_down"], ["ha_up"], ["wait", 200]],
                                   [["readable", True], ["wait", 700]]),
            "a restart": ([["ha_down"], self.pause(5, 200), ["ha_up"]], []),
            "Home Assistant is off": ([["ha_down", dice.random() < 0.4], self.pause(20, 9000)], [["ha_up"]]),
            "a power cut": ([["trouble", "net", "refused"], ["ha_down", True], self.pause(60, 9000), ["ha_up"]], back),
            "a damaged file": ([["ha_down"], ["spoil", dice.choice(("snapshot", "history")), dice.choice(DAMAGED_TIMES)],
                                ["ha_up"]], []),
            "a wrong clock": ([["skew", dice.choice((-7200, -400, 400, 7200))]], []),
            "a partial list of regions": service("tree", "partial"),
        }

    # -- what happens

    def events(self) -> dict[str, list[Step]]:
        dice, rid, whole = self.dice, self.near(), self.whole()
        mine = dice.choice(self.regions)
        other = dice.choice([one for one in CHOICES if one != self.regions])
        threat = dice.choice([*THREATS, "mig"])
        return {
            "an alert": [["alert", rid, "AIR", self.colour(), dice.choice(REASONS)]],
            "my alert": [["alert", mine, "AIR", self.colour(), dice.choice(REASONS)]],
            "red": [["alert", mine, "AIR", "yellow"], self.pause(1, 90), ["alert", mine, "AIR", "red", "Ракети"]],
            "calmer": [["alert", mine, "AIR", "red"], self.pause(1, 90), ["alert", mine, "AIR", "yellow"]],
            "a new reason": [["alert", mine, "AIR", "yellow", "Дрони"], self.pause(300, 900),
                             ["alert", mine, "AIR", "yellow", "Ракети"]],
            "all clear": [["all_clear", mine]],
            "one alert replaced by another": [["replace", mine, self.colour()]],
            "replaced, then red": [["replace", mine, dice.choice(("yellow", None))], self.pause(5, 400),
                                   ["alert", mine, "AIR", "red"]],
            "part by part": [["parts", whole, self.colour(), 0], self.pause(20, 400), ["all_clear", whole]],
            "almost all parts": [["parts", whole, "red", 1]],
            "a short alert": [["alert", mine, "AIR", "yellow"], self.pause(1, 40), ["all_clear", mine]],
            "shelling": [["alert", mine, "ARTILLERY", None], self.pause(10, 400), ["cancel", mine, "ARTILLERY"]],
            "an unknown kind": [["alert", mine, "HAIL", None], self.pause(10, 400), ["cancel", mine, "HAIL"]],
            "two at once": [["two_at_once", *dice.sample(around(self.regions[0]) * 2, 2)]],
            "the country is clear": [["all_clear"]],
            "a threat": [["threat", threat, "active"], self.pause(5, 600), ["threat", threat, "none"]],
            "a launch": [["threat", threat, "active"], self.pause(5, 200), ["threat", threat, "launch"],
                         self.pause(5, 200), ["threat", threat, "none"]],
            "another map": [["alert", dice.choice(("4", "8", "11", "13")), "AIR", self.colour()]],
            "a quiet hour": [["wait", 3700]],
            "a quiet night": [self.pause(20000, 32000)],
            "one after another": [["alert", mine, "AIR", self.colour()], self.pause(200, 1200),
                                  ["alert", dice.choice(self.regions), "AIR", self.colour()], self.pause(200, 900)],
            "a restart": [["ha_down"], self.pause(5, 100), ["ha_up"]],
            "a crash": [["ha_down", True], self.pause(5, 100), ["ha_up"]],
            "a reload": [["reload"]],
            "a reload without the stream": [
                dice.choice((["all_clear", mine], ["alert", mine, "AIR", self.colour()])), self.pause(0.8, 20),
                ["trouble", "ws", "refused"], ["reload"], self.pause(60, 400), ["trouble", "ws", "ok"]],
            "other regions": [["regions", other], self.pause(60, 400), ["regions", self.regions]],
            "one region more": [["regions", sorted({*self.regions, "31", "22"})], self.pause(5, 300),
                                ["alert", dice.choice(around("22")), "AIR", self.colour()]],
            "an empty choice": [["regions", []]],
        }

    # -- whole lives

    def plan(self, steps: list[Step]) -> dict[str, Any]:
        dice = self.dice
        before = []
        if dice.random() < 0.15:
            what, how = dice.choice((
                "net refused", "net dark", "ws refused", "ws changed", "http error", "tree error", "tree partial",
            )).split()
            before = [["trouble", what, how]]
            steps = [self.pause(60, dice.choice((600, 15000))), ["trouble", what, "ok"], *steps]
        if dice.random() < 0.1:
            steps = [*steps, ["remove"]]
        return {
            "before": before,
            "seed": self.seed, "regions": self.regions, "steps": steps, "notify": dice.random() < 0.3,
            "numbered": dice.random() < 0.9, "echo": dice.random() < 0.4, "front": dice.random() < 0.8,
            "siren_lag": dice.choice((SIREN_LAG, SIREN_LAG, SIREN_LAG_LONG)),
            "saved_tree": dice.random() < 0.85, "start": dice.choice(STARTS) + dice.randrange(0, 86400),
        }

    def scene(self, trouble: str, event: str) -> list[Step]:
        """A state, then something happens while something is wrong."""
        states = self.states()
        begin, end = self.troubles()[trouble]
        happens = self.events()[event]
        steps = [*states[self.dice.choice(list(states))], self.pause(30, 700)]
        if self.dice.random() < 0.3:
            steps.append(["check"])
        order = self.dice.random()
        if order < 0.6:
            steps += [*begin, self.pause(0, 60) if self.dice.random() < 0.7 else self.pause(60, 2500), *happens,
                      self.pause(0, 90) if self.dice.random() < 0.6 else self.pause(90, 4000), *end]
        elif order < 0.8:
            steps += [*happens, self.pause(0, 30), *begin, self.pause(0, 1500), *end]
        else:
            steps += [*begin, self.pause(0, 1500), *end, self.pause(0, 60), *happens]
        steps += [self.pause(1, 300), ["check"]]
        # What went wrong often shows only when the alert ends.
        return [*steps, ["all_clear"], self.pause(30, 600)] if self.dice.random() < 0.4 else steps


def scene_life(seed: int) -> dict[str, Any]:
    """A few scenes in a row; seed after seed they meet every pair."""
    author = Author(seed)
    troubles, events = list(author.troubles()), list(author.events())
    pairs = len(troubles) * len(events)
    steps: list[Step] = [author.pause(20, 900)]
    for number in range(4):
        # A stride with no common factor walks through every pair before it repeats one.
        pair = (seed * 4 + number) * 379 % pairs
        steps += author.scene(troubles[pair // len(events)], events[pair % len(events)])
    return author.plan(steps)


def free_life(seed: int) -> dict[str, Any]:
    """Anything after anything, for a day or more."""
    author = Author(seed)
    dice = author.dice
    steps: list[Step] = [author.pause(1, 600)]
    for _ in range(dice.randrange(8, 24)):
        if dice.random() < 0.45:
            begin, end = dice.choice(list(author.troubles().values()))
            steps += [*begin, author.pause(1, dice.choice((60, 900, 6000))), *end]
        steps += dice.choice(list(author.events().values()))
        steps.append(author.pause(1, dice.choice((20, 400, 3000, 12000))))
        if dice.random() < 0.2:
            steps.append(["check"])
    if dice.random() < 0.35:
        steps += [["wait", dice.choice((30000, 90000))], ["check"]]
    return author.plan(steps)


def calm_life(seed: int) -> dict[str, Any]:
    """Alerts come and go, and nothing is ever wrong: every number must be exact."""
    author = Author(seed)
    dice = author.dice
    steps: list[Step] = []
    for _ in range(dice.randrange(10, 30)):
        mine = dice.choice(author.regions)
        steps += [["alert", mine, "AIR", author.colour(), dice.choice(REASONS)], author.pause(200, 6000),
                  ["all_clear", mine], author.pause(30, 9000)]
    if dice.random() < 0.5:
        steps += [["ha_down"], author.pause(10, 700), ["ha_up"], ["wait", 200]]
    return author.plan([*steps, ["check"], ["wait", 90000], ["check"]])


def random_life(seed: int) -> dict[str, Any]:
    if seed % 10 == 9:
        return calm_life(seed)
    return free_life(seed) if seed % 5 == 4 else scene_life(seed)


def remixed_life(seed: int) -> dict[str, Any]:
    """Two past bugs in one life, their waits varied: bugs come in clusters."""
    dice = random.Random(seed)
    # Until the list is whole again, up to a day later, a district that it lacks is rightly missed.
    bugs = [
        bug["life"] for bug in json.loads(KNOWN_BUGS.read_text(encoding="utf-8"))
        if "life" in bug and ["trouble", "tree", "one_lost"] not in bug["life"]["steps"]
    ]
    first, second = dice.sample(bugs, 2)
    steps: list[Step] = []
    for name, *args in [*first["steps"], ["wait", 300], *second["steps"]]:
        if name == "wait":
            args = [round(args[0] * dice.choice((0.5, 0.9, 1, 1, 1.2, 3)), 1)]
        if dice.random() > 0.05:
            steps.append([name, *args])
    author = Author(seed)
    author.regions = list(first["regions"])
    return author.plan([*steps, ["check"]])


__all__ = ["KNOWN_BUGS", "random_life", "remixed_life"]
