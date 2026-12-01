"""The command line: ``healthcenters <command>``.

``fetch`` downloads a group of source files. Each part of the repository (records, funding,
areas) adds its own commands in its ``cli.py``.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from healthcenters import __version__
from healthcenters.areas import cli as areas_cli
from healthcenters.funding import cli as funding_cli
from healthcenters.funding import fetch as funding_fetch
from healthcenters.medicare import cli as medicare_cli
from healthcenters.reader import RefusedError, download
from healthcenters.records import cli as records_cli
from healthcenters.sources import GROUPS


def _fetch(args: argparse.Namespace) -> int:
    root: Path = args.root
    try:
        if args.group == "funding":
            done = funding_fetch.fetch(root)
        else:
            files = GROUPS[args.group]
            wanted = args.only or sorted(files)
            done = [download(root, args.group, name, files[name]) for name in wanted]
    except RefusedError as err:
        print(f"refused: {err}", file=sys.stderr)
        return 1
    for item in done:
        print(f"{item.bytes:>12,}  {item.sha256[:16]}  {item.file}")
    print(f"{len(done)} file(s) saved under raw/{args.group}/")
    return 0


def parser() -> argparse.ArgumentParser:
    """Build the command line."""
    top = argparse.ArgumentParser(prog="healthcenters", description=__doc__)
    top.add_argument("--version", action="version", version=__version__)
    top.add_argument("--root", type=Path, default=Path.cwd(), help="the repository folder")
    commands = top.add_subparsers(dest="command", required=True)
    fetch = commands.add_parser("fetch", help="download a group of source files")
    fetch.add_argument("group", choices=[*sorted(GROUPS), "funding"])
    fetch.add_argument("--only", nargs="+", help="file names within the group")
    fetch.set_defaults(run=_fetch)
    records_cli.register(commands)
    funding_cli.register(commands)
    areas_cli.register(commands)
    medicare_cli.register(commands)
    return top


def main(argv: list[str] | None = None) -> int:
    """Run one command and return its exit code."""
    args = parser().parse_args(argv)
    code: int = args.run(args)
    return code


if __name__ == "__main__":
    sys.exit(main())
