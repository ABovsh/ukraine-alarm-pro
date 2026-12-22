"""The feed numbers its maps: an older one never replaces a newer one, and never for long."""

import asyncio

import pytest

from custom_components.ukraine_alarm_pro.api import supervisor as supervisor_module
from custom_components.ukraine_alarm_pro.api.poll import OfficialPollTransport
from custom_components.ukraine_alarm_pro.api.supervisor import TransportSupervisor
from custom_components.ukraine_alarm_pro.api.ws import _publication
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


def test_a_cached_answer_does_not_undo_a_newer_map(sup, clock):
    newer = _snap(ORDER + 10**10, "31")
    sup._accept_ws(newer)
    revision, success = sup.snapshot_revision, sup._last_success
    clock["t"] += 5
    # A 5 s old cache can hold a map whose last change was 1000 s earlier.
    assert sup._emit_if_current(_snap(ORDER), revision) is False
    assert sup.seen == [newer]
    # It is not fresh data either: age and revision stay with the newer map.
    assert (sup.snapshot_revision, sup._last_success) == (revision, success)


def test_an_older_publication_is_dropped_but_shows_the_socket_is_alive(sup, clock):
    sup._accept_ws(_snap(ORDER + 1, "31"))
    clock["t"] += 1
    sup._accept_ws(_snap(ORDER))
    assert len(sup.seen) == 1
    assert len(sup._ws_times) == 2


def test_the_same_or_a_newer_number_is_accepted(sup, clock):
    for order in (ORDER, ORDER, ORDER + 1):
        clock["t"] += 1
        assert sup._emit_if_current(_snap(order, "31"), sup.snapshot_revision)
    assert len(sup.seen) == 3


def test_a_server_that_starts_counting_again_cannot_freeze_the_map(sup, clock):
    sup._accept_ws(_snap(ORDER))
    clock["t"] += supervisor_module.OLDER_MAP_GUARD_SECONDS - 1
    sup._accept_ws(_snap(5, "31"))
    assert len(sup.seen) == 1
    # Refusing an older map does not extend the guard.
    clock["t"] += 1
    sup._accept_ws(_snap(5, "31"))
    sup._accept_ws(_snap(6, "31"))
    assert [snap.order for snap in sup.seen] == [ORDER, 5, 6]


def test_maps_without_a_number_are_accepted_and_change_nothing(sup, clock):
    sup._accept_ws(_snap(ORDER))
    clock["t"] += 1
    assert sup._emit_if_current(_snap(None, "31"), sup.snapshot_revision)
    clock["t"] += 1
    assert sup._emit_if_current(_snap(ORDER - 1), sup.snapshot_revision) is False
    assert len(sup.seen) == 2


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
    monkeypatch.setattr(supervisor_module, "OLDER_MAP_GUARD_SECONDS", 3600)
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
