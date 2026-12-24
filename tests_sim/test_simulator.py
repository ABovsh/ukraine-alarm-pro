"""The simulated service must answer as the real one did, and every trouble must change something."""

from __future__ import annotations

import asyncio
import json
from math import gcd
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from tests_sim.feed import TREE, Feed, picture, tree_answer
from tests_sim.life import DAMAGE, NOTES_DAMAGE, Life
from tests_sim.plans import Author, random_life
from tests_sim.world import Clock

FIXTURES = Path(__file__).parents[1] / "tests" / "fixtures"


async def country(**plan: Any) -> Feed:
    feed = Feed(Clock(), plan)
    for rid, kind, colour in (("31", "AIR", "yellow"), ("22", "AIR", "red"), ("1313", "ARTILLERY", None)):
        feed.clock.offset += 60
        feed.declare(rid, kind, colour, "Дрони" if colour else "")
        feed.commit()
    feed.threat("mig", "active", "Mozdok")
    feed.threat("strategic_aviation", "launch")
    feed.commit()
    return feed


def shape(value: Any) -> Any:
    """The keys and types of an answer, whatever its values."""
    if isinstance(value, dict):
        return {key: shape(one) for key, one in value.items()}
    if isinstance(value, list):
        return [shape(value[0])] if value else []
    return type(value).__name__


def longest(records: list[dict[str, Any]]) -> dict[str, Any]:
    return next(row for row in records if row["activeAlerts"] and row["activeAlerts"][0]["activeAlertLevels"])


@pytest.mark.parametrize("name", ["map_update_official", "air_levels_ws", "air_levels_poll"])
async def test_a_record_has_the_shape_of_a_recorded_one(name: str) -> None:
    recorded = json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))
    recorded = recorded if isinstance(recorded, list) else recorded["alerts"]
    feed = await country()
    assert shape(longest(feed._records(len(feed.versions) - 1))) == shape(longest(recorded))


async def test_the_map_and_its_number_have_the_names_of_the_recorded_one() -> None:
    recorded = json.loads((FIXTURES / "map_update_official.json").read_text(encoding="utf-8"))
    feed = await country()
    body = feed._map(len(feed.versions) - 1)
    assert body.keys() <= recorded.keys()
    assert body["actionIndex"].keys() <= recorded["actionIndex"].keys()


@pytest.mark.parametrize("how", [None, *DAMAGE, *NOTES_DAMAGE])
async def test_every_damage_changes_the_frame(how: str | None) -> None:
    async def frame(damage: str | None) -> str | None:
        feed = await country()
        heard: list[str] = []
        feed.sockets = [SimpleNamespace(
            closed=False, subscribed=True, mute=False, deliver=lambda text, *_: heard.append(text),
        )]
        feed.damage = damage if damage in DAMAGE else None
        feed.notes_damage = damage if damage in NOTES_DAMAGE else None
        feed.clock.offset += 60
        feed.cancel("31")
        feed.commit()
        await asyncio.sleep(0)
        return heard[0] if heard else None

    whole, damaged = await frame(None), await frame(how)
    assert (whole == damaged) == (how is None)


def test_a_partial_list_has_lost_the_districts_of_one_oblast() -> None:
    def inside(answer: dict[str, Any]) -> int:
        return next(len(row["regionChildIds"]) for row in answer["states"] if row["regionId"] == "22")

    assert inside(tree_answer()) == len(TREE["22"].children) > 0
    assert inside(tree_answer("22")) == 0


async def test_the_truth_about_a_region_by_hand() -> None:
    feed = await country()
    alerts = feed.versions[-1].alerts
    kharkiv, city, lviv = picture(alerts, "22"), picture(alerts, "31"), picture(alerts, "27")
    assert (kharkiv["threat"], kharkiv["level"], kharkiv["coverage"], kharkiv["count"]) == ("artillery", "red", "whole", 2)
    assert kharkiv["coverage_by_type"] == {"artillery": "partial", "air": "whole"}
    assert (city["threat"], city["level"], city["reasons"]) == ("air", "yellow", ["Дрони"])
    assert not lviv["active"]


def test_an_alert_in_every_district_covers_the_oblast() -> None:
    feed = Feed(Clock(), {})
    for child in TREE["22"].children:
        assert picture(feed.alerts, "22")["coverage"] != "whole"
        feed.declare(child.id, "AIR", "yellow")
    assert picture(feed.alerts, "22")["coverage"] == "whole"


def test_scenes_meet_every_pair_of_trouble_and_event() -> None:
    author = Author(0)
    assert gcd(379, len(author.troubles()) * len(author.events())) == 1


def test_every_step_of_a_random_life_is_known() -> None:
    names = {step[0] for seed in range(300) for step in random_life(seed)["steps"]}
    assert names
    assert not [name for name in names if not hasattr(Life, f"do_{name}")]
