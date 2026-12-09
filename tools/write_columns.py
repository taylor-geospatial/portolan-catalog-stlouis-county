#!/usr/bin/env python3
"""Write table:columns descriptions into every collection.json.

portolan derives column names and types from the GeoParquet, but a name and a
type tell a reader nothing. This fills in the descriptions, which is where
researched meaning belongs (PORTO-FMT-046).

Every sentence here is one of three things, and nothing else:

  attested  - the source states it, or it is a documented Esri system field
  derived   - measured against the published parquet in this catalog
  undocumented - the county publishes no code list, and this says so rather
              than guessing. An invented meaning for an opaque code is worse
              than no meaning, because a reader cannot tell it is invented.

`portolan add` merges with the SMART strategy, which preserves descriptions
and refreshes types, so re-running add after this does not undo it.
"""
import json
import pathlib
import sys

# Columns that appear in several collections.
COMMON = {
    "geometry": "Feature geometry, WKB, EPSG:4326.",
    "geometry_bbox": (
        "Per-row bounding box struct (xmin, ymin, xmax, ymax) used as the "
        "GeoParquet covering column, so a reader can skip row groups that "
        "fall outside a query window. Derived at conversion time, not from "
        "the source."
    ),
    "OBJECTID": (
        "Esri system row identifier. Unique within the layer but not stable "
        "across refreshes of the source, so do not use it as a join key "
        "between this mirror and a later copy."
    ),
    "OBJECTID_1": (
        "A second Esri row identifier, left over from an earlier edit of the "
        "source layer. Redundant with OBJECTID."
    ),
    "FID": "Esri system row identifier, equivalent to OBJECTID.",
    "GlobalID": (
        "Esri globally unique row identifier (GUID). Unlike OBJECTID this is "
        "intended to be stable across edits, so it is the better key when "
        "comparing this mirror against a future refresh."
    ),
    "created_date": "Esri system timestamp: when the row was first created.",
    "last_edited_date": (
        "Esri system timestamp: when the row was last edited. The most "
        "reliable indication of how current an individual feature is, since "
        "the county publishes no per-layer currency statement."
    ),
    "MUNICIPALITY": (
        "Name of the municipality the feature falls in. Unincorporated "
        "county is represented differently per layer; check each "
        "collection's own notes before assuming a blank means unknown."
    ),
    "MUNI": "Short municipality name or abbreviation used by the county.",
    "MUNICODE": (
        "County municipality code, zero-padded to three characters. Derived: "
        "`000` marks unincorporated county and is the most common value."
    ),
    "SQ_MILES": (
        "Area in square miles as published by the county. Computed upstream "
        "in the native State Plane CRS, so it is more trustworthy than an "
        "area recomputed from the reprojected WGS84 geometry in this file."
    ),
}

COLUMNS = {
    "county-boundary": {
        "SQ_MI": "County area in square miles, as published by the county.",
    },
    "municipal-boundaries": {},
    "zoning": {
        "ZONING": (
            "Zoning district code for unincorporated St. Louis County. "
            "Derived: 49 distinct codes across 2,605 polygons, with five "
            "polygons carrying no code at all. Codes beginning `FP` are "
            "flood plain districts. The district names are documented in "
            "this collection's README and AGENTS.md, sourced from the "
            "county's zoning ordinance (SLCRO 1003.030). Two codes in the "
            "data, `FPMI` and `C-2`, do not appear in that ordinance table."
        ),
    },
    "zip-codes": {
        "ZIPCODE": "Five-digit USPS ZIP Code.",
        "ZIPTEXT": "ZIP Code as text, equivalent to ZIPCODE.",
        "EDIT_YEAR": (
            "Year the county last edited the polygon. Undocumented: the "
            "county does not say what prompts an edit."
        ),
        "Populated": (
            "Flag for whether the ZIP Code has population. Derived: this "
            "column is almost entirely empty - null on 49 of 51 rows, with "
            "`No` on the remaining 2 - so it cannot be used to filter "
            "populated areas. No style uses it."
        ),
    },
    "council-districts": {
        "DISTRICT": "County Council district number, 1 through 7.",
        "LONGNAME": "Full district label, for example 'District 1'.",
        "SHORTNAME": "Abbreviated district label.",
        "COLOR": (
            "Undocumented: a signed 32-bit integer holding a packed colour "
            "value from the county's own cartography, unique per row and "
            "meaningless as an attribute. It is not a district attribute "
            "and no style uses it."
        ),
    },
    "tax-code-boundaries": {
        "VEP_ID": (
            "County tax code identifier. Undocumented: the county publishes "
            "no lookup table for these values, so the number cannot be "
            "resolved to a named taxing arrangement here. Derived: values "
            "run in the 1000s and are mostly unique per polygon."
        ),
        "LABELTXT": "Map label the county uses for the tax code polygon.",
        "MUNICIP": "Municipality name associated with the tax code area.",
    },
    "flood-hazard": {
        "FLD_ZONE": (
            "FEMA flood zone designation as published in the National Flood "
            "Hazard Layer. Derived distribution: `AE` 1,968, `AH` 140, `A` "
            "40, `AO` 2, and 1,970 rows labelled "
            "'0.2 PCT ANNUAL CHANCE FLOOD HAZARD'. Zone meanings come from "
            "FEMA's own NFIP definitions, cited in the README, not from the "
            "county."
        ),
        "FLOODWAY": (
            "Marks the regulatory floodway. Derived: 59 of 4,120 rows carry "
            "`FLOODWAY` and the rest are blank, not null. The 59 floodway "
            "polygons are byte-identical duplicates of 59 Special Flood "
            "Hazard Area polygons; see this collection's notes."
        ),
        "SOURCE_SUBLAYER": (
            "Added during assembly, not present upstream: which of the "
            "county's flood sublayers the row came from, since three "
            "sublayers were merged into this one collection. Derived: "
            "'Special Flood Hazard Area (1% annual chance)' 2,150 rows and "
            "'Other Flood Areas (0.2% annual chance)' 1,970 rows."
        ),
        "ZONE_CLASS": (
            "Added during assembly, not present upstream: a six-class "
            "grouping of FLD_ZONE and FLOODWAY suitable for a legend, since "
            "neither source column alone separates the floodway from the "
            "1% and 0.2% areas. Used by this collection's styles."
        ),
    },
    "county-parks": {
        "PARK_NAME": "Park name as published by the county.",
        "Park_Number": "County park number.",
        "Area_Acres": (
            "Park area in acres, computed by the county from the polygon."
        ),
        "Deed_Acres": (
            "Acreage recorded on the deed, which may differ from "
            "Area_Acres because a deed figure is a legal description rather "
            "than a measurement of the mapped polygon."
        ),
        "Status": (
            "Ownership or operating status. Derived: this column is mostly "
            "an empty string - blank on 56 of 70 rows, `STLCO` on 11, null "
            "on 3 - so it does not usefully separate the parks. No style "
            "uses it."
        ),
    },
    "esn-boundaries": {
        "ESN": (
            "Emergency Service Number: the identifier for one combination of "
            "responding agencies, used to route a 911 call. Derived: 151 "
            "distinct values across 151 polygons, so it is unique per row "
            "in this collection."
        ),
        "PSAP": (
            "Public Safety Answering Point - the dispatch centre that "
            "answers 911 calls for the area. Carries stray whitespace "
            "upstream; use PSAP_CLEAN."
        ),
        "POLICE": "Police agency responding in the area. Use POLICE_CLEAN.",
        "FIRE": "Fire agency responding in the area. Use FIRE_CLEAN.",
        "EMS": "EMS agency responding in the area. Use EMS_CLEAN.",
        "FIREDISPATCH": "Agency that dispatches the fire response.",
        "EMSDISPATCH": "Agency that dispatches the EMS response.",
        "VOIP_ESN": (
            "Descriptive label for the VoIP routing entry, formatted as "
            "'VOIP <municipality> - <fire district>'. Derived: populated on "
            "every row and effectively unique per row."
        ),
        "PRECINCT": (
            "Null on every one of the 151 rows. Kept so the schema matches "
            "the source. No style uses it."
        ),
        "PSAP_CLEAN": (
            "Derived during assembly: PSAP with whitespace trimmed and "
            "internal runs collapsed. The raw column has 14 distinct values "
            "for 13 real agencies, because one 'FLORISSANT PD' carries a "
            "trailing carriage return and newline. Styles use this column."
        ),
        "POLICE_CLEAN": "Derived: POLICE with whitespace normalized.",
        "FIRE_CLEAN": "Derived: FIRE with whitespace normalized.",
        "EMS_CLEAN": "Derived: EMS with whitespace normalized.",
    },
    "fire-districts": {
        "FIRE_DISTRICT": "Name of the fire district or department.",
        "FD_TYPE": (
            "Type of fire service provider. Derived: the county misspells "
            "one category, giving 'FIRE PROTECTION DISTRCT' on 25 rows and "
            "'FIRE PROTECTION DISTRICT' on 2, alongside "
            "'MUNICIPAL FIRE DEPARTMENT' 19 and 'CONTRACT' 12, with 2 null. "
            "Use DISTRICT_TYPE for styling."
        ),
        "PROVIDER": (
            "Service provider category. Derived: overlaps FD_TYPE but does "
            "not match it row for row - it has no CONTRACT rows and a "
            "different split between the two spellings of "
            "'FIRE PROTECTION DISTRICT'. The county does not document how "
            "the two columns differ."
        ),
        "DISTRICT_TYPE": (
            "Derived during assembly: FD_TYPE with the misspelling "
            "normalized to 'FIRE PROTECTION DISTRICT' and the two null rows "
            "mapped to 'UNRECORDED', so a legend shows one entry per real "
            "category. Styles use this column."
        ),
    },
    "police-departments": {
        "Police_Dep": (
            "Police department name. The column name is truncated to ten "
            "characters by the county's shapefile-derived schema."
        ),
        "Muni": "Municipality the department serves.",
        "Address": "Street address of the department.",
        "PhoneNumbe": "Contact telephone number, name truncated upstream.",
        "Website": "Department website URL.",
        "Precinct": "St. Louis County Police precinct, where applicable.",
        "Access_to_data": (
            "Whether the department's incident data is accessible. Derived: "
            "the column mixes a yes/no flag with a date range - `Yes` 77, "
            "`No` 23, and '2025 - present' on 3 rows - so it is not a clean "
            "boolean. No style uses it."
        ),
    },
    "patrol-areas": {
        "Precinct": (
            "St. Louis County Police precinct number. Derived: 8 polygons, "
            "one per precinct."
        ),
        "Population": (
            "Population of the precinct. See this collection's notes: the "
            "county's published values for Population and Precinct are "
            "swapped relative to their column names in the source."
        ),
    },
    "streets": {
        "STRNAME": "Street name without direction or suffix.",
        "STRDIR": "Directional prefix or suffix, for example N or SW.",
        "STRSUF": "Street type suffix, for example AVE, RD, BLVD.",
        "FULL_NAME": (
            "Assembled street name. Derived: the most useful single column "
            "for labelling, since it combines direction, name and suffix."
        ),
        "ALIAS": "Alternate name for the segment, where one exists.",
        "HWYCLASS": (
            "Highway classification code. Undocumented: the county publishes "
            "no code list for these values. Derived distribution: null on "
            "65,466 of 81,361 segments, then `CRS` 9,322, `ARS` 4,260, "
            "`CRS2` 1,722, `PKS` 201 and `PVT` 196. Because four in five "
            "segments are unclassified, a map styled on this column is "
            "mostly fallback colour; the style that uses it says so."
        ),
        "SYMBOL": (
            "Cartographic symbol code, 1 through 8. Undocumented: the county "
            "publishes no legend for these values, so they are treated as "
            "opaque classes rather than given invented names. Derived: "
            "class 2 covers 66,040 of 81,361 segments."
        ),
        "STATUS": (
            "Segment status. Derived: `Current` 80,850, `Historical` 297, "
            "`Preliminary` 118, null 96. A consumer mapping the present "
            "street network should filter to Current."
        ),
        "COUNTYLEFT": (
            "County on the left side of the segment. Derived: this is how "
            "the overlap with the City of St. Louis is visible - 65,415 "
            "segments are in St. Louis County and 15,484 in St. Louis City, "
            "which is a separate jurisdiction covered by the companion city "
            "catalog. See the root README."
        ),
        "COUNTYRIGHT": "County on the right side of the segment.",
        "CITYLEFT": "Municipality on the left side of the segment.",
        "CITYRIGHT": "Municipality on the right side of the segment.",
        "ZIPLEFT": "ZIP Code on the left side of the segment.",
        "ZIPRIGHT": "ZIP Code on the right side of the segment.",
        "LEFTADD1": "Low address number in the left-side range.",
        "LEFTADD2": "High address number in the left-side range.",
        "RIGHTADD1": "Low address number in the right-side range.",
        "RIGHTADD2": "High address number in the right-side range.",
        "MSAG_COMMUNITY_LEFT": (
            "Master Street Address Guide community on the left side, used "
            "for 911 address validation."
        ),
        "MSAG_COMMUNITY_RIGHT": (
            "Master Street Address Guide community on the right side."
        ),
        "EXITNO": "Highway exit number, where the segment is an exit.",
        "RAMPFROM": "Road the ramp leaves, where the segment is a ramp.",
        "RAMPTO": "Road the ramp joins, where the segment is a ramp.",
    },
}


def main(argv):
    root = pathlib.Path(__file__).resolve().parent.parent / "catalog"
    total = described = 0
    for cj in sorted(root.rglob("collection.json")):
        cid = cj.parent.name
        if argv and cid not in argv:
            continue
        doc = json.loads(cj.read_text())
        cols = doc.get("table:columns")
        if not cols:
            continue
        table = dict(COMMON)
        table.update(COLUMNS.get(cid, {}))
        missing = []
        n = 0
        for col in cols:
            total += 1
            desc = table.get(col["name"])
            if desc:
                col["description"] = desc
                described += 1
                n += 1
            elif "description" not in col:
                missing.append(col["name"])
        cj.write_text(json.dumps(doc, indent=2) + "\n")
        note = f"  MISSING: {', '.join(missing)}" if missing else ""
        print(f"  {cid:22} {n:2}/{len(cols)} described{note}")
    print(f"\n{described}/{total} columns described")
    return 1 if described < total else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
