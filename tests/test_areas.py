"""Tests for the areas part, all on made-up files: nothing here needs ``raw/``."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from healthcenters.areas import build, changes, fields, snapshot, vocabulary
from healthcenters.areas.cli import _shrunk
from healthcenters.areas.read import (
    ShapeError,
    fingerprint,
    iso_date,
    read_designations,
    read_sites,
)
from healthcenters.cli import main
from healthcenters.common import read_csv
from tests.test_areas_support import (
    EXTRA_COLUMN,
    EXTRA_VALUE,
    SECRETS,
    hpsa_row,
    mua_row,
    site_row,
    write_day,
    write_hpsa,
    write_sites,
)

DAY1 = "2026-01-01"
DAY2 = "2026-01-02"


def run(root: Path, *args: str) -> int:
    return main(["--root", str(root), "areas", *args])


def comp(ident: str, area: str, county: str = "Alpha County, ZZ", **more: str) -> dict[str, str]:
    return hpsa_row(
        **{
            "HPSA ID": ident,
            "HPSA Geography Identification Number": area,
            "Common County Name": county,
            **more,
        }
    )


def day_one() -> tuple[list[dict[str, str]], list[dict[str, str]], list[dict[str, str]]]:
    pc = [
        comp("1000000001", "99001"),
        comp("1000000001", "99002", "Beta County, ZZ"),
        comp("1000000002", "99010"),
        comp("1000000003", "99020", **{"HPSA Status": "Proposed For Withdrawal"}),
        comp("1000000004", "99030"),
        comp("1000000005", "99040"),
        comp("1000000006", "99050"),
        comp("1000000007", "99060"),
    ]
    mua = [mua_row(), mua_row(**{"MUA/P ID": "00901", "MUA/P Area Code": "99100"})]
    sites = [
        site_row(),
        site_row(**{"BPHC Assigned Number": "BPS-H80-000002", "Site Name": "Second Site"}),
        site_row(**{"BPHC Assigned Number": "BPS-H80-000003", "Site Name": "Third Site"}),
        site_row(**{"BPHC Assigned Number": "BPS-H80-000004", "Site Name": "Fourth Site"}),
        site_row(**{"BPHC Assigned Number": "BPS-H80-000005", "Site Name": "Fifth Site"}),
        site_row(**{"BPHC Assigned Number": "BPS-H80-000008", "Site Name": "Eighth Site"}),
        site_row(
            **{
                "BPHC Assigned Number": "BPS-H80-000009",
                "Site Name": "Ninth Site",
                "Site Address": "",
                "Site City": "",
                "Site State Abbreviation": "XX",
                "Site Postal Code": "",
            }
        ),
        site_row(**{"BPHC Assigned Number": "BPS-H80-000010", "Site Name": "Tenth Site"}),
        site_row(
            **{
                "BPHC Assigned Number": "BPS-H80-000007",
                "Site Name": "Office",
                "Health Center Type Description": "Administrative",
            }
        ),
    ]
    return pc, mua, sites


def day_two() -> tuple[list[dict[str, str]], list[dict[str, str]], list[dict[str, str]]]:
    pc = [
        comp(
            "1000000001",
            "99001",
            **{"HPSA Status": "Withdrawn", "Withdrawn Date": "01/02/2026"},
        ),
        comp(
            "1000000001",
            "99002",
            "Beta County, ZZ",
            **{"HPSA Status": "Withdrawn", "Withdrawn Date": "01/02/2026"},
        ),
        comp("1000000002", "99010", **{"HPSA Status": "Proposed For Withdrawal"}),
        comp("1000000003", "99020"),
        comp("1000000004", "99030", **{"HPSA Score": "14"}),
        comp("1000000005", "99040"),
        comp("1000000005", "99041", "Gamma County, ZZ"),
        comp("1000000006", "99050", **{"HPSA FTE": "3.0000"}),
        comp("1000000008", "99070"),
    ]
    mua = [
        mua_row(**{"IMU Score": "50.00"}),
        mua_row(**{"MUA/P ID": "00901", "MUA/P Area Code": "99100"}),
    ]
    sites = [
        site_row(),
        site_row(
            **{
                "BPHC Assigned Number": "BPS-H80-000002",
                "Site Name": "Second Site",
                "Site Status Description": "Inactive",
            }
        ),
        site_row(
            **{
                "BPHC Assigned Number": "BPS-H80-000003",
                "Site Name": "Third Site",
                "Site Address": "2 Invented Road",
            }
        ),
        site_row(
            **{
                "BPHC Assigned Number": "BPS-H80-000005",
                "Site Name": "Fifth Site",
                "Operating Hours per Week": "32.00",
            }
        ),
        site_row(
            **{
                "BPHC Assigned Number": "BPS-H80-000006",
                "Site Name": "Sixth Site",
                "Site Added to Scope this Date": "12/15/2025",
            }
        ),
        site_row(
            **{
                "BPHC Assigned Number": "BPS-H80-000008",
                "Site Name": "Eighth Site",
                "Site Address": "1 Invented Road, Suite 4",
            }
        ),
        site_row(**{"BPHC Assigned Number": "BPS-H80-000009", "Site Name": "Ninth Site"}),
        site_row(
            **{
                "BPHC Assigned Number": "BPS-H80-000010",
                "Site Name": "Tenth Site",
                "Site Address": "",
                "Site City": "",
                "Site State Abbreviation": "XX",
                "Site Postal Code": "",
            }
        ),
    ]
    return pc, mua, sites


def make_two_days(root: Path) -> None:
    pc, mua, sites = day_one()
    write_day(root, DAY1, pc=pc, mua=mua, sites=sites)
    assert run(root, "snapshot", "--day", DAY1) == 0
    pc, mua, sites = day_two()
    write_day(root, DAY2, pc=pc, mua=mua, sites=sites)
    assert run(root, "snapshot", "--day", DAY2) == 0


def tree_bytes(root: Path) -> bytes:
    parts = []
    for folder in (root / "snapshots", root / "data"):
        for path in sorted(p for p in folder.rglob("*") if p.is_file()):
            parts.append(path.read_bytes())
    return b"\n".join(parts)


# ---- reading --------------------------------------------------------------------------------


def test_dates_are_turned_into_iso_only_when_they_are_dates() -> None:
    assert iso_date("03/04/2020") == "2020-03-04"
    assert iso_date("2020-03-04") == "2020-03-04"
    assert iso_date("") == ""
    assert iso_date("13/45/2020") is None
    assert iso_date("soon") is None


def test_the_components_of_a_designation_become_one_row(tmp_path: Path) -> None:
    path = tmp_path / "pc.csv"
    write_hpsa(
        path,
        [
            comp("1000000001", "99002", "Beta County, ZZ", **{"Rural Status": "Non-Rural"}),
            comp("1000000001", "99001"),
            comp("1000000001", "99003", **{"Rural Status": ""}),
        ],
    )
    table = read_designations(path, fields.HPSA, discipline="PC")
    assert table.rows_in == 3
    (row,) = table.rows
    assert row["key"] == "PC/1000000001"
    assert row["component_count"] == "3"
    assert row["component_fingerprint"] == fingerprint(["99001", "99002", "99003"])
    assert row["counties"] == "Alpha County, ZZ;Beta County, ZZ"
    assert row["rural_status_components"] == "(blank)=1;Non-Rural=1;Rural=1"
    assert row["states"] == "ZZ"
    assert row["designation_date_as_published"] == "03/04/2020"
    assert row["designation_date_iso"] == "2020-03-04"
    assert row["withdrawn_date_iso"] == ""
    assert row["hpsa_score"] == "12"


def test_the_order_of_rows_in_the_file_changes_nothing(tmp_path: Path) -> None:
    rows = [comp("1000000001", f"9900{n}") for n in range(5)] + [comp("1000000002", "99100")]
    write_hpsa(tmp_path / "a.csv", rows)
    write_hpsa(tmp_path / "b.csv", list(reversed(rows)))
    a = read_designations(tmp_path / "a.csv", fields.HPSA, discipline="PC")
    b = read_designations(tmp_path / "b.csv", fields.HPSA, discipline="PC")
    assert a.rows == b.rows


def test_only_listed_columns_are_kept_and_the_rest_are_counted_by_name(tmp_path: Path) -> None:
    path = tmp_path / "pc.csv"
    write_hpsa(path, [comp("1000000001", "99001")])
    table = read_designations(path, fields.HPSA, discipline="PC")
    assert table.unknown_columns == [EXTRA_COLUMN]
    assert table.dropped[EXTRA_COLUMN]["rows_with_a_value"] == 1
    assert table.dropped["Longitude"]["rows_with_a_value"] == 1
    assert fields.UNNAMED_COLUMN in table.dropped
    text = json.dumps(table.rows)
    assert EXTRA_VALUE not in text
    assert set(table.rows[0]) == set(fields.snapshot_columns(fields.HPSA, with_discipline=True))


def test_a_column_missing_from_the_file_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "pc.csv"
    path.write_text("HPSA ID,HPSA Name\n1,x\n", encoding="utf-8")
    with pytest.raises(ShapeError, match="missing expected columns"):
        read_designations(path, fields.HPSA, discipline="PC")


def test_an_id_used_for_two_designations_gets_two_keys(tmp_path: Path) -> None:
    path = tmp_path / "pc.csv"
    old = {"HPSA Designation Date": "10/08/2008", "HPSA Score": "7", "HPSA Status": "Withdrawn"}
    write_hpsa(path, [comp("1000000001", "99001", **old), comp("1000000001", "99002")])
    table = read_designations(path, fields.HPSA, discipline="PC")
    assert [r["key"] for r in table.rows] == [
        "PC/1000000001~2008-10-08~geographic-hpsa",
        "PC/1000000001~2020-03-04~geographic-hpsa",
    ]
    assert table.shared_ids == ["1000000001"]


def test_two_designations_that_cannot_be_told_apart_are_refused(tmp_path: Path) -> None:
    path = tmp_path / "pc.csv"
    write_hpsa(
        path, [comp("1000000001", "99001"), comp("1000000001", "99002", **{"HPSA Score": "9"})]
    )
    with pytest.raises(ShapeError, match="same date and type"):
        read_designations(path, fields.HPSA, discipline="PC")


def test_a_site_keeps_listed_fields_and_never_the_people_phones_or_web_addresses(
    tmp_path: Path,
) -> None:
    path = tmp_path / "sites.csv"
    write_sites(path, [site_row()])
    table = read_sites(path)
    (row,) = table.rows
    assert row["key"] == "BPS-H80-000001"
    assert row["added_to_scope_iso"] == "2018-06-07"
    text = json.dumps(table.rows) + json.dumps(table.dropped)
    for secret in SECRETS:
        assert secret not in text
    for name in (
        "U.S. Congressional Representative Name",
        "Name of U.S. Senator Number One",
        "Name of U.S. Senator Number Two",
        "Site Telephone Number",
        "Site Web Address",
    ):
        assert name in table.dropped
    assert table.unknown_columns == [EXTRA_COLUMN]


def test_a_site_key_that_repeats_is_reported_not_dropped(tmp_path: Path) -> None:
    path = tmp_path / "sites.csv"
    write_sites(path, [site_row(), site_row(**{"Site Name": "Same key again"})])
    with pytest.raises(ShapeError, match="not unique"):
        read_sites(path)


# ---- the snapshot ---------------------------------------------------------------------------


def test_a_snapshot_is_the_same_bytes_every_time_and_has_no_secrets(tmp_path: Path) -> None:
    pc, mua, sites = day_one()
    write_day(tmp_path, DAY1, pc=pc, mua=mua, sites=sites)
    first = snapshot.build(tmp_path, DAY1).files()
    second = snapshot.build(tmp_path, DAY1).files()
    assert first == second
    joined = b"\n".join(first.values()).decode()
    for secret in (*SECRETS, EXTRA_VALUE):
        assert secret not in joined
    info = json.loads(first["snapshot.json"])
    assert info["day"] == DAY1
    assert info["rows_out"] == {"hpsa.csv": 9, "mua.csv": 2, "sites.csv": 9}
    assert {s["file"] for s in info["sources"]} == {
        *fields.HPSA_SOURCES.values(),
        fields.MUA_SOURCE,
        fields.SITES_SOURCE,
    }
    assert all(len(s["sha256"]) == 64 and s["retrieved_utc"] for s in info["sources"])
    assert info["source_files"]["BCD_HPSA_FCT_DET_PC.csv"]["rows_in"] == 8
    assert info["source_files"]["BCD_HPSA_FCT_DET_PC.csv"]["unknown_columns_dropped"] == [
        EXTRA_COLUMN
    ]


def test_a_download_that_does_not_match_the_manifest_is_refused(tmp_path: Path) -> None:
    pc, mua, sites = day_one()
    write_day(tmp_path, DAY1, pc=pc, mua=mua, sites=sites)
    other = tmp_path / "raw" / "areas" / DAY1 / fields.MUA_SOURCE
    other.write_bytes(other.read_bytes() + b"\n")
    with pytest.raises(ShapeError, match="does not match"):
        snapshot.build(tmp_path, DAY1)


# ---- changes --------------------------------------------------------------------------------


def test_the_first_snapshot_writes_no_changes_and_the_second_writes_every_kind(
    tmp_path: Path,
) -> None:
    pc, mua, sites = day_one()
    write_day(tmp_path, DAY1, pc=pc, mua=mua, sites=sites)
    assert run(tmp_path, "snapshot") == 0
    path = tmp_path / "data" / "areas" / "changes.csv"
    assert read_csv(path) == []
    pc, mua, sites = day_two()
    write_day(tmp_path, DAY2, pc=pc, mua=mua, sites=sites)
    assert run(tmp_path, "snapshot") == 0
    rows = read_csv(path)
    kinds = {r["kind"] for r in rows}
    assert kinds == set(changes.KINDS)
    expected = {
        ("hpsa", "PC/1000000001", "withdrawn"): ("status", "Designated", "Withdrawn"),
        ("hpsa", "PC/1000000002", "proposed for withdrawal"): (
            "status",
            "Designated",
            "Proposed For Withdrawal",
        ),
        ("hpsa", "PC/1000000003", "designated again"): (
            "status",
            "Proposed For Withdrawal",
            "Designated",
        ),
        ("hpsa", "PC/1000000004", "score changed"): ("hpsa_score", "12", "14"),
        ("hpsa", "PC/1000000005", "area redrawn"): None,
        ("hpsa", "PC/1000000006", "field changed"): ("fte", "2.5000", "3.0000"),
        ("hpsa", "PC/1000000007", "no longer listed"): ("status", "Designated", ""),
        ("hpsa", "PC/1000000008", "added"): ("status", "", "Designated"),
        ("mua", "00900", "score changed"): ("imu_score", "55.10", "50.00"),
        ("sites", "BPS-H80-000002", "site status changed"): ("site_status", "Active", "Inactive"),
        ("sites", "BPS-H80-000003", "address changed"): None,
        ("sites", "BPS-H80-000008", "address written differently"): None,
        ("sites", "BPS-H80-000009", "address added"): None,
        ("sites", "BPS-H80-000010", "address no longer given"): None,
        ("sites", "BPS-H80-000004", "site no longer listed"): ("site_status", "Active", ""),
        ("sites", "BPS-H80-000005", "field changed"): ("hours_per_week", "40.00", "32.00"),
        ("sites", "BPS-H80-000006", "site added"): ("site_status", "", "Active"),
        ("sites", "BPS-H80-000007", "site kind no longer listed by HRSA"): (
            "site_role",
            "Administrative",
            "",
        ),
    }
    by = {(r["file"], r["key"], r["kind"]): r for r in rows}
    for key, change in expected.items():
        assert key in by, key
        if change:
            assert (by[key]["field"], by[key]["before"], by[key]["after"]) == change
    assert by[("hpsa", "PC/1000000005", "area redrawn")]["before"].startswith("1 components")
    assert by[("hpsa", "PC/1000000005", "area redrawn")]["after"].startswith("2 components")
    moved = by[("sites", "BPS-H80-000003", "address changed")]
    assert "1 Invented Road" in moved["before"]
    assert "2 Invented Road" in moved["after"]
    assert {r["from_day"] for r in rows} == {DAY1}
    assert {r["to_day"] for r in rows} == {DAY2}
    assert by[("hpsa", "PC/1000000001", "withdrawn")]["name"] == "Example Area"
    assert by[("hpsa", "PC/1000000001", "withdrawn")]["state"] == "ZZ"
    assert list(rows[0]) == list(changes.COLUMNS)


def test_running_twice_on_the_same_download_adds_nothing(tmp_path: Path) -> None:
    make_two_days(tmp_path)
    before = tree_bytes(tmp_path)
    assert run(tmp_path, "snapshot", "--day", DAY2) == 0
    assert tree_bytes(tmp_path) == before
    # Even if the older day is compared again, the pair of days is already on record.
    assert (
        changes.append_changes(
            tmp_path / "data" / "areas" / "changes.csv", [["x"] * 10], DAY1, DAY2
        )
        == 0
    )


def test_an_older_day_is_refused(tmp_path: Path) -> None:
    make_two_days(tmp_path)
    assert run(tmp_path, "snapshot", "--day", DAY1) == 1


def test_a_snapshot_that_lost_most_rows_is_stopped_unless_forced(tmp_path: Path) -> None:
    pc, mua, sites = day_one()
    write_day(tmp_path, DAY1, pc=pc, mua=mua, sites=sites)
    assert run(tmp_path, "snapshot") == 0
    before = tree_bytes(tmp_path)
    write_day(tmp_path, DAY2, pc=pc[:1], mua=mua, sites=sites)
    assert run(tmp_path, "snapshot") == 2
    assert tree_bytes(tmp_path) == before
    assert run(tmp_path, "snapshot", "--force") == 0
    old = snapshot.load(tmp_path / "snapshots" / "areas" / "latest")
    assert old.day == DAY2
    assert _shrunk(old, old) == ""


def test_an_id_that_gains_a_second_designation_is_not_reported_as_added_and_removed(
    tmp_path: Path,
) -> None:
    pc, mua, sites = day_one()
    write_day(tmp_path, DAY1, pc=pc, mua=mua, sites=sites)
    assert run(tmp_path, "snapshot") == 0
    newer = [
        comp(
            "1000000002",
            "99011",
            **{
                "HPSA Designation Date": "05/05/2025",
                "HPSA Score": "9",
                "HPSA Status": "Withdrawn",
            },
        ),
        *pc,
    ]
    write_day(tmp_path, DAY2, pc=newer, mua=mua, sites=sites)
    assert run(tmp_path, "snapshot") == 0
    rows = read_csv(tmp_path / "data" / "areas" / "changes.csv")
    kinds = {(r["key"], r["kind"]) for r in rows}
    assert not any(
        k.startswith("PC/1000000002") and kind == "no longer listed" for k, kind in kinds
    )
    added = [r for r in rows if r["kind"] == "added"]
    assert [r["key"] for r in added] == ["PC/1000000002~2025-05-05~geographic-hpsa"]


def _steady_sites() -> list[dict[str, str]]:
    """Sites that stay the same, so a test never trips the guard against a shrunken file."""
    return [
        site_row(**{"BPHC Assigned Number": f"BPS-H80-00010{n}", "Site Name": f"Steady {n}"})
        for n in range(6)
    ]


def test_labels_and_addresses_that_hrsa_only_wrote_differently_are_not_changes(
    tmp_path: Path,
) -> None:
    """HRSA's December 2026 files renamed labels and restyled addresses under the same codes."""
    facility = {
        "Designation Type": "Rural Health Clinic",
        "Common County Name": "Not Determined",
        "HPSA Address": "8540 Alondra Blvd STE B2",
        "HPSA City": "St Ignatius",
        "HPSA Postal Code": "00001-1203",
    }
    shared = {"HPSA Designation Date": "10/08/2008", "HPSA Status": "Withdrawn"}
    pc1 = [
        comp("1000000001", "99001"),
        comp("1000000002", "99002", **{"Designation Type": "High Needs Geographic HPSA"}),
        comp("1000000003", "99003", **facility),
        comp("1000000004", "99004", **shared),
        comp("1000000004", "99005"),
        comp("1000000005", "99006", **facility),
    ]
    renamed = {"Designation Type": "HPSA Geographic"}
    pc2 = [
        comp("1000000001", "99001", **renamed),
        comp("1000000002", "99002", **{"Designation Type": "HPSA Geographic High Needs"}),
        comp(
            "1000000003",
            "99003",
            **{
                **facility,
                "Common County Name": "",
                "HPSA Address": "8540 ALONDRA BLVD, Suite B 2",
                "HPSA City": "Saint Ignatius",
                "HPSA Postal Code": "00001-1255",
            },
        ),
        comp("1000000004", "99004", **{**shared, **renamed}),
        comp("1000000004", "99005", **renamed),
        # A real change: the facility's address is gone and its state is unknown.
        comp(
            "1000000005",
            "99006",
            **{
                **facility,
                "HPSA Address": "",
                "HPSA City": "",
                "HPSA Postal Code": "",
                "Primary State Abbreviation": "XX",
            },
        ),
    ]
    sites1 = [
        site_row(
            **{
                "Health Center Service Delivery Site Location Setting Description": "School",
                "Health Center Location Type Description": "Mobile Van",
                "Site Address": "1532 San Bernardino Ave, Ste B7",
            }
        ),
        site_row(
            **{
                "BPHC Assigned Number": "BPS-H80-000002",
                "Health Center Type Description": "Administrative",
            }
        ),
        site_row(
            **{
                "BPHC Assigned Number": "BPS-H80-000003",
                "Health Center Type Description": "Administrative/Service Delivery Site",
                "Health Center Service Delivery Site Location Setting Description": (
                    "All Other Clinic Types"
                ),
            }
        ),
    ]
    sites2 = [
        site_row(
            **{
                "Health Center Type Description": "Service Site",
                "Health Center Service Delivery Site Location Setting Description": (
                    "Co-located with School"
                ),
                "Health Center Location Type Description": "Mobile",
                "Site Address": "1532 San Bernardino Ave, Suite B7",
                "Site Postal Code": "00001-0002",
            }
        ),
        site_row(
            **{
                "BPHC Assigned Number": "BPS-H80-000003",
                "Health Center Type Description": "Service Site",
                "Health Center Service Delivery Site Location Setting Description": "Freestanding",
            }
        ),
    ]
    _, mua, _ = day_one()
    write_day(tmp_path, DAY1, pc=pc1, mua=mua, sites=sites1 + _steady_sites())
    assert run(tmp_path, "snapshot") == 0
    write_day(tmp_path, DAY2, pc=pc2, mua=mua, sites=sites2 + _steady_sites())
    assert run(tmp_path, "snapshot") == 0
    rows = read_csv(tmp_path / "data" / "areas" / "changes.csv")
    gone = [r for r in rows if r["file"] == "sites"]
    assert [(r["key"], r["kind"]) for r in gone] == [
        ("BPS-H80-000002", "site kind no longer listed by HRSA")
    ]
    rows = [r for r in rows if r["file"] != "sites"]
    assert {r["key"] for r in rows} == {"PC/1000000005"}
    assert {r["field"] for r in rows} == {
        "address",
        "city",
        "postal_code",
        "primary_state",
    }
    # The snapshot keeps HRSA's new wording as published.
    new = snapshot.load(tmp_path / "snapshots" / "areas" / "latest")
    assert {r["designation_type"] for r in new.hpsa if r["id"] == "1000000001"} == {
        "HPSA Geographic"
    }
    assert {r["site_role"] for r in new.sites if "Steady" not in r["site_name"]} == {"Service Site"}


def test_a_site_of_a_role_that_is_still_published_is_reported_when_it_goes(
    tmp_path: Path,
) -> None:
    admin = {"Health Center Type Description": "Administrative"}
    sites1 = [site_row(), site_row(**{"BPHC Assigned Number": "BPS-H80-000002", **admin})]
    sites2 = [site_row(**admin)]
    pc, mua, _ = day_one()
    write_day(tmp_path, DAY1, pc=pc, mua=mua, sites=sites1 + _steady_sites())
    assert run(tmp_path, "snapshot") == 0
    write_day(tmp_path, DAY2, pc=pc, mua=mua, sites=sites2 + _steady_sites())
    assert run(tmp_path, "snapshot") == 0
    rows = read_csv(tmp_path / "data" / "areas" / "changes.csv")
    gone = [r["key"] for r in rows if r["kind"] == "site no longer listed"]
    assert gone == ["BPS-H80-000002"]


def test_street_and_zip_styles_are_compared_as_one() -> None:
    assert vocabulary.street("1111 N China Lake Blvd, #190") == vocabulary.street(
        "1111 N China Lake Blvd STE 190"
    )
    assert vocabulary.street("1129 W Fourth St") == vocabulary.street("1129 W 4th Street")
    assert vocabulary.street("1401 Dekalb Pike") != vocabulary.street("1401 Dekalb St")
    assert vocabulary.same("postal_code", "49801-3650", "49801-3639")
    assert not vocabulary.same("postal_code", "49801", "")
    assert not vocabulary.same("designation_type", "HPSA Geographic", "Geographic HPSA")
    assert not vocabulary.same("site_role", "Administrative", "Service Site")


def test_an_address_written_differently_is_told_from_one_that_changed() -> None:
    def site(address: str, city: str = "Sacramento", postal: str = "95825-2231") -> dict[str, str]:
        return {"address": address, "city": city, "state": "CA", "postal_code": postal}

    written = [
        ("1442 Ethan Way", "1442 Ethan Way, Suite 100"),
        ("100 N 3rd St FL 2", "100 N 3rd St"),
        ("2065 NE Tucson Way, Apt 120", "2065 NE Tucson Way, Apartment 120"),
        ("2365 Springs Road Northeast", "2365 Springs Rd NE"),
        ("1500 N Mt Olive St", "1500 N Mount Olive St"),
    ]
    for before, after in written:
        assert vocabulary.same_building(site(before), site(after, postal="95825-2232")), before
    changed = [
        ("200 Horizon Cir", "200 Horizon Way"),
        ("100 E School Dr", "100 W School Dr"),
        ("", "15 Reed Dr"),
        ("2666 West Ln STE 700", ""),
    ]
    for before, after in changed:
        assert not vocabulary.same_building(site(before), site(after)), before
    assert not vocabulary.same_building(site("1 Main St"), site("1 Main St", postal="95826"))
    assert not vocabulary.same_building(site("1 Main St"), site("1 Main St", city="Davis"))


def _lost_state(ident: str, area: str) -> dict[str, str]:
    """A facility designation whose address, and so every state column, HRSA no longer gives."""
    return comp(
        ident,
        area,
        "",
        **{"Primary State Abbreviation": "XX", "State Abbreviation": "XX"},
    )


def test_a_designation_with_no_state_is_counted_as_hrsa_files_it(tmp_path: Path) -> None:
    pc1 = [
        comp("1000000001", "99001"),
        comp(
            "1000000002",
            "99002",
            "Beta County, YY",
            **{"Primary State Abbreviation": "YY", "State Abbreviation": "YY"},
        ),
    ]
    pc2 = [
        _lost_state("1000000001", "99001"),
        comp(
            "1000000002",
            "99002",
            "Beta County, YY",
            **{"Primary State Abbreviation": "YY", "State Abbreviation": "YY"},
        ),
        _lost_state("1000000003", "99003"),
    ]
    _, mua, sites = day_one()
    write_day(tmp_path, DAY1, pc=pc1, mua=mua, sites=sites)
    assert run(tmp_path, "snapshot") == 0
    write_day(tmp_path, DAY2, pc=pc2, mua=mua, sites=sites)
    assert run(tmp_path, "snapshot") == 0
    snap = snapshot.load(tmp_path / "snapshots" / "areas" / "latest")
    # The snapshot keeps HRSA's XX; snapshot.json keeps the state the earlier copy gave it.
    assert {r["key"]: r["primary_state"] for r in snap.hpsa}["PC/1000000001"] == "XX"
    assert snapshot.last_states(snap) == {"PC/1000000001": {"state": "ZZ", "last_published": DAY1}}
    assert run(tmp_path, "build") == 0
    data = tmp_path / "data" / "areas"
    zz = json.loads((data / "states" / "ZZ.json").read_text())
    xx = json.loads((data / "states" / "XX.json").read_text())
    pc = "hpsa-pc"
    # Both are counted under XX, as HRSA's file has them, and neither in ZZ.
    assert zz["counts"]["designations"][pc]["Designated"]["designations"] == 0
    assert xx["counts"]["designations"][pc]["Designated"]["designations"] == 2
    index = json.loads((data / "index.json").read_text())
    assert index["national_counts"]["designations"][pc]["Designated"]["designations"] == 3
    # Neither is withdrawn or no longer listed; the change says what HRSA published, under XX.
    assert not [r for r in zz["changes"] if r["key"] == "PC/1000000001"]
    moved = [r for r in xx["changes"] if r["key"] == "PC/1000000001"]
    assert ("primary_state", "ZZ", "XX") in {(r["field"], r["before"], r["after"]) for r in moved}
    assert {r["kind"] for r in moved} == {"field changed"}
    # The last state given is a column of its own: ZZ's file lists the one it last held, and
    # XX's file lists both, the one never given a state with an empty last state.
    assert zz["no_state_given_columns"] == list(build.NO_STATE_COLUMNS)
    assert [
        (r["key"], r["last_state_given"], r["last_state_given_in_copy_of"])
        for r in zz["no_state_given"]
    ] == [("PC/1000000001", "ZZ", DAY1)]
    assert {r["key"]: r["last_state_given"] for r in xx["no_state_given"]} == {
        "PC/1000000001": "ZZ",
        "PC/1000000003": "",
    }
    assert run(tmp_path, "check") == 0
    # A month later it is still without a state: the last state given and its day stay.
    day3 = "2026-01-03"
    write_day(tmp_path, day3, pc=pc2, mua=mua, sites=sites)
    assert run(tmp_path, "snapshot") == 0
    later = snapshot.load(tmp_path / "snapshots" / "areas" / "latest")
    assert snapshot.last_states(later)["PC/1000000001"] == {
        "state": "ZZ",
        "last_published": DAY1,
    }
    # Running again on the same download changes nothing.
    before = tree_bytes(tmp_path)
    assert run(tmp_path, "snapshot", "--day", day3) == 0
    assert tree_bytes(tmp_path) == before


def test_a_state_comes_back_when_hrsa_gives_it_again(tmp_path: Path) -> None:
    _, mua, sites = day_one()
    write_day(tmp_path, DAY1, pc=[comp("1000000001", "99001")], mua=mua, sites=sites)
    assert run(tmp_path, "snapshot") == 0
    write_day(tmp_path, DAY2, pc=[_lost_state("1000000001", "99001")], mua=mua, sites=sites)
    assert run(tmp_path, "snapshot") == 0
    write_day(tmp_path, "2026-01-03", pc=[comp("1000000001", "99001")], mua=mua, sites=sites)
    assert run(tmp_path, "snapshot") == 0
    snap = snapshot.load(tmp_path / "snapshots" / "areas" / "latest")
    assert snapshot.last_states(snap) == {}


# ---- the day-one tables ---------------------------------------------------------------------


def dated_fixture(root: Path) -> None:
    """Events on and around the edge of the 365-day window that ends on DAY2."""
    pc = [
        comp(
            "1000000001",
            "99001",
            **{
                "HPSA Designation Date": "01/02/2025",
                "HPSA Designation Last Update Date": "01/02/2026",
            },
        ),
        comp(
            "1000000002",
            "99002",
            **{
                "HPSA Designation Date": "01/01/2025",
                "HPSA Designation Last Update Date": "01/01/2025",
                "HPSA Status": "Withdrawn",
                "Withdrawn Date": "06/30/2025",
            },
        ),
        comp(
            "1000000003",
            "99003",
            **{
                "HPSA Status": "Proposed For Withdrawal",
                "Primary State Abbreviation": "YY",
                "State Abbreviation": "YY",
                "HPSA Designation Date": "01/01/2000",
                "HPSA Designation Last Update Date": "01/01/2000",
            },
        ),
        comp(
            "1000000004",
            "99004",
            **{
                "Primary State Abbreviation": "YY",
                "State Abbreviation": "ZZ",
                "HPSA Designation Date": "01/01/2000",
                "HPSA Designation Last Update Date": "01/01/2000",
            },
        ),
    ]
    mua = [
        mua_row(**{"MUA/P Update Date String": "2025-12-31"}),
        mua_row(
            **{
                "MUA/P ID": "00901",
                "MUA/P Designation Date String": "2000-01-01",
                "MUA/P Update Date String": "2000-01-01",
            }
        ),
    ]
    sites = [
        site_row(**{"Site Added to Scope this Date": "01/02/2025"}),
        site_row(
            **{
                "BPHC Assigned Number": "BPS-H80-000002",
                "Site Added to Scope this Date": "01/01/2025",
                "Site Status Description": "Inactive",
                "Site State Abbreviation": "YY",
            }
        ),
    ]
    write_day(root, DAY2, pc=pc, mua=mua, sites=sites)
    assert run(root, "snapshot") == 0
    assert run(root, "build") == 0


def test_recent_events_are_counted_from_the_snapshot_day_and_say_what_they_are(
    tmp_path: Path,
) -> None:
    dated_fixture(tmp_path)
    data = tmp_path / "data" / "areas"
    rows = read_csv(data / "recent.csv")
    got = {(r["key"], r["event"], r["event_date_iso"]) for r in rows}
    assert got == {
        ("PC/1000000001", "designated", "2025-01-02"),
        ("PC/1000000001", "updated", "2026-01-02"),
        ("PC/1000000002", "withdrawn", "2025-06-30"),
        ("00900", "updated", "2025-12-31"),
    }
    assert [r["event_date_iso"] for r in rows] == sorted(
        (r["event_date_iso"] for r in rows), reverse=True
    )
    document = json.loads((data / "recent.json").read_text())
    assert document["window_start"] == "2025-01-02"
    assert document["window_end"] == DAY2
    assert "does not say what was updated" in document["notes"]["updated"]
    assert len(document["rows"]) == len(rows)
    assert document["columns"] == list(build.RECENT_COLUMNS)


def test_proposed_and_site_tables(tmp_path: Path) -> None:
    dated_fixture(tmp_path)
    data = tmp_path / "data" / "areas"
    proposed = read_csv(data / "proposed.csv")
    assert [(r["key"], r["state"]) for r in proposed] == [("PC/1000000003", "YY")]
    sites = read_csv(data / "sites-recent.csv")
    got = {(r["key"], r["reason"]) for r in sites}
    assert got == {
        ("BPS-H80-000001", build.REASON_ADDED),
        ("BPS-H80-000002", build.REASON_STATUS),
    }


def test_state_counts_can_be_reproduced_from_the_rows(tmp_path: Path) -> None:
    dated_fixture(tmp_path)
    data = tmp_path / "data" / "areas"
    states = json.loads((data / "states.json").read_text())["states"]
    assert sorted(states) == ["YY", "ZZ"]
    zz = states["ZZ"]
    assert zz["designations"]["hpsa-pc"]["Designated"] == {"designations": 1, "file_rows": 1}
    assert zz["designations"]["hpsa-pc"]["Withdrawn"] == {"designations": 1, "file_rows": 1}
    assert zz["designations"]["hpsa-pc"]["Proposed For Withdrawal"]["designations"] == 0
    assert zz["designations"]["hpsa-dh"]["Designated"]["designations"] == 1
    assert zz["designations"]["mua"]["Designated"] == {"designations": 2, "file_rows": 2}
    assert zz["recent_events"]["hpsa-pc"] == {"designated": 1, "updated": 1, "withdrawn": 1}
    assert zz["recent_events"]["mua"] == {"designated": 0, "updated": 1, "withdrawn": 0}
    assert zz["sites"] == {"Active": 1}
    assert zz["sites_added_to_scope_in_window"] == 1
    yy = states["YY"]
    assert yy["sites"] == {"Active": 0, "Inactive": 1}
    assert yy["sites_not_active"] == 1
    # A designation of YY with a component in ZZ is counted once for each state, and said so.
    assert yy["designations_with_components_in_other_states"] == 1
    assert zz["designations_from_other_primary_states_with_components_here"] == 1
    assert yy["designations"]["hpsa-pc"]["Proposed For Withdrawal"]["designations"] == 1


def test_one_file_per_state_holds_everything_for_that_state(tmp_path: Path) -> None:
    make_two_days(tmp_path)
    assert run(tmp_path, "build") == 0
    data = tmp_path / "data" / "areas"
    zz = json.loads((data / "states" / "ZZ.json").read_text())
    assert zz["state"] == "ZZ"
    assert zz["counts"]["designations"]["hpsa-pc"]["Withdrawn"]["designations"] == 1
    # A site whose address HRSA no longer gives has no state in its file (XX), and its change is
    # filed there, as the file has it.
    xx = json.loads((data / "states" / "XX.json").read_text())
    assert {r["kind"] for r in xx["changes"]} == {"address no longer given"}
    assert {r["kind"] for r in zz["changes"]} == set(changes.KINDS) - {"address no longer given"}
    assert len(zz["changes"]) + len(xx["changes"]) == len(read_csv(data / "changes.csv"))
    assert zz["recent_columns"] == list(build.RECENT_COLUMNS)
    index = json.loads((data / "index.json").read_text())
    assert index["snapshot_day"] == DAY2
    assert index["states"] == ["XX", "ZZ"]
    assert index["file_bytes"]["changes.csv"] == (data / "changes.csv").stat().st_size
    assert index["file_bytes"]["states/ZZ.json"] == (data / "states" / "ZZ.json").stat().st_size
    assert index["change_rows_so_far"] == len(zz["changes"]) + len(xx["changes"])


def test_the_tables_do_not_depend_on_the_clock(tmp_path: Path) -> None:
    dated_fixture(tmp_path)
    first = tree_bytes(tmp_path)
    assert run(tmp_path, "build") == 0
    assert tree_bytes(tmp_path) == first
    assert str(build.window(DAY2)) == "('2025-01-02', '2026-01-02')"


def test_nothing_that_must_be_dropped_reaches_any_committed_file(tmp_path: Path) -> None:
    make_two_days(tmp_path)
    assert run(tmp_path, "build") == 0
    everything = tree_bytes(tmp_path).decode()
    for secret in (*SECRETS, EXTRA_VALUE):
        assert secret not in everything


# ---- check ----------------------------------------------------------------------------------


def test_check_passes_on_a_fresh_build_and_fails_when_a_file_is_changed(tmp_path: Path) -> None:
    make_two_days(tmp_path)
    assert run(tmp_path, "build") == 0
    assert run(tmp_path, "check") == 0
    target = tmp_path / "data" / "areas" / "proposed.csv"
    original = target.read_bytes()
    target.write_bytes(original + b"extra\n")
    assert run(tmp_path, "check") == 1
    target.write_bytes(original)
    assert run(tmp_path, "check") == 0
    (tmp_path / "data" / "areas" / "states" / "QQ.json").write_text("{}\n")
    assert run(tmp_path, "check") == 1


def test_check_fails_on_a_web_address_or_a_telephone_number(tmp_path: Path) -> None:
    make_two_days(tmp_path)
    assert run(tmp_path, "build") == 0
    note = tmp_path / "data" / "areas" / "states" / "ZZ.json"
    note.write_text(
        note.read_text().replace('"state": "ZZ"', '"state": "ZZ", "x": "(555) 010-0100"')
    )
    assert run(tmp_path, "check") == 1


def test_check_without_a_snapshot_says_what_to_run(tmp_path: Path) -> None:
    assert run(tmp_path, "check") == 1


def test_changes_command_compares_two_folders(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    pc, mua, sites = day_one()
    write_day(tmp_path, DAY1, pc=pc, mua=mua, sites=sites)
    one = snapshot.build(tmp_path, DAY1)
    pc, mua, sites = day_two()
    write_day(tmp_path, DAY2, pc=pc, mua=mua, sites=sites)
    two = snapshot.build(tmp_path, DAY2)
    for folder, snap in (("one", one), ("two", two)):
        for name, content in snap.files().items():
            target = tmp_path / folder / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
    assert run(tmp_path, "changes", str(tmp_path / "one"), str(tmp_path / "two")) == 0
    out = capsys.readouterr().out
    assert "hpsa: withdrawn: 1" in out
    assert "sites: address changed: 1" in out
    assert "(555)" not in out
