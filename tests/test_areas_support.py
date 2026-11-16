"""Helpers that write made-up copies of HRSA's area and site files for the tests.

Every name, address, number and date here is invented. The files carry the columns that the
program must drop (members of Congress, telephone numbers, web addresses) so that a test can
watch them being dropped. This module holds no tests.
"""

from __future__ import annotations

import csv
import hashlib
from pathlib import Path

from healthcenters.areas import fields

# Values that must never come through to a snapshot or a table.
SECRETS = (
    "Representative Invented Person",
    "Senator Invented One",
    "Senator Invented Two",
    "(555) 010-0199",
    "https://clinic.example/never",
    "invented.person@example.org",
    "999-99-0000",
)

EXTRA_COLUMN = "Invented Extra Column"
EXTRA_VALUE = "extra-value-to-drop"


def _spec_header(spec: fields.Spec, *, with_pc_score: bool) -> list[str]:
    cols = [spec.id_column]
    cols += [src for src, _ in spec.designation if with_pc_score or src not in spec.optional]
    cols += [spec.component_id, spec.component_county, spec.component_state]
    cols += [spec.component_rural, spec.component_type]
    cols += [c for c in spec.dropped if c != fields.UNNAMED_COLUMN]
    return [*dict.fromkeys(cols), EXTRA_COLUMN, ""]


def _write(path: Path, header: list[str], rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\r\n")
        writer.writerow(header)
        for row in rows:
            # HRSA's rows are one cell shorter than the header, which ends in an empty column.
            writer.writerow([row.get(name, "") for name in header[:-1]])


def hpsa_row(**given: str) -> dict[str, str]:
    """A made-up component row of a shortage area file. Keys are HRSA's column names."""
    row = {
        "HPSA ID": "1000000001",
        "HPSA Name": "Example Area",
        "Designation Type": "Geographic HPSA",
        "HPSA Discipline Class": "Primary Care",
        "HPSA Score": "12",
        "PC MCTA Score": "NA",
        "Primary State Abbreviation": "ZZ",
        "HPSA Status": "Designated",
        "HPSA Designation Date": "03/04/2020",
        "HPSA Designation Last Update Date": "05/06/2021",
        "Withdrawn Date": "",
        "Metropolitan Indicator": "Unknown",
        "HPSA Degree of Shortage": "Not Applicable",
        "HPSA FTE": "2.5000",
        "HPSA Shortage": "1.2500",
        "HPSA Designation Population": "12000.0",
        "HPSA Estimated Served Population": "",
        "HPSA Estimated Underserved Population": "",
        "HPSA Resident Civilian Population": "12500.0",
        "% of Population Below 100% Poverty": "11.5",
        "HPSA Formal Ratio": "4800:1",
        "HPSA Provider Ratio Goal": "3500:1",
        "HPSA Population Type": "Geographic Population",
        "Provider Type": "Not Applicable",
        "Break in Designation": "N",
        "BHCMIS Organization Identification Number": "",
        "HPSA Address": "",
        "HPSA City": "",
        "HPSA Postal Code": "",
        "HPSA Geography Identification Number": "99001",
        "Common County Name": "Alpha County, ZZ",
        "State Abbreviation": "ZZ",
        "Rural Status": "Rural",
        "HPSA Component Type Description": "Single County",
        "Longitude": "-1.5",
        "Latitude": "2.5",
        "HPSA Component Name": "Alpha",
        EXTRA_COLUMN: EXTRA_VALUE,
    }
    row.update(given)
    return row


def write_hpsa(path: Path, rows: list[dict[str, str]], *, with_pc_score: bool = True) -> None:
    """Write a made-up shortage area file."""
    _write(path, _spec_header(fields.HPSA, with_pc_score=with_pc_score), rows)


def mua_row(**given: str) -> dict[str, str]:
    """A made-up component row of the underserved area file."""
    row = {
        "MUA/P ID": "00900",
        "MUA/P Service Area Name": "Example Service Area",
        "Designation Type": "Medically Underserved Area",
        "Population Type": "Medically Underserved Area",
        "Primary State Abbreviation": "ZZ",
        "MUA/P Status Description": "Designated",
        "MUA/P Designation Date String": "2019-02-03",
        "MUA/P Update Date String": "2020-04-05",
        "Medically Underserved Area/Population (MUA/P) Withdrawal Date in Text Format": "",
        "Break in Designation": "N",
        "IMU Score": "55.10",
        "Designation Population in a Medically Underserved Area/Population (MUA/P)": "",
        "MUA/P Area Code": "99001",
        "Common County Name": "Alpha County, ZZ",
        "State Abbreviation": "ZZ",
        "Rural Status Description": "Non-Rural",
        "Medically Underserved Area/Population (MUA/P) Component Geographic Type Description": (
            "Single County"
        ),
        EXTRA_COLUMN: EXTRA_VALUE,
    }
    row.update(given)
    return row


def write_mua(path: Path, rows: list[dict[str, str]]) -> None:
    """Write a made-up underserved area file."""
    _write(path, _spec_header(fields.MUA, with_pc_score=True), rows)


SITE_HEADER = [
    *[src for src, _ in fields.SITE_FIELDS],
    fields.SITE_KEY,
    *[c for c in fields.SITE_DROPPED if c != fields.UNNAMED_COLUMN],
    EXTRA_COLUMN,
    "",
]


def site_row(**given: str) -> dict[str, str]:
    """A made-up site row. Keys are HRSA's column names."""
    row = {
        fields.SITE_KEY: "BPS-H80-000001",
        "Health Center Number": "H80XX00001",
        "BHCMIS Organization Identification Number": "100001",
        "Health Center Name": "Example Community Health",
        "Health Center Type": "Federally Qualified Health Center (FQHC)",
        "Grantee Organization Type Description": "Other",
        "Site Name": "Example Main Site",
        "Health Center Type Description": "Service Delivery Site",
        "Site Status Description": "Active",
        "Health Center Service Delivery Site Location Setting Description": "Other Clinic",
        "Health Center Location Type Description": "Permanent",
        "Health Center Operator Description": "Health Center/Applicant",
        "Health Center Operational Schedule Description": "Full-Time",
        "Health Center Operating Calendar": "Year-Round",
        "Operating Hours per Week": "40.00",
        "Site Added to Scope this Date": "06/07/2018",
        "Site Address": "1 Invented Road",
        "Site City": "Exampleton",
        "Site State Abbreviation": "ZZ",
        "Site Postal Code": "00001-0001",
        "Complete County Name": "Alpha County",
        "Site Telephone Number": "(555) 010-0199",
        "Site Web Address": "https://clinic.example/never",
        "FQHC Site NPI Number": "999-99-0000",
        "U.S. Congressional Representative Name": "Representative Invented Person",
        "Name of U.S. Senator Number One": "Senator Invented One",
        "Name of U.S. Senator Number Two": "Senator Invented Two",
        "Congressional District Name": "invented.person@example.org",
        EXTRA_COLUMN: EXTRA_VALUE,
    }
    row.update(given)
    return row


def write_sites(path: Path, rows: list[dict[str, str]]) -> None:
    """Write a made-up sites file."""
    _write(path, SITE_HEADER, rows)


def write_day(  # noqa: PLR0913
    root: Path,
    day: str,
    *,
    pc: list[dict[str, str]],
    mua: list[dict[str, str]],
    sites: list[dict[str, str]],
    dh: list[dict[str, str]] | None = None,
    mh: list[dict[str, str]] | None = None,
) -> None:
    """Write the five made-up downloads of one day and a manifest that describes them."""
    base = root / "raw" / "areas" / day
    dental = [hpsa_row(**{"HPSA ID": "2000000001", "HPSA Discipline Class": "Dental Health"})]
    mental = [hpsa_row(**{"HPSA ID": "3000000001", "HPSA Discipline Class": "Mental Health"})]
    shorts = {"PC": pc, "DH": dh or dental, "MH": mh or mental}
    for code, name in fields.HPSA_SOURCES.items():
        write_hpsa(base / name, shorts[code], with_pc_score=code == "PC")
    write_mua(base / fields.MUA_SOURCE, mua)
    write_sites(base / fields.SITES_SOURCE, sites)
    lines = ["group,file,url,request_body,retrieved_utc,bytes,sha256"]
    for path in sorted(base.glob("*.csv")):
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        lines.append(
            f"areas,{path.name},https://example.invalid/{path.name},,{day}T12:00:00Z,"
            f"{len(data)},{digest}"
        )
    manifest = root / "sources" / "manifest.csv"
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text("\n".join(lines) + "\n", encoding="utf-8")
