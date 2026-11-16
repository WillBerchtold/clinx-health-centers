"""Small shared pieces: where things live, and how tables are written.

Every table in this repository is written through these functions, so the same input always
gives the same bytes: UTF-8, Unix line ends, keys in a fixed order.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

RAW = "raw"
SNAPSHOTS = "snapshots"
DATA = "data"
REFERENCE = "reference"
MANIFEST = "sources/manifest.csv"

# No kept file may be larger than this. GitHub warns about a file over 50 million bytes and
# refuses one over 100 million, so a table that could grow past this size is kept as several
# smaller files.
MAX_FILE_BYTES = 40_000_000


def sha256_file(path: Path) -> str:
    """Return the SHA-256 of a file, read in pieces."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for piece in iter(lambda: handle.read(1 << 20), b""):
            digest.update(piece)
    return digest.hexdigest()


def csv_bytes(header: Sequence[str], rows: Iterable[Sequence[object]]) -> bytes:
    """Return a table as CSV bytes: UTF-8, Unix line ends, every row as wide as the header."""
    out = io.StringIO(newline="")
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(header)
    for row in rows:
        if len(row) != len(header):
            raise ValueError(f"row has {len(row)} cells, header has {len(header)}: {row!r}")
        writer.writerow(["" if cell is None else cell for cell in row])
    return out.getvalue().encode("utf-8")


def json_bytes(document: Any) -> bytes:  # noqa: ANN401 - any JSON value
    """Return a document as JSON bytes: keys sorted, two-space indent, a final line end."""
    return (json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()


def write_if_changed(path: Path, content: bytes) -> bool:
    """Write the file unless it already holds these bytes. Return whether it was written."""
    if path.exists() and path.read_bytes() == content:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return True


def read_csv(path: Path) -> list[dict[str, str]]:
    """Read a CSV written by this repository into a list of rows keyed by column name."""
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))
