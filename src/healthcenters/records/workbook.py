"""A small reader for Excel (.xlsx) workbooks, using only the standard library.

This is the first step of the records part: it turns HRSA's yearly workbook into rows of cells
without any program outside Python. A workbook is a zip file of XML parts. The reader streams the
sheets one row at a time, so a 40 MB sheet never sits in memory as a whole.

What "the cell's text as published" means here, kind by kind:

``shared``  the cell points into the workbook's shared string list; the text is that string,
            joined from its runs, without the phonetic (reading aid) runs. HRSA stores almost every
            value this way, numbers included, so ``12345`` and ``1e+05`` are text exactly as typed.
``inline``  the string is inside the cell; the text is that string.
``string``  a formula result stored as text; the text is the stored text.
``number``   the stored number text, character for character as it sits in the file
            (``0.1`` stays ``0.1``, ``1E5`` stays ``1E5``). No number format is applied and
            nothing goes through ``float``.
``bool``    ``1`` or ``0`` as stored.
``error``   the stored error code such as ``#N/A``.

The XML parts are read with the standard library's parser. The files are HRSA's own, and the
snapshot step refuses a workbook whose SHA-256 differs from the one recorded when it was
downloaded.

A cell with no value has no entry in the row (``None``). A blank cell and a cell holding the empty
string are different and stay different.
"""

from __future__ import annotations

import re
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import IO, NamedTuple
from xml.etree import ElementTree as ET

MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
PACKAGE_REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"
CELL_REF = re.compile(r"^([A-Z]+)([0-9]+)$")


class Cell(NamedTuple):
    """One cell: its text as stored and the kind of storage it came from."""

    text: str
    kind: str


Row = list[Cell | None]


class WorkbookError(ValueError):
    """The file is not a workbook this reader understands."""


def column_index(letters: str) -> int:
    """Return the zero-based column number for letters such as ``A``, ``Z`` or ``AA``."""
    number = 0
    for char in letters:
        number = number * 26 + (ord(char) - 64)
    return number - 1


def column_letters(index: int) -> str:
    """Return the column letters for a zero-based column number (0 gives ``A``)."""
    index += 1
    letters = ""
    while index:
        index, rest = divmod(index - 1, 26)
        letters = chr(65 + rest) + letters
    return letters


def _string_item(item: ET.Element) -> str:
    """Join the text runs of one shared string, leaving out phonetic runs."""
    parts: list[str] = []
    for child in item:
        if child.tag == MAIN + "t":
            parts.append(child.text or "")
        elif child.tag == MAIN + "r":
            parts.extend(t.text or "" for t in child if t.tag == MAIN + "t")
    return "".join(parts)


class Workbook:
    """An open workbook. Use it as a context manager or call ``close``."""

    def __init__(self, path: Path) -> None:
        """Open the file and read the list of sheets."""
        try:
            self._zip = zipfile.ZipFile(path)
        except zipfile.BadZipFile as err:
            raise WorkbookError(f"{path} is not a zip file") from err
        self.path = path
        self._shared: list[str] | None = None
        self._sheet_parts = self._read_sheet_parts()

    def __enter__(self) -> Workbook:
        """Return the workbook."""
        return self

    def __exit__(self, *_: object) -> None:
        """Close the file."""
        self.close()

    def close(self) -> None:
        """Close the file."""
        self._zip.close()

    def _read_sheet_parts(self) -> dict[str, str]:
        with self._zip.open("xl/workbook.xml") as handle:
            book = ET.parse(handle).getroot()  # noqa: S314 - see the module note on trust
        with self._zip.open("xl/_rels/workbook.xml.rels") as handle:
            rels = {
                r.get("Id", ""): r.get("Target", "")
                for r in ET.parse(handle).getroot().iter(PACKAGE_REL + "Relationship")  # noqa: S314
            }
        parts: dict[str, str] = {}
        for sheet in book.iter(MAIN + "sheet"):
            name = sheet.get("name", "")
            target = rels[sheet.get(REL, "")]
            parts[name] = target.lstrip("/") if target.startswith("/") else "xl/" + target
        return parts

    @property
    def sheet_names(self) -> list[str]:
        """The sheet names in the workbook's own order."""
        return list(self._sheet_parts)

    def shared_strings(self) -> list[str]:
        """Return the shared string list, read once on first use."""
        if self._shared is None:
            strings: list[str] = []
            if "xl/sharedStrings.xml" in self._zip.namelist():
                with self._zip.open("xl/sharedStrings.xml") as handle:
                    for _, element in ET.iterparse(handle):  # noqa: S314
                        if element.tag == MAIN + "si":
                            strings.append(_string_item(element))
                            element.clear()
            self._shared = strings
        return self._shared

    def rows(self, sheet: str) -> Iterator[tuple[int, Row]]:
        """Yield ``(row number, cells)`` for each row of a sheet, in file order.

        The row number is the one printed beside the row in a spreadsheet program (the first row
        is 1). ``cells`` is as wide as the last cell of the row; a missing cell is ``None``.
        """
        if sheet not in self._sheet_parts:
            raise KeyError(sheet)
        shared = self.shared_strings()
        with self._zip.open(self._sheet_parts[sheet]) as handle:
            yield from _read_rows(handle, shared)


def _read_rows(handle: IO[bytes], shared: list[str]) -> Iterator[tuple[int, Row]]:
    previous_row = 0
    for _, element in ET.iterparse(handle):  # noqa: S314
        if element.tag != MAIN + "row":
            continue
        number = int(element.get("r") or previous_row + 1)
        previous_row = number
        row: Row = []
        position = 0
        for cell in element:
            if cell.tag != MAIN + "c":
                continue
            reference = cell.get("r")
            if reference:
                match = CELL_REF.match(reference)
                if match is None:
                    raise WorkbookError(f"bad cell reference {reference!r}")
                position = column_index(match.group(1))
            decoded = _decode(cell, shared)
            if decoded is None:
                position += 1
                continue
            while len(row) < position:
                row.append(None)
            row.append(decoded)
            position += 1
        yield number, row
        element.clear()


STORED_KINDS = {"str": "string", "b": "bool", "e": "error", "n": "number"}


def _decode(cell: ET.Element, shared: list[str]) -> Cell | None:
    kind = cell.get("t", "n")
    if kind == "inlineStr":
        item = cell.find(MAIN + "is")
        return None if item is None else Cell(_string_item(item), "inline")
    value = cell.find(MAIN + "v")
    if value is None or value.text is None:
        return None
    if kind == "s":
        return Cell(shared[int(value.text)], "shared")
    if kind not in STORED_KINDS:
        raise WorkbookError(f"unknown cell type {kind!r}")
    return Cell(value.text, STORED_KINDS[kind])
