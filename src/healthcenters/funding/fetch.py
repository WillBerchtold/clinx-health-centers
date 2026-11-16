"""Ask Grants.gov and the Federal Register for what the funding calendar is built from.

Both are official data services that need no key. Three questions are asked:

1. Grants.gov, ``search2``: every forecast or posted opportunity of the Health Resources and
   Services Administration (HRSA), the agency that funds the Health Center Program.
2. Grants.gov, ``fetchOpportunity``: the full record of each opportunity found in 1.
3. The Federal Register: documents of the last ``MONTHS_BACK`` months that either come from HRSA
   and name health centers, or come from any agency and name federally qualified health centers.

The answers are saved as they arrive under ``raw/funding/<day>/``. They name agency contacts,
so they stay out of git; ``snapshot.py`` keeps the listed fields only.
"""

from __future__ import annotations

import datetime as dt
import json
import time
import urllib.parse
from pathlib import Path

from healthcenters.reader import Download, download, utc_now

GROUP = "funding"
GRANTS = "https://api.grants.gov/v1/api"
REGISTER = "https://www.federalregister.gov/api/v1/documents.json"
AGENCY = "HHS-HRSA"
STATUSES = "forecasted|posted"
PAGE = 200
PAUSE_SECONDS = 0.6
MONTHS_BACK = 12

REGISTER_FIELDS = (
    "document_number",
    "title",
    "type",
    "action",
    "agency_names",
    "publication_date",
    "comments_close_on",
    "effective_on",
    "dates",
    "abstract",
    "html_url",
    "pdf_url",
    "docket_ids",
    "regulation_id_numbers",
)

REGISTER_QUESTIONS = {
    "hrsa-health-center": {
        "conditions[term]": '"health center"',
        "conditions[agencies][]": "health-resources-and-services-administration",
    },
    "any-agency-fqhc": {"conditions[term]": '"federally qualified health center"'},
}


def _post(root: Path, day: str, file: str, endpoint: str, payload: dict[str, object]) -> Download:
    body = json.dumps(payload, sort_keys=True).encode("utf-8")
    return download(root, GROUP, file, f"{GRANTS}/{endpoint}", body=body, day=day, timeout=120)


def fetch_grants(root: Path, day: str) -> list[Download]:
    """Save HRSA's forecast and posted opportunities, then each one's full record."""
    done: list[Download] = []
    ids: list[str] = []
    start = 0
    while True:
        page = _post(
            root,
            day,
            f"grants-search-{start:05d}.json",
            "search2",
            {"agencies": AGENCY, "oppStatuses": STATUSES, "rows": PAGE, "startRecordNum": start},
        )
        done.append(page)
        answer = json.loads(page.path.read_text(encoding="utf-8"))
        hits = answer.get("data", {}).get("oppHits", [])
        ids.extend(str(hit["id"]) for hit in hits)
        start += PAGE
        if len(hits) < PAGE or start >= int(answer.get("data", {}).get("hitCount", 0)):
            break
        time.sleep(PAUSE_SECONDS)
    for opportunity in sorted(set(ids), key=int):
        time.sleep(PAUSE_SECONDS)
        done.append(
            _post(
                root,
                day,
                f"grants-opportunity-{opportunity}.json",
                "fetchOpportunity",
                {"opportunityId": int(opportunity)},
            )
        )
    return done


def fetch_register(root: Path, day: str) -> list[Download]:
    """Save the Federal Register's documents for each question, page by page."""
    since = (dt.date.fromisoformat(day) - dt.timedelta(days=31 * MONTHS_BACK)).isoformat()
    done: list[Download] = []
    for name, conditions in REGISTER_QUESTIONS.items():
        page = 1
        while True:
            query: list[tuple[str, str]] = [
                *conditions.items(),
                ("conditions[publication_date][gte]", since),
                ("order", "newest"),
                ("per_page", "100"),
                ("page", str(page)),
                *(("fields[]", field) for field in REGISTER_FIELDS),
            ]
            url = REGISTER + "?" + urllib.parse.urlencode(query)
            got = download(
                root, GROUP, f"register-{name}-{page:02d}.json", url, day=day, timeout=120
            )
            done.append(got)
            answer = json.loads(got.path.read_text(encoding="utf-8"))
            if page >= int(answer.get("total_pages", 1) or 1):
                break
            page += 1
            time.sleep(PAUSE_SECONDS)
    return done


def fetch(root: Path, day: str | None = None) -> list[Download]:
    """Ask all three questions and return what was saved."""
    day = day or utc_now().strftime("%Y-%m-%d")
    return [*fetch_grants(root, day), *fetch_register(root, day)]
