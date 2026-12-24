"""The card's country map: every oblast's state, read on request, nothing recorded."""

import asyncio
from datetime import timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.util import dt as dt_util
from test_entities import _setup

from custom_components.ukraine_alarm_pro.api.errors import TransportError
from custom_components.ukraine_alarm_pro.const import DOMAIN
from custom_components.ukraine_alarm_pro.country_map import _own, country_payload
from custom_components.ukraine_alarm_pro.models import parse_alert_payload
from custom_components.ukraine_alarm_pro.regions import (
    REGION_CACHE_KEY,
    async_get_region_tree,
    async_refresh_region_cache,
    validate_region_tree,
)

COMMAND = f"{DOMAIN}/map/subscribe"
TREE = {"states": [
    {"regionId": "14", "regionName": "Київська область", "regionChildIds": [
        {"regionId": "75", "regionName": "Бучанський район", "regionChildIds": [
            {"regionId": "703", "regionName": "Вишнева громада"}]},
        {"regionId": "76", "regionName": "Обухівський район"}]},
    {"regionId": "31", "regionName": "м. Київ"},
    {"regionId": "22", "regionName": "Харківська область", "regionChildIds": [
        {"regionId": "1112", "regionName": "Ізюмський район"},
        {"regionId": "126", "regionName": "Богодухівський район"}]},
    {"regionId": "1293", "regionName": "м. Харків та Харківська територіальна громада"},
    {"regionId": "12", "regionName": "Запорізька область", "regionChildIds": [
        {"regionId": "146", "regionName": "Василівський район"}]},
    {"regionId": "564", "regionName": "м. Запоріжжя"},
    {"regionId": "17", "regionName": "Миколаївська область", "regionChildIds": [
        {"regionId": "96", "regionName": "Баштанський район"}]},
    {"regionId": "926", "regionName": "м. Миколаїв"},
    {"regionId": "27", "regionName": "Львівська область", "regionChildIds": [
        {"regionId": "92", "regionName": "Шептицький район"}]},
    {"regionId": "0", "regionName": "Тестовий регіон"},
]}
FLAT = validate_region_tree(TREE)
TOP = [
    "3", "4", "5", "8", "9", "10", "11", "12", "13", "14", "15", "16", "17",
    "18", "19", "20", "21", "22", "23", "24", "25", "26", "27", "28", "9999",
    "31", "564", "926", "1293", "0",
]
COMPLETE_TREE = {"states": TREE["states"] + [
    {"regionId": rid, "regionName": f"Region {rid}"} for rid in TOP
    if rid not in {node["regionId"] for node in TREE["states"]}
]}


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
    tiles = _by_id(country_payload(_snap((city, "AIR", "Yellow")), FLAT)["tiles"])
    assert set(tiles) == {"12", "14", "17", "22", "27", "31", "564", "926", "1293"}
    assert tiles[city] == ("yellow", "whole")
    assert tiles[oblast] == ("none", "none")
    tiles = _by_id(country_payload(_snap((oblast, "AIR", "Red")), FLAT)["tiles"])
    assert tiles[city] == ("none", "none")
    assert tiles[oblast] == ("red", "whole")


def test_kyiv_city_is_its_own_tile_apart_from_the_oblast():
    # The oblast under alert does not put the quiet city under alert, nor the other way round.
    tiles = _by_id(country_payload(_snap(("703", "AIR", "Red")), FLAT)["tiles"])
    assert tiles["14"] == ("red", "partial")
    assert tiles["31"] == ("none", "none")
    tiles = _by_id(country_payload(_snap(("31", "AIR", "Yellow")), FLAT)["tiles"])
    assert tiles["14"] == ("none", "none")
    assert tiles["31"] == ("yellow", "whole")


def test_a_district_alert_marks_part_of_its_oblast():
    tiles = _by_id(country_payload(_snap(("1112", "ARTILLERY", None)), FLAT)["tiles"])
    # Shelling carries no air level: the tile is under alert, level unknown.
    assert tiles["22"] == ("alert", "partial")


def test_city_and_district_levels_are_independent():
    tiles = _by_id(country_payload(_snap(("1293", "AIR", "Red"), ("1112", "AIR", "Yellow")), FLAT)["tiles"])
    assert tiles["22"] == ("yellow", "partial")
    assert tiles["1293"] == ("red", "whole")


def test_the_highest_air_level_wins_and_an_oblast_wide_alert_covers_it_all():
    tiles = _by_id(country_payload(_snap(("14", "AIR", "Yellow"), ("703", "AIR", "Red")), FLAT)["tiles"])
    assert tiles["14"] == ("red", "whole")


WIDE_TREE = validate_region_tree({"states": [
    {"regionId": "14", "regionName": "Oblast", "regionChildIds": [
        {"regionId": "75", "regionName": "A", "regionChildIds": [
            {"regionId": "703", "regionName": "H1"}, {"regionId": "704", "regionName": "H2"}]},
        {"regionId": "76", "regionName": "B"}]},
]})


def _oblast(*alerts):
    tile, = country_payload(_snap(*alerts), WIDE_TREE)["tiles"]
    return tile


def test_every_district_under_alert_fills_the_oblast():
    tile = _oblast(("75", "AIR", "Red"), ("76", "AIR", "Red"))
    assert (tile["level"], tile["coverage"]) == ("red", "whole")
    assert "whole_level" not in tile
    # One uniform colour needs no district detail.
    assert "districts" not in tile


def test_districts_on_different_levels_share_the_lower_one():
    tile = _oblast(("75", "AIR", "Red"), ("76", "AIR", "Yellow"))
    assert (tile["level"], tile["coverage"], tile["whole_level"]) == ("red", "whole", "yellow")
    assert tile["districts"] == [
        {"id": "75", "name": "A", "level": "red", "coverage": "whole"},
        {"id": "76", "name": "B", "level": "yellow", "coverage": "whole"},
    ]


def test_a_partial_oblast_names_its_districts():
    tile = _oblast(("75", "AIR", "Red"))
    assert (tile["level"], tile["coverage"]) == ("red", "partial")
    assert tile["districts"] == [
        {"id": "75", "name": "A", "level": "red", "coverage": "whole"},
        {"id": "76", "name": "B", "level": "none", "coverage": "none"},
    ]


def test_a_hromada_alert_is_part_of_its_district():
    tile = _oblast(("703", "AIR", "Yellow"))
    assert tile["districts"][0] == {"id": "75", "name": "A", "level": "yellow", "coverage": "partial"}


def test_a_district_inherits_the_oblast_level():
    tile = _oblast(("14", "AIR", "Yellow"), ("703", "AIR", "Red"))
    assert (tile["level"], tile["coverage"], tile["whole_level"]) == ("red", "whole", "yellow")
    assert tile["districts"] == [
        {"id": "75", "name": "A", "level": "red", "coverage": "whole", "whole_level": "yellow"},
        {"id": "76", "name": "B", "level": "yellow", "coverage": "whole"},
    ]


def test_an_alert_without_a_known_district_sends_no_district_detail():
    # An unknown region placed only by its oblast: any district split would be a guess.
    record = {"regionId": "14", "activeAlerts": [
        {"type": "AIR", "regionId": "9001", "activeAlertLevels": [{"alertLevel": "Red"}]}]}
    tile, = country_payload(parse_alert_payload({"alerts": [record]}), WIDE_TREE)["tiles"]
    assert (tile["level"], tile["coverage"]) == ("red", "partial")
    assert "districts" not in tile


def test_an_alert_in_an_unlisted_district_sends_no_district_detail():
    # The saved tree lost the district of a monitored region: never draw it as quiet.
    tree = {**WIDE_TREE, "799": {"name": "H", "ancestors": ["79", "14"], "descendants": []}}
    tile, = country_payload(_snap(("799", "AIR", "Red")), tree)["tiles"]
    assert (tile["level"], tile["coverage"]) == ("red", "partial")
    assert "districts" not in tile


@pytest.mark.parametrize(("region", "own"), [
    ("703", {"own": "14", "own_district": "75"}), ("75", {"own": "14", "own_district": "75"}),
    ("14", {"own": "14"}), ("9001", {"own": None}), (None, {"own": None}),
])
def test_own_region_is_its_district_below_an_oblast(region, own):
    assert _own(WIDE_TREE, region) == own


def test_no_map_yet_gives_blank_tiles():
    assert set(_by_id(country_payload(None, FLAT)["tiles"]).values()) == {("none", "none")}


async def _subscribe(hass, hass_ws_client, hass_storage, *, cached=True, region_id="703", tree=TREE):
    if cached:
        hass_storage[REGION_CACHE_KEY] = {"version": 1, "key": REGION_CACHE_KEY, "data": {
            "schema": 1, "tree": tree, "fetched_at": dt_util.utcnow().isoformat()}}
    entry, push = await _setup(hass)
    client = await hass_ws_client()
    await client.send_json_auto_id({"type": COMMAND, "region_id": region_id})
    return entry, push, client


async def _no_message(client):
    with pytest.raises(asyncio.TimeoutError):
        await asyncio.wait_for(client.receive_json(), 0.2)


async def _read(client):
    return (await asyncio.wait_for(client.receive_json(), 1))["event"]


def _record(container, declaration=None):
    return {"regionId": container, "activeAlerts": [] if declaration is None else [
        {"regionId": declaration, "type": "AIR", "activeAlertLevels": [{"alertLevel": "Red"}]}
    ]}


@pytest.fixture
async def stream(hass, enable_custom_integrations, hass_ws_client, hass_storage):
    entry, push, client = await _subscribe(hass, hass_ws_client, hass_storage, tree=COMPLETE_TREE)
    assert (await client.receive_json())["success"]
    initial = await _read(client)
    assert len(initial["tiles"]) == 29 and not initial["available"]
    return entry, push, client


async def test_unplaced_alert_with_clear_record(stream):
    _, push, client = stream
    push(_snap(("27", "AIR", "Yellow")))
    assert _by_id((await _read(client))["tiles"])["27"] == ("yellow", "whole")
    # MAP-01: Lviv clears but the only live alert is in an uncached community.
    push(parse_alert_payload([_record("27"), _record("88889", "88889")]))
    event = await _read(client)
    assert event["available"] is True
    assert len(event["tiles"]) == 29
    assert set(_by_id(event["tiles"]).values()) == {("none", "none")}
    assert event["incomplete"] is True

    # Removing/reinstating the explicit clear changes availability even
    # though the active alert signature stays identical.
    push(parse_alert_payload([_record("88889", "88889")]))
    event = await _read(client)
    assert event["available"] is False
    assert event["incomplete"] is True
    push(parse_alert_payload([_record("27"), _record("88889", "88889")]))
    assert (await _read(client))["available"] is True
    push(parse_alert_payload([_record("27")]))
    event = await _read(client)
    assert event["available"] is True
    assert "incomplete" not in event


async def test_known_declaration_in_uncached_container(stream):
    _, push, client = stream
    push(parse_alert_payload([_record("703", "14")]))
    assert _by_id((await _read(client))["tiles"])["14"] == ("red", "whole")
    # MAP-02: the same declaration is now only under an unknown carrier.
    push(parse_alert_payload([_record("88889", "14")]))
    await client.send_json_auto_id({"type": COMMAND, "region_id": "14"})
    response = await client.receive_json()
    if "event" in response:
        response = await client.receive_json()
    assert response["success"]
    event = await _read(client)
    assert (event["available"], _by_id(event["tiles"])["14"]) == (True, ("red", "whole"))
    assert "incomplete" not in event


def _tree_with_district():
    return {"states": [
        {**node, "regionChildIds": [*node["regionChildIds"],
                                  {"regionId": "88889", "regionName": "District"}]}
        if node["regionId"] == "22" else node for node in COMPLETE_TREE["states"]
    ]}


async def test_open_map_recovers_after_tree_refresh(hass, stream):
    _, push, client = stream
    # MAP-05: refresh fills a missing branch before the district alert arrives.
    await async_get_region_tree(hass, AsyncMock(return_value=_tree_with_district()))
    push(_snap(("27", "AIR", "Yellow"), ("88889", "AIR", "Red")))
    await hass.async_block_till_done()
    await client.send_json_auto_id({"type": COMMAND, "region_id": "703"})
    events = {}
    while 2 not in events:
        message = await asyncio.wait_for(client.receive_json(), 1)
        if "event" in message:
            events[message["id"]] = message["event"]
    assert _by_id(events[2]["tiles"])["22"] == ("red", "partial")
    assert _by_id(events[1]["tiles"])["27"] == _by_id(events[2]["tiles"])["27"] == ("yellow", "whole")
    assert events[1] == events[2]
    assert "incomplete" not in events[1]


async def test_tree_refresh_pushes_own_and_recomputes_existing_alerts(
    hass, enable_custom_integrations, hass_ws_client, hass_storage,
):
    _, push, client = await _subscribe(
        hass, hass_ws_client, hass_storage, tree=COMPLETE_TREE, region_id="88889",
    )
    assert (await client.receive_json())["success"]
    assert (await _read(client))["own"] is None
    push(_snap(("27", "AIR", "Yellow")))
    before = await _read(client)
    # The daily refresh changes only own; no new snapshot is needed.
    hass_storage[REGION_CACHE_KEY]["data"]["fetched_at"] = (
        dt_util.utcnow() - timedelta(days=2)
    ).isoformat()
    await async_refresh_region_cache(hass, AsyncMock(return_value=_tree_with_district()))
    assert await _read(client) == {**before, "own": "22", "own_district": "88889"}

    with patch(
        "custom_components.ukraine_alarm_pro.regions._async_load_cache",
        side_effect=AssertionError("Map push must use the in-memory tree"),
    ):
        push(_snap(("27", "AIR", "Yellow"), ("88889", "AIR", "Red")))
        assert _by_id((await _read(client))["tiles"])["22"] == ("red", "partial")
    # A validated partial tree changes both the own outline and placement,
    # even before another alert snapshot arrives.
    await async_get_region_tree(hass, AsyncMock(return_value=COMPLETE_TREE))
    event = await _read(client)
    assert event["own"] is None
    assert event["incomplete"] is True
    assert event["available"] is True
    assert _by_id(event["tiles"])["27"] == ("yellow", "whole")
    assert _by_id(event["tiles"])["22"] == ("none", "none")

    await async_get_region_tree(hass, AsyncMock(return_value=_tree_with_district()))
    event = await _read(client)
    assert event["own"] == "22"
    assert _by_id(event["tiles"])["22"] == ("red", "partial")
    assert "incomplete" not in event

    # An invalid fetch cannot replace the validated tree or change the map.
    await async_get_region_tree(hass, AsyncMock(return_value={"states": []}))
    await _no_message(client)


async def test_partial_tree_must_not_clear_monitored_community(
    hass, enable_custom_integrations, hass_ws_client, hass_storage,
):
    # MAP-07: the current tree has lost the monitored community's branch.
    partial = {"states": [
        {**node, "regionChildIds": node["regionChildIds"][1:]} if node["regionId"] == "14"
        else node for node in COMPLETE_TREE["states"]
    ]}
    entry, push, client = await _subscribe(hass, hass_ws_client, hass_storage, tree=partial)
    assert (await client.receive_json())["success"]
    await _read(client)
    assert entry.data["regions"]["703"]["ancestors"] == ["75", "14"]
    push(_snap(("703", "AIR", "Red"), ("27", "AIR", "Yellow")))
    await hass.async_block_till_done()
    event = await _read(client)
    assert hass.states.get("binary_sensor.uap_703_alert").state == "on"
    assert _by_id(event["tiles"])["27"] == ("yellow", "whole")
    assert (event["own"], _by_id(event["tiles"])["14"]) == ("14", ("red", "partial"))
    assert "incomplete" not in event

    # Stored ancestry must not create a missing top-level tile.
    no_oblast = {"states": [node for node in partial["states"] if node["regionId"] != "14"]}
    await async_get_region_tree(hass, AsyncMock(return_value=no_oblast))
    event = await _read(client)
    assert event["own"] is None
    assert event["incomplete"] is True
    assert "14" not in _by_id(event["tiles"])

    # If the community reappears in another oblast, the current tree wins.
    moved = {"states": [
        {**node, "regionChildIds": [*node["regionChildIds"], {"regionId": "703"}]}
        if node["regionId"] == "22" else node for node in partial["states"]
    ]}
    await async_get_region_tree(hass, AsyncMock(return_value=moved))
    event = await _read(client)
    assert (event["own"], _by_id(event["tiles"])["22"]) == ("22", ("red", "partial"))
    assert "incomplete" not in event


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
    tiles = country_payload(_snap(("14", kind, level), ("703", "AIR", "Red")), FLAT)["tiles"]
    tile = next(t for t in tiles if t["id"] == "14")
    assert tile["coverage"] == "whole"
    assert tile["level"] == "red"
    assert tile["whole_level"] == base
    uniform = country_payload(_snap(("14", "AIR", "Red"), ("703", "AIR", "Yellow")), FLAT)["tiles"]
    assert all("whole_level" not in t for t in uniform)


def test_repeated_alert_follows_the_declaration_not_its_container():
    snap = parse_alert_payload([{"regionId": "703", "activeAlerts": [
        {"regionId": "14", "type": "AIR", "activeAlertLevels": [{"alertLevel": "Yellow"}]},
        {"regionId": "31", "type": "AIR", "activeAlertLevels": [{"alertLevel": "Red"}]},
    ]}])
    tiles = _by_id(country_payload(snap, FLAT)["tiles"])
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
    assert "incomplete" not in event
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
    snap = _snap(("88890", "AIR", "Red"), ("27", "AIR", "Yellow"))
    with caplog.at_level("DEBUG", logger="custom_components.ukraine_alarm_pro.country_map"):
        push(snap)
        event = (await client.receive_json())["event"]
        assert event["available"] is True
        assert event["incomplete"] is True
        tiles = _by_id(event["tiles"])
        assert tiles["27"] == ("yellow", "whole")
        assert all(level == "none" for rid, (level, _) in tiles.items() if rid != "27")
        country_payload(snap, FLAT)
        # An alert that cannot be placed anywhere is not an all-clear either.
        push(_snap(("88890", "AIR", "Red")))
        event = (await client.receive_json())["event"]
        assert event["available"] is False
        assert event["incomplete"] is True
    messages = [record for record in caplog.records if record.name.endswith(".country_map")
                and "88890" in record.getMessage()]
    assert len(messages) == 1
    assert messages[0].levelname == "DEBUG"


def test_test_region_declaration_is_ignored_even_in_a_known_container():
    snap = parse_alert_payload([{"regionId": "703", "activeAlerts": [
        {"regionId": "0", "type": "AIR", "activeAlertLevels": [{"alertLevel": "Red"}]},
    ]}])
    payload = country_payload(snap, FLAT)
    assert set(_by_id(payload["tiles"]).values()) == {("none", "none")}
    assert payload["available"] is False
    assert "incomplete" not in payload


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
