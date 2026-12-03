"""Run both WebSocket callers against the same offline protocol replies."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import aiohttp
import pytest

from custom_components.ukraine_alarm_pro.api.errors import TransportError
from custom_components.ukraine_alarm_pro.api.ws import WsTransport
from scripts import live_contract_check

TOKEN = "token"
WS_URL = "wss://example.invalid/ws"
COMMANDS = [
    {"id": 1, "params": {"token": TOKEN}},
    {"id": 2, "method": 1, "params": {"channel": "updateMap"}},
    {"id": 3, "method": 6, "params": {"channel": "updateMap"}},
]
EMPTY_HISTORY = {"id": 3, "result": {"publications": []}}
REFUSED_HISTORY = {"id": 3, "error": {"code": 108, "message": "not available"}}
PUBLICATION = {
    "result": {
        "channel": "updateMap",
        "data": {
            "data": {
                "alerts": [
                    {
                        "regionId": "31",
                        "regionType": "State",
                        "activeAlerts": [{"type": "AIR", "lastUpdate": "2026-12-03T06:00:00Z"}],
                    }
                ]
            }
        },
    }
}


class Socket:
    def __init__(self, *frames):
        self.frames = iter(frames)
        self.events = []
        self.closed = False

    async def send_str(self, data):
        self.events.append(json.loads(data))

    async def receive(self, timeout=None):
        self.events.append(timeout)
        frame = next(self.frames)
        if frame is None:
            # Trigger the receive timeout without waiting 30 seconds.
            assert timeout == 30
            async with asyncio.timeout(0):
                await asyncio.Event().wait()
        return SimpleNamespace(
            type=aiohttp.WSMsgType.TEXT,
            data="\n".join(json.dumps(reply) for reply in frame),
        )

    async def close(self):
        assert not self.closed
        self.events.append("close")
        self.closed = True


@pytest.fixture
def shared_handshake(monkeypatch):
    handshake = AsyncMock(wraps=getattr(WsTransport, "handshake", None))
    monkeypatch.setattr(WsTransport, "handshake", handshake, raising=False)
    return handshake


@pytest.fixture
def transport_and_session(monkeypatch):
    monkeypatch.setattr(WsTransport, "_mint_token", AsyncMock(return_value=(TOKEN, WS_URL)))

    def build(socket):
        session = SimpleNamespace(ws_connect=AsyncMock(return_value=socket))
        return WsTransport(session), session

    return build


@pytest.mark.parametrize("caller", ["production", "checker"])
@pytest.mark.parametrize("batched", [False, True], ids=["empty_history", "batched_publication"])
async def test_both_callers_use_shared_handshake(
    caller, batched, shared_handshake, transport_and_session
):
    subscribe_ack = ({"id": 2, "result": {}},)
    if batched:
        subscribe_ack += (PUBLICATION,)
    socket = Socket(({"id": 1, "result": {}},), subscribe_ack, (EMPTY_HISTORY,), (PUBLICATION,))
    transport, session = transport_and_session(socket)

    expected_events = [COMMANDS[0], 30, COMMANDS[1], 30, COMMANDS[2], 30]
    if caller == "production":
        stream = transport.stream()
        try:
            snapshot = await anext(stream)
            assert list(snapshot.regions) == ["31"]
            assert not socket.closed
        finally:
            await stream.aclose()
        if not batched:
            expected_events.append(None)  # Read the next live publication after empty history.
        session.ws_connect.assert_awaited_once_with(WS_URL, heartbeat=25)
    else:
        await live_contract_check.check_ws(session, TOKEN, WS_URL)
        session.ws_connect.assert_awaited_once_with(WS_URL)

    assert socket.events == [*expected_events, "close"]
    shared_handshake.assert_awaited_once_with(socket, TOKEN, [PUBLICATION] if batched else [])


@pytest.mark.parametrize("caller", ["production", "checker"])
async def test_both_callers_close_on_refused_history(
    caller, shared_handshake, transport_and_session
):
    socket = Socket(({"id": 1, "result": {}},), ({"id": 2, "result": {}},), (REFUSED_HISTORY,))
    transport, session = transport_and_session(socket)

    with pytest.raises(TransportError, match="centrifugo error.*not available"):
        if caller == "production":
            await anext(transport.stream())
        else:
            await live_contract_check.check_ws(session, TOKEN, WS_URL)

    assert socket.events == [COMMANDS[0], 30, COMMANDS[1], 30, COMMANDS[2], 30, "close"]
    shared_handshake.assert_awaited_once_with(socket, TOKEN, [])


@pytest.mark.parametrize("caller", ["production", "checker"])
async def test_both_callers_close_on_handshake_timeout(
    caller, monkeypatch, shared_handshake, transport_and_session
):
    socket = Socket(({"id": 1, "result": {}},), ({"id": 2, "result": {}},), None)
    transport, session = transport_and_session(socket)

    if caller == "production":
        with pytest.raises(TransportError, match="ws connect failed") as raised:
            await anext(transport.stream())
        assert isinstance(raised.value.__cause__, TimeoutError)
    else:
        deadlines = []

        def expire_on_next_wait(seconds):
            deadlines.append(seconds)
            return asyncio.timeout(0)

        monkeypatch.setattr(live_contract_check, "asyncio", SimpleNamespace(timeout=expire_on_next_wait))
        with pytest.raises(TimeoutError):
            await live_contract_check.check_ws(session, TOKEN, WS_URL)
        assert deadlines == [20]

    assert socket.events == [COMMANDS[0], 30, COMMANDS[1], 30, COMMANDS[2], 30, "close"]
    shared_handshake.assert_awaited_once_with(socket, TOKEN, [])
