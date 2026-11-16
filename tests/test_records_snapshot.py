"""Tests of how a snapshot is made from a made-up workbook: what is kept, dropped and counted."""

from __future__ import annotations

from pathlib import Path

import pytest

from healthcenters.records import rules
from healthcenters.records.snapshot import SnapshotError, _filter_table, read_listing, read_table
from healthcenters.records.workbook import Workbook
from tests.records.builder import write_workbook

INFO = [
    ["BHCMISID", "GrantNumber", "HealthCenterName", "HealthCenterState", "ProjectDirector", "Odd"],
    ["000001", "H80AA00001", "Made Up Clinic", "RI", "Invented Person", "x"],
    ["000002", "H80AA00002", "Other Clinic", "TX", "Another Person", ""],
]
TABLE = [
    ["BHCMISID", "GrantNumber", "T_L1_Ca", "T_L1_Cb", "T_L1_Cc", "T_L2_Ca"],
    ["BHCMISID", "GrantNumber", "Row-Pat", "Row-Dollars", "Row-Specify", "Row-Pat2"],
    ["000001", "H80AA00001", "7", "1e+05", "typed words", "--"],
    ["000002", "H80AA00002", "40", "5", "more", "-"],
    ["---", "---", "---", "---", "---", "---"],
    ["", "", "Row-Pat", "Row-Dollars", "Row-Specify", "Row-Pat2"],
]
KINDS = {
    "T_L1_Ca": "patients",
    "T_L1_Cb": "dollars",
    "T_L1_Cc": "text",
    "T_L2_Ca": "patients",
}


def test_listing_drops_person_column_and_other_states(tmp_path: Path) -> None:
    path = write_workbook(tmp_path / "i.xlsx", {"HealthCenterInfo": INFO})
    with Workbook(path) as wb:
        listing = read_listing(
            wb,
            "HealthCenterInfo",
            rules.INFO_KEEP,
            lambda _i, state: state == "RI",
        )
    assert listing.kept_header == [
        "BHCMISID",
        "GrantNumber",
        "HealthCenterName",
        "HealthCenterState",
    ]
    assert [v for _n, v in listing.rows] == [["000001", "H80AA00001", "Made Up Clinic", "RI"]]
    assert listing.dropped["ProjectDirector"] == 1
    assert "Odd" in listing.unknown


def test_table_rows_marks_small_counts_and_free_text(tmp_path: Path) -> None:
    path = write_workbook(tmp_path / "t.xlsx", {"T": TABLE})
    with Workbook(path) as wb:
        table = read_table(wb, "T", {"000001"}, {"000001": "H80AA00001"})
    assert table.unnamed_rows == 1
    assert table.footer_rows == 1
    assert table.rows_in_file == 3
    assert table.small_mark_uiids == {"T_L2_Ca"}
    out = _filter_table(table, KINDS, {"000001", "000002"}, {"000001"})
    row = dict(zip(out.header, out.rows[0], strict=True))
    assert row["T_L1_Ca"] == rules.WITHHELD_BY_CLINX
    assert row["T_L1_Cb"] == "1e+05"
    assert row["T_L1_Cc"] == ""
    assert row["T_L2_Ca"] == "--"
    assert out.withheld_total == 1
    assert out.report["free_text_cells_dropped"] == {"T_L1_Cc": 1}
    assert "7" not in [c for r in out.rows for c in r]


def test_unnamed_row_holding_a_value_stops_the_read(tmp_path: Path) -> None:
    rows = [*TABLE[:4], ["---", "---", "---", "9", "---", "---"]]
    path = write_workbook(tmp_path / "u.xlsx", {"T": rows})
    with Workbook(path) as wb, pytest.raises(SnapshotError):
        read_table(wb, "T", {"000001"}, {"000001": "H80AA00001"})


def test_other_grant_number_stops_the_read(tmp_path: Path) -> None:
    rows = [*TABLE[:2], ["000001", "H80ZZ99999", "1", "1", "a", "1"]]
    path = write_workbook(tmp_path / "g.xlsx", {"T": rows})
    with Workbook(path) as wb, pytest.raises(SnapshotError):
        read_table(wb, "T", {"000001"}, {"000001": "H80AA00001"})
