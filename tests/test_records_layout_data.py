"""Tests of ``data/records/`` and ``snapshots/`` as they are kept: sizes, layout and coverage."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from healthcenters.common import MAX_FILE_BYTES
from healthcenters.records import rules
from healthcenters.records.build import VALUES_HEADER, ZIPS_HEADER

ROOT = Path(__file__).resolve().parents[1]
RECORDS = ROOT / "data" / "records"
ZIP_COUNTS = [name for name in ZIPS_HEADER if name.endswith("_as_published")]


def _rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _split_files(folder: str) -> set[tuple[str, str]]:
    return {(p.parent.name, p.stem) for p in (RECORDS / folder).glob("*/*.csv")}


def test_no_kept_file_is_larger_than_the_limit() -> None:
    for base in (ROOT / "data", ROOT / "snapshots"):
        for path in base.rglob("*"):
            if path.is_file():
                assert path.stat().st_size <= MAX_FILE_BYTES, path


def test_every_code_on_the_list_of_states_is_covered_in_every_year() -> None:
    listed = {r["state"] for r in _rows(ROOT / "reference" / "records" / "states.csv")}
    coverage = _rows(RECORDS / "coverage.csv")
    assert len(listed) == 59
    assert {r["covered"] for r in coverage} == {"yes"}
    for year in ("2021", "2022", "2023", "2024", "2025"):
        assert {r["state"] for r in coverage if r["year"] == year} == listed


def test_there_is_one_value_file_and_one_zip_file_for_each_year_and_state() -> None:
    covered = {(r["year"], r["state"]) for r in _rows(RECORDS / "coverage.csv")}
    assert len(covered) == 5 * 59
    assert _split_files("values") == covered
    assert _split_files("zips") == covered
    assert not (RECORDS / "values.csv").exists()
    assert not (RECORDS / "zips.csv").exists()


def test_each_health_center_has_its_own_file_and_no_file_is_left_over() -> None:
    keys = {r["health_center"] for r in _rows(RECORDS / "health-centers.csv")}
    assert len(keys) == 1377
    assert {p.stem for p in (RECORDS / "centers").glob("*.json")} == keys
    assert len({k.casefold() for k in keys}) == len(keys)


def test_the_index_lists_every_other_file_with_its_size() -> None:
    index = json.loads((RECORDS / "index.json").read_text(encoding="utf-8"))
    on_disk = {
        p.relative_to(RECORDS).as_posix(): p.stat().st_size
        for p in RECORDS.rglob("*")
        if p.is_file() and p.name not in ("index.json", ".DS_Store")
    }
    assert index["files"] == on_disk
    assert len(index["states"]) == 59 and len(index["health_centers"]) == 1377


def test_the_rows_of_a_split_file_belong_to_its_year_and_state() -> None:
    state_of = {
        (r["year"], r["health_center"]): r["state"] for r in _rows(RECORDS / "health-centers.csv")
    }
    for folder, header in (("values", VALUES_HEADER), ("zips", ZIPS_HEADER)):
        for year, state in (("2021", "AS"), ("2022", "RI"), ("2025", "WY"), ("2025", "PR")):
            rows = _rows(RECORDS / folder / year / f"{state}.csv")
            assert rows and tuple(rows[0]) == header
            assert {r["year"] for r in rows} == {year}
            assert {state_of[(year, r["health_center"])] for r in rows} == {state}
            centers = [r["health_center"] for r in rows]
            assert centers == sorted(centers)


def test_the_zip_files_hold_no_whole_number_from_1_to_15() -> None:
    small = {str(n) for n in range(rules.SMALL_COUNT_LOW, rules.SMALL_COUNT_HIGH + 1)}
    for path in sorted((RECORDS / "zips" / "2025").glob("*.csv")):
        for row in _rows(path):
            assert not small & {row[name] for name in ZIP_COUNTS}, path


def test_the_cells_clinx_withheld_are_empty_in_the_value_files() -> None:
    index = json.loads((RECORDS / "index.json").read_text(encoding="utf-8"))
    withheld = {
        year: sum(sheet[rules.WITHHELD_BY_CLINX] for sheet in sheets.values())
        for year, sheets in index["tables"].items()
    }
    assert withheld == {"2021": 82, "2022": 751, "2023": 0, "2024": 0, "2025": 0}
    found = 0
    for path in sorted((RECORDS / "values" / "2021").glob("*.csv")):
        for row in _rows(path):
            if row["mark"] == rules.WITHHELD_BY_CLINX:
                assert row["value_as_published"] == "" and row["number"] == ""
                found += 1
    assert found == 82
