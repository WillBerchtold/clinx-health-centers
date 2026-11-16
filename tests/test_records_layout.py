"""Tests of the layout of ``data/records/``, built from start to end out of made-up workbooks.

The value cells and the ZIP code rows are kept as one file per year and state. These tests make
the snapshots of two made-up years, build the tables, and look at what was written.
"""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from typing import Any

import pytest

from healthcenters.records import build, rules
from healthcenters.records.build import BuildError
from healthcenters.records.snapshot import SnapshotError, write_snapshot
from tests.records import made_up

RECORDS = Path("data") / "records"


@pytest.fixture(scope="module")
def repository(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = made_up.make_repository(tmp_path_factory.mktemp("made-up"))
    for year in made_up.YEARS:
        write_snapshot(root, year)
    build.write_all(root)
    return root


def _rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _files(root: Path) -> set[str]:
    base = root / RECORDS
    return {p.relative_to(base).as_posix() for p in base.rglob("*") if p.is_file()}


def test_values_and_zip_rows_are_one_file_per_year_and_state(repository: Path) -> None:
    files = _files(repository)
    expected = {"2024/RI.csv", "2024/TX.csv", "2025/GU.csv", "2025/RI.csv", "2025/TX.csv"}
    assert {f.removeprefix("values/") for f in files if f.startswith("values/")} == expected
    assert {f.removeprefix("zips/") for f in files if f.startswith("zips/")} == expected
    assert "values.csv" not in files and "zips.csv" not in files


def test_every_file_of_a_split_table_has_the_same_header(repository: Path) -> None:
    for folder, header in (("values", build.VALUES_HEADER), ("zips", build.ZIPS_HEADER)):
        for path in (repository / RECORDS / folder).glob("*/*.csv"):
            first = path.read_text(encoding="utf-8").split("\n", 1)[0]
            assert first == ",".join(header)


def test_a_row_is_in_the_file_of_its_year_and_of_its_state_in_that_year(repository: Path) -> None:
    state_of = {
        (r["year"], r["health_center"]): r["state"]
        for r in _rows(repository / RECORDS / "health-centers.csv")
    }
    assert state_of[("2024", "000003")] == "TX" and state_of[("2025", "000003")] == "GU"
    seen = 0
    for folder in ("values", "zips"):
        for path in (repository / RECORDS / folder).glob("*/*.csv"):
            for row in _rows(path):
                assert row["year"] == path.parent.name
                assert state_of[(row["year"], row["health_center"])] == path.stem
                seen += 1
    assert seen == 6 * 14 - 2 + 6 * 2


def test_rows_of_a_value_file_are_in_the_order_of_health_center_and_uiid(repository: Path) -> None:
    rows = _rows(repository / RECORDS / "values" / "2024" / "TX.csv")
    keys = [(r["health_center"], r["uiid"]) for r in rows]
    assert keys == sorted(keys)
    assert {r["health_center"] for r in rows} == {"000002", "000003"}


def test_the_value_files_hold_the_same_cells_as_the_center_files(repository: Path) -> None:
    from_files: dict[tuple[str, str, str], str | None] = {}
    for path in (repository / RECORDS / "values").glob("*/*.csv"):
        for r in _rows(path):
            withheld = r["mark"] == rules.WITHHELD_BY_CLINX
            from_files[(r["health_center"], r["year"], r["uiid"])] = (
                None if withheld else r["value_as_published"]
            )
    from_centers: dict[tuple[str, str, str], str | None] = {}
    for path in (repository / RECORDS / "centers").glob("*.json"):
        document = json.loads(path.read_text(encoding="utf-8"))
        for year, entry in document["years"].items():
            for uiid, value in entry["values"].items():
                from_centers[(document["key"], year, uiid)] = value
    assert from_files == from_centers
    assert len(from_files) == 6 * 14 - 2


def test_the_small_count_rule_holds_in_the_split_files(repository: Path) -> None:
    patients = made_up.uiid_of(made_up.PATIENTS_SHEET)
    found = {}
    for path in (repository / RECORDS / "values").glob("*/*.csv"):
        for r in _rows(path):
            if r["uiid"] == patients:
                found[(r["year"], r["health_center"])] = (r["value_as_published"], r["mark"])
    assert found == {
        ("2024", "000001"): ("", "withheld_by_clinx"),
        ("2024", "000002"): ("40", ""),
        ("2024", "000003"): ("--", "withheld_small"),
        ("2025", "000001"): ("16", ""),
        ("2025", "000002"): ("--", "withheld_small"),
        ("2025", "000003"): ("", "withheld_by_clinx"),
    }
    for path in (repository / RECORDS / "zips").glob("*/*.csv"):
        rows = _rows(path)
        assert [r["uninsured_mark"] for r in rows if r["zip"] == "00001"] == [
            "withheld_by_clinx"
        ] * (len(rows) // 2)
        assert all(r["uninsured_as_published"] != "7" for r in rows)


def test_a_health_center_in_a_state_that_is_not_listed_is_in_no_file(repository: Path) -> None:
    for path in (repository / RECORDS).rglob("*"):
        if path.is_file():
            assert "000009" not in path.read_text(encoding="utf-8")
    coverage = _rows(repository / RECORDS / "coverage.csv")
    assert {r["state"]: r["covered"] for r in coverage if r["year"] == "2025"} == {
        "GU": "yes",
        "RI": "yes",
        "TX": "yes",
        "VT": "no",
    }


def test_no_person_column_reaches_a_file(repository: Path) -> None:
    for base in (repository / RECORDS, repository / "snapshots"):
        for path in base.rglob("*"):
            if path.is_file():
                text = path.read_text(encoding="utf-8")
                assert "Invented Person" not in text and "invented number" not in text


def test_the_index_lists_every_other_file_with_its_size(repository: Path) -> None:
    index = json.loads((repository / RECORDS / "index.json").read_text(encoding="utf-8"))
    on_disk = _files(repository) - {"index.json"}
    assert set(index["files"]) == on_disk
    for name, size in index["files"].items():
        assert (repository / RECORDS / name).stat().st_size == size
    assert "values/<year>/<state>.csv" in index["files_note"]


def test_files_are_made_one_at_a_time_and_the_index_comes_last(repository: Path) -> None:
    stream = build.build_files(repository)
    first_path, first_content = next(stream)
    assert first_path == RECORDS / "values" / "2024" / "RI.csv"
    assert first_content == (repository / first_path).read_bytes()
    rest = [path for path, _content in stream]
    assert rest[-1] == RECORDS / "index.json"
    assert len({first_path, *rest}) == len(rest) + 1


def test_check_finds_nothing_after_a_build_and_names_each_difference(tmp_path: Path) -> None:
    root = made_up.make_repository(tmp_path)
    for year in made_up.YEARS:
        write_snapshot(root, year)
    written, same = build.write_all(root)
    assert same == 0 and written == len(_files(root))
    assert build.check_all(root) == []
    assert build.write_all(root) == (0, written)
    values = root / RECORDS / "values" / "2025" / "RI.csv"
    values.write_bytes(values.read_bytes().replace(b",120,", b",121,"))
    (root / RECORDS / "zips" / "2024" / "RI.csv").unlink()
    (root / RECORDS / "values.csv").write_text("left over\n")
    stray = root / RECORDS / "values" / "2023" / "RI.csv"
    stray.parent.mkdir()
    stray.write_text("left over\n")
    assert build.check_all(root) == [
        "differs: data/records/values/2025/RI.csv",
        "extra: data/records/values.csv",
        "extra: data/records/values/2023/RI.csv",
        "missing: data/records/zips/2024/RI.csv",
    ]
    assert build.write_all(root) == (2, written - 2)
    assert build.check_all(root) == []
    assert not (root / RECORDS / "values.csv").exists()
    assert not stray.parent.exists()


def test_a_file_larger_than_the_limit_stops_the_build(
    repository: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(build, "MAX_FILE_BYTES", 600)
    with pytest.raises(BuildError, match="no file may be larger"):
        list(build.build_files(repository))


def test_a_snapshot_file_larger_than_the_limit_stops_the_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = made_up.make_repository(tmp_path)
    monkeypatch.setattr("healthcenters.records.snapshot.MAX_FILE_BYTES", 600)
    with pytest.raises(SnapshotError, match="larger than"):
        write_snapshot(root, 2025)
    assert not (root / "snapshots").exists()


def test_the_large_parts_of_a_year_are_let_go_after_its_files_are_made(repository: Path) -> None:
    data = build.load_year(repository, 2025)
    assert data.tables == {} and data.zips == [] and data.sites == []
    build.load_cells(repository, data)
    assert set(data.tables) == set(rules.TABLE_SHEETS) and data.zips and data.sites
    build.drop_cells(data)
    assert data.tables == {} and data.zips == [] and data.sites == []


def test_unnamed_rows_give_the_status_withheld_unnamed(repository: Path) -> None:
    status = {
        (r["health_center"], r["year"], r["sheet"]): r["status"]
        for r in _rows(repository / RECORDS / "table_status.csv")
    }
    assert status[("000002", "2024", made_up.UNNAMED_SHEET)] == "row_withheld_unnamed"
    assert status[("000001", "2024", made_up.UNNAMED_SHEET)] == "row_present"
    assert status[("000002", "2025", made_up.UNNAMED_SHEET)] == "row_present"


def test_an_exponent_number_is_noted_once_per_cell(repository: Path) -> None:
    notes = _rows(repository / RECORDS / "notes.csv")
    assert len(notes) == 2 * 13 - 1
    assert {r["health_center"] for r in notes} == {"000003"}
    keys = [(r["health_center"], int(r["year"]), r["uiid"]) for r in notes]
    assert keys == sorted(keys)


def _light_year(year: int, centers: list[dict[str, str]]) -> build.YearData:
    return build.YearData(
        year=year,
        meta={"states_kept": ["RI"]},
        entries=[],
        centers=centers,
        sites=[],
        zips=[],
        columns=[],
        tables={},
        verification=None,
    )


def _center(key: str, grant: str = "H80AA00001") -> dict[str, str]:
    blank = dict.fromkeys(rules.INFO_KEEP, "")
    return {**blank, "sheet_row": "2", "BHCMISID": key, "GrantNumber": grant}


@pytest.mark.parametrize(
    ("centers", "message"),
    [
        ([_center("000001"), _center("000001")], "more than once"),
        ([_center("00A001"), _center("00a001", "H80AA00002")], "differ only in capital letters"),
        ([_center("00/001")], "cannot name a file"),
        ([_center("")], "cannot name a file"),
    ],
)
def test_a_list_of_health_centers_that_cannot_be_filed_stops_the_build(
    centers: list[dict[str, str]], message: str
) -> None:
    with pytest.raises(BuildError, match=message):
        build.check_centers([_light_year(2025, centers)])


def test_a_grant_number_that_changes_between_years_stops_the_build() -> None:
    years = [
        _light_year(2024, [_center("000001")]),
        _light_year(2025, [_center("000001", "H80AA00002")]),
    ]
    with pytest.raises(BuildError, match="GrantNumber changes"):
        build.check_centers(years)


def _loaded_year(repository: Path) -> build.YearData:
    data = build.load_year(repository, 2025)
    build.load_cells(repository, data)
    return data


def test_a_row_of_a_health_center_that_is_in_no_list_stops_the_build(repository: Path) -> None:
    data = _loaded_year(repository)
    sheet = rules.TABLE_SHEETS[0]
    data.tables[sheet].append({**data.tables[sheet][0], "BHCMISID": "000777"})
    with pytest.raises(BuildError, match="in no state's list"):
        build.year_work(data, build.Gathered())


def test_two_rows_for_one_health_center_in_a_sheet_stop_the_build(repository: Path) -> None:
    data = _loaded_year(repository)
    sheet = rules.TABLE_SHEETS[0]
    data.tables[sheet].append(dict(data.tables[sheet][0]))
    with pytest.raises(BuildError, match="two rows"):
        build.year_work(data, build.Gathered())


def test_a_state_text_that_is_not_a_code_stops_the_build(repository: Path) -> None:
    data = _loaded_year(repository)
    data.centers[0]["HealthCenterState"] = "../RI"
    with pytest.raises(BuildError, match="not two capital letters"):
        list(build.year_files(data, build.Gathered()))


def test_what_a_center_file_holds_of_a_year_survives_being_packed() -> None:
    entry: dict[str, Any] = {
        "values": {"A": "1e+05", "B": None, "C": "--", "D": "Ünïcode"},
        "sites": {"rows": [["2", "", "x"]]},
        "n": 3,
    }
    packed = build._pack(entry)
    assert isinstance(packed, bytes)
    assert build._unpack(packed) == entry


def test_csv_text_of_a_split_file_reads_back_as_the_same_rows(repository: Path) -> None:
    path = repository / RECORDS / "zips" / "2025" / "GU.csv"
    text = path.read_text(encoding="utf-8")
    rows = list(csv.reader(io.StringIO(text)))
    assert tuple(rows[0]) == build.ZIPS_HEADER
    assert [r[1] for r in rows[1:]] == ["000003", "000003"]
    assert [r[2] for r in rows[1:]] == sorted(r[2] for r in rows[1:])
