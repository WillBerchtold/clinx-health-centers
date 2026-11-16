"""Tests of the standard-library workbook reader, on workbooks made up for the tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from healthcenters.records.workbook import Workbook, WorkbookError, column_index, column_letters
from tests.records.builder import Inline, Num, write_workbook


def test_column_letters_round_trip() -> None:
    for index in (0, 1, 25, 26, 27, 701, 702, 16383):
        assert column_index(column_letters(index)) == index
    assert column_letters(0) == "A"
    assert column_letters(26) == "AA"


def test_cell_kinds_and_exact_text(tmp_path: Path) -> None:
    path = write_workbook(
        tmp_path / "a.xlsx",
        {"One": [["1e+05", Inline("in line"), Num("0.1"), Num("1E5")], ["x", None, "y"]]},
    )
    with Workbook(path) as wb:
        rows = dict(wb.rows("One"))
    assert [(c.text, c.kind) for c in rows[1] if c] == [
        ("1e+05", "shared"),
        ("in line", "inline"),
        ("0.1", "number"),
        ("1E5", "number"),
    ]
    assert rows[2][1] is None
    assert rows[2][2] is not None and rows[2][2].text == "y"


def test_blank_cell_and_empty_string_differ(tmp_path: Path) -> None:
    path = write_workbook(tmp_path / "b.xlsx", {"S": [["", None, "z"]]})
    with Workbook(path) as wb:
        (_, row), *_ = list(wb.rows("S"))
    assert row[0] is not None and row[0].text == ""
    assert row[1] is None


def test_unknown_sheet_and_not_a_zip(tmp_path: Path) -> None:
    path = write_workbook(tmp_path / "c.xlsx", {"S": [["a"]]})
    with Workbook(path) as wb:
        assert wb.sheet_names == ["S"]
        with pytest.raises(KeyError):
            list(wb.rows("Nope"))
    bad = tmp_path / "bad.xlsx"
    bad.write_text("not a zip")
    with pytest.raises(WorkbookError):
        Workbook(bad)
