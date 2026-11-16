"""Tests of the cell rules, the kind rule list and the sums read from titles."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from healthcenters.records import rules
from healthcenters.records.kinds import Entry, classify, load_rules
from healthcenters.records.sums import check_rule, layout_of, parse_rules

ROOT = Path(__file__).resolve().parents[1]


def test_parse_number_is_exact() -> None:
    assert rules.parse_number("1e+05") == Decimal(100000)
    assert rules.exact_text(Decimal("1e+05")) == "100000"
    assert rules.parse_number("12,345") is None
    assert rules.parse_number("$5") is None
    assert rules.parse_number("--") is None
    assert rules.parse_number("0.1") == Decimal("0.1")


def test_small_count_is_one_to_fifteen_whole() -> None:
    assert not rules.is_small_count(Decimal(0))
    assert rules.is_small_count(Decimal(1))
    assert rules.is_small_count(Decimal(15))
    assert not rules.is_small_count(Decimal(16))
    assert not rules.is_small_count(Decimal("1.5"))


def test_marks_stay_marks() -> None:
    assert rules.mark_of("-") == "no_entry"
    assert rules.mark_of("--") == "withheld_small"
    assert rules.mark_of("---") == "withheld_confidential"
    assert rules.mark_of("5") == ""


def test_person_columns() -> None:
    assert rules.is_person_column("ProjectDirector")
    assert rules.is_person_column("ProjectDirectorEmail")
    assert not rules.is_person_column("HealthCenterCity")


def _entry(**kw: str) -> Entry:
    base = {
        "uiid": "T1_L1_Ca",
        "table_name": "Table 1",
        "row_number": "L1",
        "row_title": "Row",
        "column_number": "Ca",
        "column_title": "Number of Patients",
    }
    return Entry(**{**base, **kw})


def test_kind_rules_first_match_wins() -> None:
    rule_list = load_rules(ROOT / "reference/records/kinds.csv")
    assert classify(_entry(), False, rule_list)[0] == "patients"
    assert classify(_entry(column_title="FTEs"), False, rule_list)[0] == "fte"
    assert classify(_entry(column_title="Total visits"), False, rule_list)[0] == "visits"
    assert classify(_entry(column_title="Please describe"), False, rule_list)[0] == "text"
    assert classify(_entry(column_number="other"), False, rule_list)[0] == "text"
    assert classify(_entry(column_title="Thing"), False, rule_list) == ("other", 0)
    assert classify(_entry(column_title="Thing"), True, rule_list)[0] == "patients"


def test_sum_rule_finds_a_difference() -> None:
    def e(line: str, title: str, column: str = "Ca") -> Entry:
        return _entry(
            uiid=f"T_{line}_{column}", row_number=line, row_title=title, column_number=column
        )

    entries = [
        e("L1", "One"),
        e("L2", "Two"),
        e("L3", "Total (Sum of Lines 1 through 2)"),
    ]
    found = parse_rules(2025, entries)
    assert [(r.total, r.parts, r.status) for r in found] == [("L3", ("L1", "L2"), "checked")]
    layout = layout_of(entries)
    done, diffs = check_rule(found[0], layout, {"T_L1_Ca": "3", "T_L2_Ca": "4", "T_L3_Ca": "7"})
    assert (done, diffs) == (1, [])
    done, diffs = check_rule(found[0], layout, {"T_L1_Ca": "3", "T_L2_Ca": "4", "T_L3_Ca": "8"})
    assert done == 1 and len(diffs) == 1 and diffs[0].calculated == 7
    done, diffs = check_rule(found[0], layout, {"T_L1_Ca": "--", "T_L2_Ca": "4", "T_L3_Ca": "8"})
    assert (done, diffs) == (0, [])


def test_range_in_a_plain_title_is_not_read() -> None:
    entries = [
        _entry(uiid="U1", row_number="L1", row_title="A"),
        _entry(uiid="U2", row_number="L2", row_title="B (Lines 1-2)"),
    ]
    found = parse_rules(2025, entries)
    assert not found or all(r.status == "not_read" for r in found)
