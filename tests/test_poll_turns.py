"""While no HTTP source works: one request per attempt without a network, both when servers answer with errors."""

import pytest

from custom_components.ukraine_alarm_pro.api import poll
from custom_components.ukraine_alarm_pro.api.errors import TransportError, Unreachable


class Source:
    def __init__(self, name: str, asked: list[str]) -> None:
        self.source, self._asked, self.up = name, asked, False
        self.error: type[TransportError] = Unreachable

    async def fetch(self) -> str:
        self._asked.append(self.source)
        if not self.up:
            raise self.error("down")
        return self.source


async def test_no_network_never_costs_two_timeouts_per_attempt(monkeypatch) -> None:
    now = [1000.0]
    monkeypatch.setattr(poll.time, "monotonic", lambda: now[0])
    asked: list[str] = []
    official, siren = Source("official", asked), Source("siren", asked)
    chain = poll.ChainedPollTransport([official, siren])
    for _ in range(3):  # Two failures switch to the backup, which fails too.
        with pytest.raises(TransportError):
            await chain.fetch()
        now[0] += 70
    asked.clear()
    for _ in range(4):
        with pytest.raises(TransportError):
            await chain.fetch()
        now[0] += 70
    assert asked == ["siren", "official", "siren", "official"]

    official.up = True
    with pytest.raises(TransportError):
        await chain.fetch()
    now[0] += 70
    assert await chain.fetch() == "official"
    assert chain.source == "official"


async def test_servers_that_answer_with_errors_are_both_asked_at_every_attempt(monkeypatch) -> None:
    """After errors the attempts come minutes apart: turns would double the wait for the official map."""
    now = [1000.0]
    monkeypatch.setattr(poll.time, "monotonic", lambda: now[0])
    asked: list[str] = []
    official, siren = Source("official", asked), Source("siren", asked)
    official.error = siren.error = TransportError
    chain = poll.ChainedPollTransport([official, siren])
    for _ in range(3):
        with pytest.raises(TransportError):
            await chain.fetch()
        now[0] += 300
    asked.clear()
    for _ in range(2):
        with pytest.raises(TransportError):
            await chain.fetch()
        now[0] += 300
    assert asked == ["official", "siren"] * 2

    official.up = True
    assert await chain.fetch() == "official"
