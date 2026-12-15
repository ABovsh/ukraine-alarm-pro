"""Build an opt-in local support summary from coarse, allowlisted fields."""

from __future__ import annotations

import voluptuous as vol
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import __version__ as HA_VERSION
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import ServiceValidationError
from homeassistant.loader import async_get_integration

from .api.poll import SOURCE_OFFICIAL, SOURCE_SIREN
from .api.supervisor import MODE_POLL, MODE_WS
from .const import CONF_REGIONS, DOMAIN
from .coordinator import AlarmCoordinator
from .models import COUNTRY_THREATS

SERVICE_GET_SUPPORT_SUMMARY = "get_support_summary"

_PRIVACY_NOTE = (
    "Omits region and entity identifiers, locations, exact timestamps, URLs, "
    "alert details, and raw errors. Review before sharing."
)


def _region_count_band(count: int) -> str:
    if count == 0:
        return "none"
    if count <= 5:
        return "1_to_5"
    return "6_to_20" if count <= 20 else "over_20"


def _age_band(seconds: float | None) -> str:
    if seconds is None:
        return "unknown"
    if seconds < 15 * 60:
        return "under_15_minutes"
    if seconds < 60 * 60:
        return "15_to_59_minutes"
    return "1_to_5_hours" if seconds < 6 * 60 * 60 else "6_hours_or_more"


def _summary(
    coordinator: AlarmCoordinator, integration_version: str, region_count: int
) -> ServiceResponse:
    mode = coordinator.supervisor.mode
    transport = mode if mode in (MODE_WS, MODE_POLL) else "unknown"
    age = coordinator.seconds_since_push
    if coordinator.data is None:
        freshness, source = "unavailable", "none"
    elif age is None:
        freshness, source = "unconfirmed", "cached"
    else:
        freshness = "stale" if coordinator.is_stale else "fresh"
        source = {
            MODE_WS: "official_websocket",
            SOURCE_OFFICIAL: "official_http",
            SOURCE_SIREN: "community_http",
        }.get(coordinator.supervisor.snapshot_source, "unknown")
    if coordinator._save_failed:
        save_status = "retry_pending"
    else:
        save_status = "saved" if coordinator.last_saved_at is not None else "not_saved"
    return {
        "versions": {"integration": integration_version, "home_assistant": HA_VERSION},
        "transport": transport,
        "source_category": source,
        # The full map confirms every selected region together. One age band
        # applies to all of them without exposing the exact number selected.
        "regional_freshness": {
            "scope": "all_configured_regions",
            "status": freshness,
            "age_band": _age_band(age),
        },
        "country_data_available": coordinator.mig_state is not None or any(
            coordinator.country_state(key) is not None for key in COUNTRY_THREATS
        ),
        "snapshot_save_status": save_status,
        "region_count_band": _region_count_band(region_count),
        "privacy_note": _PRIVACY_NOTE,
    }


async def async_register_support_summary(hass: HomeAssistant) -> None:
    """Register an action that returns its preview only to the caller."""
    integration = await async_get_integration(hass, DOMAIN)
    version = str(integration.version)

    @callback
    def support_summary(_call: ServiceCall) -> ServiceResponse:
        for entry in hass.config_entries.async_entries(DOMAIN):
            if entry.state is ConfigEntryState.LOADED:
                return _summary(entry.runtime_data, version, len(entry.data.get(CONF_REGIONS, {})))
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_loaded_entry")

    hass.services.async_register(
        DOMAIN, SERVICE_GET_SUPPORT_SUMMARY, support_summary,
        schema=vol.Schema({}), supports_response=SupportsResponse.ONLY,
    )
