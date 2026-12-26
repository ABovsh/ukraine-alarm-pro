"""While no HTTP source works: one request per attempt without a network, both when servers answer with errors."""

import asyncio

import pytest

from custom_components.ukraine_alarm_pro.api import poll, supervisor
from custom_components.ukraine_alarm_pro.api.errors import TransportError, Unreachable
from custom_components.ukraine_alarm_pro.models import parse_alert_payload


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


async def _until_the_proxy_answers_first(chain, now, asked) -> None:
    """An outage that ends right after the official map was tried in vain."""
    while asked[-2:] != ["siren", "official"]:
        with pytest.raises(TransportError):
            await chain.fetch()
        now[0] += 70
    asked.clear()


@pytest.mark.parametrize("official_up", [True, False])
async def test_after_an_outage_the_official_map_is_asked_right_after_the_proxy(monkeypatch, official_up) -> None:
    """The proxy's copy may be minutes old, but it can also be the newer one: use it, and ask the other next."""
    now = [1000.0]
    monkeypatch.setattr(poll.time, "monotonic", lambda: now[0])
    asked: list[str] = []
    official, siren = Source("official", asked), Source("siren", asked)
    chain = poll.ChainedPollTransport([official, siren])
    await _until_the_proxy_answers_first(chain, now, asked)
    official.up, siren.up = official_up, True
    answers = []
    for _ in range(5):
        answers.append(await chain.fetch())
        now[0] += 70
    if official_up:
        assert answers == ["siren", *["official"] * 4]
        assert asked == answers
    else:  # One question, then it is left alone again.
        assert answers == ["siren"] * 5
        assert asked == ["siren", "official", *["siren"] * 4]


async def test_slow_timeouts_do_not_stretch_the_time_between_attempts(monkeypatch) -> None:
    """Two servers that take 30 s each to say nothing are still asked every five minutes."""
    slept: list[float] = []
    now = [1000.0]
    monkeypatch.setattr(supervisor.time, "monotonic", lambda: now[0])

    async def sleep(seconds: float) -> None:
        slept.append(seconds)
        now[0] += seconds
        if len(slept) == 8:
            raise asyncio.CancelledError

    class Stalled:
        async def fetch(self):
            now[0] += 60
            raise TransportError("timed out")

    sup = supervisor.TransportSupervisor(ws=None, poll=Stalled())
    monkeypatch.setattr(supervisor.asyncio, "sleep", sleep)
    with pytest.raises(asyncio.CancelledError):
        await sup._poll_loop()
    assert max(slept) + 60 <= 300
    assert min(slept) >= 60


async def test_an_answer_that_another_reader_took_is_no_failure_of_the_fallback(monkeypatch) -> None:
    """Nor are the failures of an outage long over: both together put off the next read for five minutes."""
    slept: list[float] = []

    async def sleep(seconds: float) -> None:
        slept.append(seconds)
        raise asyncio.CancelledError

    sup = supervisor.TransportSupervisor(ws=None, poll=Source("siren", []))
    sup._running = True
    sup._poll_failures = 4

    async def taken(_context: str) -> None:
        sup.snapshot_revision += 1

    monkeypatch.setattr(sup, "_fetch_poll", taken)
    monkeypatch.setattr(supervisor.asyncio, "sleep", sleep)
    with pytest.raises(asyncio.CancelledError):
        await sup._poll_loop()
    assert slept == [60]


async def test_a_new_outage_does_not_start_with_the_pauses_of_the_last_one(monkeypatch) -> None:
    slept: list[float] = []

    async def sleep(seconds: float) -> None:
        slept.append(seconds)
        raise asyncio.CancelledError

    class Broken:
        async def fetch(self):
            raise TransportError("500")

    sup = supervisor.TransportSupervisor(ws=None, poll=Broken())
    sup._poll_failures = 4
    monkeypatch.setattr(supervisor.asyncio, "sleep", sleep)
    with pytest.raises(asyncio.CancelledError):
        await sup._poll_loop()
    assert slept[0] < 80


@pytest.mark.parametrize(("age", "accepted"), [(1, False), (125, True)])
async def test_the_proxy_may_not_replace_a_map_confirmed_just_before_a_reload(age, accepted) -> None:
    """Its copy has no number and can be older than the restored map: as within one run, two minutes must pass."""
    sup = supervisor.TransportSupervisor(ws=None, poll=Source("siren", []))
    sup._running = True
    sup.hold_seed(age)
    sup._http_started_at = supervisor.time.monotonic()
    assert sup._emit_if_current(parse_alert_payload([]), sup.snapshot_revision) is accepted


@pytest.mark.parametrize(("source", "last_read"), [("official_http", 60), ("siren", 120)])
async def test_after_a_connection_the_last_read_waits_out_the_cache_of_its_source(
    monkeypatch, source, last_read
) -> None:
    """The proxy can be two minutes behind: a map it gave after one can lack a change from before the connection."""
    now = [1000.0]
    monkeypatch.setattr(supervisor.time, "monotonic", lambda: now[0])
    real_sleep = asyncio.sleep

    async def sleep(seconds: float) -> None:
        now[0] += seconds
        await real_sleep(0)

    monkeypatch.setattr(supervisor.asyncio, "sleep", sleep)
    asked: list[float] = []

    class Map:
        async def fetch(self):
            asked.append(now[0] - 1000)
            return parse_alert_payload([])

    Map.source = source
    sup = supervisor.TransportSupervisor(ws=None, poll=Map())
    sup._running = True
    sup._read_past_the_cache()
    await sup._catch_up_task
    assert asked[-1] == pytest.approx(last_read)
