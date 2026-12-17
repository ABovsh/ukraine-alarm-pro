"""Defects from the 2026-12 diff audit (D-01…D-09), each reproduced before its fix."""

import json
from datetime import timedelta
from pathlib import Path
from unittest.mock import AsyncMock, patch

from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_capture_events
from test_entities import _setup
from test_event_notifications import CLEAR, ROOT, _action, _air, _install

from custom_components.ukraine_alarm_pro.api.ws import _publication
from custom_components.ukraine_alarm_pro.models import parse_alert_payload

EVENTS = ["event.uap_31_event", "event.uap_703_event"]


async def _reload(hass, entry):
    sup = AsyncMock()
    sup.mode = "websocket"
    sup.set_listener = sup.set_mode_listener = lambda listener: None
    with patch("custom_components.ukraine_alarm_pro.TransportSupervisor", return_value=sup):
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()


async def test_d01_two_transitions_in_one_millisecond_both_notify(
    hass, enable_custom_integrations
):
    """A WS batch can start and escalate a region within one millisecond.

    The event entity's state is that millisecond, so the escalation is written
    directly with the start's state: Home Assistant versions differ in which
    clock the entity reads, and a patched one cannot force the collision.
    """
    _, push = await _setup(hass)
    await _install(hass, event_entity=EVENTS)
    events = async_capture_events(hass, "uap_test")
    push(CLEAR)
    await hass.async_block_till_done()
    push(_air("Yellow"))
    await hass.async_block_till_done()
    started = hass.states.get("event.uap_31_event")
    assert started.attributes["event_type"] == "started"

    escalated = {
        **started.attributes,
        "event_type": "escalated",
        "transition_id": f"{started.attributes['transition_id']}-next",
        "current": {**started.attributes["current"], "air_level": "red"},
    }
    hass.states.async_set("event.uap_31_event", started.state, escalated)
    await hass.async_block_till_done()
    assert [e.data["kind"] for e in events] == ["started", "escalation"]

    # The same transition written again (an attribute refresh) is not a new event.
    hass.states.async_set("event.uap_31_event", started.state, {**escalated, "extra": 1})
    await hass.async_block_till_done()
    assert [e.data["kind"] for e in events] == ["started", "escalation"]


async def test_d03_reload_does_not_replay_the_last_region_event(
    hass, enable_custom_integrations
):
    entry, push = await _setup(hass)
    await _install(hass, event_entity=EVENTS)
    events = async_capture_events(hass, "uap_test")
    push(_air())
    await hass.async_block_till_done()
    with patch.object(dt_util, "utcnow", return_value=dt_util.utcnow() + timedelta(seconds=1)):
        push(CLEAR)
    await hass.async_block_till_done()
    before = hass.states.get("event.uap_31_event")
    assert [e.data["kind"] for e in events] == ["cleared"]

    await _reload(hass, entry)
    after = hass.states.get("event.uap_31_event")
    assert after.attributes["transition_id"] == before.attributes["transition_id"]
    assert [e.data["kind"] for e in events] == ["cleared"]


async def test_d03_reload_does_not_replay_the_last_country_event(
    hass, enable_custom_integrations
):
    from test_country_threats import COUNTRY_EVENT, _feed

    entry, push = await _setup(hass)
    name = "country_threat_notify.yaml"
    relative = f"automation/ukraine_alarm_pro/{name}"
    dest = Path(hass.config.path("blueprints", relative))
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text((ROOT / relative).read_text(encoding="utf-8"), encoding="utf-8")
    assert await async_setup_component(hass, "automation", {"automation": [
        {"alias": "Country", "use_blueprint": {
            "path": f"ukraine_alarm_pro/{name}",
            "input": {"event_entity": COUNTRY_EVENT, "notify_action": _action("uk")},
        }},
    ]})
    await hass.async_block_till_done()
    events = async_capture_events(hass, "uap_test")
    push(parse_alert_payload(_feed()))
    await hass.async_block_till_done()
    push(parse_alert_payload(_feed(hasBallistics=True)))
    await hass.async_block_till_done()
    assert len(events) == 1

    await _reload(hass, entry)
    hass.states.async_set("binary_sensor.uap_data_stale", "off")
    await hass.async_block_till_done()
    assert len(events) == 1


async def test_d02_daily_summary_does_not_claim_observed_time_only(
    hass, enable_custom_integrations
):
    """The total spans an outage inside an alert, so it is not observed time only."""
    from test_alert_history import _payload
    from test_rc_2026_12_03_backend import _copy_blueprint

    entry, _push = await _setup(hass)
    await hass.config.async_set_time_zone("Europe/Kyiv")
    history = entry.runtime_data.history
    end = dt_util.utcnow().replace(hour=14, minute=0, second=0, microsecond=0)
    start = end - timedelta(minutes=130)
    history._now = lambda: end + timedelta(minutes=10)
    history.confirm(["31"], start - timedelta(days=1))
    history.handle_event("started", _payload("started", start, active=True))
    history.confirm(["31"], start + timedelta(minutes=10))
    history.mark_gap(["31"])
    history.handle_event("resynced", _payload("resynced", end, active=False, origin="recovery"))
    assert history.calendar("31")["today"]["gap_seconds"] == 7200

    _copy_blueprint(hass, "automation", "daily_summary.yaml")
    assert await async_setup_component(hass, "automation", {"automation": {"use_blueprint": {
        "path": "ukraine_alarm_pro/daily_summary.yaml",
        "input": {"event_entity": "event.uap_31_event", "summary_time": "18:30:00",
                  "language": "en", "notify_actions": _action("summary")},
    }}})
    await hass.async_block_till_done()
    events = async_capture_events(hass, "uap_test")
    automation, = hass.states.async_entity_ids("automation")
    for action in ("trigger", "turn_off"):
        await hass.services.async_call("automation", action, {"entity_id": automation}, blocking=True)
    message, = [e.data["msg"] for e in events]
    assert "Total duration: 2 h 10 min." in message
    assert "only observed time" not in message
    assert message.endswith("Data for today is incomplete, so the total may be inaccurate.")


def _render_week(week, coverage_start):
    import subprocess

    card = Path(__file__).parent.parent / "custom_components/ukraine_alarm_pro/frontend/ukraine-alarm-pro-card.js"
    harness = (Path(__file__).parent / "card_render_harness.js").read_text().split("const episodes =")[0]
    program = harness + """
const data = JSON.parse(fs.readFileSync(0, "utf8"));
const card = new Card();
const h = hass({language:"en"});
h.entities["sensor.week"] = reg("alert_percentage_7d");
h.states["sensor.week"] = {state:"unknown", attributes:{region_id:"31", quality:data.rolling_7d.quality, coverage_complete:false}};
card.setConfig({sections:["stats"], hide:["stats.day", "stats.month", "stats.today"]});
card._hass = h;
card._stats = {rid:"31", summary:data, episodes:[]};
card._render();
console.log(card.shadowRoot.innerHTML.split("<ha-card").pop());
"""
    return subprocess.check_output(
        ["node", "-e", program, "audit", str(card)], text=True, timeout=8,
        input=json.dumps({"rolling_7d": week, "coverage_start": coverage_start}),
    )


async def test_d04_young_journal_with_a_small_gap_still_warns(hass):
    """Two hours of history plus a ten-minute gap is not "nearly complete"."""
    from test_alert_history import T0, _hist, _payload

    history, clock = _hist(now=T0)
    await history.async_load()
    history.confirm(["31"], T0)
    start = T0 + timedelta(minutes=20)
    history.handle_event("started", _payload("started", start, active=True))
    history.handle_event("cleared", _payload("cleared", start + timedelta(minutes=30), active=False))
    history.confirm(["31"], T0 + timedelta(hours=1))
    history.mark_gap(["31"])
    history.confirm(["31"], T0 + timedelta(minutes=70))
    clock["now"] = T0 + timedelta(hours=2)
    history.confirm(["31"], clock["now"])
    week = history.rolling_pair("31", now=clock["now"])[604800]
    assert week["percentage"] is None and week["gap_seconds"] == 600
    assert week["only_gaps"] is False
    html = _render_week(week, T0.isoformat())
    assert 'class="lamp warn"' in html
    assert "nearly complete" not in html


def _render_states(states, config):
    import subprocess

    card = Path(__file__).parent.parent / "custom_components/ukraine_alarm_pro/frontend/ukraine-alarm-pro-card.js"
    harness = (Path(__file__).parent / "card_render_harness.js").read_text().split("const episodes =")[0]
    program = harness + """
const input = JSON.parse(fs.readFileSync(0, "utf8"));
const card = new Card();
const h = hass({language:"en"});
h.states = input.states;
if (!input.states["binary_sensor.uap_data_stale"]) delete h.entities["binary_sensor.uap_data_stale"];
card.setConfig(input.config);
card.hass = h;
console.log(card.shadowRoot.innerHTML.split("<ha-card").pop());
"""
    return subprocess.check_output(
        ["node", "-e", program, "audit", str(card)], text=True, timeout=8,
        input=json.dumps({"states": states, "config": config}),
    )


async def test_d09_card_without_the_stale_diagnostic_uses_the_last_update(
    hass, enable_custom_integrations
):
    """A disabled freshness diagnostic must not turn an unconfirmed map into "All quiet"."""
    from homeassistant.helpers import entity_registry as er

    entry, push = await _setup(hass)
    push(CLEAR)
    await hass.async_block_till_done()
    assert await hass.config_entries.async_unload(entry.entry_id)
    diagnostic = "binary_sensor.uap_data_stale"
    er.async_get(hass).async_update_entity(diagnostic, disabled_by=er.RegistryEntryDisabler.USER)
    sup = AsyncMock()
    sup.mode = "websocket"
    sup.set_listener = sup.set_mode_listener = lambda listener: None
    with patch("custom_components.ukraine_alarm_pro.TransportSupervisor", return_value=sup):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert entry.runtime_data.last_push is None
    states = {
        s.entity_id: {"state": s.state, "attributes": dict(s.attributes)}
        for s in hass.states.async_all()
        if s.entity_id.startswith(("binary_sensor.uap_", "sensor.uap_"))
    }
    assert states.get(diagnostic, {}).get("state") in {None, "unavailable"}
    assert states["binary_sensor.uap_31_alert"]["state"] == "off"
    lists = {"entities": ["binary_sensor.uap_31_alert", "binary_sensor.uap_703_alert"], "language": "en"}
    single = {"entity": "binary_sensor.uap_31_alert", "language": "en"}

    # No snapshot since the reload: the restored quiet map is not confirmed.
    for config in (lists, single):
        assert "All quiet" not in _render_states(states, config)

    # A fresh snapshot confirms it; an old one does not.
    for minutes, quiet in ((1, True), (20, False)):
        harness_now = dt_util.parse_datetime("2026-09-15T12:30:00+00:00")  # card_render_harness.js clock
        stamp = (harness_now - timedelta(minutes=minutes)).isoformat()
        states["sensor.uap_last_update"] = {"state": stamp, "attributes": {}}
        for config in (lists, single):
            assert ("All quiet" in _render_states(states, config)) is quiet


async def _country_run(hass, frames):
    """Feed WS publications to a loaded country blueprint; return sent messages."""
    from test_country_threats import COUNTRY_EVENT
    from test_rc_2026_12_03_backend import _copy_blueprint

    _entry, push = await _setup(hass)
    _copy_blueprint(hass, "automation", "country_threat_notify.yaml")
    assert await async_setup_component(hass, "automation", {"automation": {"use_blueprint": {
        "path": "ukraine_alarm_pro/country_threat_notify.yaml",
        "input": {"event_entity": COUNTRY_EVENT, "language": "en", "notify_action": _action("sent")},
    }}})
    await hass.async_block_till_done()
    events = async_capture_events(hass, "uap_test")
    now = dt_util.utcnow()
    seen = []
    for raw in frames:
        now += timedelta(seconds=3)
        with patch.object(dt_util, "utcnow", return_value=now):
            push(_publication({"result": {"channel": "updateMap", "data": {"data": raw}}}))
        await hass.async_block_till_done()
        seen.append((hass.states.get("sensor.uap_ballistics").state,
                     hass.states.get("sensor.uap_missile_carriers").state))
    return [e.data["msg"] for e in events], seen, hass.states.get(COUNTRY_EVENT)


async def test_d05_empty_country_object_makes_threats_unknown(hass, enable_custom_integrations):
    from test_country_threats import _feed

    empty = _feed()
    empty["mapNotifications"] = {}
    sent, seen, event = await _country_run(hass, [_feed(hasBallistics=True), empty, _feed()])
    assert [ballistics for ballistics, _ in seen] == ["active", "unknown", "none"]
    # The clear after an unknown stretch is a recovery, which the blueprint skips by default.
    assert event.attributes["origin"] == "recovery"
    assert sent == []


async def test_d06_missing_launch_flag_does_not_repeat_the_launch(hass, enable_custom_integrations):
    from test_country_threats import _feed

    launch = {"hasBoats": True, "boatsRockets": True, "lastBoatsRocketsUpdateTime": "2026-11-12T18:05:00Z"}
    partial = _feed(**launch)
    del partial["mapNotifications"]["boatsRockets"]
    sent, seen, _event = await _country_run(
        hass, [_feed(hasBoats=True), _feed(**launch), partial, _feed(**launch)]
    )
    assert [carriers for _, carriers in seen] == ["active", "launch", "unknown", "launch"]
    assert sent == ["Country-wide · missile carriers · missile launch"]


class _FailWrites:
    """Make HA's own Store write fail for matching keys, as a full disk would.

    HA logs the WriteError and returns from async_save normally. Used as a
    context manager so the patch is gone before the storage fixture tears down.
    """

    def __init__(self, key_part):
        from homeassistant.exceptions import HomeAssistantError
        from homeassistant.helpers import storage

        original = storage.Store._async_write_data

        async def write(store, *args):
            if key_part in store.key:
                raise storage.WriteError(HomeAssistantError("disk full"))
            return await original(store, *args)

        self._patch = patch.object(storage.Store, "_async_write_data", write)

    def __enter__(self):
        self._patch.start()

    def __exit__(self, *exc):
        self._patch.stop()


async def test_d07_failed_snapshot_write_is_retried(
    hass, enable_custom_integrations, hass_storage, freezer, monkeypatch
):
    # Time jumps here; keep the region cache refresh (a real DNS lookup) out of it.
    monkeypatch.setattr(
        "custom_components.ukraine_alarm_pro.regions.async_refresh_region_cache", AsyncMock()
    )
    from custom_components.ukraine_alarm_pro.const import (
        SAVE_DELAY_SECONDS,
        STORAGE_KEY,
    )

    entry, push = await _setup(hass)
    coordinator = entry.runtime_data
    push(CLEAR)
    await coordinator.async_save_now()
    assert hass_storage[STORAGE_KEY]["data"]["regions"] == {}

    with _FailWrites(STORAGE_KEY):
        freezer.tick(timedelta(seconds=SAVE_DELAY_SECONDS + 5))
        push(_air())
        await coordinator.async_save_now()
    assert hass_storage[STORAGE_KEY]["data"]["regions"] == {}  # the disk said no

    freezer.tick(timedelta(seconds=SAVE_DELAY_SECONDS + 5))
    push(_air())
    await coordinator.async_save_now()
    assert "31" in hass_storage[STORAGE_KEY]["data"]["regions"]


async def test_d08_failed_journal_write_is_retried(
    hass, enable_custom_integrations, hass_storage, freezer, monkeypatch
):
    # Time jumps here; keep the region cache refresh (a real DNS lookup) out of it.
    monkeypatch.setattr(
        "custom_components.ukraine_alarm_pro.regions.async_refresh_region_cache", AsyncMock()
    )
    from custom_components.ukraine_alarm_pro.history import history_storage_key

    entry, push = await _setup(hass)
    coordinator = entry.runtime_data
    key = history_storage_key(entry.entry_id)
    push(_air())
    await hass.async_block_till_done()
    await coordinator.async_flush_history()
    assert "31" in hass_storage[key]["data"]["active"]

    with _FailWrites(key):
        freezer.tick(timedelta(seconds=305))
        push(CLEAR)
        await hass.async_block_till_done()
        await coordinator.async_flush_history()
    assert "31" in hass_storage[key]["data"]["active"]  # the disk said no

    freezer.tick(timedelta(seconds=305))
    push(CLEAR)
    await hass.async_block_till_done()
    await coordinator.async_flush_history()
    assert "31" not in hass_storage[key]["data"]["active"]


class _FlakyLoadStore:
    """A journal file that is briefly unreadable (I/O error) or damaged (bad JSON)."""

    def __init__(self, data, fail_loads, cause):
        self.data = data
        self.fail_loads = fail_loads
        self.cause = cause
        self.saves = 0

    async def async_load(self):
        from homeassistant.exceptions import HomeAssistantError

        if self.fail_loads:
            self.fail_loads -= 1
            raise HomeAssistantError("Error while loading journal") from self.cause
        return self.data

    async def async_save(self, data):
        self.saves += 1
        self.data = data


async def _saved_journal():
    from test_alert_history import T0, FakeStore, _hist, _payload

    store = FakeStore()
    history, _ = _hist(store, now=T0)
    await history.async_load()
    history.confirm(["31"], T0)
    history.handle_event("started", _payload("started", T0 + timedelta(minutes=1), active=True))
    history.handle_event("cleared", _payload("cleared", T0 + timedelta(minutes=6), active=False))
    await history.async_flush()
    assert len(store.data["episodes"]) == 1
    return store.data


async def test_s1_08_an_unreadable_journal_is_never_overwritten():
    import pytest
    from test_alert_history import T0, _hist, _payload

    saved = await _saved_journal()
    store = _FlakyLoadStore(saved, fail_loads=2, cause=PermissionError("denied"))
    history, clock = _hist(store, now=T0 + timedelta(days=1))
    await history.async_load()  # does not raise: alerts keep working
    history.confirm(["31"], clock["now"])
    history.handle_event("started", _payload("started", clock["now"], active=True))

    with pytest.raises(Exception, match="unreadable"):
        await history.async_flush()  # still unreadable: no write, retried later
    assert store.saves == 0 and not history.readable_again

    await history.async_flush()  # readable again: still no write, a reload takes over
    await history.async_flush()
    assert store.saves == 0 and history.readable_again
    assert store.data is saved


async def test_s1_08_a_damaged_journal_still_starts_a_new_one():
    import json as _json

    from test_alert_history import T0, _hist

    saved = await _saved_journal()
    store = _FlakyLoadStore(saved, fail_loads=1, cause=_json.JSONDecodeError("bad", "x", 0))
    history, _ = _hist(store, now=T0 + timedelta(days=1))
    await history.async_load()
    await history.async_flush()
    assert store.saves == 1 and store.data["episodes"] == []


async def test_s1_08_coordinator_reloads_once_the_journal_reads_again(
    hass, enable_custom_integrations
):
    entry, _push = await _setup(hass)
    coordinator = entry.runtime_data
    coordinator.history.readable_again = False

    async def flush():
        coordinator.history.readable_again = True

    with (
        patch.object(coordinator.history, "async_flush", side_effect=flush),
        patch.object(hass.config_entries, "async_schedule_reload") as reload,
    ):
        await coordinator.async_flush_history()  # unload or shutdown: no reload
        reload.assert_not_called()
        now = dt_util.utcnow()
        await coordinator.async_flush_history(now)  # the periodic timer
        await coordinator.async_flush_history(now)
    reload.assert_called_once_with(entry.entry_id)


async def test_s1_01_a_new_declaration_after_a_gap_has_no_known_start(
    hass, enable_custom_integrations
):
    """Reception lost mid-alert; when it returns the region has a different alert."""
    import time
    from types import SimpleNamespace

    from custom_components.ukraine_alarm_pro import coordinator

    entry, push = await _setup(hass)
    await _install(hass, language="en")
    calls = async_capture_events(hass, "uap_test")
    start = dt_util.utcnow().replace(microsecond=0)
    base = time.monotonic()

    def declaration(minute):
        alert = {"type": "AIR", "lastUpdate": (start + timedelta(minutes=minute)).isoformat(),
                 "activeAlertLevels": [{"alertLevel": "Yellow"}]}
        return parse_alert_payload([{"regionId": "31", "activeAlerts": [alert]}])

    first, second = declaration(0), declaration(120)
    for minute in range(-5, 131, 5):
        now = start + timedelta(minutes=minute)
        elapsed = SimpleNamespace(monotonic=lambda minute=minute: base + 60 * minute)
        with patch.object(coordinator, "time", elapsed), patch.object(dt_util, "utcnow", return_value=now):
            if 5 < minute < 125:
                entry.runtime_data.async_check_stale()
            else:
                push(first if 0 <= minute < 10 else second if 120 <= minute < 130 else CLEAR)
        await hass.async_block_till_done()
    row = hass.states.get("event.uap_31_event").attributes
    assert row["event_type"] == "cleared" and row["origin"] == "live"
    assert row["active_since_known"] is False
    assert calls[-1].data["msg"] == "м. Київ: all clear."


async def test_s1_01_the_same_declaration_after_a_gap_keeps_its_start(
    hass, enable_custom_integrations
):
    import time
    from types import SimpleNamespace

    from custom_components.ukraine_alarm_pro import coordinator

    entry, push = await _setup(hass)
    await _install(hass, language="en")
    calls = async_capture_events(hass, "uap_test")
    start = dt_util.utcnow().replace(microsecond=0)
    base = time.monotonic()
    alert = {"type": "AIR", "lastUpdate": start.isoformat(), "activeAlertLevels": [{"alertLevel": "Yellow"}]}
    active = parse_alert_payload([{"regionId": "31", "activeAlerts": [alert]}])
    for minute in range(-5, 51, 5):
        now = start + timedelta(minutes=minute)
        elapsed = SimpleNamespace(monotonic=lambda minute=minute: base + 60 * minute)
        with patch.object(coordinator, "time", elapsed), patch.object(dt_util, "utcnow", return_value=now):
            if 5 < minute < 40:
                entry.runtime_data.async_check_stale()
            else:
                push(active if 0 <= minute < 50 else CLEAR)
        await hass.async_block_till_done()
    assert calls[-1].data["msg"] == "м. Київ: all clear. Observed duration: 50 min."


async def test_s1_07_a_backward_clock_correction_never_gives_a_negative_duration(
    hass, enable_custom_integrations
):
    import time
    from dataclasses import replace
    from types import SimpleNamespace

    from custom_components.ukraine_alarm_pro import coordinator

    _entry, push = await _setup(hass)
    await _install(hass, language="en")
    calls = async_capture_events(hass, "uap_test")
    start = dt_util.utcnow().replace(microsecond=0)
    base = time.monotonic()
    active = _air()
    active.regions["31"] = [replace(active.regions["31"][0], last_update=start.isoformat())]
    for minute, snap in [(-5, CLEAR), (0, active), (5, active), (10, CLEAR)]:
        at = start + timedelta(minutes=minute - (60 if minute >= 5 else 0))
        elapsed = SimpleNamespace(monotonic=lambda minute=minute: base + 60 * minute)
        with patch.object(coordinator, "time", elapsed), patch.object(dt_util, "utcnow", return_value=at):
            push(snap)
        await hass.async_block_till_done()
    assert [e.data["kind"] for e in calls] == ["started", "cleared"]
    assert calls[-1].data["msg"] == "м. Київ: all clear."


async def _first_data_at(minute_first, hass=None):
    """A journal created 10 min before midnight; data arrive from `minute_first`."""
    from datetime import UTC, date

    from test_alert_history import FakeStore, _hist

    from custom_components.ukraine_alarm_pro.events import AlertEventHub, RegionState
    from custom_components.ukraine_alarm_pro.models import region_view

    midnight = dt_util.start_of_local_day(date(2026, 12, 12)).astimezone(UTC)
    store, beat = FakeStore(), FakeStore()
    journal, clock = _hist(store, now=midnight - timedelta(minutes=10), heartbeat_store=beat)
    await journal.async_load()
    events = AlertEventHub()
    events.add_listener(None, journal.handle_event)
    alert = {"type": "AIR", "lastUpdate": (midnight + timedelta(minutes=390)).isoformat()}
    for minute in range(-10, 481, 5):
        at = clock["now"] = midnight + timedelta(minutes=minute)
        if minute < minute_first:
            journal.mark_gap(["31"])
        else:
            if not events.bootstrapped:
                journal.mark_gap(["31"])
            journal.confirm(["31"], at)
            data = [{"regionId": "31", "activeAlerts": [alert]}] if 390 <= minute < 450 else []
            state = RegionState.from_view(region_view(parse_alert_payload(data), "31"))
            events.accept({"31": ("Kyiv", state)}, observed_at=at.isoformat(),
                          origin="live" if events.bootstrapped else "bootstrap")
        await journal.async_flush()
    result = journal.calendar("31")
    return result["today"]["percentage"], result["month"]["daily"][-1]["quality"], store, journal


async def test_s1_02_a_new_journal_covers_from_its_first_data():
    percentage, quality, store, _ = await _first_data_at(360)
    assert (percentage, quality) == (50.0, "gaps")
    assert store.data["live_since_complete"] is True


async def test_s1_02_a_new_journal_with_data_from_the_start_is_complete():
    percentage, quality, _, _ = await _first_data_at(-10)
    assert (percentage, quality) == (12.5, "complete")


async def test_s1_02_an_old_journal_keeps_its_start_for_early_regions():
    """Journals from before per-region tracking keep the journal's start."""
    from test_alert_history import T0, FakeStore, _hist

    store = FakeStore({
        "schema_version": 2, "created_at": (T0 - timedelta(days=3)).isoformat(),
        "active": {}, "episodes": [], "confirmed": {"31": T0.isoformat()},
        "live_since": {"31": (T0 - timedelta(days=1)).isoformat()},
    })
    history, _ = _hist(store, now=T0)
    await history.async_load()
    assert history._journal_start("31") == (T0 - timedelta(days=3)).isoformat()


async def test_s1_03_after_a_restart_unconfirmed_time_is_not_covered(
    hass, enable_custom_integrations, hass_storage
):
    from datetime import UTC, date

    from test_alert_history import FakeStore, _hist, _payload

    from custom_components.ukraine_alarm_pro.const import DOMAIN
    from custom_components.ukraine_alarm_pro.history import (
        heartbeat_storage_key,
        history_storage_key,
    )

    await hass.config.async_set_time_zone("Europe/Kyiv")
    midnight = dt_util.start_of_local_day(date(2026, 12, 12)).astimezone(UTC)
    main, beat = FakeStore(), FakeStore()
    journal, clock = _hist(main, now=midnight - timedelta(days=1), heartbeat_store=beat)
    await journal.async_load()
    journal.confirm(["31"], clock["now"])
    clock["now"] = midnight - timedelta(minutes=40)
    journal.handle_event("started", _payload("started", clock["now"], active=True,
                                             declared=clock["now"].isoformat()))
    await journal.async_flush()
    clock["now"] += timedelta(minutes=10)
    journal.confirm(["31"], clock["now"])
    await journal.async_flush()
    for key, store in ((history_storage_key("test1"), main), (heartbeat_storage_key("test1"), beat)):
        hass_storage[key] = {"key": key, "version": 1, "minor_version": 1, "data": store.data}
    entry, _ = await _setup(hass)
    coordinator = entry.runtime_data
    coordinator.history._now = lambda: midnight + timedelta(minutes=90)
    assert coordinator.is_stale and coordinator.last_push is None
    response = await hass.services.async_call(
        DOMAIN, "get_summary", {"region_id": "31"}, blocking=True, return_response=True
    )
    today = response["calendar"]["today"]
    assert today["quality"] == "stale"
    assert (today["percentage"], today["gap_seconds"]) == (None, 5400)


def _render_timeline(alert, failed=False):
    import subprocess

    card = Path(__file__).parent.parent / "custom_components/ukraine_alarm_pro/frontend/ukraine-alarm-pro-card.js"
    harness = (Path(__file__).parent / "card_render_harness.js").read_text().split("const episodes =")[0]
    program = harness + """
const input = JSON.parse(fs.readFileSync(0, "utf8"));
const card = new Card();
const h = hass({language:"en", alert: input.alert});
card.setConfig({entity:"binary_sensor.uap_31_alert", sections:["timeline"]});
card._hass = h;
const rolling = {percentage: 2.1, quality: "complete", window_seconds: 86400,
  intervals: [{start: iso(30), end: iso(0), ongoing: true, maximum_air_level: "red", had_gap: false}]};
card._stats = {rid: "31", trigger: "x", fetched: Date.now(), summary: {rolling_24h: rolling,
  rolling_calculated_at: iso(0)}, episodes: []};
if (input.failed) card._statsFailed = {rid: "31", at: Date.now()};
card._render();
console.log(card.shadowRoot.innerHTML.split("</style>").pop());
"""
    return subprocess.check_output(
        ["node", "-e", program, "audit", str(card)], text=True, timeout=8,
        input=json.dumps({"alert": alert, "failed": failed}),
    )


def test_s1_06_after_a_clear_an_old_answer_is_not_drawn_live():
    import re

    live = re.compile(r'class="seg [^"]*\blive\b')
    during = _render_timeline("on")
    assert live.search(during) and 'class="strip"' in during
    # The binary sensor already says the alert ended; the journal answer is older.
    after = _render_timeline("off")
    assert not live.search(after)
    assert 'class="strip incomplete"' in after
    # A failed refresh also marks the strip as not current.
    assert 'class="strip incomplete"' in _render_timeline("on", failed=True)


def test_s1_05_events_within_an_alert_do_not_refetch_typical_durations():
    import subprocess

    card = Path(__file__).parent.parent / "custom_components/ukraine_alarm_pro/frontend/ukraine-alarm-pro-card.js"
    harness = (Path(__file__).parent / "card_render_harness.js").read_text().split("const episodes =")[0]
    program = harness + """
(async () => {
  const h = hass({language: "en", alert: "on", threat: "air", types: "air", level: "red", started: iso(30)});
  h.states["sensor.uap_31_alert_percentage_24h"] = {state: "5.0", attributes: {region_id: "31"}, last_updated: "p0"};
  h.entities["sensor.uap_31_alert_percentage_24h"] = reg("alert_percentage_24h");
  let calls = 0;
  h.connection = new EventTarget();
  h.callWS = async () => { calls++; return {typical: {count: 10, median_seconds: 1800, p75_seconds: 2400, days: 7}}; };
  const card = new Card();
  card.isConnected = true;
  card.setConfig({entity: "binary_sensor.uap_31_alert", sections: ["status"], hide: ["status.updated"]});
  const start = Date.now();
  const counts = [];
  const step = async (minute, alert, eventState, share) => {
    Date.now = () => start + minute * 60000;
    const states = {...h.states,
      "binary_sensor.uap_31_alert": {...h.states["binary_sensor.uap_31_alert"], state: alert},
      "event.uap_31_event": {...h.states["event.uap_31_event"], state: eventState},
      "sensor.uap_31_alert_percentage_24h": {...h.states["sensor.uap_31_alert_percentage_24h"], last_updated: share}};
    card.hass = {...h, states};
    await new Promise((resolve) => setImmediate(resolve));
    counts.push(calls);
  };
  // A new reason or level writes the event and moves the share; the alert goes on.
  for (let minute = 0; minute < 4; minute++) await step(minute, "on", `e${minute}`, `p${minute}`);
  await step(4, "off", "e-clear", "p4");
  await step(4.5, "on", "e-start", "p5");
  console.log(JSON.stringify(counts));
})().catch((err) => { console.error(err); process.exitCode = 1; });
"""
    counts = json.loads(subprocess.check_output(
        ["node", "-e", program, "audit", str(card)], text=True, timeout=8))
    assert counts[:4] == [1, 1, 1, 1]
    assert counts[-1] == 2  # a new alert after the clear asks again
