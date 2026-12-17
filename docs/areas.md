# Areas: what changed in shortage areas, underserved areas and health center sites

This page describes the `areas` part of the repository. It keeps a small dated copy of five
public files from the Health Resources and Services Administration (HRSA) and says what changed
between two dates. HRSA's files show today only, so a clinic leader or a recruiter who wants to
know what was designated, withdrawn, proposed for withdrawal or rescored in a state has had to
look up one address at a time. The tables written here are for them, and for anyone building a
page or an assistant built on them. A table says what changed and when HRSA's own dates say it
happened. It never says why, and it never ranks or judges an area, a health center or an agency.

## Where the values come from

HRSA publishes all five files at `https://data.hrsa.gov/DataDownload/DD_Files/` and refreshes
them daily. The repository's source list records "Usage limitations: None" for each, as HRSA
lists them on its data download page. Each download is saved under `raw/areas/<day>/` (kept out
of git) and recorded in `sources/manifest.csv` with its address, the time it was retrieved, its
size and its SHA-256. The five files of 17 December 2026 were saved from HRSA's data download page in a
browser, because HRSA refused the downloader that day; their manifest rows give the time each file was saved.

| File | What it is |
| --- | --- |
| `BCD_HPSA_FCT_DET_PC.csv` | Health Professional Shortage Areas for primary care. 81,033 rows, 17,924 distinct HPSA IDs. |
| `BCD_HPSA_FCT_DET_DH.csv` | The same for dental health. 47,645 rows, 13,426 distinct HPSA IDs. |
| `BCD_HPSA_FCT_DET_MH.csv` | The same for mental health. 42,213 rows, 11,589 distinct HPSA IDs. |
| `MUA_DET.csv` | Medically Underserved Areas and Populations. 20,153 rows, 4,920 distinct MUA/P IDs. |
| `Health_Center_Service_Delivery_and_LookAlike_Sites.csv` | One row per health center site (service delivery sites and look-alike sites). 19,616 rows. |

The row counts are those of the download of 16 November 2026. In the four area files, HRSA
publishes one row for each component of a designation: a county, a county subdivision or a census
tract. A facility designation has one row. The header row of each file ends with an empty column
that has no values; it is counted as `(unnamed trailing column)` and dropped.

## How to run it

You need Python 3.12 and `uv`. From the repository folder:

```bash
uv run healthcenters fetch areas        # download the five files into raw/areas/<day>/
uv run healthcenters areas snapshot     # snapshot, and add what changed to changes.csv
uv run healthcenters areas build        # write the day-one tables in data/areas/
uv run healthcenters areas check        # rebuild in memory; fail if a file on disk differs
uv run healthcenters areas changes snapshots/old snapshots/new   # count changes between two folders
```

`areas snapshot` reads the newest day under `raw/areas/` that holds all five files (or the day
given with `--day`). It checks each file against its row in `sources/manifest.csv`, compares the
new snapshot with the one in `snapshots/areas/latest/`, appends the differences to
`data/areas/changes.csv`, and then replaces `latest`. The first snapshot writes no changes.
Running it twice on the same download adds nothing. If a snapshot has fewer than 80 percent of
the rows of the one before in any table, the command stops with exit code 2 and writes nothing;
`--force` accepts it. A snapshot from an older day than the one kept is refused.

The same snapshot always gives the same bytes. Every table is sorted by a stated key, nothing in
a file comes from the clock of the machine, and the tables are written through
`healthcenters.common`.

## What is kept and what is dropped

The rule is "keep only what is on the list". The lists are written in
`src/healthcenters/areas/fields.py`. A column that is not on them is dropped when the file is
read, and the program records only its name and how many rows had a value in it (`snapshot.json`
shows this for every file). Each column is kept or dropped by name, from the written list. A new column in HRSA's file is dropped until a person adds it to the
list, and the program names it in its output as a column not on the list.

| In HRSA's file | In a snapshot |
| --- | --- |
| Designation ID, name, designation type, discipline, status | Kept |
| HPSA score, PC MCTA score (primary care only), IMU score and the three scores that make it up | Kept as published text |
| Designation date, last update date, withdrawn date | Kept as published, with an ISO date beside each |
| FTE, shortage, degree of shortage, formal ratio, provider ratio goal | Kept as published text |
| Designation population, estimated served and underserved population, resident civilian population, percent below poverty, percent aged 65 and over, infant mortality rate, providers per 1000 | Kept as published text |
| Primary state, metropolitan indicator, population type, provider type, break in designation | Kept |
| Address, city and postal code of a facility designation, and its BHCMIS organization number | Kept |
| The rows of the components of a designation | Counted, fingerprinted and summarised (see below); not copied |
| County of each component | Kept as one sorted list of county names, as HRSA writes them |
| State of each component | Kept as one sorted list of state codes |
| Rural status and type of each component | Kept as a count of components for each value |
| Names, codes and numbers of components (component name, tract, subdivision, FIPS codes) | Dropped |
| Codes and name variants of a kept column (status code, state name, region, FIPS codes, discipline number) | Dropped |
| Longitude, latitude and the geocoding coordinates | Dropped |
| Border indicators, the warehouse's own record date and its text form | Dropped |
| Site: BPHC assigned number, health center number, BHCMIS organization number, health center name and type, grantee organization type | Kept |
| Site: name, role (service delivery, administrative), status, location setting, location type, operator | Kept |
| Site: operating schedule, operating calendar, hours per week, date added to scope | Kept (the date as published, with an ISO date beside it) |
| Site: street address, city, state, postal code, county | Kept |
| Site: the three columns that name a member of Congress (representative and two senators) and the four congressional district columns | **Dropped when the file is read** |
| Site: telephone number | **Dropped** |
| Site: web address | **Dropped** |
| Site: Medicare billing number and NPI number | **Dropped** |
| Site: the health center organization's own address (a repeat of the health center's records) | Dropped |
| Site: coordinates, region and FIPS codes, code variants of kept columns | Dropped |
| Any column the program does not know | **Dropped**; only its name and count are kept in `snapshot.json` |

The files hold no "other, specify" free-text cells, so no such cells were dropped in this
version. If one appears it is dropped like any column not on the list and shows up by name.

## Which columns are the same on every row of a designation

The four area files carry the same designation values on each of a designation's rows, and
different component values. This was checked against the download of 16 November 2026 by
grouping rows by ID.

- The same on every row of a designation, apart from the exceptions below: name, type, discipline,
  score, state, status, the three dates, FTE, shortage and population figures, address, ratios,
  break in designation. These are the columns on the designation list in `fields.py`.
- Different from row to row (component values): the geography number or area code, the county,
  the state of the component, rural status, the component type, and the name, code and FIPS
  columns of the component.
- Exceptions. HRSA reuses an ID for a second designation in 12 cases: one in the primary care
  file (`12099920F8`, two designations with different dates and scores), one in the dental file
  (`620153`), and ten IDs in the underserved area file. In the underserved area file the second
  designation can even lie in another state (for example the ID `00307`). The program does not
  merge them. When an ID holds more than one designation, each gets the key
  `<ID>~<designation date>~<type>` (the type written in lower case with hyphens), and the IDs
  are listed in `snapshot.json` under `ids_holding_more_than_one_designation`. If two designations
  of one ID cannot be told apart by date and type, the program stops and writes nothing.
  If a designation's key changes because its ID gains a second designation, the comparison matches
  the two by ID, discipline, designation date and type, and reports no addition or removal.
- In some designations a component's geography number appears on more than one row (4 rows in the
  primary care file, 97 in the dental file, 358 in the underserved area file). They are counted in
  `component_count` as the file has them, and listed per file as `duplicate_component_rows` in
  `snapshot.json`.
- HRSA uses the state code `XX` where no state is given: 7 shortage area designations (5 primary
  care, 2 dental) and 377 sites, which have no city or postal code. It is kept as published and
  has its own table, `states/XX.json`.

## The snapshot: `snapshots/areas/latest/`

Values are kept as the file's own text. Nothing is rounded, filled in or added up. A blank cell
stays blank, and an agency's own mark such as `NA` or `Not Applicable` stays as written.
There are no parsed numbers in a snapshot. The columns whose names end in `_as_published` hold a
date as HRSA wrote it (month, day, year in the shortage area and sites files; year, month, day in
the underserved area file); the `_iso` column beside it holds the same date as `YYYY-MM-DD`, empty
when the date is empty. A date that cannot be read leaves the `_iso` column empty and is counted
in `snapshot.json`; there are none in this download. Rows are sorted by `key`.

Together the three tables are about 22 MB (about 4 MB compressed), and from one day to the next
only the rows that changed differ.

### `hpsa.csv`: one row per shortage area designation (42,941 rows)

| Column | Meaning |
| --- | --- |
| `key` | `<discipline>/<HPSA ID>`; see the exceptions above |
| `id` | HPSA ID as published |
| `discipline` | `PC` primary care, `DH` dental health, `MH` mental health. Taken from which file the row came from |
| `name` | HPSA name |
| `designation_type` | Designation type (geographic, population, facility types) |
| `discipline_class` | HPSA discipline class as published |
| `hpsa_score` | HPSA score as published |
| `pc_mcta_score` | PC MCTA score as published; primary care file only, empty in the others |
| `primary_state` | Primary state abbreviation |
| `status` | `Designated`, `Proposed For Withdrawal` or `Withdrawn` |
| `designation_date_as_published`, `designation_date_iso` | Designation date |
| `last_update_date_as_published`, `last_update_date_iso` | HRSA's "last update date". It says only that the date moved, never what was updated |
| `withdrawn_date_as_published`, `withdrawn_date_iso` | Withdrawn date; empty when HRSA has none |
| `metropolitan_indicator` | As published |
| `degree_of_shortage`, `fte`, `shortage` | As published |
| `designation_population`, `estimated_served_population`, `estimated_underserved_population`, `resident_civilian_population` | As published |
| `percent_below_100_poverty`, `formal_ratio`, `provider_ratio_goal` | As published |
| `population_type`, `provider_type`, `break_in_designation` | As published |
| `bhcmis_organization_id` | HRSA's organization number for a facility designation |
| `address`, `city`, `postal_code` | The facility's address (facility designations only) |
| `component_count` | Number of rows HRSA publishes for the designation |
| `component_fingerprint` | The first 12 characters of the SHA-256 of the sorted list of the components' geography numbers, one per line. A redrawn area changes it |
| `component_types` | Components counted by type, for example `Census Tract=12;Single County=1` |
| `rural_status_components` | Components counted by HRSA's rural status, for example `Non-Rural=9;Rural=3`. A component with no entry is counted as `(blank)` |
| `states` | The states of the components, sorted, joined with `;` |
| `counties` | The distinct county names of the components, as HRSA writes them (for example `Lassen County, CA`), sorted, joined with `;` |

### `mua.csv`: one row per underserved area designation (4,930 rows)

`key` is the MUA/P ID, with the suffix described above for the ten reused IDs. The columns
`id`, `name`, `designation_type`, `population_type`, `primary_state`, `status`, the three date
pairs, `break_in_designation`, `designation_population`, `resident_civilian_population` and the
five summary columns (`component_count` to `counties`) mean the same as in `hpsa.csv`. In addition:
`imu_score`; `percent_below_100_poverty` and `percent_below_100_poverty_score`;
`percent_age_65_and_over` and `percent_age_65_and_over_score`; `infant_mortality_rate` and
`infant_mortality_rate_score`; `providers_per_1000`, `ratio_of_providers_per_1000` and
`ratio_of_providers_score`. All are HRSA's text. There is no `discipline` column. The component
fingerprint uses HRSA's "MUA/P Area Code".

### `sites.csv`: one row per site (19,616 rows)

The key is the BPHC assigned number. It is present and unique on every row of the download of
16 November 2026; a repeated or empty key stops the program with a message. Columns:
`health_center_number`, `bhcmis_organization_id`, `health_center_name`, `health_center_type`
(health center or look-alike), `grantee_organization_type`, `site_name`, `site_role`,
`site_status`, `location_setting`, `location_type`, `operator`, `operating_schedule`,
`operating_calendar`, `hours_per_week`, `added_to_scope_as_published`, `added_to_scope_iso`,
`address`, `city`, `state`, `postal_code`, `county`. All are HRSA's text. In this download every
site has the status `Active`.

### `snapshot.json`

The day (the folder the downloads were saved in), each source file with its SHA-256, size and the
time it was retrieved (copied from `sources/manifest.csv`; the program checks that the file on
disk has that SHA-256), rows in and rows out for each file, the ID lists described above, and for
each file the columns that were dropped, each with its reason and the number of rows that had a
value in it, and the columns not on the list.

## Changes: `data/areas/changes.csv`

One row per change, appended by `areas snapshot` before `latest` is replaced. A row says what
changed and never why.

| Column | Meaning |
| --- | --- |
| `from_day`, `to_day` | The two snapshot days compared |
| `file` | `hpsa`, `mua` or `sites` |
| `key` | The key in the snapshot |
| `state` | Primary state (designations) or site state |
| `name` | Designation name or site name |
| `kind` | One of the kinds below |
| `field` | The snapshot column that changed |
| `before`, `after` | The published text before and after |

Kinds for designations (`hpsa`, `mua`):

| Kind | When |
| --- | --- |
| `added` | The key is in the new snapshot only (`after` is its status) |
| `no longer listed` | The key is in the old snapshot only (`before` is its status) |
| `withdrawn` | The status became `Withdrawn` |
| `proposed for withdrawal` | The status became `Proposed For Withdrawal` |
| `designated again` | The status became `Designated` from one of the other two |
| `score changed` | `hpsa_score`, `pc_mcta_score` or `imu_score` changed |
| `area redrawn` | The component count or fingerprint changed (the `before` and `after` show both) |
| `field changed` | Any other kept column changed, one row for each column |

Kinds for sites: `site added`, `site no longer listed`, `site kind no longer listed by HRSA`,
`site status changed`, `address added`, `address no longer given`, `address written
differently`, `address changed` and `field changed`. When the street address, city, state or
postal code changed, the two addresses are written out in `before` and `after`. The change is
`address added` when HRSA's file gives an address where the copy before gave none (no street,
city or postal code), and `address no longer given` the other way round. It is `address written
differently` when the two agree once the unit part (suite, apartment, room, floor, building) is
left out and both are written in one style, with the same city, state and five-digit ZIP Code;
otherwise it is `address changed`. HRSA's file does not say why an address changed, so no kind
says that a site moved.

A change of status also changes dates in HRSA's file, and those appear as `field changed` rows
beside the status row. ISO date columns are not compared on their own because they only restate
the published date. If an area is redrawn, its `counties`, `states` and component summaries can
also appear as `field changed`.

A value HRSA only wrote another way is not a change (`src/healthcenters/areas/vocabulary.py`):
a label HRSA renamed under the same code (in December 2026, "Geographic HPSA" became "HPSA
Geographic", "Service Delivery Site" became "Service Site", "Mobile Van" became "Mobile", and the
site file moved to a new list of location settings), a street address in another style
(capitals, "Suite" or "STE", "Mount" or "Mt", "#", punctuation), a ZIP+4 suffix, and a county given as "Not
Determined" instead of left blank. Each rename is written out by hand after checking HRSA's code
column. The snapshot keeps HRSA's values as published, so the tables use HRSA's current wording.

A site missing from a newer file was not closed as far as the file says; the only sign of a
closure is `site status changed`. A missing site is `site no longer listed`, or `site kind no
longer listed by HRSA` when HRSA stopped publishing every site of its kind. HRSA's file of 17
December 2026 no longer lists administrative-only sites; its file of 16 November 2026 did.

A designation that HRSA's file gives no state (`XX`) is counted under `XX`, as the file has it,
and never in an earlier state. HRSA's file of 17 December 2026 dropped the address of 293 facility
designations that its file of 16 November 2026 placed in a state, and with it every state column
of their rows; no other column of the file names the state. The two digits after the discipline
digit of a ten-character HPSA ID are a state FIPS code, but on the 16 November 2026 file that
reproduces the known state for 41,433 of 41,447 designations, not all, so it is not used.
`snapshot.json` keeps, as a fact about the earlier copy, the state that copy gave each of them
under the same ID (`last_states_given`, with the day of the copy). The state files list them
under `no_state_given`, with that state in the column `last_state_given`: the file of `XX` lists
every designation with no state, and a state's file those whose last state given is that state,
which are not in its counts. Their change rows are filed under `XX`.

## The day-one tables: `data/areas/`

A tracker with one snapshot already has something to show, because HRSA's files carry their own
dates. Every table below is built from `snapshots/areas/latest/` (and, for the changes, from
`changes.csv`). "Recent" always means the 365 days up to and including the snapshot's day (the
window start is the snapshot's day minus 365 days). The program never uses the clock.

Which state a designation belongs to: the state in HRSA's primary state column. Components can
lie in other states. In this download 46 designations have a component in a state other than
their primary state (49 state-designation pairs); each is counted once for its primary state and
the other states are named in its `states` column. `states.json` also reports, for each state,
how many designations have a component there while their primary state is elsewhere.

| File | What it holds |
| --- | --- |
| `recent.csv`, `recent.json` | One row per designation and event whose date falls in the window |
| `proposed.csv`, `proposed.json` | Every designation whose status is `Proposed For Withdrawal` |
| `sites-recent.csv`, `sites-recent.json` | Sites added to scope in the window, and sites whose status is not `Active` |
| `states.json` | Counts for every state and territory |
| `states/<ST>.json` | Everything above for one state, including that state's rows of `changes.csv` |
| `index.json` | The snapshot day, the source fingerprints, national counts and the size of every file |

The JSON versions of the three row tables hold `snapshot_day`, `window_start`, `window_end`,
`notes`, `columns` and `rows` (each row an object with the same columns as the CSV).

### `recent.csv` (8,856 rows)

Sorted by `event_date_iso` from newest to oldest, then `file`, `discipline`, `key`, `event`.

| Column | Meaning |
| --- | --- |
| `event_date_iso`, `event_date_as_published` | The date of the event |
| `event` | `designated` (HRSA's designation date), `withdrawn` (HRSA's withdrawn date) or `updated` (HRSA's last update date) |
| `file`, `discipline` | `hpsa` with `PC`, `DH` or `MH`, or `mua` with an empty discipline |
| `key`, `id`, `name`, `designation_type` | As in the snapshot |
| `state`, `states`, `counties` | Primary state, states of the components, counties of the components |
| `score` | `hpsa_score` for `hpsa`, `imu_score` for `mua`, as published |
| `status` | HRSA's status on the snapshot's day, which can differ from what the event suggests |

`updated` means only that HRSA's last update date for the designation falls in the window. The
file does not say what was updated, so a row with this event says nothing about a score, an area
or a status. A designation with a designation date, a withdrawn date and a last update date in the
window has one row for each.

### `proposed.csv` (2,486 rows)

Sorted by `state`, `file`, `discipline`, `key`. Columns: `file`, `discipline`, `key`, `id`,
`name`, `designation_type`, `state`, `states`, `counties`, `score`, `status`, and the designation
date and last update date, each as published and as ISO.

### `sites-recent.csv` (1,761 rows)

Sorted by `reason`, then date added (newest first), `state`, `key`. Columns: `reason`
(`added to scope in the last 365 days` or `status is not Active`; a site can have both and then
has two rows), `state`, `key`, `site_name`, `health_center_number`, `health_center_name`,
`site_status`, `added_to_scope_as_published`, `added_to_scope_iso`, `address`, `city`,
`postal_code`, `county`. On 16 November 2026 no site had a status other than `Active`.

### `states.json` and `states/<ST>.json`

These are counts of rows in HRSA's files on the snapshot's day, and say so in their `notes`.
For each state code (60 appear, including `XX`):

- `designations`: for each of `hpsa-pc`, `hpsa-dh`, `hpsa-mh` and `mua` and each status, the
  number of `designations`, and the number of `file_rows`. `file_rows` is the number of rows in
  HRSA's file with that primary state and status, so a reader can reproduce it by filtering
  the file. `designations` is the number of distinct designations in those rows; it equals the
  number of distinct IDs except in Kansas, where one ID in the primary care file and one in the
  dental file hold two withdrawn designations each.
- `designations_with_components_in_other_states` and
  `designations_from_other_primary_states_with_components_here`.
- `sites`: sites by status, by the site's state.
- `recent_events`: for each series, the count of `designated`, `withdrawn` and `updated` events
  in the window (the rows of `recent.csv`).
- `sites_added_to_scope_in_window`, `sites_not_active`, `change_rows` (rows of `changes.csv`
  for the state).

A state file also holds the rows of `recent`, `proposed`, `sites_recent` and `changes` for the
state, each with its columns listed beside it (`recent_columns`, and so on). A state's recent,
proposed and site rows are those whose `state` column is that state. `no_state_given` lists
designations HRSA's file gives no state (`file`, `discipline`, `key`, `id`, `name`,
`designation_type`, `status`, `score`, `last_state_given`, `last_state_given_in_copy_of`): every
one in the file of `XX`, and in a state's file those whose last state given is that state.

### `index.json`

The snapshot day, the window, each source file with its SHA-256 and retrieval time, the national
counts (the same counts as the states, summed), the IDs that hold more than one designation,
the number of change rows so far, the list of states, and the size in bytes of every file in
`data/areas/` and of the snapshot files.

## The check

`uv run healthcenters areas check` rebuilds every table in memory from `snapshots/areas/latest/`
and `changes.csv`, and fails (exit code 1) if a file on disk is missing, differs, or is not on the
expected list. It also fails if the snapshot is not in its standard form, if `snapshot.json`'s row
counts differ from the tables, if `changes.csv` holds a kind that is not on the list or is out of
day order, or if any snapshot or table holds text that looks like a web address, a telephone
number or an email address.

## What this version leaves out

- Free text typed by a health center. None is present in these files.
- The sites' telephone numbers, web addresses, Medicare billing and NPI numbers, coordinates and
  the columns that name members of Congress.
- The component rows themselves (names, tracts, subdivisions, FIPS codes). A designation keeps
  the count, the fingerprint, the counties and the states of its components.
- The health center organization's own address columns of the sites file.
- Any history before the first snapshot. The tables built from the files' own dates cover the
  365 days before the snapshot and nothing earlier.
- Which of a designation's facts HRSA changed on an "updated" date. The file does not record it.

## Limits a careful reader should know

- A date is HRSA's date. A designation date or a withdrawn date is when HRSA says it happened;
  the snapshot day is when this tool saw the file. A change shown between two snapshot days may
  have been entered by HRSA earlier than the second day.
- The files can change in ways that are not a decision about an area: HRSA may correct a typing
  error, rename an area or rewrite a county name. These show as `field changed`. The tool says
  what changed and not why.
- A designation that HRSA removes from the file shows as `no longer listed`. The tool does not
  say whether it was withdrawn.
- HRSA's files still hold withdrawn designations with withdrawn dates as early as 1980. Counts of
  `Withdrawn` designations are counts of rows HRSA still publishes.
- A designation's `states` and `counties` describe the components in HRSA's file on that day.
- HRSA reuses some IDs (see above), so a count of distinct IDs can be lower than a count of
  designations.
- A component's geography number can repeat within a designation; the rows are counted as published.
- If HRSA changes a column's name, the program stops and says which column is missing. If it adds
  a column, the column is dropped and named in the output.
