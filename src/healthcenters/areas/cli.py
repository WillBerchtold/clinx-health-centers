"""Commands of the ``areas`` part. ``register`` adds them to the program's command line.

``areas snapshot``  read the newest downloads, add what changed to ``data/areas/changes.csv``,
                    and replace ``snapshots/areas/latest``.
``areas changes``   compare two snapshot folders and print how many changes of each kind.
``areas build``     write the day-one tables in ``data/areas`` from the snapshot.
``areas check``     rebuild everything in memory and fail if a file on disk differs.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from healthcenters.areas import build, changes, fields, snapshot
from healthcenters.areas.read import ShapeError
from healthcenters.common import write_if_changed

# A snapshot that has lost this share of a table's rows is treated as a broken download.
SHRINK_LIMIT = 0.8
BANNED = (
    re.compile(r"https?://|www\.", re.IGNORECASE),
    re.compile(r"\(\d{3}\)\s*\d{3}-\d{4}|\b\d{3}[-.]\d{3}[-.]\d{4}\b"),
    re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"),
)


def register(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Add this part's commands. Each sets ``run`` to a function taking the parsed arguments."""
    areas = commands.add_parser("areas", help="shortage areas, underserved areas and sites")
    sub = areas.add_subparsers(dest="areas_command", required=True)
    snap = sub.add_parser("snapshot", help="make the snapshot and record what changed")
    snap.add_argument("--day", help="the folder under raw/areas to read (default: the newest)")
    snap.add_argument("--force", action="store_true", help="accept a snapshot much smaller")
    snap.set_defaults(run=_snapshot)
    diff = sub.add_parser("changes", help="count the changes between two snapshot folders")
    diff.add_argument("old", type=Path)
    diff.add_argument("new", type=Path)
    diff.set_defaults(run=_changes)
    make = sub.add_parser("build", help="write the day-one tables in data/areas")
    make.set_defaults(run=_build)
    check = sub.add_parser("check", help="fail if data/areas differs from a fresh build")
    check.set_defaults(run=_check)


def _data(root: Path) -> Path:
    return root / snapshot.DATA_DIR


def _latest(root: Path) -> Path:
    return root / snapshot.SNAPSHOT_DIR


def _snapshot(args: argparse.Namespace) -> int:
    root: Path = args.root
    days = snapshot.available_days(root)
    day = args.day or (days[-1] if days else "")
    if day not in days:
        print("no folder under raw/areas holds all five downloads; run: healthcenters fetch areas")
        return 1
    try:
        new = snapshot.build(root, day)
    except ShapeError as err:
        print(f"refused: {err}", file=sys.stderr)
        return 1
    for name, report in new.info["source_files"].items():  # type: ignore[attr-defined]
        print(f"{name}: {report['rows_in']:,} rows in, {report['rows_out']:,} rows out")
        if report["unknown_columns_dropped"]:
            print(f"  columns not on the list, dropped: {report['unknown_columns_dropped']}")
        if report["dates_that_could_not_be_read"]:
            print(f"  dates that could not be read: {report['dates_that_could_not_be_read']}")
    latest = _latest(root)
    added = 0
    if (latest / fields.SNAPSHOT_JSON).is_file():
        old = snapshot.load(latest)
        if day < old.day:
            print(f"refused: the snapshot kept is from {old.day}, which is newer than {day}")
            return 1
        recorded = snapshot.record_last_states(old, new)
        if recorded:
            print(f"{recorded:,} designation(s) with no state in HRSA's file had one before")
        if day > old.day:
            shrunk = _shrunk(old, new)
            if shrunk and not args.force:
                print(f"refused: {shrunk}; check the download, or run again with --force")
                return 2
            rows = changes.compare(old, new)
            added = changes.append_changes(_data(root) / changes.CHANGES_FILE, rows, old.day, day)
            print(f"changes from {old.day} to {day}: {len(rows):,} rows")
            for label, number in changes.count_by_kind(rows).items():
                print(f"  {label}: {number:,}")
    else:
        write_if_changed(_data(root) / changes.CHANGES_FILE, changes_header())
        print("first snapshot: no changes to record")
    written = [n for n, content in new.files().items() if write_if_changed(latest / n, content)]
    print(f"snapshot {day}: {len(written)} file(s) written, {added} change row(s) added")
    return 0


def changes_header() -> bytes:
    """Return ``changes.csv`` with its header and no rows."""
    from healthcenters.common import csv_bytes  # noqa: PLC0415

    return csv_bytes(changes.COLUMNS, [])


def _shrunk(old: snapshot.Snapshot, new: snapshot.Snapshot) -> str:
    for name, before, after in (
        (fields.HPSA_FILE, old.hpsa, new.hpsa),
        (fields.MUA_FILE, old.mua, new.mua),
        (fields.SITES_FILE, old.sites, new.sites),
    ):
        if len(after) < SHRINK_LIMIT * len(before):
            return f"{name} has {len(after):,} rows, down from {len(before):,}"
    return ""


def _changes(args: argparse.Namespace) -> int:
    rows = changes.compare(snapshot.load(args.old), snapshot.load(args.new))
    print(f"{len(rows):,} change rows")
    for label, number in changes.count_by_kind(rows).items():
        print(f"  {label}: {number:,}")
    return 0


def _expected(root: Path) -> tuple[dict[str, bytes], snapshot.Snapshot]:
    latest = _latest(root)
    if not (latest / fields.SNAPSHOT_JSON).is_file():
        raise FileNotFoundError("no snapshot yet; run: healthcenters areas snapshot")
    snap = snapshot.load(latest)
    path = _data(root) / changes.CHANGES_FILE
    content = path.read_bytes() if path.is_file() else changes_header()
    return build.build_tables(snap, content), snap


def _build(args: argparse.Namespace) -> int:
    root: Path = args.root
    tables, snap = _expected(root)
    data = _data(root)
    written = [n for n, c in tables.items() if write_if_changed(data / n, c)]
    stale = sorted(
        str(p.relative_to(data))
        for p in (data / "states").glob("*.json")
        if f"states/{p.name}" not in tables
    )
    for name in stale:
        (data / name).unlink()
    print(
        f"day {snap.day}: {len(tables)} table file(s), {len(written)} written, {len(stale)} removed"
    )
    return 0


def _check(args: argparse.Namespace) -> int:
    root: Path = args.root
    problems: list[str] = []
    try:
        tables, snap = _expected(root)
    except FileNotFoundError as err:
        print(f"check failed: {err}")
        return 1
    data = _data(root)
    for name, content in sorted(tables.items()):
        path = data / name
        if not path.is_file():
            problems.append(f"missing: data/areas/{name}")
        elif path.read_bytes() != content:
            problems.append(f"differs from a fresh build: data/areas/{name}")
    expected = {*tables, changes.CHANGES_FILE}
    if data.is_dir():
        for path in sorted(p for p in data.rglob("*") if p.is_file()):
            name = path.relative_to(data).as_posix()
            if name not in expected:
                problems.append(f"not expected: data/areas/{name}")
    problems += _check_snapshot(root, snap)
    problems += _check_changes(data / changes.CHANGES_FILE)
    problems += _check_nothing_banned(root)
    for problem in problems:
        print(problem)
    if problems:
        print(f"check failed: {len(problems)} problem(s)")
        return 1
    print(f"check passed: day {snap.day}, {len(tables)} table files match a fresh build")
    return 0


def _check_snapshot(root: Path, snap: snapshot.Snapshot) -> list[str]:
    problems: list[str] = []
    out = snap.info["rows_out"]
    sizes = {
        fields.HPSA_FILE: len(snap.hpsa),
        fields.MUA_FILE: len(snap.mua),
        fields.SITES_FILE: len(snap.sites),
    }
    if out != sizes:
        problems.append(f"snapshot.json row counts {out} do not match the tables {sizes}")
    rows = {r["key"]: r for r in [*snap.hpsa, *snap.mua]}
    for key, item in snapshot.last_states(snap).items():
        row = rows.get(key)
        if row is None or row["primary_state"] != fields.NO_STATE:
            problems.append(
                f"snapshot.json gives a last state for {key}, which has a state or none"
            )
        elif not re.fullmatch(r"[A-Z]{2}", item.get("state", "")) or item["state"] == "XX":
            problems.append(f"snapshot.json gives no usable last state for {key}")
    for name, content in snap.files().items():
        if (_latest(root) / name).read_bytes() != content:
            problems.append(f"snapshot file is not in its standard form: {name}")
    return problems


def _check_changes(path: Path) -> list[str]:
    if not path.is_file():
        return ["missing: data/areas/changes.csv"]
    problems: list[str] = []
    rows = changes.read_changes(path)
    kinds = set(changes.KINDS)
    for row in rows:
        if row["kind"] not in kinds:
            problems.append(f"changes.csv has an unknown kind: {row['kind']!r}")
            break
    pairs = [(r["from_day"], r["to_day"]) for r in rows]
    if pairs != sorted(pairs):
        problems.append("changes.csv is not in day order")
    return problems


def _check_nothing_banned(root: Path) -> list[str]:
    """Look for web addresses, telephone numbers and email addresses in what is committed."""
    problems: list[str] = []
    folders = (_latest(root), _data(root))
    for folder in folders:
        for path in sorted(p for p in folder.rglob("*") if p.is_file()):
            text = path.read_text(encoding="utf-8")
            for pattern in BANNED:
                if pattern.search(text):
                    problems.append(
                        f"{path.relative_to(root)} holds text that looks like a web "
                        "address, telephone number or email address"
                    )
                    break
    return problems
