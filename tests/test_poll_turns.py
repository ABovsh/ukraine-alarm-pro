"""While no HTTP source works they take turns: one request per attempt."""

import pytest

from custom_components.ukraine_alarm_pro.api import poll
from custom_components.ukraine_alarm_pro.api.errors import TransportError


class Source:
    def __init__(self, name: str, asked: list[str]) -> None:
        self.source, self._asked, self.up = name, asked, False

    async def fetch(self) -> str:
        self._asked.append(self.source)
        if not self.up:
            raise TransportError("down")
        return self.source


async def test_an_outage_never_costs_two_timeouts_per_attempt(monkeypatch) -> None:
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
