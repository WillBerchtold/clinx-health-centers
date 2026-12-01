"""Build the tables in ``data/medicare/`` from the snapshot and ``reference/medicare/``.

Nothing here reads ``raw/``. The same inputs always give the same bytes.

Two kinds of table:

The rate line (``rate.csv``, ``gaf.csv``, ``fee-schedule.csv``): Medicare's national per-visit
rate for health centers each year, each with the sentence from CMS that states it. The only
arithmetic is the change from the year before, which must agree with the update CMS states.

The cost reports (``cost-reports.csv``): one row per report as filed, with the kept numbers
side by side. A report is tied to a health center in the ClinX records when its grant field
holds that center's exact grant number, or when ``reference/medicare/ties.csv`` names it with
a reason. A name alone never ties a report. Numbers are never added across reports.
"""

from __future__ import annotations

import re
from collections import Counter
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from healthcenters.common import DATA, REFERENCE, csv_bytes, json_bytes, read_csv
from healthcenters.medicare.measures import MEASURES
from healthcenters.medicare.snapshot import folder as snapshot_folder

# A grant number alone, or in HRSA's award-number form: the grant number with a budget-period
# suffix of two digits, or two and two ("6H80CS0062418", "4 H80CS00453-19-03"). What comes before
# the number cannot change it; any other run of digits after it is not a match ("H80CS000061").
GRANT = re.compile(r"(H80CS\d{5})(?:-?\d{2}(?:-?\d{2})?)?(?![0-9])")
FILES = (
    "rate.csv",
    "gaf.csv",
    "fee-schedule.csv",
    "measures.csv",
    "cost-reports.csv",
    "medicaid.csv",
    "index.json",
)
RATE_COLUMNS = (
    "calendar_year", "base_rate_usd", "change_percent", "update_percent_stated", "update_quote",
    "source_document", "source_url", "source_date", "quote", "retrieved_on",
)  # fmt: skip
MEASURE_COLUMNS = ("code", "group", "worksheet", "line", "column", "where", "label")
REPORT_COLUMNS = (
    "rpt_rec_num", "file_year", "state", "ccn", "status", "fy_begin", "fy_end",
    "name_as_filed", "street_as_filed", "city_as_filed", "zip_as_filed", "grant_field_as_filed",
    "health_center", "grant_number", "tie", "tie_reason",
    *(m.code for m in MEASURES),
)  # fmt: skip
TENTH = Decimal("0.1")
MEDICAID_FIELDS = (
    "method", "base_rate", "yearly_update", "scope_change",
    "managed_care", "billable_visit", "published_rates",
)  # fmt: skip
SHOWN_ONLY_WHEN_CONFIRMED = (
    "value", "quote", "document", "spa", "page", "effective_date",
    "source_url", "saved_copy_sha256", "checker", "last_verified", "next_check",
)  # fmt: skip
SHA256 = re.compile(r"[0-9a-f]{64}")
DAY = re.compile(r"\d{4}-\d{2}-\d{2}")


class BuildError(ValueError):
    """An input breaks a rule of this part."""


def data_dir(root: Path) -> Path:
    """Return the folder of this part's tables."""
    return root / DATA / "medicare"


def _ref(root: Path, name: str) -> list[dict[str, str]]:
    return read_csv(root / REFERENCE / "medicare" / name)


def rate_rows(root: Path) -> list[dict[str, str]]:
    """Return the rate line, each year with its change from the year before.

    The change is worked out from the two rates and must match the update CMS states for that
    year, to a tenth of a point. A year that does not follow the year before is refused.
    """
    rows = sorted(_ref(root, "rate.csv"), key=lambda r: int(r["calendar_year"]))
    out: list[dict[str, str]] = []
    before: dict[str, str] | None = None
    for row in rows:
        if not row["quote"] or row["base_rate_usd"] not in row["quote"]:
            raise BuildError(f"{row['calendar_year']}: the quote does not state the rate")
        change = ""
        if before is not None:
            if int(row["calendar_year"]) != int(before["calendar_year"]) + 1:
                raise BuildError(f"{row['calendar_year']}: the year before is missing")
            ratio = Decimal(row["base_rate_usd"]) / Decimal(before["base_rate_usd"]) - 1
            computed = (ratio * 100).quantize(TENTH, rounding=ROUND_HALF_UP)
            stated = row["update_percent_stated"]
            if stated and f"{stated} percent" not in row["update_quote"]:
                raise BuildError(f"{row['calendar_year']}: no quote states the {stated}% update")
            if stated and abs(computed - Decimal(stated)) > TENTH:
                raise BuildError(
                    f"{row['calendar_year']}: the rates change {computed}%, CMS states {stated}%"
                )
            change = str(computed)
        out.append({**row, "change_percent": change})
        before = row
    return out


def _uds_grants(root: Path) -> dict[str, tuple[str, str]]:
    """Map each grant number in the ClinX records to its health center and state."""
    grants: dict[str, tuple[str, str]] = {}
    for row in read_csv(root / DATA / "records" / "health-centers.csv"):
        grants[row["grant_number"]] = (row["health_center"], row["state"])
    return grants


def _street_number(street: str) -> str:
    """Return a street's leading number (1290 in "1290 Tremont St"), or empty."""
    found = re.match(r"\s*(\d+)", street)
    return found.group(1) if found else ""


def _uds_addresses(root: Path) -> dict[str, set[tuple[str, str]]]:
    """Each health center's (street number, five-digit ZIP) pairs in its HRSA records, any year."""
    places: dict[str, set[tuple[str, str]]] = {}
    for row in read_csv(root / DATA / "records" / "health-centers.csv"):
        number = _street_number(row["street"])
        if number and row["zip"][:5]:
            places.setdefault(row["health_center"], set()).add((number, row["zip"][:5]))
    return places


def _exact(report: dict[str, str], grants: dict[str, tuple[str, str]]) -> str:
    """Return the one records grant number the report's grant field holds exactly, or empty."""
    found = GRANT.findall(report["grant_field_as_filed"].upper().replace(" ", ""))
    exact = [g for g in dict.fromkeys(found) if grants.get(g, ("", ""))[1] == report["state"]]
    return exact[0] if len(exact) == 1 else ""


def _hand_reason(report: dict[str, str], years: list[str], grant: str) -> str:
    field = report["grant_field_as_filed"] or "nothing"
    return (
        f"Its grant field holds {field!r}. The same Medicare number's reports for "
        f"{', '.join(years)} hold this health center's exact grant number {grant}, and this "
        f"report's street number and ZIP ({report['street_as_filed']}, "
        f"{report['zip_as_filed'][:5]}) match the health center's HRSA record."
    )


def report_rows(root: Path) -> list[dict[str, str]]:
    """Return one row per kept report, tied where a rule allows, numbers as filed.

    A report is tied by ``exact_grant`` when its grant field holds one grant number of the same
    state exactly, with no digit running on. A report of a CCN listed in
    ``reference/medicare/ties.csv`` is tied by ``hand_checked`` only when the same CCN has a
    report tied by exact grant to the same health center, and the report's street number and
    five-digit ZIP match that health center's HRSA record in some year. Otherwise its tie is
    ``not_tied`` and it counts toward no health center.
    """
    snap = snapshot_folder(root)
    values: dict[str, dict[str, str]] = {}
    for row in read_csv(snap / "values.csv"):
        values.setdefault(row["rpt_rec_num"], {})[row["measure"]] = row["value"]
    grants = _uds_grants(root)
    centers = dict(grants.values())
    places = _uds_addresses(root)
    hand = {row["ccn"]: row for row in _ref(root, "ties.csv")}
    for row in hand.values():
        if row["health_center"] not in centers:
            raise BuildError(f"ties.csv: {row['health_center']} is not in the records")
        if not row["reason"].strip():
            raise BuildError(f"ties.csv: CCN {row['ccn']} has no reason")
    reports = read_csv(snap / "reports.csv")
    exact = {r["rpt_rec_num"]: _exact(r, grants) for r in reports}
    anchors: dict[tuple[str, str], list[str]] = {}
    for r in reports:
        if exact[r["rpt_rec_num"]]:
            key = (r["ccn"], grants[exact[r["rpt_rec_num"]]][0])
            anchors.setdefault(key, []).append(r["file_year"])
    out = []
    for report in reports:
        tie = {"health_center": "", "grant_number": "", "tie": "not_tied", "tie_reason": ""}
        grant = exact[report["rpt_rec_num"]]
        if grant:
            tie = {
                "health_center": grants[grant][0],
                "grant_number": grant,
                "tie": "exact_grant",
                "tie_reason": "",
            }
        elif report["ccn"] in hand:
            center = hand[report["ccn"]]["health_center"]
            if centers[center] != report["state"]:
                raise BuildError(f"ties.csv: CCN {report['ccn']} is tied across states")
            years = sorted(set(anchors.get((report["ccn"], center), [])))
            place = (_street_number(report["street_as_filed"]), report["zip_as_filed"][:5])
            if years and place in places.get(center, set()):
                center_grant = next(g for g, (c, _) in grants.items() if c == center)
                tie = {
                    "health_center": center,
                    "grant_number": center_grant,
                    "tie": "hand_checked",
                    "tie_reason": _hand_reason(report, years, center_grant),
                }
        kept = values.get(report["rpt_rec_num"], {})
        out.append({**report, **tie, **{m.code: kept.get(m.code, "") for m in MEASURES}})
    return out


def _check_medicaid_row(row: dict[str, str], where: str) -> None:
    """Refuse a Medicaid row that breaks the rule of its status."""
    if row["status"] == "not_confirmed":
        if any(row[c] for c in SHOWN_ONLY_WHEN_CONFIRMED):
            raise BuildError(f"{where}: a field not confirmed holds a value or a source")
        if not row["note"].strip():
            raise BuildError(f"{where}: a field not confirmed needs its note")
    elif row["status"] == "confirmed":
        missing = [c for c in SHOWN_ONLY_WHEN_CONFIRMED if not row[c].strip()]
        if missing:
            raise BuildError(f"{where}: confirmed without {', '.join(missing)}")
        if row["checker"] != "agree":
            raise BuildError(f"{where}: confirmed without the checker's agree")
        if not SHA256.fullmatch(row["saved_copy_sha256"]):
            raise BuildError(f"{where}: the saved copy's checksum is not a SHA-256")
        if not row["source_url"].startswith("https://"):
            raise BuildError(f"{where}: the source is not an https address")
        for day in ("effective_date", "last_verified", "next_check"):
            if not DAY.fullmatch(row[day]):
                raise BuildError(f"{where}: {day} is not a day")
    else:
        raise BuildError(f"{where}: status must be confirmed or not_confirmed")


def medicaid_rows(root: Path) -> list[dict[str, str]]:
    """Return each state's Medicaid payment fields, read so far.

    A field is ``confirmed`` only with its quote, document, page, the checksum of the saved copy
    the quote was matched against, a checker's ``agree`` and the days it was verified and is due
    again. A field that is ``not_confirmed`` holds no value or quote at all, only its note, so a
    guess can never be shown. Every state read has every field once.
    """
    rows = read_csv(root / REFERENCE / "medicaid" / "fields.csv")
    seen: dict[str, set[str]] = {}
    for row in rows:
        where = f"medicaid {row['state']} {row['field']}"
        if row["field"] not in MEDICAID_FIELDS:
            raise BuildError(f"{where}: not a field of this table")
        if row["field"] in seen.setdefault(row["state"], set()):
            raise BuildError(f"{where}: listed twice")
        seen[row["state"]].add(row["field"])
        _check_medicaid_row(row, where)
    for state, fields in seen.items():
        if fields != set(MEDICAID_FIELDS):
            raise BuildError(
                f"medicaid {state}: missing {', '.join(sorted(set(MEDICAID_FIELDS) - fields))}"
            )
    order = {f: i for i, f in enumerate(MEDICAID_FIELDS)}
    return sorted(rows, key=lambda r: (r["state"], order[r["field"]]))


def tables(root: Path) -> dict[str, bytes]:
    """Build every table of this part and return its bytes by file name."""
    rates = rate_rows(root)
    gaf = _ref(root, "gaf.csv")
    fee = _ref(root, "fee-schedule.csv")
    for row in fee:
        if row["conversion_factor"] not in row["quote"]:
            raise BuildError(f"fee-schedule.csv {row['calendar_year']}: quote lacks the factor")
    reports = report_rows(root)
    medicaid = medicaid_rows(root)
    meta = read_json(snapshot_folder(root) / "meta.json")
    ties = Counter(r["tie"] for r in reports)
    index = {
        "part": "medicare",
        "rate_years": [int(r["calendar_year"]) for r in rates],
        "cost_reports": {
            "source": meta,
            "states": sorted({r["state"] for r in reports}),
            "file_years": sorted({int(r["file_year"]) for r in reports}),
            "reports": len(reports),
            "ties": dict(sorted(ties.items())),
            "health_centers_tied": len({r["health_center"] for r in reports if r["health_center"]}),
        },
        "medicaid": {
            "states_read": sorted({r["state"] for r in medicaid}),
            "fields": list(MEDICAID_FIELDS),
            "confirmed": sum(r["status"] == "confirmed" for r in medicaid),
            "not_confirmed": sum(r["status"] == "not_confirmed" for r in medicaid),
        },
        "files": list(FILES),
        "note": (
            "Numbers are as filed in each Medicare cost report. A report covers its own fiscal "
            "year, which is often not a calendar year. Numbers are never added across reports."
        ),
    }
    return {
        "rate.csv": csv_bytes(RATE_COLUMNS, [[r[c] for c in RATE_COLUMNS] for r in rates]),
        "gaf.csv": csv_bytes(tuple(gaf[0]), [list(r.values()) for r in gaf]),
        "fee-schedule.csv": csv_bytes(tuple(fee[0]), [list(r.values()) for r in fee]),
        "measures.csv": csv_bytes(
            MEASURE_COLUMNS,
            [[m.code, m.group, m.worksheet, m.line, m.column, m.where, m.label] for m in MEASURES],
        ),
        "cost-reports.csv": csv_bytes(
            REPORT_COLUMNS, [[r[c] for c in REPORT_COLUMNS] for r in reports]
        ),
        "medicaid.csv": csv_bytes(tuple(medicaid[0]), [list(r.values()) for r in medicaid]),
        "index.json": json_bytes(index),
    }


def read_json(path: Path) -> dict[str, object]:
    """Read a JSON object."""
    import json  # noqa: PLC0415 - only this one place

    document: dict[str, object] = json.loads(path.read_text(encoding="utf-8"))
    return document
