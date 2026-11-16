"""Tests of the funding part, on made-up records in tests/funding/day1 (nothing needs raw/)."""

import json
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from healthcenters import cli as program
from healthcenters.common import read_csv
from healthcenters.funding import cli as funding_cli
from healthcenters.funding import snapshot, tables
from healthcenters.funding.text import Scrubber, day_named, plain_text, text_pair

FIXTURES = Path(__file__).parent / "funding" / "day1"
Edit = Callable[[str, Any], None]


def make_root(tmp_path: Path, day: str = "2026-03-01", edit: Edit | None = None) -> Path:
    """Copy the made-up download to ``tmp_path/raw/funding/<day>`` and add reference files."""
    folder = tmp_path / "raw" / "funding" / day
    folder.mkdir(parents=True, exist_ok=True)
    for path in FIXTURES.glob("*.json"):
        document = json.loads(path.read_text(encoding="utf-8"))
        if edit:
            edit(path.stem, document)
        (folder / path.name).write_text(json.dumps(document), encoding="utf-8")
    ref = tmp_path / "reference" / "funding"
    ref.mkdir(parents=True, exist_ok=True)
    (ref / "listings.csv").write_text("number,program_title\n93.224,Health Center Program\n")
    (ref / "terms.csv").write_text("term\nhealth center\nfederally qualified\nFQHC\n330\n")
    return tmp_path


def run(root: Path, *args: str) -> int:
    return program.main(["--root", str(root), "funding", *args])


def opp(snap: snapshot.Snapshot, opp_id: str) -> dict[str, Any]:
    return next(o for o in snap.opportunities if o["id"] == opp_id)


def test_a_contact_never_comes_through(tmp_path: Path) -> None:
    snap = snapshot.take(make_root(tmp_path))
    blob = json.dumps([snap.opportunities, snap.register, snap.meta])
    for secret in (
        "CONTACT-NAME-MADE-UP",
        "CONTACT-PHONE-MADE-UP",
        "CONTACT-EMAIL-MADE-UP",
        "PUBLISHER-MADE-UP",
        "TOKEN-MADE-UP",
        "HISTORY-ONLY-MARK",
        "EARLIER-FORECAST-MONEY",
        "UNKNOWN-FIELD-MADE-UP",
    ):
        assert secret not in blob
    dropped = snap.meta["dropped_fields_by_name"]
    assert dropped[".data.forecast.agencyContactName"] == 2
    assert dropped[".data.synopsis.agencyContactEmail"] == 1
    assert dropped[".data.publisherUid"] == 2
    assert dropped[snapshot.HISTORY_KEY] == 2
    assert dropped[".register.results[].internal_note"] == 3


def test_an_email_and_a_phone_inside_a_description_are_removed_and_counted(tmp_path: Path) -> None:
    email = "pat" + "@" + "example.test"
    phone = "(555) 010" + "-0199"

    def edit(name: str, doc: Any) -> None:
        if name == "grants-opportunity-900001":
            doc["data"]["forecast"]["forecastDesc"] = (
                f'<p>Write to <a href="mailto:{email}">{email}</a> or call {phone}. '
                "Awards total $1,200,000 and the year 2026-2027 stays.</p>"
            )

    snap = snapshot.take(make_root(tmp_path, edit=edit))
    row = opp(snap, "900001")
    for field in ("description", "description_as_published"):
        assert "@" not in row[field]
        assert "0199" not in row[field]
    assert "$1,200,000" in row["description"]
    assert "2026-2027" in row["description"]
    assert snap.meta["removed_from_free_text_total"] == {"email": 1, "phone": 1}
    assert snap.meta["removed_from_free_text"]["MADE-26-001 forecast description: email"] == 1


def test_text_helpers() -> None:
    assert plain_text("<p>A&nbsp;&amp; B</p><p>C<br>D</p>") == "A & B\nC\nD"
    scrub = Scrubber()
    raw = "Call 301-555-0100, 1-800-555-0100 or +1 (301) 555 0100; mail a" + "@b.example.org."
    assert text_pair(scrub, "x", raw)[1] == "Call ,  or ; mail ."
    assert scrub.removed == {"x: email": 1, "x: phone": 3}
    assert text_pair(Scrubber(), "x", "20,960,000 and 2026-11-16-00-00-00") == (
        "20,960,000 and 2026-11-16-00-00-00",
        "20,960,000 and 2026-11-16-00-00-00",
    )
    assert day_named("Jan 08, 2027 12:00:00 AM EST") == "2027-01-08"
    assert day_named("2027-01-08-00-00-00") == "2027-01-08"
    assert day_named("01/08/2027") == "2027-01-08"
    assert day_named("") == day_named("Foo 99, 2027") == ""


def test_a_title_with_an_entity_is_kept_twice(tmp_path: Path) -> None:
    row = opp(snapshot.take(make_root(tmp_path)), "900001")
    assert row["title_as_published"] == "Made-Up Health Center Growth Program &ndash; Round 1"
    assert row["title"] == "Made-Up Health Center Growth Program \N{EN DASH} Round 1"
    assert row["description"] == "Made-up support for health centers & partners.\nSecond paragraph."


def test_a_forecast_keeps_its_estimated_dates_as_published_and_as_a_day(tmp_path: Path) -> None:
    row = opp(snapshot.take(make_root(tmp_path)), "900001")
    due = row["dates"]["est_application_due"]
    assert due == {"as_published": "May 15, 2026 12:00:00 AM EDT", "date": "2026-05-15"}
    assert row["status"] == "forecasted"
    assert row["document_kind"] == "forecast"
    assert row["estimated_funding"] == {"as_published": "1200000", "value": 1200000}
    assert row["listings"] == [{"number": "93.224", "program_title": "Health Center Program"}]
    assert row["date_conflicts"] == []


def test_a_posted_notice_reads_its_own_block_and_a_mark_stays_a_mark(tmp_path: Path) -> None:
    row = opp(snapshot.take(make_root(tmp_path)), "900002")
    assert row["document_kind"] == "synopsis"
    assert row["dates"]["application_due"]["date"] == "2026-04-10"
    assert row["dates"]["earlier_est_application_due"]["date"] == "2026-03-31"
    assert "est_application_due" not in row["dates"]
    assert row["number_of_awards"] == {"as_published": "None", "value": None}
    assert row["cost_sharing"] is True
    assert row["attachment_file_names"] == ["MADE-26-002 Full Announcement.pdf"]
    assert row["packages"][0]["closing"]["date"] == "2026-04-10"


def test_two_fields_that_disagree_about_a_day_are_both_kept_and_listed(tmp_path: Path) -> None:
    def edit(name: str, doc: Any) -> None:
        if name == "grants-opportunity-900002":
            doc["data"]["synopsis"]["responseDateStr"] = "2026-04-11-00-00-00"

    row = opp(snapshot.take(make_root(tmp_path, edit=edit)), "900002")
    assert row["dates"]["application_due"]["other_field_date"] == "2026-04-11"
    assert any("application_due" in c for c in row["date_conflicts"])


def test_a_register_document_found_by_both_questions_is_one_row(tmp_path: Path) -> None:
    snap = snapshot.take(make_root(tmp_path))
    by_number = {d["document_number"]: d for d in snap.register}
    assert sorted(by_number) == ["2026-00001", "2026-00002"]
    assert by_number["2026-00002"]["found_by"] == ["any-agency-fqhc", "hrsa-health-center"]
    assert by_number["2026-00001"]["found_by"] == ["hrsa-health-center"]
    assert by_number["2026-00001"]["title"] == "Made-Up Information Collection & Comment Request"
    assert by_number["2026-00001"]["title_as_published"].endswith("&amp; Comment Request")


def test_a_snapshot_needs_every_listed_record(tmp_path: Path) -> None:
    root = make_root(tmp_path)
    (root / "raw" / "funding" / "2026-03-01" / "grants-opportunity-900002.json").unlink()
    with pytest.raises(ValueError, match="900002"):
        snapshot.take(root)


def test_flags_sort_the_list_and_name_the_phrase(tmp_path: Path) -> None:
    root = make_root(tmp_path)
    rows = {r["id"]: r for r in tables.opportunity_rows(snapshot.take(root), root)}
    assert rows["900001"]["health_center_program"] is True
    assert rows["900001"]["names_health_centers"] is True
    assert rows["900001"]["matched_terms"] == ["health center"]
    assert rows["900002"]["health_center_program"] is False
    assert rows["900002"]["names_health_centers"] is False
    assert rows["900002"]["matched_terms"] == []
    assert rows["900001"]["grants_gov_url"] == "https://www.grants.gov/search-results-detail/900001"


def test_the_calendar_marks_estimates_and_measures_from_the_snapshot_day(tmp_path: Path) -> None:
    root = make_root(tmp_path)
    run(root, "snapshot")
    run(root, "build")
    rows = read_csv(root / "data" / "funding" / "deadlines.csv")
    assert list(rows[0]) == list(tables.DEADLINE_COLUMNS)
    got = [(r["date"], r["kind"], r["estimated"], r["source_id"]) for r in rows]
    assert got == [
        ("2026-03-20", "notice expected", "true", "900001"),
        ("2026-04-10", "application due", "false", "900002"),
        ("2026-04-20", "comments close", "false", "2026-00001"),
        ("2026-05-15", "application due", "true", "900001"),
        ("2026-06-01", "takes effect", "false", "2026-00002"),
        ("2026-08-01", "award expected", "true", "900001"),
    ]
    first = rows[0]
    assert first["note"] == "HRSA labels this date as estimated."
    assert first["url"] == "https://www.grants.gov/search-results-detail/900001"
    index = json.loads((root / "data" / "funding" / "index.json").read_text())
    assert index["snapshot_day"] == "2026-03-01"
    assert index["events"]["estimated"] == 3
    assert index["events"]["firm"] == 3
    assert [e["date"] for e in index["next_ten"]] == [r["date"] for r in rows]
    assert index["events_without_a_date"]["total"] == 0


def test_old_events_outside_sixty_days_are_left_out_and_empty_dates_are_counted(
    tmp_path: Path,
) -> None:
    def edit(name: str, doc: Any) -> None:
        if name == "grants-opportunity-900001":
            doc["data"]["forecast"]["estSynopsisPostingDate"] = ""
            doc["data"]["forecast"]["estAwardDate"] = "Nov 30, 2025 12:00:00 AM EST"
            doc["data"]["forecast"]["estAwardDateStr"] = "2025-11-30-00-00-00"

    root = make_root(tmp_path, edit=edit)
    snap = snapshot.take(root)
    rows = tables.opportunity_rows(snap, root)
    events, undated, early = tables.deadlines(snap, rows)
    assert early == 1
    assert undated == {"notice expected": 1}
    assert "award expected" not in {e["kind"] for e in events}


def test_the_first_snapshot_writes_no_changes_and_a_second_run_adds_nothing(tmp_path: Path) -> None:
    root = make_root(tmp_path)
    assert run(root, "snapshot") == 0
    changes = root / "data" / "funding" / "changes.csv"
    assert read_csv(changes) == []
    assert run(root, "snapshot") == 0
    assert read_csv(changes) == []


def test_what_changed_between_two_snapshots(tmp_path: Path) -> None:
    root = make_root(tmp_path)
    run(root, "snapshot")

    def later(name: str, doc: Any) -> None:
        data = doc.get("data", {})
        if name == "grants-opportunity-900001":
            data["forecast"]["estApplicationResponseDate"] = "Jun 12, 2026 12:00:00 AM EDT"
            data["forecast"]["estApplicationResponseDateStr"] = "2026-06-12-00-00-00"
            data["forecast"]["awardCeiling"] = "450000"
        if name == "grants-opportunity-900002":
            data["ost"] = "ARCHIVED"
        if name == "grants-search-00000":
            doc["data"]["oppHits"] = doc["data"]["oppHits"][:1]
        if name == "register-hrsa-health-center-01":
            extra = dict(doc["results"][0], document_number="2026-00003")
            doc["results"].append(extra)

    make_root(tmp_path, day="2026-03-08", edit=later)
    (root / "raw" / "funding" / "2026-03-08" / "grants-opportunity-900002.json").unlink()
    assert run(root, "snapshot") == 0
    rows = read_csv(root / "data" / "funding" / "changes.csv")
    got = [(r["change"], r["source_id"], r["field"], r["before"], r["after"]) for r in rows]
    assert got == [
        ("no longer listed", "900002", "", "posted", ""),
        ("changed", "900001", "est_application_due", "May 15, 2026 12:00:00 AM EDT",
         "Jun 12, 2026 12:00:00 AM EDT"),
        ("changed", "900001", "award_ceiling", "400000", "450000"),
        ("appeared", "2026-00003", "", "", "Notice"),
    ]  # fmt: skip
    assert {r["day"] for r in rows} == {"2026-03-08"}
    assert run(root, "snapshot") == 0
    assert len(read_csv(root / "data" / "funding" / "changes.csv")) == 4


def test_an_opportunity_that_appears_is_a_change(tmp_path: Path) -> None:
    root = make_root(tmp_path)
    old = snapshot.take(root)
    smaller = snapshot.Snapshot(old.opportunities[:1], old.register, old.meta)
    rows = snapshot.changes(smaller, old)
    assert [(r["change"], r["source_id"]) for r in rows] == [("appeared", "900002")]


def test_check_passes_on_a_fresh_build_and_fails_when_a_file_is_edited(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = make_root(tmp_path)
    run(root, "snapshot")
    run(root, "build")
    assert run(root, "check") == 0
    again = {p.name: p.read_bytes() for p in (root / "data" / "funding").iterdir()}
    run(root, "build")
    assert again == {p.name: p.read_bytes() for p in (root / "data" / "funding").iterdir()}
    target = root / "data" / "funding" / "deadlines.csv"
    target.write_text(target.read_text() + "x\n")
    assert run(root, "check") == 1
    assert "deadlines.csv differs" in capsys.readouterr().err


def test_check_refuses_an_email_address_in_a_data_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = make_root(tmp_path)
    run(root, "snapshot")
    run(root, "build")
    (root / "reference" / "funding" / "terms.csv").write_text("term\nname" + "@x.example.org\n")
    assert funding_cli.problems(root)
    assert "holds an email address" in "\n".join(funding_cli.problems(root))
    capsys.readouterr()


def test_build_without_a_snapshot_says_so(tmp_path: Path) -> None:
    assert run(shutil.copytree(FIXTURES, tmp_path / "empty"), "build") == 1
