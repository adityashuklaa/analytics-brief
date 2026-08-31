"""One command: raw exports in, brief out.

    python -m brief.run --demo

Generates the synthetic exports if they are missing, runs ingest -> metrics ->
findings -> narration -> render, and prints where it wrote and how long it took.
The elapsed time is recorded for `brief.bench`, which is the only place a
time-saving number is allowed to come from.
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from brief.findings import build
from brief.ingest import load_pages, load_queries
from brief.metrics import summarise
from brief.narrate import Draft, GroundingError, has_api_key, narrate
from brief.offline import narrate_offline
from brief.render import write

DEFAULT_RAW = Path("data/raw")
DEFAULT_OUT = Path("out")
TIMING_FILE = DEFAULT_OUT / "last_run.json"


def ensure_data(raw_dir: Path) -> None:
    pages = raw_dir / "ga4_pages.csv"
    queries = raw_dir / "gsc_queries.csv"
    if pages.exists() and queries.exists():
        return
    from data.generate import generate

    generate(raw_dir)


def run(raw_dir: Path = DEFAULT_RAW, out_dir: Path = DEFAULT_OUT, force_offline: bool = False) -> dict:
    started = time.perf_counter()
    ensure_data(raw_dir)

    pages = load_pages(raw_dir / "ga4_pages.csv")
    queries = load_queries(raw_dir / "gsc_queries.csv")
    summary = summarise(pages, queries)
    findings = build(summary)

    draft: Draft
    if force_offline or not has_api_key():
        draft = narrate_offline(findings)
    else:
        draft = narrate(findings)

    written = write(out_dir, summary, findings, draft)
    elapsed = time.perf_counter() - started

    timing = {
        "seconds": round(elapsed, 3),
        "mode": draft.mode,
        "findings": len(findings),
        "rows": summary["data_quality"]["pages_accepted"]
        + summary["data_quality"]["queries_accepted"],
    }
    TIMING_FILE.parent.mkdir(parents=True, exist_ok=True)
    TIMING_FILE.write_text(json.dumps(timing, indent=2), encoding="utf-8")

    return {"paths": written, "timing": timing, "findings": findings, "draft": draft}


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the analytics brief.")
    parser.add_argument("--raw", default=str(DEFAULT_RAW), help="directory of raw exports")
    parser.add_argument("--out", default=str(DEFAULT_OUT), help="output directory")
    parser.add_argument("--offline", action="store_true",
                        help="use the deterministic renderer even if a key is set")
    parser.add_argument("--demo", action="store_true",
                        help="generate the synthetic exports first if they are missing")
    args = parser.parse_args()

    raw_dir = Path(args.raw)
    if args.demo:
        ensure_data(raw_dir)

    try:
        result = run(raw_dir, Path(args.out), force_offline=args.offline)
    except GroundingError as exc:
        print(f"refused to write a brief: {exc}")
        return 1

    timing = result["timing"]
    print(
        f"{timing['findings']} findings from {timing['rows']:,} rows "
        f"in {timing['seconds']}s ({timing['mode']} narration)"
    )
    for label, path in result["paths"].items():
        print(f"  {label}: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
