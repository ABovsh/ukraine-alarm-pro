"""A connection that drops loses what was announced meanwhile: the map is read again."""

import asyncio
import gc
from types import SimpleNamespace
from unittest.mock import AsyncMock

import aiohttp
import pytest
from aiohttp.abc import AbstractResolver
from test_order_number import ORDER, _snap

from custom_components.ukraine_alarm_pro.api import poll as poll_module
from custom_components.ukraine_alarm_pro.api import supervisor as transport
from custom_components.ukraine_alarm_pro.api.errors import (
    LostPublication,
    TransportError,
    Unreachable,
)
from custom_components.ukraine_alarm_pro.api.poll import PollTransport
from custom_components.ukraine_alarm_pro.api.ws import WsTransport

QUIET, ALERT = _snap(ORDER), _snap(ORDER + 1, "31")
EARLY, LAG = 0.1, 0.3  # the real 10 s and the cache lag, scaled down


@pytest.fixture(autouse=True)
def fast(monkeypatch):
    monkeypatch.setattr(transport, "CATCH_UP_READS", (EARLY,))
    monkeypatch.setattr(transport, "HTTP_MAP_MAX_LAG_SECONDS", LAG)


class Ws:
    """Each connection is a script: a map to publish, seconds to wait, or an error to end with."""

    on_connected = None

    def __init__(self, *connections):
        self.connections = list(connections)
        self.connected = []

    async def stream(self):
        script = self.connections.pop(0) if self.connections else []
        if script == "refused":
            raise TransportError("refused")
        self.connected.append(asyncio.get_running_loop().time())
        self.on_connected()
        for step in script:
            if isinstance(step, Exception):
                raise step
            if isinstance(step, int | float):
                await asyncio.sleep(step)
            else:
                yield step
        await asyncio.Event().wait()

    async def close(self):
        pass


class Poll:
    source = "official_http"

    def __init__(self, answer):
        self.answer = answer if callable(answer) else lambda: answer
        self.at = []

    async def fetch(self):
        self.at.append(asyncio.get_running_loop().time())
        answer = self.answer()
        if isinstance(answer, Exception):
            raise answer
        return answer


async def _run(ws, poll, seconds, **options):
    sup = transport.TransportSupervisor(
        ws, poll, **{"seed_delay": 0.02, "ws_retry_delay": 0.03, "seed_retry_interval": 0.05, **options})
    seen = []
    sup.set_listener(seen.append)
    await sup.start()
    try:
        await asyncio.sleep(seconds)
    finally:
        await sup.stop()
    return sup, seen


async def test_an_alert_announced_during_a_drop_is_found_at_once():
    ws = Ws([QUIET, 0.05, TransportError("ws closed")], [])
    _, seen = await _run(ws, Poll(ALERT), 0.05 + 0.02 + 0.05)
    assert seen == [QUIET, ALERT]


async def test_the_last_read_outwaits_the_cache():
    """HTTP serves the map from before the gap until the cache has caught up."""
    loop = asyncio.get_running_loop()
    ws = Ws([QUIET, 0.05, TransportError("ws closed")], [])
    fresh_at = loop.time() + 0.05 + 0.03 + LAG * 0.9
    _, seen = await _run(ws, Poll(lambda: ALERT if loop.time() >= fresh_at else QUIET), 0.6)
    assert seen[-1] is ALERT
    assert set(map(id, seen[:-1])) == {id(QUIET)}


async def test_a_change_just_before_the_first_connection_is_found_too():
    loop = asyncio.get_running_loop()
    fresh_at = loop.time() + LAG * 0.9
    poll = Poll(lambda: ALERT if loop.time() >= fresh_at else QUIET)
    _, seen = await _run(Ws([]), poll, 0.5)
    assert seen[-1] is ALERT
    # The seed, the early read and the last one.
    assert len(poll.at) == 3


async def test_a_map_from_the_new_connection_ends_the_check():
    ws = Ws([QUIET, 0.05, TransportError("ws closed")], [0.01, ALERT])
    poll = Poll(QUIET)
    _, seen = await _run(ws, poll, 0.6)
    assert seen[-1] is ALERT
    assert not [at for at in poll.at if at > ws.connected[1]]


async def test_a_steady_connection_is_checked_once():
    poll = Poll(QUIET)
    await _run(Ws([QUIET]), poll, 0.8)
    assert poll.at == []  # published right after connecting: nothing to check


async def test_a_failed_last_read_is_repeated():
    answers = iter([TransportError("down")] * 4)
    ws = Ws([QUIET, 0.05, TransportError("ws closed")], [])
    _, seen = await _run(ws, Poll(lambda: next(answers, ALERT)), 0.8)
    assert seen[-1] is ALERT


async def test_a_request_from_before_the_deadline_is_not_the_last_word():
    """The early read is still out when the last one is due: its answer may predate the gap."""
    calls = []

    class Slow(Poll):
        async def fetch(self):
            calls.append(asyncio.get_running_loop().time())
            if len(calls) == 1:
                await asyncio.sleep(LAG)
                return QUIET
            return ALERT

    ws = Ws([QUIET, 0.05, TransportError("ws closed")], [])
    _, seen = await _run(ws, Slow(None), 0.7, seed_delay=0.02)
    assert seen[-1] is ALERT
    assert calls[-1] >= ws.connected[1] + LAG - 0.01


async def test_the_proxy_cannot_clear_an_alert_found_after_the_drop(monkeypatch):
    """The early read finds the alert; then the official map fails over to a proxy behind it."""
    monkeypatch.setattr(transport, "UNNUMBERED_MAP_GUARD_SECONDS", 5)
    answers = iter([ALERT])
    ws = Ws([QUIET, 0.05, TransportError("ws closed")], [])
    _, seen = await _run(ws, Poll(lambda: next(answers, _snap(None))), 0.7)
    assert seen == [QUIET, ALERT]


async def test_a_flapping_connection_is_not_read_every_time(monkeypatch):
    ws = Ws(*[[QUIET, 0.03, TransportError("ws closed")]] * 40)
    poll = Poll(QUIET)
    await _run(ws, poll, 1, ws_retry_delay=0.001, seed_delay=0)
    assert len(ws.connected) > 10
    assert len(poll.at) <= 2


async def test_a_lost_publication_is_reloaded_as_soon_as_its_number_shows():
    ws = Ws([QUIET, 0.05, LostPublication("damaged")], [])
    _, seen = await _run(ws, Poll(ALERT), 0.05 + 0.03 + EARLY + 0.05)
    assert seen == [QUIET, ALERT]


async def test_a_request_nobody_waits_for_may_fail_quietly():
    """A publication ends the check while its request is out, and the request fails."""
    unhandled = []
    asyncio.get_running_loop().set_exception_handler(lambda _loop, context: unhandled.append(context))

    class Failing(Poll):
        async def fetch(self):
            await asyncio.sleep(0.05)
            raise TransportError("down")

    ws = Ws([QUIET, 0.05, TransportError("ws closed")], [EARLY + 0.02, ALERT])
    _, seen = await _run(ws, Failing(None), 0.5)
    gc.collect()
    assert seen[-1] is ALERT
    assert unhandled == []


async def test_refused_connections_and_polling_add_no_reads():
    poll = Poll(QUIET)
    sup, _ = await _run(Ws(*["refused"] * 9), poll, 0.4, poll_interval=60, ws_retry_delay=0.01)
    assert sup.mode == "polling"
    assert len(poll.at) <= 2  # the seed and the first poll


async def test_stopping_ends_the_check():
    poll = Poll(ALERT)
    await _run(Ws([QUIET, TransportError("ws closed")], []), poll, 0.01)
    before = len(poll.at)
    await asyncio.sleep(LAG * 2)
    assert len(poll.at) == before


@pytest.mark.parametrize("subscribed", [True, False])
async def test_the_stream_reports_a_connection_once_it_is_subscribed(subscribed):
    socket = SimpleNamespace(
        receive=AsyncMock(return_value=SimpleNamespace(type=aiohttp.WSMsgType.CLOSED, data=None)),
        closed=False, close=AsyncMock())
    session = AsyncMock()
    session.ws_connect.return_value = socket
    ws = WsTransport(session)
    ws._mint_token = AsyncMock(return_value=("token", "unused"))
    ws.handshake = AsyncMock(
        return_value={"result": {}}, side_effect=None if subscribed else TransportError("no reply"))
    connected = []
    ws.on_connected = lambda: connected.append(1)
    with pytest.raises(TransportError):
        async for _ in ws.stream():
            pass
    assert connected == [1] * subscribed


async def test_no_network_is_a_different_failure_than_a_server_that_refuses():
    """Nothing listens on the port, as when the internet is down: no server was asked for anything."""
    async with aiohttp.ClientSession() as session:
        with pytest.raises(Unreachable):
            await PollTransport(session, base_url="http://127.0.0.1:9").fetch()


async def test_a_network_that_swallows_packets_is_unreachable_too(monkeypatch):
    """The provider is down and the router is up: attempts hang instead of being refused."""

    class Silent(AbstractResolver):
        async def resolve(self, host, port=0, family=0):
            await asyncio.sleep(30)

        async def close(self):
            """Nothing is held."""

    monkeypatch.setattr(poll_module, "CONNECT_TIMEOUT", 0.05)
    async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(resolver=Silent())) as session:
        with pytest.raises(Unreachable):
            await PollTransport(session, base_url="http://alerts.test", timeout=1).fetch()


async def test_a_server_that_accepts_and_stays_silent_is_not_unreachable():
    """It was reached and may be overloaded: the growing pause must spare it."""
    async with await asyncio.start_server(lambda _r, _w: None, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        async with aiohttp.ClientSession() as session:
            with pytest.raises(TransportError) as caught:
                await PollTransport(session, base_url=f"http://127.0.0.1:{port}", timeout=0.2).fetch()
    assert not isinstance(caught.value, Unreachable)


@pytest.mark.parametrize(("error", "rare"), [(Unreachable("no network"), False), (TransportError("500"), True)])
async def test_polling_keeps_its_pace_while_there_is_no_network(error, rare):
    """After an outage the alert must not wait for a back-off that spared no server."""
    poll = Poll(error)
    await _run(Ws(*["refused"] * 3), poll, 0.75, poll_interval=0.05,
               ws_retry_delay=0.001, ws_probe_interval=60, seed_delay=60)
    assert len(poll.at) <= 6 if rare else len(poll.at) >= 9
