"""Build the data tables in ``data/records/`` from the snapshots and the reference lists.

Nothing here reads the downloaded workbooks. The same snapshots always give the same bytes:
every table is written through ``healthcenters.common``, rows are sorted by the key stated on
each table, and no time of run appears in any file.

Row order, table by table:

``health-centers.csv``  health_center, year
``lines.csv``           year, then the order of the columns in HRSA's sheet
``values.csv``          health_center, year, uiid
``sites.csv``           health_center, year, row in HRSA's site sheet
``zips.csv``            health_center, year, row in HRSA's ZIP sheet
``table_status.csv``    health_center, year, sheet
``line_comparison.csv`` first year, second year, uiid
``coverage.csv``        year, state code
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from itertools import combinations
from pathlib import Path
from typing import Any

from healthcenters.common import DATA, SNAPSHOTS, csv_bytes, json_bytes, read_csv, write_if_changed
from healthcenters.records import rules
from healthcenters.records.kinds import Entry, classify, load_rules
from healthcenters.records.snapshot import GROUP, REFERENCE_KINDS, STATE_COUNTS_FILE
from healthcenters.records.sums import check_rule, layout_of, parse_rules
from healthcenters.records.workbook import column_index

OUT = Path(DATA) / "records"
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
    """One year's snapshot, loaded."""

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
    """Load one year's snapshot and work out the kind of each column."""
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
        sites=read_csv(here / "sites.csv"),
        zips=read_csv(here / "zips.csv"),
        columns=read_csv(here / "columns.csv"),
        tables={s: read_csv(here / "tables" / f"{s}.csv") for s in rules.TABLE_SHEETS},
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


def center_rows(years: list[YearData]) -> tuple[list[list[object]], list[str]]:
    """One row per health center and year, and notes on IDs that change."""
    rows: list[list[object]] = []
    notes: list[str] = []
    grants: dict[str, set[str]] = {}
    for data in years:
        site_counts = Counter(s["BHCMISID"] for s in data.sites)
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
                    site_counts[key],
                ]
            )
    rows.sort(key=lambda r: (str(r[0]), int(str(r[2]))))
    notes = sorted(k for k, g in grants.items() if len(g) > 1)
    return rows, notes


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
class Values:
    """Every value row, plus counts and notes gathered while making them."""

    rows: list[list[object]] = field(default_factory=list)
    marks: Counter[tuple[int, str, str]] = field(default_factory=Counter)
    notes: list[list[object]] = field(default_factory=list)
    by_center: dict[str, dict[int, dict[str, str | None]]] = field(default_factory=dict)
    one_read: dict[str, dict[int, list[str]]] = field(default_factory=dict)


def value_rows(years: list[YearData]) -> Values:
    """Every kept value of every table, one row per health center, year and UIID."""
    out = Values()
    for data in years:
        wrong = _one_read_cells(data)
        reads = reads_of_year(data)
        for sheet, rows in data.tables.items():
            for row in rows:
                key = row["BHCMISID"]
                sheet_row = int(row["sheet_row"])
                for uiid, text in row.items():
                    if uiid in ("sheet_row", "BHCMISID", "GrantNumber") or text == "":
                        continue
                    published, number, mark = value_columns(text)
                    verification = reads
                    if (sheet, sheet_row, uiid) in wrong:
                        verification = "one_read"
                        out.one_read.setdefault(key, {}).setdefault(data.year, []).append(uiid)
                    out.rows.append(
                        [data.year, key, uiid, sheet_row, published, number, mark, verification]
                    )
                    out.marks[(data.year, sheet, mark)] += 1
                    out.by_center.setdefault(key, {}).setdefault(data.year, {})[uiid] = (
                        None if mark == WITHHELD_BY_CLINX else published
                    )
                    if not mark and "e" in published.lower() and number:
                        out.notes.append(
                            [
                                data.year,
                                key,
                                uiid,
                                "exponent_number",
                                published,
                                EXPONENT_NOTE,
                            ]
                        )
    out.rows.sort(key=lambda r: (str(r[1]), int(str(r[0])), str(r[2])))
    out.notes.sort(key=lambda r: (str(r[1]), int(str(r[0])), str(r[2])))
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


def status_rows(years: list[YearData]) -> list[list[object]]:
    """For each health center, year and sheet: does the sheet hold a named row for it."""
    rows: list[list[object]] = []
    for data in years:
        present = {
            (sheet, r["BHCMISID"]): r["sheet_row"] for sheet, t in data.tables.items() for r in t
        }
        for c in data.centers:
            key = c["BHCMISID"]
            for sheet in rules.TABLE_SHEETS:
                if (sheet, key) in present:
                    rows.append([key, data.year, sheet, "row_present", present[(sheet, key)]])
                    continue
                report = data.meta["sheets"][sheet]
                unnamed = report["unnamed_rows"]
                same = unnamed == report["centers_without_a_named_row_nationwide"]
                status = "row_withheld_unnamed" if unnamed and same else "row_absent"
                rows.append([key, data.year, sheet, status, ""])
    rows.sort(key=lambda r: (str(r[0]), int(str(r[1])), rules.TABLE_SHEETS.index(str(r[2]))))
    return rows


STATUS_HEADER = ("health_center", "year", "sheet", "status", "sheet_row")


def site_rows(years: list[YearData]) -> list[list[object]]:
    """Return the kept columns of every site of every kept health center."""
    rows: list[list[object]] = []
    for data in years:
        for s in data.sites:
            rows.append([data.year, s["BHCMISID"], s["sheet_row"], *[s[c] for c in SITE_COLUMNS]])
    rows.sort(key=lambda r: (str(r[1]), int(str(r[0])), int(str(r[2]))))
    return rows


SITES_HEADER = ("year", "health_center", "sheet_row", *SITE_COLUMNS.values())


def zip_rows(years: list[YearData]) -> list[list[object]]:
    """Return the ZIP code rows of every kept health center."""
    rows: list[list[object]] = []
    for data in years:
        for z in data.zips:
            cells: list[object] = []
            for source in ZIP_FIELDS:
                published, _number, mark = value_columns(z[source]) if z[source] else ("", "", "")
                cells += [published, mark]
            rows.append(
                [data.year, z["BHCMISID"], z["sheet_row"], z["ZipCode"], z["ZipCodeType"], *cells]
            )
    rows.sort(key=lambda r: (str(r[1]), int(str(r[0])), int(str(r[2]))))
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


def sum_tables(
    years: list[YearData],
) -> tuple[list[list[object]], list[list[object]], dict[str, dict[str, int]]]:
    """Return the sums read from line titles, those that do not add up, and counts per year."""
    rule_rows: list[list[object]] = []
    differences: list[list[object]] = []
    counts: dict[str, dict[str, int]] = {}
    for data in years:
        layout = layout_of(data.entries)
        rules_of_year = parse_rules(data.year, data.entries)
        for rule in rules_of_year:
            rule_rows.append(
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
            )
        checked = [r for r in rules_of_year if r.status == "checked"]
        cells: dict[str, dict[str, str]] = {}
        for rows in data.tables.values():
            for row in rows:
                cells.setdefault(row["BHCMISID"], {}).update(
                    {k: v for k, v in row.items() if v != ""}
                )
        counts[str(data.year)] = {"rules_read": len(checked), "sums_checked": 0, "differences": 0}
        for key, row_cells in cells.items():
            for rule in checked:
                done, found = check_rule(rule, layout, row_cells)
                counts[str(data.year)]["sums_checked"] += done
                counts[str(data.year)]["differences"] += len(found)
                for d in found:
                    differences.append(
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
                    )
    differences.sort(key=lambda r: (str(r[1]), int(str(r[0])), str(r[3])))
    return rule_rows, differences, counts


def _table_for_json(header: tuple[str, ...], rows: list[list[object]]) -> list[dict[str, object]]:
    return [dict(zip(header, row, strict=True)) for row in rows]


def build_all(root: Path) -> dict[Path, bytes]:
    """Return every file of ``data/records/`` (relative path to bytes)."""
    years = [load_year(root, y) for y in years_present(root)]
    if not years:
        raise BuildError("there is no snapshot to build from")
    files: dict[Path, bytes] = {}
    centers, changed_grants = center_rows(years)
    if changed_grants:
        raise BuildError(f"a GrantNumber changes between years for {changed_grants}")
    lines = lines_rows(years)
    values = value_rows(years)
    sites = site_rows(years)
    zips = zip_rows(years)
    status = status_rows(years)
    comparison = comparison_rows(years)
    verification = verification_rows(years)

    files[OUT / "health-centers.csv"] = csv_bytes(CENTER_HEADER, centers)
    files[OUT / "health-centers.json"] = json_bytes(_table_for_json(CENTER_HEADER, centers))
    files[OUT / "lines.csv"] = csv_bytes(LINES_HEADER, lines)
    files[OUT / "lines.json"] = json_bytes(_table_for_json(LINES_HEADER, lines))
    files[OUT / "values.csv"] = csv_bytes(VALUES_HEADER, values.rows)
    files[OUT / "sites.csv"] = csv_bytes(SITES_HEADER, sites)
    files[OUT / "zips.csv"] = csv_bytes(ZIPS_HEADER, zips)
    files[OUT / "table_status.csv"] = csv_bytes(STATUS_HEADER, status)
    files[OUT / "line_comparison.csv"] = csv_bytes(COMPARISON_HEADER, comparison)
    files[OUT / "notes.csv"] = csv_bytes(NOTES_HEADER, values.notes)
    files[OUT / "verification.csv"] = csv_bytes(VERIFICATION_HEADER, verification)
    rule_rows, difference_rows, sum_counts = sum_tables(years)
    files[OUT / "sum_rules.csv"] = csv_bytes(RULES_HEADER, rule_rows)
    files[OUT / "differences.csv"] = csv_bytes(DIFFERENCES_HEADER, difference_rows)
    coverage = coverage_rows(years)
    files[OUT / "coverage.csv"] = csv_bytes(COVERAGE_HEADER, coverage)
    files[OUT / "coverage.json"] = json_bytes(coverage_document(years, coverage))
    for key, document in _center_documents(years, values, sites, zips, status).items():
        files[OUT / "centers" / f"{key}.json"] = json_bytes(document)
    files[OUT / "index.json"] = json_bytes(_index(years, values, files, sum_counts))
    return files


def _center_documents(
    years: list[YearData],
    values: Values,
    sites: list[list[object]],
    zips: list[list[object]],
    status: list[list[object]],
) -> dict[str, dict[str, object]]:
    documents: dict[str, dict[str, object]] = {}
    for data in years:
        for c in data.centers:
            key = c["BHCMISID"]
            document = documents.setdefault(
                key,
                {
                    "key": key,
                    "grant_number": c["GrantNumber"],
                    "marks": {**rules.MARKS, WITHHELD_BY_CLINX: WITHHELD_BY_CLINX},
                    "years": {},
                },
            )
            year_entry: dict[str, object] = {
                "source": {
                    "file": data.meta["source"]["file"],
                    "report_last_refreshed": data.meta["cover_sheet"]["facts"][
                        "DateOfLastReportRefresh"
                    ],
                },
                "health_center": {
                    "sheet_row": int(c["sheet_row"]),
                    **{h: c[h] for h in rules.INFO_KEEP if h in c and h != "BHCMISID"},
                },
                "reads": reads_of_year(data),
                "one_read_cells": sorted(values.one_read.get(key, {}).get(data.year, [])),
                "values": dict(sorted(values.by_center.get(key, {}).get(data.year, {}).items())),
            }
            years_map = document["years"]
            assert isinstance(years_map, dict)  # noqa: S101 - narrows the type for the checker
            years_map[str(data.year)] = year_entry
    _attach_listings(documents, sites, zips, status)
    return documents


def _attach_listings(
    documents: dict[str, dict[str, object]],
    sites: list[list[object]],
    zips: list[list[object]],
    status: list[list[object]],
) -> None:
    def entry(key: str, year: str) -> dict[str, Any]:
        years_map = documents[key]["years"]
        assert isinstance(years_map, dict)  # noqa: S101
        found: dict[str, Any] = years_map[year]
        return found

    site_by: dict[tuple[str, str], list[list[object]]] = {}
    for row in sites:
        site_by.setdefault((str(row[1]), str(row[0])), []).append(row[2:])
    zip_by: dict[tuple[str, str], list[list[object]]] = {}
    for row in zips:
        zip_by.setdefault((str(row[1]), str(row[0])), []).append(row[2:])
    for key, document in documents.items():
        years_map = document["years"]
        assert isinstance(years_map, dict)  # noqa: S101
        for year in years_map:
            e = entry(key, str(year))
            e["sites"] = {"columns": list(SITES_HEADER[2:]), "rows": site_by.get((key, year), [])}
            e["zip_codes"] = {"columns": list(ZIPS_HEADER[2:]), "rows": zip_by.get((key, year), [])}
            e["tables"] = {}
    for center, year_number, sheet, state, sheet_row in status:
        entry(str(center), str(year_number))["tables"][sheet] = {
            "status": state,
            "sheet_row": sheet_row if sheet_row != "" else None,
        }


def _index(
    years: list[YearData],
    values: Values,
    files: dict[Path, bytes],
    sum_counts: dict[str, dict[str, int]],
) -> dict[str, object]:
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
    for (year, sheet, mark), n in sorted(values.marks.items()):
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
        "sum_checks": sum_counts,
        "files": {
            str(path.relative_to(OUT)): len(content) for path, content in sorted(files.items())
        },
        "files_note": "Sizes in bytes of every other file in this folder.",
    }


def write_all(root: Path) -> tuple[int, int]:
    """Write ``data/records/``. Return (files written, files left as they were)."""
    files = build_all(root)
    written = sum(write_if_changed(root / p, c) for p, c in files.items())
    expected = {root / p for p in files}
    for stale in (root / OUT).rglob("*"):
        if stale.is_file() and stale not in expected:
            stale.unlink()
    return written, len(files) - written


def check_all(root: Path) -> list[str]:
    """Rebuild in memory and return the files on disk that differ, are missing or are extra."""
    files = build_all(root)
    problems: list[str] = []
    for path, content in sorted(files.items()):
        target = root / path
        if not target.exists():
            problems.append(f"missing: {path}")
        elif target.read_bytes() != content:
            problems.append(f"differs: {path}")
    expected = {root / p for p in files}
    for found in sorted((root / OUT).rglob("*")):
        if found.is_file() and found not in expected:
            problems.append(f"extra: {found.relative_to(root)}")
    return problems
