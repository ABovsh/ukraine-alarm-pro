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

from custom_components.ukraine_alarm_pro.api.ws import _publication, _replies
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
    """A WS batch can start and escalate a region within one millisecond."""
    _, push = await _setup(hass)
    await _install(hass, event_entity=EVENTS)
    events = async_capture_events(hass, "uap_test")
    push(CLEAR)
    await hass.async_block_till_done()

    def frame(color):
        alert = {"type": "AIR", "activeAlertLevels": [{"alertLevel": color}]}
        data = {"alerts": [{"regionId": "31", "activeAlerts": [alert]}]}
        return json.dumps({"result": {"channel": "updateMap", "data": {"data": data}}})

    when = dt_util.utcnow() + timedelta(seconds=1)
    states = []
    with patch.object(dt_util, "utcnow", return_value=when):
        for data in _replies(frame("Yellow") + "\n" + frame("Red")):
            push(_publication(data))
            states.append(hass.states.get("event.uap_31_event"))
    await hass.async_block_till_done()
    assert states[0].state == states[1].state  # same millisecond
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
