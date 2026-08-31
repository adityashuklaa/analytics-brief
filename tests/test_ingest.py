"""Ingest has one job: never let a bad row into a number nobody will re-check."""
from __future__ import annotations

import datetime as dt

import pytest

from brief.ingest import SchemaError, load_pages, load_queries

HEADER = "date,page_path,channel,sessions,engaged_sessions,conversions\n"
GOOD = "2026-08-30,/pricing,organic,120,70,4\n"


def write(tmp_path, name, text):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def test_accepts_a_clean_export(tmp_path):
    table = load_pages(write(tmp_path, "pages.csv", HEADER + GOOD))
    assert table.accepted == 1
    assert table.rejected == 0
    assert table.rows[0]["date"] == dt.date(2026, 8, 30)
    assert table.rows[0]["sessions"] == 120


def test_a_missing_column_is_a_file_level_failure(tmp_path):
    path = write(tmp_path, "pages.csv", "date,page_path,sessions\n2026-08-30,/,5\n")
    with pytest.raises(SchemaError, match="missing required columns"):
        load_pages(path)


@pytest.mark.parametrize(
    "row,reason",
    [
        ("2026-08-30,/pricing,organic,,70,4\n", "sessions is empty"),
        ("2026-08-30,/pricing,organic,abc,70,4\n", "not numeric"),
        ("2026-08-30,/pricing,organic,-5,70,4\n", "negative"),
        ("not-a-date,/pricing,organic,12,7,1\n", "unparseable date"),
    ],
)
def test_bad_rows_are_rejected_with_a_reason(tmp_path, row, reason):
    table = load_pages(write(tmp_path, "pages.csv", HEADER + GOOD + row))
    assert table.accepted == 1
    assert table.rejected == 1
    assert reason in table.rejections[0].reason
    assert table.rejections[0].line == 3


def test_a_re_exported_duplicate_is_dropped_once(tmp_path):
    table = load_pages(write(tmp_path, "pages.csv", HEADER + GOOD + GOOD))
    assert table.accepted == 1
    assert table.rejected == 1
    assert "duplicate" in table.rejections[0].reason


def test_acceptance_rate_reports_what_survived(tmp_path):
    text = HEADER + GOOD + "2026-08-30,/,organic,,1,0\n" + "2026-08-30,/x,organic,,1,0\n"
    table = load_pages(write(tmp_path, "pages.csv", text))
    assert table.acceptance_rate == pytest.approx(1 / 3)


def test_queries_load_with_float_positions(tmp_path):
    text = (
        "date,query,page_path,impressions,clicks,position\n"
        "2026-08-30,voip,/pricing,900,40,4.4\n"
    )
    table = load_queries(write(tmp_path, "q.csv", text))
    assert table.rows[0]["position"] == pytest.approx(4.4)
