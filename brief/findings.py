"""Deterministic findings. The model never decides what is true.

Every number that can appear in the brief is computed here, given an id, and
attached to the evidence it came from. The narration step may only reference
these ids and may only print these numbers - see `brief/narrate.py`. That split
is the whole design: rules decide what happened, the model decides how to say
it, and the gate makes sure the second one cannot invent the first.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from brief.metrics import Anomaly, Change

# Thresholds live here, named, rather than inline in the rules - a reviewer needs
# to see what "significant" was set to without reading the logic.
MATERIAL_PCT = 0.15          # a period-over-period move worth writing about
MATERIAL_SESSIONS = 250      # ...but only if it is also big in absolute terms
ANOMALY_Z = 3.0              # robust z beyond which the last day is unusual
POSITION_DROP = 3.0          # average SERP positions lost before it is a finding
CONVERSION_PCT = 0.20
MIN_ACCEPTANCE = 0.98        # below this the brief leads with the data problem


@dataclass
class Finding:
    id: str
    kind: str
    severity: str            # "critical" | "notable" | "context"
    headline: str
    numbers: dict[str, float]
    evidence: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "kind": self.kind,
            "severity": self.severity,
            "headline": self.headline,
            "numbers": self.numbers,
            "evidence": self.evidence,
        }


def _pct(value: float) -> float:
    return round(value * 100, 1)


def _material(change: Change) -> bool:
    if change.pct_change is None:
        return change.current >= MATERIAL_SESSIONS
    return abs(change.pct_change) >= MATERIAL_PCT and abs(change.delta) >= MATERIAL_SESSIONS


def build(summary: dict) -> list[Finding]:
    findings: list[Finding] = []
    windows = summary["windows"]
    current_label = windows["current"].label()
    previous_label = windows["previous"].label()
    counter = 0

    def next_id(prefix: str) -> str:
        nonlocal counter
        counter += 1
        return f"{prefix}-{counter:02d}"

    quality = summary["data_quality"]
    if quality["acceptance_rate"] < MIN_ACCEPTANCE:
        findings.append(
            Finding(
                id=next_id("DQ"),
                kind="data_quality",
                severity="critical",
                headline=(
                    f"{_pct(1 - quality['acceptance_rate'])}% of exported rows were rejected; "
                    "every number below describes the rows that survived"
                ),
                numbers={
                    "acceptance_rate_pct": _pct(quality["acceptance_rate"]),
                    "pages_rejected": quality["pages_rejected"],
                    "queries_rejected": quality["queries_rejected"],
                },
                evidence=["ingest rejection log"],
            )
        )

    anomalies_by_key = {a.key: a for a in summary["session_anomalies"]}

    for change in summary["sessions_by_page"]:
        if not _material(change):
            continue
        direction = "fell" if change.delta < 0 else "rose"
        anomaly: Anomaly | None = anomalies_by_key.get(change.key)
        unusual = anomaly is not None and abs(anomaly.robust_z) >= ANOMALY_Z
        numbers = {
            "current_sessions": change.current,
            "previous_sessions": change.previous,
            "delta_sessions": change.delta,
            "pct_change": _pct(change.pct_change) if change.pct_change is not None else 0.0,
        }
        evidence = [f"ga4_pages.csv sessions, {current_label} vs {previous_label}"]
        if unusual and anomaly is not None:
            numbers["robust_z"] = round(anomaly.robust_z, 2)
            numbers["last_day_sessions"] = anomaly.value
            numbers["typical_same_weekday_sessions"] = anomaly.median
            evidence.append(f"same-weekday robust z-score on {anomaly.day.isoformat()}")
        findings.append(
            Finding(
                id=next_id("TR"),
                kind="traffic_shift",
                severity="critical" if (change.delta < 0 and unusual) else "notable",
                headline=(
                    f"{change.key} sessions {direction} "
                    f"{abs(numbers['pct_change'])}% period over period "
                    f"({int(change.previous):,} to {int(change.current):,})"
                ),
                numbers=numbers,
                evidence=evidence,
            )
        )

    for change in summary["position_by_query"]:
        # position is an average of daily averages; higher is worse
        if change.previous == 0 or change.delta < POSITION_DROP:
            continue
        findings.append(
            Finding(
                id=next_id("RK"),
                kind="ranking_loss",
                severity="critical",
                headline=(
                    f"query '{change.key}' lost {round(change.delta, 1)} average positions "
                    f"({round(change.previous, 1)} to {round(change.current, 1)})"
                ),
                numbers={
                    "previous_position": round(change.previous, 1),
                    "current_position": round(change.current, 1),
                    "positions_lost": round(change.delta, 1),
                },
                evidence=[f"gsc_queries.csv position, {current_label} vs {previous_label}"],
            )
        )

    for change in summary["conversions_by_page"]:
        if change.previous == 0 or abs(change.pct_change or 0) < CONVERSION_PCT:
            continue
        if abs(change.delta) < 5:
            continue
        findings.append(
            Finding(
                id=next_id("CV"),
                kind="conversion_shift",
                severity="notable",
                headline=(
                    f"{change.key} conversions moved {_pct(change.pct_change)}% "
                    f"({int(change.previous):,} to {int(change.current):,})"
                ),
                numbers={
                    "current_conversions": change.current,
                    "previous_conversions": change.previous,
                    "pct_change": _pct(change.pct_change),
                },
                evidence=[f"ga4_pages.csv conversions, {current_label} vs {previous_label}"],
            )
        )

    for change in summary["sessions_by_channel"]:
        if not _material(change):
            continue
        findings.append(
            Finding(
                id=next_id("CH"),
                kind="channel_shift",
                severity="context",
                headline=(
                    f"{change.key} sessions moved {_pct(change.pct_change or 0)}% "
                    f"({int(change.previous):,} to {int(change.current):,})"
                ),
                numbers={
                    "current_sessions": change.current,
                    "previous_sessions": change.previous,
                    "pct_change": _pct(change.pct_change or 0),
                },
                evidence=[f"ga4_pages.csv sessions by channel, {current_label} vs {previous_label}"],
            )
        )

    order = {"critical": 0, "notable": 1, "context": 2}
    return sorted(findings, key=lambda f: order[f.severity])


def allowed_numbers(findings: list[Finding]) -> set[str]:
    """Every number the narration is permitted to print, as it must be printed."""
    allowed: set[str] = set()
    for finding in findings:
        for value in finding.numbers.values():
            allowed.add(canonical(value))
    return allowed


def canonical(value: float) -> str:
    """One spelling per magnitude, so 45.7 and -45.7 and 45.70 compare equal."""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(abs(value))
