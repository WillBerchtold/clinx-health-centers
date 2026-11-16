"""Tests of the count of health centers per state: snapshot, second read, and coverage file."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

import pytest

from healthcenters.records import rules
from healthcenters.records.build import (
    COVERAGE_HEADER,
    BuildError,
    YearData,
    coverage_document,
    coverage_rows,
)
from healthcenters.records.snapshot import SnapshotError, read_listing, state_count_rows
from healthcenters.records.verify import VerifyError, compare_state_counts
from healthcenters.records.workbook import Workbook
from tests.records.builder import write_workbook

INFO = [
    ["BHCMISID", "GrantNumber", "HealthCenterName", "HealthCenterState", "ProjectDirector"],
    ["000001", "H80AA00001", "Made Up Clinic", "RI", "Invented Person"],
    ["000002", "H80AA00002", "Other Clinic", "TX", "Another Person"],
    ["000003", "H80AA00003", "Third Clinic", "TX", "A Third Person"],
    ["000004", "H80AA00004", "Island Clinic", "GU", "A Fourth Person"],
]


def _year(
    year: int,
    states_kept: list[str],
    kept_states: list[str],
    counts: dict[str, int],
    verification: dict[str, Any] | None,
) -> YearData:
    """Make a year that holds only what the coverage file is built from."""
    return YearData(
        year=year,
        meta={"states_kept": states_kept},
        entries=[],
        centers=[{"HealthCenterState": s} for s in kept_states],
        sites=[],
        zips=[],
        columns=[],
        tables={},
        verification=verification,
        state_counts=counts,
    )


def _agreeing() -> dict[str, Any]:
    return {"state_counts": {"states_compared": 3}, "state_count_differences": []}


def test_every_row_is_counted_by_state_and_only_wanted_rows_are_kept(tmp_path: Path) -> None:
    path = write_workbook(tmp_path / "i.xlsx", {"HealthCenterInfo": INFO})
    with Workbook(path) as wb:
        listing = read_listing(
            wb, "HealthCenterInfo", rules.INFO_KEEP, lambda _i, state: state == "RI"
        )
    assert listing.state_counts == Counter({"TX": 2, "RI": 1, "GU": 1})
    assert state_count_rows(listing.state_counts) == [("GU", 1), ("RI", 1), ("TX", 2)]
    assert [v[0] for _n, v in listing.rows] == ["000001"]
    kept_text = " ".join(cell for _n, v in listing.rows for cell in v)
    assert "Other Clinic" not in kept_text and "Island Clinic" not in kept_text


def test_a_sheet_without_a_state_column_has_no_state_counts(tmp_path: Path) -> None:
    sites = [["BHCMISID", "GrantNumber", "SiteName"], ["000001", "H80AA00001", "Made Up Site"]]
    path = write_workbook(tmp_path / "s.xlsx", {"HealthCenterSiteInfo": sites})
    with Workbook(path) as wb:
        listing = read_listing(wb, "HealthCenterSiteInfo", rules.SITE_KEEP, lambda _i, _s: True)
    assert listing.state_counts == Counter()


@pytest.mark.parametrize("text", ["", "ri", "R", "RIX", "R1", " RI", "Rhode Island"])
def test_a_state_text_that_is_not_two_capital_letters_stops_the_read(text: str) -> None:
    with pytest.raises(SnapshotError):
        state_count_rows(Counter({"RI": 3, text: 1}))


def test_second_read_of_state_counts_agrees() -> None:
    grid = [INFO[0], *INFO[1:], ["", "", "", "", ""]]
    counts = [
        {"state": "GU", "health_centers": "1"},
        {"state": "RI", "health_centers": "1"},
        {"state": "TX", "health_centers": "2"},
    ]
    summary, differences = compare_state_counts(counts, grid)
    assert differences == []
    assert summary == {
        "states_compared": 3,
        "states_agreed": 3,
        "health_centers_counted_by_this_reader": 4,
        "health_centers_counted_by_libreoffice": 4,
    }


def test_second_read_of_state_counts_shows_each_difference() -> None:
    counts = [
        {"state": "RI", "health_centers": "1"},
        {"state": "TX", "health_centers": "3"},
        {"state": "VT", "health_centers": "1"},
    ]
    summary, differences = compare_state_counts(counts, INFO)
    assert summary["states_compared"] == 4 and summary["states_agreed"] == 1
    assert differences == [
        {"state": "GU", "this_reader": None, "libreoffice": 1},
        {"state": "TX", "this_reader": 3, "libreoffice": 2},
        {"state": "VT", "this_reader": 1, "libreoffice": None},
    ]


def test_second_read_needs_the_id_and_state_columns() -> None:
    with pytest.raises(VerifyError):
        compare_state_counts([], [["BHCMISID", "GrantNumber"], ["000001", "H80AA00001"]])
    with pytest.raises(VerifyError):
        compare_state_counts([], [])


def test_coverage_rows_say_which_states_are_covered() -> None:
    years = [
        _year(2024, ["RI"], ["RI"], {"TX": 2, "RI": 1, "GU": 1}, _agreeing()),
        _year(2025, ["RI"], ["RI", "RI"], {"RI": 2, "TX": 2}, None),
    ]
    rows = coverage_rows(years)
    assert rows == [
        [2024, "GU", 1, "no", "two_reads"],
        [2024, "RI", 1, "yes", "two_reads"],
        [2024, "TX", 2, "no", "two_reads"],
        [2025, "RI", 2, "yes", "one_read"],
        [2025, "TX", 2, "no", "one_read"],
    ]
    document = coverage_document(years, rows)
    assert document["years"] == [2024, 2025]
    assert document["latest_year"] == 2025
    assert document["covered_states"] == ["RI"]
    assert document["totals"] == {
        "2024": {
            "state_codes": 3,
            "state_codes_covered": 1,
            "health_centers": 4,
            "health_centers_in_covered_states": 1,
        },
        "2025": {
            "state_codes": 2,
            "state_codes_covered": 1,
            "health_centers": 4,
            "health_centers_in_covered_states": 2,
        },
    }
    listed = document["rows"]
    assert isinstance(listed, list)
    assert listed[0] == dict(zip(COVERAGE_HEADER, rows[0], strict=True))


def test_a_state_count_the_second_read_differs_on_says_one_read() -> None:
    verification = {
        "state_counts": {"states_compared": 2},
        "state_count_differences": [{"state": "TX", "this_reader": 2, "libreoffice": 3}],
    }
    rows = coverage_rows([_year(2025, ["RI"], ["RI"], {"RI": 1, "TX": 2}, verification)])
    assert rows == [[2025, "RI", 1, "yes", "two_reads"], [2025, "TX", 2, "no", "one_read"]]


def test_a_second_read_made_before_state_counts_says_one_read() -> None:
    rows = coverage_rows([_year(2025, ["RI"], ["RI"], {"RI": 1}, {"differences": []})])
    assert rows == [[2025, "RI", 1, "yes", "one_read"]]


def test_a_covered_state_whose_count_is_not_the_kept_centers_stops_the_build() -> None:
    with pytest.raises(BuildError):
        coverage_rows([_year(2025, ["RI"], ["RI"], {"RI": 2, "TX": 2}, None)])
    with pytest.raises(BuildError):
        coverage_rows([_year(2025, ["RI"], ["RI", "TX"], {"RI": 1, "TX": 1}, None)])
    with pytest.raises(BuildError):
        coverage_rows([_year(2025, ["RI", "VT"], ["RI", "VT"], {"RI": 1}, None)])


def test_a_covered_state_with_no_health_center_in_a_year_has_no_row() -> None:
    rows = coverage_rows([_year(2025, ["RI", "VT"], ["RI"], {"RI": 1, "TX": 2}, None)])
    assert [r[1] for r in rows] == ["RI", "TX"]
