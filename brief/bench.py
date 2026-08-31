"""Measure the automated run, and compare it only against a recorded baseline.

The claim "cuts analysis time by ~40%" is worth nothing if nobody can reproduce
it, so this tool will not produce one out of thin air:

* the automated side is measured here, now, on this machine, over N runs;
* the manual side must come from `bench/manual_baseline.json`, filled in by a
  person who actually timed themselves doing the steps in
  `bench/manual_protocol.md`;
* if that file still says `recorded: false`, the saving is not printed at all.

That is the whole design. A number with no provenance is not a smaller number,
it is a different kind of thing.

    python -m brief.bench            # measure and report
    python -m brief.bench --runs 10
"""
from __future__ import annotations

import argparse
import json
import statistics
import time
from pathlib import Path

from brief.run import DEFAULT_OUT, DEFAULT_RAW, run

BASELINE_FILE = Path("bench/manual_baseline.json")


class BaselineUnavailable(RuntimeError):
    """No recorded manual baseline, so no saving can be computed."""


def measure(runs: int = 5, raw_dir: Path = DEFAULT_RAW, out_dir: Path = DEFAULT_OUT) -> dict:
    """Time the whole pipeline, offline narration, so the number is model-free."""
    timings: list[float] = []
    for _ in range(runs):
        started = time.perf_counter()
        run(raw_dir, out_dir, force_offline=True)
        timings.append(time.perf_counter() - started)
    return {
        "runs": runs,
        "median_seconds": round(statistics.median(timings), 3),
        "min_seconds": round(min(timings), 3),
        "max_seconds": round(max(timings), 3),
        "narration": "offline",
    }


def load_baseline(path: Path = BASELINE_FILE) -> dict:
    if not path.exists():
        raise BaselineUnavailable(f"{path} does not exist")
    baseline = json.loads(path.read_text(encoding="utf-8"))
    if not baseline.get("recorded"):
        raise BaselineUnavailable(
            f"{path} is still the template - nobody has timed the manual "
            "process yet, so there is no saving to report"
        )
    observations = baseline.get("observations") or []
    if not observations:
        raise BaselineUnavailable(f"{path} is marked recorded but has no observations")
    return baseline


def compare(automated: dict, baseline: dict) -> dict:
    minutes = [float(o["minutes"]) for o in baseline["observations"]]
    manual_seconds = statistics.median(minutes) * 60
    automated_seconds = automated["median_seconds"]
    return {
        "manual_median_seconds": round(manual_seconds, 1),
        "automated_median_seconds": automated_seconds,
        "saved_seconds": round(manual_seconds - automated_seconds, 1),
        "saved_pct": round((manual_seconds - automated_seconds) / manual_seconds * 100, 1),
        "manual_observations": len(minutes),
        "recorded_by": baseline.get("recorded_by", "unstated"),
        "recorded_on": baseline.get("recorded_on", "unstated"),
        "task": baseline.get("task", "unstated"),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Benchmark the pipeline.")
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--baseline", default=str(BASELINE_FILE))
    args = parser.parse_args()

    automated = measure(args.runs)
    print(
        f"automated: {automated['median_seconds']}s median of {automated['runs']} runs "
        f"({automated['min_seconds']}-{automated['max_seconds']}s), offline narration"
    )

    try:
        baseline = load_baseline(Path(args.baseline))
    except BaselineUnavailable as exc:
        print(f"no time saving reported: {exc}")
        print(
            "To produce one: do the steps in bench/manual_protocol.md by hand, "
            "time yourself, and record each run in bench/manual_baseline.json."
        )
        return 0

    result = compare(automated, baseline)
    print(
        f"manual:    {result['manual_median_seconds']}s median of "
        f"{result['manual_observations']} timed runs, recorded by "
        f"{result['recorded_by']} on {result['recorded_on']}"
    )
    print(
        f"saving:    {result['saved_seconds']}s ({result['saved_pct']}%) per brief, "
        f"on the task: {result['task']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
