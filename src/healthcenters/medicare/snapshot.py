"""Keep the listed cells of the RI and MA cost reports from CMS's ``FQHC14-ALL-YEARS.zip``.

The ZIP holds three tables a year (``FQHC14_<year>_rpt.csv``, ``_alpha.csv``, ``_nmrc.csv``),
with no header row. Reports are kept when the CMS Certification Number starts with a state code
on the list in ``measures.STATES``. Of each kept report, only the cells on the written lists
are kept: the numbers in ``measures.MEASURES`` and the text in ``measures.TEXT``.

The snapshot is two CSVs and a small JSON file in ``snapshots/hcris/``:

``reports.csv``  one row per report: its record number, the CMS file year, CCN, state, status,
                 fiscal year begin and end, and the S-1 text as filed.
``values.csv``   one row per kept number: record number, measure code, the value as filed.
``meta.json``    the ZIP's name, size and SHA-256 (from the manifest), and counts.
"""

from __future__ import annotations

import csv
import io
import re
import zipfile
from collections.abc import Iterator
from pathlib import Path

from healthcenters.common import SNAPSHOTS, csv_bytes, json_bytes, read_csv, write_if_changed
from healthcenters.medicare.measures import BY_CELL, S1, STATES, STATUS, TEXT
from healthcenters.reader import latest
from healthcenters.sources import HCRIS_FILE

GROUP = "hcris"
MEMBER = re.compile(r"FQHC14_(\d{4})_(rpt|alpha|nmrc)\.csv", re.IGNORECASE)
REPORT_COLUMNS = (
    "rpt_rec_num", "file_year", "ccn", "state", "status_code", "status", "fy_begin", "fy_end",
    *TEXT.values(),
)  # fmt: skip
VALUE_COLUMNS = ("rpt_rec_num", "measure", "value")
# Columns of the rpt table, from the HCRIS data dictionary.
RPT_REC_NUM, PRVDR_NUM, RPT_STUS_CD, FY_BGN_DT, FY_END_DT = 0, 2, 4, 5, 6


def folder(root: Path) -> Path:
    """Return the snapshot folder of this part."""
    return root / SNAPSHOTS / GROUP


def _rows(archive: zipfile.ZipFile, name: str) -> Iterator[list[str]]:
    with archive.open(name) as raw:
        yield from csv.reader(io.TextIOWrapper(raw, encoding="latin-1", newline=""))


def _iso(day: str) -> str:
    """Turn the file's MM/DD/YYYY into YYYY-MM-DD."""
    month, mday, year = day.split("/")
    return f"{year}-{month}-{mday}"


def take(zip_path: Path) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """Read the ZIP and return the kept reports and values, in a fixed order."""
    reports: dict[str, dict[str, str]] = {}
    values: list[dict[str, str]] = []
    with zipfile.ZipFile(zip_path) as archive:
        members: dict[str, dict[str, str]] = {}
        for name in archive.namelist():
            hit = MEMBER.fullmatch(name.rsplit("/", 1)[-1])
            if hit:
                members.setdefault(hit.group(1), {})[hit.group(2).lower()] = name
        for year in sorted(members):
            parts = members[year]
            if set(parts) != {"rpt", "alpha", "nmrc"}:
                raise ValueError(f"the ZIP lacks a table for {year}: has {sorted(parts)}")
            kept: set[str] = set()
            for row in _rows(archive, parts["rpt"]):
                state = STATES.get(row[PRVDR_NUM][:2])
                if state is None:
                    continue
                key = row[RPT_REC_NUM]
                kept.add(key)
                reports[key] = {
                    "rpt_rec_num": key,
                    "file_year": year,
                    "ccn": row[PRVDR_NUM],
                    "state": state,
                    "status_code": row[RPT_STUS_CD],
                    "status": STATUS.get(row[RPT_STUS_CD], ""),
                    "fy_begin": _iso(row[FY_BGN_DT]),
                    "fy_end": _iso(row[FY_END_DT]),
                    **dict.fromkeys(TEXT.values(), ""),
                }
            for row in _rows(archive, parts["alpha"]):
                if row[0] in kept and row[1] == S1 and (row[2], row[3]) in TEXT:
                    reports[row[0]][TEXT[(row[2], row[3])]] = " ".join(row[4].split())
            for row in _rows(archive, parts["nmrc"]):
                if row[0] in kept and (row[1], row[2], row[3]) in BY_CELL:
                    code = BY_CELL[(row[1], row[2], row[3])].code
                    values.append({"rpt_rec_num": row[0], "measure": code, "value": row[4]})
    ordered = sorted(
        reports.values(), key=lambda r: (int(r["file_year"]), r["ccn"], int(r["rpt_rec_num"]))
    )
    values.sort(key=lambda v: (int(v["rpt_rec_num"]), v["measure"]))
    return ordered, values


def write(root: Path, zip_path: Path) -> dict[str, object]:
    """Take the snapshot from ``zip_path`` and write it. Return the meta document."""
    reports, values = take(zip_path)
    manifest = {
        (r["group"], r["file"]): r for r in read_csv(root / "sources" / "manifest.csv")
    }.get((GROUP, HCRIS_FILE), {})
    meta: dict[str, object] = {
        "file": HCRIS_FILE,
        "url": manifest.get("url", ""),
        "retrieved_utc": manifest.get("retrieved_utc", ""),
        "sha256": manifest.get("sha256", ""),
        "states": sorted(STATES.values()),
        "reports": len(reports),
        "values": len(values),
    }
    out = folder(root)
    write_if_changed(
        out / "reports.csv",
        csv_bytes(REPORT_COLUMNS, [[r[c] for c in REPORT_COLUMNS] for r in reports]),
    )
    write_if_changed(
        out / "values.csv",
        csv_bytes(VALUE_COLUMNS, [[v[c] for c in VALUE_COLUMNS] for v in values]),
    )
    write_if_changed(out / "meta.json", json_bytes(meta))
    return meta


def newest_zip(root: Path) -> Path:
    """Return the newest downloaded ZIP."""
    return latest(root, GROUP, HCRIS_FILE)
