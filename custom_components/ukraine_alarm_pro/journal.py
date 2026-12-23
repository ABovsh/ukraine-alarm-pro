"""Serve the same local journal through actions and dashboard WebSocket reads."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.auth.models import User
from homeassistant.auth.permissions.const import POLICY_READ
from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import ServiceValidationError, Unauthorized
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er

from .const import CONF_REGIONS, DOMAIN
from .coordinator import AlarmCoordinator

SERVICE_GET_HISTORY = "get_history"
SERVICE_GET_SUMMARY = "get_summary"
_HISTORY_SCHEMA = vol.Schema(
    {
        vol.Required("region_id"): cv.string,
        vol.Optional("limit", default=20): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=100)
        ),
    }
)
_SUMMARY_SCHEMA = vol.Schema(
    {
        vol.Required("region_id"): cv.string,
        vol.Optional("selector"): vol.In(("typical", "timeline")),
        vol.Optional("days", default=1): vol.All(vol.Coerce(int), vol.In((1, 7))),
    }
)

def _coordinator(hass: HomeAssistant, region_id: str, user: User | None) -> AlarmCoordinator:
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.state is not ConfigEntryState.LOADED or region_id not in entry.data.get(
            CONF_REGIONS, {}
        ):
            continue
        if user is not None and not user.is_admin and not user.permissions.access_all_entities(POLICY_READ):
            entity_id = er.async_get(hass).async_get_entity_id(
                "binary_sensor", DOMAIN, f"{entry.entry_id}_{region_id}_alert"
            )
            if entity_id is None or not user.permissions.check_entity(entity_id, POLICY_READ):
                raise Unauthorized
        return entry.runtime_data
    raise ServiceValidationError(
        translation_domain=DOMAIN,
        translation_key="unknown_region",
        translation_placeholders={"region_id": region_id},
    )


def _response(
    hass: HomeAssistant, user: User | None, service: str, data: dict[str, Any]
) -> ServiceResponse:
    region_id = data["region_id"]
    coordinator = _coordinator(hass, region_id, user)
    if service == SERVICE_GET_HISTORY:
        return {"episodes": coordinator.history.history(region_id, data["limit"])}
    selector = data.get("selector")
    if selector == "typical":
        return {
            "typical": coordinator.history.typical(region_id),
            "last_episode": coordinator.history.history(region_id, 1),
        }
    day = coordinator.percentages.get((region_id, 86400))
    timeline = {
        "rolling_24h": day,
        "rolling_calculated_at": day.get("calculated_at") if day else None,
    }
    if selector == "timeline":
        return timeline
    result = coordinator.history.summary(region_id, data["days"])
    result.update(timeline)
    week = coordinator.percentages.get((region_id, 604800))
    result["rolling_7d"] = (
        {key: value for key, value in week.items() if key != "intervals"}
        if week
        else None
    )
    result["last_episode"] = coordinator.history.history(region_id, 1)
    result["calendar"] = coordinator.history.calendar(region_id)
    return result

@websocket_api.websocket_command({
    vol.Required("type"): f"{DOMAIN}/journal",
    vol.Required("section"): vol.In(("history", "full", "typical", "timeline")),
    vol.Required("region_id"): cv.string,
    vol.Optional("days"): object,
    vol.Optional("limit"): object,
})
@callback
def _websocket_journal(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    section = msg["section"]
    data = {key: msg[key] for key in ("region_id", "days", "limit") if key in msg}
    if section == "history":
        service = SERVICE_GET_HISTORY
        data = _HISTORY_SCHEMA(data)
    else:
        service = SERVICE_GET_SUMMARY
        if section != "full":
            data["selector"] = section
        data = _SUMMARY_SCHEMA(data)
    connection.send_result(msg["id"], _response(hass, connection.user, service, data))


@callback
def async_register_journal(hass: HomeAssistant) -> None:
    """Register response-only actions and the equivalent WebSocket command."""

    async def read_journal(call: ServiceCall) -> ServiceResponse:
        user = None
        if (user_id := call.context.user_id) is not None:
            user = await hass.auth.async_get_user(user_id)
            if user is None:
                raise Unauthorized
        return _response(hass, user, call.service, call.data)

    for service, schema in (
        (SERVICE_GET_HISTORY, _HISTORY_SCHEMA),
        (SERVICE_GET_SUMMARY, _SUMMARY_SCHEMA),
    ):
        hass.services.async_register(
            DOMAIN, service, read_journal, schema=schema, supports_response=SupportsResponse.ONLY,
        )
    websocket_api.async_register_command(hass, _websocket_journal)
