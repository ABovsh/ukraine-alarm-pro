"""Regression tests for the verified December review findings."""

import asyncio
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import aiohttp
import pytest
from test_alert_history import T0, FakeStore, _hist, _payload
from test_audit_2026_12_d import _FlakyLoadStore, _saved_journal
from test_audit_2026_12_s2 import _hub_events
from test_audit_2026_12_s3 import ALERT, QUIET, _Poll
from test_entities import _setup
from test_mig_status import EVENT, STATUS, _feed

from custom_components.ukraine_alarm_pro.api import supervisor as transport
from custom_components.ukraine_alarm_pro.api.ws import WsTransport, _parse
from custom_components.ukraine_alarm_pro.events import RegionState
from custom_components.ukraine_alarm_pro.models import parse_alert_payload, region_view


@pytest.mark.parametrize("during_read", [False, True], ids=["before-read", "during-read"])
async def test_r1_clear_survives_journal_recovery(during_read):
    store = _FlakyLoadStore(await _saved_journal(), 1, PermissionError())
    beat = FakeStore()
    start = T0 + timedelta(days=1)
    history, clock = _hist(store, now=start, heartbeat_store=beat)
    await history.async_load()
    history.handle_event("started", _payload("started", start, active=True))
    clock["now"] += timedelta(minutes=3)

    def clear():
        history.handle_event("cleared", _payload("cleared", clock["now"], active=False))
        assert history.last_cleared("31") == clock["now"]

    async def read():
        asyncio.get_running_loop().call_soon(clear)
        await asyncio.sleep(0)

    if during_read:
        beat.async_load = read
    else:
        clear()
    await history.async_flush()
    await history.async_flush()
    assert store.data["active"] == {}
    assert len(store.data["episodes"]) == 2


@pytest.mark.parametrize("cached", [False, True], ids=["fresh-http", "cached-http"])
@pytest.mark.parametrize("last", [ALERT, QUIET], ids=["rollback", "missed-start"])
async def test_r4_resync_waits_out_the_http_cache(monkeypatch, cached, last):
    lag = 0.3
    monkeypatch.setattr(transport, "HTTP_MAP_MAX_LAG_SECONDS", lag, raising=False)
    loop = asyncio.get_running_loop()
    accepted_at = None
    requested_at = []
    recovered = asyncio.Event()

    class Socket:
        first = True

        async def stream(self):
            if self.first:
                self.first = False
                yield last
                _parse([{"regionId": "31"}])
            await asyncio.Event().wait()

        async def close(self):
            pass

    class Poll:
        async def fetch(self):
            requested_at.append(loop.time())
            # Scale the 2 s seed, 10 s cache and 30 s lag bound by 100.
            if cached and requested_at[-1] - accepted_at < 0.1:
                return QUIET
            return ALERT

    seen = []

    def receive(snap):
        nonlocal accepted_at
        if not seen:
            accepted_at = loop.time()
        else:
            recovered.set()
        seen.append(snap)

    supervisor = transport.TransportSupervisor(
        Socket(), Poll(), seed_delay=0.02, ws_retry_delay=0.05
    )
    supervisor.set_listener(receive)
    await supervisor.start()
    try:
        await asyncio.wait_for(recovered.wait(), timeout=2)
    finally:
        await supervisor.stop()
    assert seen[0] is last
    assert seen[1:] == [ALERT], "resync accepted an older HTTP map"
    if cached:
        assert requested_at[0] - accepted_at >= lag - 0.001


@pytest.mark.parametrize("broken_json", [False, True], ids=["bad-payload", "bad-json"])
async def test_r5_invalid_live_json_triggers_resync(monkeypatch, broken_json):
    monkeypatch.setattr(transport, "HTTP_MAP_MAX_LAG_SECONDS", 0, raising=False)
    quiet = '{"result":{"channel":"updateMap","data":{"data":{"alerts":[{"regionId":"31","activeAlerts":[]}]}}}}'
    bad = '{"result":{"channel":"updateMap","data":{"data":{"alerts":null}}}}'
    frames = iter([quiet, bad[:-1] if broken_json else bad])

    async def receive():
        if (data := next(frames, None)) is None:
            await asyncio.Event().wait()
        return SimpleNamespace(type=aiohttp.WSMsgType.TEXT, data=data)

    socket = SimpleNamespace(receive=receive, closed=False, close=AsyncMock())
    session = AsyncMock()
    session.ws_connect.return_value = socket
    ws = WsTransport(session)
    ws._mint_token = AsyncMock(return_value=("token", "unused"))
    ws.handshake = AsyncMock(return_value={"result": {}})
    poll = _Poll(ALERT)
    supervisor = transport.TransportSupervisor(ws, poll, seed_delay=0.01, ws_retry_delay=0.01)
    seen = []
    supervisor.set_listener(seen.append)
    await supervisor.start()
    try:
        await asyncio.sleep(0.1)
    finally:
        await supervisor.stop()
    assert seen[0] == QUIET
    assert session.ws_connect.await_count >= 2
    assert poll.fetches > 0, "malformed live frame did not trigger an HTTP resync"
    assert seen[-1] is ALERT


@pytest.mark.parametrize("in_flight", [False, True], ids=["seed-completed", "seed-pending"])
async def test_r6_pre_loss_seed_cannot_satisfy_resync(monkeypatch, in_flight):
    monkeypatch.setattr(transport, "HTTP_MAP_MAX_LAG_SECONDS", 0.02, raising=False)
    requested, delivered, lost = asyncio.Event(), asyncio.Event(), asyncio.Event()

    class Socket:
        async def stream(self):
            await (requested if in_flight else delivered).wait()
            if not lost.is_set():
                lost.set()
                _parse([{"regionId": "31"}])
            await asyncio.Event().wait()
            yield ALERT

        async def close(self):
            pass

    class Poll:
        async def fetch(self):
            if not requested.is_set():
                requested.set()
                if in_flight:
                    await lost.wait()
                return QUIET
            return ALERT

    supervisor = transport.TransportSupervisor(
        Socket(), Poll(), seed_delay=0.01, ws_retry_delay=0.01
    )
    seen = []

    def receive(snap):
        seen.append(snap)
        delivered.set()

    supervisor.set_listener(receive)
    await supervisor.start()
    try:
        await asyncio.sleep(0.12)
    finally:
        await supervisor.stop()
    assert lost.is_set()
    assert seen[-1] is ALERT, "pre-loss seed satisfied the post-loss resync"
    assert seen == ([ALERT] if in_flight else [QUIET, ALERT])


def _region_state(minute, *, red, artillery):
    alerts = [{
        "type": "AIR",
        "lastUpdate": f"2026-12-17T00:{minute:02}:00Z",
        "activeAlertLevels": [{"alertLevel": "Red"}] if red else [],
    }]
    if artillery:
        alerts.append({"type": "ARTILLERY", "lastUpdate": "2026-12-16T23:00:00Z"})
    snap = parse_alert_payload([{"regionId": "31", "activeAlerts": alerts}])
    return RegionState.from_view(region_view(snap, "31"))


@pytest.mark.parametrize("artillery", [False, True], ids=["air-only", "with-artillery"])
def test_r7_same_air_declaration_does_not_escalate_twice(artillery):
    seen = _hub_events([
        ("bootstrap", RegionState()),
        ("live", _region_state(0, red=True, artillery=artillery)),
        ("live", _region_state(0, red=False, artillery=False)),
        ("live", _region_state(0, red=True, artillery=False)),
    ])
    assert seen[-1] == "updated"


@pytest.mark.parametrize("artillery", [False, True], ids=["air-only", "with-artillery"])
def test_r7_replacement_air_declaration_escalates_after_a_gap(artillery):
    seen = _hub_events([
        ("bootstrap", RegionState()),
        ("live", _region_state(0, red=True, artillery=artillery)),
        ("recovery", _region_state(2, red=False, artillery=artillery)),
        ("live", _region_state(2, red=True, artillery=artillery)),
    ])
    assert seen[-1] == "escalated"


@pytest.mark.parametrize("missing", [False, True], ids=["launch-flag-present", "launch-flag-missing"])
async def test_r8_confirmed_mig_flight_shows_takeoff(hass, enable_custom_integrations, missing):
    _, push = await _setup(hass)
    push(parse_alert_payload(_feed()))
    await hass.async_block_till_done()
    assert hass.states.get(STATUS).state == "none"
    flight = _feed([{"startDate": "2026-12-17T01:00:00Z"}])
    if missing:
        del flight["mapNotifications"]["migRockets"]
    push(parse_alert_payload(flight))
    await hass.async_block_till_done()
    assert hass.states.get(STATUS).state == "takeoff"
    assert hass.states.get(EVENT).attributes["event_type"] == "takeoff"


@pytest.mark.parametrize("same_flight", [True, False], ids=["same-flight", "new-flight"])
async def test_r8_incomplete_frame_keeps_launch_only_for_the_same_flight(
    hass, enable_custom_integrations, same_flight
):
    _, push = await _setup(hass)
    first = {"startDate": "2026-12-17T01:00:00Z"}
    push(parse_alert_payload(_feed([first])))
    push(parse_alert_payload(_feed([first], rockets=True)))
    await hass.async_block_till_done()
    launch_event = hass.states.get(EVENT)
    assert launch_event.attributes["event_type"] == "launch"

    current = first if same_flight else {"startDate": "2026-12-17T02:00:00Z"}
    incomplete = _feed([current])
    del incomplete["mapNotifications"]["migRockets"]
    push(parse_alert_payload(incomplete))
    await hass.async_block_till_done()
    assert hass.states.get(STATUS).state == ("launch" if same_flight else "takeoff")
    if same_flight:
        push(parse_alert_payload(_feed([first], rockets=True)))
        await hass.async_block_till_done()
        assert hass.states.get(EVENT) == launch_event


@pytest.mark.parametrize("known", ["type", "startDate", None])
async def test_a_frame_that_leaves_out_the_flight_does_not_repeat_the_launch(
    hass, enable_custom_integrations, known
):
    """A missing time or airfield is no evidence of another flight."""
    _, push = await _setup(hass)
    flight = {"type": "Mozdok", "startDate": "2026-12-17T01:00:00Z"}
    push(parse_alert_payload(_feed([flight])))
    push(parse_alert_payload(_feed([flight], rockets=True)))
    await hass.async_block_till_done()
    launch_event, launch = hass.states.get(EVENT), hass.states.get(STATUS)
    assert launch_event.attributes["event_type"] == "launch"

    bare = _feed([{known: flight[known]}] if known else [{"other": 1}])
    bare["mapNotifications"] = {}
    push(parse_alert_payload(bare))
    await hass.async_block_till_done()
    assert hass.states.get(STATUS) == launch
    push(parse_alert_payload(_feed([flight], rockets=True)))
    await hass.async_block_till_done()
    assert hass.states.get(EVENT) == launch_event


async def test_r4_resync_after_a_long_quiet_waits_out_the_cache_of_the_lost_change(monkeypatch):
    # The socket has been quiet for longer than the cache lag; the damaged
    # publication carries a new alert. HTTP still serves the pre-loss map for a
    # while after the loss, so the resync must not accept it as the recovery.
    lag = 0.3
    monkeypatch.setattr(transport, "HTTP_MAP_MAX_LAG_SECONDS", lag, raising=False)
    loop = asyncio.get_running_loop()
    lost_at = None
    recovered = asyncio.Event()

    class Socket:
        first = True

        async def stream(self):
            nonlocal lost_at
            if self.first:
                self.first = False
                yield QUIET
                await asyncio.sleep(lag * 1.5)
                lost_at = loop.time()
                _parse([{"regionId": "31"}])
            await asyncio.Event().wait()

        async def close(self):
            pass

    class Poll:
        async def fetch(self):
            if lost_at is None or loop.time() - lost_at < lag / 3:
                return QUIET  # sampled before the lost change reached the cache
            return ALERT

    seen = []

    def receive(snap):
        seen.append(snap)
        if snap is ALERT:
            recovered.set()

    supervisor = transport.TransportSupervisor(
        Socket(), Poll(), seed_delay=0.02, ws_retry_delay=0.05
    )
    supervisor.set_listener(receive)
    await supervisor.start()
    try:
        await asyncio.wait_for(recovered.wait(), timeout=2)
    finally:
        await supervisor.stop()
    assert seen[-1] is ALERT
