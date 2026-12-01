"""The written list of what is kept from a Medicare cost report (Form CMS-224-14).

CMS publishes every health center cost report as three tables (HCRIS, ``FQHC14``): ``rpt`` has
one row per report, ``nmrc`` holds the numbers and ``alpha`` the text, each keyed by worksheet,
line and column. Only the cells on these lists are kept. Every label is the form's own words,
from the Provider Reimbursement Manual Part II, chapter 44 (Form CMS-224-14).

Worksheet S-2, which holds the name and title of the person who signed the report, is not on
any list, so no person is ever kept.
"""

from __future__ import annotations

from dataclasses import dataclass

# The first two digits of a CMS Certification Number (CCN) name the state (SSA state code).
STATES = {"22": "MA", "41": "RI"}

# Report status codes, from the HCRIS data dictionary (RPT_STUS_CD).
STATUS = {
    "1": "as submitted",
    "2": "settled without audit",
    "3": "settled with audit",
    "4": "reopened",
    "5": "amended",
}


@dataclass(frozen=True)
class Measure:
    """One number kept from a report, at its worksheet, line and column."""

    code: str
    worksheet: str
    line: str
    column: str
    group: str
    label: str

    @property
    def cell(self) -> tuple[str, str, str]:
        """Return the HCRIS key of the cell: worksheet code, line and column, five digits each."""
        return (self.worksheet, self.line, self.column)

    @property
    def where(self) -> str:
        """Return the cell in the form's words, such as ``Worksheet A, line 100, column 3``."""
        sheet = SHEET_NAMES[self.worksheet]
        line = (
            int(self.line[:3]) if self.line[3:] == "00" else f"{int(self.line[:3])}.{self.line[3:]}"
        )
        return f"Worksheet {sheet}, line {line}, column {int(self.column[:3])}"


SHEET_NAMES = {"A000000": "A", "E000000": "E", "F100000": "F-1", "S300001": "S-3 Part I"}


A, E, F1, S3 = "A000000", "E000000", "F100000", "S300001"

MEASURES = (
    # Costs, Worksheet A, column 3 "Total (col. 1 + col. 2)" unless said.
    Measure("cost_total", A, "10000", "00300", "cost",
            "Total costs (line 100, total of salaries and other)"),
    Measure("cost_total_net", A, "10000", "00700", "cost",
            "Net expenses for allocation, total (line 100, after reclassifications and"
            " adjustments)"),
    Measure("cost_admin_overhead", A, "00800", "00300", "cost",
            "Subtotal - Administrative Overhead"),
    Measure("cost_overhead", A, "01300", "00300", "cost",
            "Subtotal - Total Overhead"),
    Measure("cost_direct_care", A, "03700", "00300", "cost",
            "Subtotal - Direct Patient Care Services"),
    Measure("cost_pass_through", A, "05000", "00300", "cost",
            "Subtotal - Reimbursable Pass through Costs"),
    Measure("cost_other_fqhc", A, "07000", "00300", "cost",
            "Subtotal - Other FQHC Services"),
    Measure("cost_retail_pharmacy", A, "07700", "00300", "cost",
            "Retail Pharmacy"),
    Measure("cost_nonreimbursable", A, "08000", "00300", "cost",
            "Subtotal - Non-Reimbursable Costs"),
    # Medicare's own payments, Worksheet E.
    Measure("medicare_pps", E, "00100", "00100", "medicare",
            "FQHC PPS amount"),
    Measure("medicare_advantage_supplemental", E, "00400", "00100", "medicare",
            "Medicare advantage supplemental payments (for information only)"),
    Measure("medicare_coinsurance", E, "00800", "00100", "medicare",
            "Coinsurance billed to program beneficiaries"),
    Measure("medicare_balance_due", E, "02000", "00100", "medicare",
            "Balance due FQHC/program"),
    # Revenue, Worksheet F-1.
    Measure("revenue_gross_medicare", F1, "00100", "00100", "revenue",
            "Gross patient revenues, Title XVIII Medicare"),
    Measure("revenue_gross_medicaid", F1, "00100", "00200", "revenue",
            "Gross patient revenues, Title XIX Medicaid"),
    Measure("revenue_gross_other", F1, "00100", "00300", "revenue",
            "Gross patient revenues, Other"),
    Measure("revenue_gross_total", F1, "00100", "00400", "revenue",
            "Gross patient revenues, Total"),
    Measure("revenue_net_patient", F1, "00300", "00200", "revenue",
            "Net patient revenues"),
    Measure("expenses_operating_total", F1, "01700", "00200", "revenue",
            "Total operating expenses"),
    Measure("income_sale_of_drugs", F1, "02500", "00100", "revenue",
            "Sale of drugs to other than patients"),
    Measure("income_government_appropriations", F1, "02700", "00100", "revenue",
            "Government Appropriations"),
    Measure("income_covid_phe", F1, "02850", "00100", "revenue",
            "COVID-19 PHE Funding"),
    Measure("income_other_total", F1, "03200", "00200", "revenue",
            "Total Other Income"),
    Measure("net_income", F1, "03300", "00200", "revenue",
            "Net Income or Loss for the period"),
    # Visits, Worksheet S-3 Part I.
    Measure("visits_medical_medicare", S3, "00200", "00200", "visits",
            "Total Medical Visits, Title XVIII"),
    Measure("visits_medical_medicaid", S3, "00200", "00300", "visits",
            "Total Medical Visits, Title XIX"),
    Measure("visits_medical_all", S3, "00200", "00500", "visits",
            "Total Medical Visits, Total All Patients"),
    Measure("visits_mental_health_all", S3, "00400", "00500", "visits",
            "Total Mental Health Visits, Total All Patients"),
    Measure("visits_fqhc_medical_all", S3, "02000", "00500", "visits",
            "Total FQHC Medical Visits, all sites in the report, Total All Patients"),
    Measure("visits_fqhc_all", S3, "02600", "00500", "visits",
            "Total FQHC Visits, all sites in the report, Total All Patients"),
)  # fmt: skip

BY_CELL = {m.cell: m for m in MEASURES}

# Text kept from Worksheet S-1 Part I: what the report says about who filed it. An organization's
# name and street, never a person.
S1 = "S100001"
TEXT = {
    ("00100", "00100"): "name_as_filed",
    ("00200", "00100"): "street_as_filed",
    ("00300", "00100"): "city_as_filed",
    ("00300", "00300"): "zip_as_filed",
    ("01700", "00300"): "grant_field_as_filed",
}
