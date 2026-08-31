"""Deterministic narration, for runs without an API key.

This is a renderer, not a writer: it says exactly what the findings say, in
fixed sentences. It exists so the pipeline is runnable and testable by anyone
who clones the repo, and so CI exercises the real path end to end. The output
is labelled `mode: offline` everywhere it appears, because a template is not a
model and the brief should not pretend otherwise.

It passes the same grounding gate the model output must pass - if it did not,
the gate would be measuring nothing.
"""
from __future__ import annotations

from brief.findings import Finding
from brief.narrate import Draft

OPENERS = {
    "traffic_shift": "Traffic moved",
    "ranking_loss": "A ranking slipped",
    "conversion_shift": "Conversions moved",
    "channel_shift": "Channel mix moved",
    "data_quality": "The export is incomplete",
}


def narrate_offline(findings: list[Finding]) -> Draft:
    if not findings:
        return Draft(
            text="Nothing crossed the reporting thresholds this period.",
            mode="offline",
        )

    paragraphs: list[str] = []

    critical = [f for f in findings if f.severity == "critical"]
    notable = [f for f in findings if f.severity == "notable"]
    context = [f for f in findings if f.severity == "context"]

    if critical:
        sentences = [f"{f.headline} [{f.id}]." for f in critical]
        paragraphs.append(
            "Needs attention first. " + " ".join(sentences)
        )
        if len(critical) > 1:
            ids = ", ".join(f"[{f.id}]" for f in critical)
            paragraphs.append(
                "These land in the same period and may share a cause; the findings "
                f"record the coincidence, not a link {ids}. Confirming it means "
                "checking whether the affected pages and queries are the same ones."
            )

    if notable:
        sentences = [f"{f.headline} [{f.id}]." for f in notable]
        paragraphs.append("Worth knowing. " + " ".join(sentences))

    if context:
        sentences = [f"{f.headline} [{f.id}]." for f in context]
        paragraphs.append("Background. " + " ".join(sentences))

    return Draft(text="\n\n".join(paragraphs), mode="offline")
