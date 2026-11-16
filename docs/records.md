# Health center records (the `records` part)

This part reads the yearly workbooks that HRSA publishes about the health centers it funds
(the Uniform Data System, "UDS") and turns what ClinX keeps of them into plain tables. It covers
the twelve places listed in `reference/records/states.csv` (Connecticut, Delaware, the District
of Columbia, Maine, Maryland, Massachusetts, New Hampshire, New Jersey, New York, Pennsylvania,
Rhode Island and Vermont) and the years 2021 to 2025: 258 health centers and 1,273 rows of one
center in one year. Every value in the tables is the text HRSA published, with HRSA's own marks
kept as marks. ClinX changes, rounds or fills in nothing, with one exception, the small-count
rule below. For every other state and territory it keeps one thing, the number of health centers
HRSA lists there each year (see "Coverage" below).

| Place | Centers in 2021 | 2022 | 2023 | 2024 | 2025 | Centers in any year |
| --- | --- | --- | --- | --- | --- | --- |
| CT | 16 | 16 | 16 | 16 | 16 | 16 |
| DC | 8 | 8 | 8 | 8 | 8 | 8 |
| DE | 3 | 3 | 3 | 3 | 3 | 3 |
| MA | 37 | 37 | 37 | 37 | 37 | 37 |
| MD | 17 | 17 | 17 | 16 | 16 | 17 |
| ME | 18 | 18 | 18 | 18 | 18 | 18 |
| NH | 9 | 9 | 9 | 9 | 9 | 9 |
| NJ | 24 | 23 | 23 | 23 | 23 | 25 |
| NY | 63 | 63 | 63 | 63 | 64 | 64 |
| PA | 42 | 42 | 42 | 42 | 40 | 42 |
| RI | 8 | 8 | 8 | 8 | 8 | 8 |
| VT | 11 | 11 | 11 | 11 | 11 | 11 |
| All twelve | 256 | 255 | 255 | 254 | 253 | 258 |

The rows are in the order of the two-letter codes.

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
| HealthCenterInfo, every health center | The centers of the listed states (253 to 256 a year), 17 named columns |
| HealthCenterInfo, the state code of every row | `state_counts.csv`: each state code and how many health centers have it. Nothing else is kept about a center outside the listed states |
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
gives the count per table. Findings for the twelve places: In 2023, 2024 and 2025 no cell
needed it (0 cells withheld by ClinX). In 2021, 14 cells of Table 5 and in 2022, 174 cells of
Table 5 held a whole number from 1 to 15 in a column titled "Patients (c)"; ClinX withheld
them. HRSA's files of 2021 and 2022 use `--` nowhere in Table 5, and its files of 2023 to 2025
do. No other table had such a cell in any year. The ZIP code file has no such cells in the kept
rows.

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
| `coverage.csv`, `.json` | year and state code | year, state, health_centers, covered, verification (see "Coverage" below) |
| `index.json` | the build | files, counts, reads per year, sum check counts |

`key` is the BHCMISID, a text with leading zeros (for example `010030`). A key has the same
grant number in every year it appears, and the build stops if one does not. Of the 258 keys,
251 appear in all five years and 7 in some of them, each without a gap. The program never joins
two keys: one name appears under one key and grant number in 2021 and 2022 and under another key
and grant number in 2023 to 2025, and the tables keep them as two centers, as HRSA lists them.
`number` is empty for a mark, a withheld cell, free text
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
  (`free_text_cells_dropped`): 1,576 cells in 27 columns in 2021, 1,870 in 29 in 2022, 1,813 in
  29 in 2023, 1,876 in 28 in 2024 and 1,819 in 31 in 2025.

## Unnamed rows

In 2021 to 2024, Tables 5, 8A and 9D hold rows whose ID is `---` and whose cells are all `---`.
The reader requires that. Then `table_status.csv` says `row_withheld_unnamed` for a center with
no named row only if the number of unnamed rows equals the number of centers in the file that
have no named row; otherwise it says `row_absent`. The program never says which unnamed row is
whose. The two numbers are equal in each of those tables and years, so no row says `row_absent`.
Of the twelve places' centers, 240 have no named row in each of the three tables in 2021, 104
(Table 5), 111 (Table 8A) and 108 (Table 9D) in 2022, 131, 136 and 133 in 2023, and 131, 129 and
133 in 2024. In 2025 every center has a named row in every table.

## Dictionary notes

The dictionary's column names changed in 2021 (`Row#` and `Column#` became `RowNumber` and
`ColumnNumber`); both are read. UIIDs are compared between years by exact text, and
`line_comparison.csv` says whether the titles are the same. Not every UIID keeps its meaning
between years. In 2025, 4 columns of `OtherDataElements` have row-2 titles that differ from the
dictionary's titles; the snapshot keeps both (`row_two_titles`).

## The second read

`verify` converts each workbook to CSV with LibreOffice and compares every kept text cell with
the same cell in that CSV. A cell ClinX withheld must show a whole number from 1 to 15 there.
All five years were read twice with no difference (434,972 cells in 2021, 496,723 in 2022,
741,813 in 2023, 742,158 in 2024 and 791,745 in 2025), so every row of `values.csv` says
`two_reads`. Any row not covered would say `one_read`. All 188 cells ClinX withheld showed a
whole number from 1 to 15. The count of health centers per state is read twice as well: the rows
of LibreOffice's HealthCenterInfo file are counted by state, and all 59 counts agree in every
year. The result per year is `snapshots/uds/<year>/verification.json`. The reading in the first pass is this program's own
reader, which uses only the standard library.

## Sums that do not add up

Some titles state how a total is made ("Sum of Lines 11a through 11h", "Line 8a + 8b"). Only
those titles are read, with ranges following the dictionary's own order. When a total and all its
parts are numbers they are added. The rule list is `sum_rules.csv` (rules that could not be read
say why). `differences.csv` lists each total as published, its parts as published, and the sum
ClinX calculated for the check, which is not a published figure. There are 227 such rows, all in
Table 8A line 11, column Cc ("Total Cost After Allocation ..."), in 2022 (74), 2023 (52), 2024
(52) and 2025 (49). `index.json` gives the number of sums checked per year (38,942 in all).
Nothing is corrected.

In every one of those rows the total is larger than the sum. Column c is cost after overhead is
allocated, and the gap may be overhead added to line 11 and not to lines 11a to 11h. That reading
has not been checked against HRSA's reporting manual, so ClinX does not call these rows errors and
its pages do not show them as differences.

## Coverage: the count of health centers in every state

`coverage.csv` and `coverage.json` say, for each year and each state or territory code in the
HealthCenterInfo sheet, how many health centers HRSA lists there (`health_centers`) and whether
the records here cover that state (`covered`, `yes` or `no`). A state is covered when it is in
`reference/records/states.csv` at the time the snapshot is made. Each workbook holds 59 codes:
the 50 states, DC, and AS, FM, GU, MH, MP, PR, PW and VI. HRSA lists 1,373 health centers in
2021, 1,370 in 2022, 1,363 in 2023, 1,359 in 2024 and 1,356 in 2025.

The count for a state that is not covered is taken when the snapshot is made and kept in
`snapshots/uds/<year>/state_counts.csv`, which holds a state code and a count and nothing else:
no name, no ID and no address of a health center outside the listed states. A state text that is
not two capital letters stops the snapshot. For a covered state the build requires the count to
equal the number of centers kept for that state and year, and stops if it does not.

`verification` says `two_reads` when the second read counted the same number for that state and
year, and `one_read` otherwise. A code with no health center in a year has no row for that year.

`coverage.csv` has one row per year and code, in the order of year and code. `coverage.json`
holds the same rows under `rows`, and beside them `years`, `latest_year`, `covered_states` (the
codes covered in the latest year), `totals` (for each year: the number of codes, the number of
covered codes, the health centers in all, and the health centers in covered states) and a `note`
that says what is counted. The counts are of health centers. They say nothing about patients, so
the small-count rule does not touch them.

## Limits

* Only the listed states and years.
* The 2021 and 2022 workbooks read without guessing, with the notes above.
* The shared string list of each workbook is held in memory while it is read.
* The tables are large: `data/records/` holds about 204 million bytes in 274 files. `values.csv`
  is about 90 million bytes (1,847,014 rows) and the 258 files of `centers/` about 95 million.
  The snapshots in `snapshots/uds/` are about 18 million bytes.
* `build` and `check` hold every value in memory at once, about 1.3 GB for the twelve places.
