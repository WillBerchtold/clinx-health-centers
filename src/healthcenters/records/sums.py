"""Check the sums that a line title states in words, and list what does not add up.

Some titles in HRSA's dictionary say how they are made: ``TOTAL (Sum of Lines 1-5)``,
``Total Medicaid (Line 8a + 8b)``, ``Total (d) (Sum Columns a+b+c)``. This module reads only
those titles. For each, it adds the part cells of a health center's row and compares the result
with the total cell, when the total and every part are numbers. A pair of marks, a blank or a
withheld cell is not compared.

Only two shapes of title are read, and nothing else is guessed:

* ``Sum of Lines ...``, ``Sum Lines ...`` or ``Sum Columns ...``: a list joined by ``+``, commas
  or ``and``, in which ``A through B``, ``A to B`` and ``A-B`` mean every line (or column) of the
  same table from A to B in the order of HRSA's dictionary;
* ``Line 8a + 8b`` and ``Lines 1+2+3``: a plain list joined by ``+``, no ranges.

A title that begins to state a sum but does not fit these shapes is listed in ``sum_rules.csv``
with the reason it was not checked. A difference is never fixed: the table lists the total as
published, every part as published, and the sum ClinX calculated for the check (which is not a
published figure).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal

from healthcenters.records import rules
from healthcenters.records.kinds import Entry

GROUP_PATTERN = re.compile(r"\(([^()]*)\)")
PREFIX = re.compile(r"^(?P<sum>sum\s+(?:of\s+)?)?(?P<what>lines?|columns?)\s+(?P<body>.+)$", re.I)
REF = r"[0-9a-z]+"
RANGE = re.compile(rf"^(?P<a>{REF})\s*(?:through|to|-|\u2013|\u2014)\s*(?P<b>{REF})$", re.I)
SINGLE = re.compile(rf"^(?P<a>{REF})$", re.I)
SPLIT = re.compile(r"\s*\+\s*|\s*,\s*(?:and\s+)?|\s+and\s+", re.I)


@dataclass(frozen=True)
class SumRule:
    """One sum a title states: the total line or column and the parts it is made of."""

    year: int
    table_name: str
    direction: str
    total: str
    title: str
    parts: tuple[str, ...]
    status: str
    reason: str


def _looks_like_a_sum(group: str) -> bool:
    match = PREFIX.match(group.strip())
    if match is None:
        return False
    return bool(match.group("sum")) or "+" in match.group("body")


def _expand(body: str, prefix: str, order: list[str], plain_only: bool) -> tuple[list[str], str]:
    parts: list[str] = []
    for raw_token in SPLIT.split(body.strip()):
        token = raw_token.strip()
        range_match = RANGE.match(token)
        single = SINGLE.match(token)
        if range_match:
            if plain_only:
                return [], "a range in a title that is not worded as a sum"
            first, last = prefix + range_match["a"], prefix + range_match["b"]
            if first not in order or last not in order:
                return [], f"the range {token} names a part the dictionary does not list"
            low, high = sorted((order.index(first), order.index(last)))
            parts += order[low : high + 1]
        elif single:
            name = prefix + single["a"]
            if name not in order:
                return [], f"{token} is not listed in the dictionary"
            parts.append(name)
        else:
            return [], f"cannot read {token!r}"
    return parts, ""


def parse_rules(year: int, entries: list[Entry]) -> list[SumRule]:
    """Read the sums that line and column titles of one year's dictionary state."""
    found: list[SumRule] = []
    seen: set[tuple[str, str, str]] = set()
    orders: dict[tuple[str, str], list[str]] = {}
    for e in entries:
        rows = orders.setdefault((e.table_name, "L"), [])
        if e.row_number not in rows:
            rows.append(e.row_number)
        columns = orders.setdefault((e.table_name, "C"), [])
        if e.column_number not in columns:
            columns.append(e.column_number)
    for e in entries:
        for direction, number, title in (
            ("row", e.row_number, e.row_title),
            ("column", e.column_number, e.column_title),
        ):
            key = (e.table_name, direction, number)
            if key in seen:
                continue
            seen.add(key)
            rule = _rule_for(year, e.table_name, direction, number, title, orders)
            if rule is not None:
                found.append(rule)
    return found


def _rule_for(  # noqa: PLR0913, PLR0917
    year: int,
    table: str,
    direction: str,
    number: str,
    title: str,
    orders: dict[tuple[str, str], list[str]],
) -> SumRule | None:
    wanted = "line" if direction == "row" else "column"
    for group in GROUP_PATTERN.findall(title):
        match = PREFIX.match(group.strip())
        if match is None or not match.group("what").lower().startswith(wanted):
            continue
        if not _looks_like_a_sum(group):
            continue
        prefix = "L" if direction == "row" else "C"
        plain = not match.group("sum")
        parts, reason = _expand(match.group("body"), prefix, orders[(table, prefix)], plain)
        status = "checked" if parts else "not_read"
        return SumRule(year, table, direction, number, title, tuple(parts), status, reason)
    return None


def _number(text: str | None) -> Decimal | None:
    if text is None or text in rules.MARKS or text == rules.WITHHELD_BY_CLINX:
        return None
    return rules.parse_number(text)


@dataclass(frozen=True)
class Layout:
    """Where each (table, line, column) sits in a year's dictionary."""

    index: dict[tuple[str, str, str], str]
    lines: dict[str, list[str]]
    columns: dict[str, list[str]]


def layout_of(entries: list[Entry]) -> Layout:
    """Index a year's dictionary by table, line and column."""
    lines: dict[str, list[str]] = {}
    columns: dict[str, list[str]] = {}
    for e in entries:
        lines.setdefault(e.table_name, [])
        columns.setdefault(e.table_name, [])
        if e.row_number not in lines[e.table_name]:
            lines[e.table_name].append(e.row_number)
        if e.column_number not in columns[e.table_name]:
            columns[e.table_name].append(e.column_number)
    index = {(e.table_name, e.row_number, e.column_number): e.uiid for e in entries}
    return Layout(index, lines, columns)


@dataclass(frozen=True)
class Difference:
    """A sum that does not add up on one health center's row."""

    total_uiid: str
    part_uiids: tuple[str, ...]
    total_text: str
    part_texts: tuple[str, ...]
    calculated: Decimal


def check_rule(
    rule: SumRule, layout: Layout, cells: dict[str, str]
) -> tuple[int, list[Difference]]:
    """Check one rule on one health center's row.

    Return how many sums could be checked (the total and every part were numbers) and the ones
    that do not add up.
    """
    out: list[Difference] = []
    checked = 0
    names = (rule.total, *rule.parts)
    row = rule.direction == "row"
    for other in layout.columns[rule.table_name] if row else layout.lines[rule.table_name]:
        keys = [
            (rule.table_name, name, other) if row else (rule.table_name, other, name)
            for name in names
        ]
        uiids = [layout.index.get(k) for k in keys]
        if any(u is None for u in uiids):
            continue
        texts = [cells.get(str(u)) for u in uiids]
        values = [_number(t) for t in texts]
        total = values[0]
        if total is None or any(v is None for v in values):
            continue
        checked += 1
        calculated = sum((v for v in values[1:] if v is not None), Decimal(0))
        if total != calculated:
            out.append(
                Difference(
                    str(uiids[0]),
                    tuple(str(u) for u in uiids[1:]),
                    str(texts[0]),
                    tuple(str(t) for t in texts[1:]),
                    calculated,
                )
            )
    return checked, out
