#!/usr/bin/env python3
"""Generate AGENTS.md for the catalog root and every collection.

Structure: overview (portal text) → access (runnable DuckDB against the
published URL) → key fields → quirks → joins/related. The per-collection
NOTES below hold the human knowledge gathered during the build (profiling
results, join keys, source quirks); everything else templates from
collection.json.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from sources import SOURCES, coll_rel

ROOT = Path(__file__).resolve().parent.parent
CATALOG = ROOT / "catalog"
BASE = "https://data.source.coop/tge-labs/st-louis-open-data-mirror"
# Human-facing markdown links use source.coop so pages render in the browser
BROWSE = "https://source.coop/tge-labs/st-louis-open-data-mirror"
BROWSER = "https://cholmes.github.io/stlouis-data-browser"
DESCRIPTIONS = json.loads((ROOT / "docs" / "portal-descriptions.json").read_text())
DESCRIPTIONS.update(json.loads(
    (ROOT / "docs" / "overture-descriptions.json").read_text()))

# fields: worth-knowing columns; quirks: caveats found in profiling;
# joins: cross-collection recipes; example: an extra worked query.
NOTES = {
    "parcels": {
        "fields": {
            "HANDLE": "assessor parcel handle — the city-wide parcel join key",
            "ParcelId": "10-digit parcel id (same as AsrParcelId elsewhere)",
            "OWNERNAME": "current owner",
            "AsdTotal": "total assessed value (dollars)",
            "VacantLot": "Access-style boolean: -1 vacant, 0 not",
            "FirstYearBuilt": "0 means unknown (28k parcels)",
            "NBRHD": "neighborhood number (joins neighborhoods.NHD_NUM)",
            "WARD": "current ward number",
            "Zoning": "zoning code on the parcel record",
        },
        "quirks": "134,362 parcels. Owner addresses and legal descriptions are "
                  "as-recorded by the assessor; casing is inconsistent. Many "
                  "numeric codes (OwnerCode, AsrClassCode, SpecParcelType) have "
                  "no published decode.",
        "joins": "property-sales.AsrParcelId = parcels.ParcelId; "
                 "tax-abated-parcels and lra-property share HANDLE; "
                 "neighborhoods via NBRHD = NHD_NUM; wards via WARD.",
    },
    "zoning": {
        "fields": {"LAYER": "district letter A-L; official names are in the "
                            "default style legend (from the city's renderer)"},
        "quirks": "Parcel-level zoning (126,945 features). Overlay districts "
                  "(CUP/FBD/SUD) live on a separate service layer not mirrored "
                  "here yet.",
        "joins": "Spatial join to parcels, or parcels.Zoning carries a code "
                 "per parcel record.",
    },
    "city-trees": {
        "fields": {
            "COMMON": "common name; the literal value 'Vacant' marks an empty "
                      "planting site (30,935 of them)",
            "DBH": "trunk diameter (inches) at breast height",
            "CONDITION": "Excellent..Dead, Stump; N/A mostly = vacant sites",
            "LOCATION_TYPE": "Easement (street trees), Park, Median",
        },
        "quirks": "134,588 records = trees AND empty planting sites; filter "
                  "COMMON <> 'Vacant' for actual trees.",
        "claim_checks": [
            f"SELECT 'vacant planting sites no longer 30,935' AS drifted\n"
            f"FROM (SELECT count(*) FILTER (COMMON = 'Vacant') AS v\n"
            f"      FROM '{BASE}/environment/city-trees/city-trees.parquet')\n"
            f"WHERE v <> 30935;"],
        "joins": "Address fields (STREET_NUM, STREET) join loosely to parcel "
                 "situs addresses.",
    },
    "csb-311-requests": {
        "fields": {
            "REQUESTID": "request id",
            "DATETIMEINIT": "opened (2008-09 through present)",
            "GROUP": "category (37 values; trash/debris is the biggest)",
            "STATUS": "CLOSED/CANCEL/open-ish states; case varies by era",
            "PROBADDRESS": "problem address",
            "NEIGHBORHOOD": "neighborhood number (joins neighborhoods.NHD_NUM)",
            "WARD": "ward at time of request",
        },
        "quirks": "1,477,057 rows; 18,177 have no usable coordinates (geometry "
                  "IS NULL) — they remain in the table, so tabular counts and "
                  "map counts differ. Coordinates were Web-Mercator SRX/SRY in "
                  "the source, reprojected to WGS84; ~500 points falling "
                  "outside the (buffered) city boundary were nulled. Status "
                  "casing varies (CLOSED vs Closed).",
        "joins": "PROBADDRESS matches parcel situs addresses (fuzzy); "
                 "NEIGHBORHOOD = neighborhoods.NHD_NUM; WARD = wards.DISTRICT.",
    },
    "property-sales": {
        "fields": {
            "AsrParcelId": "parcel id — joins parcels.ParcelId",
            "SaleDate": "text m/d/yy from the source MDB",
            "SalePrice": "dollars; 0 on many non-market transfers",
            "SaleType": "code; SaleTypeDescr carries the source's own decode",
        },
        "quirks": "191,829 sales from the assessor's Access database "
                  "(PrclSale table). Dates are 2-digit-year strings — parse "
                  "with strptime('%m/%d/%y %H:%M:%S') and sanity-check the "
                  "century. No geometry: join to parcels for mapping.",
        "joins": "parcels via AsrParcelId = ParcelId (10-digit, zero-padded).",
        "example": (
            "-- median sale price by neighborhood, 2020s market sales\n"
            f"SELECT n.NHD_NAME, median(s.SalePrice) mp, count(*) n_sales\n"
            f"FROM '{BASE}/housing/property-sales/property-sales.parquet' s\n"
            f"JOIN '{BASE}/urban-development-and-planning/parcels/parcels.parquet' p ON s.AsrParcelId = p.ParcelId\n"
            f"JOIN '{BASE}/urban-development-and-planning/neighborhoods/neighborhoods.parquet' n ON p.NBRHD = n.NHD_NUM\n"
            "WHERE s.SalePrice > 1000 AND strptime(s.SaleDate, '%m/%d/%y %H:%M:%S') >= DATE '2020-01-01'\n"
            "GROUP BY 1 ORDER BY 2 DESC LIMIT 15;"),
    },
    "lra-property": {
        "fields": {
            "Handle": "parcel handle — joins parcels.HANDLE",
            "Status": "Available (8,762) / holds / SOLD / Unavailable",
            "Usage": "Vacant Lot vs Residential etc. — case varies, use ILIKE",
            "Property_Source": "how the LRA acquired it (Tax Suit dominates)",
        },
        "quirks": "The source service layer contains every city parcel with an "
                  "LRA flag; this collection is the LRA='YES' subset (9,467).",
        "claim_checks": [
            f"SELECT 'LRA counts drifted from 9,467 rows / 8,762 Available' AS drifted\n"
            f"FROM (SELECT count(*) AS n, count(*) FILTER (Status = 'Available') AS a\n"
            f"      FROM '{BASE}/housing/lra-property/lra-property.parquet')\n"
            f"WHERE n <> 9467 OR a <> 8762;"],
        "joins": "parcels via Handle = HANDLE.",
    },
    "neighborhoods": {
        "fields": {"NHD_NUM": "official number", "NHD_NAME": "official name"},
        "joins": "parcels.NBRHD, csb-311-requests.NEIGHBORHOOD, and "
                 "city-blocks.NBRHD all carry NHD_NUM.",
    },
    "wards": {
        "fields": {"DISTRICT": "ward number as string", "NAME": "ward name",
                   "POPULATION": "2020 census population, with race columns"},
        "quirks": "The 14 wards from 2020 redistricting (effective 2023); "
                  "older datasets reference the previous 28 wards (WARD10 "
                  "columns elsewhere).",
    },
    "streets": {
        "fields": {"Street_Name_Full": "full name",
                   "Class": "source class code (A31/A41/A6x/A73, no published decode)"},
    },
    "tif-districts": {
        "fields": {"Incentive_Status": "Active (110) / Terminated / Retired / "
                                       "Never Approved / On Hold / MODESA"},
    },
    "tax-abated-parcels": {
        "fields": {"HANDLE": "joins parcels.HANDLE",
                   "AbatementStartYear": "2001-2025",
                   "AbatementEndYear": "when the abatement runs out"},
    },
    "historic-districts": {
        "fields": {"DISNAME": "district name",
                   "DIS_TYPE": "National (85) / Local / Certified Local / Landmark"},
    },
    "election-precincts": {
        "fields": {"name": "'W <ward> P <precinct>'"},
        "quirks": "The BOE FeatureServers reject paged queries, so this comes "
                  "from the static shapefile (reprojected from MO State Plane "
                  "East to WGS84).",
    },
    "parks": {"fields": {"TEXT_": "park name", "ACRES": "official acreage",
                         "NEW_CLASS": "park classification"},
              "joins": "Spatial: ST_Within against neighborhoods or wards; "
                       "city-trees LOCATION_TYPE = 'Park' points fall "
                       "inside these polygons."},
    "crime": {
        "fields": {
            "IncidentNum": "SLMPD incident number — rows are offenses, "
                           "several can share one incident",
            "IncidentDate": "date reported; the merged files span "
                            "2005-2026, dense from 2021 on",
            "NIBRS": "FBI NIBRS offense code; NIBRSCategory is its name",
            "CrimeAgainst": "Person / Property / Society",
            "NbhdNum": "neighborhood number (joins neighborhoods.NHD_NUM)",
            "District": "SLMPD police district (joins "
                        "police-districts.DISTNO)",
            "keep": "pipeline flag: true when coordinates were valid and "
                    "inside the (buffered) city boundary",
        },
        "quirks": "One row per offense, not per incident — count DISTINCT "
                  "IncidentNum for incident-level figures, or filter on "
                  "IncidentTopSRS_UCR for the hierarchy-rule top offense. "
                  "6,413 rows have NULL geometry (keep = false): table "
                  "counts exceed map counts. SLMPD posts one CSV per "
                  "month; a month's file can carry late-reported incidents "
                  "from years earlier.",
        "claim_checks": [
            f"SELECT 'crime NULL-geometry count no longer 6,413' AS drifted\n"
            f"FROM (SELECT count(*) FILTER (geometry IS NULL) AS g\n"
            f"      FROM '{BASE}/law-safety-and-justice/crime/crime.parquet')\n"
            f"WHERE g <> 6413;"],
        "joins": "NbhdNum = neighborhoods.NHD_NUM; District = "
                 "police-districts.DISTNO; spatial joins to block groups "
                 "power the ambient-population rates in the demographics "
                 "group AGENTS.md.",
    },
    "schools": {
        "fields": {
            "USER_School_Name": "school name",
            "USER_School_System": "Public / Charter / Parochial / "
                                  "Independent, plus 'Public - *' program "
                                  "variants",
        },
        "joins": "Spatial to neighborhoods and wards. Higher ed is not in "
                 "this layer: the us-federal-data registry catalog's "
                 "education/ipeds_institutions collection carries the "
                 "city's colleges and universities — filter county_geoid "
                 "= '29510' "
                 "(data.source.coop/portolan-mirrors/us-federal-data).",
    },
    "city-blocks": {
        "fields": {"Name": "city block number (string); numbering grew "
                           "outward from the riverfront",
                   "BLOCK_HANDLE": "block handle; parcels.CityBlock relates"},
    },
    "community-improvement-districts": {
        "fields": {"Name": "district name", "Active": "Y (70) / N (21) / blank"}},
    "special-business-districts": {
        "fields": {"Name": "district name", "Active": "Y/N"}},
    "opportunity-zones": {"fields": {"District_Name": "zone name"}},
    "police-districts": {"fields": {"DISTNO": "district number 1-6 (string)"}},
    "city-boundary": {"quirks": "One polygon. St. Louis is an independent "
                                "city — inside no county since 1876; its "
                                "county-equivalent FIPS is 29510, the key "
                                "into any national county-level dataset."},
    "floodplain": {
        "joins": "Spatial against parcels or block groups for exposure "
                 "counts. For the disaster history behind the zones, the "
                 "us-federal-data registry catalog's hazards/"
                 "fema_disaster_declarations collection lists every "
                 "federal declaration touching the city — filter "
                 "county_geoid = '29510'; severe storms and floods lead "
                 "(data.source.coop/portolan-mirrors/us-federal-data).",
    },
    "port-authority-district": {
        "joins": "The river trade the district exists for is quantified in "
                 "the us-federal-data registry catalog: transport/"
                 "usace_ports ranks St. Louis City Port 57th nationally at "
                 "8.2M short tons (CY 2022), with St. Louis County at 136th "
                 "(data.source.coop/portolan-mirrors/us-federal-data).",
    },
    "lead-service-lines": {
        "fields": {
            "address": "service address",
            "utilstatus": "utility-side status, domain-coded: 0 Unknown, 1 Lead, 2 Non-Lead, 3 Galvanized Requiring Replacement",
            "custstatus": "customer-side status, same domain",
            "utilmaterial": "pipe material, domain-coded (109 Lead, 84 Copper, 89 Galvanized, 0 Unknown...)",
        },
        "quirks": "EPA-mandated lead service line inventory from the Water "
                  "Division AGOL org; 112,950 address points, actively "
                  "maintained. Material/status fields are numeric domain "
                  "codes — the decode lives in the default styles and in "
                  "staging/extracts/lead-service-lines/layer-metadata.json.",
        "joins": "address matches parcel situs addresses (fuzzy).",
    },
    "election-results-nov-2024": {
        "fields": {
            "F_Precinct": "precinct name",
            "Contest_Title": "contest",
            "Choice_Name": "candidate/choice",
            "Total_Votes": "votes (also Election_Day/Absentee/Provisional splits)",
            "Turnout_Percentage": "precinct turnout",
        },
        "quirks": "24,030 rows = precinct x contest x choice for the "
                  "November 5, 2024 general election. Tabular — join "
                  "election-precincts on precinct name for mapping.",
        "joins": "election-precincts.name relates to F_Precinct (both use "
                 "'W <ward> P <precinct>' style names; normalize whitespace).",
    },
    "vacancy-composite": {
        "fields": {"STREET_ADD": "address", "PROPERTY_T": "Land or Structure",
                   "TOLEMI_DEF": "vacancy classification", "PID1": "parcel id"},
        "quirks": "SLDC/Tolemi BuildingBlocks export (2025-01); 20,694 "
                  "parcels flagged vacant by at least one indicator.",
        "joins": "PID1/PID2 relate to parcels.ParcelId.",
    },
    "market-value-analysis": {
        "fields": {"geoid": "census block group GEOID",
                   "MVACluster": "market cluster A (strongest) - I (weakest)"},
        "quirks": "Reinvestment Fund 2024 MVA at block-group level; ~30 "
                  "market indicator columns.",
    },
    "wards-2010": {
        "quirks": "The 28-ward map in force 2011-2022 — the geography that "
                  "WARD10 columns elsewhere (city-blocks, parcels) reference."},
    "neighborhood-organizations": {
        "quirks": "A 2020 snapshot (source: 'as exported 6-20-20'); "
                  "contacts and activity status age accordingly."},
    "tornado-damage-2025": {
        "quirks": "NWS Damage Assessment Toolkit record of the May 16, 2025 "
                  "EF-3 tornado: one damage-path polygon plus 286 surveyed "
                  "points (source_layer distinguishes them)."},
}

# Overture collections share most quirks; per-collection extras below.
_OVERTURE_COMMON = (
    "Overture Maps Foundation data, not the city's — see the description. "
    "`id` is a GERS id (stable across Overture releases); `sources` records "
    "the upstream dataset per feature; struct/list columns (names, sources) "
    "are nested Parquet — DuckDB reads them natively. Geometries crossing "
    "the bbox edge are clipped to it.")
NOTES.update({
    "overture-buildings": {
        "fields": {
            "height": "measured height in meters — present on ~89% of "
                      "St. Louis footprints (median 4.4 m)",
            "num_floors": "floor count where known",
            "subtype": "building use (residential, commercial…) — mostly "
                       "null here",
            "overture_type": "building or building_part",
            "has_parts": "true when building_part rows carry the detail",
        },
        "quirks": _OVERTURE_COMMON,
        "joins": "Spatial join to parcels for assessor attributes; "
                 "overture-addresses points fall inside most footprints.",
    },
    "overture-transportation": {
        "fields": {
            "overture_type": "segment (roads/rail, lines) or connector "
                             "(intersections, points)",
            "class": "road class (motorway…footway) or rail gauge",
            "connectors": "list of connector GERS ids along each segment — "
                          "the routing graph",
            "speed_limits": "nested speed rules, possibly time-scoped",
        },
        "quirks": _OVERTURE_COMMON + " Connectors carry almost no "
                  "attributes; the graph meaning lives on segments.",
        "joins": "segment.connectors[] = connector.id rebuilds the graph.",
    },
    "overture-places": {
        "fields": {
            "basic_category": "flat category (restaurant, bar…)",
            "confidence": "0-1 — Overture's certainty the place exists",
            "operating_status": "open / closed markers",
        },
        "quirks": _OVERTURE_COMMON + " Compare against the city's "
                  "business-licenses collection for ground truth.",
    },
    "overture-addresses": {
        "fields": {"number": "street number", "street": "street name",
                   "postcode": "ZIP", "unit": "unit where present"},
        "quirks": _OVERTURE_COMMON,
        "joins": "Spatial join to parcels or overture-buildings; "
                 "fuzzy-match street+number against city permit tables.",
    },
    "overture-divisions": {
        "fields": {
            "overture_type": "division (label point) / division_area "
                             "(polygon) / division_boundary (line)",
            "subtype": "country, region, county, locality, neighborhood, "
                       "microhood",
            "population": "on division points where known",
        },
        "quirks": _OVERTURE_COMMON + " The country and region areas are "
                  "bbox clips of the full US/Missouri/Illinois polygons.",
        "joins": "Compare neighborhood areas with the city's neighborhoods "
                 "collection (spatial join).",
    },
    "overture-infrastructure": {
        "fields": {"subtype": "transportation, barrier, transit, power…",
                   "class": "finer class within the subtype"},
        "quirks": _OVERTURE_COMMON,
    },
    "overture-land": {
        "fields": {"subtype": "tree, forest, shrub, grass, sand, rock, "
                              "wetland", "class": "finer class"},
        "quirks": _OVERTURE_COMMON + " 61k of the 64k features are "
                  "individual tree points from OSM.",
        "joins": "Compare tree points with city-trees and "
                 "forest-park-trees (Forestry's inventories).",
    },
    "overture-land-cover": {
        "fields": {"subtype": "forest, shrub, grass, crop, wetland, "
                              "barren, urban"},
        "quirks": _OVERTURE_COMMON + " Derived from ESA WorldCover 10m "
                  "rasters, so polygons are pixel-edged.",
    },
    "overture-land-use": {
        "fields": {"subtype": "park, managed, residential, golf…",
                   "class": "the underlying OSM landuse value"},
        "quirks": _OVERTURE_COMMON,
        "joins": "Contrast with the city's own land-use (Strategic Land "
                 "Use Plan) and zoning collections.",
    },
    "overture-water": {
        "fields": {"subtype": "river, lake, pond, stream, canal, "
                              "human_made (pools)…",
                   "is_intermittent": "seasonal water",
                   "is_salt": "salt water"},
        "quirks": _OVERTURE_COMMON,
    },
})

# Census-family collections share the GEOID quirks; the MOE rules apply
# only to the ACS survey collections (LODES is administrative counts and
# carries no margins — saying otherwise there was just noise).
_CENSUS_COMMON = (
    "Federal or third-party data, not the city's — see the description. "
    "GEOID join keys: a block group id is 12 digits, its tract is the "
    "first 11 (`left(geoid, 11)`), and everything in the city starts "
    "`29510`.")
_ACS_COMMON = (
    " ACS estimates carry `*_moe` margins of error at the 90% "
    "confidence level — at block-group scale the margin often rivals the "
    "estimate, so treat any `*_cv` above 0.30 as unreliable and aggregate "
    "before concluding. Suppressed estimates are NULL (never zero): "
    "exclude them, don't count them. Medians cannot be summed or averaged "
    "into larger areas.")
NOTES.update({
    "acs-block-groups": {
        "fields": {
            "geoid": "12-digit block group GEOID — the family's join key",
            "tract": "11-digit tract GEOID, joins acs-tracts and cdc-places",
            "median_hh_income": "with _moe and _cv companions (B19013)",
            "pct_hh_no_vehicle": "zero-vehicle households, % (B25044)",
            "pct_people_of_color": "100 − pct_white_nh (B03002)",
            "pct_below_poverty": "income-to-poverty ratio < 1.00 (C17002)",
            "pct_rent_burdened": "renters paying 30%+ of income (B25070)",
            "pct_no_internet": "households with no internet (B28002)",
        },
        "quirks": _CENSUS_COMMON + _ACS_COMMON + " 53 of 314 block groups have NULL "
                  "median income (too few sample households). Block groups "
                  "with large group quarters (dorms, prisons) distort "
                  "household rates — check acs-tracts.group_quarters_pop.",
        "claim_checks": [
            f"SELECT 'null-income block groups is no longer 53 of 314' AS drifted\n"
            f"FROM (SELECT count(*) FILTER (median_hh_income IS NULL) AS a, count(*) AS b\n"
            f"      FROM '{BASE}/demographics/acs-block-groups/acs-block-groups.parquet')\n"
            f"WHERE a <> 53 OR b <> 314;"],
        "joins": "Spatially join city points (crime, 311, permits via "
                 "parcels) with ST_Within(pt, geometry), then GROUP BY "
                 "geoid. `tract` joins acs-tracts and cdc-places without "
                 "geometry. lodes-jobs and lodes-commutes share `geoid`. "
                 "Beyond the city: the us-census-catalog registry mirror "
                 "(data.source.coop/portolan-mirrors/us-census-catalog) "
                 "publishes the same ACS indicators for every US block "
                 "group — its block-groups collections share this `geoid`, "
                 "so St. Louis values can be ranked against the metro "
                 "(county prefix `29189`, Illinois side `17163`) or the "
                 "nation. See the demographics group AGENTS.md for a "
                 "validated query.",
        "example": (
            "-- Income quintile vs. car-free households: the equity gradient\n"
            "SELECT income_q, round(avg(pct_hh_no_vehicle), 1) AS pct_no_car\n"
            "FROM (\n"
            "  SELECT ntile(5) OVER (ORDER BY median_hh_income) AS income_q,\n"
            "         pct_hh_no_vehicle\n"
            f"  FROM '{BASE}/demographics/acs-block-groups/acs-block-groups.parquet'\n"
            "  WHERE median_hh_income IS NOT NULL)\n"
            "GROUP BY income_q ORDER BY income_q;"),
    },
    "acs-tracts": {
        "fields": {
            "geoid": "11-digit tract GEOID",
            "pct_uninsured": "no health insurance coverage (B27001)",
            "pct_with_disability": "civilian noninstitutionalized (B18101)",
            "group_quarters_pop": "institutional population flag (B26001)",
            "median_hh_income_black": "race-iterated income (B19013B) — "
                                      "tract is the finest level it exists",
        },
        "quirks": _CENSUS_COMMON + _ACS_COMMON + " This collection exists because these "
                  "tables have no block-group release. Race-iterated "
                  "medians are noisy even at tract level — check the _cv.",
        "joins": "acs-block-groups.tract = geoid; cdc-places.geoid = geoid. "
                 "The us-census-catalog registry mirror's tracts/tract-* "
                 "collections carry the same indicators for all ~85k US "
                 "tracts under the same `geoid` — the national context for "
                 "any city value (demographics group AGENTS.md has a "
                 "validated percentile query).",
    },
    "lodes-jobs": {
        "fields": {
            "geoid": "12-digit block group GEOID",
            "jobs_total": "jobs located here (workplace side, WAC C000)",
            "workers_resident": "employed residents (residence side, RAC)",
            "jobs_earn_low": "≤ $1,250/month; _mid, _high for the rest",
        },
        "quirks": _CENSUS_COMMON + " Administrative counts, not survey "
                  "estimates — no MOEs. Zero-filled: every block group is "
                  "present. jobs_total ≫ workers_resident marks a job "
                  "center whose daytime population dwarfs its census count.",
        "joins": "geoid = acs-block-groups.geoid — divide anything by "
                 "residents + jobs for ambient-population rates. This is "
                 "LODES 2023; the us-census-tiger registry catalog "
                 "(parquetry.geomermaids.com/census/catalog/catalog.json) "
                 "carries a LODES 2024 release and the raw TIGER/Line 2026 "
                 "boundary layers the city catalog does not mirror.",
    },
    "lodes-commutes": {
        "fields": {
            "home_geoid": "where the workers live (12-digit BG)",
            "work_geoid": "where their jobs are (12-digit BG)",
            "jobs": "workers with this home→work pair (S000)",
            "home_in_city": "with work_in_city, splits inbound/outbound/"
                            "internal flows",
        },
        "quirks": _CENSUS_COMMON + " Tabular — join a geoid to "
                  "acs-block-groups for geometry. Includes out-of-state "
                  "residents working in Missouri (Illinois commuters), but "
                  "NOT St. Louis residents working out of state, per the "
                  "LODES file structure.",
        "joins": "home_geoid / work_geoid = acs-block-groups.geoid = "
                 "lodes-jobs.geoid.",
        "example": (
            "-- Where do low-earnings workers employed downtown live?\n"
            "SELECT home_geoid, sum(jobs_earn_low) AS low_wage_workers\n"
            f"FROM '{BASE}/demographics/lodes-commutes/lodes-commutes.parquet'\n"
            "WHERE work_geoid LIKE '295101256%'  -- downtown tracts\n"
            "GROUP BY 1 ORDER BY 2 DESC LIMIT 10;"),
    },
    "holc-redlining": {
        "fields": {
            "grade": "A best / B still desirable / C declining / D "
                     "hazardous (redlined); one polygon is ungraded NULL",
            "label": "area id from the original map sheet (e.g. D4)",
            "fill": "the 1930s map's own hex color for the grade",
        },
        "quirks": "Mapping Inequality (University of Richmond) data, not "
                  "the city's — 1930s HOLC survey polygons, CC BY-NC-SA "
                  "4.0 (non-commercial; the one collection here with a "
                  "restrictive license). Boundaries were hand-drawn on "
                  "1930s street maps: expect slivers against modern "
                  "geographies.",
        "joins": "Spatial: ST_Within(ST_Centroid(bg.geometry), holc"
                 ".geometry) assigns each modern block group its 1930s "
                 "grade for persistence analysis.",
    },
    "cdc-places": {
        "fields": {
            "geoid": "11-digit tract GEOID",
            "foodinsecu": "food insecurity, % of adults (with _lo/_hi "
                          "95% confidence limits)",
            "lacktrpt": "lacked reliable transportation, % of adults",
            "casthma": "current asthma, % of adults",
            "access2": "no health insurance 18-64 — cross-check "
                       "acs-tracts.pct_uninsured",
        },
        "quirks": "CDC model-based small-area estimates, not direct "
                  "measurements of St. Louis residents: use for ranking "
                  "tracts and pattern-finding, not as precise local "
                  "values. Every measure has _lo/_hi 95% confidence "
                  "limits. Measure data years mix 2022 and 2023 (see "
                  "column descriptions).",
        "joins": "geoid = acs-tracts.geoid = acs-block-groups.tract. The "
                 "national tract release this extract comes from is also "
                 "on the registry: us-federal-data/health/places_tract "
                 "(data.source.coop/portolan-mirrors/us-federal-data) — "
                 "same measures, every US tract, for national comparison.",
    },
})


# Documented joins for the tabular collections whose PMTiles are
# join-materialized (kept in sync with tools/make_joined_pmtiles.py JOINS).
from make_joined_pmtiles import JOINS  # noqa: E402


def join_section(coll_id: str) -> list:
    if coll_id not in JOINS:
        return []
    spec = JOINS[coll_id]
    right = spec["right"]
    right_url = f"{BASE}/{coll_rel(right)}/{right}.parquet"
    left_url = f"{BASE}/{coll_rel(coll_id)}/{coll_id}.parquet"
    sql = (
        f"INSTALL spatial; LOAD spatial; INSTALL httpfs; LOAD httpfs;\n"
        f"COPY (\n"
        f"  SELECT {spec['select']}, p.geometry\n"
        f"  FROM '{left_url}' t\n"
        f"  JOIN '{right_url}' p\n"
        f"    ON {spec['on']}\n")
    if spec["mode"] == "aggregate":
        sql += "  GROUP BY p.NHD_NAME, p.geometry\n"
    elif spec["mode"] == "summary":
        sql += f"  GROUP BY {spec['group']}\n"
    sql += f") TO '{coll_id}-geo.parquet' (FORMAT PARQUET, COMPRESSION ZSTD);"
    return [
        "## Reproduce the geometry join",
        "",
        "This collection is published as plain (non-geo) Parquet, exactly as "
        f"the city publishes it; its map layer (`{coll_id}.pmtiles`) is "
        f"materialized by joining to `{right}`. To build your own GeoParquet:",
        "",
        "```sql", sql, "```",
        "",
        "Then convert as needed:",
        "",
        "```bash",
        f"gpio convert geoparquet {coll_id}-geo.parquet {coll_id}-geo-optimized.parquet",
        f"gpio convert geopackage {coll_id}-geo.parquet {coll_id}.gpkg",
        f"gpio convert shapefile {coll_id}-geo.parquet {coll_id}.shp",
        "```",
        "",
    ]


def collection_agents(coll_id: str) -> str:
    src = SOURCES[coll_id]
    coll = json.loads((CATALOG / coll_rel(coll_id) / "collection.json").read_text())
    notes = NOTES.get(coll_id, {})
    desc = DESCRIPTIONS.get(coll_id, {}).get("description", "")
    n = coll.get("table:row_count", "?")
    geom = coll.get("geoparquet:geometry_type")
    geom_list = coll.get("geoparquet:geometry_types")
    if not geom and geom_list:
        geom = "mixed — " + ", ".join(geom_list)
    url = f"{BASE}/{coll_rel(coll_id)}/{coll_id}.parquet"

    out = [f"# AGENTS.md — {src['title']}", ""]
    out += [f"{desc}" if desc else src["title"], ""]
    out += [f"{n:,} rows" .replace(",", " ") if isinstance(n, int) else str(n)]
    out[-1] = (f"{n:,} rows; geometry: {geom} (WGS84 lon/lat unless noted)."
               if geom else f"{n:,} rows; tabular (no geometry).")
    out += ["", "## Access", "", "```sql",
            "INSTALL httpfs; LOAD httpfs;  -- DuckDB",
            f"SELECT * FROM '{url}' LIMIT 5;", "```", ""]
    local_pm = CATALOG / coll_rel(coll_id) / f"{coll_id}.pmtiles"
    if geom and src["type"] == "overture" and not local_pm.exists():
        from sources import OVERTURE_RELEASE, OVERTURE_TILES, \
            OVERTURE_TILES_RELEASE
        out += [f"PMTiles for maps: Overture's own global theme tiles at "
                f"`{OVERTURE_TILES}/{src['theme']}.pmtiles` "
                f"(layers {', '.join('`' + t + '`' for t in src['types'])}), "
                f"styled by `styles/*.json` — `styles/default.json` is the "
                "default. Not clipped to St. Louis: only the Parquet is the "
                f"extract. The tiles are release {OVERTURE_TILES_RELEASE}, "
                f"newer than the {OVERTURE_RELEASE} extract — Overture "
                "removes older tile builds from its bucket.", ""]
    elif geom:
        out += [f"PMTiles for maps: `{BASE}/{coll_rel(coll_id)}/{coll_id}.pmtiles` "
                f"(layer `{coll_id}`), styled by `styles/*.json` — "
                "`styles/default.json` is the default.", ""]
    fields = notes.get("fields")
    if fields:
        out += ["## Key fields", ""]
        out += [f"- `{k}` — {v}" for k, v in fields.items()]
        out += [""]
    out += ["Full schema: `table:columns` in collection.json.", ""]
    if notes.get("quirks"):
        out += ["## Quirks", "", notes["quirks"], ""]
    # Contradiction queries for the hand-written numbers above: each
    # returns rows only when the claim has drifted from the published
    # data. tests/check_published_docs.py runs them in CI.
    for chk in notes.get("claim_checks", []):
        out += ["<!-- claim-check", chk, "-->", ""]
    if notes.get("joins"):
        out += ["## Joins", "", notes["joins"], ""]
    out += join_section(coll_id)
    if notes.get("example"):
        out += ["## Example", "", "```sql", notes["example"], "```", ""]
    rel = coll_rel(coll_id)
    if src["type"] == "overture":
        from sources import OVERTURE_RELEASE, OVERTURE_S3
        out += ["## Links", "",
                f"- [View on the data browser]({BROWSER}/#/{rel}/collection.json) "
                "— map, styles, legends, downloads",
                f"- [Browse on Source Cooperative]({BROWSE}/{rel}/) — rendered "
                "README and file listing",
                f"- [Overture {src['theme']} theme guide]({src['docs']}) "
                "— what the theme models, how Overture builds it, how to "
                "query it",
                ] + [
                f"- [Overture schema reference: {t}]"
                f"(https://docs.overturemaps.org/schema/reference/"
                f"{src['theme']}/{t}/) — every field of the `{t}` feature type"
                for t in src["types"]
                ] + [
                "", "## Provenance", "",
                f"St. Louis-bbox extract of the [Overture Maps Foundation]"
                f"(https://overturemaps.org/) {src['theme']} theme, release "
                f"{OVERTURE_RELEASE} "
                f"(`{OVERTURE_S3}/theme={src['theme']}/`) — **not** City of "
                f"St. Louis data. License: {src['license']} (see "
                "[Overture attribution](https://docs.overturemaps.org/attribution/)). "
                f"Synced {coll.get('updated', '')}.", ""]
        return "\n".join(out)
    if src["type"] == "census":
        from write_metadata import census_source_url
        out += ["## Links", "",
                f"- [View on the data browser]({BROWSER}/#/{rel}/collection.json) "
                "— map, styles, legends, downloads",
                f"- [Browse on Source Cooperative]({BROWSE}/{rel}/) — rendered "
                "README and file listing",
                f"- [{src['attribution']} documentation]({src['docs']})",
                "", "## Provenance", "",
                f"Published by {src['attribution']} — **not** City of "
                f"St. Louis data; St. Louis extract by this mirror. Source: "
                f"{census_source_url(src['dataset'])}. License: "
                f"{src['license']} ({src['license_url']}). "
                f"Synced {coll.get('updated', '')}.", ""]
        return "\n".join(out)
    out += ["## Links", "",
            f"- [View on the data browser]({BROWSER}/#/{rel}/collection.json) "
            "— map, styles, legends, downloads",
            f"- [Browse on Source Cooperative]({BROWSE}/{rel}/) — rendered "
            "README and file listing",
            f"- [Source dataset]({src['portal_page']}) on the City of "
            "St. Louis open data portal",
            "", "## Provenance", "",
            f"Mirror of [{src['title']}]({src['portal_page']}) from the City "
            f"of St. Louis; source: {src.get('service') or src.get('url')}. "
            "No explicit license is published — see the source page. "
            f"Synced {coll.get('updated', '')}.", ""]
    return "\n".join(out)


# Counted rather than stated: the catalog has grown from the original 20.
N_COLLECTIONS = len(list(CATALOG.glob("*/*/collection.json")))
N_TILED = len(list(CATALOG.glob("*/*/*.pmtiles")))
FORMATS = ("GeoParquet and PMTiles" if N_TILED == N_COLLECTIONS
           else f"GeoParquet, {N_TILED} of them also as PMTiles")

# Counts the root AGENTS quotes, computed from the built catalog at
# generation time so they cannot drift from the data.
def _row_count(coll_id: str) -> int:
    f = CATALOG / coll_rel(coll_id) / "collection.json"
    return json.loads(f.read_text()).get("table:row_count")


def _count(sql: str) -> int:
    import subprocess
    out = subprocess.run(["duckdb", "-noheader", "-list", "-c", sql],
                         capture_output=True, text=True)
    return int(out.stdout.strip())


_PARCELS_N = _row_count("parcels")
_311_NULL_GEOM = _count(
    f"SELECT count(*) FROM '{CATALOG}/government/csb-311-requests/"
    "csb-311-requests.parquet' WHERE geometry IS NULL")

ROOT_AGENTS = f"""# AGENTS.md — City of St. Louis Open Data (Cloud-Native Mirror)

{N_COLLECTIONS} collections mirrored from the [City of St. Louis open data
portal](https://www.stlouis-mo.gov/data/) as {FORMATS}. Everything is
range-readable over HTTPS — no download needed.

## Access pattern

```sql
INSTALL httpfs; LOAD httpfs; INSTALL spatial; LOAD spatial;  -- DuckDB
SELECT * FROM '{BASE}/urban-development-and-planning/parcels/parcels.parquet' LIMIT 5;
```

Catalog root: `{BASE}/catalog.json`. Every collection has its own
AGENTS.md with fields, quirks, and joins.

## The join graph

`parcels` is the hub ({_PARCELS_N:,} rows):

- `property-sales.AsrParcelId` = `parcels.ParcelId`
- `lra-property.Handle` / `tax-abated-parcels.HANDLE` = `parcels.HANDLE`
- `parcels.NBRHD` = `neighborhoods.NHD_NUM` = `csb-311-requests.NEIGHBORHOOD`
- `parcels.WARD` = `wards.DISTRICT`; spatial joins work for everything else

## Read this first

- All geometry is WGS84 lon/lat (EPSG:4326).
- `csb-311-requests` has {_311_NULL_GEOM:,} rows with NULL geometry — table counts ≠ map counts.
- Access-style booleans appear as 0/-1 (e.g. `parcels.VacantLot`: -1 = vacant).
- No explicit data license is published by the city; each collection's
  `rel: license` link points at its portal page.
- The 10 `overture-*` collections are NOT city data: they are St. Louis
  bbox extracts of Overture Maps Foundation global datasets (keyword
  `overture`), included to show the catalog blending in outside data. Their
  PMTiles are Overture's own global theme tiles, not files in this catalog
  (except `overture-addresses`, tiled locally — the global addresses
  tileset has no St. Louis coverage).
- The 6 `demographics/` collections are NOT city data either: ACS 2020-2024
  (with margins of error — read a block group's `*_cv` before trusting it),
  LODES 2023 jobs, 1930s HOLC redlining grades (CC BY-NC-SA — the one
  non-commercial license here), and CDC PLACES modeled health estimates.
  GEOIDs join them to each other; spatial joins tie them to everything
  else. The demographics group AGENTS.md has worked cross-dataset queries.
- The catalog is a mirror, not an official city service. `updated` on each
  object is the sync time.

## Beyond the city line: the Portolan registry

St. Louis data stops at the city boundary (FIPS `29510` — the city is its
own county-equivalent). Three other catalogs on the
[Portolan registry](https://github.com/portolan-sdi/portolan-registry) pick
up where it stops, over the same join keys:

- **[US Census demographics](https://data.source.coop/portolan-mirrors/us-census-catalog/catalog.json)**
  (`portolan-mirrors/us-census-catalog`) — the same curated ACS indicators
  as `demographics/` for every US block group, tract, county, state, ZCTA
  and place. Shares `geoid` with the demographics collections: prefix
  `29510` is this city, `29189` is St. Louis County, `17163` is St. Clair
  County on the Illinois side.
- **[US Census TIGER/Line](https://parquetry.geomermaids.com/census/catalog/catalog.json)**
  (`us-census-tiger`) — the raw TIGER 2026 boundary layers this catalog
  does not mirror (county subdivisions, school and legislative districts),
  plus ACS 2024 and LODES 2024 releases.
- **[US Federal Data](https://data.source.coop/portolan-mirrors/us-federal-data/catalog.json)**
  (`portolan-mirrors/us-federal-data`) — county-keyed federal datasets
  where `county_geoid = '29510'` selects the city: FEMA disaster
  declarations, QCEW employment and wages by industry, BEA regional
  accounts, IPEDS colleges, USACE port tonnage, CDC PLACES nationwide.

The demographics group
[AGENTS.md]({BASE}/demographics/AGENTS.md) ends with validated queries
joining this catalog to those three.
"""


# Worked cross-dataset queries for the demographics group AGENTS.md. Every
# query below was run against the built catalog and the result lines are the
# actual output — if a sync changes them materially, re-run and update.
DEMOGRAPHICS_ANALYSIS = f"""## Cross-dataset analysis

The point of this group: census context turns the city's own data into
answers about equity. Every query below runs as-is in DuckDB and was
validated against the published files. Two ground rules first:

- **Distances**: geometry is WGS84 lon/lat. DuckDB's `ST_Distance_Sphere`
  reads coordinates in the wrong axis order for these files (it treated a
  longitude step as latitude in testing), so for meters, transform to UTM
  15N first: `ST_Transform(geom, 'EPSG:4326', 'EPSG:26915', always_xy :=
  true)` — then `ST_Distance`/`ST_DWithin` are in meters.
- **Reliability**: ACS block-group estimates are noisy. Check `*_cv`
  (over 0.30 = unreliable) before leaning on any single block group;
  quintile/grade aggregates like the ones below are the safe pattern.

### 1. Is the LRA land bank racially and economically concentrated?

```sql
INSTALL spatial; LOAD spatial; INSTALL httpfs; LOAD httpfs;
WITH lra AS (
  SELECT ST_Centroid(geometry) AS pt
  FROM '{BASE}/housing/lra-property/lra-property.parquet'
  WHERE geometry IS NOT NULL),
bg AS (
  SELECT geoid, geometry, population, pct_black, median_hh_income,
         ntile(5) OVER (ORDER BY median_hh_income) AS income_q
  FROM '{BASE}/demographics/acs-block-groups/acs-block-groups.parquet'
  WHERE median_hh_income IS NOT NULL AND population > 0),
counts AS (
  SELECT bg.geoid, any_value(bg.income_q) AS income_q,
         any_value(bg.pct_black) AS pct_black,
         any_value(bg.population) AS population, count(lra.pt) AS n
  FROM bg LEFT JOIN lra ON ST_Within(lra.pt, bg.geometry)
  GROUP BY bg.geoid)
SELECT income_q AS income_quintile,
       round(avg(pct_black), 1) AS avg_pct_black,
       sum(n) AS lra_parcels,
       round(1000.0 * sum(n) / sum(population), 1) AS lra_per_1000_residents
FROM counts GROUP BY 1 ORDER BY 1;
-- 2026-08 sync: quintile 1 (avg 75.6% Black) holds 117.1 LRA parcels per
-- 1,000 residents; quintile 5 (15.6% Black) holds 1.1 — a 100x gradient.
```

### 2. Does 311 response time track income?

```sql
INSTALL spatial; LOAD spatial; INSTALL httpfs; LOAD httpfs;
WITH bg AS (
  SELECT geoid, geometry, median_hh_income,
         ntile(5) OVER (ORDER BY median_hh_income) AS income_q
  FROM '{BASE}/demographics/acs-block-groups/acs-block-groups.parquet'
  WHERE median_hh_income IS NOT NULL),
req AS (
  SELECT geometry,
         date_diff('day', DATETIMEINIT, DATETIMECLOSED) AS days_to_close
  FROM '{BASE}/government/csb-311-requests/csb-311-requests.parquet'
  WHERE geometry IS NOT NULL AND DATETIMECLOSED IS NOT NULL
    AND DATETIMEINIT >= TIMESTAMP '2023-01-01'
    AND "GROUP" = 'Trash/Debris/Green Waste')
SELECT bg.income_q, count(*) AS requests,
       round(median(req.days_to_close), 1) AS median_days,
       round(avg(req.days_to_close), 1) AS avg_days
FROM req JOIN bg ON ST_Within(req.geometry, bg.geometry)
GROUP BY 1 ORDER BY 1;
-- 2026-08 sync: the median is 3 days in every quintile — but the mean runs
-- 17.2 days (poorest) to 10.6 (richest). Typical service is equal; the
-- long tail of unresolved cases concentrates in poor block groups. Always
-- control for request category: the mix differs by neighborhood.
```

### 3. Where do building permits go?

```sql
INSTALL spatial; LOAD spatial; INSTALL httpfs; LOAD httpfs;
WITH bg AS (
  SELECT geoid, geometry, housing_units, median_hh_income,
         ntile(5) OVER (ORDER BY median_hh_income) AS income_q
  FROM '{BASE}/demographics/acs-block-groups/acs-block-groups.parquet'
  WHERE median_hh_income IS NOT NULL AND housing_units > 0),
located AS (
  SELECT ST_Centroid(par.geometry) AS pt,
         try_cast(pm.ESTPROJECTCOST AS DOUBLE) AS cost
  FROM '{BASE}/housing/electrical-permits/electrical-permits.parquet' pm
  JOIN '{BASE}/urban-development-and-planning/parcels/parcels.parquet' par
    ON pm.HANDLE = par.HANDLE
  WHERE try_cast(pm.APPDATE AS TIMESTAMP) >= TIMESTAMP '2020-01-01'
    AND try_cast(pm.ESTPROJECTCOST AS DOUBLE) > 0
    AND par.geometry IS NOT NULL),
per_bg AS (
  SELECT bg.geoid, any_value(bg.income_q) AS income_q,
         any_value(bg.housing_units) AS housing_units,
         count(l.pt) AS permits, coalesce(sum(l.cost), 0) AS invested
  FROM bg LEFT JOIN located l ON ST_Within(l.pt, bg.geometry)
  GROUP BY bg.geoid)
SELECT income_q, sum(permits) AS permits,
       round(sum(invested) / 1e6, 1) AS total_millions,
       round(sum(invested) / sum(housing_units)) AS dollars_per_unit
FROM per_bg GROUP BY 1 ORDER BY 1;
-- 2026-08 sync: 6,170 electrical permits since 2020 in the poorest
-- quintile vs 16,431 in the fourth. Dollar totals are lumpier — one
-- hospital project outweighs a neighborhood — so read counts, not dollars,
-- as the disinvestment signal. Same pattern works for plumbing-permits,
-- mechanical-permits, occupancy-permits.
```

### 4. How far are car-free households from food stores?

```sql
INSTALL spatial; LOAD spatial; INSTALL httpfs; LOAD httpfs;
WITH stores AS (
  SELECT ST_Transform(geometry, 'EPSG:4326', 'EPSG:26915',
                      always_xy := true) AS g
  FROM '{BASE}/business-and-industry/overture-places/overture-places.parquet'
  WHERE basic_category = 'food_and_beverage_store'),
bg AS (
  SELECT geoid, households, pct_hh_no_vehicle,
         ST_Transform(ST_Centroid(geometry), 'EPSG:4326', 'EPSG:26915',
                      always_xy := true) AS c
  FROM '{BASE}/demographics/acs-block-groups/acs-block-groups.parquet'
  WHERE households > 0 AND pct_hh_no_vehicle IS NOT NULL),
nearest AS (
  SELECT bg.geoid, any_value(bg.pct_hh_no_vehicle) AS no_veh,
         min(ST_Distance(bg.c, s.g)) AS dist_m
  FROM bg CROSS JOIN stores s GROUP BY bg.geoid)
SELECT CASE WHEN no_veh >= 20 THEN '20%+ car-free' ELSE 'under 20%' END
         AS bucket,
       count(*) AS bgs,
       round(median(dist_m)) AS median_m_to_food_store,
       round(100.0 * count(*) FILTER (WHERE dist_m <= 400) / count(*), 1)
         AS pct_within_400m
FROM nearest GROUP BY 1 ORDER BY 1;
-- 2026-08 sync: car-free-heavy block groups sit slightly CLOSER to food
-- stores (median 339 m vs 379 m) — car-freeness tracks density. Caveat:
-- Overture's category lumps corner stores with supermarkets, so this
-- measures proximity to any food retail, not to a full grocery.
```

### 5. Do the 1930s redlining grades still predict outcomes?

```sql
INSTALL spatial; LOAD spatial; INSTALL httpfs; LOAD httpfs;
SELECT h.grade,
       count(*) AS block_groups,
       round(avg(bg.median_hh_income)) AS avg_median_income,
       round(avg(bg.median_home_value)) AS avg_home_value,
       round(avg(bg.pct_vacant_units), 1) AS avg_pct_vacant
FROM '{BASE}/demographics/acs-block-groups/acs-block-groups.parquet' bg
JOIN '{BASE}/demographics/holc-redlining/holc-redlining.parquet' h
  ON ST_Within(ST_Centroid(bg.geometry), h.geometry)
WHERE h.grade IS NOT NULL
GROUP BY 1 ORDER BY 1;
-- 2026-08 sync: A-graded areas average $81,467 median income today,
-- D-graded $54,155 — nine decades after the maps were drawn. ACS vacancy
-- runs 7.7% (A) to 21.7% (C). D's home values are pulled up by
-- now-gentrified downtown-adjacent areas — worth its own follow-up query.
```

### 6. Crime rates without the daytime-population lie

```sql
INSTALL spatial; LOAD spatial; INSTALL httpfs; LOAD httpfs;
WITH cr AS (
  SELECT geometry
  FROM '{BASE}/law-safety-and-justice/crime/crime.parquet'
  WHERE geometry IS NOT NULL AND CrimeAgainst = 'Person'),
bg AS (
  SELECT a.geoid, a.geometry, a.population, j.jobs_total
  FROM '{BASE}/demographics/acs-block-groups/acs-block-groups.parquet' a
  JOIN '{BASE}/demographics/lodes-jobs/lodes-jobs.parquet' j USING (geoid)),
counts AS (
  SELECT bg.geoid, any_value(bg.population) AS pop,
         any_value(bg.jobs_total) AS jobs, count(cr.geometry) AS crimes
  FROM bg LEFT JOIN cr ON ST_Within(cr.geometry, bg.geometry)
  GROUP BY bg.geoid)
SELECT geoid, crimes, pop, jobs,
       round(1000.0 * crimes / nullif(pop, 0)) AS per_1000_residents,
       round(1000.0 * crimes / (pop + jobs)) AS per_1000_ambient
FROM counts
ORDER BY per_1000_residents DESC NULLS LAST LIMIT 8;
-- 2026-08 sync: block group 295101270002 (341 residents, 2,759 jobs)
-- drops from 1,261 crimes per 1,000 residents to 139 per 1,000 ambient
-- population — a 9x correction. Per-capita crime maps overstate job
-- centers; LODES is the fix.
```

### 7. The city against the nation — other registry catalogs

City data stops at the city line; three
[Portolan registry](https://github.com/portolan-sdi/portolan-registry)
catalogs continue past it on the same keys (see the root AGENTS.md).
The same `geoid` columns index the national
[us-census-catalog](https://data.source.coop/portolan-mirrors/us-census-catalog/catalog.json)
mirror, so any city indicator can be placed in the national distribution:

```sql
INSTALL httpfs; LOAD httpfs;
WITH nation AS (
  SELECT geoid, median_hh_income,
         percent_rank() OVER (ORDER BY median_hh_income) AS natl_pctl
  FROM 'https://data.source.coop/portolan-mirrors/us-census-catalog/tracts/tract-income/tract-income.parquet'
  WHERE median_hh_income IS NOT NULL)
SELECT count(*) AS stl_tracts,
       round(100 * avg(natl_pctl), 1) AS mean_natl_percentile,
       round(100 * quantile_cont(natl_pctl, 0.5), 1) AS median_natl_percentile,
       count(*) FILTER (natl_pctl < 0.10) AS tracts_in_bottom_decile
FROM nation WHERE geoid LIKE '29510%';
-- Against that mirror's ACS 2020-2024 release: the median St. Louis tract
-- sits at the 17th national income percentile, 38 of 103 tracts are in the
-- bottom decile — and the same file puts St. Louis County (prefix 29189)
-- at a median income 60% above the city's. Swap in tract-wellbeing or
-- tract-housing for the same comparison on health or rent.
```

County-keyed federal data joins on `county_geoid = '29510'` — the city's
own FIPS, since it sits in no county. From
[us-federal-data](https://data.source.coop/portolan-mirrors/us-federal-data/catalog.json),
the employment base behind the LODES job counts:

```sql
INSTALL httpfs; LOAD httpfs;
SELECT industry_title, employment, avg_annual_pay
FROM 'https://data.source.coop/portolan-mirrors/us-federal-data/economy/qcew_county/year=2025/qcew_county.parquet'
WHERE geoid = '29510' AND own_code = 5 AND agglvl_code = 74
ORDER BY employment DESC NULLS LAST LIMIT 5;
-- QCEW 2025 (private, county x NAICS sector): health care and social
-- assistance is the city's dominant private industry at 55k jobs paying
-- $83k on average; accommodation/food serves 18k jobs at $33k. Also
-- county-keyed there: FEMA disaster declarations (the flood history
-- behind the floodplain collection), BEA regional accounts, IPEDS
-- colleges, USACE port tonnage, and the national CDC PLACES release this
-- group's cdc-places was extracted from.
```

Other angles these collections support: 311 reporting rate vs
`pct_no_internet` (digital-divide bias in complaint data), commute-flow
maps from `lodes-commutes` joined to block-group geometry, CDC PLACES
`lacktrpt`/`foodinsecu` against transit and vacancy layers, and
`acs-tracts.pct_uninsured` against `cdc-places.access2` (survey vs model
on the same question).
"""


def group_agents(group: str) -> str:
    from sources import GROUPS, GROUP_TITLES
    lines = [f"# AGENTS.md — {GROUP_TITLES[group]}", "",
             f"Department sub-catalog with {len(GROUPS[group])} collections. "
             "Access pattern for each:", "", "```sql",
             "INSTALL httpfs; LOAD httpfs;  -- DuckDB"]
    for cid in GROUPS[group]:
        lines.append(f"-- {SOURCES[cid]['title']}")
        lines.append(f"SELECT * FROM '{BASE}/{group}/{cid}/{cid}.parquet' LIMIT 5;")
    lines += ["```", "",
              "Each collection has its own AGENTS.md with fields, quirks, "
              "and joins. Root catalog: "
              f"`{BASE}/catalog.json`.", ""]
    if group == "demographics":
        lines += [DEMOGRAPHICS_ANALYSIS]
    return "\n".join(lines)


def main() -> None:
    from sources import GROUPS
    (CATALOG / "AGENTS.md").write_text(ROOT_AGENTS)
    print("✓ catalog AGENTS.md")
    for group in GROUPS:
        if (CATALOG / group / "catalog.json").exists():
            (CATALOG / group / "AGENTS.md").write_text(group_agents(group))
    print("✓ group AGENTS.md x13")
    for coll_id in SOURCES:
        d = CATALOG / coll_rel(coll_id)
        if not (d / "collection.json").exists():
            continue
        (d / "AGENTS.md").write_text(collection_agents(coll_id))
        print(f"✓ {coll_id}")


if __name__ == "__main__":
    main()
