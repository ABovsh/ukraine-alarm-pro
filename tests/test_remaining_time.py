"""How much longer an alert may last, given how long it has run already."""

import itertools
from datetime import timedelta

from test_alert_history import FakeStore, _hist, _payload
from test_short_gaps import T0
from test_typical_and_small_gaps import _alerts


def _row(rows, seconds):
    return next((row for row in rows if row["from"] <= seconds < row["to"]), None)


async def test_only_alerts_that_lasted_this_long_count():
    # Ten alerts of 10 min, ten of 60..150 min.
    history, _clock = await _alerts([10] * 10 + list(range(60, 160, 10)))
    rows = history.typical("31")["remaining"]
    # At the start all 20 count: half of them are over within 10 to 102.5 min.
    assert _row(rows, 0) == {"from": 0, "to": 300, "p25_seconds": 600, "p75_seconds": round(102.5 * 60)}
    # At 12 min the short ones are out of the picture.
    assert _row(rows, 12 * 60) == {
        "from": 600, "to": 900, "p25_seconds": round(72.5 * 60), "p75_seconds": round(117.5 * 60)}


async def test_the_table_ends_where_too_few_alerts_are_left():
    history, _clock = await _alerts([10] * 10 + list(range(60, 160, 10)))
    rows = history.typical("31")["remaining"]
    # Ten alerts lasted longer than 55 min, nine longer than 60.
    assert rows[-1]["to"] == 3600
    assert _row(rows, 3600) is None
    assert [row["from"] for row in rows] == [row["to"] - 300 for row in rows]
    assert all(a["to"] == b["from"] for a, b in itertools.pairwise(rows))


async def test_steps_grow_with_the_length_and_the_table_stays_small():
    history, _clock = await _alerts([1000] * 12)
    rows = history.typical("31")["remaining"]
    assert rows[-1]["to"] == 12 * 3600
    assert len(rows) == 24 + 40
    assert _row(rows, 2 * 3600)["to"] == 2 * 3600 + 900


async def test_a_running_alert_and_a_short_history_add_nothing():
    history, _clock = await _alerts([30] * 10)
    history.handle_event("started", _payload("started", T0 - timedelta(hours=5), active=True,
                                             declared=(T0 - timedelta(hours=5)).isoformat()))
    assert history.typical("31")["remaining"][-1]["to"] == 1800
    history, _clock = _hist(FakeStore(), now=T0)
    await history.async_load()
    assert history.typical("31") is None
