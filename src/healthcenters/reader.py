"""Download a public file and record where it came from.

The program says who it is on every request (see ``CLIENT``); it never calls itself a browser.
It takes only the bulk files and data services an agency offers for download. If a server
refuses, the refusal is reported and nothing works around it.

Each download lands in ``raw/<group>/<date>/`` (kept out of git) and gets a row in
``sources/manifest.csv``: group, file, address, the request body if there was one, the time in
UTC, the size and the SHA-256. One row per group and file; a newer download replaces the row.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import http.client
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from healthcenters.common import MANIFEST, RAW, csv_bytes, read_csv, write_if_changed

CLIENT = "ClinX Open Data Reader (+https://clinx.org/methods/)"
TRIES = 3
WAIT_SECONDS = 20
MANIFEST_COLUMNS = ("group", "file", "url", "request_body", "retrieved_utc", "bytes", "sha256")


class RefusedError(RuntimeError):
    """The server answered with something other than the file."""


@dataclass(frozen=True)
class Download:
    """One file as downloaded."""

    group: str
    file: str
    url: str
    request_body: str
    retrieved_utc: str
    bytes: int
    sha256: str
    path: Path


def utc_now() -> dt.datetime:
    """Return the time now in UTC, to the second."""
    return dt.datetime.now(dt.UTC).replace(microsecond=0)


def download(  # noqa: PLR0913 - one plain call per file
    root: Path,
    group: str,
    file: str,
    url: str,
    *,
    body: bytes | None = None,
    day: str | None = None,
    timeout: float = 120,
) -> Download:
    """Download ``url`` to ``raw/<group>/<day>/<file>`` and record it in the manifest.

    ``body`` makes the request a POST of JSON (the data services of Grants.gov work that way).
    """
    if not url.startswith("https://"):
        raise ValueError(f"only https addresses are read: {url}")
    now = utc_now()
    folder = root / RAW / group / (day or now.strftime("%Y-%m-%d"))
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / file
    partial = folder / (file + ".part")
    headers = {"User-Agent": CLIENT, "Accept": "*/*"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=body, headers=headers)  # noqa: S310 - https only
    for attempt in range(1, TRIES + 1):
        digest = hashlib.sha256()
        size = 0
        try:
            with (
                urllib.request.urlopen(request, timeout=timeout) as answer,  # noqa: S310
                partial.open("wb") as out,
            ):
                for piece in iter(lambda: answer.read(1 << 20), b""):
                    out.write(piece)
                    digest.update(piece)
                    size += len(piece)
            break
        except urllib.error.HTTPError as err:
            partial.unlink(missing_ok=True)
            # A 5xx answer is the server's own fault and is asked again after a wait.
            # Anything else (401, 403, 404, 429) is the server's decision and is not asked again.
            if err.code < 500 or attempt == TRIES:
                raise RefusedError(f"{url} answered {err.code} {err.reason}") from err
            time.sleep(WAIT_SECONDS * attempt)
        except (OSError, http.client.HTTPException) as err:
            # No answer in time or a dropped connection: asked again after a wait.
            partial.unlink(missing_ok=True)
            if attempt == TRIES:
                raise RefusedError(f"{url} did not answer after {TRIES} tries: {err}") from err
            time.sleep(WAIT_SECONDS * attempt)
    partial.replace(target)
    done = Download(
        group=group,
        file=file,
        url=url,
        request_body=(body or b"").decode("utf-8"),
        retrieved_utc=now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        bytes=size,
        sha256=digest.hexdigest(),
        path=target,
    )
    record(root, done)
    return done


def record(root: Path, done: Download) -> None:
    """Put the download's row in ``sources/manifest.csv``, replacing an older row for the file."""
    path = root / MANIFEST
    rows = read_csv(path) if path.exists() else []
    kept = [r for r in rows if (r["group"], r["file"]) != (done.group, done.file)]
    kept.append(
        {
            "group": done.group,
            "file": done.file,
            "url": done.url,
            "request_body": done.request_body,
            "retrieved_utc": done.retrieved_utc,
            "bytes": str(done.bytes),
            "sha256": done.sha256,
        }
    )
    kept.sort(key=lambda r: (r["group"], r["file"]))
    table = csv_bytes(MANIFEST_COLUMNS, [[r[c] for c in MANIFEST_COLUMNS] for r in kept])
    write_if_changed(path, table)


def latest(root: Path, group: str, file: str) -> Path:
    """Return the newest downloaded copy of a file, or raise if there is none on this machine."""
    days = sorted(p for p in (root / RAW / group).glob("*/" + file))
    if not days:
        raise FileNotFoundError(
            f"{file} has not been downloaded here; run: healthcenters fetch {group}"
        )
    return days[-1]
