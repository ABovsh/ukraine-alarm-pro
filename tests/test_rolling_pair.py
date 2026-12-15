"""Bounded rolling windows use the same journal data as a full scan."""

from datetime import UTC, datetime, timedelta
from unittest.mock import Mock
from zoneinfo import ZoneInfo

import pytest
from test_alert_history import FakeStore, _hist, _payload
from test_calendar_stats import _episode

DAY = 86400
NOW = datetime(2026, 10, 25, 6, tzinfo=UTC)
REGION = "31"


def test_no_closed_gaps_needs_no_episode_edges(monkeypatch):
    history, _ = _hist()
    episodes = Mock(return_value=[])
    monkeypatch.setattr(history, "_episodes", episodes)
    assert history._unbridged_gaps(REGION) == []
    episodes.assert_not_called()


async def test_rolling_pair_prepares_only_recent_episodes_once(monkeypatch):
    history, clock = _hist(now=NOW - timedelta(days=20))
    await history.async_load()
    history.confirm([REGION], clock["now"])
    _episode(history, NOW - timedelta(days=15), NOW - timedelta(days=14))
    spanning = NOW - timedelta(days=8)
    _episode(history, spanning, NOW - timedelta(days=6))
    _episode(history, NOW - timedelta(hours=1))
    history.mark_gap([REGION])
    history.confirm([REGION], NOW)
    clock["now"] = NOW

    spans = Mock(wraps=history._spans)
    gaps = Mock(wraps=history._unbridged_gaps)
    monkeypatch.setattr(history, "_spans", spans)
    monkeypatch.setattr(history, "_unbridged_gaps", gaps)

    pair = history.rolling_pair(REGION, now=NOW)
    spans.assert_called_once()
    gaps.assert_called_once()
    assert [ep["observed_started_at"] for ep in spans.call_args.args[2]] == [
        spanning.isoformat(), (NOW - timedelta(hours=1)).isoformat()
    ]
    assert pair[DAY]["window_seconds"] == DAY
    assert pair[7 * DAY]["window_seconds"] == 7 * DAY


@pytest.mark.parametrize("scenario", [
    "zero", "bridged", "small", "open_gap", "import", "open_episode",
    "clock_reversal", "recovery", "retention", "overlapping_restore",
])
async def test_rolling_pair_matches_full_scan(scenario, monkeypatch):
    start = NOW - timedelta(days=21)
    history, clock = _hist(now=start, max_days=14, max_episodes=2 if scenario == "retention" else 10)
    await history.async_load()
    history.confirm([REGION], start)
    _episode(history, start, start + timedelta(hours=1))
    _episode(history, NOW - timedelta(days=8), NOW - timedelta(days=6))
    last_start = NOW - timedelta(hours=3)
    last_end = NOW - timedelta(hours=2)
    if scenario == "small":
        _episode(history, last_start)
        history.confirm([REGION], last_end - timedelta(minutes=2))
        history.mark_gap([REGION])
        history.handle_event("cleared", _payload("cleared", last_end, active=False))
    else:
        _episode(history, last_start, last_end)
    # A future edge can make an otherwise bridgeable gap count after a clock reversal.
    if scenario in {"clock_reversal", "recovery"}:
        _episode(history, NOW + timedelta(seconds=15), NOW + timedelta(minutes=1))
        _episode(history, NOW - timedelta(hours=5), NOW - timedelta(hours=4))
        assert REGION not in history._ordered_regions
    if scenario in {"open_gap", "bridged", "recovery"}:
        if scenario == "bridged":
            history.confirm([REGION], NOW - timedelta(minutes=10))
        history.mark_gap([REGION])
    if scenario == "open_episode":
        _episode(history, NOW - timedelta(hours=1))
    if scenario == "import":
        history._official_spans[REGION] = [
            ((NOW - timedelta(days=9)).isoformat(), (NOW - timedelta(days=5)).isoformat()),
            ((NOW - timedelta(hours=4)).isoformat(), (NOW - timedelta(hours=2)).isoformat()),
        ]
        history._official_since[REGION] = start.isoformat()
    if scenario == "overlapping_restore":
        await history.async_flush()
        data = history._store.data
        overlap = dict(
            data["episodes"][-1],
            observed_started_at=(NOW - timedelta(days=9)).isoformat(),
            observed_cleared_at=(NOW - timedelta(hours=1)).isoformat(),
        )
        data["episodes"].append(overlap)
        history, clock = _hist(FakeStore(data), now=NOW)
        await history.async_load()
        assert REGION not in history._ordered_regions
    if scenario in {"zero", "bridged", "import", "open_episode", "clock_reversal", "recovery"}:
        confirm_at = NOW - timedelta(minutes=8) if scenario == "bridged" else NOW
        if scenario == "recovery":
            confirm_at += timedelta(hours=1)
        history.confirm([REGION], confirm_at)
    if scenario == "retention":
        _episode(history, NOW - timedelta(hours=1), NOW - timedelta(minutes=30))
    clock["now"] = NOW + (timedelta(hours=1) if scenario == "recovery" else timedelta())
    await history.async_flush()
    local_now = clock["now"].astimezone(ZoneInfo("Europe/Kyiv"))

    actual = history.rolling_pair(REGION, now=local_now)
    monkeypatch.setattr(
        history, "_rolling_episodes", lambda region_id, _lo, _hi: history._episodes(region_id)
    )
    expected = {
        seconds: history.rolling(REGION, seconds, now=local_now) for seconds in (DAY, 7 * DAY)
    }
    assert actual == expected
    assert actual[DAY]["quality"] == {
        "small": "gaps", "open_gap": "stale", "clock_reversal": "clock_jump",
        "overlapping_restore": "stale", "recovery": "gaps",
    }.get(scenario, "complete")
    if scenario == "clock_reversal":
        history.handle_event("resynced", _payload("resynced", NOW + timedelta(hours=1), active=False))
        assert history.rolling_pair(REGION, now=NOW + timedelta(hours=1))[DAY]["quality"] == "gaps"
    if scenario == "retention":
        assert actual[7 * DAY]["quality"] == "truncated"
