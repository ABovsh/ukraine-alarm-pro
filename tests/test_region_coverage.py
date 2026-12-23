"""Whole-region vs partial coverage (UAP-04) — an explanation, never a filter."""

from unittest.mock import AsyncMock, MagicMock, patch

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from test_entities import ENTRY_DATA, _setup

from custom_components.ukraine_alarm_pro.const import CONF_REGIONS
from custom_components.ukraine_alarm_pro.models import (
    MAX_AFFECTED_REGIONS,
    ThreatLevel,
    parse_alert_payload,
    region_view,
)
from custom_components.ukraine_alarm_pro.regions import (
    REGION_CACHE_KEY,
    async_get_region_tree,
)

OBLAST, RAION, HROMADA = "14", "75", "703"
OBLAST_TREE = {"region_id": OBLAST, "ancestors": [], "descendants": [RAION, HROMADA, "704", "705"]}
HROMADA_TREE = {"region_id": HROMADA, "ancestors": [RAION, OBLAST], "descendants": []}


def _alert(type_="AIR", region=None, stamp="2026-09-15T06:00:00Z"):
    alert = {"type": type_, "lastUpdate": stamp}
    if region is not None:
        alert["regionId"] = region
    return alert


def _snap(*records):
    return parse_alert_payload(
        {"alerts": [{"regionId": rid, "regionName": f"name-{rid}", "activeAlerts": alerts}
                    for rid, alerts in records]}
    )


def _view(snap, tree):
    return region_view(snap, tree["region_id"], tree["ancestors"], tree["descendants"])


def test_raion_alert_is_partial_for_the_oblast():
    view = _view(_snap((RAION, [_alert()])), OBLAST_TREE)
    assert view.coverage == "partial"
    assert view.coverage_by_type == {"air": "partial"}
    assert view.threat is ThreatLevel.AIR


def test_oblast_alert_is_whole_for_a_hromada():
    snap = _snap((OBLAST, [_alert()]), (HROMADA, [_alert(region=OBLAST)]))
    assert _view(snap, HROMADA_TREE).coverage == "whole"


def test_own_declaration_is_whole():
    assert _view(_snap((OBLAST, [_alert()])), OBLAST_TREE).coverage == "whole"


def test_one_raion_repeated_in_many_hromadas_is_one_affected_region():
    snap = _snap(
        (RAION, [_alert()]),
        *[(h, [_alert(region=RAION)]) for h in (HROMADA, "704", "705")],
    )
    view = _view(snap, OBLAST_TREE)
    assert view.coverage == "partial"
    assert view.affected_regions == ({"region_id": RAION, "region_name": f"name-{RAION}"},)
    assert view.affected_region_count == 1


def test_mixed_types_keep_their_own_coverage():
    snap = _snap((RAION, [_alert("AIR")]), (OBLAST, [_alert("CHEMICAL")]))
    view = _view(snap, OBLAST_TREE)
    assert view.coverage == "whole"
    assert view.coverage_by_type == {"chemical": "whole", "air": "partial"}


CHILDREN = {OBLAST: [RAION, "76"], RAION: [HROMADA, "704", "705"]}
FULL_TREE = {**OBLAST_TREE, "descendants": [*OBLAST_TREE["descendants"], "76"]}


def _full(*records, children=CHILDREN, tree=FULL_TREE):
    return region_view(
        _snap(*records), tree["region_id"], tree["ancestors"], tree["descendants"], children)


def test_every_raion_under_alert_is_the_whole_oblast():
    # The official map declares an oblast-wide alert raion by raion.
    view = _full((RAION, [_alert()]), ("76", [_alert()]))
    assert view.coverage == "whole"
    assert view.coverage_by_type == {"air": "whole"}
    assert view.affected_region_count == 2


def test_one_quiet_raion_keeps_the_oblast_partial():
    assert _full((RAION, [_alert()]), ("76", [])).coverage == "partial"


def test_a_raion_counts_once_all_its_hromadas_are_under_alert():
    hromadas = [(h, [_alert()]) for h in (HROMADA, "704", "705")]
    assert _full(*hromadas, ("76", [_alert()])).coverage == "whole"
    assert _full(*hromadas[:2], ("76", [_alert()])).coverage == "partial"


def test_raions_under_different_threats_do_not_add_up_to_one_whole():
    view = _full((RAION, [_alert("AIR")]), ("76", [_alert("ARTILLERY")]))
    assert view.coverage_by_type == {"artillery": "partial", "air": "partial"}
    assert view.coverage == "partial"


def test_without_a_region_tree_coverage_stays_cautious():
    records = [(RAION, [_alert()]), ("76", [_alert()])]
    assert _full(*records, children={}).coverage == "partial"


async def test_oblast_sensor_reports_whole_when_every_raion_is_under_alert(
    hass: HomeAssistant, enable_custom_integrations, hass_storage
):
    tree = {"states": [{"regionId": "14", "regionName": "Oblast", "regionChildIds": [
        {"regionId": "75", "regionName": "A", "regionChildIds": [{"regionId": "703", "regionName": "H"}]},
        {"regionId": "76", "regionName": "B"}]}]}
    hass_storage[REGION_CACHE_KEY] = {"version": 1, "key": REGION_CACHE_KEY, "data": {
        "schema": 1, "tree": tree, "fetched_at": dt_util.utcnow().isoformat()}}
    regions = {"14": {"name": "Oblast", "ancestors": [], "descendants": ["75", "703", "76"]}}
    with patch.dict(ENTRY_DATA, {CONF_REGIONS: regions}):
        entry, push = await _setup(hass)
    push(_snap(("75", [_alert()]), ("76", [_alert()])))
    await hass.async_block_till_done()
    assert hass.states.get("sensor.uap_14_threat").attributes["coverage"] == "whole"
    # A saved region the tree no longer lists: the tree may be incomplete, so do not vouch for it.
    regions["14"]["descendants"].append("77")
    # The update reloads the entry: keep the real transports, and their DNS timers, out.
    sup = AsyncMock(mode="websocket", set_listener=MagicMock(),
                    set_mode_listener=MagicMock(), hold_seed=MagicMock())
    with patch("custom_components.ukraine_alarm_pro.TransportSupervisor", return_value=sup):
        hass.config_entries.async_update_entry(entry, data={**entry.data, CONF_REGIONS: regions})
        await hass.async_block_till_done()
    push = sup.set_listener.call_args[0][0]
    push(_snap(("75", [_alert()]), ("76", [_alert()])))
    await hass.async_block_till_done()
    assert hass.states.get("sensor.uap_14_threat").attributes["coverage"] == "partial"


async def test_coverage_follows_a_tree_that_arrives_during_the_alert(
    hass: HomeAssistant, enable_custom_integrations
):
    """No saved tree at start-up: the alert must not stay "partial" until it ends."""
    tree = {"states": [{"regionId": "14", "regionName": "Oblast", "regionChildIds": [
        {"regionId": "75", "regionName": "A"}, {"regionId": "76", "regionName": "B"}]}]}
    regions = {"14": {"name": "Oblast", "ancestors": [], "descendants": ["75", "76"]}}
    with patch.dict(ENTRY_DATA, {CONF_REGIONS: regions}):
        entry, push = await _setup(hass)
    push(_snap(("75", [_alert()]), ("76", [_alert()])))
    await hass.async_block_till_done()

    def coverage():
        return hass.states.get("sensor.uap_14_threat").attributes["coverage"]

    assert coverage() == "partial"
    await async_get_region_tree(hass, AsyncMock(return_value=tree))
    await hass.async_block_till_done()
    assert coverage() == "whole"
    # The daily refresh brings the same tree: nothing is read or published again.
    with patch.object(entry.runtime_data, "async_update_listeners") as publish:
        await async_get_region_tree(hass, AsyncMock(return_value=tree))
    publish.assert_not_called()


def test_copy_order_does_not_change_the_classification():
    a = _snap((HROMADA, [_alert(region=RAION)]), (RAION, [_alert()]))
    b = _snap((RAION, [_alert()]), (HROMADA, [_alert(region=RAION)]))
    assert _view(a, OBLAST_TREE) == _view(b, OBLAST_TREE)


def test_valid_clear_is_none():
    view = _view(_snap((RAION, [])), OBLAST_TREE)
    assert view.coverage == "none"
    assert view.coverage_by_type == {}
    assert view.affected_regions == ()
    assert view.affected_region_count == 0


def test_unknown_declaring_region_is_unrecognized_and_still_on():
    snap = _snap((HROMADA, [_alert(region="9999")]))
    view = _view(snap, HROMADA_TREE)
    assert view.coverage == "unrecognized"
    assert view.threat is ThreatLevel.AIR


def test_unrecognized_outranks_partial_but_not_whole():
    partial_and_unknown = _snap((RAION, [_alert("AIR")]), (HROMADA, [_alert("CHEMICAL", region="9999")]))
    assert _view(partial_and_unknown, OBLAST_TREE).coverage == "unrecognized"
    whole_and_unknown = _snap((OBLAST, [_alert("AIR")]), (HROMADA, [_alert("CHEMICAL", region="9999")]))
    assert _view(whole_and_unknown, OBLAST_TREE).coverage == "whole"


def test_region_without_descendants_and_affected_cap():
    many = [str(1000 + i) for i in range(MAX_AFFECTED_REGIONS + 5)]
    snap = _snap(*[(rid, [_alert()]) for rid in many])
    view = region_view(snap, OBLAST, [], many)
    assert view.coverage == "partial"
    assert len(view.affected_regions) == MAX_AFFECTED_REGIONS
    assert view.affected_region_count == MAX_AFFECTED_REGIONS + 5
    assert region_view(snap, "31", [], []).coverage == "none"


async def test_threat_sensor_exposes_coverage_without_touching_old_attributes(
    hass: HomeAssistant, enable_custom_integrations
):
    _, push = await _setup(hass)
    push(_snap((OBLAST, [_alert()]), (HROMADA, [_alert(region=OBLAST)])))
    await hass.async_block_till_done()
    state = hass.states.get("sensor.uap_703_threat")
    assert state.state == "air"
    attrs = state.attributes
    assert attrs["coverage"] == "whole"
    assert attrs["coverage_by_type"] == {"air": "whole"}
    assert attrs["affected_regions"] == [{"region_id": OBLAST, "region_name": f"name-{OBLAST}"}]
    assert attrs["affected_region_count"] == 1
    assert attrs["active_alert_count"] == 1
    assert attrs["active_threat_types"] == "air"
    assert hass.states.get("binary_sensor.uap_703_alert").state == "on"
    assert hass.states.get("sensor.uap_31_threat").attributes["coverage"] == "none"
