"""Synthetic analytics exports.

Two files, shaped like the exports an analyst actually receives: a GA4 page
report and a Search Console query report. Everything is generated from a fixed
seed, so the anomalies the pipeline is supposed to find are known in advance and
a test can assert on them.

Real traffic data is not public and mine is not mine to publish, so the demo
runs on this. The schemas match the real exports column for column.

Usage: python -m data.generate --out data/raw
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import random
from pathlib import Path

SEED = 20260831
DAYS = 56  # eight weeks: four to establish a baseline, four to compare

PAGES = [
    # path, baseline sessions/day, channel mix
    ("/", 1400, {"organic": 0.42, "direct": 0.31, "paid": 0.18, "referral": 0.09}),
    ("/pricing", 620, {"organic": 0.51, "direct": 0.22, "paid": 0.20, "referral": 0.07}),
    ("/features/call-routing", 380, {"organic": 0.72, "direct": 0.11, "paid": 0.10, "referral": 0.07}),
    ("/blog/voip-vs-landline", 540, {"organic": 0.88, "direct": 0.05, "paid": 0.02, "referral": 0.05}),
    ("/blog/porting-a-number", 210, {"organic": 0.83, "direct": 0.07, "paid": 0.03, "referral": 0.07}),
    ("/contact", 160, {"organic": 0.29, "direct": 0.55, "paid": 0.09, "referral": 0.07}),
    ("/integrations", 240, {"organic": 0.61, "direct": 0.18, "paid": 0.14, "referral": 0.07}),
]

QUERIES = [
    ("voip phone system", "/pricing", 2400, 8.2),
    ("cloud phone for small business", "/", 1750, 11.4),
    ("call routing software", "/features/call-routing", 980, 6.1),
    ("voip vs landline", "/blog/voip-vs-landline", 3100, 4.4),
    ("how to port a phone number", "/blog/porting-a-number", 1400, 9.8),
    ("business phone integrations", "/integrations", 610, 14.2),
    ("dialphone pricing", "/pricing", 320, 1.6),
]

# Injected, so the tests know exactly what the pipeline must surface.
# (page, first day of the drop, magnitude as a multiplier, cause label)
INJECTED = [
    ("/blog/voip-vs-landline", 41, 0.55, "organic collapse after a ranking loss"),
    ("/pricing", 47, 1.38, "paid campaign launch"),
]


def _dates(end: dt.date) -> list[dt.date]:
    return [end - dt.timedelta(days=DAYS - 1 - i) for i in range(DAYS)]


def generate(out_dir: Path, end_date: dt.date | None = None) -> dict[str, Path]:
    rng = random.Random(SEED)
    end_date = end_date or dt.date(2026, 8, 30)
    out_dir.mkdir(parents=True, exist_ok=True)
    dates = _dates(end_date)

    pages_path = out_dir / "ga4_pages.csv"
    with pages_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["date", "page_path", "channel", "sessions", "engaged_sessions", "conversions"])
        for day_index, day in enumerate(dates):
            # weekends run quieter; the pipeline must not call that an anomaly
            weekday_factor = 0.68 if day.weekday() >= 5 else 1.0
            for path, base, mix in PAGES:
                factor = weekday_factor
                for inj_path, start_day, magnitude, _ in INJECTED:
                    if path == inj_path and day_index >= start_day:
                        factor *= magnitude
                for channel, share in mix.items():
                    mean = base * share * factor
                    sessions = max(0, int(rng.gauss(mean, mean * 0.09)))
                    engaged = int(sessions * rng.uniform(0.44, 0.63))
                    conversions = int(engaged * rng.uniform(0.012, 0.048))
                    w.writerow([day.isoformat(), path, channel, sessions, engaged, conversions])

    queries_path = out_dir / "gsc_queries.csv"
    with queries_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["date", "query", "page_path", "impressions", "clicks", "position"])
        for day_index, day in enumerate(dates):
            for query, path, impressions_base, position_base in QUERIES:
                position = position_base
                factor = 1.0
                for inj_path, start_day, magnitude, _ in INJECTED:
                    if path == inj_path and day_index >= start_day and magnitude < 1:
                        # a ranking loss is a position move, not just fewer clicks
                        position = position_base + 9.5
                        factor = magnitude
                impressions = max(0, int(rng.gauss(impressions_base * factor, impressions_base * 0.08)))
                ctr = max(0.004, 0.31 * (1 / max(position, 1.0)) ** 0.62)
                clicks = int(impressions * ctr * rng.uniform(0.85, 1.15))
                w.writerow(
                    [day.isoformat(), query, path, impressions, clicks, round(rng.gauss(position, 0.4), 1)]
                )

    return {"pages": pages_path, "queries": queries_path}


def main() -> None:
    ap = argparse.ArgumentParser(description="Generate synthetic analytics exports.")
    ap.add_argument("--out", default="data/raw", help="output directory")
    args = ap.parse_args()
    written = generate(Path(args.out))
    for name, path in written.items():
        print(f"{name}: {path} ({sum(1 for _ in path.open(encoding='utf-8')) - 1} rows)")


if __name__ == "__main__":
    main()
