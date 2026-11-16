"""Build the tables in ``data/funding/`` from a snapshot and the files in ``reference/funding/``.

Nothing here reads ``raw/``. The same snapshot and reference files always give the same bytes:
rows have a stated order, and no time of a run is written anywhere.

Order of rows: opportunities by Grants.gov id (a number), register documents by document number,
the calendar by date, then kind, then source, then source id.
"""

from __future__ import annotations

import datetime as dt
import re
from collections import Counter
from pathlib import Path
from typing import Any

from healthcenters.common import REFERENCE, csv_bytes, json_bytes, read_csv
from healthcenters.funding.snapshot import DATE_NAMES, MONEY_NAMES, Doc, Snapshot

GRANTS_PAGE = "https://www.grants.gov/search-results-detail/"
WINDOW_DAYS = 60
LIST = " | "
EST_NOTE = "HRSA labels this date as estimated."

FORECAST_EVENTS = (
    ("est_notice_posting", "notice expected"),
    ("est_application_due", "application due"),
    ("est_award", "award expected"),
)
POSTED_EVENTS = (("application_due", "application due"),)
KINDS = ("application due", "notice expected", "award expected", "comments close", "takes effect")
DEADLINE_COLUMNS = (
    "date", "kind", "estimated", "title", "source", "source_id", "url", "status", "note",
)  # fmt: skip

FILES = (
    "opportunities.csv",
    "opportunities.json",
    "register.csv",
    "register.json",
    "deadlines.csv",
    "deadlines.json",
    "index.json",
    "listings_seen.csv",
)


def reference_dir(root: Path) -> Path:
    """Return the folder of the part's reference files."""
    return root / REFERENCE / "funding"


def _flag(value: bool) -> str:
    return "true" if value else "false"


def _term_pattern(term: str) -> re.Pattern[str]:
    """Return the pattern for a term: a match starts a word, in any case; a number ends one too."""
    body = re.escape(term.strip())
    return re.compile(rf"(?<!\w){body}" + (r"(?!\w)" if term.strip().isdigit() else ""), re.I)


def flags(opp: Doc, listing_numbers: set[str], terms: list[str]) -> Doc:
    """Return the two sorting flags of an opportunity and the phrases that matched.

    ``health_center_program`` is true when one of its assistance listing numbers is in
    ``reference/funding/listings.csv``. ``names_health_centers`` is true when its title,
    description or eligibility text holds a phrase from ``reference/funding/terms.csv``.
    """
    text = "\n".join((opp["title"], opp["description"], opp["eligibility"]))
    matched = [t for t in terms if _term_pattern(t).search(text)]
    return {
        "health_center_program": any(x["number"] in listing_numbers for x in opp["listings"]),
        "names_health_centers": bool(matched),
        "matched_terms": matched,
    }


def opportunity_rows(snap: Snapshot, root: Path) -> list[Doc]:
    """Return one row per opportunity: the kept fields, its Grants.gov page and the two flags."""
    listing_numbers = {r["number"] for r in read_csv(reference_dir(root) / "listings.csv")}
    terms = [r["term"] for r in read_csv(reference_dir(root) / "terms.csv")]
    rows = []
    for opp in snap.opportunities:
        row = dict(opp)
        row["grants_gov_url"] = GRANTS_PAGE + opp["id"]
        row.update(flags(opp, listing_numbers, terms))
        rows.append(row)
    return sorted(rows, key=lambda r: int(r["id"]))


def _opportunity_columns() -> list[str]:
    columns = ["id", "number", "title", "title_as_published", "status", "document_kind"]
    columns += ["category", "agency_code", "agency_name", "grants_gov_url"]
    columns += ["listing_numbers", "program_titles"]
    columns += ["health_center_program", "names_health_centers", "matched_terms"]
    for name in DATE_NAMES:
        columns += [f"{name}_as_published", name]
    columns += ["package_ids", "package_opens", "package_closes", "date_conflicts"]
    columns += ["application_due_note", "application_due_note_as_published", "fiscal_year"]
    for name in MONEY_NAMES:
        columns += [f"{name}_as_published", name]
    columns += ["cost_sharing", "applicant_types", "funding_instruments", "funding_categories"]
    columns += ["eligibility", "description", "revision", "change_comment"]
    columns += ["record_change_comment", "more_information_url", "more_information_text"]
    columns += ["attachment_file_names"]
    return columns


def _opportunity_cells(row: Doc) -> dict[str, Any]:
    cells: dict[str, Any] = {
        k: row[k]
        for k in (
            "id", "number", "title", "title_as_published", "status", "document_kind", "category",
            "agency_code", "agency_name", "grants_gov_url", "application_due_note",
            "application_due_note_as_published", "fiscal_year", "eligibility", "description",
            "revision", "change_comment", "record_change_comment", "more_information_url",
            "more_information_text",
        )
    }  # fmt: skip
    cells["listing_numbers"] = LIST.join(x["number"] for x in row["listings"])
    cells["program_titles"] = LIST.join(x["program_title"] for x in row["listings"])
    cells["health_center_program"] = _flag(row["health_center_program"])
    cells["names_health_centers"] = _flag(row["names_health_centers"])
    cells["matched_terms"] = LIST.join(row["matched_terms"])
    for name in DATE_NAMES:
        item = row["dates"].get(name)
        cells[f"{name}_as_published"] = item["as_published"] if item else ""
        cells[name] = item["date"] if item else ""
    packs = row["packages"]
    cells["package_ids"] = LIST.join(p["package_id"] for p in packs)
    for key, out in (("opening", "package_opens"), ("closing", "package_closes")):
        cells[out] = LIST.join(p[key]["date"] for p in packs if p[key])
    cells["date_conflicts"] = LIST.join(row["date_conflicts"])
    for name in MONEY_NAMES:
        cells[f"{name}_as_published"] = row[name]["as_published"]
        value = row[name]["value"]
        cells[name] = "" if value is None else value
    shared = row["cost_sharing"]
    cells["cost_sharing"] = "" if shared is None else _flag(bool(shared))
    for key in ("applicant_types", "funding_instruments", "funding_categories"):
        cells[key] = LIST.join(x["description"] for x in row[key])
    cells["attachment_file_names"] = LIST.join(row["attachment_file_names"])
    return cells


def opportunities_csv(rows: list[Doc]) -> bytes:
    """Return ``opportunities.csv``."""
    columns = _opportunity_columns()
    cells = [_opportunity_cells(r) for r in rows]
    return csv_bytes(columns, [[c[name] for name in columns] for c in cells])


REGISTER_COLUMNS = (
    "document_number", "title", "title_as_published", "type", "action", "action_as_published",
    "agency_names", "publication_date", "comments_close_on", "effective_on", "date_text",
    "date_text_as_published", "abstract", "abstract_as_published", "html_url", "pdf_url",
    "docket_ids", "regulation_id_numbers", "found_by",
)  # fmt: skip


def register_csv(docs: list[Doc]) -> bytes:
    """Return ``register.csv``."""
    body = []
    for doc in docs:
        cells = dict(doc)
        for key in ("agency_names", "docket_ids", "regulation_id_numbers", "found_by"):
            cells[key] = LIST.join(doc[key])
        body.append([cells[c] for c in REGISTER_COLUMNS])
    return csv_bytes(REGISTER_COLUMNS, body)


def deadlines(snap: Snapshot, rows: list[Doc]) -> tuple[list[Doc], Counter[str], int]:
    """Return the calendar, the empty expected dates by kind, and the events left out as old.

    The last number counts dated events before the 60 day window. Dates are measured from
    the snapshot's own day, never from the clock.
    """
    day = dt.date.fromisoformat(snap.meta["day"])
    start = (day - dt.timedelta(days=WINDOW_DAYS)).isoformat()
    events: list[Doc] = []
    undated: Counter[str] = Counter()
    early = 0

    def add(event: Doc) -> None:
        nonlocal early
        if event["date"] < start:
            early += 1
        else:
            events.append(event)

    for row in rows:
        plan = FORECAST_EVENTS if row["document_kind"] == "forecast" else POSTED_EVENTS
        for name, kind in plan:
            item = row["dates"].get(name)
            if not item or not item["date"]:
                undated[kind] += 1
                continue
            estimated = name.startswith("est_")
            note = row["application_due_note"] if kind == "application due" else ""
            add(
                {
                    "date": item["date"], "kind": kind, "estimated": estimated,
                    "title": row["title"], "source": "grants.gov", "source_id": row["id"],
                    "url": row["grants_gov_url"], "status": row["status"],
                    "note": " ".join(x for x in (EST_NOTE if estimated else "", note) if x),
                }
            )  # fmt: skip
    for doc in snap.register:
        for field, kind in (
            ("comments_close_on", "comments close"),
            ("effective_on", "takes effect"),
        ):
            if doc[field]:
                add(
                    {
                        "date": doc[field], "kind": kind, "estimated": False,
                        "title": doc["title"], "source": "federal register",
                        "source_id": doc["document_number"], "url": doc["html_url"],
                        "status": doc["type"], "note": doc["date_text"],
                    }
                )  # fmt: skip
    events.sort(key=lambda e: (e["date"], e["kind"], e["source"], e["source_id"]))
    return events, undated, early


def deadlines_csv(events: list[Doc]) -> bytes:
    """Return ``deadlines.csv``."""
    body = []
    for e in events:
        body.append([_flag(e[c]) if c == "estimated" else e[c] for c in DEADLINE_COLUMNS])
    return csv_bytes(DEADLINE_COLUMNS, body)


def index(
    snap: Snapshot, rows: list[Doc], events: list[Doc], undated: Counter[str], early: int
) -> Doc:
    """Return ``index.json``: the day, counts, and the next ten dated events."""
    day = snap.meta["day"]
    by_kind = Counter(e["kind"] for e in events)
    return {
        "snapshot_day": day,
        "opportunities": {
            "total": len(rows),
            "by_status": dict(sorted(Counter(r["status"] for r in rows).items())),
            "by_document_kind": dict(sorted(Counter(r["document_kind"] for r in rows).items())),
            "health_center_program": sum(1 for r in rows if r["health_center_program"]),
            "names_health_centers": sum(1 for r in rows if r["names_health_centers"]),
            "with_date_conflicts": sum(1 for r in rows if r["date_conflicts"]),
        },
        "register_documents": {
            "total": len(snap.register),
            "by_type": dict(sorted(Counter(d["type"] for d in snap.register).items())),
        },
        "events": {
            "total": len(events),
            "by_kind": {k: by_kind[k] for k in KINDS if by_kind[k]},
            "estimated": sum(1 for e in events if e["estimated"]),
            "firm": sum(1 for e in events if not e["estimated"]),
            "dated_before_the_window_left_out": early,
        },
        "events_without_a_date": {
            "total": sum(undated.values()),
            "by_kind": {k: undated[k] for k in sorted(undated)},
        },
        "next_ten": [e for e in events if e["date"] >= day][:10],
    }


def _listing_order(item: tuple[tuple[str, str], int]) -> tuple[list[int], str]:
    number, title = item[0]
    return [int(part) for part in number.split(".") if part.isdigit()], title


def listings_seen(rows: list[Doc], root: Path) -> bytes:
    """Return ``listings_seen.csv``: every assistance listing number and program title seen."""
    known = {r["number"] for r in read_csv(reference_dir(root) / "listings.csv")}
    seen: Counter[tuple[str, str]] = Counter()
    for row in rows:
        for item in row["listings"]:
            seen[(item["number"], item["program_title"])] += 1
    body = [
        [number, title, count, _flag(number in known)]
        for (number, title), count in sorted(seen.items(), key=_listing_order)
    ]
    return csv_bytes(("number", "program_title", "opportunities", "in_reference_listings"), body)


def build(snap: Snapshot, root: Path) -> dict[str, bytes]:
    """Return every table of ``data/funding/`` (except ``changes.csv``) as bytes, by file name."""
    rows = opportunity_rows(snap, root)
    events, undated, early = deadlines(snap, rows)
    return {
        "opportunities.csv": opportunities_csv(rows),
        "opportunities.json": json_bytes(rows),
        "register.csv": register_csv(snap.register),
        "register.json": json_bytes(snap.register),
        "deadlines.csv": deadlines_csv(events),
        "deadlines.json": json_bytes(events),
        "index.json": json_bytes(index(snap, rows, events, undated, early)),
        "listings_seen.csv": listings_seen(rows, root),
    }
