# clinx-health-centers

Public federal records about health centers, turned into plain tables that say where every value came from.

It has four parts. Each reads files a federal agency already offers for download, keeps only the fields on a written list, and writes plain CSV and JSON.

| Part | What it reads | What it writes |
|---|---|---|
| `records` | HRSA's Uniform Data System workbooks, one a year | What each health center reported: patients, services, staff, costs and revenue, each value with its table, line and column |
| `funding` | Grants.gov and the Federal Register | HRSA's forecast and open funding opportunities, and federal documents with a comment deadline, by date |
| `medicare` | CMS's transmittals and fee schedule rule, and CMS's Medicare cost report file (HCRIS, Form CMS-224-14) | Medicare's per-visit rate for health centers from 2020, each with CMS's own sentence; and the Rhode Island and Massachusetts cost reports as filed, tied to a health center by exact grant number or a checked crosswalk |
| `areas` | HRSA's daily files of shortage areas, underserved areas and health center sites | A small dated copy of each file, and a list of what changed since the copy before |

## How it is laid out

Every part works in three steps, and each step is a folder.

1. `raw/` holds the files exactly as downloaded. It is not kept in this repository, because the files name people (project directors, agency contacts, members of Congress).
2. `snapshots/` holds only the fields on each part's written list. Nothing that names a person is on a list.
3. `data/` holds the tables, built from the snapshots alone. Each part has a `check` command that rebuilds its tables and compares them with what is here.

`sources/manifest.csv` lists every downloaded file with its address, the time it was retrieved and its SHA-256.

## Each part in full

- [Records](docs/records.md): every state and territory in HRSA's files (59 codes, 1,377 health centers, 2021 to 2025), what is kept from a workbook, HRSA's three marks, the small-count rule, the second read, the count of health centers in every state, and how the value files are kept as one file for each year and state so that no file is larger than 40 million bytes.
- [Funding](docs/funding.md): what is kept from an opportunity and a document, how a date is read, what "estimated" means.
- [Medicare](docs/medicare.md): the rate line and its quotes, what is kept from a cost report, how a report is tied to a health center, and what a reader should know.
- [Areas](docs/areas.md): what is kept from each file, how two copies are compared, what a date in the file does and does not say.

## Running it

It needs Python 3.12 and [uv](https://docs.astral.sh/uv/). Nothing else is installed.

```
uv sync
uv run healthcenters fetch uds
uv run healthcenters records snapshot
uv run healthcenters records build
uv run healthcenters records check
```

The other two parts follow the same pattern, with `funding`, `areas` or `medicare` in place of `records` (`fetch hcris` for the cost reports). The downloader names itself "ClinX Open Data Reader", takes only files an agency offers for download, and stops when a site refuses it.

Every pull request runs the tests, `ruff check` and `mypy` (`.github/workflows/checks.yml`). None of them reads the network. Run the same three with `uv run pytest`, `uv run ruff check` and `uv run mypy`.

## Licence

The code is under the MIT licence (`LICENSE`). The tables are under CC BY 4.0 (`LICENSE-DATA`). The values in them are the agencies' own and are in the public domain.
