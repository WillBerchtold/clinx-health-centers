"""Commands of the ``records`` part. ``register`` adds them to the program's command line."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from healthcenters.records import build as build_module
from healthcenters.records import snapshot as snapshot_module
from healthcenters.records import verify as verify_module

YEARS = (2021, 2022, 2023, 2024, 2025)


def _snapshot(args: argparse.Namespace) -> int:
    root: Path = args.root
    years: list[int] = args.year or list(YEARS)
    for year in years:
        try:
            changed = snapshot_module.write_snapshot(root, year)
        except (snapshot_module.SnapshotError, FileNotFoundError) as err:
            print(f"{year}: {err}", file=sys.stderr)
            return 1
        print(f"{year}: {len(changed)} snapshot file(s) written or changed")
    return 0


def _verify(args: argparse.Namespace) -> int:
    root: Path = args.root
    years: list[int] = args.year or list(YEARS)
    status = 0
    for year in years:
        try:
            result = verify_module.verify_year(root, year, args.work_dir)
        except (verify_module.VerifyError, snapshot_module.SnapshotError, OSError) as err:
            print(f"{year}: {err}", file=sys.stderr)
            return 1
        sheets = result["sheets"]
        assert isinstance(sheets, dict)  # noqa: S101 - narrows the type for the checker
        compared = sum(s["cells_compared"] for s in sheets.values())
        agreed = sum(s["cells_agreed"] for s in sheets.values())
        differences = result["differences"]
        assert isinstance(differences, list)  # noqa: S101
        print(f"{year}: {agreed} of {compared} cells agree; {len(differences)} difference(s)")
        state_counts = result["state_counts"]
        assert isinstance(state_counts, dict)  # noqa: S101
        state_differences = result["state_count_differences"]
        assert isinstance(state_differences, list)  # noqa: S101
        print(
            f"{year}: {state_counts['states_agreed']} of {state_counts['states_compared']} "
            f"state counts agree; {len(state_differences)} difference(s)"
        )
        status = status or int(bool(differences) or bool(state_differences))
    return status


def _build(args: argparse.Namespace) -> int:
    try:
        written, same = build_module.write_all(args.root)
    except build_module.BuildError as err:
        print(err, file=sys.stderr)
        return 1
    print(f"data/records: {written} file(s) written, {same} already as they should be")
    return 0


def _check(args: argparse.Namespace) -> int:
    try:
        problems = build_module.check_all(args.root)
    except build_module.BuildError as err:
        print(err, file=sys.stderr)
        return 1
    for problem in problems:
        print(problem, file=sys.stderr)
    if problems:
        print(f"{len(problems)} file(s) in data/records differ from a rebuild", file=sys.stderr)
        return 1
    print("data/records matches a rebuild from the snapshots")
    return 0


def register(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Add this part's commands. Each sets ``run`` to a function taking the parsed arguments."""
    records = commands.add_parser("records", help="health center records from HRSA's UDS")
    sub = records.add_subparsers(dest="records_command", required=True)
    snap = sub.add_parser("snapshot", help="make the snapshot of a year from its workbook")
    snap.add_argument("--year", type=int, action="append", choices=YEARS)
    snap.set_defaults(run=_snapshot)
    verify = sub.add_parser("verify", help="read every kept cell a second way, with LibreOffice")
    verify.add_argument("--year", type=int, action="append", choices=YEARS)
    verify.add_argument(
        "--work-dir", type=Path, required=True, help="a folder outside the repository"
    )
    verify.set_defaults(run=_verify)
    build = sub.add_parser("build", help="build data/records from the snapshots")
    build.set_defaults(run=_build)
    check = sub.add_parser("check", help="fail if data/records differs from a rebuild")
    check.set_defaults(run=_check)
