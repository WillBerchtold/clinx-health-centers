"""The written lists of what is kept from each of HRSA's area and site files.

This file is the one place that says which columns of a download are copied into a snapshot.
The rule is "keep only what is on the list": a column that is not named here is dropped when
the file is read, and only its name and the number of rows that had a value in it are counted.
Nothing is removed because it "looks personal"; a new column in HRSA's file is thrown away
until a person adds it here. ``docs/areas.md`` mirrors these lists.

The three columns of the sites file that name members of Congress, the telephone numbers and
the web addresses are on the dropped list below by name, so a change in HRSA's file cannot
carry them through.
"""

from __future__ import annotations

from dataclasses import dataclass

# Snapshot file names and the prefix each part of the work uses for them.
HPSA_FILE = "hpsa.csv"
MUA_FILE = "mua.csv"
SITES_FILE = "sites.csv"
SNAPSHOT_JSON = "snapshot.json"

# HRSA's downloads, by the name the program uses for each.
HPSA_SOURCES = {
    "PC": "BCD_HPSA_FCT_DET_PC.csv",
    "DH": "BCD_HPSA_FCT_DET_DH.csv",
    "MH": "BCD_HPSA_FCT_DET_MH.csv",
}
MUA_SOURCE = "MUA_DET.csv"
SITES_SOURCE = "Health_Center_Service_Delivery_and_LookAlike_Sites.csv"

STATUS_DESIGNATED = "Designated"
STATUS_PROPOSED = "Proposed For Withdrawal"
STATUS_WITHDRAWN = "Withdrawn"
DESIGNATION_STATUSES = (STATUS_DESIGNATED, STATUS_PROPOSED, STATUS_WITHDRAWN)
SITE_ACTIVE = "Active"
# The code HRSA writes where a row names no state.
NO_STATE = "XX"

UNNAMED_COLUMN = "(unnamed trailing column)"


@dataclass(frozen=True)
class Spec:
    """What is kept from one kind of file and how its rows group into one snapshot row.

    ``id_column`` names a designation or a site. ``designation`` lists (column in HRSA's file,
    column in the snapshot) for every value that must be the same on every row of a designation.
    ``optional`` names columns that only some files have. The ``component_*`` entries name the
    columns that belong to one component (a county, a county subdivision or a census tract);
    they are summarised, never copied row by row.
    """

    id_column: str
    designation: tuple[tuple[str, str], ...]
    optional: frozenset[str]
    component_id: str
    component_county: str
    component_state: str
    component_rural: str
    component_type: str
    dropped: dict[str, str]


# Reasons used on the dropped lists.
CODE_VARIANT = "a code or a repeated form of a kept column"
COMPONENT_ROW = "belongs to one component; the components are counted and fingerprinted instead"
COORDINATES = "a coordinate"
WAREHOUSE = "the warehouse's own record date"
NOT_NEEDED = "not needed to identify a designation or to see it change"
BILLING = "a billing or provider number"
PHONE = "a telephone number"
WEB = "a web address"
CONGRESS = "names a member of Congress"
CONSTANT = "has the same value on every row"

HPSA = Spec(
    id_column="HPSA ID",
    designation=(
        ("HPSA Name", "name"),
        ("Designation Type", "designation_type"),
        ("HPSA Discipline Class", "discipline_class"),
        ("HPSA Score", "hpsa_score"),
        ("PC MCTA Score", "pc_mcta_score"),
        ("Primary State Abbreviation", "primary_state"),
        ("HPSA Status", "status"),
        ("HPSA Designation Date", "designation_date_as_published"),
        ("HPSA Designation Last Update Date", "last_update_date_as_published"),
        ("Withdrawn Date", "withdrawn_date_as_published"),
        ("Metropolitan Indicator", "metropolitan_indicator"),
        ("HPSA Degree of Shortage", "degree_of_shortage"),
        ("HPSA FTE", "fte"),
        ("HPSA Shortage", "shortage"),
        ("HPSA Designation Population", "designation_population"),
        ("HPSA Estimated Served Population", "estimated_served_population"),
        ("HPSA Estimated Underserved Population", "estimated_underserved_population"),
        ("HPSA Resident Civilian Population", "resident_civilian_population"),
        ("% of Population Below 100% Poverty", "percent_below_100_poverty"),
        ("HPSA Formal Ratio", "formal_ratio"),
        ("HPSA Provider Ratio Goal", "provider_ratio_goal"),
        ("HPSA Population Type", "population_type"),
        ("Provider Type", "provider_type"),
        ("Break in Designation", "break_in_designation"),
        ("BHCMIS Organization Identification Number", "bhcmis_organization_id"),
        ("HPSA Address", "address"),
        ("HPSA City", "city"),
        ("HPSA Postal Code", "postal_code"),
    ),
    optional=frozenset({"PC MCTA Score"}),
    component_id="HPSA Geography Identification Number",
    component_county="Common County Name",
    component_state="State Abbreviation",
    component_rural="Rural Status",
    component_type="HPSA Component Type Description",
    dropped={
        "Longitude": COORDINATES,
        "Latitude": COORDINATES,
        "Common Postal Code": CODE_VARIANT,
        "Common Region Name": CODE_VARIANT,
        "Common State Abbreviation": CODE_VARIANT,
        "Common State County FIPS Code": CODE_VARIANT,
        "Common State FIPS Code": CODE_VARIANT,
        "Common State Name": CODE_VARIANT,
        "County Equivalent Name": CODE_VARIANT,
        "County or County Equivalent Federal Information Processing Standard Code": CODE_VARIANT,
        "Discipline Class Number": CODE_VARIANT,
        "HPSA Component Name": COMPONENT_ROW,
        "HPSA Component Source Identification Number": CODE_VARIANT,
        "HPSA Component State Abbreviation": CODE_VARIANT,
        "HPSA Component Type Code": CODE_VARIANT,
        "HPSA Designation Population Type Description": CODE_VARIANT,
        "HPSA Metropolitan Indicator Code": CODE_VARIANT,
        "HPSA Population Type Code": CODE_VARIANT,
        "HPSA Status Code": CODE_VARIANT,
        "HPSA Type Code": CODE_VARIANT,
        "HPSA Withdrawn Date String": CODE_VARIANT,
        "Primary State FIPS Code": CODE_VARIANT,
        "Primary State Name": CODE_VARIANT,
        "Rural Status Code": CODE_VARIANT,
        "State and County Federal Information Processing Standard Code": CODE_VARIANT,
        "State FIPS Code": CODE_VARIANT,
        "State Name": CODE_VARIANT,
        "U.S. - Mexico Border 100 Kilometer Indicator": NOT_NEEDED,
        "U.S. - Mexico Border County Indicator": NOT_NEEDED,
        "Data Warehouse Record Create Date": WAREHOUSE,
        "Data Warehouse Record Create Date Text": WAREHOUSE,
        UNNAMED_COLUMN: "an empty column at the end of the header",
    },
)

MUA = Spec(
    id_column="MUA/P ID",
    designation=(
        ("MUA/P Service Area Name", "name"),
        ("Designation Type", "designation_type"),
        ("Population Type", "population_type"),
        ("Primary State Abbreviation", "primary_state"),
        ("MUA/P Status Description", "status"),
        ("MUA/P Designation Date String", "designation_date_as_published"),
        ("MUA/P Update Date String", "last_update_date_as_published"),
        (
            "Medically Underserved Area/Population (MUA/P) Withdrawal Date in Text Format",
            "withdrawn_date_as_published",
        ),
        ("Break in Designation", "break_in_designation"),
        ("IMU Score", "imu_score"),
        (
            "Percent of Population with Incomes at or Below 100 Percent of the U.S. Federal "
            "Poverty Level",
            "percent_below_100_poverty",
        ),
        (
            "Percent of Population with Incomes at or Below 100 Percent of the U.S. Federal "
            "Poverty Level Index of Medical Underservice Score",
            "percent_below_100_poverty_score",
        ),
        ("Percentage of Population Age 65 and Over", "percent_age_65_and_over"),
        ("Percentage of Population Age 65 and Over IMU Score", "percent_age_65_and_over_score"),
        ("Infant Mortality Rate", "infant_mortality_rate"),
        ("Infant Mortality Rate IMU Score", "infant_mortality_rate_score"),
        (
            "Designation Population in a Medically Underserved Area/Population (MUA/P)",
            "designation_population",
        ),
        (
            "Medically Underserved Area/Population (MUA/P) Total Resident Civilian Population",
            "resident_civilian_population",
        ),
        ("Providers per 1000 Population", "providers_per_1000"),
        ("Ratio of Providers per 1000 Population", "ratio_of_providers_per_1000"),
        ("Ratio of Providers per 1000 Population IMU Score", "ratio_of_providers_score"),
    ),
    optional=frozenset(),
    component_id="MUA/P Area Code",
    component_county="Common County Name",
    component_state="State Abbreviation",
    component_rural="Rural Status Description",
    component_type=(
        "Medically Underserved Area/Population (MUA/P) Component Geographic Type Description"
    ),
    dropped={
        "Designation Type Code": CODE_VARIANT,
        "MUA/P Status Code": CODE_VARIANT,
        "Designation Date": CODE_VARIANT,
        "MUA/P Update Date": CODE_VARIANT,
        "Medically Underserved Area/Population (MUA/P) Withdrawal Date": CODE_VARIANT,
        "MUA/P Population Type Code": CODE_VARIANT,
        "Medically Underserved Area/Population (MUA/P) Metropolitan Indicator": CONSTANT,
        "Medically Underserved Area/Population (MUA/P) Metropolitan Description": CONSTANT,
        "Medically Underserved Area/Population (MUA/P) Component Geographic Name": COMPONENT_ROW,
        "Medically Underserved Area/Population (MUA/P) Component Geographic Type Code": (
            CODE_VARIANT
        ),
        "HHS Region Code": CODE_VARIANT,
        "HHS Region Name": CODE_VARIANT,
        "State FIPS Code": CODE_VARIANT,
        "State Name": CODE_VARIANT,
        "State and County Federal Information Processing Standard Code": CODE_VARIANT,
        "County or County Equivalent Federal Information Processing Standard Code": CODE_VARIANT,
        "Complete County Name": CODE_VARIANT,
        "County Equivalent Name": CODE_VARIANT,
        "County Description": CODE_VARIANT,
        "County Subdivision Name": COMPONENT_ROW,
        "County Subdivision FIPS Code": COMPONENT_ROW,
        "Census Tract": COMPONENT_ROW,
        "Rural Status Code": CODE_VARIANT,
        "U.S. - Mexico Border 100 Kilometer Indicator": NOT_NEEDED,
        "U.S. - Mexico Border County Indicator": NOT_NEEDED,
        "Primary HHS Region Code": CODE_VARIANT,
        "Primary HHS Region Name": CODE_VARIANT,
        "Primary State FIPS Code": CODE_VARIANT,
        "Primary State Name": CODE_VARIANT,
        "Common Region Code": CODE_VARIANT,
        "Common Region Name": CODE_VARIANT,
        "Common State Name": CODE_VARIANT,
        "Common State Abbreviation": CODE_VARIANT,
        "Common State FIPS Code": CODE_VARIANT,
        "Common State County FIPS Code": CODE_VARIANT,
        "Data Warehouse Record Create Date": WAREHOUSE,
        UNNAMED_COLUMN: "an empty column at the end of the header",
    },
)

# The sites file has one row per site and no components.
SITE_KEY = "BPHC Assigned Number"
SITE_FIELDS: tuple[tuple[str, str], ...] = (
    ("Health Center Number", "health_center_number"),
    ("BHCMIS Organization Identification Number", "bhcmis_organization_id"),
    ("Health Center Name", "health_center_name"),
    ("Health Center Type", "health_center_type"),
    ("Grantee Organization Type Description", "grantee_organization_type"),
    ("Site Name", "site_name"),
    ("Health Center Type Description", "site_role"),
    ("Site Status Description", "site_status"),
    ("Health Center Service Delivery Site Location Setting Description", "location_setting"),
    ("Health Center Location Type Description", "location_type"),
    ("Health Center Operator Description", "operator"),
    ("Health Center Operational Schedule Description", "operating_schedule"),
    ("Health Center Operating Calendar", "operating_calendar"),
    ("Operating Hours per Week", "hours_per_week"),
    ("Site Added to Scope this Date", "added_to_scope_as_published"),
    ("Site Address", "address"),
    ("Site City", "city"),
    ("Site State Abbreviation", "state"),
    ("Site Postal Code", "postal_code"),
    ("Complete County Name", "county"),
)
SITE_DROPPED: dict[str, str] = {
    "Site Telephone Number": PHONE,
    "Site Web Address": WEB,
    "FQHC Site Medicare Billing Number": BILLING,
    "FQHC Site NPI Number": BILLING,
    "Health Center Location Setting Identification Number": CODE_VARIANT,
    "Health Center Status Identification Number": CODE_VARIANT,
    "Health Center Location Identification Number": CODE_VARIANT,
    "Health Center Type Identification Number": CODE_VARIANT,
    "Health Center Operator Identification Number": CODE_VARIANT,
    "Health Center Operating Schedule Identification Number": CODE_VARIANT,
    "Health Center Operating Calendar Surrogate Key": CODE_VARIANT,
    "Health Center Organization Street Address": NOT_NEEDED,
    "Health Center Organization City": NOT_NEEDED,
    "Health Center Organization State": NOT_NEEDED,
    "Health Center Organization ZIP Code": NOT_NEEDED,
    "Geocoding Artifact Address Primary X Coordinate": COORDINATES,
    "Geocoding Artifact Address Primary Y Coordinate": COORDINATES,
    "U.S. - Mexico Border 100 Kilometer Indicator": NOT_NEEDED,
    "U.S. - Mexico Border County Indicator": NOT_NEEDED,
    "State and County Federal Information Processing Standard Code": CODE_VARIANT,
    "County Equivalent Name": CODE_VARIANT,
    "County Description": CODE_VARIANT,
    "HHS Region Code": CODE_VARIANT,
    "HHS Region Name": CODE_VARIANT,
    "State FIPS Code": CODE_VARIANT,
    "State Name": CODE_VARIANT,
    "State FIPS and Congressional District Number Code": CONGRESS,
    "Congressional District Number": CONGRESS,
    "Congressional District Name": CONGRESS,
    "Congressional District Code": CONGRESS,
    "U.S. Congressional Representative Name": CONGRESS,
    "Name of U.S. Senator Number One": CONGRESS,
    "Name of U.S. Senator Number Two": CONGRESS,
    "Data Warehouse Record Create Date": WAREHOUSE,
    UNNAMED_COLUMN: "an empty column at the end of the header",
}

# Snapshot columns that carry a date as published, and the ISO column that goes beside each.
DATE_SUFFIX = "_as_published"
ISO_SUFFIX = "_iso"

# The three designation dates, by their snapshot column stem.
DESIGNATION_DATE = "designation_date"
LAST_UPDATE_DATE = "last_update_date"
WITHDRAWN_DATE = "withdrawn_date"
ADDED_DATE = "added_to_scope"

# Columns that summarise the components of a designation.
SUMMARY_COLUMNS = (
    "component_count",
    "component_fingerprint",
    "component_types",
    "rural_status_components",
    "states",
    "counties",
)


def snapshot_columns(spec: Spec, *, with_discipline: bool) -> list[str]:
    """Return the columns of ``hpsa.csv`` or ``mua.csv`` in order."""
    head = ["key", "id"] + (["discipline"] if with_discipline else [])
    body: list[str] = []
    for _, name in spec.designation:
        body.append(name)
        if name.endswith(DATE_SUFFIX):
            body.append(name.removesuffix(DATE_SUFFIX) + ISO_SUFFIX)
    return head + body + list(SUMMARY_COLUMNS)


def site_columns() -> list[str]:
    """Return the columns of ``sites.csv`` in order."""
    body: list[str] = []
    for _, name in SITE_FIELDS:
        body.append(name)
        if name.endswith(DATE_SUFFIX):
            body.append(name.removesuffix(DATE_SUFFIX) + ISO_SUFFIX)
    return ["key", *body]


def all_source_columns(spec: Spec) -> set[str]:
    """Return every column of HRSA's file that the program knows, kept or dropped."""
    kept = {spec.id_column, *(src for src, _ in spec.designation)}
    kept |= {spec.component_id, spec.component_county, spec.component_state}
    kept |= {spec.component_rural, spec.component_type}
    return kept | set(spec.dropped)
