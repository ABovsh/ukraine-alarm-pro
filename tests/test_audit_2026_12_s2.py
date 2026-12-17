"""Regression tests for the verified findings of audit slice S2 (coordinator)."""

from custom_components.ukraine_alarm_pro.config_flow import _selected_regions
from custom_components.ukraine_alarm_pro.regions import validate_region_tree


def _tree(*, with_districts: bool, moved: bool = False):
    districts = [{"regionId": "75", "regionName": "District A"},
                 {"regionId": "76", "regionName": "District B"}]
    oblast = {"regionId": "14", "regionName": "Oblast"}
    other = {"regionId": "15", "regionName": "Other", "regionChildIds": []}
    if with_districts:
        oblast["regionChildIds"] = districts[:1] if moved else districts
        if moved:
            other["regionChildIds"] = districts[1:]
    city = {"regionId": "31", "regionName": "City"}
    return validate_region_tree({"states": [oblast, other, city]})


def test_s2_01_a_missing_branch_does_not_erase_stored_districts():
    stored = _selected_regions(_tree(with_districts=True), ["14"])
    assert stored["14"]["descendants"] == ["75", "76"]
    # The service answers without the oblast's children while another region is added.
    selected = _selected_regions(_tree(with_districts=False), ["14", "31"], stored)
    assert selected["14"]["descendants"] == ["75", "76"]
    assert selected["31"]["descendants"] == []


def test_s2_01_a_district_moved_to_another_oblast_is_dropped():
    stored = _selected_regions(_tree(with_districts=True), ["14"])
    selected = _selected_regions(_tree(with_districts=True, moved=True), ["14"], stored)
    assert selected["14"]["descendants"] == ["75"]


def test_s2_02_a_missing_launch_flag_says_nothing_about_the_mig():
    from custom_components.ukraine_alarm_pro.models import MigState, parse_mig

    alerts = [{"type": "Savasleika", "startDate": "2026-12-17T01:00:00Z"}]
    notes = {"hasMig": True, "migType": "Savasleika"}
    assert parse_mig({"migAlerts": alerts, "mapNotifications": {**notes, "migRockets": True}}).status == "launch"
    assert parse_mig({"migAlerts": alerts, "mapNotifications": {**notes, "migRockets": False}}).status == "takeoff"
    # Absent or damaged: neither a launch nor its end.
    assert parse_mig({"migAlerts": alerts, "mapNotifications": notes}) is None
    assert parse_mig({"migAlerts": alerts, "mapNotifications": {**notes, "migRockets": "yes"}}) is None
    # No MiG at all needs no launch flag.
    assert parse_mig({"migAlerts": [], "mapNotifications": {"hasMig": False}}) == MigState()


def _hub_events(steps):
    """Feed (origin, RegionState) steps to an event hub; return the event types."""
    from custom_components.ukraine_alarm_pro.events import AlertEventHub

    hub, seen = AlertEventHub(), []
    hub.add_listener("31", lambda event_type, data: seen.append(event_type))
    for minute, (origin, state) in enumerate(steps):
        hub.accept({"31": ("City", state)}, origin=origin,
                   observed_at=f"2026-12-17T0{minute // 60}:{minute % 60:02d}:00+00:00")
    return seen


def test_s2_05_a_new_declaration_after_a_gap_escalates_on_its_own_red():
    from datetime import datetime

    from custom_components.ukraine_alarm_pro.events import RegionState

    old = "2026-12-17T00:00:00+00:00"
    new = "2026-12-17T02:00:00+00:00"
    def air(level, declared):
        return RegionState(
            active=True, threat_types=("air",), air_level=level,
            declared_started_at=declared, air_started=datetime.fromisoformat(declared),
        )
    common = [("bootstrap", RegionState()), ("live", air("none", old)), ("live", air("red", old))]
    # After the gap the region has a different declaration, colour not yet known.
    replaced = _hub_events([*common, ("recovery", air("unknown", new)), ("live", air("red", new))])
    assert replaced[-1] == "escalated"
    # The same declaration losing and regaining its colour is not a new escalation.
    same = _hub_events([*common, ("recovery", air("unknown", old)), ("live", air("red", old))])
    assert same[-1] == "updated"


async def test_s2_03_a_journal_that_reads_again_keeps_this_sessions_alerts():
    from datetime import timedelta

    import pytest
    from test_alert_history import T0, _hist, _payload
    from test_audit_2026_12_d import _FlakyLoadStore, _saved_journal

    saved = await _saved_journal()
    old_ids = [ep["episode_id"] for ep in saved["episodes"]]
    store = _FlakyLoadStore(saved, fail_loads=2, cause=PermissionError("denied"))
    start = T0 + timedelta(days=1)
    history, clock = _hist(store, now=start)
    await history.async_load()
    for minute in range(20):
        clock["now"] = start + timedelta(minutes=minute)
        history.confirm(["31"], clock["now"])
        if minute == 5:
            history.handle_event("started", _payload("started", clock["now"], active=True))
        if minute == 10:
            history.handle_event("cleared", _payload("cleared", clock["now"], active=False))
    with pytest.raises(Exception, match="unreadable"):
        await history.async_flush()
    assert store.saves == 0

    session_ids = [ep["episode_id"] for ep in history.history("31", 5)]
    await history.async_flush()  # readable again: both journals, one write
    assert store.saves == 1 and history.recovered
    episodes = store.data["episodes"]
    assert [ep["episode_id"] for ep in episodes][: len(old_ids)] == old_ids
    assert len(episodes) == len(old_ids) + 1
    assert history.history("31", 1)[0]["episode_id"] == session_ids[0]
    assert history.last_cleared("31") == start + timedelta(minutes=10)
    # Between the old journal's last confirmation and this session's first data: a gap.
    assert (saved["confirmed"]["31"], start.isoformat()) in [tuple(g) for g in store.data["gaps"]["31"]]


async def test_s2_03_the_coordinator_refreshes_journal_sensors_without_a_reload(
    hass, enable_custom_integrations
):
    from unittest.mock import patch

    from test_entities import _setup

    entry, _push = await _setup(hass)
    coordinator = entry.runtime_data

    async def flush():
        coordinator.history.recovered = True

    with (
        patch.object(coordinator.history, "async_flush", side_effect=flush),
        patch.object(coordinator, "async_update_percentages") as refresh,
        patch.object(hass.config_entries, "async_schedule_reload") as reload,
    ):
        await coordinator.async_flush_history()
    refresh.assert_called_once_with()
    reload.assert_not_called()
    assert coordinator.history.recovered is False


async def test_s2_04_a_new_reason_alone_does_not_rewrite_the_journal():
    from datetime import timedelta

    from test_alert_history import T0, FakeStore, _hist, _payload

    store, beat = FakeStore(), FakeStore()
    history, clock = _hist(store, heartbeat_store=beat)
    await history.async_load()
    history.handle_event("started", _payload("started", T0, active=True, level="red"))
    await history.async_flush()
    saves = store.saves
    for minute in range(1, 5):
        clock["now"] = T0 + timedelta(minutes=minute)
        # A new reason or coverage: the persisted episode is the same.
        history.handle_event("updated", _payload("updated", clock["now"], active=True, level="red"))
        await history.async_flush()
    assert store.saves == saves
    assert beat.data["confirmed"]["31"] == clock["now"].isoformat()
    # A new threat type is part of the episode and is saved.
    history.handle_event("updated", _payload("updated", clock["now"], active=True, level="red",
                                             types=("air", "artillery")))
    await history.async_flush()
    assert store.saves == saves + 1


async def test_s2_06_a_change_in_one_region_does_not_rescan_the_others(
    hass, enable_custom_integrations
):
    from unittest.mock import patch

    from test_entities import _setup

    entry, _push = await _setup(hass)
    coordinator = entry.runtime_data
    assert len(coordinator._regions) > 1
    scanned = []
    original = coordinator.history.last_cleared

    def last_cleared(region_id):
        scanned.append(region_id)
        return original(region_id)

    with patch.object(coordinator.history, "last_cleared", side_effect=last_cleared):
        coordinator.async_update_percentages(region_ids=["31"])
        assert scanned == ["31"]
        scanned.clear()
        coordinator.async_update_percentages()  # timer, clock jump, recovery: all
        assert sorted(scanned) == sorted(coordinator._regions)
