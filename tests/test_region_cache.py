"""Region tree cache: options keep working through a proxy outage (UAP-08)."""

import copy
from datetime import timedelta
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry
from test_config_flow import REGIONS_TREE

from custom_components.ukraine_alarm_pro.api.errors import TransportError
from custom_components.ukraine_alarm_pro.const import DOMAIN
from custom_components.ukraine_alarm_pro.regions import (
    REGION_CACHE_KEY,
    async_get_region_tree,
    async_load_saved_tree,
    async_refresh_region_cache,
    validate_region_tree,
)

FETCH = "custom_components.ukraine_alarm_pro.regions.async_fetch_regions"
FLOW_FETCH = "custom_components.ukraine_alarm_pro.config_flow.async_fetch_regions"


def _cyclic():
    tree = copy.deepcopy(REGIONS_TREE)
    tree["states"][0]["regionChildIds"][0]["regionChildIds"][0]["regionChildIds"] = [
        {"regionId": "14", "regionName": "loop"}
    ]
    return tree


def _duplicate():
    tree = copy.deepcopy(REGIONS_TREE)
    tree["states"].append({"regionId": "703", "regionName": "twin"})
    return tree


@pytest.mark.parametrize(
    "tree",
    [
        pytest.param(None, id="null"),
        pytest.param([], id="list"),
        pytest.param({}, id="no-states"),
        pytest.param({"states": []}, id="empty"),
        pytest.param({"states": [None]}, id="null-node"),
        pytest.param({"states": [{"regionName": "x"}]}, id="no-id"),
        pytest.param({"states": [{"regionId": True}]}, id="bool-id"),
        pytest.param({"states": [{"regionId": "1", "regionChildIds": "x"}]}, id="bad-children"),
        pytest.param(_cyclic(), id="cycle"),
        pytest.param(_duplicate(), id="duplicate-id"),
    ],
)
def test_invalid_trees_are_rejected(tree):
    with pytest.raises(ValueError):
        validate_region_tree(tree)


def test_too_deep_tree_is_rejected():
    node = {"regionId": "0"}
    root = node
    for i in range(1, 12):
        child = {"regionId": str(i)}
        node["regionChildIds"] = [child]
        node = child
    with pytest.raises(ValueError):
        validate_region_tree({"states": [root]})


def test_valid_tree_flattens_with_descendants():
    flat = validate_region_tree(REGIONS_TREE)
    assert flat["14"]["descendants"] == ["75", "703"]
    assert flat["703"]["ancestors"] == ["75", "14"]


async def test_fetch_success_is_cached_and_used_during_an_outage(hass: HomeAssistant):
    with patch(FETCH, return_value=REGIONS_TREE):
        flat, cached_at = await async_get_region_tree(hass)
    assert cached_at is None
    assert "703" in flat

    with patch(FETCH, side_effect=TransportError("down")):
        flat, cached_at = await async_get_region_tree(hass)
    assert "703" in flat
    assert cached_at is not None
    assert abs((dt_util.utcnow() - cached_at).total_seconds()) < 60


async def test_malformed_response_does_not_replace_a_good_cache(hass: HomeAssistant):
    with patch(FETCH, return_value=REGIONS_TREE):
        await async_get_region_tree(hass)
    with patch(FETCH, return_value={"states": []}):
        flat, cached_at = await async_get_region_tree(hass)
    assert "703" in flat
    assert cached_at is not None
    with patch(FETCH, side_effect=TransportError("down")):
        flat, _ = await async_get_region_tree(hass)
    assert "703" in flat


def _without_districts():
    tree = copy.deepcopy(REGIONS_TREE)
    tree["states"][0]["regionChildIds"] = []
    return tree


def _without_the_oblast():
    tree = copy.deepcopy(REGIONS_TREE)
    tree["states"][0]["regionId"] = "4"
    tree["states"][0]["regionChildIds"] = []
    return tree


async def test_a_list_without_an_oblasts_districts_is_refused_without_a_copy_too(hass: HomeAssistant):
    with patch(FETCH, return_value=_without_districts()), pytest.raises(TransportError):
        await async_get_region_tree(hass)


@pytest.mark.parametrize("damaged", [_without_districts, _without_the_oblast])
async def test_a_list_without_an_oblasts_districts_does_not_replace_a_good_cache(
    hass: HomeAssistant, damaged
):
    """An oblast chosen from such a list would miss the alerts of its districts."""
    with patch(FETCH, return_value=REGIONS_TREE):
        await async_get_region_tree(hass)
    with patch(FETCH, return_value=damaged()):
        flat, cached_at = await async_get_region_tree(hass)
    assert flat["14"]["descendants"] == ["75", "703"]
    assert cached_at is not None


async def test_no_cache_and_no_network_raises(hass: HomeAssistant):
    with patch(FETCH, side_effect=TransportError("down")), pytest.raises(TransportError):
        await async_get_region_tree(hass)


@pytest.mark.parametrize(
    "stored",
    [
        {"schema": 99, "tree": REGIONS_TREE, "fetched_at": "2026-09-15T00:00:00+00:00"},
        {"schema": 1, "tree": {"states": []}, "fetched_at": "2026-09-15T00:00:00+00:00"},
        {"schema": 1, "tree": REGIONS_TREE, "fetched_at": "garbage"},
        {"schema": 1, "tree": REGIONS_TREE, "fetched_at": "2026-02-30T00:00:00+00:00"},
        # Not written by us: comparing it with an aware clock would raise.
        {"schema": 1, "tree": REGIONS_TREE, "fetched_at": "2026-09-15T00:00:00"},
        "junk",
    ],
)
async def test_unusable_cache_counts_as_no_cache(hass: HomeAssistant, hass_storage, stored):
    hass_storage[REGION_CACHE_KEY] = {"version": 1, "key": REGION_CACHE_KEY, "data": stored}
    with patch(FETCH, side_effect=TransportError("down")), pytest.raises(TransportError):
        await async_get_region_tree(hass)


async def _entry(hass):
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            "regions": {
                "703": {"name": "Вишнева громада", "ancestors": ["75", "14"], "descendants": []},
                "999": {"name": "Зникла громада", "ancestors": ["14"], "descendants": []},
            }
        },
    )
    entry.add_to_hass(hass)
    return entry


async def test_options_use_the_cache_and_keep_a_region_missing_from_the_tree(
    hass: HomeAssistant, enable_custom_integrations
):
    entry = await _entry(hass)
    with patch(FETCH, return_value=REGIONS_TREE):
        await async_get_region_tree(hass)

    with patch(FLOW_FETCH, side_effect=TransportError("down")), patch(
        "custom_components.ukraine_alarm_pro.async_setup_entry", return_value=True
    ):
        result = await hass.config_entries.options.async_init(entry.entry_id)
        assert result["type"] == "form"
        assert result["description_placeholders"]["tree_note"] != ""
        options = result["data_schema"].schema["regions"].config["options"]
        labels = {o["value"]: o["label"] for o in options}
        assert "999" in labels
        assert "Зникла громада" in labels["999"]
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {"regions": ["703", "999", "31"]}
        )
    assert result["type"] == "create_entry"
    regions = entry.data["regions"]
    assert set(regions) == {"703", "999", "31"}
    assert regions["999"]["name"] == "Зникла громада"
    assert regions["31"]["ancestors"] == []


async def test_options_without_cache_or_network_abort(
    hass: HomeAssistant, enable_custom_integrations
):
    entry = await _entry(hass)
    with patch(FLOW_FETCH, side_effect=TransportError("down")):
        result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] == "abort"
    assert result["reason"] == "cannot_connect"
    assert set(entry.data["regions"]) == {"703", "999"}


async def test_first_install_without_network_offers_a_retry(
    hass: HomeAssistant, enable_custom_integrations
):
    with patch(FLOW_FETCH, side_effect=TransportError("down")):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
    assert result["type"] == "form"
    assert result["errors"] == {"base": "cannot_connect"}
    with patch(FLOW_FETCH, return_value=REGIONS_TREE):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] == "form"
    assert result["errors"] in (None, {})


async def test_stale_cache_is_refreshed_in_the_background(hass: HomeAssistant, hass_storage, freezer):
    with patch(FETCH, return_value=REGIONS_TREE) as fetch:
        await async_refresh_region_cache(hass)
        freezer.tick(1800)
        await async_refresh_region_cache(hass)  # the first list, asked for again
        await async_refresh_region_cache(hass)  # fresh: no further request
        assert fetch.call_count == 2
    hass_storage[REGION_CACHE_KEY]["data"]["fetched_at"] = (
        dt_util.utcnow() - timedelta(days=2)
    ).isoformat()
    with patch(FETCH, return_value=REGIONS_TREE) as fetch:
        await async_refresh_region_cache(hass)
        assert fetch.call_count == 1


@pytest.mark.parametrize("restart", [False, True])
async def test_a_list_that_lost_regions_is_checked_every_hour_for_a_day(
    hass: HomeAssistant, hass_storage, freezer, restart
):
    """One district may be missing by mistake, also twice in a row and across a restart."""
    smaller = copy.deepcopy(REGIONS_TREE)
    smaller["states"][0]["regionChildIds"][0]["regionChildIds"] = []
    fetch = AsyncMock(return_value=REGIONS_TREE)
    await async_get_region_tree(hass, fetch)
    fetch.return_value = smaller
    await async_get_region_tree(hass, fetch)
    for hour in range(1, 4):
        if restart:
            for key in [key for key in hass.data if str(key).startswith(DOMAIN)]:
                del hass.data[key]
            await async_load_saved_tree(hass)
        freezer.tick(3600)
        await async_refresh_region_cache(hass, fetch)
        assert fetch.call_count == 2 + hour
    # A reform: after a day the smaller list is the list.
    freezer.tick(86400)
    await async_refresh_region_cache(hass, fetch)
    calls = fetch.call_count
    freezer.tick(3600)
    await async_refresh_region_cache(hass, fetch)
    assert fetch.call_count == calls


async def test_the_very_first_list_is_checked_again_later(hass: HomeAssistant, freezer):
    """Nothing tells whether it is whole, and a district it lacks would be missed for a day."""
    fetch = AsyncMock(return_value=REGIONS_TREE)
    for _ in range(2):  # The form reads it, and so does the start.
        await async_get_region_tree(hass, fetch)
    freezer.tick(600)
    for _ in range(4):
        await async_refresh_region_cache(hass, fetch)
        freezer.tick(3600)
    assert fetch.call_count == 4


async def test_a_whole_list_ends_the_hourly_questions(hass: HomeAssistant, freezer):
    smaller = copy.deepcopy(REGIONS_TREE)
    smaller["states"][0]["regionChildIds"][0]["regionChildIds"] = []
    fetch = AsyncMock(side_effect=[REGIONS_TREE, smaller, REGIONS_TREE])
    await async_get_region_tree(hass, fetch)
    await async_get_region_tree(hass, fetch)
    for _ in range(3):
        freezer.tick(3600)
        await async_refresh_region_cache(hass, fetch)
    assert fetch.call_count == 3


async def test_a_cache_stamp_without_offset_is_refetched_not_fatal(hass: HomeAssistant, hass_storage):
    from custom_components.ukraine_alarm_pro.regions import async_refresh_region_cache

    hass_storage[REGION_CACHE_KEY] = {"version": 1, "key": REGION_CACHE_KEY, "data": {
        "schema": 1, "tree": REGIONS_TREE, "fetched_at": "2026-09-15T00:00:00"}}
    with patch(FETCH, return_value=REGIONS_TREE) as fetch:
        await async_refresh_region_cache(hass)
        assert fetch.call_count == 1


@pytest.mark.parametrize("selection", [["999"], ["703", "999"]])
async def test_stale_options_form_cannot_save_a_partial_or_empty_selection(
    hass: HomeAssistant, enable_custom_integrations, selection
):
    entry = await _entry(hass)
    with patch(FLOW_FETCH, return_value=REGIONS_TREE):
        first = await hass.config_entries.options.async_init(entry.entry_id)
        second = await hass.config_entries.options.async_init(entry.entry_id)
        await hass.config_entries.options.async_configure(first["flow_id"], {"regions": ["31"]})
        result = await hass.config_entries.options.async_configure(
            second["flow_id"], {"regions": selection}
        )
    assert result["type"] == "form"
    assert result["errors"] == {"base": "regions_changed"}
    assert set(entry.data["regions"]) == {"31"}
    assert "999" not in {o["value"] for o in result["data_schema"].schema["regions"].config["options"]}
    retry = await hass.config_entries.options.async_configure(second["flow_id"], {"regions": ["703"]})
    assert retry["type"] == "create_entry"
    assert set(entry.data["regions"]) == {"703"}
