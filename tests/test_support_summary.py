"""The local support preview returns only its documented fields."""

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from aiohttp import ClientSession
from homeassistant.const import __version__ as HA_VERSION
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er
from test_alert_history import T0
from test_entities import _setup

from custom_components.ukraine_alarm_pro import coordinator
from custom_components.ukraine_alarm_pro.api.supervisor import TransportSupervisor
from custom_components.ukraine_alarm_pro.const import DOMAIN
from custom_components.ukraine_alarm_pro.diagnostics import (
    async_get_config_entry_diagnostics,
)
from custom_components.ukraine_alarm_pro.models import (
    Alert,
    AlertLevel,
    CountryThreat,
    Snapshot,
)

ACTION = "get_support_summary"
REGION_ID = "876543210"
NAME = "synthetic-region-marker"
RENAMED = "binary_sensor.synthetic_renamed_marker"
REASON = "synthetic-reason-marker"
SAVE_ERROR = "synthetic-save-exception"
STAMP = "2026-09-15T09:08:07+00:00"
LINK = "https://example.invalid/synthetic-path"
PRIVACY_NOTE = (
    "Omits region and entity identifiers, locations, exact timestamps, URLs, "
    "alert details, and raw errors. Review before sharing."
)


async def _summary(hass):
    return await hass.services.async_call(
        DOMAIN, ACTION, {}, blocking=True, return_response=True,
    )


@pytest.mark.parametrize(
    ("scenario", "transport", "source", "freshness", "age", "country", "save"),
    [
        ("startup", "websocket", "none", "unavailable", "unknown", False, "not_saved"),
        ("http", "polling", "official_http", "fresh", "under_15_minutes", False, "saved"),
        ("community", "polling", "community_http", "fresh", "under_15_minutes", False, "not_saved"),
        ("stale_ws", "websocket", "official_websocket", "stale", "15_to_59_minutes", False, "not_saved"),
        ("save_failure", "websocket", "official_websocket", "fresh", "under_15_minutes", True, "retry_pending"),
        ("unexpected_source", "unknown", "unknown", "fresh", "under_15_minutes", False, "not_saved"),
    ],
)
async def test_summary_allowlist_and_no_network(
    hass, enable_custom_integrations, monkeypatch, caplog, scenario,
    transport, source, freshness, age, country, save,
):
    coords = (12.3456789, -87.654321)
    monkeypatch.setattr("test_entities.ENTRY_DATA", {"regions": {
        REGION_ID: {"name": NAME, "ancestors": ["987654321"], "descendants": [], "center": coords},
        "876543211": {"name": NAME + "-2", "ancestors": [], "descendants": []},
    }})
    entry, push = await _setup(hass)
    c = entry.runtime_data
    monotonic = 10000
    monkeypatch.setattr(coordinator, "time", SimpleNamespace(monotonic=lambda: monotonic))
    registry = er.async_get(hass)
    entity_id = registry.async_get_entity_id("binary_sensor", DOMAIN, f"{entry.entry_id}_{REGION_ID}_alert")
    registry.async_update_entity(entity_id, new_entity_id=RENAMED)
    await hass.async_block_till_done()

    request = AsyncMock(side_effect=AssertionError("support summary attempted HTTP"))
    websocket = AsyncMock(side_effect=AssertionError("support summary attempted WebSocket"))
    monkeypatch.setattr(ClientSession, "_request", request)
    monkeypatch.setattr(ClientSession, "_ws_connect", websocket)
    if scenario in {"http", "community"}:
        c.supervisor.mode = "polling"
        c.supervisor.poll_source = "official_http" if scenario == "http" else "siren"
        c.supervisor.snapshot_source = c.supervisor.poll_source
    elif scenario == "unexpected_source":
        c.supervisor.mode = c.supervisor.snapshot_source = LINK
    else:
        c.supervisor.snapshot_source = "websocket"
    if scenario != "startup":
        push(Snapshot(
            regions={REGION_ID: [Alert(
                "AIR", STAMP, region_id=REGION_ID, levels=(AlertLevel("red", REASON, STAMP),),
            )]},
            names={REGION_ID: NAME},
            country={"ballistics": CountryThreat("active", STAMP)}
            if scenario in {"stale_ws", "save_failure"} else None,
        ))
        c.last_push = T0
    if scenario == "stale_ws":
        monotonic += 45 * 60
    if scenario == "http":
        await c.async_save_now()
    if scenario == "save_failure":
        monkeypatch.setattr(c._store, "async_save", AsyncMock(side_effect=OSError(SAVE_ERROR)))
        await c.async_save_now()
        assert SAVE_ERROR in caplog.text

    before = await async_get_config_entry_diagnostics(hass, entry)
    summary = await _summary(hass)
    manifest = Path(__file__).parents[1] / "custom_components" / DOMAIN / "manifest.json"
    assert summary == {
        "versions": {"integration": json.loads(manifest.read_text())["version"], "home_assistant": HA_VERSION},
        "transport": transport,
        "source_category": source,
        "regional_freshness": {"scope": "all_configured_regions", "status": freshness, "age_band": age},
        "country_data_available": country,
        "snapshot_save_status": save,
        "region_count_band": "1_to_5",
        "privacy_note": PRIVACY_NOTE,
    }
    serialized = json.dumps(summary)
    for marker in (REGION_ID, NAME, RENAMED, STAMP, T0.isoformat(), REASON, SAVE_ERROR, LINK, *map(str, coords)):
        assert marker not in serialized
    assert await async_get_config_entry_diagnostics(hass, entry) == before
    assert before["configured_regions"][REGION_ID]["name"] == NAME
    if scenario != "startup":
        [alert] = before["active_alerts"][REGION_ID]
        assert alert["levels"][0]["reason"] == REASON
    request.assert_not_called()
    websocket.assert_not_called()


async def test_summary_source_tracks_accepted_map_while_websocket_is_primary(
    hass, enable_custom_integrations,
):
    entry, push = await _setup(hass)
    poll = SimpleNamespace(source="official_http")
    supervisor = TransportSupervisor(AsyncMock(), poll)
    supervisor.set_listener(push)
    supervisor._running = True
    entry.runtime_data.supervisor = supervisor

    assert supervisor._emit_if_current(Snapshot(), revision=0)
    summary = await _summary(hass)
    assert summary["transport"] == "websocket"
    assert summary["source_category"] == "official_http"
    poll.source = "siren"
    assert (await _summary(hass))["source_category"] == "official_http"

    supervisor._accept_ws(Snapshot())
    assert not supervisor._emit_if_current(Snapshot(), revision=1)
    assert (await _summary(hass))["source_category"] == "official_websocket"


async def test_summary_requires_response_and_loaded_entry(hass, enable_custom_integrations):
    entry, _ = await _setup(hass)
    assert hass.services.has_service(DOMAIN, ACTION)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, ACTION, {}, blocking=True)
    assert await hass.config_entries.async_unload(entry.entry_id)
    with pytest.raises(ServiceValidationError):
        await _summary(hass)
