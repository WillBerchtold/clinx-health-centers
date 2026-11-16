"""Read one of HRSA's area or site files and keep only what is on the written list.

A designation (a shortage area or an underserved area) is published as one row for each of its
components: a county, a county subdivision or a census tract. This module reads those rows one at
a time, keeps the listed columns, and folds the rows of a designation into one snapshot row. A
column that is not on the list is never copied; only its name and the number of rows with a value
in it are counted. No cell value is printed or logged.
"""

from __future__ import annotations

import csv
import hashlib
import re
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from healthcenters.areas import fields

MDY = re.compile(r"^\d{2}/\d{2}/\d{4}$")
YMD = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class ShapeError(ValueError):
    """HRSA's file does not have the shape the program expects. Nothing is written."""


@dataclass
class Table:
    """The result of reading one file."""

    rows: list[dict[str, str]]
    rows_in: int
    components_in: int
    dropped: dict[str, dict[str, object]]
    unknown_columns: list[str]
    unparsed_dates: dict[str, int]
    duplicate_component_rows: int
    shared_ids: list[str] = field(default_factory=list)


def iso_date(text: str) -> str | None:
    """Return a published date as ``YYYY-MM-DD``; ``""`` for no entry; ``None`` if unreadable."""
    if text == "":
        return ""
    try:
        if MDY.match(text):
            return datetime.strptime(text, "%m/%d/%Y").date().isoformat()
        if YMD.match(text):
            return datetime.strptime(text, "%Y-%m-%d").date().isoformat()
    except ValueError:
        return None
    return None


def _rows(path: Path) -> Iterator[tuple[list[str], list[str]]]:
    """Yield the header once with every row. Rows shorter than the header are padded."""
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.reader(handle)
        header = next(reader, None)
        if header is None:
            raise ShapeError(f"{path.name} is empty")
        header = [name if name != "" else fields.UNNAMED_COLUMN for name in header]
        for row in reader:
            if len(row) > len(header):
                raise ShapeError(f"{path.name}: a row is wider than the header")
            yield header, row + [""] * (len(header) - len(row))


def _require(path: Path, header: list[str], needed: set[str]) -> None:
    missing = sorted(needed - set(header))
    if missing:
        raise ShapeError(f"{path.name} is missing expected columns: {missing}")


def _count_dropped(
    header: list[str], known: dict[str, str], used: set[str]
) -> tuple[list[int], list[str], list[str]]:
    """Return indexes of columns to count, the names of those, and the unknown names."""
    counted: list[int] = []
    unknown: list[str] = []
    for index, name in enumerate(header):
        if name in used:
            continue
        counted.append(index)
        if name not in known:
            unknown.append(name)
    return counted, [header[i] for i in counted], unknown


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


@dataclass
class _Agg:
    """What is gathered for one distinct set of designation values."""

    values: dict[str, str]
    component_ids: list[str] = field(default_factory=list)
    counties: set[str] = field(default_factory=set)
    states: set[str] = field(default_factory=set)
    rural: Counter[str] = field(default_factory=Counter)
    types: Counter[str] = field(default_factory=Counter)


def _count_text(counter: Counter[str]) -> str:
    """Write counts as ``name=count`` sorted by name; an empty cell is written as ``(blank)``."""
    return ";".join(f"{k or '(blank)'}={counter[k]}" for k in sorted(counter))


def fingerprint(ids: list[str]) -> str:
    """Return a short fingerprint of the sorted list of component identifiers."""
    return hashlib.sha256("\n".join(sorted(ids)).encode()).hexdigest()[:12]


def read_designations(path: Path, spec: fields.Spec, *, discipline: str | None) -> Table:
    """Read a shortage area or underserved area file into one row per designation.

    ``discipline`` is ``PC``, ``DH`` or ``MH`` for a shortage area file and ``None`` for the
    underserved area file. The key of a designation is ``<discipline>/<id>``, or ``<id>`` for an
    underserved area. If one ID holds more than one designation (HRSA reuses an ID), each of them
    gets ``~<designation date>~<type>`` after the ID, and the ID is reported in ``shared_ids``.
    """
    optional = spec.optional
    used = {spec.id_column, spec.component_id, spec.component_county, spec.component_state}
    used |= {spec.component_rural, spec.component_type}
    used |= {src for src, _ in spec.designation}
    groups: dict[str, dict[tuple[str, ...], _Agg]] = {}
    nonblank: Counter[str] = Counter()
    rows_in = 0
    counted: list[int] = []
    counted_names: list[str] = []
    unknown: list[str] = []
    index: dict[str, int] = {}
    wanted: list[tuple[str, str]] = []
    for header, row in _rows(path):
        if rows_in == 0:
            _require(path, header, used - optional)
            counted, counted_names, unknown = _count_dropped(header, spec.dropped, used)
            index = {name: i for i, name in enumerate(header)}
            wanted = [(src, name) for src, name in spec.designation if src in index]
        rows_in += 1
        for i, name in zip(counted, counted_names, strict=True):
            if row[i] != "":
                nonblank[name] += 1
        values = {name: row[index[src]] for src, name in wanted}
        signature = tuple(values.values())
        variants = groups.setdefault(row[index[spec.id_column]], {})
        agg = variants.get(signature)
        if agg is None:
            agg = variants[signature] = _Agg(values)
        agg.component_ids.append(row[index[spec.component_id]])
        agg.counties.add(row[index[spec.component_county]])
        agg.states.add(row[index[spec.component_state]])
        agg.rural[row[index[spec.component_rural]]] += 1
        agg.types[row[index[spec.component_type]]] += 1
    if rows_in == 0:
        raise ShapeError(f"{path.name} has a header and no rows")
    return _fold(spec, discipline, groups, rows_in, counted_names, nonblank, unknown)


def _fold(  # noqa: PLR0913, PLR0917
    spec: fields.Spec,
    discipline: str | None,
    groups: dict[str, dict[tuple[str, ...], _Agg]],
    rows_in: int,
    counted_names: list[str],
    nonblank: Counter[str],
    unknown: list[str],
) -> Table:
    rows: list[dict[str, str]] = []
    unparsed: Counter[str] = Counter()
    shared: list[str] = []
    duplicates = 0
    prefix = f"{discipline}/" if discipline else ""
    for ident in sorted(groups):
        variants = list(groups[ident].values())
        split = len(variants) > 1
        if split:
            shared.append(ident)
            seen: set[tuple[str, str]] = set()
            for agg in variants:
                token = (
                    agg.values["designation_date_as_published"],
                    agg.values["designation_type"],
                )
                if token in seen:
                    raise ShapeError(
                        f"the ID {ident} holds two designations with the same date and type "
                        "but different values; nothing is written"
                    )
                seen.add(token)
        for agg in variants:
            row = {"key": prefix + ident, "id": ident}
            if discipline:
                row["discipline"] = discipline
            for name, value in agg.values.items():
                row[name] = value
                if name.endswith(fields.DATE_SUFFIX):
                    stem = name.removesuffix(fields.DATE_SUFFIX)
                    iso = iso_date(value)
                    if iso is None:
                        unparsed[name] += 1
                        iso = ""
                    row[stem + fields.ISO_SUFFIX] = iso
            if split:
                row["key"] += (
                    f"~{row['designation_date_iso'] or 'no-date'}~"
                    f"{_slug(agg.values['designation_type'])}"
                )
            row["component_count"] = str(len(agg.component_ids))
            row["component_fingerprint"] = fingerprint(agg.component_ids)
            row["component_types"] = _count_text(agg.types)
            row["rural_status_components"] = _count_text(agg.rural)
            row["states"] = ";".join(sorted(agg.states))
            row["counties"] = ";".join(sorted(c for c in agg.counties if c))
            duplicates += len(agg.component_ids) - len(set(agg.component_ids))
            rows.append(row)
    rows.sort(key=lambda r: r["key"])
    keys = [r["key"] for r in rows]
    if len(keys) != len(set(keys)):
        raise ShapeError("two designations ended with the same key; nothing is written")
    dropped = {
        name: {
            "reason": spec.dropped.get(name, "not on the list"),
            "rows_with_a_value": nonblank[name],
        }
        for name in counted_names
    }
    return Table(
        rows=rows,
        rows_in=rows_in,
        components_in=rows_in,
        dropped=dropped,
        unknown_columns=sorted(unknown),
        unparsed_dates=dict(sorted(unparsed.items())),
        duplicate_component_rows=duplicates,
        shared_ids=shared,
    )


def read_sites(path: Path) -> Table:
    """Read the sites file into one row per site, keyed by the BPHC assigned number."""
    used = {fields.SITE_KEY, *(src for src, _ in fields.SITE_FIELDS)}
    nonblank: Counter[str] = Counter()
    rows: list[dict[str, str]] = []
    unparsed: Counter[str] = Counter()
    rows_in = 0
    counted: list[int] = []
    counted_names: list[str] = []
    unknown: list[str] = []
    index: dict[str, int] = {}
    for header, row in _rows(path):
        if rows_in == 0:
            _require(path, header, used)
            counted, counted_names, unknown = _count_dropped(header, fields.SITE_DROPPED, used)
            index = {name: i for i, name in enumerate(header)}
        rows_in += 1
        for i, name in zip(counted, counted_names, strict=True):
            if row[i] != "":
                nonblank[name] += 1
        out = {"key": row[index[fields.SITE_KEY]]}
        for src, name in fields.SITE_FIELDS:
            out[name] = row[index[src]]
            if name.endswith(fields.DATE_SUFFIX):
                iso = iso_date(out[name])
                if iso is None:
                    unparsed[name] += 1
                    iso = ""
                out[name.removesuffix(fields.DATE_SUFFIX) + fields.ISO_SUFFIX] = iso
        rows.append(out)
    if rows_in == 0:
        raise ShapeError(f"{path.name} has a header and no rows")
    counts = Counter(r["key"] for r in rows)
    repeated = sorted(k for k, n in counts.items() if n > 1)
    if repeated or "" in counts:
        raise ShapeError(
            f"{path.name}: the site key is not unique or is empty "
            f"({len(repeated)} repeated, {counts.get('', 0)} empty); nothing is written"
        )
    rows.sort(key=lambda r: r["key"])
    dropped = {
        name: {
            "reason": fields.SITE_DROPPED.get(name, "not on the list"),
            "rows_with_a_value": nonblank[name],
        }
        for name in counted_names
    }
    return Table(
        rows=rows,
        rows_in=rows_in,
        components_in=rows_in,
        dropped=dropped,
        unknown_columns=sorted(unknown),
        unparsed_dates=dict(sorted(unparsed.items())),
        duplicate_component_rows=0,
    )
