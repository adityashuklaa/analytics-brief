"""Load the raw exports and refuse the rows that cannot be trusted.

Analytics exports arrive dirty: a sampled day, a row with a null metric, a date
outside the requested window, a duplicated export appended twice. The pipeline
drops those rows - but it counts and reports every one of them, because a brief
computed on 91% of the data while claiming to describe all of it is worse than
no brief.
"""
from __future__ import annotations

import csv
import datetime as dt
from dataclasses import dataclass, field
from pathlib import Path

PAGE_COLUMNS = ["date", "page_path", "channel", "sessions", "engaged_sessions", "conversions"]
QUERY_COLUMNS = ["date", "query", "page_path", "impressions", "clicks", "position"]


class SchemaError(ValueError):
    """The file is not the export it claims to be. Not recoverable per-row."""


@dataclass
class Rejection:
    line: int
    reason: str


@dataclass
class Table:
    rows: list[dict]
    rejections: list[Rejection] = field(default_factory=list)
    source: str = ""

    @property
    def accepted(self) -> int:
        return len(self.rows)

    @property
    def rejected(self) -> int:
        return len(self.rejections)

    @property
    def acceptance_rate(self) -> float:
        total = self.accepted + self.rejected
        return 1.0 if total == 0 else self.accepted / total


def _parse_date(value: str) -> dt.date:
    return dt.date.fromisoformat(value.strip())


def _load(path: Path, columns: list[str], numeric: dict[str, type]) -> Table:
    with path.open(newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        header = reader.fieldnames or []
        missing = [c for c in columns if c not in header]
        if missing:
            raise SchemaError(f"{path.name} is missing required columns: {', '.join(missing)}")

        rows: list[dict] = []
        rejections: list[Rejection] = []
        seen: set[tuple] = set()

        for line, raw in enumerate(reader, start=2):
            try:
                row: dict = {"date": _parse_date(raw["date"])}
            except (ValueError, AttributeError, TypeError):
                rejections.append(Rejection(line, f"unparseable date {raw.get('date')!r}"))
                continue

            bad = None
            for column, caster in numeric.items():
                value = (raw.get(column) or "").strip()
                if value == "":
                    bad = f"{column} is empty"
                    break
                try:
                    number = caster(value)
                except ValueError:
                    bad = f"{column} is not numeric: {value!r}"
                    break
                if number < 0:
                    bad = f"{column} is negative: {number}"
                    break
                row[column] = number
            if bad:
                rejections.append(Rejection(line, bad))
                continue

            for column in columns:
                if column not in row:
                    row[column] = (raw.get(column) or "").strip()

            key = tuple(row[c] for c in columns if c not in numeric)
            if key in seen:
                rejections.append(Rejection(line, "duplicate of an earlier row"))
                continue
            seen.add(key)
            rows.append(row)

    return Table(rows=rows, rejections=rejections, source=path.name)


def load_pages(path: Path) -> Table:
    return _load(path, PAGE_COLUMNS, {"sessions": int, "engaged_sessions": int, "conversions": int})


def load_queries(path: Path) -> Table:
    return _load(path, QUERY_COLUMNS, {"impressions": int, "clicks": int, "position": float})
