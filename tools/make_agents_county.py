#!/usr/bin/env python3
"""Write the AGENTS.md files.

portolan scaffolds a stub and never overwrites it; an unedited stub is a
published defect that validation does not catch. This writes the real thing.

Every query here was run against the catalog's own parquet files before it
was written down. Two DuckDB functions are deliberately absent from all of
them: ST_Transform and ST_Area_Spheroid both return Infinity or NaN in
DuckDB spatial 1.4.1 on this platform, so any recipe depending on
reprojection or geodesic area would fail for a reader. Areas come from the
publisher's own columns instead, which were computed in the native CRS.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from sources import SOURCES, GROUPS, portal_page  # noqa: E402

BASE = "https://data.source.coop/tge-labs/st-louis-county-open-data-mirror"
CITY = "https://source.coop/tge-labs/st-louis-open-data-mirror"
ROOT = pathlib.Path(__file__).resolve().parent.parent / "catalog"
# SOURCES keys collections; GROUPS keys the topic. Invert it once.
GROUP_OF = {cid: g for g, cids in GROUPS.items() for cid in cids}

GROUP_BLURB = {
    "urban-planning": "The county's own extent, its 126 municipalities, and "
        "zoning for the unincorporated area.",
    "county-services": "Administrative geographies a resident is placed in: "
        "ZIP Codes, County Council districts, and property tax code areas.",
    "natural-disaster-and-environmental": "FEMA flood hazard for the county.",
    "parks": "County-owned park land.",
    "emergency-communications": "The geographies behind 911 call routing.",
    "police": "Police jurisdictions and St. Louis County Police patrol areas.",
    "transportation": "The county's street centreline file.",
}

# Per-collection: (what it is, join keys and quirks, [(caption, sql)])
DETAIL = {
    "county-boundary": (
        "One polygon: the legal extent of St. Louis County. Use it to clip "
        "or to sanity-check any other layer's bounding box.",
        "No join keys. `SQ_MI` is the county's own area figure.\n\n"
        "This collection has one style, not four. One polygon with one "
        "numeric attribute does not support four distinct readings, and "
        "three styles that say nothing would be worse than one that does.",
        [("The envelope every other collection should fall inside",
          "SELECT ST_XMin(geometry) AS west, ST_YMin(geometry) AS south,\n"
          "       ST_XMax(geometry) AS east, ST_YMax(geometry) AS north\n"
          "FROM read_parquet('{B}/urban-planning/county-boundary/county-boundary.parquet');")],
    ),
    "municipal-boundaries": (
        "126 rows covering the county's incorporated municipalities plus "
        "the unincorporated remainder. Derived: `MUNICIPALITY` holds 88 "
        "distinct values, of which 87 are municipalities and the 88th is "
        "`UNINCORPORATED`. Several municipalities are split across more "
        "than one polygon.",
        "`MUNICIPALITY` is the name; unincorporated county is spelled "
        "`UNINCORPORATED` and accounts for 37 of the 126 rows.\n\n"
        "**`MUNICODE` is not a unique key.** It is `000` on all 37 "
        "unincorporated rows. Joining another layer on `MUNICODE` alone "
        "produces a cartesian product across those rows - joining the tax "
        "code collection this way returns 1,369 rows for `000`, which is "
        "37 x 37, not 37. Filter out `000`, or join on geometry.",
        [("Municipalities split across several polygons",
          "SELECT MUNICIPALITY, count(*) AS polygons\n"
          "FROM read_parquet('{B}/urban-planning/municipal-boundaries/municipal-boundaries.parquet')\n"
          "GROUP BY 1 HAVING count(*) > 1 ORDER BY polygons DESC;")],
    ),
    "zoning": (
        "2,605 zoning polygons for the **unincorporated** county only. "
        "Each of the county's 87 municipalities zones its own land, and none "
        "of that "
        "is here. A parcel inside a municipal boundary will not be found.",
        "`ZONING` holds 49 distinct codes; 5 polygons carry none. Codes "
        "beginning `FP` are flood plain districts. District names come from "
        "St. Louis County Revised Ordinances 1003.030; `FPMI` and `C-2` "
        "appear in the data but not in that ordinance table.\n\n"
        "The county's GeoJSON export of this layer places it off the Oregon "
        "coast. This collection is built from the shapefile export, whose "
        "own `.prj` is also wrong. See the README for the whole story. If "
        "you re-extract from the source, check the extent before trusting "
        "it.\n\n"
        "There is no area column. Nine of the 2,605 polygons are "
        "topologically invalid upstream, so wrap geometry in `ST_MakeValid` "
        "before an overlay.",
        [("Zoning codes by family",
          "SELECT CASE WHEN ZONING LIKE 'FP%' THEN 'flood plain'\n"
          "            WHEN ZONING LIKE 'R%'  THEN 'residence'\n"
          "            WHEN ZONING LIKE 'C%'  THEN 'commercial'\n"
          "            WHEN ZONING LIKE 'M%'  THEN 'manufacturing'\n"
          "            ELSE 'other' END AS zone_family,\n"
          "       count(*) AS polygons\n"
          "FROM read_parquet('{B}/urban-planning/zoning/zoning.parquet')\n"
          "WHERE ZONING IS NOT NULL GROUP BY 1 ORDER BY polygons DESC;"),
         ("The invalid polygons, before you overlay anything",
          "SELECT count(*) AS invalid\n"
          "FROM read_parquet('{B}/urban-planning/zoning/zoning.parquet')\n"
          "WHERE NOT ST_IsValid(geometry);")],
    ),
    "zip-codes": (
        "51 ZIP Code polygons intersecting the county.",
        "`ZIPCODE` and `ZIPTEXT` carry the same five-digit value. "
        "`Populated` is null on 49 of 51 rows and cannot be used to filter.",
        [("ZIP Codes in the county",
          "SELECT ZIPCODE FROM read_parquet('{B}/county-services/zip-codes/zip-codes.parquet')\n"
          "ORDER BY ZIPCODE LIMIT 10;")],
    ),
    "council-districts": (
        "The 7 St. Louis County Council districts.",
        "`DISTRICT` is 1-7 and is the join key. `COLOR` is a packed "
        "integer from the county's own cartography, not an attribute.\n\n"
        "Three styles, not four: seven polygons with a number and a name "
        "support identity, a label and a reference view, and nothing more.",
        [("Which council district contains a point",
          "SELECT DISTRICT, LONGNAME\n"
          "FROM read_parquet('{B}/county-services/council-districts/council-districts.parquet')\n"
          "WHERE ST_Contains(geometry, ST_Point(-90.44, 38.63));")],
    ),
    "tax-code-boundaries": (
        "126 property tax code areas.",
        "`VEP_ID` identifies the tax code, but the county publishes no "
        "lookup table, so the number cannot be resolved to a named taxing "
        "arrangement from this catalog alone.\n\n"
        "See the municipal boundaries notes before joining on `MUNICODE`: "
        "it is `000` for unincorporated and will fan out.",
        [("Tax code areas per municipality, without the 000 fan-out",
          "SELECT MUNICIP, count(*) AS tax_areas\n"
          "FROM read_parquet('{B}/county-services/tax-code-boundaries/tax-code-boundaries.parquet')\n"
          "WHERE MUNICODE <> '000' GROUP BY 1 ORDER BY tax_areas DESC LIMIT 10;")],
    ),
    "flood-hazard": (
        "4,120 FEMA flood hazard polygons, merged from three of the "
        "county's sublayers: Special Flood Hazard Area (1% annual chance), "
        "Other Flood Areas (0.2% annual chance), and FEMA Floodway.",
        "`SOURCE_SUBLAYER` records which sublayer a row came from and "
        "`ZONE_CLASS` is a six-class grouping for legends. Both were added "
        "during assembly and are not upstream.\n\n"
        "**The floodway rows are duplicates.** The county's floodway "
        "sublayer is 59 polygons that are byte-identical to the 59 Special "
        "Flood Hazard Area polygons where `FLOODWAY = 'FLOODWAY'` - proven "
        "with `ST_Equals` and identical total area. They were not merged in "
        "twice. Filter on `FLOODWAY` rather than looking for a separate "
        "floodway layer.\n\n"
        "Zone letter meanings are FEMA's, from the NFIP definitions; the "
        "county's own feed describes all of these sublayers as 'Zoning "
        "District Boundaries', which is wrong for every one of them.",
        [("Flood hazard by class",
          "SELECT ZONE_CLASS, count(*) AS polygons\n"
          "FROM read_parquet('{B}/natural-disaster-and-environmental/flood-hazard/flood-hazard.parquet')\n"
          "GROUP BY 1 ORDER BY polygons DESC;"),
         ("The regulatory floodway, which is a subset and not a separate layer",
          "SELECT count(*) AS floodway_polygons\n"
          "FROM read_parquet('{B}/natural-disaster-and-environmental/flood-hazard/flood-hazard.parquet')\n"
          "WHERE FLOODWAY = 'FLOODWAY';")],
    ),
    "county-parks": (
        "70 county-owned park polygons.",
        "`PARK_NAME` and `Park_Number` identify a park. `Area_Acres` is "
        "measured from the polygon; `Deed_Acres` is the legal figure and "
        "the two differ. `Status` is blank on 56 of 70 rows.\n\n"
        "Derived: 54 of the 70 parks fall in unincorporated county.",
        [("Largest parks by the county's own acreage",
          "SELECT PARK_NAME, Area_Acres\n"
          "FROM read_parquet('{B}/parks/county-parks/county-parks.parquet')\n"
          "ORDER BY Area_Acres DESC LIMIT 10;"),
         ("Parks per municipality, by geometry rather than a name column",
          "SELECT m.MUNICIPALITY, count(*) AS parks\n"
          "FROM read_parquet('{B}/parks/county-parks/county-parks.parquet') p\n"
          "JOIN read_parquet('{B}/urban-planning/municipal-boundaries/municipal-boundaries.parquet') m\n"
          "  ON ST_Intersects(m.geometry, p.geometry)\n"
          "GROUP BY 1 ORDER BY parks DESC LIMIT 10;")],
    ),
    "esn-boundaries": (
        "151 Emergency Service Number polygons. An ESN identifies one "
        "combination of responding agencies so a 911 call can be routed, "
        "which makes this the richest layer here for styling: police, fire, "
        "EMS, the answering point and both dispatch agencies are named per "
        "polygon.",
        "`ESN` is unique per row in this collection.\n\n"
        "**Use the `_CLEAN` columns for grouping and styling.** The raw "
        "`PSAP`, `POLICE`, `FIRE` and `EMS` carry stray whitespace upstream "
        "- `PSAP` has 14 distinct raw values for 13 real agencies, because "
        "one `FLORISSANT PD` carries a trailing carriage return and "
        "newline. `POLICE` collapses from 54 to 53 and `EMS` from 35 to "
        "34 the same way; `FIRE` is already clean at 42. The originals "
        "are kept unchanged.\n\n"
        "`PRECINCT` is null on every row. Neither of the county's two "
        "exports of this layer is complete; see the README.",
        [("Dispatch centres and how much area each answers for",
          "SELECT PSAP_CLEAN, count(*) AS esn_areas\n"
          "FROM read_parquet('{B}/emergency-communications/esn-boundaries/esn-boundaries.parquet')\n"
          "GROUP BY 1 ORDER BY esn_areas DESC;"),
         ("Who responds in one municipality",
          "SELECT MUNICIPALITY, PSAP_CLEAN, POLICE_CLEAN, FIRE_CLEAN, EMS_CLEAN\n"
          "FROM read_parquet('{B}/emergency-communications/esn-boundaries/esn-boundaries.parquet')\n"
          "WHERE MUNICIPALITY = 'KIRKWOOD';"),
         ("Whitespace, if you want to see why the derived columns exist",
          "SELECT count(DISTINCT PSAP) AS raw, count(DISTINCT PSAP_CLEAN) AS cleaned\n"
          "FROM read_parquet('{B}/emergency-communications/esn-boundaries/esn-boundaries.parquet');")],
    ),
    "fire-districts": (
        "60 fire protection districts and municipal fire departments.",
        "`FIRE_DISTRICT` is the name. **Use `DISTRICT_TYPE`, not "
        "`FD_TYPE`**: the county misspells one category, giving "
        "`FIRE PROTECTION DISTRCT` on 25 rows and the correct spelling on "
        "2, which splits one category into two legend entries. "
        "`DISTRICT_TYPE` normalizes that and maps the two null rows to "
        "`UNRECORDED`; `FD_TYPE` is kept unchanged.\n\n"
        "`PROVIDER` overlaps `FD_TYPE` but does not match it row for row, "
        "and the county does not document how they differ.",
        [("Districts by type, using the normalized column",
          "SELECT DISTRICT_TYPE, count(*) AS districts\n"
          "FROM read_parquet('{B}/emergency-communications/fire-districts/fire-districts.parquet')\n"
          "GROUP BY 1 ORDER BY districts DESC;"),
         ("The upstream misspelling, if you need to confirm it",
          "SELECT FD_TYPE, count(*) AS n\n"
          "FROM read_parquet('{B}/emergency-communications/fire-districts/fire-districts.parquet')\n"
          "GROUP BY 1 ORDER BY n DESC;")],
    ),
    "police-departments": (
        "103 police department jurisdiction polygons with contact details.",
        "`Police_Dep`, `PhoneNumbe` and several other names are truncated "
        "to ten characters by the county's shapefile-derived schema.\n\n"
        "`Access_to_data` mixes a yes/no flag with a date range "
        "(`Yes` 77, `No` 23, `2025 - present` 3), so it is not a clean "
        "boolean. `OBJECTID_1` is a redundant second row identifier.",
        [("Departments with a published website",
          "SELECT Police_Dep, Website\n"
          "FROM read_parquet('{B}/police/police-departments/police-departments.parquet')\n"
          "WHERE Website IS NOT NULL LIMIT 10;")],
    ),
    "patrol-areas": (
        "The 8 St. Louis County Police patrol areas.",
        "**The county's `Population` and `Precinct` values are swapped "
        "relative to their column names upstream.** The column named "
        "`Precinct` holds population-scale numbers and vice versa. The "
        "columns are published as the county published them; read the "
        "values, not the names, and see the README.\n\n"
        "Three styles, not four: eight polygons with two numeric columns, "
        "one of which is mislabelled, do not support four honest readings.",
        [("The eight patrol areas as published, mislabelling included",
          "SELECT Precinct, Population\n"
          "FROM read_parquet('{B}/police/patrol-areas/patrol-areas.parquet')\n"
          "ORDER BY Precinct;")],
    ),
    "streets": (
        "81,361 street centreline segments. This is the county's street "
        "file, and it is **not county-only**: 15,484 segments lie in the "
        "City of St. Louis, which is a separate jurisdiction, plus a fringe "
        "in Jefferson, Franklin, St. Charles and Madison counties.",
        "`FULL_NAME` is the assembled name and the most useful label. "
        "Address ranges are `LEFTADD1`/`LEFTADD2` and "
        "`RIGHTADD1`/`RIGHTADD2`; `MSAG_COMMUNITY_LEFT`/`_RIGHT` are the "
        "911 Master Street Address Guide communities.\n\n"
        "**Filter before you map.** `STATUS` is `Current` on 80,850 "
        "segments, `Historical` on 297, `Preliminary` on 118 and null on "
        "96. `HWYCLASS` is null on 65,466 of 81,361 segments, so a map "
        "styled on it is four-fifths fallback colour. `SYMBOL` is an "
        "undocumented 1-8 code with no published legend.\n\n"
        "`COUNTYLEFT` is how you scope to one jurisdiction, and it is the "
        "one intentional overlap with the companion city catalog.",
        [("Current segments inside the county only",
          "SELECT count(*) AS current_in_county\n"
          "FROM read_parquet('{B}/transportation/streets/streets.parquet')\n"
          "WHERE STATUS = 'Current' AND COUNTYLEFT = 'SAINT LOUIS COUNTY';"),
         ("The jurisdiction split, including the city segments",
          "SELECT COUNTYLEFT, count(*) AS segments\n"
          "FROM read_parquet('{B}/transportation/streets/streets.parquet')\n"
          "GROUP BY 1 ORDER BY segments DESC;"),
         ("How sparse the classification is, before you style on it",
          "SELECT coalesce(HWYCLASS, '(null)') AS hwyclass, count(*) AS segments\n"
          "FROM read_parquet('{B}/transportation/streets/streets.parquet')\n"
          "GROUP BY 1 ORDER BY segments DESC;")],
    ),
}


def fmt(sql):
    return sql.replace("{B}", BASE)


def collection_doc(cid):
    s = SOURCES[cid]
    what, keys, recipes = DETAIL[cid]
    out = [f"# AGENTS.md — {s['title']}", ""]
    out += ["## What this is", "", what, ""]
    out += ["## Keys, columns and quirks", "", keys, ""]
    out += ["## Access", "",
            f"- GeoParquet: `{BASE}/{GROUP_OF[cid]}/{cid}/{cid}.parquet`",
            f"- Vector tiles: `{BASE}/{GROUP_OF[cid]}/{cid}/{cid}.pmtiles`",
            f"- Upstream record: {portal_page(cid)}",
            "",
            "Geometry is WGS84 (EPSG:4326). The county's native CRS is "
            "ESRI:102696 (NAD83 / Missouri East, US survey feet); see the "
            "collection README for what the reprojection cost.", ""]
    out += ["## Recipes", "",
            "Each of these was run against this collection's own file "
            "before it was written here.", ""]
    for caption, sql in recipes:
        body = fmt(sql)
        # A recipe that calls a spatial function has to load the extension,
        # or it fails on a fresh DuckDB with "not in the catalog".
        if "ST_" in body:
            body = "INSTALL spatial; LOAD spatial;\n\n" + body
        out += [f"**{caption}**", "", "```sql", body, "```", ""]
    out += ["## Gotchas in this environment", "",
            "`ST_Transform` and `ST_Area_Spheroid` return Infinity or NaN "
            "in DuckDB spatial 1.4.1 on macOS arm64, so no recipe here "
            "reprojects or computes geodesic area. Where an area is needed, "
            "use the publisher's own area column, which was computed in the "
            "native CRS.", ""]
    return "\n".join(out)


def group_doc(group, cids):
    out = [f"# AGENTS.md — {group.replace('-', ' ').title()}", "",
           GROUP_BLURB[group], "", "## Collections", ""]
    for cid in cids:
        s = SOURCES[cid]
        out.append(f"- **{s['title']}** (`{cid}`, {s['features']:,} "
                   f"features) — see `{cid}/AGENTS.md`")
    out += ["", "All geometry is WGS84 (EPSG:4326). Start at the catalog "
            "root `AGENTS.md` for access patterns and the city/county "
            "split.", ""]
    return "\n".join(out)


def root_doc():
    total = sum(v["features"] for v in SOURCES.values())
    out = ["# AGENTS.md — St. Louis County Open Data (Cloud-Native Mirror)", "",
           f"A mirror of {len(SOURCES)} layers ({total:,} features) from "
           "St. Louis County, Missouri's Geospatial Data Center, converted "
           "to GeoParquet and PMTiles. The county publishes these as ArcGIS "
           "services and file downloads; nothing upstream is queryable "
           "without downloading a whole layer first.", "",
           "## Querying this data with an agent", "",
           "1. **Read this catalog's AGENTS.md tree** -- this file, then "
           "the per-group AGENTS.md linked by `rel: agents` on each "
           "`catalog.json`/`collection.json` for the layer you need -- "
           "each carries tested DuckDB queries, join keys, and quirks.", "",
           "2. **Load the reading-portolan skill** -- the definitive "
           "guide for querying any Portolan catalog (STAC metadata, "
           "DuckDB over GeoParquet/Parquet, COGs, PMTiles maps, "
           "cross-collection joins). Claude Code: "
           "`/plugin marketplace add portolan-sdi/portolan-skills` then "
           "`/plugin install portolan@portolan-skills`. No plugin "
           "support? Read it raw: "
           "https://raw.githubusercontent.com/portolan-sdi/portolan-skills/main/skills/reading-portolan/SKILL.md "
           "Ground truth for the format is the [Portolan specification]"
           "(https://github.com/portolan-sdi/portolan-spec).", "",
           "3. Geometry here is WGS84 (EPSG:4326); see "
           "[CRS](#crs) below for the county's native CRS and the "
           "caveats on reprojecting.", "",
           "4. Browsing or an LLM-ready summary: the "
           "[314maps data browser](https://research.taylorgeospatial.org/314maps/) and its "
           "[llms.txt](https://research.taylorgeospatial.org/314maps/llms.txt) "
           "mirror this catalog's data for humans and agents; "
           "[registry.portolan-sdi.org](https://registry.portolan-sdi.org) "
           "lists every other registered Portolan catalog.", "",
           "## The city/county split — read this first", "",
           "**St. Louis City is not in St. Louis County.** The city "
           "separated from the county in 1876 and is an independent city. "
           "They are separate jurisdictions with separate governments and "
           "separate open data portals.", "",
           f"This catalog covers the **county**. The **city** is mirrored "
           f"separately at [the companion city catalog]({CITY}). If you are "
           "looking for city parcels, city crime, or city neighbourhoods, "
           "they are there, not here.", "",
           "The one place the two overlap is `streets`: the county's street "
           "centreline file includes 15,484 segments inside the city. That "
           "is the county's own file, mirrored as published rather than "
           "clipped. Scope with `COUNTYLEFT` when you need one "
           "jurisdiction.", "",
           "## Collections", ""]
    for group, cids in GROUPS.items():
        out.append(f"### {group.replace('-', ' ').title()}")
        out.append("")
        for cid in cids:
            s = SOURCES[cid]
            out.append(f"- `{group}/{cid}` — {s['title']}, "
                       f"{s['features']:,} features")
        out.append("")
    out += ["## Access patterns", "",
            f"Every collection has a GeoParquet and a PMTiles asset under "
            f"`{BASE}/<group>/<collection>/`. Query the parquet directly "
            "over HTTP with DuckDB; no download step is needed.", "",
            "```sql", "INSTALL spatial; LOAD spatial;",
            "SELECT MUNICIPALITY, MUNICODE",
            f"FROM read_parquet('{BASE}/urban-planning/municipal-boundaries/municipal-boundaries.parquet')",
            "LIMIT 5;", "```", "",
            "Human-readable pages are on `source.coop`; raw bytes are on "
            "`data.source.coop`.", "",
            "## CRS", "",
            "All geometry is WGS84 (EPSG:4326). The county's native CRS is "
            "ESRI:102696 (NAD83 / Missouri East, US survey feet). Layers "
            "taken through the county's Hub download API arrive already "
            "reprojected to WGS84 and the native coordinates are not "
            "recoverable through that route, so the native CRS is not "
            "preserved anywhere in this catalog. Where a layer publishes an "
            "area column, that figure was computed upstream in the native "
            "CRS and is more trustworthy than an area recomputed from these "
            "geometries.", "",
            "## Gotchas in this environment", "",
            "`ST_Transform` and `ST_Area_Spheroid` return Infinity or NaN "
            "in DuckDB spatial 1.4.1 on macOS arm64. No recipe in this "
            "catalog reprojects or computes geodesic area; they use the "
            "publisher's area columns instead. If you need a projected "
            "area, do it outside DuckDB.", "",
            "Four layers carry defects the county has not fixed, and each "
            "collection's README says so plainly: the zoning GeoJSON export "
            "lands off the Oregon coast, the ESN exports are each "
            "incomplete in a different way, the fire district type is "
            "misspelled, and the patrol area population and precinct values "
            "are swapped. None of these were silently corrected; where a "
            "derived column fixes one, the original is kept beside it.", "",
            "## A cross-catalog query", "",
            "County municipal boundaries and city streets come from the two "
            "different catalogs, and join over HTTP without a download:", "",
            "```sql", "INSTALL spatial; LOAD spatial;",
            "-- County street segments that fall inside the City of St. Louis,",
            "-- which is the one intentional overlap between the two catalogs.",
            "SELECT count(*) AS city_segments_in_county_file",
            f"FROM read_parquet('{BASE}/transportation/streets/streets.parquet')",
            "WHERE COUNTYLEFT = 'SAINT LOUIS CITY';", "```", "",
            "## License", "",
            "St. Louis County publishes this data without an open license. "
            "The county's disclaimer applies: it makes no warranty for "
            "fitness of use, and asks that business decisions be validated "
            "with the appropriate agency first. The collections carry "
            "`license: other` with the county's terms as `license_url`. "
            "This mirror does not add permissions the county did not "
            "grant.", "",
            "The county's historic aerial imagery is **not** mirrored here. "
            "The county states that due to restrictions on access and usage "
            "rights, those images cannot be shared with outside individuals "
            "or organizations.", ""]
    return "\n".join(out)


def main():
    (ROOT / "AGENTS.md").write_text(root_doc())
    n = 1
    for group, cids in GROUPS.items():
        (ROOT / group / "AGENTS.md").write_text(group_doc(group, cids))
        n += 1
        for cid in cids:
            (ROOT / group / cid / "AGENTS.md").write_text(collection_doc(cid))
            n += 1
    print(f"{n} AGENTS.md files written")


if __name__ == "__main__":
    main()
