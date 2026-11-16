"""Make the snapshot of one year: the small part of HRSA's workbook that this part keeps.

The snapshot is written to ``snapshots/uds/<year>/`` and is the only thing the data tables are
built from. The rule is to keep only what is on the list in ``rules.py``. Everything else is
dropped when the workbook is read; a field the program does not know is dropped and counted by
name. A project director's name, phone, fax and email are in the workbook's HealthCenterInfo
sheet; those columns are never copied, and the reader keeps no reference to their cells.

What is written for a year:

``snapshot.json``      where the file came from, the cover sheet, counts, and what was dropped
``dictionary.csv``     HRSA's own dictionary of the year (UIIDInfo), whole
``columns.csv``        every column of every kept sheet: its letter, name, and kept or dropped
``health_centers.csv`` the kept columns of HealthCenterInfo, for health centers in listed states
``sites.csv``          the kept columns of HealthCenterSiteInfo for those health centers
``zips.csv``           HealthCenterZipCodes rows for those health centers
``tables/<Sheet>.csv`` each base table sheet, one row per health center, cells as published
``state_counts.csv``   for every state code in HealthCenterInfo, how many health centers HRSA
                       lists there. A code and a count, nothing else about those health centers.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path

from healthcenters.common import (
    MANIFEST,
    MAX_FILE_BYTES,
    RAW,
    SNAPSHOTS,
    csv_bytes,
    json_bytes,
    read_csv,
    sha256_file,
    write_if_changed,
)
from healthcenters.records import rules
from healthcenters.records.kinds import NUMERIC_KINDS, Entry, classify, load_rules
from healthcenters.records.workbook import Cell, Row, Workbook, column_letters
from healthcenters.sources import UDS

GROUP = "uds"
REFERENCE_STATES = "reference/records/states.csv"
REFERENCE_KINDS = "reference/records/kinds.csv"
WITHHELD_TOKEN = rules.WITHHELD_BY_CLINX
MARK_STATEMENTS = ('"-" represents', '"--" represents', '"---" represents')
STATE_CODE = re.compile(r"[A-Z]{2}")
STATE_COUNTS_FILE = "state_counts.csv"
STATE_COUNTS_HEADER = ("state", "health_centers")


class SnapshotError(RuntimeError):
    """The workbook cannot be read without guessing, so no snapshot is made from it."""


def snapshot_dir(root: Path, year: int) -> Path:
    """Return the folder that holds a year's snapshot."""
    return root / SNAPSHOTS / GROUP / str(year)


def read_states(root: Path) -> list[str]:
    """Read the list of states whose health centers are kept."""
    return sorted(r["state"].strip().upper() for r in read_csv(root / REFERENCE_STATES))


def _text(row: Row, index: int) -> str:
    cell = row[index] if index < len(row) else None
    return "" if cell is None else cell.text


def _header(row: Row) -> list[str]:
    return [("" if cell is None else cell.text) for cell in row]


@dataclass
class Listing:
    """One listing sheet (health centers, sites or ZIP codes) after the keep list is applied."""

    kept_header: list[str]
    rows: list[tuple[int, list[str]]]
    dropped: Counter[str] = field(default_factory=Counter)
    unknown: list[str] = field(default_factory=list)
    columns: list[tuple[str, str, str, str]] = field(default_factory=list)
    rows_in_file: int = 0
    state_counts: Counter[str] = field(default_factory=Counter)


def _classify_columns(
    header: list[str], keep: tuple[str, ...]
) -> tuple[list[int], list[tuple[str, str, str, str]], list[str]]:
    kept_index: list[int] = []
    columns: list[tuple[str, str, str, str]] = []
    unknown: list[str] = []
    for i, name in enumerate(header):
        letter = column_letters(i)
        if name in keep:
            kept_index.append(i)
            columns.append((letter, name, "kept", ""))
        elif name in rules.DROPPED_COLUMN_REASONS:
            columns.append((letter, name, "dropped", rules.DROPPED_COLUMN_REASONS[name]))
        elif rules.is_person_column(name):
            columns.append((letter, name, "dropped", "named like a person's detail"))
        else:
            unknown.append(name)
            columns.append((letter, name, "dropped", "not on the list"))
    return kept_index, columns, unknown


def read_listing(
    wb: Workbook,
    sheet: str,
    keep: tuple[str, ...],
    wanted: Callable[[str, str], bool],
) -> Listing:
    """Read a listing sheet, keeping the listed columns of the rows ``wanted`` accepts.

    ``wanted`` is called with the row's BHCMISID and HealthCenterState text (the state is empty
    for sheets without one). Dropped columns are counted by name, never copied. In a sheet with
    a HealthCenterState column every row is counted under its state text, wanted or not; the
    count is all that is kept of a row that is not wanted.
    """
    result: Listing | None = None
    id_index = state_index = -1
    kept_index: list[int] = []
    dropped_index: dict[int, str] = {}
    for number, row in wb.rows(sheet):
        if number == 1:
            header = _header(row)
            kept_index, columns, unknown = _classify_columns(header, keep)
            id_index = header.index("BHCMISID")
            state_index = header.index("HealthCenterState") if "HealthCenterState" in header else -1
            dropped_index = {i: n for i, n in enumerate(header) if i not in kept_index}
            result = Listing([header[i] for i in kept_index], [], Counter(), unknown, columns)
            continue
        if result is None:
            raise SnapshotError(f"{sheet} has no header row")
        result.rows_in_file += 1
        state = _text(row, state_index) if state_index >= 0 else ""
        if state_index >= 0:
            result.state_counts[state] += 1
        if not wanted(_text(row, id_index), state):
            continue
        result.rows.append((number, [_text(row, i) for i in kept_index]))
        for i, name in dropped_index.items():
            cell = row[i] if i < len(row) else None
            if cell is not None and cell.text != "":
                result.dropped[name] += 1
    if result is None:
        raise SnapshotError(f"{sheet} is empty")
    return result


def state_count_rows(counts: Counter[str]) -> list[tuple[str, int]]:
    """Return ``(state code, health centers)`` in the order of the codes.

    A state text that is not two capital letters stops the read: the count of a place cannot
    be given without guessing which place a row belongs to.
    """
    for state in counts:
        if STATE_CODE.fullmatch(state) is None:
            raise SnapshotError(
                f"{rules.INFO_SHEET}: {counts[state]} row(s) have the state text {state!r}, "
                "which is not two capital letters"
            )
    return sorted(counts.items())


def read_cover(wb: Workbook, year: int) -> dict[str, object]:
    """Read the cover sheet's facts and the statements about HRSA's three marks."""
    rows = dict(wb.rows(rules.COVER_SHEET))
    names = _header(rows[1])
    values = _header(rows[2])
    facts = dict(zip(names, values, strict=False))
    notes = [_text(row, 0) for n, row in sorted(rows.items()) if n >= 3 and _text(row, 0)]
    if facts.get("ReportingYear") != str(year):
        raise SnapshotError(f"the cover sheet says report year {facts.get('ReportingYear')}")
    for statement in MARK_STATEMENTS:
        if not any(statement in note for note in notes):
            raise SnapshotError(f"the cover sheet does not state {statement}")
    return {"facts": facts, "notes": notes}


def read_dictionary(wb: Workbook) -> tuple[list[Entry], dict[str, str]]:
    """Read UIIDInfo whole. Return its entries and the column names that were renamed."""
    entries: list[Entry] = []
    aliases: dict[str, str] = {}
    positions: dict[str, int] = {}
    for number, row in wb.rows(rules.DICTIONARY_SHEET):
        if number == 1:
            for i, name in enumerate(_header(row)):
                canonical = rules.DICTIONARY_ALIASES.get(name, name)
                if canonical != name:
                    aliases[name] = canonical
                positions[canonical] = i
            missing = [c for c in rules.DICTIONARY_COLUMNS if c not in positions]
            if missing:
                raise SnapshotError(f"the dictionary has no column {missing}")
            continue
        values = [_text(row, positions[c]) for c in rules.DICTIONARY_COLUMNS]
        if values[0] == "":
            continue
        entries.append(Entry(*values))
    uiids = [e.uiid for e in entries]
    if len(set(uiids)) != len(uiids):
        raise SnapshotError("the dictionary lists a UIID twice")
    return entries, aliases


@dataclass
class TableRead:
    """One base table sheet: its kept rows as published, and what was seen of the whole file."""

    header: list[str]
    titles: list[str]
    kept_rows: list[tuple[int, str, list[str]]]
    rows_in_file: int = 0
    unnamed_rows: int = 0
    footer_rows: int = 0
    ids_in_file: set[str] = field(default_factory=set)
    small_mark_uiids: set[str] = field(default_factory=set)


def _unnamed_row_is_all_withheld(row: Row) -> bool:
    return all(c is None or c.text in ("---", "") for c in row[2:])


def _set_header(result: TableRead, sheet: str, row: Row) -> None:
    result.header = _header(row)
    if result.header[:2] != ["BHCMISID", "GrantNumber"]:
        raise SnapshotError(f"{sheet}: the first two columns are not the IDs")
    if len(set(result.header)) != len(result.header):
        raise SnapshotError(f"{sheet}: a column name appears twice")


def _take_row(result: TableRead, sheet: str, number: int, row: Row, wanted: dict[str, str]) -> None:
    """Sort one data row: footer, unnamed, or a named row (kept if its center is wanted)."""
    identity = _text(row, 0)
    if identity == "":
        if _header(row)[2:] != result.titles[2:]:
            raise SnapshotError(f"{sheet}: row {number} has no ID and is not a title row")
        result.footer_rows += 1
        return
    result.rows_in_file += 1
    if identity == "---":
        if not _unnamed_row_is_all_withheld(row):
            raise SnapshotError(f"{sheet}: row {number} is unnamed but holds values")
        result.unnamed_rows += 1
        return
    result.ids_in_file.add(identity)
    for i in range(2, len(row)):
        cell = row[i]
        if cell is not None and cell.text == "--":
            result.small_mark_uiids.add(result.header[i])
    if identity in wanted:
        if _text(row, 1) != wanted[identity]:
            raise SnapshotError(f"{sheet}: row {number} has another GrantNumber")
        cells = [_text(row, i) for i in range(len(result.header))]
        result.kept_rows.append((number, identity, cells))


def read_table(wb: Workbook, sheet: str, kept_ids: set[str], grants: dict[str, str]) -> TableRead:
    """Read a base table sheet.

    Row 1 holds the UIIDs and row 2 a title for each column. A row whose health center ID is
    ``---`` is a row HRSA withheld whole and left unnamed; it must hold nothing but ``---``, or
    the year cannot be read without guessing. A row with no ID at all must repeat the title row.
    """
    result = TableRead([], [], [])
    wanted = {k: v for k, v in grants.items() if k in kept_ids}
    for number, row in wb.rows(sheet):
        if number == 1:
            _set_header(result, sheet, row)
        elif number == 2:
            result.titles = _header(row)
        else:
            _take_row(result, sheet, number, row, wanted)
    return result


@dataclass
class SheetOutcome:
    """The snapshot of one base table sheet and what was counted while making it."""

    header: list[str]
    columns: list[tuple[str, str, str, str]]
    rows: list[list[str]]
    report: dict[str, object]
    withheld_total: int = 0


def _filter_table(
    table: TableRead,
    kinds: dict[str, str],
    all_info_ids: set[str],
    kept_ids: set[str],
) -> SheetOutcome:
    kept_cols = list(range(len(table.header)))
    columns = [(column_letters(i), name, "kept", "") for i, name in enumerate(table.header)]
    free_text: Counter[str] = Counter()
    not_number: Counter[str] = Counter()
    withheld: Counter[str] = Counter()
    blanks = 0
    out_rows: list[list[str]] = []
    for number, _identity, cells in table.kept_rows:
        out = [str(number), cells[0], cells[1]]
        for i in kept_cols[2:]:
            text = cells[i]
            name = table.header[i]
            if text == "":
                blanks += 1
            elif text in rules.MARKS:
                pass
            elif kinds[name] == "text":
                free_text[name] += 1
                text = ""
            elif kinds[name] in NUMERIC_KINDS:
                value = rules.parse_number(text)
                if value is None:
                    not_number[name] += 1
                    text = ""
                elif kinds[name] == "patients" and rules.is_small_count(value):
                    withheld[name] += 1
                    text = WITHHELD_TOKEN
            out.append(text)
        out_rows.append(out)
    report: dict[str, object] = {
        "rows_in_file": table.rows_in_file,
        "unnamed_rows": table.unnamed_rows,
        "title_rows_repeated_at_end": table.footer_rows,
        "columns_in_file": len(table.header),
        "columns_kept": len(kept_cols),
        "kept_rows": len(table.kept_rows),
        "blank_cells_in_kept_rows": blanks,
        "centers_without_a_named_row_nationwide": len(all_info_ids - table.ids_in_file),
        "kept_centers_without_a_named_row": sorted(kept_ids - table.ids_in_file),
        "free_text_cells_dropped": dict(sorted(free_text.items())),
        "non_number_cells_dropped": dict(sorted(not_number.items())),
        "withheld_by_clinx": dict(sorted(withheld.items())),
    }
    header = ["sheet_row", *[table.header[i] for i in kept_cols]]
    return SheetOutcome(header, columns, out_rows, report, sum(withheld.values()))


def _title_agreement(
    tables: dict[str, TableRead], entries: dict[str, Entry]
) -> dict[str, dict[str, int]]:
    """Count, per sheet, the row-2 titles that equal the dictionary's row and column titles."""
    out: dict[str, dict[str, int]] = {}
    for sheet, table in tables.items():
        same = differ = 0
        for i, name in enumerate(table.header):
            if i < 2 or i >= len(table.titles):
                continue
            entry = entries[name]
            if table.titles[i] == f"{entry.row_title}-{entry.column_title}":
                same += 1
            else:
                differ += 1
        out[sheet] = {"same_as_dictionary": same, "differs_from_dictionary": differ}
    return out


def _zip_small_counts(listing: Listing) -> tuple[list[list[str]], dict[str, int]]:
    """Apply ClinX's small-count rule to the ZIP code sheet's patient columns."""
    positions = {n: i for i, n in enumerate(listing.kept_header)}
    withheld: Counter[str] = Counter()
    rows: list[list[str]] = []
    for number, values in listing.rows:
        out = list(values)
        for name in rules.ZIP_COUNT_COLUMNS:
            i = positions[name]
            if out[i] in rules.MARKS or out[i] == "":
                continue
            value = rules.parse_number(out[i])
            if value is not None and rules.is_small_count(value):
                out[i] = WITHHELD_TOKEN
                withheld[name] += 1
        rows.append([str(number), *out])
    return rows, dict(sorted(withheld.items()))


def manifest_entry(root: Path, file: str) -> dict[str, str]:
    """Return the manifest row of a downloaded workbook."""
    for row in read_csv(root / MANIFEST):
        if (row["group"], row["file"]) == (GROUP, file):
            return row
    raise SnapshotError(f"{file} is not in {MANIFEST}")


def workbook_path(root: Path, file: str) -> Path:
    """Return the newest downloaded copy of a workbook."""
    days = sorted((root / RAW / GROUP).glob("*/" + file))
    if not days:
        raise FileNotFoundError(f"{file} has not been downloaded here")
    return days[-1]


def _dropped_sheets(names: Iterable[str]) -> tuple[dict[str, str], list[str]]:
    kept = {
        rules.COVER_SHEET,
        rules.DICTIONARY_SHEET,
        rules.INFO_SHEET,
        rules.SITE_SHEET,
        rules.ZIP_SHEET,
        *rules.TABLE_SHEETS,
    }
    dropped: dict[str, str] = {}
    unknown: list[str] = []
    for name in names:
        if name in kept:
            continue
        if name in rules.DROPPED_SHEET_REASONS:
            dropped[name] = rules.DROPPED_SHEET_REASONS[name]
        elif rules.TABLE_VARIANT.match(name):
            dropped[name] = "table for one special population (not in this version)"
        elif name.startswith("Crosswalk"):
            dropped[name] = "crosswalk of what changed since the year before"
        else:
            unknown.append(name)
            dropped[name] = "not on the list"
    return dropped, unknown


def _listing_files(
    out_dir: Path, info: Listing, sites: Listing, zips: Listing, zip_rows: list[list[str]]
) -> dict[Path, bytes]:
    """Return the files made from the three listing sheets, and the state counts."""
    state_counts = state_count_rows(info.state_counts)
    return {
        out_dir / "health_centers.csv": csv_bytes(
            ["sheet_row", *info.kept_header], [[n, *v] for n, v in info.rows]
        ),
        out_dir / "sites.csv": csv_bytes(
            ["sheet_row", *sites.kept_header], [[n, *v] for n, v in sites.rows]
        ),
        out_dir / "zips.csv": csv_bytes(["sheet_row", *zips.kept_header], zip_rows),
        out_dir / STATE_COUNTS_FILE: csv_bytes(STATE_COUNTS_HEADER, state_counts),
    }


def build_snapshot(root: Path, year: int, path: Path | None = None) -> dict[Path, bytes]:
    """Read a year's workbook and return the snapshot files (relative path to bytes)."""
    file = f"H80-{year}.xlsx"
    if file not in UDS:
        raise SnapshotError(f"{file} is not a file this repository downloads")
    source = manifest_entry(root, file)
    path = path or workbook_path(root, file)
    digest = sha256_file(path)
    if digest != source["sha256"]:
        raise SnapshotError(f"{path} does not match the SHA-256 in {MANIFEST}")
    states = set(read_states(root))
    rule_list = load_rules(root / REFERENCE_KINDS)
    files: dict[Path, bytes] = {}
    report: dict[str, object] = {}
    with Workbook(path) as wb:
        cover = read_cover(wb, year)
        entries, aliases = read_dictionary(wb)
        by_uiid = {e.uiid: e for e in entries}
        info = read_listing(wb, rules.INFO_SHEET, rules.INFO_KEEP, lambda _i, s: s in states)
        id_pos = info.kept_header.index("BHCMISID")
        grant_pos = info.kept_header.index("GrantNumber")
        kept_ids = {values[id_pos] for _n, values in info.rows}
        grants = {values[id_pos]: values[grant_pos] for _n, values in info.rows}
        all_ids = _all_ids(wb)
        sites = read_listing(wb, rules.SITE_SHEET, rules.SITE_KEEP, lambda i, _s: i in kept_ids)
        zips = read_listing(wb, rules.ZIP_SHEET, rules.ZIP_KEEP, lambda i, _s: i in kept_ids)
        sheet_names = wb.sheet_names
        tables = {s: read_table(wb, s, kept_ids, grants) for s in rules.TABLE_SHEETS}
    dropped_sheets, unknown_sheets = _dropped_sheets(sheet_names)
    small_seen = set().union(*(t.small_mark_uiids for t in tables.values()))
    kinds: dict[str, str] = {}
    kind_rules: dict[str, int] = {}
    for entry in entries:
        kinds[entry.uiid], kind_rules[entry.uiid] = classify(
            entry, entry.uiid in small_seen, rule_list
        )
    for sheet, table in tables.items():
        for name in table.header[2:]:
            if name not in by_uiid:
                raise SnapshotError(f"{sheet}: {name} is not in the dictionary")
    outcomes = {s: _filter_table(t, kinds, all_ids, kept_ids) for s, t in tables.items()}
    zip_rows, zip_withheld = _zip_small_counts(zips)
    out_dir = snapshot_dir(root, year).relative_to(root)
    columns_rows: list[list[object]] = []
    for sheet, listing in (
        (rules.INFO_SHEET, info),
        (rules.SITE_SHEET, sites),
        (rules.ZIP_SHEET, zips),
    ):
        columns_rows += [[sheet, *c] for c in listing.columns]
    for sheet, outcome in outcomes.items():
        columns_rows += [[sheet, *c] for c in outcome.columns]
        files[out_dir / "tables" / f"{sheet}.csv"] = csv_bytes(outcome.header, outcome.rows)
    files[out_dir / "columns.csv"] = csv_bytes(
        ("sheet", "column", "name", "status", "reason"), columns_rows
    )
    files[out_dir / "dictionary.csv"] = csv_bytes(
        ("uiid", "table_name", "row_number", "row_title", "column_number", "column_title"),
        [
            (e.uiid, e.table_name, e.row_number, e.row_title, e.column_number, e.column_title)
            for e in entries
        ],
    )
    files.update(_listing_files(out_dir, info, sites, zips, zip_rows))
    withheld_total = sum(o.withheld_total for o in outcomes.values())
    report = {
        "source": {
            "file": file,
            "url": source["url"],
            "retrieved_utc": source["retrieved_utc"],
            "bytes": int(source["bytes"]),
            "sha256": source["sha256"],
        },
        "cover_sheet": cover,
        "states_kept": sorted(states),
        "dictionary": {"entries": len(entries), "renamed_columns": aliases},
        "counts": {
            "health_centers_in_file": info.rows_in_file,
            "health_centers_kept": len(info.rows),
            "state_codes_in_file": len(info.state_counts),
            "sites_in_file": sites.rows_in_file,
            "sites_kept": len(sites.rows),
            "zip_rows_in_file": zips.rows_in_file,
            "zip_rows_kept": len(zips.rows),
        },
        "sheets": {s: o.report for s, o in outcomes.items()},
        "row_two_titles": _title_agreement(tables, by_uiid),
        "dropped_sheets": dropped_sheets,
        "unknown_sheets": unknown_sheets,
        "dropped_columns": {
            rules.INFO_SHEET: dict(sorted(info.dropped.items())),
            rules.SITE_SHEET: dict(sorted(sites.dropped.items())),
            rules.ZIP_SHEET: dict(sorted(zips.dropped.items())),
        },
        "unknown_columns": {
            rules.INFO_SHEET: sorted(info.unknown),
            rules.SITE_SHEET: sorted(sites.unknown),
            rules.ZIP_SHEET: sorted(zips.unknown),
        },
        "hrsa_small_mark_uiids": sorted(small_seen),
        "small_count_check": {
            "withheld_by_clinx_in_tables": withheld_total,
            "withheld_by_clinx_in_zip_codes": sum(zip_withheld.values()),
            "zip_code_columns": zip_withheld,
        },
    }
    files[out_dir / "snapshot.json"] = json_bytes(report)
    return files


def _all_ids(wb: Workbook) -> set[str]:
    ids: set[str] = set()
    for number, row in wb.rows(rules.INFO_SHEET):
        if number > 1:
            ids.add(_text(row, 0))
    return ids


def write_snapshot(root: Path, year: int) -> list[Path]:
    """Build a year's snapshot and write the files that changed. Return their paths.

    Nothing is written if a file would be larger than ``MAX_FILE_BYTES``.
    """
    changed: list[Path] = []
    files = build_snapshot(root, year)
    too_large = sorted(str(p) for p, content in files.items() if len(content) > MAX_FILE_BYTES)
    if too_large:
        raise SnapshotError(f"{too_large} would be larger than {MAX_FILE_BYTES} bytes")
    for relative, content in sorted(files.items()):
        if write_if_changed(root / relative, content):
            changed.append(relative)
    return changed


def cell_text(cell: Cell | None) -> str:
    """Return a cell's text, or an empty string for no cell."""
    return "" if cell is None else cell.text
