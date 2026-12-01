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
    "104,1,411801,,1,01/01/2022,12/31/2022,06/01/2023,N,N,F,1,1,,,,,",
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
    "104,S100001,00200,00100,1 MADE UP STREET",
    "104,S100001,00300,00300,02905",
    "104,S100001,01700,00300,H80CS00999",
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
    shutil.copytree(REPO / "reference" / "medicaid", tmp_path / "reference" / "medicaid")
    (tmp_path / "reference" / "medicare" / "ties.csv").write_text(
        "ccn,health_center,reason,checked_on\n" + ties
    )
    records = tmp_path / "data" / "records"
    records.mkdir(parents=True)
    (records / "health-centers.csv").write_text(
        "health_center,grant_number,year,state,street,zip\n"
        "010580,H80CS00999,2023,RI,1 Made Up St,02905-1234\n"
        "011111,H80CS00378,2023,MA,9 Other Road,02108\n"
    )
    return tmp_path


def run(root: Path, *words: str) -> int:
    return program.main(["--root", str(root), *words])


def test_snapshot_keeps_listed_cells_of_ri_and_ma_only(tmp_path: Path) -> None:
    root = make_root(tmp_path)
    assert run(root, "medicare", "snapshot") == 0
    reports = read_csv(root / "snapshots" / "hcris" / "reports.csv")
    assert [r["ccn"] for r in reports] == ["221800", "221999", "411801", "411801"]
    first = next(r for r in reports if r["rpt_rec_num"] == "100")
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
    rows = {r["rpt_rec_num"]: r for r in build.report_rows(root)}
    assert rows["101"]["tie"] == "exact_grant"
    assert rows["101"]["health_center"] == "011111"
    assert rows["104"]["tie"] == "exact_grant"
    assert rows["100"]["tie"] == "hand_checked"
    assert rows["100"]["grant_number"] == "H80CS00999"
    assert "'6 C8ECS43799-01-01'" in rows["100"]["tie_reason"]
    assert rows["103"]["tie"] == "not_tied"
    assert rows["103"]["health_center"] == ""
    assert rows["100"]["cost_total"] == "1000000"


def test_a_hand_tie_holds_only_at_the_center_address(tmp_path: Path) -> None:
    root = make_root(tmp_path, ties="411801,010580,checked by hand,2026-12-01\n")
    path = root / "data" / "records" / "health-centers.csv"
    path.write_text(path.read_text().replace("02905-1234", "02903"))
    run(root, "medicare", "snapshot")
    rows = {r["rpt_rec_num"]: r for r in build.report_rows(root)}
    assert rows["100"]["tie"] == "not_tied"


def test_a_hand_tie_needs_an_exact_report_of_the_same_ccn(tmp_path: Path) -> None:
    root = make_root(tmp_path, ties="221999,011111,checked by hand,2026-12-01\n")
    run(root, "medicare", "snapshot")
    rows = {r["rpt_rec_num"]: r for r in build.report_rows(root)}
    assert rows["103"]["tie"] == "not_tied"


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
    rows = {r["rpt_rec_num"]: r for r in build.report_rows(root)}
    assert rows["101"]["tie"] == "not_tied"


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
    text = path.read_text().replace("2023,187.19,3.9,", "2023,187.19,2.0,")
    path.write_text(text.replace("reflects a 3.9 percent", "reflects a 2.0 percent"))
    with pytest.raises(build.BuildError, match="CMS states"):
        build.rate_rows(root)


def test_every_measure_has_a_unique_code_and_cell() -> None:
    assert len({m.code for m in MEASURES}) == len(MEASURES)
    assert len({m.cell for m in MEASURES}) == len(MEASURES)
    assert snapshot.REPORT_COLUMNS[0] == "rpt_rec_num"


def test_the_kept_tables_match_their_inputs() -> None:
    assert run(REPO, "medicare", "check") == 0


def _medicaid(root: Path, old: str, new: str) -> None:
    path = root / "reference" / "medicaid" / "fields.csv"
    path.write_text(path.read_text().replace(old, new, 1))


def test_medicaid_fields_not_confirmed_hold_no_value(tmp_path: Path) -> None:
    root = make_root(tmp_path)
    rows = build.medicaid_rows(root)
    assert {r["state"] for r in rows} == {"MA", "RI"}
    assert all(r["value"] for r in rows if r["status"] == "confirmed")
    assert all(not r["value"] for r in rows if r["status"] == "not_confirmed")
    _medicaid(root, "MA,billable_visit,not_confirmed,,", "MA,billable_visit,not_confirmed,a guess,")
    with pytest.raises(build.BuildError, match="holds a value"):
        build.medicaid_rows(root)


def test_a_medicaid_field_is_confirmed_only_with_a_saved_copy_and_a_checker(
    tmp_path: Path,
) -> None:
    root = make_root(tmp_path)
    sha = "a" * 64
    row = (
        "MA,yearly_update,confirmed,MEI each 1 January,the quote,SPA,23-0039,2,2023-04-01,"
        f"https://www.medicaid.gov/x.pdf,{sha},disagree,2026-12-02,2027-03-02,"
    )
    path = root / "reference" / "medicaid" / "fields.csv"
    lines = [
        row if line.startswith("MA,yearly_update,") else line
        for line in path.read_text().splitlines()
    ]
    path.write_text("\n".join(lines) + "\n")
    with pytest.raises(build.BuildError, match="checker's agree"):
        build.medicaid_rows(root)
    _medicaid(root, ",disagree,", ",agree,")
    assert any(r["status"] == "confirmed" for r in build.medicaid_rows(root))
    _medicaid(root, sha, "not-a-checksum")
    with pytest.raises(build.BuildError, match="SHA-256"):
        build.medicaid_rows(root)


def test_every_medicaid_state_has_every_field(tmp_path: Path) -> None:
    root = make_root(tmp_path)
    path = root / "reference" / "medicaid" / "fields.csv"
    path.write_text(
        "\n".join(line for line in path.read_text().splitlines() if not line.startswith("RI,scope"))
        + "\n"
    )
    with pytest.raises(build.BuildError, match="RI: missing scope_change"):
        build.medicaid_rows(root)


def test_an_update_no_quote_states_is_refused(tmp_path: Path) -> None:
    root = make_root(tmp_path)
    path = root / "reference" / "medicare" / "rate.csv"
    text = path.read_text().replace("reflects a 3.9 percent increase", "reflects an increase")
    path.write_text(text)
    with pytest.raises(build.BuildError, match=r"no quote states the 3\.9% update"):
        build.rate_rows(root)


def test_the_award_number_form_ties_and_a_run_on_number_does_not() -> None:
    assert build.GRANT.findall("6H80CS0062418") == ["H80CS00624"]
    assert build.GRANT.findall("4H80CS00453-19-03") == ["H80CS00453"]
    assert build.GRANT.findall("H80CS000061") == []
    assert build.GRANT.findall("H80CS006241") == []
