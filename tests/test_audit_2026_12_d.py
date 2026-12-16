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
