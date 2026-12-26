"""Regression tests for the verified findings of audit slice S3 (transport)."""

from custom_components.ukraine_alarm_pro.models import (
    MigState,
    parse_alert_payload,
    parse_mig,
    region_view,
)

AIR = {"type": "AIR", "lastUpdate": "2026-12-17T05:00:00Z"}


def test_s3_01_a_duplicate_region_record_never_erases_an_alert():
    snap = parse_alert_payload([
        {"regionId": "31", "activeAlerts": [AIR]},
        {"regionId": "31", "activeAlerts": []},
    ])
    assert region_view(snap, "31").alerts
    # The same declaration in both records is one alert.
    twice = parse_alert_payload([
        {"regionId": "31", "activeAlerts": [AIR]},
        {"regionId": "31", "activeAlerts": [AIR]},
    ])
    assert len(region_view(twice, "31").alerts) == 1
    # A map that really lists the region empty still clears it.
    assert not region_view(parse_alert_payload([{"regionId": "31", "activeAlerts": []}]), "31").alerts


def test_s3_02_a_frame_without_has_mig_does_not_end_a_flight():
    flight = {"hasMig": True, "migRockets": False, "migType": "Savasleika"}
    assert parse_mig({"migAlerts": [], "mapNotifications": flight}).status == "takeoff"
    missing = {k: v for k, v in flight.items() if k != "hasMig"}
    assert parse_mig({"migAlerts": [], "mapNotifications": missing}) is None
    assert parse_mig({"migAlerts": [], "mapNotifications": {}}) is None
    assert parse_mig({"migAlerts": [], "mapNotifications": {**flight, "hasMig": False}}) == MigState()


QUIET = parse_alert_payload([{"regionId": "31", "activeAlerts": []}])
ALERT = parse_alert_payload([{"regionId": "31", "activeAlerts": [AIR]}])


class _Ws:
    """A good map, then one damaged publication, then a healthy silent socket."""

    def __init__(self):
        self.sessions = 0

    async def stream(self):
        import asyncio

        from custom_components.ukraine_alarm_pro.api.ws import _parse

        self.sessions += 1
        if self.sessions == 1:
            yield QUIET
            _parse([{"regionId": "31"}])  # activeAlerts missing: rejected
        await asyncio.sleep(3600)

    async def close(self):
        return None


class _Poll:
    def __init__(self, snap):
        self.snap = snap
        self.fetches = 0

    async def fetch(self):
        self.fetches += 1
        return self.snap


async def test_s3_04_a_rejected_publication_is_followed_by_an_http_resync(monkeypatch):
    import asyncio

    from custom_components.ukraine_alarm_pro.api import supervisor as transport

    monkeypatch.setattr(transport, "HTTP_MAP_MAX_LAG_SECONDS", 0.02)
    poll = _Poll(ALERT)
    sup = transport.TransportSupervisor(ws=_Ws(), poll=poll, ws_retry_delay=0.01, seed_delay=0.01)
    seen = []
    sup.set_listener(seen.append)
    await sup.start()
    for _ in range(100):
        await asyncio.sleep(0.01)
        if seen and seen[-1] is ALERT:
            break
    await sup.stop()
    assert seen[0] is QUIET
    assert seen[-1] is ALERT


async def test_s3_03_the_first_http_answer_waits_out_the_cache_after_a_fast_reload():
    import asyncio

    from custom_components.ukraine_alarm_pro.api.supervisor import TransportSupervisor
    from custom_components.ukraine_alarm_pro.const import HTTP_MAP_MAX_LAG_SECONDS

    class _Silent:
        async def stream(self):
            await asyncio.sleep(3600)
            yield QUIET

        async def close(self):
            return None

    poll = _Poll(QUIET)
    sup = TransportSupervisor(ws=_Silent(), poll=poll, seed_delay=0.01)
    sup.set_listener(lambda snap: None)
    # The restored map was confirmed 0.05 s before the window of the HTTP cache ends.
    sup.hold_seed(HTTP_MAP_MAX_LAG_SECONDS - 0.05)
    await sup.start()
    await asyncio.sleep(0.03)
    assert poll.fetches == 0  # an answer now could predate the restored map
    await asyncio.sleep(0.06)
    assert poll.fetches == 1
    await sup.stop()


async def test_s3_03_a_fast_reload_holds_the_first_http_answer(
    hass, enable_custom_integrations
):
    from datetime import timedelta
    from unittest.mock import AsyncMock, MagicMock, patch

    from homeassistant.util import dt as dt_util
    from test_entities import _setup

    entry, push = await _setup(hass)
    push(ALERT)
    await hass.async_block_till_done()
    sup = AsyncMock()
    sup.mode = "websocket"
    sup.set_listener = sup.set_mode_listener = MagicMock()
    sup.hold_seed = held = MagicMock()
    later = dt_util.utcnow() + timedelta(seconds=5)
    with (
        patch("custom_components.ukraine_alarm_pro.coordinator.dt_util.utcnow", return_value=later),
        patch("custom_components.ukraine_alarm_pro.TransportSupervisor", return_value=sup),
    ):
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
    assert hass.states.get("binary_sensor.uap_31_alert").state == "on"
    held.assert_called_once()
    assert 0 <= held.call_args[0][0] <= 10  # the age of the restored map
