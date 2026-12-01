"""Commands of the ``medicare`` part. ``register`` adds them to the program's command line.

``medicare snapshot`` keeps the listed cells of the newest downloaded cost-report ZIP.
``medicare build`` writes the tables in ``data/medicare/``. ``medicare check`` rebuilds them in
memory and fails if a file on disk differs.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from healthcenters.common import write_if_changed
from healthcenters.medicare import build, snapshot


def _snapshot(args: argparse.Namespace) -> int:
    root: Path = args.root
    meta = snapshot.write(root, snapshot.newest_zip(root))
    states = ", ".join(str(s) for s in meta["states"])  # type: ignore[attr-defined]
    print(f"snapshot: {meta['reports']} reports, {meta['values']} values ({states})")
    return 0


def _build(args: argparse.Namespace) -> int:
    root: Path = args.root
    try:
        made = build.tables(root)
    except build.BuildError as err:
        print(f"refused: {err}", file=sys.stderr)
        return 1
    for name, content in made.items():
        written = write_if_changed(build.data_dir(root) / name, content)
        print(f"{'written' if written else 'unchanged'}  data/medicare/{name}")
    return 0


def _check(args: argparse.Namespace) -> int:
    root: Path = args.root
    try:
        made = build.tables(root)
    except build.BuildError as err:
        print(f"refused: {err}", file=sys.stderr)
        return 1
    differ = [
        name
        for name, content in made.items()
        if not (build.data_dir(root) / name).exists()
        or (build.data_dir(root) / name).read_bytes() != content
    ]
    for name in differ:
        print(f"differs: data/medicare/{name}", file=sys.stderr)
    if not differ:
        print(f"medicare: {len(made)} tables match their inputs")
    return 1 if differ else 0


def register(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Add ``medicare snapshot``, ``medicare build`` and ``medicare check``."""
    part = commands.add_parser(
        "medicare", help="Medicare's rate and the health center cost reports"
    )
    steps = part.add_subparsers(dest="step", required=True)
    steps.add_parser("snapshot", help="keep the listed cells of the newest ZIP").set_defaults(
        run=_snapshot
    )
    steps.add_parser("build", help="write the tables in data/medicare/").set_defaults(run=_build)
    steps.add_parser("check", help="rebuild in memory and compare").set_defaults(run=_check)
