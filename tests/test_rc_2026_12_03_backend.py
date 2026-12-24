"""Blueprint, country diagnostics and snapshot checkpoint regressions."""

import asyncio
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock
from zoneinfo import ZoneInfo

import pytest
from homeassistant.helpers.storage import Store
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    async_capture_events,
    async_fire_time_changed,
)
from test_alert_history import _payload
from test_country_threats import _country_events, _feed
from test_event_notifications import CLEAR, ROOT, _action, _install
from test_features_0_7_0 import _setup, _stored

from custom_components.ukraine_alarm_pro.const import (
    RESTORE_MAX_AGE_SECONDS,
    SAVE_DELAY_SECONDS,
    STALE_AFTER_SECONDS,
    STORAGE_KEY,
    STORAGE_VERSION,
)
from custom_components.ukraine_alarm_pro.coordinator import AlarmCoordinator
from custom_components.ukraine_alarm_pro.diagnostics import (
    async_get_config_entry_diagnostics,
)
from custom_components.ukraine_alarm_pro.models import parse_alert_payload

T0 = datetime(2026, 12, 3, 12, tzinfo=UTC)
REGION_ID = "31"
REGION_NAME = "Регіон 31"
ENTRY_DATA = {
    "regions": {REGION_ID: {"name": REGION_NAME, "ancestors": [], "descendants": []}},
}


@pytest.fixture(autouse=True)
def _mock_region_cache(monkeypatch):
    monkeypatch.setattr(
        "custom_components.ukraine_alarm_pro.regions.async_refresh_region_cache", AsyncMock(),
    )


def _copy_blueprint(hass, domain, name):
    path = Path(domain, "ukraine_alarm_pro", name)
    dest = Path(hass.config.path("blueprints", str(path)))
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text((ROOT / path).read_text(encoding="utf-8"), encoding="utf-8")


def _map(*, region_id=REGION_ID, marker="2026-12-03T11:00:00Z"):
    return parse_alert_payload({
        "alerts": [{
            "regionId": region_id,
            "activeAlerts": [{
                "type": "AIR",
                "lastUpdate": marker,
                "activeAlertLevels": [{"alertLevel": "Red"}],
            }],
        }],
    })


@pytest.mark.parametrize("active", [False, True], ids=["quiet", "active"])
@pytest.mark.parametrize(("language", "message"), [
    ("uk", "ТЕСТ. Регіон 31: перевірка сповіщень. Це тестове повідомлення, а не оголошення тривоги."),
    ("en", "TEST. Регіон 31: notification check. This is a test message, not an alert announcement."),
])
async def test_test_notification_is_safe_in_either_alert_state(
    hass, enable_custom_integrations, language, message, active,
):
    _, push = await _setup(hass, ENTRY_DATA)
    push(_map() if active else CLEAR)
    _copy_blueprint(hass, "script", "test_notification.yaml")
    assert await async_setup_component(hass, "script", {
        "script": {"test_notification": {"use_blueprint": {
            "path": "ukraine_alarm_pro/test_notification.yaml",
            "input": {
                "region": REGION_NAME,
                "language": language,
                "test_actions": _action("test"),
            },
        }}},
    })
    delivered = async_capture_events(hass, "uap_test")
    await hass.services.async_call("script", "test_notification", blocking=True)
    assert [event.data["msg"] for event in delivered] == [message]


async def test_multi_region_blueprint_keeps_each_event_in_a_burst(
    hass, enable_custom_integrations,
):
    # All communities inherit the same declaration from their oblast. The
    # batch is deliberately larger than Home Assistant's default queue.
    oblast = "20"
    communities = [str(100 + i) for i in range(12)]
    regions = {
        oblast: {"name": "Область", "ancestors": [], "descendants": communities},
        **{
            rid: {"name": f"Громада {rid}", "ancestors": [oblast], "descendants": []}
            for rid in communities
        },
    }
    entry, push = await _setup(hass, {"regions": regions})
    entered, release = asyncio.Event(), asyncio.Event()

    async def hold_delivery(_call):
        entered.set()
        await release.wait()

    hass.services.async_register("uap_test", "hold_delivery", hold_delivery)
    await _install(
        hass, language="en", event_entity=[f"event.uap_{rid}_event" for rid in regions],
        on_started=[{"action": "uap_test.hold_delivery"}, *_action("started")],
        on_resynced=[],
    )
    delivered = async_capture_events(hass, "uap_test")
    alert = _map(region_id=oblast)
    push(alert)
    await hass.async_block_till_done()
    assert delivered == []  # Bootstrap is silent.
    push(CLEAR)
    await hass.async_block_till_done()
    delivered.clear()

    push(alert)
    push(CLEAR)
    await entered.wait()
    release.set()
    await hass.async_block_till_done()
    names = [info["name"] for info in regions.values()]
    assert [event.data["kind"] for event in delivered] == (
        ["started"] * len(regions) + ["cleared"] * len(regions)
    )
    assert [event.data["msg"].split(":")[0] for event in delivered] == names + names
    assert all("air raid alert since" in event.data["msg"] for event in delivered[:len(regions)])
    assert all("all clear" in event.data["msg"] for event in delivered[len(regions):])

    coordinator = entry.runtime_data
    coordinator._last_push_monotonic -= STALE_AFTER_SECONDS + 1
    push(alert)
    await hass.async_block_till_done()
    assert len(delivered) == 2 * len(regions)  # Recovery is not a live start.


@pytest.mark.parametrize(("profile", "language", "message"), [
    ("quiet", "uk", "Регіон 31. Тривог сьогодні: 0. Загальна тривалість: 0 хв."),
    ("busy", "en", "Регіон 31. Alerts today: 2. Total duration: 1 h 15 min."),
    ("gap", "uk", (
        "Регіон 31. Тривог сьогодні: 2. Загальна тривалість: 1 год 15 хв. "
        "Дані за сьогодні неповні, тож тривалість може бути неточною."
    )),
    ("gap", "en", (
        "Регіон 31. Alerts today: 2. Total duration: 1 h 15 min. "
        "Data for today is incomplete, so the total may be inaccurate."
    )),
])
async def test_daily_summary_message_has_calendar_totals(
    hass, enable_custom_integrations, freezer, profile, language, message,
):
    zone = ZoneInfo("Europe/Kyiv")
    await hass.config.async_set_time_zone(zone.key)
    # The two local times have different UTC offsets on the fall-back day.
    midnight = datetime(2026, 10, 25, tzinfo=zone)
    send_at = datetime(2026, 10, 25, 18, 30, tzinfo=zone)
    freezer.move_to(send_at - timedelta(seconds=2))
    entry, _ = await _setup(hass, ENTRY_DATA)
    hass.states.async_set(
        "event.uap_31_event", "unknown", {"region_id": REGION_ID, "region_name": REGION_NAME},
    )
    history = entry.runtime_data.history
    history.confirm([REGION_ID], midnight - timedelta(hours=1))
    if profile != "quiet":
        for start, end in (
            (midnight - timedelta(minutes=30), midnight + timedelta(minutes=45)),
            (send_at - timedelta(hours=2), send_at - timedelta(minutes=90)),
        ):
            history.handle_event("started", _payload("started", start, active=True))
            history.handle_event("cleared", _payload("cleared", end, active=False))
    if profile == "gap":
        history.mark_gap([REGION_ID])
    history.confirm([REGION_ID], dt_util.utcnow())

    _copy_blueprint(hass, "automation", "daily_summary.yaml")
    assert await async_setup_component(hass, "automation", {
        "automation": {"use_blueprint": {
            "path": "ukraine_alarm_pro/daily_summary.yaml",
            "input": {
                "event_entity": "event.uap_31_event",
                "summary_time": "18:30:00",
                "language": language,
                "notify_actions": _action("summary"),
            },
        }},
    })
    delivered = async_capture_events(hass, "uap_test")
    service_calls = async_capture_events(hass, "call_service")
    await hass.async_block_till_done()
    assert delivered == []

    # The schedule itself is HA's time trigger; the message is ours.
    (automation_id,) = hass.states.async_entity_ids("automation")
    await hass.services.async_call(
        "automation", "trigger", {"entity_id": automation_id}, blocking=True
    )
    await hass.async_block_till_done()
    assert [event.data["msg"] for event in delivered] == [message]
    # Templates render "31" as a number; the action schema reads it back as a string.
    assert [
        {"region_id": str(event.data["service_data"]["region_id"])} for event in service_calls
        if event.data["domain"] == "ukraine_alarm_pro" and event.data["service"] == "get_summary"
    ] == [{"region_id": REGION_ID}]
    # Detach the 18:30 time trigger so no timer outlives the test.
    await hass.services.async_call(
        "automation", "turn_off", {"entity_id": automation_id}, blocking=True
    )


async def test_country_diagnostics_retain_only_the_latest_transition_until_unload(
    hass, enable_custom_integrations, freezer,
):
    freezer.move_to(T0)
    entry, push = await _setup(hass, ENTRY_DATA)
    coordinator = entry.runtime_data
    events = _country_events(hass)

    async def transitions():
        diagnostics = await async_get_config_entry_diagnostics(hass, entry)
        return diagnostics["country_last_transitions"]

    push(parse_alert_payload(_feed(hasTacticalAviation=True)))
    assert await transitions() == {}
    assert events == []  # The first active value is just a baseline.

    freezer.tick(timedelta(seconds=1))
    push(parse_alert_payload(_feed(
        hasTacticalAviation=True, hasBallistics=True,
        lastBallisticsUpdateTime=T0.isoformat(),
        hasBoats=True, lastBoatsUpdateTime="2026-02-30T00:00:00Z",
    )))
    await hass.async_block_till_done()
    records = await transitions()
    assert set(records) == {"ballistics", "missile_carriers"}
    for event in events:
        assert records[event["threat"]] == {
            "previous": event["previous"], "current": event["current"],
            "timestamp_usable": event["threat"] == "ballistics",
            "event_type": event["event_type"], "origin": event["origin"],
            "observed_at": dt_util.utcnow().isoformat(),
        }

    freezer.tick(timedelta(seconds=1))
    push(parse_alert_payload(_feed(hasTacticalAviation=True, hasBallistics=True, hasBoats=True)))
    assert await transitions() == records  # Even a changed timestamp cannot replace the record.
    assert len(events) == 2

    freezer.tick(timedelta(seconds=1))
    push(parse_alert_payload(_feed(hasTacticalAviation=True, hasBallistics=True, hasBoats=True,
                                  boatsRockets=True)))
    freezer.tick(timedelta(seconds=1))
    push(parse_alert_payload(_feed(hasTacticalAviation=True, hasBallistics=True, hasBoats=True)))
    assert (await transitions())["missile_carriers"] == {
        "previous": "launch", "current": "active", "timestamp_usable": False,
        "event_type": None, "origin": "live", "observed_at": dt_util.utcnow().isoformat(),
    }
    assert [event["event_type"] for event in events] == ["started", "started", "launch"]

    coordinator._country_monotonic = None
    freezer.tick(timedelta(seconds=1))
    push(parse_alert_payload(_feed(hasTacticalAviation=True, hasBoats=True)))
    final = await transitions()
    assert final["ballistics"] == {
        "previous": "active", "current": "none", "timestamp_usable": False,
        "event_type": events[-1]["event_type"], "origin": events[-1]["origin"],
        "observed_at": dt_util.utcnow().isoformat(),
    }
    assert events[-1]["event_type"] == "cleared"
    assert events[-1]["origin"] == "recovery"

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert coordinator.country_last_transitions == {}


def _confirmation_key(entry):
    return f"{STORAGE_KEY}.confirmation.{entry.entry_id}"


@pytest.mark.parametrize("changing", [False, True], ids=["quiet", "changing"])
async def test_snapshot_fixed_timer_writes_only_small_checkpoints_on_quiet_trace(
    hass, enable_custom_integrations, hass_storage, freezer, monkeypatch, changing,
):
    freezer.move_to(T0)
    entry, push = await _setup(hass, ENTRY_DATA)
    checkpoint_key = _confirmation_key(entry)
    writes = []
    save = Store.async_save

    async def record(store, data):
        if store.key in (STORAGE_KEY, checkpoint_key):
            writes.append((store.key, len(json.dumps(data))))
        await save(store, data)

    monkeypatch.setattr(Store, "async_save", record)

    for tick in range(1, 5):
        # Several pushes inside each interval exercise the fixed timer even
        # when no quiet stretch is long enough for a trailing debounce.
        for offset in (60, 120, 240):
            now = T0 + timedelta(seconds=(tick - 1) * SAVE_DELAY_SECONDS + offset)
            freezer.move_to(now)
            marker = now.isoformat() if changing else T0.isoformat()
            push(_map(marker=marker))
        now = T0 + timedelta(seconds=tick * SAVE_DELAY_SECONDS + 1)
        freezer.move_to(now)
        async_fire_time_changed(hass, now)
        await hass.async_block_till_done()

    full = [size for key, size in writes if key == STORAGE_KEY]
    checkpoints = [size for key, size in writes if key == checkpoint_key]
    assert len(full) == (4 if changing else 1)
    assert len(checkpoints) == (0 if changing else 3)
    assert all(size < min(full) for size in checkpoints)
    if checkpoints:
        assert hass_storage[checkpoint_key]["data"]["confirmed_at"] == (
            T0 + timedelta(seconds=3 * SAVE_DELAY_SECONDS + 240)
        ).isoformat()


async def test_unload_saves_how_fresh_an_unchanged_map_was(
    hass, enable_custom_integrations, hass_storage, freezer,
):
    """Otherwise the restored map looks older than the copy in the HTTP cache."""
    freezer.move_to(T0)
    entry, push = await _setup(hass, ENTRY_DATA)
    push(_map())
    await entry.runtime_data.async_save_now()
    freezer.tick(timedelta(seconds=SAVE_DELAY_SECONDS - 60))
    push(_map())
    assert await hass.config_entries.async_unload(entry.entry_id)
    checkpoint = hass_storage[_confirmation_key(entry)]["data"]
    assert checkpoint["confirmed_at"] == dt_util.utcnow().isoformat()


async def test_restored_generation_needs_transport_confirmation_before_checkpoint(
    hass, enable_custom_integrations, hass_storage, freezer,
):
    freezer.move_to(T0)
    entry, push = await _setup(hass, ENTRY_DATA)
    push(_map())
    await entry.runtime_data.async_save_now()
    initial_map = hass_storage[STORAGE_KEY]

    freezer.tick(timedelta(seconds=SAVE_DELAY_SECONDS + 1))
    restored = AlarmCoordinator(
        hass, entry, entry.runtime_data.supervisor, Store(hass, STORAGE_VERSION, STORAGE_KEY),
    )
    await restored.async_restore()
    assert restored.data is not None
    assert restored.last_push is None
    await restored.async_save_now()
    assert _confirmation_key(entry) not in hass_storage

    restored.handle_snapshot(_map())
    await restored.async_save_now()
    assert hass_storage[STORAGE_KEY] == initial_map
    assert hass_storage[_confirmation_key(entry)]["data"]["confirmed_at"] == dt_util.utcnow().isoformat()


@pytest.mark.parametrize(
    ("map_version", "checkpoint_version", "restores"),
    [
        ("old", "old", False),
        ("old", "new", False),  # New checkpoint reaches disk while map is still old.
        ("new", "old", True),   # New map reaches disk while checkpoint is still old.
        ("new", "new", True),
    ],
)
async def test_snapshot_restore_pairs_only_the_matching_generation_after_interrupted_writes(
    hass, enable_custom_integrations, hass_storage, freezer,
    map_version, checkpoint_version, restores,
):
    freezer.move_to(T0)
    entry, push = await _setup(hass, ENTRY_DATA)
    coordinator = entry.runtime_data
    checkpoint_key = _confirmation_key(entry)
    saved_maps = {}
    checkpoints = {}
    for version, snapshot, start in (
        ("old", _map(), T0),
        ("new", _map(region_id="32"), T0 + timedelta(hours=7)),
    ):
        freezer.move_to(start)
        push(snapshot)
        await coordinator.async_save_now()
        saved_maps[version] = hass_storage[STORAGE_KEY]

        freezer.tick(timedelta(seconds=SAVE_DELAY_SECONDS))
        push(snapshot)
        await coordinator.async_save_now()
        checkpoints[version] = hass_storage[checkpoint_key]

    freezer.move_to(T0 + timedelta(hours=8))
    hass_storage[STORAGE_KEY] = saved_maps[map_version]
    hass_storage[checkpoint_key] = checkpoints[checkpoint_version]
    restored = AlarmCoordinator(
        hass, entry, coordinator.supervisor, Store(hass, STORAGE_VERSION, STORAGE_KEY),
    )
    await restored.async_restore()
    if restores:
        assert set(restored.data.regions) == {"32"}
        assert restored.last_push is None
    else:
        assert restored.data is None


async def test_matching_snapshot_checkpoint_extends_restore_only_through_max_age(
    hass, enable_custom_integrations, hass_storage, freezer,
):
    freezer.move_to(T0)
    entry, push = await _setup(hass, ENTRY_DATA)
    coordinator = entry.runtime_data

    for now in (T0, T0 + timedelta(hours=7)):
        freezer.move_to(now)
        push(_map())
        await coordinator.async_save_now()

    assert hass_storage[STORAGE_KEY]["data"]["saved_at"] == T0.isoformat()
    freezer.tick(timedelta(seconds=RESTORE_MAX_AGE_SECONDS))
    restored = AlarmCoordinator(
        hass, entry, coordinator.supervisor, Store(hass, STORAGE_VERSION, STORAGE_KEY),
    )
    await restored.async_restore()
    assert restored.data is not None
    assert restored.last_push is None

    freezer.tick(timedelta(seconds=1))
    expired = AlarmCoordinator(
        hass, entry, coordinator.supervisor, Store(hass, STORAGE_VERSION, STORAGE_KEY),
    )
    await expired.async_restore()
    assert expired.data is None


async def test_unrelated_checkpoint_cannot_extend_a_legacy_map(
    hass, enable_custom_integrations, hass_storage, freezer,
):
    freezer.move_to(T0)
    entry, _ = await _setup(hass, ENTRY_DATA)
    hass_storage[STORAGE_KEY] = _stored(T0.isoformat())
    hass_storage[_confirmation_key(entry)] = {
        **_stored(T0.isoformat()),
        "key": _confirmation_key(entry),
        "data": {"generation": "unrelated", "confirmed_at": (T0 + timedelta(hours=1)).isoformat()},
    }
    freezer.tick(timedelta(seconds=RESTORE_MAX_AGE_SECONDS + 1))
    restored = AlarmCoordinator(
        hass, entry, entry.runtime_data.supervisor, Store(hass, STORAGE_VERSION, STORAGE_KEY),
    )
    await restored.async_restore()
    assert restored.data is None


async def test_entry_removal_also_removes_the_snapshot_checkpoint(
    hass, enable_custom_integrations, hass_storage
):
    from custom_components.ukraine_alarm_pro import async_remove_entry
    from custom_components.ukraine_alarm_pro.const import (
        snapshot_confirmation_storage_key,
    )

    entry, _push = await _setup(hass)
    key = snapshot_confirmation_storage_key(entry.entry_id)
    hass_storage[key] = {"version": 1, "data": {"generation": "x", "confirmed_at": "2026-01-01T00:00:00+00:00"}}
    assert await hass.config_entries.async_unload(entry.entry_id)
    await async_remove_entry(hass, entry)
    await hass.async_block_till_done()
    assert key not in hass_storage
