"""The written lists that decide what the records part keeps, and how it reads a cell.

This file is the one list of fields the part keeps from HRSA's workbook. Everything not named
here is dropped when the workbook is read, and a column this program does not know is dropped and
counted by name, never copied. The same lists are set out in ``docs/records.md``.
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

# HRSA's three marks, as the cover sheet words them, and the name each gets in the data.
MARKS = {"-": "no_entry", "--": "withheld_small", "---": "withheld_confidential"}
WITHHELD_BY_CLINX = "withheld_by_clinx"
SMALL_COUNT_LOW = 1
SMALL_COUNT_HIGH = 15
MAX_EXPONENT = 30

# The sheets that hold one row per health center, keyed by BHCMISID and GrantNumber.
TABLE_SHEETS = (
    "Table3A",
    "Table3B",
    "Table4",
    "Table5",
    "Table6A",
    "Table6B",
    "Table7_1",
    "Table7_2",
    "Table8A",
    "Table9D",
    "Table9E",
    "HITInformation",
    "OtherDataElements",
    "Workforce",
)
INFO_SHEET = "HealthCenterInfo"
SITE_SHEET = "HealthCenterSiteInfo"
ZIP_SHEET = "HealthCenterZipCodes"
COVER_SHEET = "Coversheet"
DICTIONARY_SHEET = "UIIDInfo"

# Kept from HealthCenterInfo. The funding flags were renamed in 2025; each year keeps the
# names it publishes and nothing is merged.
INFO_KEEP = (
    "BHCMISID",
    "GrantNumber",
    "ReportingYear",
    "HealthCenterName",
    "HealthCenterStreetAddress",
    "HealthCenterOtherAddress",
    "HealthCenterCity",
    "HealthCenterState",
    "HealthCenterZIPCode",
    "FundingCHC",
    "FundingMHC",
    "FundingHO",
    "FundingPH",
    "FundingMSAW",
    "FundingHP",
    "FundingRPH",
    "UrbanRuralFlag",
)
SITE_KEEP = (
    "BHCMISID",
    "GrantNumber",
    "SiteName",
    "SiteType",
    "SiteStatus",
    "LocationType",
    "LocationSetting",
    "OperationalSchedule",
    "CalendarSchedule",
    "TotalWeeklyHoursOfOperation",
    "ServiceAreaPopulation",
    "SiteOperatedBy",
    "SiteStreetAddress",
    "SiteCity",
    "SiteState",
    "SiteZIPCode",
    "DataAsof",
)
ZIP_KEEP = (
    "BHCMISID",
    "GrantNumber",
    "ReportingYear",
    "ZipCode",
    "ZipCodeType",
    "None_UninsuredPatients",
    "Medicaid_CHIP_OtherPublicPatients",
    "MedicarePatients",
    "PrivatePatients",
    "TotalNumberofPatients",
)
ZIP_COUNT_COLUMNS = ZIP_KEEP[5:]

# Columns named in HRSA's files that are dropped on sight, and why.
PERSON_COLUMNS = (
    "ProjectDirector",
    "ProjectDirectorPhone",
    "ProjectDirectorPhoneExt",
    "ProjectDirectorFax",
    "ProjectDirectorEmail",
)
PERSON_WORDS = ("director", "phone", "fax", "email", "contact")
DROPPED_COLUMN_REASONS = {
    **dict.fromkeys(PERSON_COLUMNS, "names a person"),
    "HealthCenterName": "repeats the name in HealthCenterInfo",
    "MailingStreetAddress": "mailing address, not where care is given",
    "MailingCity": "mailing address, not where care is given",
    "MailingState": "mailing address, not where care is given",
    "MailingZIPCode": "mailing address, not where care is given",
    "MedicaidNumber": "an identifier for billing, not a fact about the site",
    "MedicaidPharmNumber": "an identifier for billing, not a fact about the site",
}

# The dictionary's column names changed in 2021; both spellings mean the same column.
DICTIONARY_ALIASES = {"Row#": "RowNumber", "Column#": "ColumnNumber"}
DICTIONARY_COLUMNS = (
    "UIID",
    "TableName",
    "RowNumber",
    "RowTitle",
    "ColumnNumber",
    "ColumnTitle",
)

# Sheets not in this version, and the reason for each.
DROPPED_SHEET_REASONS = {
    "Edits": "validation messages with free-text comments",
    "Table6BClinicalmeasures": "ready-made measure sheet, built from Table 6B",
    "Table7Clinicalmeasures": "ready-made measure sheet, built from Table 7",
}
VARIANT_SUFFIXES = ("HP", "RPH", "MSAW", "HO", "PH", "MHC")
TABLE_VARIANT = re.compile(r"^Table\d[AB]?(HP|RPH|MSAW|HO|PH|MHC)$")

NUMBER = re.compile(r"-?\d+(\.\d+)?([eE][+-]?\d+)?")


def parse_number(text: str) -> Decimal | None:
    """Return the exact value of a cell that is a plain number, or None.

    Accepted: an optional minus sign, digits, an optional decimal part and an optional exponent
    (``1e+05``). Nothing else is a number: no thousands commas, spaces or currency signs.
    """
    if NUMBER.fullmatch(text) is None:
        return None
    try:
        value = Decimal(text)
    except InvalidOperation:  # pragma: no cover - the pattern already rules this out
        return None
    exponent = value.as_tuple().exponent
    if isinstance(exponent, int) and abs(exponent) > MAX_EXPONENT:
        return None
    return value


def exact_text(value: Decimal) -> str:
    """Write a decimal in plain notation without changing it (``1E+5`` becomes ``100000``)."""
    return format(value, "f")


def is_small_count(value: Decimal) -> bool:
    """Whether a number is a whole number from 1 to 15."""
    return value == value.to_integral_value() and SMALL_COUNT_LOW <= value <= SMALL_COUNT_HIGH


def mark_of(text: str) -> str:
    """Return the name of HRSA's mark if the cell is exactly a mark, else an empty string."""
    return MARKS.get(text, "")


def is_person_column(name: str) -> bool:
    """Whether a column name looks like it holds a person's name or contact detail."""
    lowered = name.casefold()
    return name in PERSON_COLUMNS or any(word in lowered for word in PERSON_WORDS)
