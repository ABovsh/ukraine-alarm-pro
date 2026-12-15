"""Dashboard and action journal queries share validation and results."""

from datetime import timedelta
from types import SimpleNamespace

import pytest
from homeassistant.auth.permissions.const import CAT_ENTITIES
from homeassistant.const import EVENT_CALL_SERVICE, EVENT_STATE_CHANGED
from homeassistant.core import Context, callback
from homeassistant.exceptions import Unauthorized
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockUser
from test_alert_events import CLEAR, _air
from test_alert_history import T0
from test_entities import _setup

from custom_components.ukraine_alarm_pro import coordinator
from custom_components.ukraine_alarm_pro.const import DOMAIN

COMMAND = f"{DOMAIN}/journal"


async def _send(client, msg_type, **data):
    message = {"type": msg_type, **data}
    await client.send_json_auto_id(message)
    response = await client.receive_json()
    assert response["id"] == message["id"]
    return response


async def _direct(client, **data):
    return await _send(client, COMMAND, region_id=data.pop("region_id", "31"), **data)


@pytest.mark.parametrize("stale", [False, True], ids=["fresh", "stale"])
async def test_journal_transports_return_same_response_without_service_event(
    hass, enable_custom_integrations, hass_ws_client, monkeypatch, stale,
):
    entry, push = await _setup(hass)
    client = await hass_ws_client()
    now = T0
    monkeypatch.setattr(dt_util, "utcnow", lambda: now)
    monkeypatch.setattr(entry.runtime_data.history, "_now", lambda: now)
    monkeypatch.setattr(coordinator, "time", SimpleNamespace(monotonic=lambda: now.timestamp()))
    push(CLEAR)
    now += timedelta(minutes=4)
    push(_air("Red"))
    now += timedelta(minutes=20)
    push(CLEAR)
    if stale:
        entry.runtime_data._last_push_monotonic -= 7200
        entry.runtime_data.history.mark_gap(["31"])
        entry.runtime_data.async_update_percentages()
    await hass.async_block_till_done()
    service_events = []
    state_events = []

    @callback
    def on_service(event):
        if event.data["domain"] == DOMAIN:
            service_events.append(event.data["service"])

    @callback
    def on_state(event):
        state_events.append(event.data["entity_id"])

    unsub_service = hass.bus.async_listen(EVENT_CALL_SERVICE, on_service)
    unsub_state = hass.bus.async_listen(EVENT_STATE_CHANGED, on_state)
    try:
        for section, service, params in (
            ("history", "get_history", {"limit": 1}),
            ("full", "get_summary", {"days": 7}),
            ("timeline", "get_summary", {"days": 7}),
            ("typical", "get_summary", {"days": 7}),
        ):
            count = len(service_events)
            direct = await _direct(client, section=section, **params)
            assert direct["success"], direct
            assert len(service_events) == count
            if section in {"timeline", "typical"}:
                params["selector"] = section
            legacy = await _send(
                client, "call_service", domain=DOMAIN, service=service,
                service_data={"region_id": "31", **params}, return_response=True,
            )
            assert legacy["success"], legacy
            assert direct["result"] == legacy["result"]["response"]
            assert service_events[count:] == [service]
            if section == "timeline" and stale:
                assert direct["result"]["rolling_24h"]["quality"] == "stale"
        assert not state_events
    finally:
        unsub_service()
        unsub_state()


async def test_journal_validates_entry_region_section_and_limit(
    hass, enable_custom_integrations, hass_ws_client,
):
    entry, _push = await _setup(hass)
    client = await hass_ws_client()
    for params in (
        {"section": "history", "limit": 0},
        {"section": "history", "limit": 101},
        {"section": "history", "days": 7},
        {"section": "full", "days": 2},
        {"section": "typical", "limit": 1},
        {"section": "other"},
    ):
        reply = await _direct(client, **params)
        assert reply["error"]["code"] == "invalid_format", reply
    reply = await _direct(client, section="history", region_id="999999")
    assert reply["error"]["translation_key"] == "unknown_region"
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    reply = await _direct(client, section="history")
    assert reply["error"]["translation_key"] == "unknown_region"


async def test_journal_region_permissions_follow_renamed_entity(
    hass, enable_custom_integrations, hass_ws_client,
):
    await _setup(hass)
    registry = er.async_get(hass)
    allowed_id = "binary_sensor.permitted_alert"
    registry.async_update_entity("binary_sensor.uap_703_alert", new_entity_id=allowed_id)
    user = MockUser().add_to_hass(hass)
    user.mock_policy({CAT_ENTITIES: {"entity_ids": {allowed_id: {"read": True}}}})
    refresh_token = await hass.auth.async_create_refresh_token(user, "https://example.com/")
    client = await hass_ws_client(access_token=hass.auth.async_create_access_token(refresh_token))

    allowed = await _direct(client, section="history", region_id="703")
    assert allowed["success"], allowed
    refused = await _direct(client, section="history")
    assert refused["error"]["code"] == "unauthorized"
    with pytest.raises(Unauthorized):
        await hass.services.async_call(
            DOMAIN, "get_history", {"region_id": "31"}, blocking=True,
            return_response=True, context=Context(user_id=user.id),
        )
