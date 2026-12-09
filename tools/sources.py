#!/usr/bin/env python3
"""Source of truth for the St. Louis County catalog.

What each collection is, where it came from, and how it was fetched.
Change things here, then re-run assemble -> add -> styles -> finalize.

Two ingest routes, because the County serves its data from two hosts:

  "hub"  - the ArcGIS Hub download API on gis.stlouiscountymo.gov. Used for
           layers whose service lives on maps.stlouisco.com, which sits
           behind a Cloudflare bot challenge that returns HTTP 403 to every
           automated client. The Hub download API is the publisher's own
           designated open-data distribution channel and is not challenged.
           Cost: the Hub reprojects to WGS84, so the native State Plane
           coordinates are NOT recoverable through this route.

  "agol"  - the ArcGIS Online hosted service on services2.arcgis.com. Not
            challenged, and `outSR` preserves the native CRS
            (ESRI:102696, NAD83 / Missouri East, US feet).

  "hub-shp" - the same Hub download API, but the shapefile export rather
            than GeoJSON. Two layers need this because the county's GeoJSON
            export of them is broken (see each collection's notes): the
            zoning layer's GeoJSON coordinates land off the Oregon coast,
            and the ESN layer's GeoJSON strips the attributes from 1,208 of
            its 1,359 rows and mangles their coordinates. The shapefile
            export of zoning is correct. For ESN the shapefile is the better
            of two bad exports: it carries correct coordinates and correct
            attributes on the same row, which the GeoJSON never does, but
            1,057 of its 1,208 records have no geometry at all, so the
            collection keeps the 151 records that have both.
"""

PORTAL = "https://gis.stlouiscountymo.gov/datasets/"
HUB_DL = "https://gis.stlouiscountymo.gov/api/download/v1/items"
AGOL = "https://services2.arcgis.com/w657bnjzrjguNyOy/arcgis/rest/services"

# The County's Hub site and the DCAT feed every record below came from.
HUB_SITE = "https://gis.stlouiscountymo.gov"
DCAT_FEED = "https://gis.stlouiscountymo.gov/api/feed/dcat-us/1.1.json"

# Native CRS of the County's GIS, for the layers where we still have it.
NATIVE_CRS = "ESRI:102696"  # NAD83 / Missouri East (US survey feet)

SOURCES = {
    # ---- Urban Planning -------------------------------------------------
    "county-boundary": {
        "title": "County Boundary",
        "route": "hub",
        "item": "0bd20b07a1af4891ac4edb91dde708ed",
        "sublayer": 0,
        "service": "https://maps.stlouisco.com/hosting/rest/services/Maps/County_Boundary/MapServer",
        "department": "St. Louis County GIS Service Center",
        "features": 1,
        # Attested: DCAT feed description for this dataset.
        "description": "The outer boundary of St. Louis County, Missouri, as "
                       "one polygon.",
    },
    "municipal-boundaries": {
        "title": "Municipal Boundaries",
        "route": "hub",
        "item": "2273a9e78bae4b94a2a1e6bf67e375e1",
        "sublayer": 10,
        "service": "https://maps.stlouisco.com/hosting/rest/services/Maps/AGS_Jurisdictions/MapServer/10",
        "department": "St. Louis County GIS Service Center",
        "features": 126,
        "description": "Municipal boundaries within St. Louis County, "
                       "Missouri. Polygons tagged `UNINCORPORATED` are the "
                       "parts of the county that belong to no municipality "
                       "and are governed directly by the County.",
    },
    "zoning": {
        "title": "Zoning in Unincorporated Areas",
        "route": "hub-shp",
        # The shapefile's .prj claims State Plane but the coordinates are
        # Web Mercator; the conversion overrides the source CRS.
        "shp_src_srs": "EPSG:3857",
        "shp_name": "Zoning",
        "item": "96445a00a5d84419b8f0034568570523",
        "sublayer": 3,
        "service": "https://maps.stlouisco.com/hosting/rest/services/Maps/AGS_Zoning/MapServer/3",
        "department": "St. Louis County GIS Service Center",
        "features": 2605,
        "description": "Zoning district boundaries in unincorporated St. "
                       "Louis County, Missouri. Incorporated municipalities "
                       "set their own zoning and are not covered here.",
    },
    # ---- County Services ------------------------------------------------
    "zip-codes": {
        "title": "ZIP Codes",
        "route": "agol",
        "service_name": "ZipCodes_StLouisCounty",
        "item": "b61bcc91cd56493abf220b5b6834637f",
        "department": "St. Louis County GIS Service Center",
        "features": 51,
        "description": "ZIP code areas covering St. Louis County, Missouri.",
    },
    "council-districts": {
        "title": "County Council Districts (2022 Plan)",
        "route": "agol",
        "service_name": "Council_District_Plan_2022",
        "item": "3f19780f807443d490f94ab71d6c4f82",
        "department": "St. Louis County GIS Service Center",
        "features": 7,
        "description": "The seven St. Louis County Council districts as "
                       "adopted in the 2022 redistricting plan.",
    },
    "tax-code-boundaries": {
        "title": "Tax Code Boundaries",
        "route": "hub",
        "item": "e29e81a922e6419abdcfa2c3300f03f3",
        "sublayer": 3,
        "service": "https://maps.stlouisco.com/hosting/rest/services/Maps/TaxCodes/MapServer",
        "department": "St. Louis County GIS Service Center",
        "features": 126,
        "description": "Tax code areas in St. Louis County, Missouri. A tax "
                       "code is the combination of taxing districts that "
                       "applies to a property.",
    },
    # ---- Natural Disaster and Environmental -----------------------------
    "flood-hazard": {
        "title": "FEMA Flood Hazard Areas",
        "route": "hub",
        "item": "96445a00a5d84419b8f0034568570523",
        "sublayer": "1+2",  # merged; see processing notes
        "service": "https://maps.stlouisco.com/hosting/rest/services/Maps/AGS_Zoning/MapServer",
        "department": "St. Louis County GIS Service Center",
        "features": 4120,
        "description": "FEMA flood hazard areas in St. Louis County, "
                       "Missouri, from the county's adopted Flood Insurance "
                       "Rate Map: Special Flood Hazard Areas subject to a 1% "
                       "annual chance of flooding, areas of 0.2% annual "
                       "chance, and the regulatory floodway.",
    },
    # ---- Parks ----------------------------------------------------------
    "county-parks": {
        "title": "County Park Boundaries",
        "route": "agol",
        "service_name": "Park_Boundaries",
        "item": "70f4bbc659ce410794d55f127e087fee",
        "department": "St. Louis County Parks and Recreation",
        "features": 70,
        "description": "Boundaries of the parks operated by St. Louis County "
                       "Parks and Recreation.",
    },
    # ---- Emergency Communications ---------------------------------------
    "esn-boundaries": {
        "title": "Emergency Service Number (ESN) Boundaries",
        "route": "hub-shp",
        "shp_name": "ESN_Boundaries",
        "item": "ccf15b92ade24e72b8dbdc249e053471",
        "sublayer": 1,
        "service": "https://maps.stlouisco.com/hosting/rest/services/EmergencyCommunications/Emergency_Communications_Public/FeatureServer/1",
        "department": "St. Louis County Emergency Communications",
        "features": 151,
        "description": "Emergency Service Number boundaries within St. Louis "
                       "County, Missouri. Each polygon records which "
                       "municipality, police agency, fire district, EMS "
                       "provider and PSAP (public safety answering point) "
                       "serve it, so a 911 call from that area routes "
                       "correctly.",
    },
    "fire-districts": {
        "title": "Fire Districts",
        "route": "agol",
        "service_name": "STLCO_Fire_Dist",
        "item": "467a7d2cbf1d4975b59816c0e7aa5e36",
        "department": "St. Louis County GIS Service Center",
        "features": 60,
        "description": "Fire protection service areas within St. Louis "
                       "County, Missouri.",
    },
    # ---- Police ---------------------------------------------------------
    "police-departments": {
        "title": "Police Departments",
        "route": "agol",
        "service_name": "alldepartments_2024",
        "item": "46082313fbdc4be6a988496dbb43daec",
        "department": "St. Louis County Police Department",
        "features": 103,
        "description": "Police department jurisdictions across St. Louis "
                       "County, Missouri, with the contact details the "
                       "County publishes for each agency.",
    },
    "patrol-areas": {
        "title": "County Police Patrol Areas",
        "route": "agol",
        "service_name": "SLCPD_Patrol_Areas",
        "item": "541e375cec124c1893d26fb66c70893f",
        "department": "St. Louis County Police Department",
        "features": 8,
        "description": "Patrol areas of the St. Louis County Police "
                       "Department, by precinct.",
    },
    # ---- Transportation -------------------------------------------------
    "streets": {
        "title": "Street Centerlines",
        "route": "hub",
        "item": "7bdfd2d7880c4a52b765cc1e7192cee8",
        "sublayer": 1,
        "service": "https://maps.stlouisco.com/hosting/rest/services/Maps/StreetsCenterlines/MapServer/1",
        "department": "St. Louis County GIS Service Center",
        "features": 81361,
        "description": "Street centerlines with address ranges within St. "
                       "Louis County and St. Louis City, Missouri. The "
                       "County maintains this file for the whole "
                       "metropolitan core, so it reaches beyond the county "
                       "line - see `COUNTYLEFT` and `COUNTYRIGHT`.",
    },
}

# The County's own topic vocabulary, taken from the keywords on its Hub
# records. Not a taxonomy we invented.
GROUPS = {
    "urban-planning": ["county-boundary", "municipal-boundaries", "zoning"],
    "county-services": ["zip-codes", "council-districts", "tax-code-boundaries"],
    "natural-disaster-and-environmental": ["flood-hazard"],
    "parks": ["county-parks"],
    "emergency-communications": ["esn-boundaries", "fire-districts"],
    "police": ["police-departments", "patrol-areas"],
    "transportation": ["streets"],
}

GROUP_TITLES = {
    "urban-planning": "Urban Planning",
    "county-services": "County Services",
    "natural-disaster-and-environmental": "Natural Disaster and Environmental",
    "parks": "Parks",
    "emergency-communications": "Emergency Communications",
    "police": "Police",
    "transportation": "Transportation",
}

GROUP_CAPTIONS = {
    "urban-planning": "Boundaries, municipalities, zoning districts",
    "county-services": "Service areas, council districts, tax codes, ZIP codes",
    "natural-disaster-and-environmental": "Flood hazard and floodway",
    "parks": "County parks and recreation land",
    "emergency-communications": "911 routing, fire districts, dispatch",
    "police": "Jurisdictions, precincts, patrol areas",
    "transportation": "Street centerlines and address ranges",
}

GROUP_OF = {cid: g for g, cids in GROUPS.items() for cid in cids}


def coll_rel(cid: str) -> str:
    """Path of a collection relative to the catalog root."""
    return f"{GROUP_OF[cid]}/{cid}"


def portal_page(cid: str) -> str:
    """The County's Hub dataset page for a collection."""
    s = SOURCES[cid]
    sub = s.get("sublayer")
    if s["route"] == "agol":
        sub = 0  # hosted services expose a single layer 0
    if isinstance(sub, int):
        return f"{PORTAL}{s['item']}_{sub}"
    # Merged collections have no single sublayer page; link the item.
    return f"{PORTAL}{s['item']}"
