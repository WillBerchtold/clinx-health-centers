"""Commands of the ``funding`` part. ``register`` adds them to the program's command line.

``funding snapshot`` keeps the listed fields of the saved answers and notes what changed since
the last snapshot. ``funding build`` writes the tables in ``data/funding/``. ``funding check``
rebuilds them in memory and fails if a file on disk differs.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from healthcenters.common import DATA, SNAPSHOTS, csv_bytes, read_csv, write_if_changed
from healthcenters.funding import snapshot, tables
from healthcenters.funding.text import EMAIL, PHONE

CHANGES = "changes.csv"
CHANGE_COLUMNS = ("day", "change", "source", "source_id", "title", "field", "before", "after")


def data_dir(root: Path) -> Path:
    """Return the folder of this part's tables."""
    return root / DATA / "funding"


def append_changes(root: Path, rows: list[snapshot.Doc]) -> int:
    """Add rows to ``data/funding/changes.csv`` unless the same row is already there."""
    path = data_dir(root) / CHANGES
    old = read_csv(path) if path.exists() else []
    seen = {tuple(r[c] for c in CHANGE_COLUMNS) for r in old}
    added = [r for r in rows if tuple(r[c] for c in CHANGE_COLUMNS) not in seen]
    body = [[r[c] for c in CHANGE_COLUMNS] for r in (*old, *added)]
    write_if_changed(path, csv_bytes(CHANGE_COLUMNS, body))
    return len(added)


def _snapshot(args: argparse.Namespace) -> int:
    root: Path = args.root
    new = snapshot.take(root, args.day)
    old = snapshot.read(root)
    added = 0
    if old is None:
        append_changes(root, [])
        print("first snapshot: no changes recorded")
    else:
        added = append_changes(root, snapshot.changes(old, new))
        print(f"{added} change(s) added to data/funding/{CHANGES}")
    written = snapshot.write(root, new)
    counts = new.meta["counts"]
    print(
        f"snapshot of {new.meta['day']}: {counts['opportunities']} opportunities, "
        f"{counts['register_documents']} register documents "
        f"({'written' if written else 'unchanged'})"
    )
    removed = new.meta["removed_from_free_text_total"]
    print(
        f"removed from free text: {removed['email']} email(s), {removed['phone']} phone number(s)"
    )
    return 0


def _need_snapshot(root: Path) -> snapshot.Snapshot | None:
    snap = snapshot.read(root)
    if snap is None:
        print("no snapshot yet; run: healthcenters funding snapshot", file=sys.stderr)
    return snap


def _build(args: argparse.Namespace) -> int:
    root: Path = args.root
    snap = _need_snapshot(root)
    if snap is None:
        return 1
    written = 0
    for name, content in tables.build(snap, root).items():
        written += write_if_changed(data_dir(root) / name, content)
    print(f"{len(tables.FILES)} tables for {snap.meta['day']} ({written} written)")
    return 0


_PROBLEM_FILES = ("snapshots/funding", "data/funding", "reference/funding")


def _contact_shapes(root: Path) -> list[str]:
    """Name any file of this part that holds an email address or a phone number."""
    found = []
    for folder in _PROBLEM_FILES:
        for path in sorted((root / folder).rglob("*")):
            if path.is_file():
                text = path.read_text(encoding="utf-8")
                if EMAIL.search(text) or PHONE.search(text):
                    found.append(f"{path.relative_to(root)} holds an email address or phone number")
    return found


def problems(root: Path) -> list[str]:
    """Return every way the files on disk differ from a rebuild, or are not allowed."""
    found: list[str] = []
    snap = snapshot.read(root)
    if snap is None:
        return [f"{SNAPSHOTS}/funding/latest has no snapshot"]
    for name, content in tables.build(snap, root).items():
        path = data_dir(root) / name
        if not path.exists():
            found.append(f"data/funding/{name} is missing")
        elif path.read_bytes() != content:
            found.append(f"data/funding/{name} differs from a rebuild")
    changes = data_dir(root) / CHANGES
    if not changes.exists():
        found.append(f"data/funding/{CHANGES} is missing")
    elif changes.read_text(encoding="utf-8").splitlines()[0] != ",".join(CHANGE_COLUMNS):
        found.append(f"data/funding/{CHANGES} has the wrong header")
    return [*found, *_contact_shapes(root)]


def _check(args: argparse.Namespace) -> int:
    found = problems(args.root)
    for line in found:
        print(line, file=sys.stderr)
    print("funding: ok" if not found else f"funding: {len(found)} problem(s)")
    return 1 if found else 0


def register(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Add this part's commands. Each sets ``run`` to a function taking the parsed arguments."""
    top = commands.add_parser("funding", help="funding notices and federal comment deadlines")
    sub = top.add_subparsers(dest="funding_command", required=True)
    snap = sub.add_parser("snapshot", help="keep the listed fields of the saved answers")
    snap.add_argument("--day", help="a download day under raw/funding (default: the newest)")
    snap.set_defaults(run=_snapshot)
    sub.add_parser("build", help="write the tables in data/funding").set_defaults(run=_build)
    sub.add_parser("check", help="fail if data/funding differs from a rebuild").set_defaults(
        run=_check
    )
