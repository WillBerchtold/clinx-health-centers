"""The one list of what is downloaded, and from where.

Three groups, one for each part of this repository:

``uds``      HRSA's Uniform Data System workbooks, one a year: what each health center reported.
``areas``    HRSA's daily files of shortage area designations, underserved areas and health
             center sites. HRSA lists each with "Usage limitations: None".
``funding``  Grants.gov's and the Federal Register's own data services (see funding/fetch.py).
``hcris``    CMS's Medicare cost reports of health centers (Form CMS-224-14), all years in one
             ZIP, refreshed by CMS each quarter. CMS's README states no limits on reuse.
"""

from __future__ import annotations

HRSA = "https://data.hrsa.gov/DataDownload"

UDS_YEARS = (2021, 2022, 2023, 2024, 2025)

UDS = {f"H80-{year}.xlsx": f"{HRSA}/StaticDocuments/H80-{year}.xlsx" for year in UDS_YEARS}

AREAS = {
    "BCD_HPSA_FCT_DET_PC.csv": f"{HRSA}/DD_Files/BCD_HPSA_FCT_DET_PC.csv",
    "BCD_HPSA_FCT_DET_DH.csv": f"{HRSA}/DD_Files/BCD_HPSA_FCT_DET_DH.csv",
    "BCD_HPSA_FCT_DET_MH.csv": f"{HRSA}/DD_Files/BCD_HPSA_FCT_DET_MH.csv",
    "MUA_DET.csv": f"{HRSA}/DD_Files/MUA_DET.csv",
    "Health_Center_Service_Delivery_and_LookAlike_Sites.csv": (
        f"{HRSA}/DD_Files/Health_Center_Service_Delivery_and_LookAlike_Sites.csv"
    ),
}

HCRIS_FILE = "FQHC14-ALL-YEARS.zip"
HCRIS = {HCRIS_FILE: f"https://downloads.cms.gov/Files/hcris/{HCRIS_FILE}"}

GROUPS = {"uds": UDS, "areas": AREAS, "hcris": HCRIS}
