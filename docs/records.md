# Health center records (the `records` part)

This part reads the yearly workbooks that HRSA publishes about the health centers it funds
(the Uniform Data System, "UDS") and turns what ClinX keeps of them into plain tables. It covers
the states listed in `reference/records/states.csv` (Rhode Island and Massachusetts) and the
years 2021 to 2025. Every value in the tables is the text HRSA published, with HRSA's own marks
kept as marks. ClinX changes, rounds or fills in nothing, with one exception, the small-count
rule below.

## Sources

The files are the five yearly workbooks listed in `sources/manifest.csv` with their address,
SHA-256 and download date. The snapshot step refuses a workbook whose SHA-256 differs from the
manifest. The cover sheet of each workbook gives its refresh date: 2021 on 10/31/2022, 2022 on
05/12/2023, 2023 on 05/10/2024, 2024 on 05/08/2025 and 2025 on 05/07/2026. The cover sheet
states the three marks used below. The files contain no statement about reuse, and none is
assumed here.

## How to run it

```
uv run healthcenters records snapshot --year 2025     # workbook in raw/ to snapshots/uds/2025/
uv run healthcenters records verify --year 2025 --work-dir <folder outside the repository>
uv run healthcenters records build                    # snapshots to data/records/
uv run healthcenters records check                    # rebuild in memory, fail on any difference
```

`raw/` is not kept in git. `snapshots/` is the kept subset of each workbook. `data/` is built only
from `snapshots/` and `reference/`, so `build` and `check` need no workbook. `verify` needs
LibreOffice at `/Applications/LibreOffice.app` and the workbook.

## In the agency's file, and in a snapshot

| In HRSA's workbook | In the snapshot |
| --- | --- |
| HealthCenterInfo, every health center | The 45 centers of the listed states, 17 named columns |
| HealthCenterSiteInfo, HealthCenterZipCodes | Rows of those centers, named columns only |
| Fourteen base tables (3A, 3B, 4, 5, 6A, 6B, 7_1, 7_2, 8A, 9D, 9E, HIT, OtherDataElements, Workforce) | The rows of those centers, every column, marks as published |
| UIIDInfo (the dictionary) | All rows |
| Coversheet | The facts and the mark statements |
| Edits, the two clinical measure sheets, the crosswalk sheets, the special-population variant sheets | Not kept, each named in `snapshot.json` with its reason |
| Project director name, phone, fax and email columns | Not kept. Counted by whether the cell is present, never read |
| Mailing address, Medicaid numbers | Not kept |
| Text a health center typed into an "other" or "specify" column | Not kept. Counted per column in `snapshot.json` |

A column the program does not know is dropped and listed by name in `snapshot.json`
(`unknown_columns`), never copied.

## The marks

HRSA's cover sheet says `-` is no entry, `--` is withheld because the number is small, and `---`
is withheld to protect confidentiality. They stay as the text `-`, `--` and `---` in
`value_as_published` and are named `no_entry`, `withheld_small` and `withheld_confidential` in
the `mark` column.

## ClinX's small-count rule

In a column that counts patients, a published whole number from 1 to 15 becomes the token
`withheld_by_clinx`, and the value and number stay empty. This applies in every committed file,
the snapshot included. The check in `snapshot.json` (`small_count_check`) and in `index.json`
gives the count per table. Findings: In 2023, 2024 and 2025 no cell needed it (0 cells
withheld by ClinX). In 2021, 4 cells of Table 5 and in 2022, 36 cells of Table 5 held a
number from 1 to 15 in a column HRSA uses `--` for in that year's file; ClinX withheld them. The
ZIP code file has no such cells in the kept rows.

## Output files in `data/records/`

| File | One row per | Columns |
| --- | --- | --- |
| `health-centers.csv`, `.json` | center and year | health_center, grant_number, year, sheet_row, name_as_published, street, address_line_2, city, state, zip, funding_chc, funding_mhc, funding_ho, funding_ph, funding_msaw, funding_hp, funding_rph, urban_rural, sites |
| `lines.csv`, `.json` | year and UIID | year, uiid, table_name, sheet, sheet_column, line, line_title, column, column_title, kind, kind_rule |
| `values.csv` | center, year, UIID | year, health_center, uiid, sheet_row, value_as_published, number, mark, verification |
| `centers/<key>.json` | center | the center's rows, values by year, sites, ZIP rows, table status |
| `sites.csv` | site, year | listed columns, weekly hours as published |
| `zips.csv` | ZIP code, center, year | counts as published with a mark column for each |
| `table_status.csv` | center, year, sheet | `row_present`, `row_withheld_unnamed` or `row_absent` |
| `line_comparison.csv` | UIID and pair of years | whether table, line title and column title are the same |
| `verification.csv` | year and sheet | cells compared, agreed, differing, withheld cells confirmed |
| `notes.csv` | note | exponent numbers (see below) |
| `sum_rules.csv`, `differences.csv` | rule, difference | sums read from line titles and those that do not add up |
| `index.json` | the build | files, counts, reads per year, sum check counts |

`key` is the BHCMISID, a text with leading zeros (for example `010030`). It is stable across
2021 to 2025, as is the grant number. `number` is empty for a mark, a withheld cell, free text
and any value with a leading zero. The funding flags were renamed in 2025 (MHC, HO and PH became
MSAW, HP and RPH). They stay as published, side by side, and are never merged.

`kind` says what a column holds: `patients`, `visits`, `fte`, `dollars`, `percent`, `count`,
`text` or `other`. It comes from the ordered list `reference/records/kinds.csv`, first match
wins, and `kind_rule` is the rule's number (0 for `other`). One rule uses evidence: if HRSA used
`--` in a column in that year's file, the column is `patients`.

## Cell text rules

* A cell's text is the stored text. HRSA stores nearly every cell as a shared string, numbers
  included, so `12345` and `1e+05` are kept character for character.
* Exponent numbers such as `1e+05` keep that text. `number` holds the exact plain decimal
  (`100000`) and each one is listed in `notes.csv`.
* A number column that holds something which is not a number has that cell blanked and counted
  (none were found).
* Typed free text is dropped, its marks kept. Counts per column and year are in `snapshot.json`
  (`free_text_cells_dropped`): 353 cells in 24 columns in 2021, 409 in 26 in 2022, 372 in 27 in
  2023, 368 in 25 in 2024 and 372 in 28 in 2025.

## Unnamed rows

In 2021 to 2024, Tables 5, 8A and 9D hold rows whose ID is `---` and whose cells are all `---`.
The reader requires that. Then `table_status.csv` says `row_withheld_unnamed` for a center with
no named row only if the number of unnamed rows equals the number of centers in the file that
have no named row; otherwise it says `row_absent`. The program never says which unnamed row is
whose.

## Dictionary notes

The dictionary's column names changed in 2021 (`Row#` and `Column#` became `RowNumber` and
`ColumnNumber`); both are read. UIIDs are compared between years by exact text, and
`line_comparison.csv` says whether the titles are the same. Not every UIID keeps its meaning
between years. In 2025, 4 columns of `OtherDataElements` have row-2 titles that differ from the
dictionary's titles; the snapshot keeps both (`row_two_titles`).

## The second read

`verify` converts each workbook to CSV with LibreOffice and compares every kept text cell with
the same cell in that CSV. A cell ClinX withheld must show a whole number from 1 to 15 there.
All five years were read twice with no difference, so every row of `values.csv` says
`two_reads`. Any row not covered would say `one_read`. The result per year is
`snapshots/uds/<year>/verification.json`. The reading in the first pass is this program's own
reader, which uses only the standard library.

## Sums that do not add up

Some titles state how a total is made ("Sum of Lines 11a through 11h", "Line 8a + 8b"). Only
those titles are read, with ranges following the dictionary's own order. When a total and all its
parts are numbers they are added. The rule list is `sum_rules.csv` (rules that could not be read
say why). `differences.csv` lists each total as published, its parts as published, and the sum
ClinX calculated for the check, which is not a published figure. There are 31 such rows, all in
Table 8A line 11, column Cc ("Total Cost After Allocation ..."), in 2022 (15), 2023 (6), 2024
(5) and 2025 (5). `index.json` gives the number of sums checked per year. Nothing is corrected.

In every one of those rows the total is larger than the sum. Column c is cost after overhead is
allocated, and the gap may be overhead added to line 11 and not to lines 11a to 11h. That reading
has not been checked against HRSA's reporting manual, so ClinX does not call these rows errors and
its pages do not show them as differences.

## Limits

* Only the listed states and years.
* The 2021 and 2022 workbooks read without guessing, with the notes above.
* The shared string list of each workbook is held in memory while it is read.
* The tables are large (about 38 MB for `data/records/`).
