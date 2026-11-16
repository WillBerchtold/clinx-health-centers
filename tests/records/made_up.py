"""A made-up repository with two small years of workbooks, for tests that build whole tables.

Every name, address and number here is invented. ``make_repository`` writes the two workbooks,
a manifest that lists them, and the reference lists into a folder, so that the real ``snapshot``
and ``build`` steps can run on it from start to end.

What the made-up years hold:

* Health centers ``000001`` (RI), ``000002`` (TX) and ``000003``, which HRSA's made-up list puts
  in TX in 2024 and in GU in 2025. ``000009`` is in VT, a state that is not on the list of
  states, so nothing but its count is kept.
* Fourteen table sheets with one value column each. Table 5's column counts patients.
* In 2024, Table 9D names only ``000001``; the other three rows are unnamed and all ``---``.
"""

from __future__ import annotations

from pathlib import Path

from healthcenters.common import MANIFEST, sha256_file
from healthcenters.records import rules
from tests.records.builder import write_workbook

ROOT = Path(__file__).resolve().parents[2]
STATES = ("GU", "RI", "TX")
YEARS = (2024, 2025)
PATIENTS_SHEET = "Table5"
UNNAMED_SHEET = "Table9D"

INFO_HEADER = [*rules.INFO_KEEP[:10], "FundingMHC", "UrbanRuralFlag", "ProjectDirector"]
SITE_HEADER = [*rules.SITE_KEEP, "ProjectDirectorPhone"]
ZIP_HEADER = list(rules.ZIP_KEEP)

# Health center, then its state in each year.
CENTERS = {
    "000001": {2024: "RI", 2025: "RI"},
    "000002": {2024: "TX", 2025: "TX"},
    "000003": {2024: "TX", 2025: "GU"},
    "000009": {2024: "VT", 2025: "VT"},
}
# The one value each health center has in each sheet, by year. Table 5 has its own values.
PATIENT_VALUES = {
    2024: {"000001": "7", "000002": "40", "000003": "--", "000009": "9"},
    2025: {"000001": "16", "000002": "--", "000003": "15", "000009": "9"},
}
OTHER_VALUES = {"000001": "120", "000002": "-", "000003": "1e+05", "000009": "3"}


def uiid_of(sheet: str) -> str:
    """Return the name of the one value column of a made-up table sheet."""
    return f"X{rules.TABLE_SHEETS.index(sheet)}_L1_Ca"


def grant_of(key: str) -> str:
    """Return the made-up grant number of a health center."""
    return f"H80AA{key[1:]}"


def _info(year: int) -> list[list[str]]:
    rows = [INFO_HEADER]
    for key, states in CENTERS.items():
        rows.append(
            [
                key,
                grant_of(key),
                str(year),
                f"Made Up Clinic {key}",
                f"{int(key)} Invented Street",
                "",
                "Nowhere",
                states[year],
                "00000",
                "1",
                "0",
                "Urban",
                "An Invented Person",
            ]
        )
    return rows


def _sites() -> list[list[str]]:
    rows = [SITE_HEADER]
    for key in CENTERS:
        for number in range(2 if key == "000001" else 1):
            cells = dict.fromkeys(rules.SITE_KEEP, "")
            cells.update(
                BHCMISID=key,
                GrantNumber=grant_of(key),
                SiteName=f"Made Up Site {key}-{number}",
                TotalWeeklyHoursOfOperation="40",
            )
            rows.append([*cells.values(), "an invented number"])
    return rows


def _zips(year: int) -> list[list[str]]:
    rows = [ZIP_HEADER]
    for key in CENTERS:
        rows.append([key, grant_of(key), str(year), "00001", "ZipCode", "7", "20", "--", "-", "27"])
        rows.append(
            [key, grant_of(key), str(year), "00002", "ZipCode", "16", "20", "30", "40", "106"]
        )
    return rows


def _table(sheet: str, year: int) -> list[list[str]]:
    uiid = uiid_of(sheet)
    title = "Line one-Patients (c)" if sheet == PATIENTS_SHEET else "Line one-Number of things"
    rows = [["BHCMISID", "GrantNumber", uiid], ["BHCMISID", "GrantNumber", title]]
    for key in CENTERS:
        if sheet == UNNAMED_SHEET and year == 2024 and key != "000001":
            rows.append(["---", "---", "---"])
            continue
        values = PATIENT_VALUES[year] if sheet == PATIENTS_SHEET else OTHER_VALUES
        rows.append([key, grant_of(key), values[key]])
    rows.append(["", "", title])
    return rows


def _dictionary() -> list[list[str]]:
    rows = [list(rules.DICTIONARY_COLUMNS)]
    for sheet in rules.TABLE_SHEETS:
        title = "Patients (c)" if sheet == PATIENTS_SHEET else "Number of things"
        rows.append([uiid_of(sheet), f"Made up {sheet}", "L1", "Line one", "Ca", title])
    return rows


def _cover(year: int) -> list[list[str]]:
    return [
        ["ReportingYear", "DateOfLastReportRefresh"],
        [str(year), f"01/02/{year + 1}"],
        ['"-" represents no entry'],
        ['"--" represents a small number that is withheld'],
        ['"---" represents a value withheld for confidentiality'],
    ]


def sheets_of(year: int) -> dict[str, list[list[str]]]:
    """Return every sheet of a made-up year's workbook."""
    return {
        rules.COVER_SHEET: _cover(year),
        rules.DICTIONARY_SHEET: _dictionary(),
        rules.INFO_SHEET: _info(year),
        rules.SITE_SHEET: _sites(),
        rules.ZIP_SHEET: _zips(year),
        **{sheet: _table(sheet, year) for sheet in rules.TABLE_SHEETS},
    }


def make_repository(root: Path, states: tuple[str, ...] = STATES) -> Path:
    """Write the made-up workbooks, their manifest and the reference lists into ``root``."""
    reference = root / "reference" / "records"
    reference.mkdir(parents=True)
    (reference / "states.csv").write_text("state\n" + "".join(f"{s}\n" for s in states))
    kinds = (ROOT / "reference" / "records" / "kinds.csv").read_bytes()
    (reference / "kinds.csv").write_bytes(kinds)
    raw = root / "raw" / "uds" / "2026-01-01"
    raw.mkdir(parents=True)
    lines = ["group,file,url,request_body,retrieved_utc,bytes,sha256"]
    for year in YEARS:
        file = f"H80-{year}.xlsx"
        path = write_workbook(raw / file, sheets_of(year))
        size = path.stat().st_size
        lines.append(
            f"uds,{file},https://example.invalid/{file},,2026-01-01T00:00:00Z,{size},"
            f"{sha256_file(path)}"
        )
    manifest = root / MANIFEST
    manifest.parent.mkdir(parents=True)
    manifest.write_text("\n".join(lines) + "\n")
    return root
