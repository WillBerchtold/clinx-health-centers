"""Tell a real change from a change in how HRSA writes the same thing.

HRSA renames its labels from time to time and rewrites facility addresses in another style. In
December 2026 its files called every "Geographic HPSA" an "HPSA Geographic", every "Service
Delivery Site" a "Service Site", and a "Mobile Van" a "Mobile", under the same codes; the site
file moved to a new list of location settings; and many addresses gained or lost "STE", a ZIP+4
suffix or capital letters. None of that is a change in a designation or a site.

``same`` says whether two published values mean the same thing. The comparison in
``changes.py`` reports a value only when ``same`` is false. The snapshot itself always keeps
HRSA's values exactly as published, so a page shows HRSA's current wording.

Every rename here is written out by hand, from HRSA's own code columns where they exist: a new
label is added to this list only after checking that the code behind it did not change.
"""

from __future__ import annotations

import re

# Old label -> the labels HRSA uses for it now. A value may also stay as it was.
RENAMED: dict[str, dict[str, frozenset[str]]] = {
    "designation_type": {
        # Same HPSA Type Code ("Hpsa Geo", "Hpsa Geo HN") before and after.
        "Geographic HPSA": frozenset({"HPSA Geographic"}),
        "High Needs Geographic HPSA": frozenset({"HPSA Geographic High Needs"}),
        # One old label covered four codes; two of them now have labels of their own
        # ("IHS" and "AK NA"), the other two keep the old label.
        "Indian Health Service, Tribal Health, and Urban Indian Health Organizations": frozenset(
            {"Indian Health Service Facility", "Alaskan Native Tribal Population"}
        ),
    },
    "site_role": {
        # HRSA's file now lists service sites only, all under one label.
        "Service Delivery Site": frozenset({"Service Site"}),
        "Administrative/Service Delivery Site": frozenset({"Service Site"}),
    },
    "location_setting": {
        # A new list of settings with new codes. A site HRSA did not place on the new list
        # is published as "Unknown"; that is HRSA's re-coding, not a change at the site.
        "All Other Clinic Types": frozenset({"Freestanding", "Unknown"}),
        "School": frozenset({"Co-located with School", "Unknown"}),
        "Hospital": frozenset({"Co-located with Hospital", "Unknown"}),
        "Nursing Home": frozenset({"Co-located with another organization", "Unknown"}),
        "Correctional Facility": frozenset({"Co-located with another organization", "Unknown"}),
        "Domestic Violence": frozenset({"Co-located with a Domestic Violence Shelter", "Unknown"}),
        "Transitional Care in Carceral Setting": frozenset(
            {"Co-located with another organization", "Unknown"}
        ),
    },
    "location_type": {
        "Mobile Van": frozenset({"Mobile"}),
    },
}

# Site roles HRSA's site file no longer carries at all. A site of such a role that is missing
# from a file holding no site of that role left the file, not the program; the comparison says so
# with a kind of its own. HRSA's file of 17 December 2026 no longer lists administrative-only
# sites; its file of 16 November 2026 did.
RETIRED_SITE_ROLES = frozenset({"Administrative"})

# A county value that says only that no county was given.
NO_COUNTY = "Not Determined"

ADDRESS_FIELDS = frozenset({"address"})
CITY_FIELDS = frozenset({"city"})
POSTAL_FIELDS = frozenset({"postal_code"})
COUNTY_LIST_FIELDS = frozenset({"counties"})

# Street words written in more than one way; each is turned into the short form.
_WORDS = {
    "SUITE": "STE",
    "AVENUE": "AVE",
    "AV": "AVE",
    "STREET": "ST",
    "ROAD": "RD",
    "DRIVE": "DR",
    "BOULEVARD": "BLVD",
    "HIGHWAY": "HWY",
    "LANE": "LN",
    "COURT": "CT",
    "PLACE": "PL",
    "PARKWAY": "PKWY",
    "CIRCLE": "CIR",
    "BUILDING": "BLDG",
    "ROOM": "RM",
    "FLOOR": "FL",
    "APARTMENT": "APT",
    "JUNIOR": "JR",
    "NORTHEAST": "NE",
    "NORTHWEST": "NW",
    "SOUTHEAST": "SE",
    "SOUTHWEST": "SW",
    "NORTH": "N",
    "SOUTH": "S",
    "EAST": "E",
    "WEST": "W",
    "SAINT": "ST",
    "MOUNT": "MT",
    "FIRST": "1ST",
    "SECOND": "2ND",
    "THIRD": "3RD",
    "FOURTH": "4TH",
    "FIFTH": "5TH",
    "SIXTH": "6TH",
    "SEVENTH": "7TH",
    "EIGHTH": "8TH",
    "NINTH": "9TH",
    "TENTH": "10TH",
}


def street(text: str) -> str:
    """Return a street address in one fixed style: capitals, short words, no punctuation."""
    words = re.sub(r"[^A-Z0-9]+", " ", text.upper().replace("#", " STE ")).split()
    return "".join(_WORDS.get(w, w) for w in words)


# Words that start the unit part of a street address (a suite, room, floor or building).
_UNIT_WORDS = frozenset({"STE", "APT", "UNIT", "RM", "FL", "BLDG", "SPC", "DEPT"})


def building(text: str) -> str:
    """Return a street address in the style of ``street``, without its unit (suite, room, floor)."""
    plain = re.sub(r"[^A-Z0-9]+", " ", text.upper().replace("#", " STE "))
    words = [_WORDS.get(w, w) for w in plain.split()]
    for at, word in enumerate(words):
        if at > 0 and word in _UNIT_WORDS:
            words = words[:at]
            break
    return "".join(words)


def same_building(before: dict[str, str], after: dict[str, str]) -> bool:
    """Return True if two site addresses differ only in a unit part or in style.

    That is: the same street address without its unit, city, state and five-digit ZIP Code. A blank
    street address is never the same.
    """
    return (
        building(before["address"]) != ""
        and building(before["address"]) == building(after["address"])
        and street(before["city"]) == street(after["city"])
        and before["state"] == after["state"]
        and zip5(before["postal_code"]) == zip5(after["postal_code"])
    )


def zip5(text: str) -> str:
    """Return the five-digit ZIP Code of a postal code (a ZIP+4 suffix is dropped)."""
    return text.strip()[:5]


def _counties(text: str) -> list[str]:
    return [c for c in text.split(";") if c and c != NO_COUNTY]


def same(field: str, before: str, after: str) -> bool:
    """Return True if ``before`` and ``after`` of ``field`` mean the same thing."""
    if before == after:
        return True
    if after in RENAMED.get(field, {}).get(before, frozenset()):
        return True
    if field in ADDRESS_FIELDS or field in CITY_FIELDS:
        return street(before) == street(after)
    if field in POSTAL_FIELDS:
        return zip5(before) == zip5(after)
    if field in COUNTY_LIST_FIELDS:
        return _counties(before) == _counties(after)
    return False
