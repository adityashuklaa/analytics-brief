"""Write the brief out: markdown for a human, JSON for anything downstream.

Both carry the same provenance header - window, row counts, rejected rows, and
which narration path produced the prose. A brief that does not say what it was
computed from is a rumour.
"""
from __future__ import annotations

import json
from pathlib import Path

from brief.findings import Finding
from brief.narrate import Draft


def _header(summary: dict, draft: Draft) -> list[str]:
    windows = summary["windows"]
    quality = summary["data_quality"]
    return [
        "# Weekly analytics brief",
        "",
        f"**Period** {windows['current'].label()} "
        f"(compared with {windows['previous'].label()})",
        "",
        f"**Rows** {quality['pages_accepted']:,} page rows and "
        f"{quality['queries_accepted']:,} query rows accepted; "
        f"{quality['pages_rejected'] + quality['queries_rejected']} rejected.",
        "",
        f"**Narration** {draft.mode}"
        + (f", accepted on attempt {draft.attempts}" if draft.mode == "model" else
           " (deterministic template - no model was called)"),
        "",
    ]


def to_markdown(summary: dict, findings: list[Finding], draft: Draft) -> str:
    lines = _header(summary, draft)
    lines.append("## Summary")
    lines.append("")
    lines.append(draft.text)
    lines.append("")
    lines.append("## Findings")
    lines.append("")
    lines.append("| id | severity | finding | evidence |")
    lines.append("| --- | --- | --- | --- |")
    for finding in findings:
        evidence = "; ".join(finding.evidence)
        lines.append(
            f"| {finding.id} | {finding.severity} | {finding.headline} | {evidence} |"
        )
    lines.append("")
    lines.append(
        "Every number above is computed by `brief/findings.py`; the summary may "
        "only reuse those numbers, and `brief/narrate.py` rejects a draft that "
        "prints any other."
    )
    lines.append("")
    return "\n".join(lines)


def to_json(summary: dict, findings: list[Finding], draft: Draft) -> dict:
    windows = summary["windows"]
    return {
        "window": {
            "current": windows["current"].label(),
            "previous": windows["previous"].label(),
        },
        "data_quality": summary["data_quality"],
        "narration": {"mode": draft.mode, "attempts": draft.attempts, "text": draft.text},
        "findings": [f.as_dict() for f in findings],
    }


def write(out_dir: Path, summary: dict, findings: list[Finding], draft: Draft) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    md_path = out_dir / "brief.md"
    json_path = out_dir / "brief.json"
    md_path.write_text(to_markdown(summary, findings, draft), encoding="utf-8")
    json_path.write_text(
        json.dumps(to_json(summary, findings, draft), indent=2), encoding="utf-8"
    )
    return {"markdown": md_path, "json": json_path}
