"""A second, independent read of every kept cell, made with LibreOffice.

The first read is this program's own reader (``workbook.py``). The second converts the same
workbook to CSV with LibreOffice, a program written by other people for another purpose, and
compares its text with the snapshot cell by cell. A snapshot cell is compared when it holds
text; a cell the snapshot blanked (typed free text, a text in a number column) is not kept and
so is not compared. A cell ClinX withheld is checked the other way round: LibreOffice must show
a whole number from 1 to 15 there.

The count of health centers per state (``state_counts.csv``) is checked the same way: the rows
of LibreOffice's HealthCenterInfo file are counted by their state text, and every state must
have the same count in both reads.

LibreOffice is started once per workbook, with its output in a folder outside the repository.
The result is ``snapshots/uds/<year>/verification.json``: counts per sheet, every cell where
the two reads differ, with both texts, and the same for the state counts.
"""

from __future__ import annotations

import csv
import re
import subprocess
import sys
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from healthcenters.common import json_bytes, read_csv, write_if_changed
from healthcenters.records import rules
from healthcenters.records.snapshot import (
    STATE_COUNTS_FILE,
    SnapshotError,
    snapshot_dir,
    workbook_path,
)
from healthcenters.records.workbook import column_index, column_letters

SOFFICE = "/Applications/LibreOffice.app/Contents/MacOS/soffice"
FILTER = "csv:Text - txt - csv (StarCalc):44,34,76,1,,0,false,false,false,false,false,-1"
TIMEOUT_SECONDS = 900
LISTINGS = {
    "health_centers.csv": rules.INFO_SHEET,
    "sites.csv": rules.SITE_SHEET,
    "zips.csv": rules.ZIP_SHEET,
}


class VerifyError(RuntimeError):
    """The second read could not be made."""


@dataclass
class SheetCount:
    """Counts for one sheet."""

    compared: int = 0
    agreed: int = 0
    withheld_confirmed: int = 0
    withheld_not_confirmed: int = 0


def convert(workbook: Path, out_dir: Path) -> str:
    """Convert every sheet of a workbook to CSV with LibreOffice. Return its version line."""
    out_dir.mkdir(parents=True, exist_ok=True)
    profile = out_dir / "profile"
    version = subprocess.run(  # noqa: S603
        [SOFFICE, "--version"], capture_output=True, text=True, check=True, timeout=120
    ).stdout.strip()
    command = [
        SOFFICE,
        "--headless",
        "--norestore",
        f"-env:UserInstallation=file://{profile}",
        "--convert-to",
        FILTER,
        "--outdir",
        str(out_dir),
        str(workbook),
    ]
    try:
        subprocess.run(command, check=True, capture_output=True, timeout=TIMEOUT_SECONDS)  # noqa: S603
    except subprocess.TimeoutExpired as err:
        raise VerifyError("LibreOffice did not finish within the time allowed") from err
    except subprocess.CalledProcessError as err:
        raise VerifyError(f"LibreOffice stopped with code {err.returncode}") from err
    return version


def _read_grid(path: Path) -> list[list[str]]:
    csv.field_size_limit(sys.maxsize)
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.reader(handle))


def _grid_text(grid: list[list[str]], row: int, column: int) -> str:
    """Return the text at a 1-based row and 0-based column, empty where there is none."""
    if row - 1 >= len(grid):
        return ""
    cells = grid[row - 1]
    return cells[column] if column < len(cells) else ""


def _letters_by_name(columns: list[dict[str, str]], sheet: str) -> dict[str, int]:
    return {c["name"]: column_index(c["column"]) for c in columns if c["sheet"] == sheet}


def _is_small_whole_number(text: str) -> bool:
    value = rules.parse_number(text)
    return value is not None and rules.is_small_count(value)


def _compare(
    rows: Iterator[tuple[int, dict[str, str]]],
    grid: list[list[str]],
    positions: dict[str, int],
    sheet: str,
    differences: list[dict[str, object]],
) -> SheetCount:
    count = SheetCount()
    for sheet_row, values in rows:
        for name, text in values.items():
            if text == "" or name == "sheet_row":
                continue
            other = _grid_text(grid, sheet_row, positions[name])
            if text == rules.WITHHELD_BY_CLINX:
                if _is_small_whole_number(other):
                    count.withheld_confirmed += 1
                else:
                    count.withheld_not_confirmed += 1
                    differences.append(_difference(sheet, sheet_row, positions[name], text, other))
                continue
            count.compared += 1
            if other == text:
                count.agreed += 1
            else:
                differences.append(_difference(sheet, sheet_row, positions[name], text, other))
    return count


def _difference(sheet: str, row: int, column: int, mine: str, theirs: str) -> dict[str, object]:
    return {
        "sheet": sheet,
        "row": row,
        "column": column_letters(column),
        "this_reader": mine,
        "libreoffice": theirs,
    }


def compare_state_counts(
    counts: list[dict[str, str]], grid: list[list[str]]
) -> tuple[dict[str, int], list[dict[str, object]]]:
    """Count LibreOffice's HealthCenterInfo rows by state and compare with the snapshot's counts.

    A row counts when its health center ID is not empty. Return how many states were compared
    and agreed, and every state whose count differs, with both counts (``None`` where a read
    has no row for that state).
    """
    header = grid[0] if grid else []
    if "BHCMISID" not in header or "HealthCenterState" not in header:
        raise VerifyError("LibreOffice's HealthCenterInfo file has no ID or state column")
    id_index = header.index("BHCMISID")
    state_index = header.index("HealthCenterState")
    theirs: Counter[str] = Counter()
    for row in grid[1:]:
        if id_index < len(row) and row[id_index] != "":
            theirs[row[state_index] if state_index < len(row) else ""] += 1
    mine = {c["state"]: int(c["health_centers"]) for c in counts}
    states = sorted(set(mine) | set(theirs))
    differences: list[dict[str, object]] = [
        {"state": state, "this_reader": mine.get(state), "libreoffice": theirs.get(state)}
        for state in states
        if mine.get(state) != theirs.get(state)
    ]
    summary = {
        "states_compared": len(states),
        "states_agreed": len(states) - len(differences),
        "health_centers_counted_by_this_reader": sum(mine.values()),
        "health_centers_counted_by_libreoffice": sum(theirs.values()),
    }
    return summary, differences


def _snapshot_rows(path: Path) -> Iterator[tuple[int, dict[str, str]]]:
    for values in read_csv(path):
        yield int(values["sheet_row"]), values


def compare_year(root: Path, year: int, csv_dir: Path, version: str) -> dict[str, object]:
    """Compare a year's snapshot with LibreOffice's CSV files and return the result."""
    here = snapshot_dir(root, year)
    stem = f"H80-{year}"
    columns = read_csv(here / "columns.csv")
    sheets: dict[str, SheetCount] = {}
    differences: list[dict[str, object]] = []

    def grid_for(sheet: str) -> list[list[str]]:
        path = csv_dir / f"{stem}-{sheet}.csv"
        if not path.exists():
            raise VerifyError(f"LibreOffice wrote no file for sheet {sheet}")
        return _read_grid(path)

    for file, sheet in LISTINGS.items():
        positions = _letters_by_name(columns, sheet)
        sheets[sheet] = _compare(
            _snapshot_rows(here / file), grid_for(sheet), positions, sheet, differences
        )
    state_summary, state_differences = compare_state_counts(
        read_csv(here / STATE_COUNTS_FILE), grid_for(rules.INFO_SHEET)
    )
    for sheet in rules.TABLE_SHEETS:
        positions = _letters_by_name(columns, sheet)
        sheets[sheet] = _compare(
            _snapshot_rows(here / "tables" / f"{sheet}.csv"),
            grid_for(sheet),
            positions,
            sheet,
            differences,
        )
    sheets[rules.DICTIONARY_SHEET] = _compare_dictionary(
        read_csv(here / "dictionary.csv"), grid_for(rules.DICTIONARY_SHEET), differences
    )
    return {
        "tool": version,
        "method": (
            "Each sheet was converted to CSV by LibreOffice and every text cell of the snapshot "
            "was compared with the same row and column of its CSV. A cell ClinX withheld must "
            "show a whole number from 1 to 15 in LibreOffice's text. The health centers of each "
            "state were counted in LibreOffice's HealthCenterInfo file and compared with the "
            "snapshot's count for that state."
        ),
        "sheets": {
            name: {
                "cells_compared": c.compared,
                "cells_agreed": c.agreed,
                "withheld_by_clinx_confirmed": c.withheld_confirmed,
                "withheld_by_clinx_not_confirmed": c.withheld_not_confirmed,
            }
            for name, c in sorted(sheets.items())
        },
        "differences": differences,
        "state_counts": state_summary,
        "state_count_differences": state_differences,
    }


def _compare_dictionary(
    entries: list[dict[str, str]], grid: list[list[str]], differences: list[dict[str, object]]
) -> SheetCount:
    count = SheetCount()
    header = [rules.DICTIONARY_ALIASES.get(h, h) for h in grid[0]]
    if tuple(header) != rules.DICTIONARY_COLUMNS:
        raise VerifyError("the dictionary sheet has its columns in another order")
    names = ("uiid", "table_name", "row_number", "row_title", "column_number", "column_title")
    nonblank = [row for row in grid[1:] if row and row[0] != ""]
    if len(nonblank) != len(entries):
        raise VerifyError("the dictionary has another number of rows in LibreOffice's read")
    for entry, row in zip(entries, nonblank, strict=True):
        for i, name in enumerate(names):
            if entry[name] == "":
                continue
            count.compared += 1
            other = row[i] if i < len(row) else ""
            if other == entry[name]:
                count.agreed += 1
            else:
                differences.append(_difference(rules.DICTIONARY_SHEET, 0, i, entry[name], other))
    return count


def verify_year(root: Path, year: int, work_dir: Path) -> dict[str, object]:
    """Convert a year's workbook in ``work_dir``, compare, and write ``verification.json``."""
    if work_dir.resolve().is_relative_to(root.resolve()):
        raise VerifyError("the conversion folder must be outside the repository")
    pattern = re.compile(r"^H80-\d{4}\.xlsx$")
    file = f"H80-{year}.xlsx"
    if not pattern.match(file):
        raise SnapshotError(f"unexpected file name {file}")
    workbook = workbook_path(root, file)
    out_dir = work_dir / str(year)
    version = convert(workbook, out_dir)
    result = compare_year(root, year, out_dir, version)
    write_if_changed(snapshot_dir(root, year) / "verification.json", json_bytes(result))
    return result
