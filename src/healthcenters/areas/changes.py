"""Compare two snapshots and say what changed between two days.

Each change is one row: ``from_day, to_day, file, key, state, name, kind, field, before,
after``. A row says what changed and never why. The kinds are fixed strings (see ``KINDS``).
The rows are appended to ``data/areas/changes.csv`` by the ``snapshot`` command, before the
newer snapshot replaces ``latest``.

A value that HRSA only wrote differently (a renamed label, an address in another style, a ZIP+4
suffix) is not a change; ``vocabulary.same`` decides that.

A site that is missing from a newer file was not closed as far as the file says: the only sign of
a closure is ``site status changed``. A missing site is ``site no longer listed``, or, when HRSA
stopped publishing every site of its kind (role), ``site kind no longer listed by HRSA``.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from pathlib import Path

from healthcenters.areas import fields, vocabulary
from healthcenters.areas.snapshot import Snapshot
from healthcenters.common import csv_bytes, read_csv, write_if_changed

CHANGES_FILE = "changes.csv"
COLUMNS = ("from_day", "to_day", "file", "key", "state", "name", "kind", "field", "before", "after")

DESIGNATION_KINDS = (
    "added",
    "no longer listed",
    "withdrawn",
    "proposed for withdrawal",
    "designated again",
    "score changed",
    "area redrawn",
    "field changed",
)
SITE_KINDS = (
    "site added",
    "site no longer listed",
    "site kind no longer listed by HRSA",
    "site status changed",
    "address added",
    "address no longer given",
    "address written differently",
    "address changed",
    "field changed",
)
KINDS = (*DESIGNATION_KINDS, *SITE_KINDS[:-1])

SCORE_FIELDS = frozenset({"hpsa_score", "pc_mcta_score", "imu_score"})
AREA_FIELDS = frozenset({"component_count", "component_fingerprint"})
ADDRESS_FIELDS = ("address", "city", "state", "postal_code")

Row = dict[str, str]


def _skip(column: str) -> bool:
    """Columns that are not compared one by one: the key, and ISO dates copied from a text."""
    return column == "key" or column.endswith(fields.ISO_SUFFIX)


def _pair_moved_keys(old: dict[str, Row], new: dict[str, Row]) -> dict[str, str]:
    """Match designations whose key changed because HRSA reused an ID for another designation.

    When an ID gains a second designation, the first one's key gains a ``~date~type`` suffix.
    The same happens when HRSA renames the type, which is part of the suffix. The two are the
    same designation if the ID, the discipline and the designation date are the same, the types
    are the same or one is HRSA's new name for the other, and each of them is the only such one
    on its side.
    """

    def token(row: Row) -> tuple[str, str, str]:
        return (row["id"], row.get("discipline", ""), row["designation_date_iso"])

    def kin(old_key: str, new_key: str) -> bool:
        return vocabulary.same(
            "designation_type", old[old_key]["designation_type"], new[new_key]["designation_type"]
        )

    gone: dict[tuple[str, str, str], list[str]] = {}
    came: dict[tuple[str, str, str], list[str]] = {}
    for k in sorted(old.keys() - new.keys()):
        gone.setdefault(token(old[k]), []).append(k)
    for k in sorted(new.keys() - old.keys()):
        came.setdefault(token(new[k]), []).append(k)
    pairs: dict[str, str] = {}
    for tok, old_keys in gone.items():
        for old_key in old_keys:
            matches = [k for k in came.get(tok, []) if kin(old_key, k)]
            if len(matches) != 1:
                continue
            back = [k for k in old_keys if kin(k, matches[0])]
            if back == [old_key]:
                pairs[old_key] = matches[0]
    return pairs


def designation_changes(
    file: str, old_rows: list[Row], new_rows: list[Row], frm: str, to: str
) -> list[list[str]]:
    """Compare two lists of designations (``hpsa`` or ``mua``).

    A change row is filed under the state HRSA's newer file gives the designation (``XX`` where it
    gives none), or under the older file's state for a designation no longer listed.
    """
    old = {r["key"]: r for r in old_rows}
    new = {r["key"]: r for r in new_rows}
    moved = _pair_moved_keys(old, new)
    renamed = set(moved.values())
    out: list[list[str]] = []

    def emit(row: Row, kind: str, field: str, before: str, after: str) -> None:
        cells = [frm, to, file, row["key"], row["primary_state"], row["name"]]
        out.append([*cells, kind, field, before, after])

    for key in sorted(new.keys() - old.keys() - renamed):
        emit(new[key], "added", "status", "", new[key]["status"])
    for key in sorted(old.keys() - new.keys() - moved.keys()):
        emit(old[key], "no longer listed", "status", old[key]["status"], "")
    pairs = [(k, k) for k in sorted(old.keys() & new.keys())] + sorted(moved.items())
    for old_key, new_key in pairs:
        before, after = old[old_key], new[new_key]
        columns = [c for c in after if not _skip(c) and c in before]
        for column in columns:
            if column in AREA_FIELDS or vocabulary.same(column, before[column], after[column]):
                continue
            if column == "status":
                kind = {
                    fields.STATUS_WITHDRAWN: "withdrawn",
                    fields.STATUS_PROPOSED: "proposed for withdrawal",
                    fields.STATUS_DESIGNATED: "designated again",
                }.get(after[column], "field changed")
            elif column in SCORE_FIELDS:
                kind = "score changed"
            else:
                kind = "field changed"
            emit(after, kind, column, before[column], after[column])
        if any(before[c] != after[c] for c in AREA_FIELDS):
            emit(
                after,
                "area redrawn",
                "components",
                _components(before),
                _components(after),
            )
    return out


def _components(row: Row) -> str:
    return f"{row['component_count']} components, fingerprint {row['component_fingerprint']}"


def site_changes(old_rows: list[Row], new_rows: list[Row], frm: str, to: str) -> list[list[str]]:
    """Compare two lists of sites."""
    old = {r["key"]: r for r in old_rows}
    new = {r["key"]: r for r in new_rows}
    out: list[list[str]] = []

    def emit(row: Row, kind: str, field: str, before: str, after: str) -> None:
        cells = [frm, to, "sites", row["key"], row["state"], row["site_name"]]
        out.append([*cells, kind, field, before, after])

    for key in sorted(new.keys() - old.keys()):
        emit(new[key], "site added", "site_status", "", new[key]["site_status"])
    roles_now = {r["site_role"] for r in new_rows}
    for key in sorted(old.keys() - new.keys()):
        role = old[key]["site_role"]
        if role in vocabulary.RETIRED_SITE_ROLES and role not in roles_now:
            emit(old[key], "site kind no longer listed by HRSA", "site_role", role, "")
            continue
        emit(old[key], "site no longer listed", "site_status", old[key]["site_status"], "")
    for key in sorted(old.keys() & new.keys()):
        before, after = old[key], new[key]
        if not all(vocabulary.same(c, before[c], after[c]) for c in ADDRESS_FIELDS):
            emit(after, _address_kind(before, after), "address", _address(before), _address(after))
        for column in after:
            if _skip(column) or vocabulary.same(column, before[column], after[column]):
                continue
            if column in ADDRESS_FIELDS:
                continue
            kind = "site status changed" if column == "site_status" else "field changed"
            emit(after, kind, column, before[column], after[column])
    return out


def _address_kind(before: Row, after: Row) -> str:
    """Name the change of a site's address. The file does not say why, so no kind says a site moved.

    An address that HRSA's file gives where it gave none (no street, city or postal code) is
    ``address added``; one it no longer gives is ``address no longer given``.
    """
    if _no_address(before):
        return "address added"
    if _no_address(after):
        return "address no longer given"
    if vocabulary.same_building(before, after):
        return "address written differently"
    return "address changed"


def _no_address(row: Row) -> bool:
    return not any(row[c].strip() for c in ("address", "city", "postal_code"))


def _address(row: Row) -> str:
    return f"{row['address']}, {row['city']}, {row['state']} {row['postal_code']}"


def compare(old: Snapshot, new: Snapshot) -> list[list[str]]:
    """Return every change from ``old`` to ``new``, sorted by file, key, kind and field."""
    frm, to = old.day, new.day
    rows = designation_changes("hpsa", old.hpsa, new.hpsa, frm, to)
    rows += designation_changes("mua", old.mua, new.mua, frm, to)
    rows += site_changes(old.sites, new.sites, frm, to)
    rows.sort(key=lambda r: (r[2], r[3], r[6], r[7]))
    return rows


def count_by_kind(rows: Iterable[list[str]]) -> dict[str, int]:
    """Count change rows by file and kind, for printing."""
    counts = Counter(f"{r[2]}: {r[6]}" for r in rows)
    return dict(sorted(counts.items()))


def read_changes(path: Path) -> list[Row]:
    """Read ``changes.csv``; a missing file is the same as an empty one."""
    return read_csv(path) if path.is_file() else []


def append_changes(path: Path, new_rows: list[list[str]], frm: str, to: str) -> int:
    """Add rows to ``changes.csv`` unless a comparison for this pair of days is already there.

    Returns the number of rows added. Running twice on the same download adds nothing.
    """
    existing = read_changes(path)
    if any(r["from_day"] == frm and r["to_day"] == to for r in existing):
        new_rows = []
    kept = [[r[c] for c in COLUMNS] for r in existing]
    write_if_changed(path, csv_bytes(COLUMNS, kept + new_rows))
    return len(new_rows)
