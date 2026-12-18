"""The card's country map: every oblast's state, read on request, nothing recorded."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.util import dt as dt_util
from test_entities import _setup

from custom_components.ukraine_alarm_pro.api.errors import TransportError
from custom_components.ukraine_alarm_pro.const import DOMAIN
from custom_components.ukraine_alarm_pro.country_map import country_tiles
from custom_components.ukraine_alarm_pro.models import parse_alert_payload
from custom_components.ukraine_alarm_pro.regions import (
    REGION_CACHE_KEY,
    validate_region_tree,
)

COMMAND = f"{DOMAIN}/map/subscribe"
TREE = {"states": [
    {"regionId": "14", "regionName": "Київська область", "regionChildIds": [
        {"regionId": "75", "regionName": "Бучанський район", "regionChildIds": [
            {"regionId": "703", "regionName": "Вишнева громада"}]}]},
    {"regionId": "31", "regionName": "м. Київ"},
    {"regionId": "22", "regionName": "Харківська область", "regionChildIds": [
        {"regionId": "1112", "regionName": "Ізюмський район"}]},
    {"regionId": "1293", "regionName": "м. Харків та Харківська територіальна громада"},
    {"regionId": "12", "regionName": "Запорізька область"},
    {"regionId": "564", "regionName": "м. Запоріжжя"},
    {"regionId": "17", "regionName": "Миколаївська область"},
    {"regionId": "926", "regionName": "м. Миколаїв"},
    {"regionId": "27", "regionName": "Львівська область"},
    {"regionId": "0", "regionName": "Тестовий регіон"},
]}
FLAT = validate_region_tree(TREE)


def _snap(*alerts):
    """(region, type, level) triples as one map."""
    regions = {}
    for rid, kind, level in alerts:
        alert = {"type": kind, "lastUpdate": "2026-12-17T06:00:00Z"}
        if level:
            alert["activeAlertLevels"] = [{"alertLevel": level}]
        regions.setdefault(rid, []).append(alert)
    return parse_alert_payload({"alerts": [
        {"regionId": rid, "activeAlerts": found} for rid, found in regions.items()]})


def _by_id(tiles):
    return {tile["id"]: (tile["level"], tile["coverage"]) for tile in tiles}


@pytest.mark.parametrize(("city", "oblast"), [("564", "12"), ("926", "17"), ("1293", "22")])
def test_top_level_cities_never_share_an_oblast_alert(city, oblast):
    tiles = _by_id(country_tiles(_snap((city, "AIR", "Yellow")), FLAT))
    assert set(tiles) == {"12", "14", "17", "22", "27", "31", "564", "926", "1293"}
    assert tiles[city] == ("yellow", "whole")
    assert tiles[oblast] == ("none", "none")
    tiles = _by_id(country_tiles(_snap((oblast, "AIR", "Red")), FLAT))
    assert tiles[city] == ("none", "none")
    assert tiles[oblast] == ("red", "whole")


def test_kyiv_city_is_its_own_tile_apart_from_the_oblast():
    # The oblast under alert does not put the quiet city under alert, nor the other way round.
    tiles = _by_id(country_tiles(_snap(("703", "AIR", "Red")), FLAT))
    assert tiles["14"] == ("red", "partial")
    assert tiles["31"] == ("none", "none")
    tiles = _by_id(country_tiles(_snap(("31", "AIR", "Yellow")), FLAT))
    assert tiles["14"] == ("none", "none")
    assert tiles["31"] == ("yellow", "whole")


def test_a_district_alert_marks_part_of_its_oblast():
    tiles = _by_id(country_tiles(_snap(("1112", "ARTILLERY", None)), FLAT))
    # Shelling carries no air level: the tile is under alert, level unknown.
    assert tiles["22"] == ("alert", "partial")


def test_city_and_district_levels_are_independent():
    tiles = _by_id(country_tiles(_snap(("1293", "AIR", "Red"), ("1112", "AIR", "Yellow")), FLAT))
    assert tiles["22"] == ("yellow", "partial")
    assert tiles["1293"] == ("red", "whole")


def test_the_highest_air_level_wins_and_an_oblast_wide_alert_covers_it_all():
    tiles = _by_id(country_tiles(_snap(("14", "AIR", "Yellow"), ("703", "AIR", "Red")), FLAT))
    assert tiles["14"] == ("red", "whole")


def test_no_map_yet_gives_blank_tiles():
    assert set(_by_id(country_tiles(None, FLAT)).values()) == {("none", "none")}


async def _subscribe(hass, hass_ws_client, hass_storage, *, cached=True, region_id="703"):
    if cached:
        hass_storage[REGION_CACHE_KEY] = {"version": 1, "key": REGION_CACHE_KEY, "data": {
            "schema": 1, "tree": TREE, "fetched_at": dt_util.utcnow().isoformat()}}
    entry, push = await _setup(hass)
    client = await hass_ws_client()
    await client.send_json_auto_id({"type": COMMAND, "region_id": region_id})
    return entry, push, client


async def _no_message(client):
    with pytest.raises(asyncio.TimeoutError):
        await asyncio.wait_for(client.receive_json(), 0.2)


async def test_subscription_pushes_only_changed_maps(
    hass, enable_custom_integrations, hass_ws_client, hass_storage,
):
    _, push, client = await _subscribe(hass, hass_ws_client, hass_storage)
    result = await client.receive_json()
    assert result["success"], result
    first = (await client.receive_json())["event"]
    assert first["own"] == "14"
    # No map since the start yet: blank tiles, but never a claim of quiet.
    assert first["available"] is False
    assert set(_by_id(first["tiles"]).values()) == {("none", "none")}

    push(_snap(("14", "AIR", "Red")))
    await hass.async_block_till_done()
    changed = (await client.receive_json())["event"]
    assert changed["available"] is True
    assert _by_id(changed["tiles"])["14"] == ("red", "whole")

    # The same map again, or a health tick, sends nothing.
    push(_snap(("14", "AIR", "Red")))
    hass.config_entries.async_entries(DOMAIN)[0].runtime_data.async_update_listeners()
    await hass.async_block_till_done()
    await _no_message(client)

    await client.send_json_auto_id({"type": "unsubscribe_events", "subscription": result["id"]})
    assert (await client.receive_json())["success"]
    push(_snap(("27", "AIR", "Yellow")))
    await hass.async_block_till_done()
    await _no_message(client)


async def test_a_reloaded_entry_keeps_the_subscription_current(
    hass, enable_custom_integrations, hass_ws_client, hass_storage,
):
    entry, _, client = await _subscribe(hass, hass_ws_client, hass_storage)
    assert (await client.receive_json())["success"]
    await client.receive_json()
    sup = AsyncMock()
    sup.mode = "websocket"
    sup.set_listener = MagicMock()
    sup.set_mode_listener = MagicMock()
    sup.hold_seed = MagicMock()
    with patch("custom_components.ukraine_alarm_pro.TransportSupervisor", return_value=sup):
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
    sup_push = [sup.set_listener.call_args[0][0]]
    sup_push[0](_snap(("27", "AIR", "Yellow")))
    await hass.async_block_till_done()
    event = (await client.receive_json())["event"]
    assert _by_id(event["tiles"])["27"] == ("yellow", "whole")


@pytest.mark.parametrize("city", ["31", "564", "926", "1293"])
async def test_own_tile_of_city_is_the_city(
    city, hass, enable_custom_integrations, hass_ws_client, hass_storage,
):
    _, _, client = await _subscribe(hass, hass_ws_client, hass_storage, region_id=city)
    assert (await client.receive_json())["success"]
    assert (await client.receive_json())["event"]["own"] == city


async def test_no_region_tree_is_an_error_not_an_empty_map(
    hass, enable_custom_integrations, hass_ws_client, hass_storage,
):
    with patch(
        "custom_components.ukraine_alarm_pro.regions.async_fetch_regions",
        side_effect=TransportError("down"),
    ):
        _, _, client = await _subscribe(hass, hass_ws_client, hass_storage, cached=False)
        result = await client.receive_json()
    assert not result["success"]
    assert result["error"]["code"] == "region_tree_unavailable"


async def test_a_first_quiet_map_is_news_after_no_map(
    hass, enable_custom_integrations, hass_ws_client, hass_storage,
):
    _, push, client = await _subscribe(hass, hass_ws_client, hass_storage)
    assert (await client.receive_json())["success"]
    assert (await client.receive_json())["event"]["available"] is False
    # The same blank tiles, now backed by a real all-quiet map.
    push(parse_alert_payload([{"regionId": "14", "activeAlerts": []}]))
    await hass.async_block_till_done()
    event = (await client.receive_json())["event"]
    assert event["available"] is True
    assert set(_by_id(event["tiles"]).values()) == {("none", "none")}


@pytest.mark.parametrize(("kind", "level", "base"), [("AIR", "Yellow", "yellow"), ("ARTILLERY", None, "alert")])
def test_mixed_levels_preserve_the_whole_region_level(kind, level, base):
    tiles = country_tiles(_snap(("14", kind, level), ("703", "AIR", "Red")), FLAT)
    tile = next(t for t in tiles if t["id"] == "14")
    assert tile["coverage"] == "whole"
    assert tile["level"] == "red"
    assert tile["whole_level"] == base
    uniform = country_tiles(_snap(("14", "AIR", "Red"), ("703", "AIR", "Yellow")), FLAT)
    assert all("whole_level" not in t for t in uniform)


def test_repeated_alert_follows_the_declaration_not_its_container():
    snap = parse_alert_payload([{"regionId": "703", "activeAlerts": [
        {"regionId": "14", "type": "AIR", "activeAlertLevels": [{"alertLevel": "Yellow"}]},
        {"regionId": "31", "type": "AIR", "activeAlertLevels": [{"alertLevel": "Red"}]},
    ]}])
    tiles = _by_id(country_tiles(snap, FLAT))
    assert tiles["14"] == ("yellow", "whole")
    assert tiles["31"] == ("red", "whole")


@pytest.mark.parametrize(("container", "tile"), [("703", "14"), ("14", "14"), ("31", "31")])
async def test_unknown_declaration_uses_its_container(
    container, tile, hass, enable_custom_integrations, hass_ws_client, hass_storage,
):
    _, push, client = await _subscribe(hass, hass_ws_client, hass_storage)
    assert (await client.receive_json())["success"]
    await client.receive_json()
    push(_snap(("27", "AIR", "Red")))
    assert (await client.receive_json())["event"]["available"] is True
    push(parse_alert_payload([
        {"regionId": container, "activeAlerts": [
            {"regionId": "88888", "type": "AIR", "activeAlertLevels": [{"alertLevel": "Red"}]},
        ]},
        {"regionId": "22", "activeAlerts": [{"type": "AIR", "activeAlertLevels": [{"alertLevel": "Yellow"}]}]},
    ]))
    event = (await client.receive_json())["event"]
    assert event["available"] is True
    tiles = _by_id(event["tiles"])
    assert tiles[tile] == ("red", "partial")
    assert tiles["22"] == ("yellow", "whole")
    other = "31" if tile == "14" else "14"
    assert tiles[other] == ("none", "none")


async def test_unlocatable_alert_is_skipped_and_logged_once(
    hass, enable_custom_integrations, hass_ws_client, hass_storage, caplog,
):
    _, push, client = await _subscribe(hass, hass_ws_client, hass_storage)
    assert (await client.receive_json())["success"]
    await client.receive_json()
    push(_snap(("27", "AIR", "Red")))
    assert (await client.receive_json())["event"]["available"] is True
    snap = _snap(("88889", "AIR", "Red"), ("27", "AIR", "Yellow"))
    with caplog.at_level("DEBUG", logger="custom_components.ukraine_alarm_pro.country_map"):
        push(snap)
        event = (await client.receive_json())["event"]
        assert event["available"] is True
        tiles = _by_id(event["tiles"])
        assert tiles["27"] == ("yellow", "whole")
        assert all(level == "none" for rid, (level, _) in tiles.items() if rid != "27")
        country_tiles(snap, FLAT)
        # An alert that cannot be placed anywhere is not an all-clear either.
        push(_snap(("88889", "AIR", "Red")))
        event = (await client.receive_json())["event"]
        assert event["available"] is False
    messages = [record for record in caplog.records if record.name.endswith(".country_map")
                and "88889" in record.getMessage()]
    assert len(messages) == 1
    assert messages[0].levelname == "DEBUG"


def test_test_region_declaration_is_ignored_even_in_a_known_container():
    snap = parse_alert_payload([{"regionId": "703", "activeAlerts": [
        {"regionId": "0", "type": "AIR", "activeAlertLevels": [{"alertLevel": "Red"}]},
    ]}])
    assert set(_by_id(country_tiles(snap, FLAT)).values()) == {("none", "none")}


async def test_map_requires_fresh_nonempty_data(
    hass, enable_custom_integrations, hass_ws_client, hass_storage,
):
    entry, push, client = await _subscribe(hass, hass_ws_client, hass_storage)
    await client.receive_json()
    await client.receive_json()
    push(_snap(("14", "AIR", "Red")))
    assert (await client.receive_json())["event"]["available"]
    quiet = parse_alert_payload([{"regionId": "14", "activeAlerts": []}])
    push(quiet)
    assert (await client.receive_json())["event"]["available"]
    push(parse_alert_payload([{"regionId": "88888", "activeAlerts": []}]))
    assert not (await client.receive_json())["event"]["available"]
    push(quiet)
    assert (await client.receive_json())["event"]["available"]
    push(_snap())
    assert not (await client.receive_json())["event"]["available"]
    push(quiet)
    assert (await client.receive_json())["event"]["available"]
    entry.runtime_data._last_push_monotonic -= 3600
    entry.runtime_data.async_check_stale()
    assert not (await client.receive_json())["event"]["available"]
    push(quiet)
    assert (await client.receive_json())["event"]["available"]
