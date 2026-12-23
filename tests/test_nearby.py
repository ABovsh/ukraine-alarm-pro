"""Alerts in the districts around the card's region: shown while it is quiet, never recorded."""

import re
from collections import defaultdict
from datetime import timedelta
from pathlib import Path

import pytest
from homeassistant.util import dt as dt_util
from test_country_map import _no_message, _read
from test_entities import _setup

from custom_components.ukraine_alarm_pro.api.errors import TransportError
from custom_components.ukraine_alarm_pro.const import DOMAIN
from custom_components.ukraine_alarm_pro.country_map import nearby_payload
from custom_components.ukraine_alarm_pro.models import parse_alert_payload
from custom_components.ukraine_alarm_pro.neighbours import NEIGHBOURS
from custom_components.ukraine_alarm_pro.regions import (
    REGION_CACHE_KEY,
    validate_region_tree,
)

COMMAND = f"{DOMAIN}/nearby/subscribe"
CARD = (Path(__file__).parent.parent / f"custom_components/{DOMAIN}/frontend/ukraine-alarm-pro-card.js").read_text()
# Top-level cities and the district each of them lies in; Kyiv has no such district.
CITIES = {"564": "149", "926": "98", "1293": "124"}
KYIV_BORDERS = ("216", "217", "222", "225", "227", "242")
NOW = dt_util.parse_datetime("2026-12-17T12:00:00+00:00")
TREE = {"states": [
    {"regionId": "14", "regionName": "Київська область", "regionChildIds": [
        {"regionId": "74", "regionName": "Вишгородський район"},
        {"regionId": "75", "regionName": "Бучанський район", "regionChildIds": [
            {"regionId": "703", "regionName": "Вишнева громада"},
            {"regionId": "704", "regionName": "Ірпінська громада"}]},
        {"regionId": "76", "regionName": "Обухівський район"},
        {"regionId": "73", "regionName": "Білоцерківський район"}]},
    {"regionId": "10", "regionName": "Житомирська область", "regionChildIds": [
        {"regionId": "59", "regionName": "Житомирський район"}]},
    {"regionId": "31", "regionName": "м. Київ"},
]}
FLAT = validate_region_tree(TREE)


def _table(name):
    block = CARD[CARD.index(f"const {name} = {{"):]
    return block[:block.index("\n};")]


def _from_geometry():
    """Regions that share a drawn border, the districts first, whole oblasts where there are none."""
    shapes = dict(re.findall(r'(\d+): "([-\d /]+)"', _table("MAP_DISTRICTS")))
    split = set(re.findall(r"\n  (\d+): \{", _table("MAP_DISTRICTS")))
    shapes |= {rid: shape for rid, shape in re.findall(r'(\d+): "([-\d /]+)"', _table("MAP_OBLASTS")) if rid not in split}
    owners = defaultdict(set)
    for rid, shape in shapes.items():
        for number in map(int, re.split("[ /]", shape)):
            owners[str(number if number >= 0 else ~number)].add(rid)
    found = defaultdict(set)
    for rids in owners.values():
        for rid in rids:
            found[rid] |= rids - {rid}
    around = {city: {district} | found[district] for city, district in CITIES.items()}
    around["31"] = set().union(*(owners[border] for border in KYIV_BORDERS))
    for city, rids in around.items():
        found[city] = set(rids)
        for rid in rids:
            found[rid].add(city)
    return dict(found)


def test_the_table_matches_the_borders_the_card_draws():
    assert {rid: set(others) for rid, others in NEIGHBOURS.items()} == _from_geometry()
    assert len(NEIGHBOURS) == 122 + 4 + 1
    assert len(NEIGHBOURS["31"]) == 6
    assert all(rid in NEIGHBOURS[other] for rid, others in NEIGHBOURS.items() for other in others)


def _snap(*alerts):
    """(region, minutes ago or a raw stamp, level[, type]) as one map."""
    regions = {}
    for rid, ago, level, *kind in alerts:
        stamp = ago if isinstance(ago, str) else (NOW - timedelta(minutes=ago)).isoformat()
        regions.setdefault(rid, []).append({
            "type": kind[0] if kind else "AIR", "lastUpdate": stamp,
            "activeAlertLevels": [{"alertLevel": level}] if level else []})
    return parse_alert_payload([{"regionId": rid, "activeAlerts": found} for rid, found in regions.items()])


def _near(region_id, *alerts):
    return [(item["id"], item["level"]) for item in nearby_payload(_snap(*alerts), FLAT, region_id, NOW)["nearby"]]


def test_a_city_sees_the_districts_around_it_newest_first():
    snap = _snap(("74", 52, "Yellow"), ("76", 8, "Red"), ("73", 5, "Red"))
    # 73 does not touch the city.
    assert nearby_payload(snap, FLAT, "31", NOW) == {"nearby": [
        {"id": "76", "name": "Обухівський район", "level": "red", "since": (NOW - timedelta(minutes=8)).isoformat()},
        {"id": "74", "name": "Вишгородський район", "level": "yellow", "since": (NOW - timedelta(minutes=52)).isoformat()},
    ]}


def test_a_hromada_also_sees_the_rest_of_its_own_district():
    assert _near("703", ("704", 3, "Yellow"), ("31", 9, "Yellow")) == [("75", "yellow"), ("31", "yellow")]
    # The district itself is not its own neighbour.
    assert _near("75", ("704", 3, "Yellow"), ("31", 9, "Yellow")) == [("31", "yellow")]


def test_an_oblast_sees_what_lies_outside_it():
    assert _near("14", ("74", 3, "Yellow"), ("59", 4, "Yellow"), ("31", 9, "Red")) == [("59", "yellow"), ("31", "red")]


def test_an_oblast_alert_is_in_force_in_its_districts():
    assert dict(_near("31", ("14", 3, "Yellow"))) == {"74": "yellow", "75": "yellow", "76": "yellow"}


def test_alerts_older_than_a_day_are_left_out():
    """Front-line districts stay under artillery alerts for months: no news to anyone."""
    assert _near("31", ("74", 60 * 25, None, "ARTILLERY")) == []
    snap = _snap(("74", 60 * 25, None, "ARTILLERY"), ("74", 7, "Yellow"))
    [item] = nearby_payload(snap, FLAT, "31", NOW)["nearby"]
    assert (item["level"], item["since"]) == ("yellow", (NOW - timedelta(minutes=7)).isoformat())


def test_an_unusable_stamp_keeps_the_alert_without_a_time():
    snap = _snap(("74", "soon", "Yellow"), ("76", 8, "Yellow"))
    assert [(i["id"], i["since"]) for i in nearby_payload(snap, FLAT, "31", NOW)["nearby"]] == [
        ("76", (NOW - timedelta(minutes=8)).isoformat()), ("74", None)]


@pytest.mark.parametrize("region_id", [None, "0", "12345"])
def test_an_unknown_region_has_no_neighbours(region_id):
    assert _near(region_id, ("74", 5, "Red")) == []
    assert nearby_payload(None, FLAT, "31", NOW) == {"nearby": []}


def test_a_monitored_region_saved_by_an_old_version_has_no_descendants():
    tree = {**FLAT, "74": {"name": "Вишгородський район", "ancestors": ["14"]}}
    assert nearby_payload(_snap(("74", 5, "Red")), tree, "31", NOW)["nearby"][0]["id"] == "74"
    assert nearby_payload(_snap(("31", 5, "Red")), {**tree, "x": {"name": "X", "ancestors": []}}, "x", NOW) == {"nearby": []}


async def _subscribe(hass, hass_ws_client, hass_storage, region_id="31"):
    hass_storage[REGION_CACHE_KEY] = {"version": 1, "key": REGION_CACHE_KEY, "data": {
        "schema": 1, "tree": TREE, "fetched_at": dt_util.utcnow().isoformat()}}
    entry, push = await _setup(hass)
    client = await hass_ws_client()
    await client.send_json_auto_id({"type": COMMAND, "region_id": region_id})
    return entry, push, client


def _live(*rids):
    now = dt_util.utcnow().isoformat()
    return parse_alert_payload([
        {"regionId": rid, "activeAlerts": [{"type": "AIR", "lastUpdate": now}]} for rid in rids])


async def test_the_card_hears_only_about_changes_around_it(
    hass, enable_custom_integrations, hass_ws_client, hass_storage
):
    _, push, client = await _subscribe(hass, hass_ws_client, hass_storage)
    assert (await client.receive_json())["success"]
    assert await _read(client) == {"nearby": []}
    push(_live("59"))
    await _no_message(client)
    push(_live("59", "74"))
    assert [item["id"] for item in (await _read(client))["nearby"]] == ["74"]
    push(_live("59"))
    assert await _read(client) == {"nearby": []}


async def test_stale_data_names_no_neighbours(hass, enable_custom_integrations, hass_ws_client, hass_storage):
    entry, push, client = await _subscribe(hass, hass_ws_client, hass_storage)
    await client.receive_json()
    await _read(client)
    push(_live("74"))
    assert (await _read(client))["nearby"]
    assert await hass.config_entries.async_unload(entry.entry_id)
    await client.send_json_auto_id({"type": COMMAND, "region_id": "31"})
    assert (await client.receive_json())["success"]
    assert await _read(client) == {"nearby": []}


async def test_no_region_tree_is_an_error(hass, enable_custom_integrations, hass_ws_client, monkeypatch):
    async def fail(_hass):
        raise TransportError("offline")

    await _setup(hass)
    monkeypatch.setattr("custom_components.ukraine_alarm_pro.country_map.async_get_region_tree", fail)
    monkeypatch.setattr("custom_components.ukraine_alarm_pro.country_map.async_load_saved_tree", _false)
    client = await hass_ws_client()
    await client.send_json_auto_id({"type": COMMAND, "region_id": "31"})
    assert (await client.receive_json())["error"]["code"] == "region_tree_unavailable"


async def _false(_hass):
    return False
