"""Tests of the coverage file as it is kept in ``data/records/``, against HRSA's 2025 counts."""

from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any

from healthcenters.records.build import COVERAGE_HEADER

ROOT = Path(__file__).resolve().parents[1]
RECORDS = ROOT / "data" / "records"


def _committed() -> tuple[dict[str, Any], list[dict[str, str]]]:
    document = json.loads((RECORDS / "coverage.json").read_text(encoding="utf-8"))
    with (RECORDS / "coverage.csv").open(newline="", encoding="utf-8") as handle:
        return document, list(csv.DictReader(handle))


def test_committed_coverage_of_2025_has_the_counts_of_hrsas_workbook() -> None:
    document, _table = _committed()
    rows = {r["state"]: r for r in document["rows"] if r["year"] == 2025}
    assert len(rows) == 59
    assert sum(r["health_centers"] for r in rows.values()) == 1356
    assert document["totals"]["2025"]["state_codes"] == 59
    assert document["totals"]["2025"]["health_centers"] == 1356
    expected = {
        "CT": 16,
        "DC": 8,
        "DE": 3,
        "MA": 37,
        "MD": 16,
        "ME": 18,
        "NH": 9,
        "NJ": 23,
        "NY": 64,
        "PA": 40,
        "RI": 8,
        "VT": 11,
    }
    for state, count in expected.items():
        assert rows[state]["health_centers"] == count
        assert rows[state]["covered"] == "yes"
        assert state in document["covered_states"]
    assert len(document["covered_states"]) == 59
    assert document["totals"]["2025"]["state_codes_covered"] == 59
    assert document["totals"]["2025"]["health_centers_in_covered_states"] == 1356
    assert {r["verification"] for r in document["rows"]} == {"two_reads"}


def test_committed_coverage_files_are_twins_in_the_order_of_year_and_code() -> None:
    document, table = _committed()
    assert [list(r) for r in table[:1]] == [list(COVERAGE_HEADER)]
    as_text = [{k: str(v) for k, v in r.items()} for r in document["rows"]]
    assert as_text == table
    keys = [(r["year"], r["state"]) for r in document["rows"]]
    assert keys == sorted(keys)
    assert len(set(keys)) == len(keys)
    assert all(set(r) == set(COVERAGE_HEADER) for r in document["rows"])


def test_committed_coverage_agrees_with_the_kept_health_centers() -> None:
    document, _table = _committed()
    with (RECORDS / "health-centers.csv").open(newline="", encoding="utf-8") as handle:
        kept = Counter((int(r["year"]), r["state"]) for r in csv.DictReader(handle))
    covered = {
        (r["year"], r["state"]): r["health_centers"]
        for r in document["rows"]
        if r["covered"] == "yes"
    }
    assert covered == dict(kept)


def test_index_lists_the_coverage_files_with_their_sizes() -> None:
    index = json.loads((RECORDS / "index.json").read_text(encoding="utf-8"))
    for name in ("coverage.csv", "coverage.json"):
        assert index["files"][name] == (RECORDS / name).stat().st_size
