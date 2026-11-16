"""What kind of figure each column holds, by a short written rule.

The rule list is the file ``reference/records/kinds.csv``. Each row tests one field of a
dictionary entry (the UIID, the table name, the row title, the column title, the column number,
or both titles together) and names a kind. The rows are tried in order and the first that
matches decides. A column no row matches has the kind ``other``: the rule does not guess.

One row is not about titles. It asks whether HRSA's own small-count mark appears anywhere in
that column of that year's file. The cover sheet says that mark stands for suppressed patient
counts, so a column HRSA used it in is a patient count even when its title does not say so.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from healthcenters.common import read_csv

KINDS = ("patients", "visits", "fte", "dollars", "percent", "count", "text", "other")
NUMERIC_KINDS = frozenset({"patients", "visits", "fte", "dollars", "percent", "count"})
KIND_FIELDS = (
    "uiid",
    "table_name",
    "row_title",
    "column_title",
    "column_number",
    "any_title",
    "evidence",
)


@dataclass(frozen=True)
class Entry:
    """One row of a year's dictionary."""

    uiid: str
    table_name: str
    row_number: str
    row_title: str
    column_number: str
    column_title: str


@dataclass(frozen=True)
class Rule:
    """One row of the rule list."""

    order: int
    field: str
    test: str
    text: str
    kind: str


def load_rules(path: Path) -> list[Rule]:
    """Read the rule list, in the order of its ``order`` column."""
    rules = [
        Rule(int(r["order"]), r["field"], r["test"], r["text"], r["kind"]) for r in read_csv(path)
    ]
    rules.sort(key=lambda rule: rule.order)
    for rule in rules:
        if rule.kind not in KINDS or rule.field not in KIND_FIELDS:
            raise ValueError(f"unknown field or kind in rule {rule.order}")
    return rules


def _matches(rule: Rule, entry: Entry, small_mark_seen: bool) -> bool:
    if rule.field == "evidence":
        return small_mark_seen
    values = {
        "uiid": entry.uiid,
        "table_name": entry.table_name,
        "row_title": entry.row_title,
        "column_title": entry.column_title,
        "column_number": entry.column_number,
        "any_title": f"{entry.row_title}\n{entry.column_title}",
    }
    value = values[rule.field].casefold()
    text = rule.text.casefold()
    if rule.test == "equals":
        return value == text
    if rule.test == "starts":
        return value.startswith(text)
    if rule.test == "ends":
        return value.endswith(text)
    if rule.test == "contains":
        return text in value
    if rule.test == "regex":
        return re.search(rule.text, value, re.IGNORECASE) is not None
    raise ValueError(f"unknown test {rule.test!r}")


def classify(entry: Entry, small_mark_seen: bool, rules: list[Rule]) -> tuple[str, int]:
    """Return ``(kind, rule order)`` for a dictionary entry; ``("other", 0)`` if none matches."""
    for rule in rules:
        if _matches(rule, entry, small_mark_seen):
            return rule.kind, rule.order
    return "other", 0
