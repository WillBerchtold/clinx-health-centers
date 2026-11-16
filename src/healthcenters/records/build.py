"""Build the data tables in ``data/records/`` from the snapshots and the reference lists.

Nothing here reads the downloaded workbooks. The same snapshots always give the same bytes:
every table is written through ``healthcenters.common``, rows are sorted by the key stated on
each table, and no time of run appears in any file.

The build works through the snapshots one year at a time and, within a year, one health center
at a time. Each file is handed on as soon as it is made, so ``build`` and ``check`` never hold
every value in memory at once. What a health center's own file needs from a year is kept as
compressed text until the last year has been read.

Two tables are too large for one file. Each is a folder with one file per year and state:

``values/<year>/<state>.csv``  every kept cell of the fourteen tables
``zips/<year>/<state>.csv``    the ZIP code rows

The state is the one HRSA lists the health center in for that year, the ``state`` column of
``health-centers.csv``. There is one file for every year and state that has a health center,
which is every row of ``coverage.csv`` that says ``yes``. Each file has the same columns and
header, so the files of a folder read one after another are the whole table. No file may be
larger than ``MAX_FILE_BYTES``; the build stops if one would be.

Row order, table by table:

``health-centers.csv``          health_center, year
``lines.csv``                   year, then the order of the columns in HRSA's sheet
``values/<year>/<state>.csv``   health_center, uiid
``zips/<year>/<state>.csv``     health_center, row in HRSA's ZIP sheet
``sites.csv``                   health_center, year, row in HRSA's site sheet
``table_status.csv``            health_center, year, sheet
``line_comparison.csv``         first year, second year, uiid
``coverage.csv``                year, state code
"""

from __future__ import annotations

import json
import re
import zlib
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from itertools import combinations
from pathlib import Path
from typing import Any

from healthcenters.common import (
    DATA,
    MAX_FILE_BYTES,
    SNAPSHOTS,
    csv_bytes,
    json_bytes,
    read_csv,
    write_if_changed,
)
from healthcenters.records import rules
from healthcenters.records.kinds import Entry, classify, load_rules
from healthcenters.records.snapshot import GROUP, REFERENCE_KINDS, STATE_CODE, STATE_COUNTS_FILE
from healthcenters.records.sums import Layout, SumRule, check_rule, layout_of, parse_rules
from healthcenters.records.workbook import column_index

OUT = Path(DATA) / "records"
VALUES_FOLDER = "values"
ZIPS_FOLDER = "zips"
CENTER_KEY = re.compile(r"[0-9A-Za-z]+")
Row = list[object]
FileItem = tuple[Path, bytes]
WITHHELD_BY_CLINX = rules.WITHHELD_BY_CLINX
MARK_NAMES = (*rules.MARKS.values(), WITHHELD_BY_CLINX)
FUNDING_COLUMNS = {
    "FundingCHC": "funding_chc",
    "FundingMHC": "funding_mhc",
    "FundingHO": "funding_ho",
    "FundingPH": "funding_ph",
    "FundingMSAW": "funding_msaw",
    "FundingHP": "funding_hp",
    "FundingRPH": "funding_rph",
}
SITE_COLUMNS = {
    "SiteName": "site_name",
    "SiteType": "site_type",
    "SiteStatus": "site_status",
    "LocationType": "location_type",
    "LocationSetting": "location_setting",
    "OperationalSchedule": "operational_schedule",
    "CalendarSchedule": "calendar_schedule",
    "TotalWeeklyHoursOfOperation": "weekly_hours_as_published",
    "ServiceAreaPopulation": "service_area_population",
    "SiteOperatedBy": "operated_by",
    "SiteStreetAddress": "street",
    "SiteCity": "city",
    "SiteState": "state",
    "SiteZIPCode": "zip",
    "DataAsof": "data_as_of",
}
ZIP_FIELDS = {
    "None_UninsuredPatients": "uninsured",
    "Medicaid_CHIP_OtherPublicPatients": "medicaid_chip_other_public",
    "MedicarePatients": "medicare",
    "PrivatePatients": "private",
    "TotalNumberofPatients": "total",
}


class BuildError(RuntimeError):
    """The snapshots cannot be turned into tables without guessing."""


@dataclass
class YearData:
    """One year's snapshot.

    ``load_year`` reads the small parts, which are needed while every year is worked through.
    ``load_cells`` reads the large parts (``sites``, ``zips`` and ``tables``) and ``drop_cells``
    lets them go again, so that only one year's cells are in memory at a time.
    """

    year: int
    meta: dict[str, Any]
    entries: list[Entry]
    centers: list[dict[str, str]]
    sites: list[dict[str, str]]
    zips: list[dict[str, str]]
    columns: list[dict[str, str]]
    tables: dict[str, list[dict[str, str]]]
    verification: dict[str, Any] | None
    kinds: dict[str, tuple[str, int]] = field(default_factory=dict)
    sheet_of: dict[str, str] = field(default_factory=dict)
    letter_of: dict[str, str] = field(default_factory=dict)
    state_counts: dict[str, int] = field(default_factory=dict)


def years_present(root: Path) -> list[int]:
    """Return the years that have a snapshot, in order."""
    base = root / SNAPSHOTS / GROUP
    return sorted(int(p.name) for p in base.iterdir() if (p / "snapshot.json").exists())


def load_year(root: Path, year: int) -> YearData:
    """Load the small parts of one year's snapshot and work out the kind of each column."""
    here = root / SNAPSHOTS / GROUP / str(year)
    meta = json.loads((here / "snapshot.json").read_text(encoding="utf-8"))
    verification_path = here / "verification.json"
    verification = (
        json.loads(verification_path.read_text(encoding="utf-8"))
        if verification_path.exists()
        else None
    )
    entries = [
        Entry(
            r["uiid"],
            r["table_name"],
            r["row_number"],
            r["row_title"],
            r["column_number"],
            r["column_title"],
        )
        for r in read_csv(here / "dictionary.csv")
    ]
    data = YearData(
        year=year,
        meta=meta,
        entries=entries,
        centers=read_csv(here / "health_centers.csv"),
        sites=[],
        zips=[],
        columns=read_csv(here / "columns.csv"),
        tables={},
        verification=verification,
    )
    counts_path = here / STATE_COUNTS_FILE
    if not counts_path.exists():
        raise BuildError(f"the snapshot of {year} has no {STATE_COUNTS_FILE}; make it again")
    data.state_counts = {r["state"]: int(r["health_centers"]) for r in read_csv(counts_path)}
    kind_rules = load_rules(root / REFERENCE_KINDS)
    seen = set(meta["hrsa_small_mark_uiids"])
    for entry in entries:
        data.kinds[entry.uiid] = classify(entry, entry.uiid in seen, kind_rules)
    for column in data.columns:
        if column["sheet"] in rules.TABLE_SHEETS and column_index(column["column"]) >= 2:
            data.sheet_of[column["name"]] = column["sheet"]
            data.letter_of[column["name"]] = column["column"]
    return data


def load_cells(root: Path, data: YearData) -> None:
    """Read the large parts of a year's snapshot: its sites, ZIP code rows and table rows."""
    here = root / SNAPSHOTS / GROUP / str(data.year)
    data.sites = read_csv(here / "sites.csv")
    data.zips = read_csv(here / "zips.csv")
    data.tables = {s: read_csv(here / "tables" / f"{s}.csv") for s in rules.TABLE_SHEETS}


def drop_cells(data: YearData) -> None:
    """Let go of the large parts of a year once its files are made."""
    data.sites = []
    data.zips = []
    data.tables = {}


def split_path(folder: str, year: int, state: str) -> Path:
    """Return where the rows of one year and state of a split table are kept."""
    return OUT / folder / str(year) / f"{state}.csv"


def number_text(text: str) -> str:
    """Return the exact plain decimal for a cell that is a number, else an empty string.

    A text such as ``007`` is left without a number: the leading zero shows it is a code.
    """
    value = rules.parse_number(text)
    if value is None:
        return ""
    digits = text.lstrip("-")
    if len(digits) > 1 and digits[0] == "0" and digits[1].isdigit():
        return ""
    return rules.exact_text(value)


def value_columns(text: str) -> tuple[str, str, str]:
    """Return ``(value_as_published, number, mark)`` for a snapshot cell with text."""
    if text == WITHHELD_BY_CLINX:
        return "", "", WITHHELD_BY_CLINX
    mark = rules.mark_of(text)
    if mark:
        return text, "", mark
    return text, number_text(text), ""


def _one_read_cells(data: YearData) -> set[tuple[str, int, str]]:
    """Cells where the two reads differed, as (sheet, row, column name)."""
    if data.verification is None:
        return set()
    names = {(c["sheet"], c["column"]): c["name"] for c in data.columns}
    return {
        (d["sheet"], int(d["row"]), names.get((d["sheet"], d["column"]), ""))
        for d in data.verification["differences"]
    }


def reads_of_year(data: YearData) -> str:
    """Return ``two_reads`` for a year that was verified, else ``one_read``."""
    return "two_reads" if data.verification is not None else "one_read"


def lines_rows(years: list[YearData]) -> list[list[object]]:
    """Return the dictionary of each year, with the kind of each column."""
    rows: list[list[object]] = []
    for data in years:
        order = {u: i for i, u in enumerate(_column_order(data))}
        for entry in sorted(data.entries, key=lambda e: order.get(e.uiid, 10**9)):
            kind, rule = data.kinds[entry.uiid]
            rows.append(
                [
                    data.year,
                    entry.uiid,
                    entry.table_name,
                    data.sheet_of.get(entry.uiid, ""),
                    data.letter_of.get(entry.uiid, ""),
                    entry.row_number,
                    entry.row_title,
                    entry.column_number,
                    entry.column_title,
                    kind,
                    rule or "",
                ]
            )
    return rows


def _column_order(data: YearData) -> list[str]:
    names: list[str] = []
    for sheet in rules.TABLE_SHEETS:
        names += [c["name"] for c in data.columns if c["sheet"] == sheet][2:]
    return names


LINES_HEADER = (
    "year",
    "uiid",
    "table_name",
    "sheet",
    "sheet_column",
    "line",
    "line_title",
    "column",
    "column_title",
    "kind",
    "kind_rule",
)


def comparison_rows(years: list[YearData]) -> list[list[object]]:
    """For each UIID and pair of years: are table, line title and column title identical."""
    rows: list[list[object]] = []
    by_year = {d.year: {e.uiid: e for e in d.entries} for d in years}
    for first, second in combinations(sorted(by_year), 2):
        a, b = by_year[first], by_year[second]
        for uiid in sorted(set(a) | set(b)):
            x, y = a.get(uiid), b.get(uiid)
            if x is None or y is None:
                rows.append(
                    [uiid, first, second, _yn(x), _yn(y), "", "", "", "", "", "not_in_both"]
                )
                continue
            same = (
                x.table_name == y.table_name,
                x.row_title == y.row_title,
                x.column_title == y.column_title,
                x.row_number == y.row_number,
                x.column_number == y.column_number,
            )
            verdict = "identical" if all(same[:3]) else "different"
            rows.append([uiid, first, second, "yes", "yes", *(_yn(v) for v in same), verdict])
    return rows


def _yn(value: object) -> str:
    return "yes" if value else "no"


COMPARISON_HEADER = (
    "uiid",
    "year_a",
    "year_b",
    "in_a",
    "in_b",
    "table_same",
    "line_title_same",
    "column_title_same",
    "line_number_same",
    "column_number_same",
    "meaning",
)


def center_rows(
    years: list[YearData], site_counts: dict[int, Counter[str]]
) -> tuple[list[Row], list[str]]:
    """One row per health center and year, and the IDs whose grant number changes.

    ``site_counts`` gives, for each year, the number of site rows of each health center.
    """
    rows: list[Row] = []
    grants: dict[str, set[str]] = {}
    for data in years:
        for c in data.centers:
            key = c["BHCMISID"]
            grants.setdefault(key, set()).add(c["GrantNumber"])
            flags = [c.get(source, "") for source in FUNDING_COLUMNS]
            rows.append(
                [
                    key,
                    c["GrantNumber"],
                    data.year,
                    c["sheet_row"],
                    c["HealthCenterName"],
                    c["HealthCenterStreetAddress"],
                    c["HealthCenterOtherAddress"],
                    c["HealthCenterCity"],
                    c["HealthCenterState"],
                    c["HealthCenterZIPCode"],
                    *flags,
                    c["UrbanRuralFlag"],
                    site_counts.get(data.year, Counter())[key],
                ]
            )
    rows.sort(key=lambda r: (str(r[0]), int(str(r[2]))))
    return rows, sorted(k for k, g in grants.items() if len(g) > 1)


def check_centers(years: list[YearData]) -> None:
    """Stop if the lists of health centers cannot be turned into tables without guessing.

    A health center has one row in a year's list, and the same grant number in every year.
    Its ID names its own file, so it must be letters and digits, and no two IDs may differ only
    in capital letters.
    """
    for data in years:
        seen = Counter(c["BHCMISID"] for c in data.centers)
        twice = sorted(k for k, n in seen.items() if n > 1)
        if twice:
            raise BuildError(f"{data.year}: HealthCenterInfo lists {twice} more than once")
    _rows, changed = center_rows(years, {})
    if changed:
        raise BuildError(f"a GrantNumber changes between years for {changed}")
    keys = sorted({c["BHCMISID"] for data in years for c in data.centers})
    unsafe = [k for k in keys if CENTER_KEY.fullmatch(k) is None]
    if unsafe:
        raise BuildError(f"these IDs cannot name a file, they are not letters and digits: {unsafe}")
    folded = Counter(k.casefold() for k in keys)
    alike = [k for k in keys if folded[k.casefold()] > 1]
    if alike:
        raise BuildError(
            f"these IDs differ only in capital letters and would share a file: {alike}"
        )


CENTER_HEADER = (
    "health_center",
    "grant_number",
    "year",
    "sheet_row",
    "name_as_published",
    "street",
    "address_line_2",
    "city",
    "state",
    "zip",
    *FUNDING_COLUMNS.values(),
    "urban_rural",
    "sites",
)


@dataclass
class CenterCells:
    """The kept cells of one health center in one year, and what was noted while reading them."""

    rows: list[Row] = field(default_factory=list)
    values: dict[str, str | None] = field(default_factory=dict)
    one_read: list[str] = field(default_factory=list)
    notes: list[Row] = field(default_factory=list)
    marks: Counter[tuple[int, str, str]] = field(default_factory=Counter)


def center_cells(
    data: YearData,
    key: str,
    sheet_rows: list[tuple[str, dict[str, str]]],
    wrong: set[tuple[str, int, str]],
) -> CenterCells:
    """Return every kept value of one health center in one year, one row per UIID.

    ``sheet_rows`` holds the health center's row in each sheet that has one, and ``wrong`` the
    cells where the two reads differed.
    """
    out = CenterCells()
    reads = reads_of_year(data)
    for sheet, row in sheet_rows:
        sheet_row = int(row["sheet_row"])
        for uiid, text in row.items():
            if uiid in ("sheet_row", "BHCMISID", "GrantNumber") or text == "":
                continue
            published, number, mark = value_columns(text)
            verification = reads
            if (sheet, sheet_row, uiid) in wrong:
                verification = "one_read"
                out.one_read.append(uiid)
            out.rows.append(
                [data.year, key, uiid, sheet_row, published, number, mark, verification]
            )
            out.marks[(data.year, sheet, mark)] += 1
            out.values[uiid] = None if mark == WITHHELD_BY_CLINX else published
            if not mark and "e" in published.lower() and number:
                out.notes.append(
                    [data.year, key, uiid, "exponent_number", published, EXPONENT_NOTE]
                )
    out.rows.sort(key=lambda r: str(r[2]))
    return out


VALUES_HEADER = (
    "year",
    "health_center",
    "uiid",
    "sheet_row",
    "value_as_published",
    "number",
    "mark",
    "verification",
)
EXPONENT_NOTE = "Published with an exponent; the exact value is in the number column."
NOTES_HEADER = ("year", "health_center", "uiid", "note", "value_as_published", "explanation")


def center_status(data: YearData, key: str, present: dict[str, str]) -> list[Row]:
    """For one health center and year, say for each sheet if it holds a named row for it.

    ``present`` gives the row number of the health center's row in each sheet that has one.
    """
    rows: list[Row] = []
    for sheet in rules.TABLE_SHEETS:
        if sheet in present:
            rows.append([key, data.year, sheet, "row_present", present[sheet]])
            continue
        report = data.meta["sheets"][sheet]
        unnamed = report["unnamed_rows"]
        same = unnamed == report["centers_without_a_named_row_nationwide"]
        status = "row_withheld_unnamed" if unnamed and same else "row_absent"
        rows.append([key, data.year, sheet, status, ""])
    return rows


STATUS_HEADER = ("health_center", "year", "sheet", "status", "sheet_row")


def site_rows(data: YearData) -> list[Row]:
    """Return the kept columns of every site of a year, in the order of HRSA's site sheet."""
    rows: list[Row] = [
        [data.year, s["BHCMISID"], s["sheet_row"], *[s[c] for c in SITE_COLUMNS]]
        for s in data.sites
    ]
    rows.sort(key=lambda r: (str(r[1]), int(str(r[2]))))
    return rows


SITES_HEADER = ("year", "health_center", "sheet_row", *SITE_COLUMNS.values())


def zip_rows(data: YearData) -> list[Row]:
    """Return the ZIP code rows of a year, in the order of HRSA's ZIP code sheet."""
    rows: list[Row] = []
    for z in data.zips:
        cells: list[object] = []
        for source in ZIP_FIELDS:
            published, _number, mark = value_columns(z[source]) if z[source] else ("", "", "")
            cells += [published, mark]
        rows.append(
            [data.year, z["BHCMISID"], z["sheet_row"], z["ZipCode"], z["ZipCodeType"], *cells]
        )
    rows.sort(key=lambda r: (str(r[1]), int(str(r[2]))))
    return rows


ZIPS_HEADER = (
    "year",
    "health_center",
    "sheet_row",
    "zip",
    "zip_type",
    *[
        name
        for field_name in ZIP_FIELDS.values()
        for name in (f"{field_name}_as_published", f"{field_name}_mark")
    ],
)


def verification_rows(years: list[YearData]) -> list[list[object]]:
    """Cells compared and agreed per year and sheet, for the years that were verified."""
    rows: list[list[object]] = []
    for data in years:
        if data.verification is None:
            continue
        for sheet, c in sorted(data.verification["sheets"].items()):
            rows.append(
                [
                    data.year,
                    sheet,
                    c["cells_compared"],
                    c["cells_agreed"],
                    c["cells_compared"] - c["cells_agreed"],
                    c["withheld_by_clinx_confirmed"],
                    c["withheld_by_clinx_not_confirmed"],
                ]
            )
    return rows


VERIFICATION_HEADER = (
    "year",
    "sheet",
    "cells_compared",
    "cells_agreed",
    "cells_differing",
    "withheld_by_clinx_confirmed",
    "withheld_by_clinx_not_confirmed",
)


COVERAGE_HEADER = ("year", "state", "health_centers", "covered", "verification")
COVERAGE_NOTE = (
    "For each year and each state or territory code in the HealthCenterInfo sheet of HRSA's "
    "workbook: the number of health centers HRSA lists there, and whether the records in this "
    "folder cover that state. Nothing else is kept about a health center in a state that is "
    "not covered."
)


def _state_count_reads(data: YearData) -> dict[str, str]:
    """Say for each state of a year whether its count was read twice with the same result."""
    checked = data.verification is not None and "state_counts" in data.verification
    differing: set[str] = set()
    if data.verification is not None and checked:
        differing = {str(d["state"]) for d in data.verification["state_count_differences"]}
    return {
        state: "two_reads" if checked and state not in differing else "one_read"
        for state in data.state_counts
    }


def coverage_rows(years: list[YearData]) -> list[list[object]]:
    """One row per year and state code: the health centers HRSA lists there, and if covered.

    The rows are in the order of year and state code. For a covered state the count must
    equal the number of health centers the snapshot kept for it.
    """
    rows: list[list[object]] = []
    for data in years:
        covered = set(data.meta["states_kept"])
        kept = Counter(c["HealthCenterState"] for c in data.centers)
        for state in sorted(covered | set(kept)):
            if kept.get(state, 0) != data.state_counts.get(state, 0) or state not in covered:
                raise BuildError(
                    f"{data.year}: the snapshot keeps {kept.get(state, 0)} health center(s) "
                    f"of {state} and its state count says {data.state_counts.get(state, 0)}"
                )
        reads = _state_count_reads(data)
        for state, count in sorted(data.state_counts.items()):
            rows.append([data.year, state, count, _yn(state in covered), reads[state]])
    return rows


def coverage_document(years: list[YearData], rows: list[list[object]]) -> dict[str, object]:
    """Return the coverage file as a document: the rows, and the totals of each year."""
    totals: dict[str, dict[str, int]] = {}
    for data in years:
        covered = set(data.meta["states_kept"])
        totals[str(data.year)] = {
            "state_codes": len(data.state_counts),
            "state_codes_covered": len(covered & set(data.state_counts)),
            "health_centers": sum(data.state_counts.values()),
            "health_centers_in_covered_states": sum(
                n for state, n in data.state_counts.items() if state in covered
            ),
        }
    return {
        "note": COVERAGE_NOTE,
        "years": [d.year for d in years],
        "latest_year": years[-1].year,
        "covered_states": sorted(years[-1].meta["states_kept"]),
        "totals": totals,
        "rows": _table_for_json(COVERAGE_HEADER, rows),
    }


RULES_HEADER = ("year", "table_name", "direction", "total", "title", "parts", "status", "reason")
DIFFERENCES_HEADER = (
    "year",
    "health_center",
    "table_name",
    "total_uiid",
    "total_as_published",
    "part_uiids",
    "parts_as_published",
    "sum_of_parts_calculated_by_clinx",
)


def sum_rules_of(data: YearData) -> tuple[list[Row], list[SumRule], Layout]:
    """Return the sums a year's titles state: the rows that list them, and those to check."""
    found = parse_rules(data.year, data.entries)
    rows: list[Row] = [
        [
            data.year,
            rule.table_name,
            rule.direction,
            rule.total,
            rule.title,
            ";".join(rule.parts),
            rule.status,
            rule.reason,
        ]
        for rule in found
    ]
    return rows, [r for r in found if r.status == "checked"], layout_of(data.entries)


def center_sums(
    data: YearData,
    key: str,
    sheet_rows: list[tuple[str, dict[str, str]]],
    checked: list[SumRule],
    layout: Layout,
) -> tuple[int, list[Row]]:
    """Check the stated sums on one health center's rows of one year.

    Return how many sums could be checked and a row for each that does not add up.
    """
    cells: dict[str, str] = {}
    for _sheet, row in sheet_rows:
        cells.update({k: v for k, v in row.items() if v != ""})
    done = 0
    differences: list[Row] = []
    for rule in checked:
        count, found = check_rule(rule, layout, cells)
        done += count
        differences += [
            [
                data.year,
                key,
                rule.table_name,
                d.total_uiid,
                d.total_text,
                ";".join(d.part_uiids),
                ";".join(d.part_texts),
                rules.exact_text(d.calculated),
            ]
            for d in found
        ]
    return done, differences


def _table_for_json(header: tuple[str, ...], rows: list[list[object]]) -> list[dict[str, object]]:
    return [dict(zip(header, row, strict=True)) for row in rows]


@dataclass
class Gathered:
    """What the years add to the tables that are written whole, gathered one year at a time.

    ``packed`` holds, for each health center and year, that year's part of the health center's
    own file as compressed text. It is opened again only when the file is written.
    """

    sites: list[Row] = field(default_factory=list)
    status: list[Row] = field(default_factory=list)
    notes: list[Row] = field(default_factory=list)
    rule_rows: list[Row] = field(default_factory=list)
    differences: list[Row] = field(default_factory=list)
    sum_counts: dict[str, dict[str, int]] = field(default_factory=dict)
    marks: Counter[tuple[int, str, str]] = field(default_factory=Counter)
    site_counts: dict[int, Counter[str]] = field(default_factory=dict)
    packed: dict[str, dict[int, bytes]] = field(default_factory=dict)


@dataclass
class YearWork:
    """One year's cells sorted by health center, and the sums its titles state."""

    data: YearData
    wrong: set[tuple[str, int, str]]
    tables: dict[str, list[tuple[str, dict[str, str]]]]
    sites: dict[str, list[Row]]
    zips: dict[str, list[Row]]
    checked: list[SumRule]
    layout: Layout


def _pack(entry: dict[str, object]) -> bytes:
    return zlib.compress(json.dumps(entry, ensure_ascii=False).encode("utf-8"), 1)


def _unpack(packed: bytes) -> dict[str, object]:
    entry: dict[str, object] = json.loads(zlib.decompress(packed).decode("utf-8"))
    return entry


def _by_center(rows: list[Row]) -> dict[str, list[Row]]:
    """Sort rows by the health center in their second cell, keeping their order."""
    found: dict[str, list[Row]] = {}
    for row in rows:
        found.setdefault(str(row[1]), []).append(row)
    return found


def _table_rows_by_center(data: YearData) -> dict[str, list[tuple[str, dict[str, str]]]]:
    """Return each health center's row in each sheet. A second row in one sheet stops the build."""
    found: dict[str, list[tuple[str, dict[str, str]]]] = {}
    for sheet, rows in data.tables.items():
        seen: set[str] = set()
        for row in rows:
            key = row["BHCMISID"]
            if key in seen:
                raise BuildError(f"{data.year}: {sheet} has two rows for {key}")
            seen.add(key)
            found.setdefault(key, []).append((sheet, row))
    return found


def year_work(data: YearData, gathered: Gathered) -> YearWork:
    """Sort a year's loaded cells by health center and read the sums its titles state.

    Every row must belong to a health center in the year's list; otherwise the build stops,
    because the row would be in no file.
    """
    work = YearWork(
        data=data,
        wrong=_one_read_cells(data),
        tables=_table_rows_by_center(data),
        sites=_by_center(site_rows(data)),
        zips=_by_center(zip_rows(data)),
        checked=[],
        layout=layout_of(data.entries),
    )
    listed = {c["BHCMISID"] for c in data.centers}
    strays = sorted((set(work.tables) | set(work.sites) | set(work.zips)) - listed)
    if strays:
        raise BuildError(f"{data.year}: rows of {strays} are in no state's list of health centers")
    rule_rows, work.checked, work.layout = sum_rules_of(data)
    gathered.rule_rows += rule_rows
    gathered.sum_counts[str(data.year)] = {
        "rules_read": len(work.checked),
        "sums_checked": 0,
        "differences": 0,
    }
    gathered.site_counts[data.year] = Counter({k: len(v) for k, v in work.sites.items()})
    return work


def center_year(
    work: YearWork, center: dict[str, str], gathered: Gathered
) -> tuple[list[Row], list[Row]]:
    """Work through one health center in one year.

    Return its value rows and its ZIP code rows, and gather what the other tables and the
    health center's own file need.
    """
    data = work.data
    key = center["BHCMISID"]
    sheet_rows = work.tables.get(key, [])
    cells = center_cells(data, key, sheet_rows, work.wrong)
    status = center_status(data, key, {sheet: row["sheet_row"] for sheet, row in sheet_rows})
    sites = work.sites.get(key, [])
    zips = work.zips.get(key, [])
    done, differences = center_sums(data, key, sheet_rows, work.checked, work.layout)
    counts = gathered.sum_counts[str(data.year)]
    counts["sums_checked"] += done
    counts["differences"] += len(differences)
    gathered.differences += differences
    gathered.sites += sites
    gathered.status += status
    gathered.notes += cells.notes
    gathered.marks.update(cells.marks)
    entry: dict[str, object] = {
        "source": {
            "file": data.meta["source"]["file"],
            "report_last_refreshed": data.meta["cover_sheet"]["facts"]["DateOfLastReportRefresh"],
        },
        "health_center": {
            "sheet_row": int(center["sheet_row"]),
            **{h: center[h] for h in rules.INFO_KEEP if h in center and h != "BHCMISID"},
        },
        "reads": reads_of_year(data),
        "one_read_cells": sorted(cells.one_read),
        "values": dict(sorted(cells.values.items())),
        "sites": {"columns": list(SITES_HEADER[2:]), "rows": [row[2:] for row in sites]},
        "zip_codes": {"columns": list(ZIPS_HEADER[2:]), "rows": [row[2:] for row in zips]},
        "tables": {
            str(sheet): {"status": state, "sheet_row": sheet_row if sheet_row != "" else None}
            for _key, _year, sheet, state, sheet_row in status
        },
    }
    gathered.packed.setdefault(key, {})[data.year] = _pack(entry)
    return cells.rows, zips


def year_files(data: YearData, gathered: Gathered) -> Iterator[FileItem]:
    """Yield a year's value files and ZIP code files, one state at a time.

    The year's cells must be loaded. What the other tables need from the year is gathered.
    """
    work = year_work(data, gathered)
    by_state: dict[str, list[dict[str, str]]] = {}
    for center in data.centers:
        by_state.setdefault(center["HealthCenterState"], []).append(center)
    for state in sorted(by_state):
        if STATE_CODE.fullmatch(state) is None:
            raise BuildError(f"{data.year}: the state text {state!r} is not two capital letters")
        values: list[Row] = []
        zips: list[Row] = []
        for center in sorted(by_state[state], key=lambda c: c["BHCMISID"]):
            value_rows, zip_code_rows = center_year(work, center, gathered)
            values += value_rows
            zips += zip_code_rows
        yield split_path(VALUES_FOLDER, data.year, state), csv_bytes(VALUES_HEADER, values)
        yield split_path(ZIPS_FOLDER, data.year, state), csv_bytes(ZIPS_HEADER, zips)


def whole_tables(
    years: list[YearData], coverage: list[Row], gathered: Gathered
) -> Iterator[FileItem]:
    """Yield the tables that are one file each, once every year has been gathered."""
    centers, _changed = center_rows(years, gathered.site_counts)
    lines = lines_rows(years)
    gathered.sites.sort(key=lambda r: (str(r[1]), int(str(r[0])), int(str(r[2]))))
    gathered.status.sort(
        key=lambda r: (str(r[0]), int(str(r[1])), rules.TABLE_SHEETS.index(str(r[2])))
    )
    gathered.notes.sort(key=lambda r: (str(r[1]), int(str(r[0])), str(r[2])))
    gathered.differences.sort(key=lambda r: (str(r[1]), int(str(r[0])), str(r[3])))
    yield OUT / "health-centers.csv", csv_bytes(CENTER_HEADER, centers)
    yield OUT / "health-centers.json", json_bytes(_table_for_json(CENTER_HEADER, centers))
    yield OUT / "lines.csv", csv_bytes(LINES_HEADER, lines)
    yield OUT / "lines.json", json_bytes(_table_for_json(LINES_HEADER, lines))
    yield OUT / "sites.csv", csv_bytes(SITES_HEADER, gathered.sites)
    yield OUT / "table_status.csv", csv_bytes(STATUS_HEADER, gathered.status)
    yield OUT / "line_comparison.csv", csv_bytes(COMPARISON_HEADER, comparison_rows(years))
    yield OUT / "notes.csv", csv_bytes(NOTES_HEADER, gathered.notes)
    yield OUT / "verification.csv", csv_bytes(VERIFICATION_HEADER, verification_rows(years))
    yield OUT / "sum_rules.csv", csv_bytes(RULES_HEADER, gathered.rule_rows)
    yield OUT / "differences.csv", csv_bytes(DIFFERENCES_HEADER, gathered.differences)
    yield OUT / "coverage.csv", csv_bytes(COVERAGE_HEADER, coverage)
    yield OUT / "coverage.json", json_bytes(coverage_document(years, coverage))


def center_documents(years: list[YearData], gathered: Gathered) -> Iterator[FileItem]:
    """Yield each health center's own file, made from its part of every year."""
    grants: dict[str, str] = {}
    for data in years:
        for center in data.centers:
            grants.setdefault(center["BHCMISID"], center["GrantNumber"])
    for key in sorted(gathered.packed):
        document = {
            "key": key,
            "grant_number": grants[key],
            "marks": {**rules.MARKS, WITHHELD_BY_CLINX: WITHHELD_BY_CLINX},
            "years": {
                str(year): _unpack(packed) for year, packed in gathered.packed.pop(key).items()
            },
        }
        yield OUT / "centers" / f"{key}.json", json_bytes(document)


def _index(years: list[YearData], gathered: Gathered, sizes: dict[Path, int]) -> dict[str, object]:
    latest = years[-1]
    centers = sorted(
        {
            c["BHCMISID"]: {
                "key": c["BHCMISID"],
                "name": c["HealthCenterName"],
                "state": c["HealthCenterState"],
            }
            for data in years
            for c in data.centers
        }.values(),
        key=lambda c: c["key"],
    )
    tables: dict[str, dict[str, dict[str, int]]] = {}
    for (year, sheet, mark), n in sorted(gathered.marks.items()):
        entry = tables.setdefault(str(year), {}).setdefault(
            sheet, {"values": 0, "no_value_mark": 0, **dict.fromkeys(MARK_NAMES, 0)}
        )
        entry["values"] += n
        if mark:
            entry[mark] += n
        else:
            entry["no_value_mark"] += n
    return {
        "years": [d.year for d in years],
        "latest_year": latest.year,
        "states": latest.meta["states_kept"],
        "health_centers": centers,
        "tables": tables,
        "reads": {str(d.year): reads_of_year(d) for d in years},
        "sum_checks": gathered.sum_counts,
        "files": {path.relative_to(OUT).as_posix(): size for path, size in sorted(sizes.items())},
        "files_note": FILES_NOTE,
    }


FILES_NOTE = (
    "Sizes in bytes of every other file in this folder. The value cells are in "
    "values/<year>/<state>.csv and the ZIP code rows in zips/<year>/<state>.csv, where the "
    "state is the one HRSA lists the health center in for that year."
)


def _all_but_the_index(
    root: Path, years: list[YearData], coverage: list[Row], gathered: Gathered
) -> Iterator[FileItem]:
    for data in years:
        load_cells(root, data)
        yield from year_files(data, gathered)
        drop_cells(data)
    yield from whole_tables(years, coverage, gathered)
    yield from center_documents(years, gathered)


def build_files(root: Path) -> Iterator[FileItem]:
    """Yield every file of ``data/records/`` (relative path and bytes), one at a time.

    The lists of health centers and the state counts are checked before the first file is
    made. ``index.json`` comes last, because it lists the size of every other file. A file
    larger than ``MAX_FILE_BYTES`` stops the build.
    """
    years = [load_year(root, y) for y in years_present(root)]
    if not years:
        raise BuildError("there is no snapshot to build from")
    check_centers(years)
    coverage = coverage_rows(years)
    gathered = Gathered()
    sizes: dict[Path, int] = {}
    for path, content in _all_but_the_index(root, years, coverage, gathered):
        if len(content) > MAX_FILE_BYTES:
            raise BuildError(
                f"{path} would be {len(content)} bytes; no file may be larger than {MAX_FILE_BYTES}"
            )
        if path in sizes:
            raise BuildError(f"{path} would be made twice")
        sizes[path] = len(content)
        yield path, content
    yield OUT / "index.json", json_bytes(_index(years, gathered, sizes))


def write_all(root: Path) -> tuple[int, int]:
    """Write ``data/records/``. Return (files written, files left as they were).

    A file that is no longer part of the tables is removed, and so is a folder left empty.
    """
    written = 0
    expected: set[Path] = set()
    for path, content in build_files(root):
        written += write_if_changed(root / path, content)
        expected.add(root / path)
    found = sorted((root / OUT).rglob("*"), reverse=True)
    for stale in found:
        if stale.is_file() and stale not in expected:
            stale.unlink()
    for folder in found:
        if folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()
    return written, len(expected) - written


def check_all(root: Path) -> list[str]:
    """Rebuild one file at a time and return the files on disk that differ, are missing or extra."""
    problems: list[str] = []
    expected: set[Path] = set()
    for path, content in build_files(root):
        target = root / path
        expected.add(target)
        if not target.exists():
            problems.append(f"missing: {path}")
        elif target.read_bytes() != content:
            problems.append(f"differs: {path}")
    for found in sorted((root / OUT).rglob("*")):
        if found.is_file() and found not in expected:
            problems.append(f"extra: {found.relative_to(root)}")
    return sorted(problems)
