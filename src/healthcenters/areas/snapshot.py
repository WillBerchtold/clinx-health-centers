"""Make the snapshot: a small, stable copy of what is kept from one day's download.

A snapshot is a folder of three tables (``hpsa.csv``, ``mua.csv``, ``sites.csv``) and
``snapshot.json``, which says which day it is, which downloads it came from (with their SHA-256
and the time they were retrieved, from ``sources/manifest.csv``), how many rows went in and out
and which columns were dropped. The same download always gives the same bytes.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from healthcenters.areas import fields
from healthcenters.areas.read import ShapeError, Table, read_designations, read_sites
from healthcenters.common import csv_bytes, json_bytes, read_csv, sha256_file

GROUP = "areas"
SNAPSHOT_DIR = Path("snapshots") / "areas" / "latest"
DATA_DIR = Path("data") / "areas"

HPSA_COLUMNS = fields.snapshot_columns(fields.HPSA, with_discipline=True)
MUA_COLUMNS = fields.snapshot_columns(fields.MUA, with_discipline=False)
SITE_COLUMNS = fields.site_columns()


@dataclass
class Snapshot:
    """A snapshot held in memory: the three tables and the document about them."""

    day: str
    hpsa: list[dict[str, str]]
    mua: list[dict[str, str]]
    sites: list[dict[str, str]]
    info: dict[str, object]

    def files(self) -> dict[str, bytes]:
        """Return every file of the snapshot by name."""
        return {
            fields.HPSA_FILE: _table(HPSA_COLUMNS, self.hpsa),
            fields.MUA_FILE: _table(MUA_COLUMNS, self.mua),
            fields.SITES_FILE: _table(SITE_COLUMNS, self.sites),
            fields.SNAPSHOT_JSON: json_bytes(self.info),
        }


def _table(columns: list[str], rows: list[dict[str, str]]) -> bytes:
    return csv_bytes(columns, [[r.get(c, "") for c in columns] for r in rows])


def available_days(root: Path) -> list[str]:
    """Return the days (folders under ``raw/areas``) that hold all five downloads."""
    needed = [*fields.HPSA_SOURCES.values(), fields.MUA_SOURCE, fields.SITES_SOURCE]
    base = root / "raw" / GROUP
    days = sorted(p.name for p in base.glob("*") if p.is_dir())
    return [d for d in days if all((base / d / n).is_file() for n in needed)]


def _manifest(root: Path) -> dict[str, dict[str, str]]:
    path = root / "sources" / "manifest.csv"
    if not path.is_file():
        raise ShapeError("sources/manifest.csv is missing")
    return {r["file"]: r for r in read_csv(path) if r["group"] == GROUP}


def _source(path: Path, manifest: dict[str, dict[str, str]]) -> dict[str, object]:
    row = manifest.get(path.name)
    if row is None:
        raise ShapeError(f"{path.name} has no row in sources/manifest.csv")
    digest = sha256_file(path)
    if digest != row["sha256"]:
        raise ShapeError(
            f"{path.name} does not match its row in sources/manifest.csv "
            "(a different download); nothing is written"
        )
    return {
        "file": path.name,
        "sha256": digest,
        "retrieved_utc": row["retrieved_utc"],
        "bytes": int(row["bytes"]),
    }


def build(root: Path, day: str) -> Snapshot:
    """Read the five downloads of one day and return the snapshot, without writing anything."""
    base = root / "raw" / GROUP / day
    manifest = _manifest(root)
    hpsa_rows: list[dict[str, str]] = []
    sources: list[dict[str, object]] = []
    per_file: dict[str, dict[str, object]] = {}
    shared: dict[str, list[str]] = {}
    for code, name in fields.HPSA_SOURCES.items():
        table = read_designations(base / name, fields.HPSA, discipline=code)
        hpsa_rows += table.rows
        sources.append(_source(base / name, manifest))
        per_file[name] = _report(table, len(table.rows))
        shared[name] = table.shared_ids
    mua = read_designations(base / fields.MUA_SOURCE, fields.MUA, discipline=None)
    sources.append(_source(base / fields.MUA_SOURCE, manifest))
    per_file[fields.MUA_SOURCE] = _report(mua, len(mua.rows))
    shared[fields.MUA_SOURCE] = mua.shared_ids
    sites = read_sites(base / fields.SITES_SOURCE)
    sources.append(_source(base / fields.SITES_SOURCE, manifest))
    per_file[fields.SITES_SOURCE] = _report(sites, len(sites.rows))
    hpsa_rows.sort(key=lambda r: r["key"])
    sources.sort(key=lambda s: str(s["file"]))
    info: dict[str, object] = {
        "day": day,
        "note": (
            "The day is the folder the downloads were saved in. Every date in the tables is "
            "HRSA's own, as published."
        ),
        "sources": sources,
        "source_files": per_file,
        "ids_holding_more_than_one_designation": shared,
        "rows_out": {
            fields.HPSA_FILE: len(hpsa_rows),
            fields.MUA_FILE: len(mua.rows),
            fields.SITES_FILE: len(sites.rows),
        },
    }
    return Snapshot(day, hpsa_rows, mua.rows, sites.rows, info)


LAST_STATES = "last_states_given"


def last_states(snap: Snapshot) -> dict[str, dict[str, str]]:
    """Return, by key, the last state given to a designation HRSA's file now gives none.

    See ``record_last_states``. Each item holds ``state`` and ``last_published``.
    """
    found = snap.info.get(LAST_STATES, {})
    assert isinstance(found, dict)  # noqa: S101
    return found


def record_last_states(old: Snapshot, new: Snapshot) -> int:
    """Record, for each designation HRSA now publishes with no state, the last state it had.

    HRSA's file of 17 December 2026 dropped the address of a few hundred facility designations, and
    with it every state column of their rows (all read ``XX``). No other column of the file still
    names the state. A designation is counted where HRSA's file puts it, so these are counted under
    ``XX``; the state an earlier copy gave it under the same key (and so the same ID) is kept beside
    it, as a fact about that copy, with ``last_published``, the day of the copy that last gave it.
    A designation already recorded in ``old`` keeps its state and day. The tables of ``new`` are
    not changed. Returns how many are recorded.
    """
    before = {r["key"]: r for r in [*old.hpsa, *old.mua]}
    earlier = last_states(old)
    out: dict[str, dict[str, str]] = {}
    for row in [*new.hpsa, *new.mua]:
        if row["primary_state"] != fields.NO_STATE:
            continue
        key = row["key"]
        known = before.get(key)
        if known is not None and known["id"] == row["id"]:
            if known["primary_state"] != fields.NO_STATE:
                out[key] = {"state": known["primary_state"], "last_published": old.day}
            elif key in earlier:
                out[key] = dict(earlier[key])
    new.info[LAST_STATES] = dict(sorted(out.items()))
    return len(out)


def _report(table: Table, rows_out: int) -> dict[str, object]:
    return {
        "rows_in": table.rows_in,
        "rows_out": rows_out,
        "dropped_columns": table.dropped,
        "unknown_columns_dropped": table.unknown_columns,
        "dates_that_could_not_be_read": table.unparsed_dates,
        "duplicate_component_rows": table.duplicate_component_rows,
    }


def load(folder: Path) -> Snapshot:
    """Read a snapshot folder back."""
    info = _json(folder / fields.SNAPSHOT_JSON)
    return Snapshot(
        day=str(info["day"]),
        hpsa=read_csv(folder / fields.HPSA_FILE),
        mua=read_csv(folder / fields.MUA_FILE),
        sites=read_csv(folder / fields.SITES_FILE),
        info=info,
    )


def _json(path: Path) -> dict[str, object]:
    loaded: dict[str, object] = json.loads(path.read_text(encoding="utf-8"))
    return loaded
