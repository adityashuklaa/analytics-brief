"""Turn accepted rows into the numbers a brief is allowed to talk about.

Two comparisons, because they fail differently. Period-over-period says what
changed; a robust z-score against the page's own history says whether the change
is larger than that page's normal noise. A page that swings 30% every week is
not news at 30%.

Median absolute deviation, not standard deviation: the outlier we are hunting
would otherwise inflate the very spread we measure it against.

The first version of this scored the latest day against every previous day and
flagged all seven pages every Sunday - weekend traffic is a third lower and that
is not news. It now scores a day against the same weekday only, which is why it
needs `MIN_HISTORY_POINTS` weeks of history rather than that many days.
"""
from __future__ import annotations

import datetime as dt
import statistics
from collections import defaultdict
from dataclasses import dataclass

from brief.ingest import Table

MAD_TO_SIGMA = 1.4826  # makes MAD comparable to a standard deviation on normal data
MIN_HISTORY_POINTS = 4  # same-weekday observations needed before a score is meaningful


@dataclass(frozen=True)
class Window:
    start: dt.date
    end: dt.date

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1

    def contains(self, day: dt.date) -> bool:
        return self.start <= day <= self.end

    def label(self) -> str:
        return f"{self.start.isoformat()}..{self.end.isoformat()}"


@dataclass(frozen=True)
class Change:
    dimension: str        # "page" or "channel" or "query"
    key: str
    metric: str
    current: float
    previous: float

    @property
    def delta(self) -> float:
        return self.current - self.previous

    @property
    def pct_change(self) -> float | None:
        if self.previous == 0:
            return None
        return (self.current - self.previous) / self.previous


@dataclass(frozen=True)
class Anomaly:
    key: str
    metric: str
    value: float
    median: float
    robust_z: float
    day: dt.date


def split_windows(rows: list[dict], period_days: int = 14) -> tuple[Window, Window]:
    """The most recent `period_days`, and the equally long period before it."""
    if not rows:
        raise ValueError("cannot derive windows from an empty table")
    last = max(r["date"] for r in rows)
    current = Window(last - dt.timedelta(days=period_days - 1), last)
    previous = Window(current.start - dt.timedelta(days=period_days), current.start - dt.timedelta(days=1))
    return previous, current


def _totals(rows: list[dict], key: str, metric: str, window: Window) -> dict[str, float]:
    out: dict[str, float] = defaultdict(float)
    for row in rows:
        if window.contains(row["date"]):
            out[row[key]] += row[metric]
    return dict(out)


def _weighted_means(
    rows: list[dict], key: str, metric: str, weight: str, window: Window
) -> dict[str, float]:
    """Average a rate-like metric, weighted by volume.

    Averaging average position across days unweighted lets a day with nine
    impressions count as much as a day with nine thousand; summing it is worse
    still and produces a position of 196.
    """
    numerator: dict[str, float] = defaultdict(float)
    denominator: dict[str, float] = defaultdict(float)
    for row in rows:
        if not window.contains(row["date"]):
            continue
        w = float(row.get(weight, 0) or 0)
        if w <= 0:
            continue
        numerator[row[key]] += float(row[metric]) * w
        denominator[row[key]] += w
    return {k: numerator[k] / denominator[k] for k in numerator if denominator[k] > 0}


def compare(
    rows: list[dict],
    key: str,
    metric: str,
    previous: Window,
    current: Window,
    weight_by: str | None = None,
) -> list[Change]:
    """Period over period. Counts are summed; pass `weight_by` for rate metrics."""
    if weight_by:
        before = _weighted_means(rows, key, metric, weight_by, previous)
        after = _weighted_means(rows, key, metric, weight_by, current)
    else:
        before = _totals(rows, key, metric, previous)
        after = _totals(rows, key, metric, current)
    keys = sorted(set(before) | set(after))
    changes = [
        Change(dimension=key, key=k, metric=metric,
               current=after.get(k, 0.0), previous=before.get(k, 0.0))
        for k in keys
    ]
    return sorted(changes, key=lambda c: abs(c.delta), reverse=True)


def robust_z_scores(rows: list[dict], key: str, metric: str) -> list[Anomaly]:
    """Score the latest day of each key against that key's own same-weekday history."""
    series: dict[str, dict[dt.date, float]] = defaultdict(lambda: defaultdict(float))
    for row in rows:
        series[row[key]][row["date"]] += float(row[metric])

    anomalies: list[Anomaly] = []
    for k, daily in series.items():
        ordered = sorted(daily.items())
        if not ordered:
            continue
        last_day, last_value = ordered[-1]
        history = [v for day, v in ordered[:-1] if day.weekday() == last_day.weekday()]
        if len(history) < MIN_HISTORY_POINTS:
            continue
        median = statistics.median(history)
        mad = statistics.median([abs(v - median) for v in history])
        scale = mad * MAD_TO_SIGMA
        if scale == 0:
            continue
        anomalies.append(
            Anomaly(key=k, metric=metric, value=last_value, median=median,
                    robust_z=(last_value - median) / scale, day=last_day)
        )
    return sorted(anomalies, key=lambda a: abs(a.robust_z), reverse=True)


def summarise(pages: Table, queries: Table, period_days: int = 14) -> dict:
    previous, current = split_windows(pages.rows, period_days)
    return {
        "windows": {"previous": previous, "current": current},
        "sessions_by_page": compare(pages.rows, "page_path", "sessions", previous, current),
        "sessions_by_channel": compare(pages.rows, "channel", "sessions", previous, current),
        "conversions_by_page": compare(pages.rows, "page_path", "conversions", previous, current),
        "clicks_by_query": compare(queries.rows, "query", "clicks", previous, current),
        "position_by_query": compare(
            queries.rows, "query", "position", previous, current, weight_by="impressions"
        ),
        "session_anomalies": robust_z_scores(pages.rows, "page_path", "sessions"),
        "data_quality": {
            "pages_accepted": pages.accepted,
            "pages_rejected": pages.rejected,
            "queries_accepted": queries.accepted,
            "queries_rejected": queries.rejected,
            "acceptance_rate": round(min(pages.acceptance_rate, queries.acceptance_rate), 4),
        },
    }
