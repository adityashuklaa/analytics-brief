"""Narration, and the gate that keeps it honest.

The model gets the findings and writes the prose. It is not asked to compute
anything, and it is not trusted not to: every number it prints must already
exist in the findings, and every paragraph must cite the finding ids it rests
on. A draft that fails either check is not repaired by hand and not silently
accepted - it goes back to the model as a tool-style error, and after three
attempts the run fails rather than shipping an ungrounded brief.

Without an API key, `brief.offline` renders the same findings deterministically.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass

from brief.findings import Finding, allowed_numbers, canonical

MODEL = "claude-opus-5"
MAX_ATTEMPTS = 3

# Numbers as a reader sees them: 1,234 / 45.7 / -12 / 3,629
NUMBER_RE = re.compile(r"-?\d[\d,]*(?:\.\d+)?")
CITATION_RE = re.compile(r"\[([A-Z]{2}-\d{2})\]")

SYSTEM = """You write a weekly web-analytics brief for a marketing lead who has \
five minutes and no appetite for hedging.

You are given findings that have already been computed from the data. Your job \
is to say what they mean and what to do, not to calculate anything.

Hard rules, checked mechanically after you answer:
1. Every number you write must appear in the findings you were given, spelled \
the same way. Do not round, re-scale, sum, average, or derive new numbers. If \
you want to say something a number would support and that number is not in the \
findings, say it qualitatively instead.
2. Every paragraph must cite the findings it rests on, as [TR-01] or [RK-03]. \
Cite only ids that exist in the input.
3. Do not invent causes. If two findings look related, say they coincide and \
name what would confirm it.
4. No preamble, no sign-off, no "in conclusion". Lead with what changed most.

Write 3 to 5 short paragraphs, plain prose, no headings, no bullet lists."""


class GroundingError(ValueError):
    """The draft printed a number or cited an id the findings do not contain."""


@dataclass
class Draft:
    text: str
    mode: str            # "model" or "offline"
    attempts: int = 1


def check(text: str, findings: list[Finding]) -> list[str]:
    """Return every grounding violation in `text`. Empty list means it passed."""
    violations: list[str] = []
    allowed = allowed_numbers(findings)
    known_ids = {f.id for f in findings}

    # Citations are checked separately; strip them first so the digits in
    # [TR-01] are not read as a number the findings failed to contain.
    prose = CITATION_RE.sub("[cite]", text)

    for raw in NUMBER_RE.findall(prose):
        cleaned = raw.replace(",", "")
        try:
            value = float(cleaned)
        except ValueError:
            continue
        if canonical(value) not in allowed:
            violations.append(
                f"the number {raw} does not appear in any finding; "
                "remove it or say it qualitatively"
            )

    cited = set(CITATION_RE.findall(text))
    for citation in sorted(cited - known_ids):
        violations.append(f"cited [{citation}], which is not a finding id")

    paragraphs = [p for p in text.split("\n\n") if p.strip()]
    for index, paragraph in enumerate(paragraphs, start=1):
        if not CITATION_RE.search(paragraph):
            violations.append(f"paragraph {index} cites no finding")

    return violations


def _prompt(findings: list[Finding]) -> str:
    lines = ["Findings:"]
    for finding in findings:
        numbers = ", ".join(f"{k}={v}" for k, v in finding.numbers.items())
        lines.append(f"[{finding.id}] ({finding.severity}) {finding.headline}")
        lines.append(f"    numbers: {numbers}")
        lines.append(f"    evidence: {'; '.join(finding.evidence)}")
    lines.append("")
    lines.append("Write the brief.")
    return "\n".join(lines)


def narrate(findings: list[Finding], api_key: str | None = None) -> Draft:
    """Model narration with the grounding gate. Raises if it cannot pass it."""
    import anthropic

    client = anthropic.Anthropic(api_key=api_key) if api_key else anthropic.Anthropic()
    messages: list[dict] = [{"role": "user", "content": _prompt(findings)}]

    for attempt in range(1, MAX_ATTEMPTS + 1):
        response = client.messages.create(
            model=MODEL,
            max_tokens=16000,
            system=SYSTEM,
            messages=messages,
        )
        text = "".join(block.text for block in response.content if block.type == "text").strip()
        violations = check(text, findings)
        if not violations:
            return Draft(text=text, mode="model", attempts=attempt)

        messages.append({"role": "assistant", "content": text})
        messages.append(
            {
                "role": "user",
                "content": (
                    "That draft failed the grounding check:\n"
                    + "\n".join(f"- {v}" for v in violations)
                    + "\nRewrite it. Every number must come from the findings verbatim."
                ),
            }
        )

    raise GroundingError(
        f"the model could not produce a grounded brief in {MAX_ATTEMPTS} attempts; "
        "refusing to write one that cites numbers the data does not support"
    )


def has_api_key() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY"))
