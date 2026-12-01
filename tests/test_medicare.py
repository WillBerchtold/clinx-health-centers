"""Tests of the medicare part, on a made-up cost-report ZIP (nothing needs raw/)."""

import shutil
import zipfile
from pathlib import Path

import pytest

from healthcenters import cli as program
from healthcenters.common import read_csv
from healthcenters.medicare import build, snapshot
from healthcenters.medicare.measures import MEASURES

REPO = Path(__file__).resolve().parent.parent
RPT = [
    # rpt_rec_num, ctrl, ccn, npi, status, fy begin, fy end, ...
    "100,1,411801,,2,01/01/2023,12/31/2023,06/01/2024,N,N,F,1,1,,,,,",
    "101,1,221800,,1,07/01/2022,06/30/2023,12/01/2023,N,N,F,1,1,,,,,",
    "102,1,330001,,1,01/01/2023,12/31/2023,06/01/2024,N,N,F,1,1,,,,,",
    "103,1,221999,,4,01/01/2023,12/31/2023,06/01/2024,N,N,F,1,1,,,,,",
]
ALPHA = [
    "100,S100001,00100,00100,MADE UP HEALTH CENTER",
    "100,S100001,00200,00100,1 MADE UP  STREET",
    "100,S100001,00300,00100,PROVIDENCE",
    "100,S100001,00300,00300,02905",
    "100,S100001,01700,00300,6 C8ECS43799-01-01",
    "100,S200001,00100,00100,A PERSON WHO SIGNED",
    "101,S100001,00100,00100,ANOTHER MADE UP CENTER",
    "101,S100001,01700,00300,6 H80CS00378-23-04",
    "102,S100001,00100,00100,OUT OF STATE",
    "103,S100001,00100,00100,NO GRANT HERE",
]
NMRC = [
    "100,A000000,10000,00300,1000000",
    "100,E000000,00100,00100,5000",
    "100,S300001,00200,00500,4000",
    "100,A000000,02300,00100,99",
    "101,A000000,10000,00300,2000000",
    "102,A000000,10000,00300,3000000",
]


def make_root(tmp_path: Path, ties: str = "") -> Path:
    """Build a repository folder with a made-up ZIP, reference files and a records table."""
    day = tmp_path / "raw" / "hcris" / "2026-12-01"
    day.mkdir(parents=True)
    with zipfile.ZipFile(day / "FQHC14-ALL-YEARS.zip", "w") as archive:
        archive.writestr("FQHC14_2023_rpt.csv", "\n".join(RPT) + "\n")
        archive.writestr("FQHC14_2023_alpha.csv", "\n".join(ALPHA) + "\n")
        archive.writestr("FQHC14_2023_nmrc.csv", "\n".join(NMRC) + "\n")
    (tmp_path / "sources").mkdir()
    (tmp_path / "sources" / "manifest.csv").write_text(
        "group,file,url,request_body,retrieved_utc,bytes,sha256\n"
        "hcris,FQHC14-ALL-YEARS.zip,https://example.invalid/z,,2026-12-01T00:00:00Z,1,abc\n"
    )
    shutil.copytree(REPO / "reference" / "medicare", tmp_path / "reference" / "medicare")
    (tmp_path / "reference" / "medicare" / "ties.csv").write_text(
        "ccn,health_center,reason,checked_on\n" + ties
    )
    records = tmp_path / "data" / "records"
    records.mkdir(parents=True)
    (records / "health-centers.csv").write_text(
        "health_center,grant_number,year,state\n"
        "010580,H80CS00999,2023,RI\n"
        "011111,H80CS00378,2023,MA\n"
    )
    return tmp_path


def run(root: Path, *words: str) -> int:
    return program.main(["--root", str(root), *words])


def test_snapshot_keeps_listed_cells_of_ri_and_ma_only(tmp_path: Path) -> None:
    root = make_root(tmp_path)
    assert run(root, "medicare", "snapshot") == 0
    reports = read_csv(root / "snapshots" / "hcris" / "reports.csv")
    assert [r["ccn"] for r in reports] == ["221800", "221999", "411801"]
    first = next(r for r in reports if r["ccn"] == "411801")
    assert first["state"] == "RI"
    assert first["status"] == "settled without audit"
    assert first["fy_begin"] == "2023-01-01"
    assert first["street_as_filed"] == "1 MADE UP STREET"
    values = read_csv(root / "snapshots" / "hcris" / "values.csv")
    assert {(v["rpt_rec_num"], v["measure"]) for v in values} == {
        ("100", "cost_total"),
        ("100", "medicare_pps"),
        ("100", "visits_medical_all"),
        ("101", "cost_total"),
    }


def test_no_person_is_kept(tmp_path: Path) -> None:
    root = make_root(tmp_path)
    run(root, "medicare", "snapshot")
    for path in (root / "snapshots" / "hcris").iterdir():
        assert "PERSON" not in path.read_text()


def test_ties_exact_grant_and_hand_and_none(tmp_path: Path) -> None:
    root = make_root(tmp_path, ties="411801,010580,checked by hand,2026-12-01\n")
    run(root, "medicare", "snapshot")
    rows = {r["ccn"]: r for r in build.report_rows(root)}
    assert rows["221800"]["tie"] == "exact_grant"
    assert rows["221800"]["health_center"] == "011111"
    assert rows["411801"]["tie"] == "hand_checked"
    assert rows["411801"]["grant_number"] == "H80CS00999"
    assert rows["221999"]["tie"] == ""
    assert rows["411801"]["cost_total"] == "1000000"


def test_a_hand_tie_needs_a_reason(tmp_path: Path) -> None:
    root = make_root(tmp_path, ties="411801,010580, ,2026-12-01\n")
    run(root, "medicare", "snapshot")
    with pytest.raises(build.BuildError, match="no reason"):
        build.report_rows(root)


def test_a_grant_of_another_state_does_not_tie(tmp_path: Path) -> None:
    root = make_root(tmp_path)
    run(root, "medicare", "snapshot")
    path = root / "data" / "records" / "health-centers.csv"
    path.write_text(
        path.read_text().replace("011111,H80CS00378,2023,MA", "011111,H80CS00378,2023,RI")
    )
    rows = {r["ccn"]: r for r in build.report_rows(root)}
    assert rows["221800"]["tie"] == ""


def test_build_then_check(tmp_path: Path) -> None:
    root = make_root(tmp_path)
    run(root, "medicare", "snapshot")
    assert run(root, "medicare", "build") == 0
    assert run(root, "medicare", "check") == 0
    (root / "data" / "medicare" / "rate.csv").write_text("changed\n")
    assert run(root, "medicare", "check") == 1


def test_rate_line_changes_match_what_cms_states() -> None:
    rows = build.rate_rows(REPO)
    assert [r["calendar_year"] for r in rows] == [str(y) for y in range(2020, 2028)]
    assert rows[0]["change_percent"] == ""
    for row in rows[1:]:
        assert abs(float(row["change_percent"]) - float(row["update_percent_stated"])) <= 0.1


def test_a_rate_that_disagrees_with_cms_is_refused(tmp_path: Path) -> None:
    root = make_root(tmp_path)
    path = root / "reference" / "medicare" / "rate.csv"
    path.write_text(path.read_text().replace("2023,187.19,3.9", "2023,187.19,2.0"))
    with pytest.raises(build.BuildError, match="CMS states"):
        build.rate_rows(root)


def test_every_measure_has_a_unique_code_and_cell() -> None:
    assert len({m.code for m in MEASURES}) == len(MEASURES)
    assert len({m.cell for m in MEASURES}) == len(MEASURES)
    assert snapshot.REPORT_COLUMNS[0] == "rpt_rec_num"


def test_the_kept_tables_match_their_inputs() -> None:
    assert run(REPO, "medicare", "check") == 0
