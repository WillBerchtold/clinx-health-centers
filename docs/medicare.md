# Medicare

Two tables of how Medicare pays health centers.

## The per-visit rate

Medicare pays a federally qualified health center one national rate per visit. The rate is
adjusted by a factor for the center's area. CMS states each year's rate in an instruction to its
contractors (a transmittal), or in the yearly physician fee schedule rule before the transmittal
is out.

`reference/medicare/rate.csv` holds each year from 2020. Every rate comes with the sentence from
CMS that states it, the document, its address and its date. The build refuses a row in three
cases: the quote does not contain the rate, a year is missing, or the change from the year
before differs from the update CMS states by more than a tenth of a point. That change is the
only arithmetic in the table.

`reference/medicare/gaf.csv` holds the area factors for Rhode Island and Massachusetts in 2020
and 2027, from CMS's own factor files. `reference/medicare/fee-schedule.csv` holds the physician
fee schedule's conversion factors for 2026 and 2027, quoted from the 2027 rule, so a reader can
see that the two systems move separately.

## The cost reports

Every freestanding health center enrolled in Medicare files a yearly cost report on Form
CMS-224-14. CMS publishes all of them in one ZIP, `FQHC14-ALL-YEARS.zip`, refreshed each
quarter. The ZIP stays in `raw/hcris/`.

**What is kept.** A report is kept if its CMS Certification Number starts with 22
(Massachusetts) or 41 (Rhode Island). From each kept report:

- the report's record number, CMS file year, status, and fiscal year begin and end;
- from Worksheet S-1, the name, street, city and ZIP as filed, and the grant number field;
- the 30 numbers on the list in `src/healthcenters/medicare/measures.py`:
  - costs by subtotal (Worksheet A);
  - Medicare's own payments (Worksheet E);
  - revenue and other income (Worksheet F-1);
  - visits (Worksheet S-3 Part I).

  Every label is the form's own words. `data/medicare/measures.csv` lists each number with its
  worksheet, line and column.

Worksheet S-2 holds the name and title of the person who signed. It is not on the list, so no
person is kept.

**Ties to a health center.** A report is tied to a center in the ClinX records in only two ways.

1. **`exact_grant`.** The grant field holds that center's exact `H80CS#####` number, and the
   center is in the same state.
2. **`hand_checked`.** `reference/medicare/ties.csv` names the report's CCN, with a reason. The
   reasons used so far need two things: the same CCN's other reports carry the center's exact
   grant number, and this report's street and ZIP match the center's HRSA record.

A name alone never ties a report. Reports that fit neither way stay in the table with the tie `not_tied` and no health
center: they count toward no center. School-based sites, the tribal clinic and look-alikes have no H80 grant.

**What a reader should know.**

- **Fiscal years.** A report covers its own fiscal year, often July to June. UDS covers a
  calendar year. The two are never set side by side as the same year.
- **More than one report per center.** A center can file one report per site, or one for
  several sites. Numbers are never added across reports.
- **As filed.** Numbers are as filed. Revenue by payer can jump between years when a center
  changes how it fills in Worksheet F-1. The tables show this and draw no conclusion.

## Medicaid's payment to health centers, by state

`reference/medicaid/fields.csv` holds, for each state read so far, seven fields of the state's
Medicaid payment to health centers: `method`, `base_rate`, `yearly_update`, `scope_change`,
`managed_care`, `billable_visit` and `published_rates`. The build writes them to
`data/medicare/medicaid.csv`.

A field is `confirmed` only with its value, the verbatim quote that states it, the document, page,
state plan number and effective day, the SHA-256 of the saved copy the quote was matched against,
a checker's `agree`, and the days it was last verified and is next due. A field that is
`not_confirmed` holds no value and no source, only a note saying why, so a guess is never shown.
Every state listed has all seven fields. A state not listed has not been read.

On 1 December 2026 Rhode Island and Massachusetts are listed, every field `not_confirmed`: the
pilot's readers wrote values that said more than their quotes, and the states' sites refused a
download. They wait for copies saved by hand
(`planning/medicare-payment/HAND-SAVE-LIST.md` in the ClinX planning folder).

## Commands

```
uv run healthcenters fetch hcris
uv run healthcenters medicare snapshot
uv run healthcenters medicare build
uv run healthcenters medicare check
```
