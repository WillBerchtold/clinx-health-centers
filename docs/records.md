# Health center records (the `records` part)

This part reads the yearly workbooks that HRSA publishes about the health centers it funds
(the Uniform Data System, "UDS") and turns what ClinX keeps of them into plain tables. It covers
every state and territory code in HRSA's files: the 50 states, the District of Columbia (DC),
American Samoa (AS), the Federated States of Micronesia (FM), Guam (GU), the Marshall Islands
(MH), the Northern Mariana Islands (MP), Puerto Rico (PR), Palau (PW) and the U.S. Virgin Islands
(VI). These 59 codes are listed in `reference/records/states.csv`. The years are 2021 to 2025:
1,377 health centers and 6,821 rows of one center in one year. Every value in the tables is the
text HRSA published, with HRSA's own marks kept as marks. ClinX changes, rounds or fills in
nothing, with one exception, the small-count rule below.

| Code | Centers in 2021 | 2022 | 2023 | 2024 | 2025 | Centers in any year |
| --- | --- | --- | --- | --- | --- | --- |
| AK | 27 | 27 | 27 | 27 | 27 | 28 |
| AL | 17 | 17 | 17 | 17 | 17 | 17 |
| AR | 12 | 12 | 12 | 12 | 12 | 12 |
| AS | 1 | 1 | 1 | 1 | 1 | 1 |
| AZ | 23 | 23 | 23 | 23 | 23 | 23 |
| CA | 174 | 174 | 172 | 171 | 170 | 174 |
| CO | 19 | 19 | 19 | 19 | 19 | 19 |
| CT | 16 | 16 | 16 | 16 | 16 | 16 |
| DC | 8 | 8 | 8 | 8 | 8 | 8 |
| DE | 3 | 3 | 3 | 3 | 3 | 3 |
| FL | 47 | 47 | 47 | 47 | 47 | 47 |
| FM | 4 | 4 | 4 | 4 | 4 | 4 |
| GA | 35 | 35 | 35 | 35 | 35 | 35 |
| GU | 1 | 1 | 1 | 1 | 1 | 1 |
| HI | 14 | 13 | 13 | 13 | 13 | 14 |
| IA | 14 | 14 | 14 | 14 | 14 | 14 |
| ID | 14 | 14 | 14 | 14 | 14 | 14 |
| IL | 45 | 45 | 45 | 45 | 45 | 45 |
| IN | 27 | 27 | 27 | 26 | 26 | 27 |
| KS | 19 | 19 | 19 | 19 | 19 | 19 |
| KY | 25 | 25 | 25 | 25 | 25 | 26 |
| LA | 36 | 36 | 36 | 36 | 35 | 36 |
| MA | 37 | 37 | 37 | 37 | 37 | 37 |
| MD | 17 | 17 | 17 | 16 | 16 | 17 |
| ME | 18 | 18 | 18 | 18 | 18 | 18 |
| MH | 1 | 1 | 1 | 1 | 1 | 1 |
| MI | 39 | 39 | 39 | 39 | 39 | 39 |
| MN | 16 | 16 | 16 | 16 | 16 | 16 |
| MO | 28 | 28 | 27 | 27 | 27 | 28 |
| MP | 1 | 1 | 1 | 1 | 1 | 1 |
| MS | 20 | 20 | 20 | 20 | 20 | 20 |
| MT | 14 | 14 | 14 | 13 | 13 | 14 |
| NC | 39 | 39 | 38 | 38 | 38 | 39 |
| ND | 4 | 4 | 4 | 4 | 4 | 4 |
| NE | 7 | 7 | 7 | 7 | 7 | 7 |
| NH | 9 | 9 | 9 | 9 | 9 | 9 |
| NJ | 24 | 23 | 23 | 23 | 23 | 25 |
| NM | 16 | 16 | 16 | 16 | 16 | 16 |
| NV | 8 | 8 | 7 | 7 | 7 | 8 |
| NY | 63 | 63 | 63 | 63 | 64 | 64 |
| OH | 51 | 51 | 51 | 51 | 51 | 51 |
| OK | 21 | 21 | 21 | 21 | 21 | 21 |
| OR | 30 | 30 | 30 | 30 | 30 | 30 |
| PA | 42 | 42 | 42 | 42 | 40 | 42 |
| PR | 21 | 21 | 21 | 21 | 21 | 21 |
| PW | 1 | 1 | 1 | 1 | 1 | 1 |
| RI | 8 | 8 | 8 | 8 | 8 | 8 |
| SC | 23 | 23 | 23 | 23 | 23 | 23 |
| SD | 4 | 4 | 4 | 4 | 4 | 4 |
| TN | 29 | 29 | 29 | 29 | 29 | 29 |
| TX | 72 | 72 | 71 | 71 | 71 | 72 |
| UT | 13 | 13 | 12 | 12 | 12 | 13 |
| VA | 26 | 26 | 26 | 26 | 26 | 26 |
| VI | 2 | 2 | 2 | 2 | 2 | 2 |
| VT | 11 | 11 | 11 | 11 | 11 | 11 |
| WA | 27 | 27 | 27 | 27 | 27 | 27 |
| WI | 16 | 16 | 16 | 16 | 16 | 16 |
| WV | 28 | 28 | 28 | 28 | 28 | 28 |
| WY | 6 | 5 | 5 | 5 | 5 | 6 |
| All 59 | 1,373 | 1,370 | 1,363 | 1,359 | 1,356 | 1,377 |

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
uv run healthcenters records check                    # rebuild file by file, fail on any difference
```

`raw/` is not kept in git. `snapshots/` is the kept subset of each workbook. `data/` is built only
from `snapshots/` and `reference/`, so `build` and `check` need no workbook. `verify` needs
LibreOffice at `/Applications/LibreOffice.app` and the workbook.

## In the agency's file, and in a snapshot

| In HRSA's workbook | In the snapshot |
| --- | --- |
| HealthCenterInfo, every health center | The centers of the listed states, which is every health center in the file (1,356 to 1,373 a year), 17 named columns |
| HealthCenterInfo, the state code of every row | `state_counts.csv`: each state code and how many health centers have it. For a code that is not on the list, nothing else would be kept |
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
gives the count per table. Findings for all 59 codes: In 2023, 2024 and 2025 no cell needed it
(0 cells withheld by ClinX). In 2021, 82 cells of Table 5 and in 2022, 751 cells of Table 5 held
a whole number from 1 to 15 in a column titled "Patients (c)"; ClinX withheld them. HRSA's files
of 2021 and 2022 use `--` nowhere in Table 5, and its files of 2023 to 2025 do. No other table
had such a cell in any year. The ZIP code rows have no such cell in any year.

## Output files in `data/records/`

| File | One row per | Columns |
| --- | --- | --- |
| `health-centers.csv`, `.json` | center and year | health_center, grant_number, year, sheet_row, name_as_published, street, address_line_2, city, state, zip, funding_chc, funding_mhc, funding_ho, funding_ph, funding_msaw, funding_hp, funding_rph, urban_rural, sites |
| `lines.csv`, `.json` | year and UIID | year, uiid, table_name, sheet, sheet_column, line, line_title, column, column_title, kind, kind_rule |
| `values/<year>/<state>.csv` | center, year, UIID | year, health_center, uiid, sheet_row, value_as_published, number, mark, verification (see "One file per year and state" below) |
| `centers/<key>.json` | center | the center's rows, values by year, sites, ZIP rows, table status |
| `sites.csv` | site, year | listed columns, weekly hours as published |
| `zips/<year>/<state>.csv` | ZIP code, center, year | counts as published with a mark column for each |
| `table_status.csv` | center, year, sheet | `row_present`, `row_withheld_unnamed` or `row_absent` |
| `line_comparison.csv` | UIID and pair of years | whether table, line title and column title are the same |
| `verification.csv` | year and sheet | cells compared, agreed, differing, withheld cells confirmed |
| `notes.csv` | note | exponent numbers (see below) |
| `sum_rules.csv`, `differences.csv` | rule, difference | sums read from line titles and those that do not add up |
| `coverage.csv`, `.json` | year and state code | year, state, health_centers, covered, verification (see "Coverage" below) |
| `index.json` | the build | every other file with its size in bytes, counts, reads per year, sum check counts |

`key` is the BHCMISID, a text with leading zeros (for example `010030`). A key has the same
grant number in every year it appears, and the build stops if one does not. Of the 1,377 keys,
1,352 appear in all five years and 25 in some of them, each without a gap. No key is listed in
more than one state. A key is made of capital letters and digits, and the build stops on any
other key, on two keys that differ only in capital and small letters, and on a key listed twice
in one year.

A name does not identify a health center. The program never joins two keys: one name in New
Jersey appears under one key and grant number in 2021 and 2022 and under another key and grant
number in 2023 to 2025, and the tables keep them as two centers, as HRSA lists them. Six other
names are each used in the same years by health centers in different states (for example
"COMMUNITY HEALTH CENTERS, INC." in Florida, Oklahoma and Utah), and those are different health
centers with different keys. For 74 keys the published name is written differently in different
years; `health-centers.csv` keeps each year's name as published.

`number` is empty for a mark, a withheld cell, free text and any value with a leading zero. The
funding flags were renamed in 2025 (MHC, HO and PH became MSAW, HP and RPH). They stay as
published, side by side, and are never merged.

`kind` says what a column holds: `patients`, `visits`, `fte`, `dollars`, `percent`, `count`,
`text` or `other`. It comes from the ordered list `reference/records/kinds.csv`, first match
wins, and `kind_rule` is the rule's number (0 for `other`). One rule uses evidence: if HRSA used
`--` in a column in that year's file, the column is `patients`.

## One file per year and state

The value cells of every health center and year would make one table of about 492 million bytes
(9,931,615 rows). GitHub warns about a file over 50 million bytes and refuses one over 100
million, so no kept file here may be larger than 40 million bytes, and `build` and `snapshot`
stop before writing anything if a file would be. The value cells are therefore kept as 295
files, one for each year and state code that has a health center: `values/<year>/<state>.csv`,
for example `values/2025/NY.csv`. The ZIP code rows are kept the same way, in
`zips/<year>/<state>.csv`.

* The state is the one HRSA lists the health center in for that year, the `state` column of
  `health-centers.csv`. If HRSA listed a health center in another state in a later year, its
  rows of that year would be in that state's file. No health center changes state in these five
  years.
* Every value file has the same header, and every ZIP file has the same header. The rows of a
  file are in the order of the health center's key. Within one health center the value rows
  are in the order of the UIID text, and the ZIP rows follow the order of the rows in HRSA's
  sheet.
* The files of one kind, read one after another with the header taken once, are the whole
  table. Nothing is in two files and nothing is left out: a row of a health center that is in no
  list of that year stops the build.
* Year and state together are used because one of them alone is too large. All of 2025 in one
  file would be about 139 million bytes, and all five years of California about 63 million. The
  largest value file is `values/2025/CA.csv`, about 18 million bytes, and the largest ZIP file is
  `zips/2025/CA.csv`, about 1.4 million bytes.
* `index.json` lists every file with its size, so a reader can see which files exist without
  walking the folders. `coverage.csv` has one row for each year and code, and each of its rows
  has one value file and one ZIP file.
* `sites.csv` (about 17 million bytes, 78,579 rows) and every other table stay one file each.

`centers/<key>.json` holds the same cells again, arranged by health center: one file for each of
the 1,377 keys, with all its years.

## Cell text rules

* A cell's text is the stored text. HRSA stores nearly every cell as a shared string, numbers
  included, so `12345` and `1e+05` are kept character for character.
* Exponent numbers such as `1e+05` keep that text. `number` holds the exact plain decimal
  (`100000`) and each one is listed in `notes.csv`.
* A number column that holds something which is not a number has that cell blanked and counted
  (none were found).
* Typed free text is dropped, its marks kept. Counts per column and year are in `snapshot.json`
  (`free_text_cells_dropped`): 7,417 cells in 28 columns in 2021, 8,671 in 29 in 2022, 8,672 in
  29 in 2023, 8,901 in 29 in 2024 and 8,590 in 32 in 2025.

## Unnamed rows

In 2021 to 2024, Tables 5, 8A and 9D hold rows whose ID is `---` and whose cells are all `---`.
The reader requires that. Then `table_status.csv` says `row_withheld_unnamed` for a center with
no named row only if the number of unnamed rows equals the number of centers in the file that
have no named row; otherwise it says `row_absent`. The program never says which unnamed row is
whose. The two numbers are equal in each of those tables and years, so no row says `row_absent`.
In 2021, 1,279 of the 1,373 centers have no named row in each of the three tables. The numbers
are 579 (Table 5), 629 (Table 8A) and 630 (Table 9D) in 2022, 616, 653 and 657 in 2023, and 645,
671 and 670 in 2024. In 2025 every center has a named row in every table.

## Dictionary notes

The dictionary's column names changed in 2021 (`Row#` and `Column#` became `RowNumber` and
`ColumnNumber`); both are read. UIIDs are compared between years by exact text, and
`line_comparison.csv` says whether the titles are the same. Not every UIID keeps its meaning
between years. In 2025, 4 columns of `OtherDataElements` have row-2 titles that differ from the
dictionary's titles; the snapshot keeps both (`row_two_titles`).

## The second read

`verify` converts each workbook to CSV with LibreOffice and compares every kept text cell with
the same cell in that CSV. A cell ClinX withheld must show a whole number from 1 to 15 there.
All five years were read twice with no difference (2,194,497 cells in 2021, 2,491,289 in 2022,
3,818,594 in 2023, 3,821,276 in 2024 and 4,095,135 in 2025), so every row of every value file
says `two_reads`. Any row not covered would say `one_read`. All 833 cells ClinX withheld showed a
whole number from 1 to 15. The count of health centers per state is read twice as well: the rows
of LibreOffice's HealthCenterInfo file are counted by state, and all 59 counts agree in every
year. The result per year is `snapshots/uds/<year>/verification.json`. The reading in the first
pass is this program's own reader, which uses only the standard library.

## Sums that do not add up

Some titles state how a total is made ("Sum of Lines 11a through 11h", "Line 8a + 8b"). Only
those titles are read, with ranges following the dictionary's own order. When a total and all its
parts are numbers they are added. The rule list is `sum_rules.csv` (rules that could not be read
say why). `differences.csv` lists each total as published, its parts as published, and the sum
ClinX calculated for the check, which is not a published figure. There are 1,318 such rows, all
in Table 8A line 11, column Cc ("Total Cost After Allocation ..."), in 2022 (373), 2023 (327),
2024 (312) and 2025 (306). `index.json` gives the number of sums checked per year (210,621 in
all). Nothing is corrected.

In every one of those rows the total is larger than the sum. Column c is cost after overhead is
allocated, and the gap may be overhead added to line 11 and not to lines 11a to 11h. That reading
has not been checked against HRSA's reporting manual, so ClinX does not call these rows errors and
its pages do not show them as differences.

## Coverage: the count of health centers in every state

`coverage.csv` and `coverage.json` say, for each year and each state or territory code in the
HealthCenterInfo sheet, how many health centers HRSA lists there (`health_centers`) and whether
the records here cover that state (`covered`, `yes` or `no`). A state is covered when it is in
`reference/records/states.csv` at the time the snapshot is made. Each workbook holds 59 codes:
the 50 states, DC, and AS, FM, GU, MH, MP, PR, PW and VI. All 59 are on the list, so every one of
the 295 rows says `yes`. HRSA lists 1,373 health centers in 2021, 1,370 in 2022, 1,363 in 2023,
1,359 in 2024 and 1,356 in 2025, and the records hold every one of them.

The count for every code is taken when the snapshot is made and kept in
`snapshots/uds/<year>/state_counts.csv`, which holds a state code and a count and nothing else.
If a later workbook held a code that is not on the list, that count would be the only thing kept
about its health centers (no name, no ID and no address) and its row would say `no`, until the
code is added to the list. A state text that is not two capital letters stops the snapshot. For
a covered state the build requires the count to equal the number of centers kept for that state
and year, and stops if it does not.

`verification` says `two_reads` when the second read counted the same number for that state and
year, and `one_read` otherwise. Every row says `two_reads`. A code with no health center in a
year has no row for that year; each of the 59 codes has a health center in every one of the five
years.

`coverage.csv` has one row per year and code, in the order of year and code. `coverage.json`
holds the same rows under `rows`, and beside them `years`, `latest_year`, `covered_states` (the
codes covered in the latest year), `totals` (for each year: the number of codes, the number of
covered codes, the health centers in all, and the health centers in covered states) and a `note`
that says what is counted. The counts are of health centers. They say nothing about patients, so
the small-count rule does not touch them.

## Limits

* Only the listed years. A state or territory code that is not on the list would have only its
  count kept.
* The 2021 and 2022 workbooks read without guessing, with the notes above.
* The shared string list of each workbook is held in memory while it is read.
* The tables are large: `data/records/` holds about 1,056 million bytes in 1,981 files. The 295
  value files are about 492 million bytes (9,931,615 rows), the 1,377 files of `centers/` about
  492 million, and the 295 ZIP files about 41 million (486,709 rows). The snapshots in
  `snapshots/uds/` are about 86 million bytes.
* `build` and `check` work through one year at a time, and within a year one state and one
  health center at a time, so they never hold every value in memory at once. With all 59 codes
  each takes about 41 seconds and at its peak about 0.8 GB of memory on the machine they were
  measured on. `snapshot` and `verify` read one workbook at a time and peak at about 0.3 GB and
  0.5 GB.
* `check` rebuilds every file from the snapshots and compares it with the kept file, one file at
  a time. It names each file that differs, each file that is missing and each file that should
  not be there.
