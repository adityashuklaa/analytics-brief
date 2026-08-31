"""The numbers themselves - including the two ways this went wrong first."""
from __future__ import annotations

import datetime as dt

import pytest

from brief.metrics import Window, compare, robust_z_scores, split_windows


def row(day: str, key: str, sessions: int, **extra):
    base = {"date": dt.date.fromisoformat(day), "page_path": key, "sessions": sessions}
    base.update(extra)
    return base


def series(start: str, values: list[int], key: str = "/x"):
    first = dt.date.fromisoformat(start)
    return [
        row((first + dt.timedelta(days=i)).isoformat(), key, v)
        for i, v in enumerate(values)
    ]


def test_windows_are_adjacent_and_equal_length():
    previous, current = split_windows(series("2026-08-01", [1] * 28), period_days=14)
    assert current.days == previous.days == 14
    assert previous.end + dt.timedelta(days=1) == current.start


def test_compare_sums_counts_over_each_window():
    rows = series("2026-08-01", [10] * 14 + [20] * 14)
    previous, current = split_windows(rows, period_days=14)
    change = compare(rows, "page_path", "sessions", previous, current)[0]
    assert change.previous == 140
    assert change.current == 280
    assert change.pct_change == pytest.approx(1.0)


def test_pct_change_is_none_rather_than_infinite_from_zero():
    rows = series("2026-08-01", [0] * 14 + [5] * 14)
    previous, current = split_windows(rows, period_days=14)
    change = compare(rows, "page_path", "sessions", previous, current)[0]
    assert change.previous == 0
    assert change.pct_change is None


def test_position_is_impression_weighted_not_summed():
    """Summing average position produced a position of 196. It is a rate."""
    rows = [
        {"date": dt.date(2026, 8, 1), "query": "q", "position": 3.0, "impressions": 1000},
        {"date": dt.date(2026, 8, 2), "query": "q", "position": 30.0, "impressions": 10},
    ]
    window = Window(dt.date(2026, 8, 1), dt.date(2026, 8, 2))
    empty = Window(dt.date(2026, 7, 1), dt.date(2026, 7, 2))
    change = compare(rows, "query", "position", empty, window, weight_by="impressions")[0]
    # unweighted mean would be 16.5, a sum would be 33
    assert change.current == pytest.approx((3.0 * 1000 + 30.0 * 10) / 1010)
    assert change.current < 4.0


def test_a_quiet_weekend_is_not_an_anomaly():
    """The first version scored every day against every other and flagged Sundays."""
    values = []
    start = dt.date(2026, 7, 6)  # a Monday
    for i in range(28):
        day = start + dt.timedelta(days=i)
        values.append(60 if day.weekday() >= 5 else 200)
    rows = [
        row((start + dt.timedelta(days=i)).isoformat(), "/x", v)
        for i, v in enumerate(values)
    ]
    assert rows[-1]["date"].weekday() == 6  # ends on a Sunday
    scores = robust_z_scores(rows, "page_path", "sessions")
    assert scores == [] or abs(scores[0].robust_z) < 3.0


def test_a_real_drop_on_a_normal_day_is_scored():
    start = dt.date(2026, 7, 6)
    values = [200] * 34 + [40]   # five weeks, so the last day has same-weekday history
    rows = [
        row((start + dt.timedelta(days=i)).isoformat(), "/x", v + (i % 3))
        for i, v in enumerate(values)
    ]
    scores = robust_z_scores(rows, "page_path", "sessions")
    assert scores and scores[0].robust_z < -3.0


def test_a_key_without_enough_same_weekday_history_is_skipped():
    rows = series("2026-08-24", [100, 100, 100, 100, 100, 100, 100, 20])
    assert robust_z_scores(rows, "page_path", "sessions") == []
