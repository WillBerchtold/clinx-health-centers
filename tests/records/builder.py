"""Build small Excel workbooks for tests, using only the standard library.

Every name, address and number written through this module is invented. A workbook is a zip
file of XML parts; ``write_workbook`` writes just enough of them for the reader to open it.
Cells may be plain strings (stored as shared strings, the way HRSA stores everything), an
``Inline`` string, a ``Num`` (a stored number, written exactly as given) or ``None`` (no cell).
"""

from __future__ import annotations

import zipfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from xml.sax.saxutils import escape

from healthcenters.records.workbook import column_letters

HEADER = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
SHEET_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml"
PACKAGE_TYPE = "application/vnd.openxmlformats-package"


@dataclass(frozen=True)
class Inline:
    """A string stored inside the cell instead of in the shared string list."""

    text: str


@dataclass(frozen=True)
class Num:
    """A stored number, written into the file exactly as this text."""

    text: str


Value = str | Inline | Num | None


def write_workbook(path: Path, sheets: Mapping[str, Sequence[Sequence[Value]]]) -> Path:
    """Write a workbook with the given sheets (name to rows of cells) and return its path."""
    shared: list[str] = []
    index: dict[str, int] = {}

    def share(text: str) -> int:
        if text not in index:
            index[text] = len(shared)
            shared.append(text)
        return index[text]

    sheet_xml: list[str] = []
    for rows in sheets.values():
        body: list[str] = []
        for r, row in enumerate(rows, start=1):
            cells: list[str] = []
            for c, value in enumerate(row):
                ref = f"{column_letters(c)}{r}"
                if value is None:
                    continue
                if isinstance(value, Inline):
                    text = escape(value.text)
                    cells.append(f'<c r="{ref}" t="inlineStr"><is><t>{text}</t></is></c>')
                elif isinstance(value, Num):
                    cells.append(f'<c r="{ref}"><v>{value.text}</v></c>')
                else:
                    cells.append(f'<c r="{ref}" t="s"><v>{share(value)}</v></c>')
            body.append(f'<row r="{r}">{"".join(cells)}</row>')
        sheet_xml.append(
            f'{HEADER}<worksheet xmlns="{MAIN}"><sheetData>{"".join(body)}</sheetData></worksheet>'
        )
    names = list(sheets)
    workbook = (
        f'{HEADER}<workbook xmlns="{MAIN}" xmlns:r="{REL}"><sheets>'
        + "".join(
            f'<sheet name="{escape(n)}" sheetId="{i}" r:id="rId{i}"/>'
            for i, n in enumerate(names, start=1)
        )
        + "</sheets></workbook>"
    )
    rels = (
        f'{HEADER}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        + "".join(
            f'<Relationship Id="rId{i}" Type="{REL}/worksheet" Target="worksheets/sheet{i}.xml"/>'
            for i in range(1, len(names) + 1)
        )
        + f'<Relationship Id="rIdS" Type="{REL}/sharedStrings" Target="sharedStrings.xml"/>'
        + "</Relationships>"
    )
    strings = (
        f'{HEADER}<sst xmlns="{MAIN}" count="{len(shared)}" uniqueCount="{len(shared)}">'
        + "".join(f'<si><t xml:space="preserve">{escape(s)}</t></si>' for s in shared)
        + "</sst>"
    )
    sheet_type = f"{SHEET_TYPE}.worksheet+xml"
    types = (
        f'{HEADER}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="xml" ContentType="application/xml"/>'
        f'<Default Extension="rels" ContentType="{PACKAGE_TYPE}.relationships+xml"/>'
        f'<Override PartName="/xl/workbook.xml" ContentType="{SHEET_TYPE}.sheet.main+xml"/>'
        f'<Override PartName="/xl/sharedStrings.xml" ContentType="{SHEET_TYPE}.sharedStrings+xml"/>'
        + "".join(
            f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="{sheet_type}"/>'
            for i in range(1, len(names) + 1)
        )
        + "</Types>"
    )
    root_rels = (
        f'{HEADER}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f'<Relationship Id="rId1" Type="{REL}/officeDocument" Target="xl/workbook.xml"/>'
        "</Relationships>"
    )
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", types)
        z.writestr("_rels/.rels", root_rels)
        z.writestr("xl/workbook.xml", workbook)
        z.writestr("xl/_rels/workbook.xml.rels", rels)
        z.writestr("xl/sharedStrings.xml", strings)
        for i, xml in enumerate(sheet_xml, start=1):
            z.writestr(f"xl/worksheets/sheet{i}.xml", xml)
    return path
