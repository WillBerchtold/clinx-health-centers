"""Keep the listed fields of the saved Grants.gov and Federal Register answers, and nothing else.

The saved answers (under ``raw/funding/<day>/``) name an agency contact for every funding notice
and carry every earlier revision of each notice. This module reads them and writes a small
copy to ``snapshots/funding/latest/``. The rule is to keep only what is on the list below. A
field the program does not know is dropped and counted by name, never copied.

The agency contact's name, phone and email, the publisher id and the revision history are
never on the list. Free text written by the agency has HTML turned into plain text, and every
email address and phone number inside it is removed and counted.

It also compares the snapshot it is about to replace with the new one, and returns what changed.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from healthcenters.common import SNAPSHOTS, json_bytes, sha256_file, write_if_changed
from healthcenters.funding.fetch import GROUP, REGISTER_FIELDS
from healthcenters.funding.text import Scrubber, day_named, text_pair
from healthcenters.reader import latest

Doc = dict[str, Any]

SEARCH_FILE = "grants-search-00000.json"
LATEST = Path(SNAPSHOTS) / GROUP / "latest"
HISTORY_KEY = ".data.opportunityHistoryDetails[] (every field of every earlier revision)"

# Kept fields of a Grants.gov record, written as paths below the answer's ``data`` object.
_COMMON = (
    "id",
    "opportunityNumber",
    "opportunityTitle",
    "docType",
    "ost",
    "revision",
    "cfdas[].cfdaNumber",
    "cfdas[].programTitle",
    "opportunityCategory.description",
    "agencyDetails.agencyCode",
    "agencyDetails.agencyName",
    "originalDueDate",
    "originalDueDateDesc",
    "modifiedComments",
    "opportunityPkgs[].packageId",
    "opportunityPkgs[].openingDate",
    "opportunityPkgs[].openingDateStr",
    "opportunityPkgs[].closingDate",
    "opportunityPkgs[].closingDateStr",
    "synopsisAttachmentFolders[].synopsisAttachments[].fileName",
)
_SHARED_BLOCK = (
    "postingDate",
    "postingDateStr",
    "archiveDate",
    "archiveDateStr",
    "costSharing",
    "numberOfAwards",
    "estimatedFunding",
    "awardCeiling",
    "awardFloor",
    "applicantEligibilityDesc",
    "lastUpdatedDate",
    "modComments",
    "applicantTypes[].id",
    "applicantTypes[].description",
    "fundingInstruments[].id",
    "fundingInstruments[].description",
    "fundingActivityCategories[].id",
    "fundingActivityCategories[].description",
)
_FORECAST_ONLY = (
    "fiscalYear",
    "forecastDesc",
    "estApplicationResponseDateDesc",
    "fundingDescLinkUrl",
    "fundingDescLinkDesc",
)
_ESTIMATES = (
    "estSynopsisPostingDate",
    "estSynopsisPostingDateStr",
    "estApplicationResponseDate",
    "estApplicationResponseDateStr",
    "estAwardDate",
    "estAwardDateStr",
    "estProjectStartDate",
    "estProjectStartDateStr",
)
_SYNOPSIS_ONLY = ("synopsisDesc", "responseDate", "responseDateStr", "responseDateDesc")
_SEARCH_KEPT = ("openDate", "closeDate", "oppStatus")

# Names of the dates in a snapshot, in the order the tables list them.
DATE_NAMES = (
    "forecast_posted",
    "notice_posted",
    "archive",
    "last_changed",
    "est_notice_posting",
    "est_application_due",
    "est_award",
    "est_project_start",
    "application_due",
    "original_application_due",
    "earlier_est_notice_posting",
    "earlier_est_application_due",
    "earlier_est_award",
    "earlier_est_project_start",
    "search_open",
    "search_close",
)
MONEY_NAMES = ("estimated_funding", "award_ceiling", "award_floor", "number_of_awards")
# What a change is reported for: the status, these dates and every money field.
WATCHED_DATES = tuple(
    n for n in DATE_NAMES if n not in ("last_changed", "search_open", "search_close")
    and not n.startswith("earlier_")
)  # fmt: skip

_DIGITS = re.compile(r"\d+")
_REGISTER_FILE = re.compile(r"^register-(?P<question>.+)-\d+\.json$")


@dataclass(frozen=True)
class Snapshot:
    """The kept part of one download day."""

    opportunities: list[Doc]
    register: list[Doc]
    meta: Doc


def _leaves(node: object, path: str) -> list[str]:
    """Return the path of every value in a JSON document; an empty list or object counts as one."""
    if isinstance(node, dict):
        if not node:
            return [path]
        return [leaf for key, value in node.items() for leaf in _leaves(value, f"{path}.{key}")]
    if isinstance(node, list):
        if not node:
            return [path + "[]"]
        return [leaf for value in node for leaf in _leaves(value, path + "[]")]
    return [path]


def _kept_paths(doc_type: str) -> set[str]:
    """Return the paths kept for a record of this kind (``forecast`` or ``synopsis``)."""
    kept = {f".data.{p}" for p in _COMMON}
    if doc_type == "synopsis":
        kept |= {f".data.synopsis.{p}" for p in (*_SHARED_BLOCK, *_SYNOPSIS_ONLY)}
        # The notice grew out of a forecast; the forecast's own dates are kept as earlier dates.
        kept |= {f".data.forecast.{p}" for p in ("postingDate", "postingDateStr", *_ESTIMATES)}
    else:
        kept |= {f".data.forecast.{p}" for p in (*_SHARED_BLOCK, *_FORECAST_ONLY, *_ESTIMATES)}
    return kept


def _dropped_in(answer: Doc, doc_type: str) -> set[str]:
    """Return the names of the fields of one saved answer that are not kept."""
    kept = _kept_paths(doc_type)
    dropped: set[str] = set()
    for leaf in _leaves(answer, ""):
        if leaf.startswith(".data.opportunityHistoryDetails[]"):
            dropped.add(HISTORY_KEY)
        elif leaf not in kept and not any(k.startswith(leaf + ".") for k in kept):
            dropped.add(leaf)
    return dropped


def _date(text: object, twin: object = None) -> Doc | None:
    """Return a published date and the day it names, or None if the record gives none."""
    if not isinstance(text, str) or not text.strip():
        return None
    out: Doc = {"as_published": text, "date": day_named(text)}
    if isinstance(twin, str) and twin.strip() and day_named(twin) != out["date"]:
        out["other_field_date"] = day_named(twin)
    return out


def _number(raw: object) -> Doc:
    """Return a money or count cell as published, with its exact integer when it is one."""
    text = "" if raw is None else str(raw)
    value = int(text) if _DIGITS.fullmatch(text) else None
    return {"as_published": text, "value": value}


def _listing(items: object, keys: tuple[str, ...]) -> list[Doc]:
    rows = items if isinstance(items, list) else []
    return [{k: str(row.get(k, "")) for k in keys} for row in rows if isinstance(row, dict)]


def _conflicts(dates: dict[str, Doc], packages: list[Doc]) -> list[str]:
    """List every place where two fields of one record name different days."""
    found = []
    for name in DATE_NAMES:
        item = dates.get(name)
        if item and "other_field_date" in item:
            first = item["date"] or "unreadable"
            other = item["other_field_date"] or "unreadable"
            found.append(f"{name}: {first} in the text, {other} in the second field")
    due: dict[str, set[str]] = {}
    for name in ("application_due", "original_application_due", "search_close"):
        if name in dates and dates[name]["date"]:
            due.setdefault(dates[name]["date"], set()).add(name)
    for pack in packages:
        closing = pack.get("closing")
        if closing and closing["date"]:
            due.setdefault(closing["date"], set()).add("package_closes")
    if len(due) > 1:
        found.append(
            "application due dates differ: "
            + ", ".join(f"{day} ({'/'.join(sorted(n))})" for day, n in sorted(due.items()))
        )
    return found


def _text_fields(out: Doc, scrub: Scrubber, label: str, key: str, raw: object) -> None:
    """Put a free-text value in ``out`` twice: ``key_as_published`` and ``key`` (plain text)."""
    published, plain = text_pair(scrub, label, raw)
    out[f"{key}_as_published"] = published
    out[key] = plain


def opportunity(answer: Doc, hit: Doc, scrub: Scrubber) -> Doc:
    """Return the kept fields of one Grants.gov record. ``hit`` is its line of the search answer."""
    data: Doc = answer["data"]
    kind = str(data["docType"])
    block: Doc = data.get(kind) or {}
    earlier: Doc = data.get("forecast") or {}
    number = str(data["opportunityNumber"])
    label = f"{number} {kind}"
    agency: Doc = data.get("agencyDetails") or {}
    out: Doc = {
        "id": str(data["id"]),
        "number": number,
        "status": str(data.get("ost", "")).lower(),
        "document_kind": kind,
        "category": str((data.get("opportunityCategory") or {}).get("description", "")),
        "agency_code": str(agency.get("agencyCode", "")),
        "agency_name": str(agency.get("agencyName", "")),
        "revision": data.get("revision"),
        "fiscal_year": block.get("fiscalYear"),
        "listings": [
            {"number": r["cfdaNumber"], "program_title": r["programTitle"]}
            for r in _listing(data.get("cfdas"), ("cfdaNumber", "programTitle"))
        ],
        "applicant_types": _listing(block.get("applicantTypes"), ("id", "description")),
        "funding_instruments": _listing(block.get("fundingInstruments"), ("id", "description")),
        "funding_categories": _listing(
            block.get("fundingActivityCategories"), ("id", "description")
        ),
        "cost_sharing": block.get("costSharing"),
    }  # fmt: skip
    _text_fields(out, scrub, f"{label} title", "title", data.get("opportunityTitle"))
    out["title"] = out["title"].replace("\n", " ")
    _text_fields(
        out,
        scrub,
        f"{label} description",
        "description",
        block.get("forecastDesc" if kind == "forecast" else "synopsisDesc"),
    )
    _text_fields(
        out, scrub, f"{label} eligibility", "eligibility", block.get("applicantEligibilityDesc")
    )
    _text_fields(out, scrub, f"{label} change comment", "change_comment", block.get("modComments"))
    _text_fields(
        out,
        scrub,
        f"{label} record change comment",
        "record_change_comment",
        data.get("modifiedComments"),
    )
    due_note = block.get("estApplicationResponseDateDesc") or block.get("responseDateDesc")
    _text_fields(
        out,
        scrub,
        f"{label} due date note",
        "application_due_note",
        due_note or data.get("originalDueDateDesc"),
    )
    _text_fields(
        out,
        scrub,
        f"{label} more information",
        "more_information_text",
        block.get("fundingDescLinkDesc"),
    )
    out["more_information_url"] = str(block.get("fundingDescLinkUrl") or "")  # fmt: skip
    for name, raw in (
        ("estimated_funding", block.get("estimatedFunding")),
        ("award_ceiling", block.get("awardCeiling")),
        ("award_floor", block.get("awardFloor")),
        ("number_of_awards", block.get("numberOfAwards")),
    ):
        out[name] = _number(raw)

    dates: dict[str, Doc] = {}

    def put(name: str, text: object, twin: object = None) -> None:
        if item := _date(text, twin):
            dates[name] = item

    if kind == "forecast":
        put("forecast_posted", block.get("postingDate"), block.get("postingDateStr"))
        prefix = ""
    else:
        put("forecast_posted", earlier.get("postingDate"), earlier.get("postingDateStr"))
        put("notice_posted", block.get("postingDate"), block.get("postingDateStr"))
        put("application_due", block.get("responseDate"), block.get("responseDateStr"))
        prefix = "earlier_"
    put("archive", block.get("archiveDate"), block.get("archiveDateStr"))
    put("last_changed", block.get("lastUpdatedDate"))
    estimates = block if kind == "forecast" else earlier
    for name, field in (
        ("est_notice_posting", "estSynopsisPostingDate"),
        ("est_application_due", "estApplicationResponseDate"),
        ("est_award", "estAwardDate"),
        ("est_project_start", "estProjectStartDate"),
    ):
        put(prefix + name, estimates.get(field), estimates.get(field + "Str"))
    put("original_application_due", data.get("originalDueDate"))
    put("search_open", hit.get("openDate"))
    put("search_close", hit.get("closeDate"))
    out["dates"] = dates

    packages = []
    for pack in data.get("opportunityPkgs") or []:
        opening = _date(pack.get("openingDate"), pack.get("openingDateStr"))
        closing = _date(pack.get("closingDate"), pack.get("closingDateStr"))
        packages.append(
            {"package_id": str(pack.get("packageId", "")), "opening": opening, "closing": closing}
        )
    out["packages"] = packages
    files = [
        str(att["fileName"])
        for folder in data.get("synopsisAttachmentFolders") or []
        for att in folder.get("synopsisAttachments") or []
        if att.get("fileName")
    ]
    out["attachment_file_names"] = files
    out["date_conflicts"] = _conflicts(dates, packages)
    return out


def register_document(doc: Doc, found_by: list[str], scrub: Scrubber) -> Doc:
    """Return the kept fields of one Federal Register document."""
    number = str(doc["document_number"])
    out: Doc = {
        "document_number": number,
        "type": doc.get("type") or "",
        "agency_names": list(doc.get("agency_names") or []),
        "publication_date": doc.get("publication_date") or "",
        "comments_close_on": doc.get("comments_close_on") or "",
        "effective_on": doc.get("effective_on") or "",
        "html_url": doc.get("html_url") or "",
        "pdf_url": doc.get("pdf_url") or "",
        "docket_ids": list(doc.get("docket_ids") or []),
        "regulation_id_numbers": list(doc.get("regulation_id_numbers") or []),
        "found_by": sorted(found_by),
    }
    for key, field in (
        ("title", "title"),
        ("action", "action"),
        ("date_text", "dates"),
        ("abstract", "abstract"),
    ):
        _text_fields(out, scrub, f"register {number} {field}", key, doc.get(field))
    out["title"] = out["title"].replace("\n", " ")
    return out


def _read_json(path: Path) -> Doc:
    value: Doc = json.loads(path.read_text(encoding="utf-8"))
    return value


def take(root: Path, day: str | None = None) -> Snapshot:
    """Read the saved answers of one day (the newest by default) and keep the listed fields."""
    folder = latest(root, GROUP, SEARCH_FILE).parent if day is None else root / "raw" / GROUP / day
    day = folder.name
    scrub = Scrubber()
    read: list[Path] = []
    dropped: Counter[str] = Counter()

    search = _read_json(folder / SEARCH_FILE)
    read.append(folder / SEARCH_FILE)
    hits = {str(h["id"]): h for h in search["data"]["oppHits"]}
    for hit in hits.values():
        dropped.update(f".search.oppHits[].{k}" for k in hit if k not in _SEARCH_KEPT)
    for key in search:
        dropped[f".search.{key}" if key != "data" else ".search.data (all but oppHits)"] += 1

    opportunities = []
    for path in sorted(folder.glob("grants-opportunity-*.json")):
        answer = _read_json(path)
        read.append(path)
        opp_id = str(answer["data"]["id"])
        if opp_id not in hits:
            raise ValueError(f"{path.name}: the search answer does not list opportunity {opp_id}")
        dropped.update(_dropped_in(answer, str(answer["data"]["docType"])))
        opportunities.append(opportunity(answer, hits[opp_id], scrub))
    missing = sorted(set(hits) - {o["id"] for o in opportunities})
    if missing:
        raise ValueError(f"no saved record for opportunity {', '.join(missing)}")
    opportunities.sort(key=lambda o: int(o["id"]))

    found: dict[str, tuple[Doc, list[str]]] = {}
    for path in sorted(folder.glob("register-*.json")):
        match = _REGISTER_FILE.match(path.name)
        if not match:
            continue
        read.append(path)
        for doc in _read_json(path).get("results", []):
            dropped.update(f".register.results[].{k}" for k in doc if k not in REGISTER_FIELDS)
            entry = found.setdefault(str(doc["document_number"]), (doc, []))
            if match["question"] not in entry[1]:
                entry[1].append(match["question"])
    register = [register_document(doc, by, scrub) for doc, by in found.values()]
    register.sort(key=lambda d: d["document_number"])

    meta: Doc = {
        "day": day,
        "files": [{"file": p.name, "sha256": sha256_file(p)} for p in read],
        "counts": {
            "opportunities": len(opportunities),
            "register_documents": len(register),
            "opportunities_by_status": dict(Counter(o["status"] for o in opportunities)),
            "opportunities_with_date_conflicts": sum(
                1 for o in opportunities if o["date_conflicts"]
            ),
        },
        "dropped_fields_by_name": {k: dropped[k] for k in sorted(dropped)},
        "removed_from_free_text": {k: scrub.removed[k] for k in sorted(scrub.removed)},
        "removed_from_free_text_total": {
            kind: sum(n for k, n in scrub.removed.items() if k.endswith(f": {kind}"))
            for kind in ("email", "phone")
        },
    }  # fmt: skip
    return Snapshot(opportunities, register, meta)


def write(root: Path, snap: Snapshot) -> bool:
    """Write the snapshot to ``snapshots/funding/latest/``. Return whether any file changed."""
    changed = False
    for name, content in (
        ("opportunities.json", snap.opportunities),
        ("register.json", snap.register),
        ("snapshot.json", snap.meta),
    ):
        changed |= write_if_changed(root / LATEST / name, json_bytes(content))
    return changed


def read(root: Path) -> Snapshot | None:
    """Read ``snapshots/funding/latest/``, or return None if there is none yet."""
    folder = root / LATEST
    if not (folder / "snapshot.json").exists():
        return None
    opportunities: list[Doc] = json.loads((folder / "opportunities.json").read_text("utf-8"))
    register: list[Doc] = json.loads((folder / "register.json").read_text("utf-8"))
    return Snapshot(opportunities, register, _read_json(folder / "snapshot.json"))


def _shown(item: Doc | None, key: str = "as_published") -> str:
    return "" if item is None else str(item[key])


def changes(old: Snapshot, new: Snapshot) -> list[Doc]:
    """List what differs between two snapshots, as rows for ``data/funding/changes.csv``.

    A row says what changed and gives the value before and after. It never says why: the files
    do not. An opportunity that is no longer listed may have closed, been archived or been
    withdrawn; the row says only that it is no longer listed.
    """
    day = new.meta["day"]
    rows: list[Doc] = []

    def row(kind: str, who: tuple[str, str, str], field: str, a: str, b: str) -> None:
        source, ident, title = who
        rows.append(
            {"day": day, "change": kind, "source": source, "source_id": ident, "title": title,
             "field": field, "before": a, "after": b}
        )  # fmt: skip

    before = {o["id"]: o for o in old.opportunities}
    after = {o["id"]: o for o in new.opportunities}
    for ident in sorted(after, key=int):
        if ident not in before:
            who = ("grants.gov", ident, after[ident]["title"])
            row("appeared", who, "", "", after[ident]["status"])
    for ident in sorted(before, key=int):
        if ident not in after:
            who = ("grants.gov", ident, before[ident]["title"])
            row("no longer listed", who, "", before[ident]["status"], "")
    for ident in sorted(set(before) & set(after), key=int):
        a, b = before[ident], after[ident]
        who = ("grants.gov", ident, b["title"])
        if a["status"] != b["status"]:
            row("changed", who, "status", a["status"], b["status"])
        for name in WATCHED_DATES:
            x, y = _shown(a["dates"].get(name)), _shown(b["dates"].get(name))
            if x != y:
                row("changed", who, name, x, y)
        for name in MONEY_NAMES:
            x, y = a[name]["as_published"], b[name]["as_published"]
            if x != y:
                row("changed", who, name, x, y)
    known = {d["document_number"] for d in old.register}
    for doc in new.register:
        if doc["document_number"] not in known:
            row(
                "appeared",
                ("federal register", doc["document_number"], doc["title"]),
                "",
                "",
                doc["type"],
            )
    return rows
