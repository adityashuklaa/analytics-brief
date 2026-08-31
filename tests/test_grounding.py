"""The gate. If this suite is weak, nothing else in the repo means anything."""
from __future__ import annotations

from brief.findings import Finding, allowed_numbers
from brief.narrate import check
from brief.offline import narrate_offline

FINDINGS = [
    Finding(
        id="TR-01",
        kind="traffic_shift",
        severity="critical",
        headline="/blog/x sessions fell 45.7% period over period (6,688 to 3,629)",
        numbers={
            "current_sessions": 3629,
            "previous_sessions": 6688,
            "delta_sessions": -3059,
            "pct_change": -45.7,
        },
        evidence=["ga4_pages.csv sessions"],
    ),
    Finding(
        id="RK-02",
        kind="ranking_loss",
        severity="critical",
        headline="query 'x' lost 9.2 average positions (4.8 to 14.0)",
        numbers={"previous_position": 4.8, "current_position": 14.0, "positions_lost": 9.2},
        evidence=["gsc_queries.csv position"],
    ),
]


def test_a_grounded_draft_passes():
    text = (
        "Sessions on the blog fell 45.7% period over period, from 6,688 to 3,629 "
        "[TR-01].\n\nThe query lost 9.2 average positions over the same window "
        "[RK-02]."
    )
    assert check(text, FINDINGS) == []


def test_an_invented_number_is_caught():
    text = "Sessions fell 45.7% and revenue fell 12,400 pounds with it [TR-01]."
    violations = check(text, FINDINGS)
    assert any("12,400" in v for v in violations)


def test_a_derived_number_is_caught_even_though_it_is_arithmetically_right():
    """3629 + 6688 is true and still not a finding. The model may not compute."""
    text = "The two periods together came to 10,317 sessions [TR-01]."
    assert any("10,317" in v for v in violations_of(text))


def test_a_rounded_number_is_caught():
    text = "Sessions fell 46% period over period [TR-01]."
    assert any("46" in v for v in violations_of(text))


def test_a_citation_to_a_finding_that_does_not_exist_is_caught():
    text = "Sessions fell 45.7% [TR-01].\n\nSomething else happened too [ZZ-99]."
    assert any("ZZ-99" in v for v in violations_of(text))


def test_an_uncited_paragraph_is_caught():
    text = "Sessions fell 45.7% [TR-01].\n\nWe should probably look into it."
    assert any("paragraph 2 cites no finding" in v for v in violations_of(text))


def test_the_finding_id_digits_are_not_read_as_numbers():
    text = "Sessions fell 45.7% period over period [TR-01]."
    assert check(text, FINDINGS) == []


def test_sign_and_thousands_separators_do_not_smuggle_a_number_through():
    allowed = allowed_numbers(FINDINGS)
    assert "45.7" in allowed and "3629" in allowed
    assert check("Sessions fell 45.7%, down 3,629 [TR-01].", FINDINGS) == []


def test_the_offline_narration_passes_its_own_gate():
    """Otherwise CI would be exercising a gate nothing ever runs through."""
    draft = narrate_offline(FINDINGS)
    assert draft.mode == "offline"
    assert check(draft.text, FINDINGS) == []


def test_empty_findings_produce_a_brief_that_says_so():
    draft = narrate_offline([])
    assert "Nothing crossed" in draft.text


def violations_of(text: str) -> list[str]:
    return check(text, FINDINGS)
