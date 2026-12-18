"""Build the day-one tables from one snapshot and the list of changes so far.

A tracker that has kept only one snapshot still has something to show, because HRSA's files
carry their own dates. Every table here is measured from the snapshot's day, never from the
clock: "the last 365 days" means the 365 days up to and including the day the snapshot was
taken. The same snapshot and the same ``changes.csv`` always give the same bytes.

State rule: a designation belongs to the state named in its ``Primary State Abbreviation``.
Components of a designation can lie in other states; those are counted separately and listed in
the ``states`` column of each row.
"""

from __future__ import annotations

import csv
import io
from collections import Counter, defaultdict
from datetime import date, timedelta
from typing import Any

from healthcenters.areas import changes as changes_mod
from healthcenters.areas import fields
from healthcenters.areas.snapshot import Snapshot, last_states
from healthcenters.common import csv_bytes, json_bytes

WINDOW_DAYS = 365
SERIES = ("hpsa-dh", "hpsa-mh", "hpsa-pc", "mua")
EVENTS = ("designated", "withdrawn", "updated")
EVENT_STEM = {
    "designated": fields.DESIGNATION_DATE,
    "withdrawn": fields.WITHDRAWN_DATE,
    "updated": fields.LAST_UPDATE_DATE,
}

RECENT_COLUMNS = (
    "event_date_iso",
    "event",
    "file",
    "discipline",
    "key",
    "id",
    "name",
    "designation_type",
    "state",
    "states",
    "counties",
    "score",
    "status",
    "event_date_as_published",
)
PROPOSED_COLUMNS = (
    "file",
    "discipline",
    "key",
    "id",
    "name",
    "designation_type",
    "state",
    "states",
    "counties",
    "score",
    "status",
    "designation_date_as_published",
    "designation_date_iso",
    "last_update_date_as_published",
    "last_update_date_iso",
)
SITE_RECENT_COLUMNS = (
    "reason",
    "state",
    "key",
    "site_name",
    "health_center_number",
    "health_center_name",
    "site_status",
    "added_to_scope_as_published",
    "added_to_scope_iso",
    "address",
    "city",
    "postal_code",
    "county",
)
NO_STATE_COLUMNS = (
    "file",
    "discipline",
    "key",
    "id",
    "name",
    "designation_type",
    "status",
    "score",
    "last_state_given",
    "last_state_given_in_copy_of",
)
REASON_ADDED = "added to scope in the last 365 days"
REASON_STATUS = "status is not Active"

NOTES = {
    "counts": (
        "Counts of rows in HRSA's files on the snapshot's day. 'designations' counts each "
        "designation once; 'file_rows' counts the component rows HRSA publishes for those "
        "designations (a county, county subdivision or census tract each)."
    ),
    "state": (
        "A designation is placed in the state HRSA gives as its primary state. Components in "
        "other states are shown in the 'states' column of a row. A designation HRSA's file "
        "gives no state is counted under XX, as the file has it. 'no_state_given' lists those "
        "designations; 'last_state_given' is the state an earlier copy gave one under the same "
        "ID, and 'last_state_given_in_copy_of' the day of that copy. A state file lists the "
        "designations whose last state given is that state; they are not in its counts."
    ),
    "updated": (
        "'updated' means only that HRSA's 'last update date' for the designation falls in the "
        "window. The file does not say what was updated."
    ),
    "designated": "'designated' is the designation date HRSA publishes.",
    "withdrawn": "'withdrawn' is the withdrawn date HRSA publishes.",
    "window": (
        "The window is the 365 days up to and including the snapshot's day, counted from the "
        "snapshot's day and never from the clock."
    ),
}


def window(day: str) -> tuple[str, str]:
    """Return the first and last day (ISO) of the window that ends on ``day``."""
    last = date.fromisoformat(day)
    return (last - timedelta(days=WINDOW_DAYS)).isoformat(), last.isoformat()


def _series(file: str, row: dict[str, str]) -> str:
    return f"hpsa-{row['discipline'].lower()}" if file == "hpsa" else "mua"


def _score(file: str, row: dict[str, str]) -> str:
    return row["hpsa_score"] if file == "hpsa" else row["imu_score"]


def _designations(snap: Snapshot) -> list[tuple[str, dict[str, str]]]:
    """Every designation, in the state HRSA's file gives it (``XX`` where it gives none)."""
    return [("hpsa", r) for r in snap.hpsa] + [("mua", r) for r in snap.mua]


def no_state_rows(snap: Snapshot) -> list[dict[str, str]]:
    """Every designation HRSA's file gives no state, with the last state an earlier copy gave it."""
    known = last_states(snap)
    out: list[dict[str, str]] = []
    for file, row in _designations(snap):
        if row["primary_state"] != fields.NO_STATE:
            continue
        item = {c: row.get(c, "") for c in NO_STATE_COLUMNS}
        last = known.get(row["key"], {})
        item.update(
            file=file,
            score=_score(file, row),
            last_state_given=last.get("state", ""),
            last_state_given_in_copy_of=last.get("last_published", ""),
        )
        out.append(item)
    out.sort(key=lambda r: (r["last_state_given"], r["file"], r["discipline"], r["key"]))
    return out


def recent_rows(snap: Snapshot) -> list[dict[str, str]]:
    """One row per designation and event whose date lies in the window."""
    start, end = window(snap.day)
    out: list[dict[str, str]] = []
    for file, row in _designations(snap):
        for event in EVENTS:
            stem = EVENT_STEM[event]
            iso = row[stem + fields.ISO_SUFFIX]
            if iso and start <= iso <= end:
                out.append(
                    {
                        "event_date_iso": iso,
                        "event": event,
                        "file": file,
                        "discipline": row.get("discipline", ""),
                        "key": row["key"],
                        "id": row["id"],
                        "name": row["name"],
                        "designation_type": row["designation_type"],
                        "state": row["primary_state"],
                        "states": row["states"],
                        "counties": row["counties"],
                        "score": _score(file, row),
                        "status": row["status"],
                        "event_date_as_published": row[stem + fields.DATE_SUFFIX],
                    }
                )
    out.sort(key=lambda r: (r["file"], r["discipline"], r["key"], r["event"]))
    out.sort(key=lambda r: r["event_date_iso"], reverse=True)
    return out


def proposed_rows(snap: Snapshot) -> list[dict[str, str]]:
    """Every designation whose status is proposed for withdrawal."""
    out: list[dict[str, str]] = []
    for file, row in _designations(snap):
        if row["status"] == fields.STATUS_PROPOSED:
            item = {c: row.get(c, "") for c in PROPOSED_COLUMNS}
            item.update(
                file=file,
                state=row["primary_state"],
                score=_score(file, row),
            )
            out.append(item)
    out.sort(key=lambda r: (r["state"], r["file"], r["discipline"], r["key"]))
    return out


def site_recent_rows(snap: Snapshot) -> list[dict[str, str]]:
    """Sites added to scope in the window, and sites whose status is not Active."""
    start, end = window(snap.day)
    out: list[dict[str, str]] = []
    for row in snap.sites:
        reasons = []
        if row["added_to_scope_iso"] and start <= row["added_to_scope_iso"] <= end:
            reasons.append(REASON_ADDED)
        if row["site_status"] != fields.SITE_ACTIVE:
            reasons.append(REASON_STATUS)
        for reason in reasons:
            item = {c: row.get(c, "") for c in SITE_RECENT_COLUMNS}
            item["reason"] = reason
            out.append(item)
    out.sort(key=lambda r: (r["state"], r["key"]))
    out.sort(key=lambda r: r["added_to_scope_iso"], reverse=True)
    out.sort(key=lambda r: r["reason"])
    return out


def _state_counts(snap: Snapshot, recent: list[dict[str, str]]) -> dict[str, dict[str, Any]]:
    states: dict[str, dict[str, Any]] = {}

    def entry(code: str) -> dict[str, Any]:
        if code not in states:
            states[code] = {
                "designations": defaultdict(lambda: defaultdict(Counter)),
                "file_rows": defaultdict(lambda: defaultdict(int)),
                "designations_with_components_in_other_states": 0,
                "designations_from_other_primary_states_with_components_here": 0,
                "sites": Counter(),
                "recent_events": defaultdict(Counter),
                "sites_added_to_scope_in_window": 0,
                "sites_not_active": 0,
                "change_rows": 0,
            }
        return states[code]

    for file, row in _designations(snap):
        item = entry(row["primary_state"])
        series = _series(file, row)
        item["designations"][series][row["status"]]["designations"] += 1
        item["file_rows"][series][row["status"]] += int(row["component_count"])
        parts = [s for s in row["states"].split(";") if s]
        if any(s != row["primary_state"] for s in parts):
            item["designations_with_components_in_other_states"] += 1
        for other in sorted(set(parts) - {row["primary_state"]}):
            entry(other)["designations_from_other_primary_states_with_components_here"] += 1
    for row in snap.sites:
        entry(row["state"])["sites"][row["site_status"]] += 1
    for row in recent:
        series = _series(row["file"], {"discipline": row["discipline"]})
        entry(row["state"])["recent_events"][series][row["event"]] += 1
    for row in site_recent_rows(snap):
        field = (
            "sites_added_to_scope_in_window"
            if row["reason"] == REASON_ADDED
            else "sites_not_active"
        )
        entry(row["state"])[field] += 1
    return {code: _plain(states[code]) for code in sorted(states)}


def _plain(item: dict[str, Any]) -> dict[str, Any]:
    """Turn the counters of one state into plain, complete, sorted dictionaries."""
    designations: dict[str, dict[str, dict[str, int]]] = {}
    for series in SERIES:
        designations[series] = {}
        for status in sorted(set(fields.DESIGNATION_STATUSES) | set(item["designations"][series])):
            count = item["designations"][series].get(status, {}).get("designations", 0)
            rows = item["file_rows"][series].get(status, 0)
            designations[series][status] = {"designations": count, "file_rows": rows}
    recent = {
        series: {event: item["recent_events"][series].get(event, 0) for event in EVENTS}
        for series in SERIES
    }
    statuses = sorted({fields.SITE_ACTIVE, *item["sites"]})
    sites = {status: item["sites"][status] for status in statuses}
    return {
        "designations": designations,
        "designations_with_components_in_other_states": item[
            "designations_with_components_in_other_states"
        ],
        "designations_from_other_primary_states_with_components_here": item[
            "designations_from_other_primary_states_with_components_here"
        ],
        "sites": sites,
        "recent_events": recent,
        "sites_added_to_scope_in_window": item["sites_added_to_scope_in_window"],
        "sites_not_active": item["sites_not_active"],
    }


def _table_json(
    snap: Snapshot, columns: tuple[str, ...], rows: list[dict[str, str]], note_keys: tuple[str, ...]
) -> dict[str, Any]:
    start, end = window(snap.day)
    return {
        "snapshot_day": snap.day,
        "window_start": start,
        "window_end": end,
        "notes": {k: NOTES[k] for k in note_keys},
        "columns": list(columns),
        "rows": rows,
    }


def _csv(columns: tuple[str, ...], rows: list[dict[str, str]]) -> bytes:
    return csv_bytes(columns, [[r[c] for c in columns] for r in rows])


def _parse_changes(content: bytes) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(content.decode("utf-8"), newline="")))


def build_tables(snap: Snapshot, changes_csv: bytes) -> dict[str, bytes]:
    """Return every file of ``data/areas`` except ``changes.csv``, by relative path."""
    recent = recent_rows(snap)
    proposed = proposed_rows(snap)
    sites_recent = site_recent_rows(snap)
    changes = _parse_changes(changes_csv)
    counts = _state_counts(snap, recent)
    no_state = no_state_rows(snap)
    for row in changes:
        if row["state"] in counts:
            counts[row["state"]]["change_rows"] = counts[row["state"]].get("change_rows", 0) + 1
    for entry in counts.values():
        entry.setdefault("change_rows", 0)
    recent_notes = ("window", "updated", "designated", "withdrawn", "state")
    out: dict[str, bytes] = {
        "recent.csv": _csv(RECENT_COLUMNS, recent),
        "recent.json": json_bytes(_table_json(snap, RECENT_COLUMNS, recent, recent_notes)),
        "proposed.csv": _csv(PROPOSED_COLUMNS, proposed),
        "proposed.json": json_bytes(_table_json(snap, PROPOSED_COLUMNS, proposed, ("state",))),
        "sites-recent.csv": _csv(SITE_RECENT_COLUMNS, sites_recent),
        "sites-recent.json": json_bytes(
            _table_json(snap, SITE_RECENT_COLUMNS, sites_recent, ("window",))
        ),
        "states.json": json_bytes(
            {
                "snapshot_day": snap.day,
                "window_start": window(snap.day)[0],
                "window_end": window(snap.day)[1],
                "notes": {k: NOTES[k] for k in ("counts", "state", "window", "updated")},
                "states": counts,
            }
        ),
    }
    for code, entry in counts.items():
        out[f"states/{code}.json"] = json_bytes(
            {
                "state": code,
                "snapshot_day": snap.day,
                "window_start": window(snap.day)[0],
                "window_end": window(snap.day)[1],
                "notes": {k: NOTES[k] for k in ("counts", "state", "window", "updated")},
                "counts": entry,
                "recent": [r for r in recent if r["state"] == code],
                "recent_columns": list(RECENT_COLUMNS),
                "proposed": [r for r in proposed if r["state"] == code],
                "proposed_columns": list(PROPOSED_COLUMNS),
                "sites_recent": [r for r in sites_recent if r["state"] == code],
                "sites_recent_columns": list(SITE_RECENT_COLUMNS),
                "changes": [r for r in changes if r["state"] == code],
                "changes_columns": list(changes_mod.COLUMNS),
                "no_state_given": [
                    r for r in no_state if code == fields.NO_STATE or r["last_state_given"] == code
                ],
                "no_state_given_columns": list(NO_STATE_COLUMNS),
            }
        )
    out["index.json"] = json_bytes(_index(snap, counts, out, changes_csv, len(changes)))
    return out


def _index(
    snap: Snapshot,
    counts: dict[str, dict[str, Any]],
    files: dict[str, bytes],
    changes_csv: bytes,
    change_rows: int,
) -> dict[str, Any]:
    national: dict[str, Any] = {"designations": {}, "sites": {}, "recent_events": {}}
    for file, row in _designations(snap):
        series = national["designations"].setdefault(_series(file, row), {})
        item = series.setdefault(row["status"], {"designations": 0, "file_rows": 0})
        item["designations"] += 1
        item["file_rows"] += int(row["component_count"])
    for row in snap.sites:
        national["sites"][row["site_status"]] = national["sites"].get(row["site_status"], 0) + 1
    for entry in counts.values():
        for series, events in entry["recent_events"].items():
            total = national["recent_events"].setdefault(series, dict.fromkeys(EVENTS, 0))
            for event, number in events.items():
                total[event] += number
    sizes = {name: len(content) for name, content in sorted(files.items())}
    sizes[changes_mod.CHANGES_FILE] = len(changes_csv)
    sources = snap.info["sources"]
    assert isinstance(sources, list)  # noqa: S101
    return {
        "snapshot_day": snap.day,
        "window_start": window(snap.day)[0],
        "window_end": window(snap.day)[1],
        "sources": [{k: s[k] for k in ("file", "sha256", "retrieved_utc")} for s in sources],
        "national_counts": national,
        "ids_holding_more_than_one_designation": snap.info["ids_holding_more_than_one_designation"],
        "change_rows_so_far": change_rows,
        "states": sorted(counts),
        "file_bytes": dict(sorted(sizes.items())),
        "snapshot_file_bytes": {k: len(v) for k, v in sorted(snap.files().items())},
        "notes": {k: NOTES[k] for k in ("counts", "state", "window", "updated")},
    }
