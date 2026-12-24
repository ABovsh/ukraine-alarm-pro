"""The feed numbers its maps: an older one never replaces a newer one, and never for long."""

import asyncio
from types import SimpleNamespace

import pytest

from custom_components.ukraine_alarm_pro.api import supervisor as supervisor_module
from custom_components.ukraine_alarm_pro.api.errors import LostPublication
from custom_components.ukraine_alarm_pro.api.poll import OfficialPollTransport
from custom_components.ukraine_alarm_pro.api.supervisor import TransportSupervisor
from custom_components.ukraine_alarm_pro.api.ws import _publication
from custom_components.ukraine_alarm_pro.const import HTTP_MAP_MAX_LAG_SECONDS
from custom_components.ukraine_alarm_pro.models import Snapshot, parse_alert_payload

ORDER = 639_020_000_000_000_000  # .NET ticks, December 2025


def _payload(order=None, *regions):
    payload = {"alerts": [
        {"regionId": rid, "activeAlerts": [{"type": "AIR", "lastUpdate": "2026-12-17T06:00:00Z"}]}
        for rid in regions]}
    if order is not None:
        payload["actionIndex"] = {"lastActionIndex": order}
    return payload


def _snap(order=None, *regions):
    return parse_alert_payload(_payload(order, *regions))


def test_both_official_sources_carry_the_number():
    payload = _payload(ORDER, "31")
    frame = {"result": {"channel": "updateMap", "data": {"data": payload}}}
    assert _publication(frame).order == ORDER
    assert OfficialPollTransport(None)._parse(payload).order == ORDER
    # The proxy answers with a bare list.
    assert parse_alert_payload(payload["alerts"]).order is None


@pytest.mark.parametrize("index", [
    None, [], 5, {}, {"lastActionIndex": None}, {"lastActionIndex": True},
    {"lastActionIndex": str(ORDER)}, {"lastActionIndex": 1.5}, {"lastActionIndex": 0}, {"lastActionIndex": -3},
])
def test_a_damaged_number_never_costs_the_map(index):
    snap = parse_alert_payload({**_payload(None, "31"), "actionIndex": index})
    assert snap.order is None
    assert "31" in snap.active


@pytest.mark.parametrize("data", [[], [{"regionId": "31", "activeAlerts": []}]])
def test_a_publication_that_is_not_a_map_clears_nothing(data):
    """Only the proxy answers with a bare list; from the stream an empty one is damage, not an all clear."""
    with pytest.raises(LostPublication):
        _publication({"result": {"channel": "updateMap", "data": {"data": data}}})


def test_the_number_is_not_part_of_the_content():
    assert Snapshot(order=1) == Snapshot(order=2)
    assert _snap(ORDER, "31").signature == _snap(ORDER + 1, "31").signature


@pytest.fixture
def clock(monkeypatch):
    now = {"t": 1000.0}
    monkeypatch.setattr(supervisor_module.time, "monotonic", lambda: now["t"])
    return now


@pytest.fixture
def sup():
    supervisor = TransportSupervisor(ws=None, poll=None)
    supervisor._running = True
    supervisor.seen = []
    supervisor.set_listener(supervisor.seen.append)
    return supervisor


def _http(sup, clock, snap):
    """An HTTP answer requested right now."""
    sup._http_started_at = clock["t"]
    return sup._emit_if_current(snap, sup.snapshot_revision)


def test_a_cached_answer_does_not_undo_a_newer_map(sup, clock):
    newer = _snap(ORDER + 10**10, "31")
    sup._accept_ws(newer)
    revision, success = sup.snapshot_revision, sup._last_success
    clock["t"] += 5
    # A 5 s old cache can hold a map whose last change was 1000 s earlier.
    assert _http(sup, clock, _snap(ORDER)) is False
    assert sup.seen == [newer]
    # It is not fresh data either: age and revision stay with the newer map.
    assert (sup.snapshot_revision, sup._last_success) == (revision, success)


async def test_an_older_publication_is_dropped_but_shows_the_socket_is_alive(sup):
    sup._accept_ws(_snap(ORDER + 1, "31"))
    sup._accept_ws(_snap(ORDER))
    assert len(sup.seen) == 1
    assert len(sup._ws_times) == 2
    sup._cancel_catch_up()


def test_the_same_or_a_newer_number_is_accepted(sup, clock):
    for order in (ORDER, ORDER, ORDER + 1):
        clock["t"] += 1
        assert _http(sup, clock, _snap(order, "31"))
    assert len(sup.seen) == 3


def test_confirming_a_map_does_not_extend_its_guard(sup, clock):
    """Else a cache repeating the old map would keep a restarted numbering out."""
    assert _http(sup, clock, _snap(ORDER))
    clock["t"] += HTTP_MAP_MAX_LAG_SECONDS - 1
    assert _http(sup, clock, _snap(ORDER))
    assert not _http(sup, clock, _snap(5, "31"))
    clock["t"] += 1
    assert _http(sup, clock, _snap(5, "31"))
    assert _http(sup, clock, _snap(6, "31"))


async def test_one_refused_publication_is_settled_by_the_http_map(sup, monkeypatch):
    """The server counts again and the refused map is the alert; nothing follows it."""
    monkeypatch.setattr(supervisor_module, "HTTP_MAP_MAX_LAG_SECONDS", 0.2)
    monkeypatch.setattr(supervisor_module, "CATCH_UP_READS", (0.05,))
    loop = asyncio.get_running_loop()
    refused_at = loop.time()

    class Poll:
        async def fetch(self):  # the cache repeats the old map at first
            return _snap(5, "31") if loop.time() - refused_at > 0.15 else _snap(ORDER)

    sup._poll = Poll()
    sup._accept_ws(_snap(ORDER))
    sup._accept_ws(_snap(5, "31"))
    assert len(sup.seen) == 1
    await asyncio.sleep(0.3)
    sup._running = False
    assert sup.seen[-1].order == 5
    assert "31" in sup.seen[-1].active


def test_a_map_without_a_number_cannot_undo_a_recent_numbered_one(sup, clock):
    """The proxy after the official map: which of the two is newer is unknown."""
    guard = supervisor_module.UNNUMBERED_MAP_GUARD_SECONDS
    assert _http(sup, clock, _snap(ORDER, "31"))
    clock["t"] += guard - 1
    assert not _http(sup, clock, _snap(None))
    clock["t"] += 1
    assert _http(sup, clock, _snap(None))
    # And back: the official map may still be a cached one from before.
    clock["t"] += HTTP_MAP_MAX_LAG_SECONDS - 1
    assert not _http(sup, clock, _snap(ORDER + 1, "31"))
    clock["t"] += 1
    assert _http(sup, clock, _snap(ORDER + 1, "31"))


def test_a_publication_too_holds_back_maps_without_a_number(sup, clock):
    sup._accept_ws(_snap(ORDER, "31"))
    clock["t"] += supervisor_module.UNNUMBERED_MAP_GUARD_SECONDS - 1
    assert not _http(sup, clock, _snap(None))


def test_a_feed_without_numbers_works_as_before(sup, clock):
    for snap in (_snap(None), _snap(None, "31")):
        assert _http(sup, clock, snap)


@pytest.mark.parametrize(
    ("source", "guard"),
    [("official_http", HTTP_MAP_MAX_LAG_SECONDS), ("siren", supervisor_module.UNNUMBERED_MAP_GUARD_SECONDS)],
)
def test_without_numbers_a_cached_answer_cannot_undo_a_publication(sup, clock, source, guard):
    """The stream drops right after an alert, and polling starts with the cache."""
    sup._poll = SimpleNamespace(source=source)
    sup._accept_ws(_snap(None, "31"))
    clock["t"] += guard - 1
    assert not _http(sup, clock, _snap(None))
    clock["t"] += 1
    assert _http(sup, clock, _snap(None))


async def test_polling_skips_an_older_answer_and_goes_on():
    class Poll:
        def __init__(self):
            self.answers = [_snap(ORDER + 2, "31"), _snap(ORDER + 1), _snap(ORDER + 3, "31", "14")]

        async def fetch(self):
            return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]

    class Ws:
        async def close(self):
            pass

    sup = TransportSupervisor(ws=Ws(), poll=Poll(), poll_interval=0.01)
    seen = []
    sup.set_listener(seen.append)
    sup._running = True
    sup._set_mode("polling")
    await asyncio.sleep(0.1)
    assert sup._poll_failures == 0
    await sup.stop()
    assert [set(snap.active) for snap in seen[:2]] == [{"31"}, {"31", "14"}]


async def test_a_refused_cross_check_is_no_evidence_of_a_missed_update(sup, monkeypatch):
    """The guard is shorter than any cross-check, but the check must not rely on it."""
    monkeypatch.setattr(supervisor_module, "HTTP_MAP_MAX_LAG_SECONDS", 3600)
    closed = []

    class Ws:
        async def close(self):
            closed.append(1)

    class Poll:
        async def fetch(self):
            return _snap(ORDER)

    sup._ws, sup._poll = Ws(), Poll()
    sup._watchdog_interval = 0.01
    sup._stale_after = 0.02
    sup._accept_ws(_snap(ORDER + 1, "31"))
    task = asyncio.create_task(sup._watchdog())
    await asyncio.sleep(0.15)
    task.cancel()
    assert sup._last_check is not None
    assert len(sup.seen) == 1
    assert not closed
    assert sup.mode == "websocket"


def test_a_slow_answer_is_judged_by_when_it_was_asked(clock):
    """Asked 35 s after the change and answered 30 s later, it can still be the map from before it."""
    sup = TransportSupervisor(ws=None, poll=None)
    sup._running = True
    sup._emit(_snap(ORDER, "31"))
    clock["t"] += 35
    sup._http_started_at = clock["t"]
    clock["t"] += 30
    assert not sup._emit_if_current(_snap(ORDER - 1), sup.snapshot_revision)
    sup._http_started_at = clock["t"]
    assert sup._emit_if_current(_snap(ORDER - 1), sup.snapshot_revision)
