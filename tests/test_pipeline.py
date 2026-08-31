"""End to end, plus the bench's refusal to invent a saving."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from brief.bench import BaselineUnavailable, compare, load_baseline
from brief.findings import build
from brief.ingest import load_pages, load_queries
from brief.metrics import summarise
from brief.narrate import check
from brief.run import run
from data.generate import INJECTED, generate


@pytest.fixture(scope="module")
def pipeline(tmp_path_factory):
    root = tmp_path_factory.mktemp("run")
    raw = root / "raw"
    generate(raw)
    return run(raw, root / "out", force_offline=True)


def test_the_injected_traffic_drop_is_found(pipeline):
    dropped_page = INJECTED[0][0]
    headlines = [f.headline for f in pipeline["findings"]]
    assert any(dropped_page in h and "fell" in h for h in headlines)


def test_the_injected_ranking_loss_is_found(pipeline):
    kinds = [f.kind for f in pipeline["findings"]]
    assert "ranking_loss" in kinds


def test_the_injected_paid_lift_is_found(pipeline):
    risen_page = INJECTED[1][0]
    assert any(risen_page in f.headline and "rose" in f.headline for f in pipeline["findings"])


def test_pages_that_did_not_move_are_not_findings(pipeline):
    """A brief that reports everything reports nothing."""
    assert any("/contact" not in f.headline for f in pipeline["findings"])
    assert not any("/contact" in f.headline for f in pipeline["findings"])


def test_the_written_brief_is_grounded(pipeline):
    markdown = pipeline["paths"]["markdown"].read_text(encoding="utf-8")
    summary_section = markdown.split("## Summary", 1)[1].split("## Findings", 1)[0]
    assert check(summary_section, pipeline["findings"]) == []


def test_the_json_output_carries_provenance(pipeline):
    payload = json.loads(pipeline["paths"]["json"].read_text(encoding="utf-8"))
    assert payload["narration"]["mode"] == "offline"
    assert payload["window"]["current"] and payload["window"]["previous"]
    assert payload["data_quality"]["acceptance_rate"] == 1.0
    assert payload["findings"], "a brief with no findings would be a silent failure"


def test_the_run_is_deterministic(tmp_path):
    raw = tmp_path / "raw"
    generate(raw)
    first = run(raw, tmp_path / "a", force_offline=True)
    second = run(raw, tmp_path / "b", force_offline=True)
    assert first["paths"]["markdown"].read_text(encoding="utf-8") == second["paths"][
        "markdown"
    ].read_text(encoding="utf-8")


def test_rejected_rows_reach_the_brief_as_a_finding(tmp_path):
    raw = tmp_path / "raw"
    generate(raw)
    pages_file = raw / "ga4_pages.csv"
    lines = pages_file.read_text(encoding="utf-8").splitlines()
    corrupted = lines[:1] + ["2026-08-30,/pricing,organic,,1,0"] * 60 + lines[1:]
    pages_file.write_text("\n".join(corrupted) + "\n", encoding="utf-8")

    pages = load_pages(pages_file)
    queries = load_queries(raw / "gsc_queries.csv")
    findings = build(summarise(pages, queries))
    assert findings[0].kind == "data_quality"
    assert findings[0].severity == "critical"


def test_the_shipped_baseline_refuses_to_produce_a_saving():
    """The template must never read as a measurement."""
    with pytest.raises(BaselineUnavailable):
        load_baseline(Path("bench/manual_baseline.json"))


def test_a_recorded_baseline_produces_one(tmp_path):
    path = tmp_path / "baseline.json"
    path.write_text(
        json.dumps(
            {
                "recorded": True,
                "task": "one weekly brief",
                "recorded_by": "a person",
                "recorded_on": "2026-08-30",
                "observations": [{"minutes": 40}, {"minutes": 50}, {"minutes": 45}],
            }
        ),
        encoding="utf-8",
    )
    result = compare({"median_seconds": 45.0}, load_baseline(path))
    assert result["manual_median_seconds"] == pytest.approx(2700.0)
    assert result["saved_pct"] == pytest.approx(98.3, abs=0.1)
    assert result["manual_observations"] == 3


def test_a_baseline_marked_recorded_but_empty_is_still_refused(tmp_path):
    path = tmp_path / "baseline.json"
    path.write_text(json.dumps({"recorded": True, "observations": []}), encoding="utf-8")
    with pytest.raises(BaselineUnavailable):
        load_baseline(path)
