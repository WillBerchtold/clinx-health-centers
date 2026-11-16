# Funding and deadline calendar

This part of the repository collects the federal dates that a health center's grant writer and
finance lead keep an eye on. It lists the funding notices that the Health Resources and Services
Administration (HRSA) has forecast or posted on Grants.gov, and the Federal Register documents
that name health centers. From these it builds one dated calendar: when HRSA expects to post a
notice, when applications are due, when HRSA expects to make awards, when a comment period
closes and when a rule takes effect. Every row carries the agency's own words and a link to the
agency's own page. ClinX adds the dates in one place and plain labels. It writes no summary of
its own and gives no advice.

## Where the values come from

| Source | Address | What it holds |
| --- | --- | --- |
| Grants.gov `search2` | `https://api.grants.gov/v1/api/search2` | One line for every forecast or posted opportunity of agency `HHS-HRSA` (49 on 16 November 2026). Saved as `grants-search-00000.json`. |
| Grants.gov `fetchOpportunity` | `https://api.grants.gov/v1/api/fetchOpportunity` | The full record of each opportunity. Saved as `grants-opportunity-<id>.json`. |
| Federal Register, question 1 | `https://www.federalregister.gov/api/v1/documents.json` | Documents of the last twelve months from HRSA that contain the phrase "health center". Saved as `register-hrsa-health-center-NN.json`. |
| Federal Register, question 2 | the same address | Documents of the last twelve months from any agency that contain the phrase "federally qualified health center". Saved as `register-any-agency-fqhc-NN.json`. |

The exact requests, times, sizes and SHA-256 values are in `sources/manifest.csv`. Both services
are public and need no key. The saved files give no refresh schedule and no statement about
reuse, so this repository states none. The list changes whenever an agency posts or edits a
record, so each snapshot is the state on its own day. The downloader names itself
`ClinX Open Data Reader (+https://clinx.org/methods/)`.

The saved answers stay out of git because each Grants.gov record names an agency contact.

## How to run it

```
uv run healthcenters fetch funding          # downloads the answers to raw/funding/<day>/
uv run healthcenters funding snapshot       # keeps the listed fields, notes what changed
uv run healthcenters funding build          # writes the tables in data/funding/
uv run healthcenters funding check          # fails if a table differs from a rebuild
```

`funding snapshot` takes `--day YYYY-MM-DD` to read a day other than the newest. The tables are
built from `snapshots/funding/latest/` and `reference/funding/` only, never from `raw/`. The same
snapshot always gives the same bytes, and no file holds the time of a run.

## People are not kept

Each Grants.gov record carries an agency contact: a name, a phone number and an email address.
None of the three is read into the snapshot, and the program never copies a field it does not
know. The publisher's id and the list of every earlier revision of a record are not read either.
The rule is to keep only what is on the list below. Everything else is dropped when the file is
read, and `snapshots/funding/latest/snapshot.json` counts each dropped field by name
(`dropped_fields_by_name`: the number of saved records that held the field).

Descriptions and other free text are written by the agency. Before one is kept, the HTML is
turned into plain text, and every email address and phone number inside it is removed and
counted (`removed_from_free_text`). On 16 November 2026 this removed 1 email address and 0 phone
numbers. The one email address was in a Federal Register document's date sentence. The removal is by
pattern, so an address or number written in an unusual way would not be caught.

`funding check` fails if any file of this part holds an email address or a phone number shape.

## In the agency's file and in a snapshot

Paths are below the `data` object of a Grants.gov answer. A posted notice (`docType` is
`synopsis`) keeps its facts under `synopsis`, and its older forecast stays in the record. A
forecast keeps its facts under `forecast`.

| In the agency's file | In a snapshot |
| --- | --- |
| `id`, `opportunityNumber`, `opportunityTitle`, `ost` (status), `docType`, `revision` | `id`, `number`, `title` and `title_as_published`, `status`, `document_kind`, `revision` |
| `agencyDetails.agencyCode`, `agencyDetails.agencyName`, `opportunityCategory.description` | `agency_code`, `agency_name`, `category` |
| `cfdas[].cfdaNumber`, `cfdas[].programTitle` | `listings[].number`, `listings[].program_title` |
| `forecast.postingDate` (or the earlier forecast's, for a posted notice) | date `forecast_posted` |
| `synopsis.postingDate` | date `notice_posted` |
| `forecast.archiveDate`, `synopsis.archiveDate` | date `archive` |
| `lastUpdatedDate` of the block that is read | date `last_changed` |
| `forecast.estSynopsisPostingDate`, `estApplicationResponseDate`, `estAwardDate`, `estProjectStartDate` | dates `est_notice_posting`, `est_application_due`, `est_award`, `est_project_start` (for a posted notice the same four are kept as `earlier_...`) |
| `synopsis.responseDate`, top-level `originalDueDate` | dates `application_due`, `original_application_due` |
| each `...Str` twin of a date (`2027-01-08-00-00-00`) | read only to compare with the text date; a difference is kept as `other_field_date` |
| the search line's `openDate`, `closeDate` | dates `search_open`, `search_close` |
| `estimatedFunding`, `awardCeiling`, `awardFloor`, `numberOfAwards` | the same four, each as `as_published` text and an exact integer when the text is only digits |
| `costSharing` | `cost_sharing` |
| `applicantTypes`, `fundingInstruments`, `fundingActivityCategories` | `applicant_types`, `funding_instruments`, `funding_categories` (id and description) |
| `forecastDesc` or `synopsisDesc`, `applicantEligibilityDesc` | `description`, `eligibility`, each in plain text and as published |
| `estApplicationResponseDateDesc`, `responseDateDesc`, `originalDueDateDesc` | `application_due_note` |
| `modComments`, top-level `modifiedComments` | `change_comment`, `record_change_comment` |
| `fundingDescLinkUrl`, `fundingDescLinkDesc` | `more_information_url`, `more_information_text` |
| `fiscalYear` | `fiscal_year` |
| `opportunityPkgs[].packageId`, `openingDate`, `closingDate` | `packages[]` |
| `synopsisAttachmentFolders[].synopsisAttachments[].fileName` | `attachment_file_names` (names only; the records give no addresses) |
| `agencyContactName`, `agencyContactPhone`, `agencyContactEmail`, `agencyContactEmailDesc`, `agencyPhone`, `agencyContactDesc`, `agencyAddressDesc`, `opportunityPkgs[].contactInfo` | dropped, always |
| `publisherUid`, `opportunityHistoryDetails` (every earlier revision) | dropped, always |
| money shown with commas (`...Formatted`), creation times, version counters, sort and internal flags, the signed token of the answer, attachment sizes and ids | dropped |
| on a posted notice, the older forecast's money, text, applicants and other facts | dropped; only its posting date and four estimated dates are kept |

For a Federal Register document the fields fetched are `document_number`, `title`, `type`,
`action`, `agency_names`, `publication_date`, `comments_close_on`, `effective_on`, `dates`
(kept as `date_text`), `abstract`, `html_url`, `pdf_url`, `docket_ids` and
`regulation_id_numbers`. A field outside that list would be dropped and counted. Each document
also records which of the two questions found it (`found_by`); a document found by both is one
row.

A title or a text with HTML entities such as `&ndash;` is kept twice: `title_as_published` and
`title` (plain text), `description_as_published` and `description`, and so on. In the
`..._as_published` copy of a free text the HTML is left as written, except that email addresses
and phone numbers are removed.

## Dates

The records write a date as `Jan 08, 2027 12:00:00 AM EST` and again as `2027-01-08-00-00-00`.
The snapshot keeps the text as published and stores the calendar day it names. No time zone is
converted. If the two fields of one record name different days, both are kept and the record
lists the difference in `date_conflicts`. On 16 November 2026 no record had one. The Federal
Register dates are already plain days and are kept as they are.

A date HRSA labels as estimated is marked estimated everywhere: in a snapshot its name starts
with `est_` or `earlier_est_`, and in the calendar `estimated` is `true`. This applies to the
posting, application due, award and project start dates of a forecast.

## Output files in `data/funding/`

Rows of `opportunities` are sorted by the Grants.gov id (as a number), `register` by document
number, and `deadlines` by date, then kind, then source, then source id. A cell that holds a
list joins its items with ` | `. Truth values are `true` and `false`. A cell for a value the
record does not give is empty.

### `opportunities.csv` and `opportunities.json`

One row per opportunity. The JSON file holds the same rows with the dates, money and lists as
nested objects.

| Column | Meaning |
| --- | --- |
| `id`, `number` | The Grants.gov id and the agency's opportunity number. |
| `title`, `title_as_published` | The title in plain text and as published. |
| `status` | `forecasted` or `posted`, from the record's own status. |
| `document_kind` | `forecast` or `synopsis` (a posted notice). |
| `category`, `agency_code`, `agency_name` | As published. |
| `grants_gov_url` | `https://www.grants.gov/search-results-detail/<id>`. The records do not give a public address, so this pattern was not read from them. |
| `listing_numbers`, `program_titles` | The assistance listing numbers with their program titles, in the same order. |
| `health_center_program` | `true` when a listing number is in `reference/funding/listings.csv`. It only sorts the list. |
| `names_health_centers`, `matched_terms` | `true` when the title, description or eligibility text holds a phrase from `reference/funding/terms.csv`; the phrases that matched. It only sorts the list. A phrase matches from the start of a word in any case, and the number 330 matches only as a whole number. |
| `<date>_as_published`, `<date>` | For each date name below, the published text and the day it names. |
| `package_ids`, `package_opens`, `package_closes` | The application package ids and their opening and closing days. |
| `date_conflicts` | Places where two fields of the record name different days; empty when none. |
| `application_due_note`, `application_due_note_as_published` | The agency's sentence about the application due date. |
| `fiscal_year` | As published. |
| `estimated_funding`, `award_ceiling`, `award_floor`, `number_of_awards` and their `_as_published` columns | The cell's own text, and the exact integer beside it when the text is only digits. |
| `cost_sharing` | As published. |
| `applicant_types`, `funding_instruments`, `funding_categories` | The descriptions, as published. |
| `eligibility`, `description` | Plain text. The text as published is in the JSON file. |
| `revision` | The revision number of the record. |
| `change_comment`, `record_change_comment` | HRSA's own comment on its last change, from the block and from the record. |
| `more_information_url`, `more_information_text` | A link the agency attached to a forecast, with its text. |
| `attachment_file_names` | File names only. |

Date names, in column order: `forecast_posted`, `notice_posted`, `archive`, `last_changed`,
`est_notice_posting`, `est_application_due`, `est_award`, `est_project_start`,
`application_due`, `original_application_due`, `earlier_est_notice_posting`,
`earlier_est_application_due`, `earlier_est_award`, `earlier_est_project_start`,
`search_open`, `search_close`.

### `register.csv` and `register.json`

One row per Federal Register document: `document_number`, `title`, `title_as_published`,
`type`, `action`, `action_as_published`, `agency_names`, `publication_date`,
`comments_close_on`, `effective_on`, `date_text` (the agency's own sentence about its dates),
`date_text_as_published`, `abstract`, `abstract_as_published`, `html_url`, `pdf_url`,
`docket_ids`, `regulation_id_numbers` and `found_by` (`hrsa-health-center`,
`any-agency-fqhc` or both).

### `deadlines.csv` and `deadlines.json`

The calendar: one row per dated event, columns `date, kind, estimated, title, source,
source_id, url, status, note`.

| `kind` | Where the date comes from |
| --- | --- |
| `notice expected` | `est_notice_posting` of a forecast (always estimated). |
| `application due` | `est_application_due` of a forecast (estimated), or `application_due` of a posted notice (not estimated). |
| `award expected` | `est_award` of a forecast (always estimated). |
| `comments close` | `comments_close_on` of a Federal Register document. |
| `takes effect` | `effective_on` of a Federal Register document. |

`source` is `grants.gov` or `federal register`; `source_id` is the opportunity id or the
document number; `url` is the page on the agency's own site. `status` is the opportunity's
status or the document's type. `note` holds the agency's own sentence where the record has one
(`HRSA labels this date as estimated.` is added to every estimated date). The calendar holds
every event from 60 days before the snapshot's day onward; the day is the snapshot's, never the
clock's. An event the record gives no date for is left out and counted in `index.json`. A
forecast's date can lie before the snapshot's day, because the agency has not yet changed it;
it is shown as the agency's estimate.

### `index.json`

`snapshot_day`; `opportunities` (total, counts by status and by document kind, the two flags,
records with date conflicts); `register_documents` (total, counts by type); `events` (total,
counts by kind, estimated, firm, and dated events left out for being older than the window);
`events_without_a_date` (expected dates the records leave empty, by kind); `next_ten` (the
next ten events from the snapshot's day).

### `listings_seen.csv`

Every assistance listing number and program title seen in the snapshot, how many opportunities
carry it, and whether the number is in `reference/funding/listings.csv`. One number can appear
with two program titles. It is the list to read when adding rows to the reference file.

### `changes.csv`

What changed between two snapshots, appended each time `funding snapshot` replaces the latest
one. Columns: `day` (the new snapshot's day), `change`, `source`, `source_id`, `title`, `field`,
`before`, `after`. `change` is `appeared`, `no longer listed` or `changed`. An opportunity that
is no longer listed may have closed, been archived or been withdrawn; the files do not say
which, so the row says only that it is no longer listed. A `changed` row names the field (a
status, a date name, or a money field) with its published text before and after. Federal
Register documents are recorded only as they appear. The first snapshot writes no rows, and
running the command again on the same download adds none. `funding check` reads only this
file's header, since the file is a history and cannot be rebuilt.

## Reference files

`reference/funding/listings.csv` holds the assistance listing numbers whose program title names
the Health Center Program (93.224 in the first snapshot). `reference/funding/terms.csv` holds
the phrases for `names_health_centers`: health center, federally qualified, FQHC, look-alike
and 330. Rows can be added to either file; `listings_seen.csv` shows the titles in use. The
phrase "health center" also matches a title such as "Teaching Health Center Graduate Medical
Education", so the flag says only that the words appear.

## What this version leaves out

- Opportunities of other agencies. Only HRSA's are listed.
- Notices that closed or were archived before the first download. The list holds forecast and
  posted opportunities only.
- Earlier revisions of a record, and money or text of the forecast that came before a posted
  notice.
- The agency's contacts, always.
- Attachments themselves. Only their file names are kept.
- Federal Register documents older than twelve months, and documents that do not use the two
  phrases.
- Any summary, ranking or judgement of a notice or a document.

## Limits a careful reader should know

- A forecast's dates are estimates and HRSA changes them. `changes.csv` records each move
  between snapshots, and only between snapshots.
- A date is read as written. No time zone is applied, and the time of day is not kept.
- Removing email addresses and phone numbers from free text is by pattern.
- The flags are filters on words. They do not describe who may take part in a program.
- A Grants.gov page address follows a pattern that the saved records do not confirm.
- Federal Register `dates` and `abstract` are the agency's sentences and are kept as written.
