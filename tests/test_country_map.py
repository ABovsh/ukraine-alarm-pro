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


def test_cities_share_their_oblast_tile_and_the_test_region_is_left_out():
    tiles = country_tiles(_snap(("22", "AIR", "Red"), ("1293", "AIR", "Yellow")), FLAT)
    assert [tile["id"] for tile in tiles] == ["14", "22", "27", "31"]
    assert _by_id(tiles) == {
        "14": ("none", "none"),
        "22": ("red", "whole"),
        "27": ("none", "none"),
        "31": ("none", "none"),
    }
    assert tiles[0]["name"] == "Київська область"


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


def test_the_city_of_a_merged_oblast_counts_too():
    tiles = _by_id(country_tiles(_snap(("1293", "AIR", "Red"), ("1112", "AIR", "Yellow")), FLAT))
    assert tiles["22"] == ("red", "partial")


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


async def test_own_tile_of_kyiv_city_is_the_city(
    hass, enable_custom_integrations, hass_ws_client, hass_storage,
):
    _, _, client = await _subscribe(hass, hass_ws_client, hass_storage, region_id="31")
    assert (await client.receive_json())["success"]
    assert (await client.receive_json())["event"]["own"] == "31"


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
    push(_snap())
    await hass.async_block_till_done()
    event = (await client.receive_json())["event"]
    assert event["available"] is True
    assert set(_by_id(event["tiles"]).values()) == {("none", "none")}
