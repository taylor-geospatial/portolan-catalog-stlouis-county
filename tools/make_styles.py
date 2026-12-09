#!/usr/bin/env python3
"""Generate MapLibre styles for every collection.

Forked from the City of St. Louis catalog's make_styles.py: the helpers,
and in particular the legend mechanism, are that file's. The palette and
every style definition are the county's own.

Two rules carried over, both load-bearing:

1. portolan-browser derives a legend ONLY from a `fill` layer whose
   `fill-color` is a `match` or `step` expression. Line and symbol layers
   yield nothing. So a data-driven style on a line collection (streets)
   leads with an inert `fill-opacity: 0` legend layer - `style(...,
   legend=EXPR)` does that.
2. Styles whose colors are arbitrary (repeating sets that only tell
   neighbours apart) pass `no_legend=True`. A legend of 87 municipality
   swatches tells a reader nothing.

Every `match` branch below was checked against the published parquet. The
counts in the descriptions are derived - see each collection's AGENTS.md
for the query.

Palette note: the sibling City catalog is built on a blue base
(#1e526b). This catalog deliberately uses a warm earth / plum / teal
family so the two do not read as one dataset in a card grid.

Usage: python3 tools/make_styles.py
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from sources import coll_rel

ROOT = Path(__file__).resolve().parent.parent
CATALOG = ROOT / "catalog"
STAGING = ROOT / "staging"

# Public glyph source, matching the CARTO basemaps the browser ships with, so
# label layers render the same standalone as they do in the browser.
GLYPHS = "https://tiles.basemaps.cartocdn.com/fonts/{fontstack}/{range}.pbf"

# City palette, sampled from stlouis-mo.gov
TERRA = "#8c4a2f"
RUST = "#a63d2f"
PLUM = "#6b3d6b"
TEAL = "#2f6b6b"
OLIVE = "#6b7a2f"
GOLD = "#c98b1b"
SAND = "#e0c9a6"
SLATE = "#4a5568"
INK = "#1A1A1A"
GRAY = "#9aa3a8"
LIGHT = "#e6ded2"

# Categorical ramp, warm-first so it reads apart from the City catalog.
CAT = [TERRA, TEAL, PLUM, OLIVE, GOLD, RUST, "#3f6f8f", "#8f5f3f",
       "#5f7f5f", "#8f3f5f", "#2f5f4f", "#7f6f2f"]
# Softer fills for polygon choropleths.
POLY = ["#d9a67e", "#8fb8b8", "#b396b3", "#b8c08a", "#e8cf9a", "#d19a90",
        "#9ab4c8", "#c4a98f", "#a8bfa0", "#c99aa8", "#8fb3a6", "#bfb48a"]
# Saturated set for small-n categorical layers.
BOLD = [TERRA, TEAL, PLUM, OLIVE, GOLD, RUST, "#36607d", "#7d4a36"]

def repeat_fill(prop_num_expr, n=10):
    """Repeating color sets keyed on a numeric expression modulo n."""
    expr = ["match", ["%", prop_num_expr, n]]
    for i in range(n):
        expr += [i, POLY[i % len(POLY)]]
    expr.append(GRAY)
    return expr


def match(prop, mapping, fallback=GRAY):
    expr = ["match", ["get", prop]]
    for k, v in mapping.items():
        expr += [k, v]
    expr.append(fallback)
    return expr


def step(prop, base, stops, to_number=False):
    """stops: flat [threshold, color, ...] applied at >= threshold."""
    inp = ["to-number", ["get", prop]] if to_number else ["get", prop]
    expr = ["step", inp, base]
    for i in range(0, len(stops), 2):
        expr += [stops[i], stops[i + 1]]
    return expr


def style(coll_id, name, description, layers, legend=None, no_legend=False):
    """no_legend marks styles whose colors are deliberately arbitrary
    (repeating sets to tell neighbors apart) — nothing to put in a legend."""
    if legend is not None:
        layers = [{
            "id": f"{coll_id}-legend",
            "type": "fill",
            "source": "data",
            "source-layer": coll_id,
            "paint": {"fill-color": legend, "fill-opacity": 0},
        }] + layers
    meta = {"description": description}
    if no_legend:
        meta["legend"] = "none"
    obj = {
        "version": 8,
        "name": name,
        "metadata": meta,
        "sources": {"data": {"type": "vector",
                             "url": f"pmtiles://../{coll_id}.pmtiles"}},
        "layers": layers,
    }
    # A symbol layer draws nothing without a glyph source. The browser inherits
    # one from whichever basemap is loaded, but a style asset should also
    # render on its own (thumbnails, any other client), so name one.
    if any(l["type"] == "symbol" for l in layers):
        obj["glyphs"] = GLYPHS
    return obj


def fill(coll_id, color, opacity=0.55, outline=INK, lid="fill"):
    return {"id": lid, "type": "fill", "source": "data", "source-layer": coll_id,
            "paint": {"fill-color": color, "fill-opacity": opacity,
                      "fill-outline-color": outline}}


def line(coll_id, color, width=1.5, lid="line", dash=None, opacity=1.0):
    paint = {"line-color": color, "line-width": width, "line-opacity": opacity}
    if dash:
        paint["line-dasharray"] = dash
    return {"id": lid, "type": "line", "source": "data", "source-layer": coll_id,
            "paint": paint}


def circle(coll_id, color, radius=3, lid="circle", opacity=0.85, stroke=None):
    paint = {"circle-color": color, "circle-radius": radius,
             "circle-opacity": opacity}
    if stroke:
        paint["circle-stroke-color"] = stroke
        paint["circle-stroke-width"] = 0.5
    return {"id": lid, "type": "circle", "source": "data",
            "source-layer": coll_id, "paint": paint}


def label(coll_id, prop, size=11, minzoom=10):
    return {"id": "labels", "type": "symbol", "source": "data",
            "source-layer": coll_id, "minzoom": minzoom,
            "layout": {"text-field": ["get", prop],
                       "text-font": ["Noto Sans Regular"],
                       "text-size": size, "text-max-width": 9},
            "paint": {"text-color": INK, "text-halo-color": "#FFFFFF",
                      "text-halo-width": 1.2}}


def zoom_radius(base):
    return ["interpolate", ["linear"], ["zoom"],
            10, base * 0.4, 13, base, 16, base * 2.2]


STYLES = {}  # coll_id -> {filename(no .json): (style_obj, is_default)}


def emit(coll_id, filename, obj, default=False):
    STYLES.setdefault(coll_id, {})[filename] = (obj, default)


# ==========================================================================
# ZONING - 2,605 polygons, 49 district codes in unincorporated areas.
#
# District names come from St. Louis County Revised Ordinances 1003.030.
# The county publishes no code list of its own (no coded-value domain, null
# drawingInfo), so these were researched; the citation is in the
# collection's processing notes and AGENTS.md. `FP` is the ordinance's Flood
# Plain district, which is why FP-prefixed codes are floodplain variants of
# the base district.
# ==========================================================================

# Base districts, in the ordinance's own order. Lot sizes are part of the
# official classification string for the residential districts.
ZONE_NAMES = {
    "R1": "R-1 Residence (one acre)",
    "R1A": "R-1A Residence (22,000 sq ft)",
    "R2": "R-2 Residence (15,000 sq ft)",
    "R3": "R-3 Residence (10,000 sq ft)",
    "R4": "R-4 Residence (7,500 sq ft)",
    "R5": "R-5 Residence (6,000 sq ft)",
    "R6A": "R-6A Residence (4,000 sq ft)",
    "R6AA": "R-6AA Residence (3,000 sq ft)",
    "R6": "R-6 Residence (2,000 sq ft)",
    "R7": "R-7 Residence (1,750 sq ft)",
    "R8": "R-8 Residence (500 sq ft)",
    "C1": "C-1 Neighborhood Shopping",
    "C2": "C-2 Shopping",
    "C3": "C-3 Shopping",
    "C4": "C-4 Highway Service Commercial",
    "C6": "C-6 Office and Research Service",
    "C7": "C-7 General Extensive Commercial",
    "C8": "C-8 Planned Commercial",
    "M1": "M-1 Industrial",
    "M2": "M-2 Industrial",
    "M3": "M-3 Planned Industrial",
    "NU": "NU Non-Urban",
    "PS": "PS Park and Scenic",
    "FP": "FP Flood Plain",
    "MXD": "MXD Mixed Use Development",
    "KP": "KP Karst Preservation",
}

# Every code present in the published data, verified by GROUP BY.
# 49 codes. The five polygons the county leaves unzoned are NULL, not a
# value, so they are not a branch - they fall through to the fallback grey.
ZONE_CODES = [
    "C-2", "C1", "C2", "C3", "C4", "C6", "C7", "C8", "FP", "FPC2",
    "FPC3", "FPC4", "FPC6", "FPC8", "FPM1", "FPM2", "FPM3", "FPMI", "FPMXD",
    "FPNU", "FPPS", "FPR1", "FPR1A", "FPR2", "FPR3", "FPR4", "FPR5", "FPR6",
    "FPR6A", "FPR6AA", "FPR7", "KP", "M1", "M2", "M3", "MXD", "NU", "PS",
    "R1", "R1A", "R2", "R3", "R4", "R5", "R6", "R6A", "R6AA", "R7", "R8",
]

FAMILY_COLOR = {
    "residential": "#e8c39a",
    "commercial": RUST,
    "industrial": PLUM,
    "non-urban": OLIVE,
    "park": "#5f8f5f",
    "mixed": GOLD,
    "karst": TEAL,
    "floodplain": "#8fb8c8",
    "unknown": GRAY,
}


def zone_family(code: str) -> str:
    """Which district family a code belongs to, from its prefix."""
    c = code.strip().replace("-", "")
    if not c:
        return "unknown"
    if c.startswith("FP"):
        return "floodplain"
    if c.startswith("R"):
        return "residential"
    if c.startswith("C"):
        return "commercial"
    if c.startswith("M") and c != "MXD":
        return "industrial"
    return {"NU": "non-urban", "PS": "park", "MXD": "mixed",
            "KP": "karst"}.get(c, "unknown")


ZONE_FAMILY = match(
    "ZONING",
    {c: FAMILY_COLOR[zone_family(c)] for c in ZONE_CODES},
    fallback=GRAY)

# Residential districts shaded by minimum lot size. Note the ordinance's
# ordering: R-6A (4,000 sq ft) and R-6AA (3,000) permit LARGER lots than
# R-6 (2,000), so this does not sort alphabetically.
DENSITY_ORDER = ["R1", "R1A", "R2", "R3", "R4", "R5", "R6A", "R6AA",
                 "R6", "R7", "R8"]
DENSITY_RAMP = ["#f2e6d2", "#e3cdaa", "#d4b382", "#c59a5c", "#b5823c",
                "#a06b2c", "#8a5620", "#734318", "#5c3211", "#45220b",
                "#2e1406"]
ZONE_DENSITY = match(
    "ZONING",
    {c: DENSITY_RAMP[i] for i, c in enumerate(DENSITY_ORDER)},
    fallback="#e9e5de")

ZONE_FLOODPLAIN = match(
    "ZONING",
    {c: ("#4a7f9b" if c.strip().startswith("FP") else "#e4ddd2")
     for c in ZONE_CODES},
    fallback="#e4ddd2")

ZONE_CODE_FULL = match(
    "ZONING",
    {c: POLY[i % len(POLY)] for i, c in enumerate(ZONE_CODES)},
    fallback=GRAY)

emit("zoning", "default", style(
    "zoning", "District family",
    "The 48 zoning codes grouped into the ordinance's district families: "
    "residential (781 polygons), floodplain overlay (714), commercial "
    "(506), non-urban (375), industrial (144), park and scenic (73), mixed "
    "use (6) and karst preservation (1). Only unincorporated St. Louis "
    "County is zoned by the county - the 87 municipalities set their own.",
    [fill("zoning", ZONE_FAMILY, 0.75, "#ffffff55"),
     line("zoning", "#7a6a55", 0.25, lid="edges")],
    legend=ZONE_FAMILY), default=True)

emit("zoning", "style-residential-density", style(
    "zoning", "Residential minimum lot size",
    "Residential districts shaded by the minimum lot size the ordinance "
    "attaches to each: R-1 one acre through R-8 at 500 sq ft. Darker means "
    "smaller lots, so denser. Mind the ordering - R-6A (4,000 sq ft) and "
    "R-6AA (3,000) allow larger lots than R-6 (2,000), so the codes do not "
    "rank alphabetically. Non-residential districts render pale.",
    [fill("zoning", ZONE_DENSITY, 0.85, "#ffffff44")],
    legend=ZONE_DENSITY))

emit("zoning", "style-floodplain-overlay", style(
    "zoning", "Floodplain overlay",
    "The 714 polygons whose code carries the ordinance's FP (Flood Plain) "
    "prefix, against the 1,886 that do not. Read it next to the FEMA Flood "
    "Hazard Areas collection: this is the county's zoning response to the "
    "flood maps, not the flood maps themselves.",
    [fill("zoning", ZONE_FLOODPLAIN, 0.8, "#ffffff44")],
    legend=ZONE_FLOODPLAIN))

emit("zoning", "style-district-code", style(
    "zoning", "Every district code",
    "All 49 codes as published, each its own colour - the reference view "
    "for looking up one district. Includes two codes the ordinance table "
    "does not explain: `FPMI` (1 polygon) and `C-2` (1 polygon, a "
    "hyphenated variant of the 117 coded `C2`).",
    [fill("zoning", ZONE_CODE_FULL, 0.8, "#ffffff44")],
    legend=ZONE_CODE_FULL))


# ==========================================================================
# FLOOD HAZARD - 4,120 polygons merged from two sublayers of the county's
# AGS_Zoning service. ZONE_CLASS is derived (see processing notes): the
# floodway is a class here rather than a separate collection, because the
# county's third flood sublayer duplicates 59 rows of the first.
#
# Zone code meanings are FEMA's, not the county's:
# https://www.fema.gov/glossary/flood-zones
# ==========================================================================

FLOOD_CLASS = match("ZONE_CLASS", {
    "FLOODWAY": "#7a1f1f",
    "AE": "#2f6b8f",
    "AH": "#4f8fa8",
    "A": "#6fa8bf",
    "AO": "#8fc0cf",
    "0.2 PCT ANNUAL CHANCE FLOOD HAZARD": "#cfe0e8",
}, fallback=GRAY)

# Three bands of regulatory consequence, which is what a reader actually
# wants: the floodway (building essentially barred), the rest of the 1%
# annual chance floodplain (insurance mandated), and the 0.2% fringe.
FLOOD_SEVERITY = match("ZONE_CLASS", {
    "FLOODWAY": "#7a1f1f",
    "AE": "#c1623f", "AH": "#c1623f", "A": "#c1623f", "AO": "#c1623f",
    "0.2 PCT ANNUAL CHANCE FLOOD HAZARD": "#e8cf9a",
}, fallback=GRAY)

FLOOD_FEMA_ZONE = match("FLD_ZONE", {
    "AE": "#2f6b8f", "AH": "#4f8fa8", "A": "#6fa8bf", "AO": "#8fc0cf",
    "0.2 PCT ANNUAL CHANCE FLOOD HAZARD": "#cfe0e8",
}, fallback=GRAY)

FLOOD_WAY_ONLY = match("ZONE_CLASS", {
    "FLOODWAY": "#7a1f1f",
}, fallback="#dfe3e0")

emit("flood-hazard", "default", style(
    "flood-hazard", "Flood zone class",
    "FEMA flood zones as adopted on the county's Flood Insurance Rate Map: "
    "the regulatory floodway (59 polygons), Special Flood Hazard Areas with "
    "a 1% annual chance of flooding (AE 1,909, AH 140, A 40, AO 2), and "
    "areas of 0.2% annual chance (1,970). Zone letters are FEMA's; see the "
    "[FEMA flood zone glossary](https://www.fema.gov/glossary/flood-zones).",
    [fill("flood-hazard", FLOOD_CLASS, 0.7, "#ffffff44")],
    legend=FLOOD_CLASS), default=True)

emit("flood-hazard", "style-severity", style(
    "flood-hazard", "Regulatory severity",
    "The same polygons collapsed to the three bands that carry different "
    "regulatory weight: the floodway, where the county bars most "
    "construction; the rest of the 1% annual chance floodplain, where "
    "federally backed mortgages require flood insurance; and the 0.2% "
    "fringe, where they do not.",
    [fill("flood-hazard", FLOOD_SEVERITY, 0.72, "#ffffff44")],
    legend=FLOOD_SEVERITY))

emit("flood-hazard", "style-fema-zone", style(
    "flood-hazard", "FEMA zone code as published",
    "The raw `FLD_ZONE` value exactly as the county publishes it, with no "
    "derived grouping - use this when cross-referencing a FIRM panel or a "
    "flood insurance determination.",
    [fill("flood-hazard", FLOOD_FEMA_ZONE, 0.72, "#ffffff44")],
    legend=FLOOD_FEMA_ZONE))

emit("flood-hazard", "style-floodway", style(
    "flood-hazard", "Floodway only",
    "Just the 59 regulatory floodway polygons, everything else muted - the "
    "channel the county reserves to carry the base flood. These 59 "
    "geometries are the ones the county also publishes as a separate "
    "'FEMA Floodway' layer; they are not duplicated here.",
    [fill("flood-hazard", FLOOD_WAY_ONLY, 0.8, "#ffffff44")],
    legend=FLOOD_WAY_ONLY))


# ==========================================================================
# STREETS - 81,361 centrelines. A line collection, so every data-driven
# style needs the inert fill legend layer (style(..., legend=EXPR)).
#
# HWYCLASS is null on 65,466 of 81,361 rows, so it is NOT the default; the
# jurisdiction split is both fully populated and the thing a reader of this
# catalog most needs to know.
# ==========================================================================

ST_JURIS = match("COUNTYLEFT", {
    "SAINT LOUIS COUNTY": TERRA,
    "SAINT LOUIS CITY": PLUM,
    "JEFFERSON COUNTY": TEAL,
    "FRANKLIN COUNTY": OLIVE,
    "SAINT CHARLES COUNTY": GOLD,
    "MADISON COUNTY": RUST,
}, fallback=GRAY)

ST_HWY = match("HWYCLASS", {
    "ARS": "#8c2f2f",   # arterial
    "CRS": "#c26a2f",   # collector
    "CRS2": "#d99a5c",
    "PKS": "#5f8f5f",
    "PUB": TEAL,
    "PVT": PLUM,
    "INC": SLATE,
    "VAC": GRAY,
    "PRK": OLIVE,
}, fallback="#cfc7ba")

ST_SYMBOL = match("SYMBOL", {
    1: "#7a1f1f", 2: "#cfc7ba", 3: "#c26a2f", 4: "#8c4a2f", 5: GOLD,
    6: OLIVE, 7: TEAL, 8: PLUM, 10: "#3f6f8f", 11: "#8f5f3f",
    12: "#5f7f5f", 13: "#8f3f5f", 14: SLATE,
}, fallback=GRAY)

ST_STATUS = match("STATUS", {
    "Current": "#9aa3a8",
    "Historical": "#8c2f2f",
    "Preliminary": GOLD,
}, fallback=TEAL)

emit("streets", "default", style(
    "streets", "Jurisdiction",
    "Which jurisdiction each centreline falls in, from `COUNTYLEFT`. The "
    "county maintains this file for the wider metropolitan core, so it is "
    "not county-only: 65,415 segments are in St. Louis County, 15,484 in "
    "St. Louis City, and 462 reach into Jefferson, Franklin, St. Charles "
    "and Madison counties. The city segments are the one intentional "
    "overlap with the companion City of St. Louis catalog.",
    [line("streets", ST_JURIS, ["interpolate", ["linear"], ["zoom"],
                                8, 0.4, 12, 1.0, 16, 2.4])],
    legend=ST_JURIS), default=True)

emit("streets", "style-highway-class",  style(
    "streets", "Highway class",
    "The county's `HWYCLASS` road classification: arterial (ARS, 4,260), "
    "collector (CRS 9,322 and CRS2 1,722), park (PKS 201), private (PVT "
    "196), incorporated (INC 124), public (PUB 30), vacated (VAC 21) and "
    "parking (PRK 19). The county leaves this field empty on 65,466 of "
    "81,361 segments - those render pale, and that gap is the layer's, not "
    "this mirror's.",
    [line("streets", ST_HWY, ["interpolate", ["linear"], ["zoom"],
                              8, 0.4, 12, 1.1, 16, 2.6])],
    legend=ST_HWY))

emit("streets", "style-cartographic-class", style(
    "streets", "Cartographic class (SYMBOL)",
    "The county's own `SYMBOL` drawing class, populated on every segment "
    "but one: class 2 carries 66,040 ordinary streets, while classes 1, 3, "
    "4 and 7 pick out the highway and ramp hierarchy. The county publishes "
    "no key for these integers, so they are shown as the numbers they are "
    "rather than given invented names.",
    [line("streets", ST_SYMBOL, ["interpolate", ["linear"], ["zoom"],
                                 8, 0.5, 12, 1.2, 16, 2.8])],
    legend=ST_SYMBOL))

emit("streets", "style-status", style(
    "streets", "Record status",
    "`STATUS` flags 297 historical and 118 preliminary segments against "
    "80,850 current ones, with 96 unflagged. Nearly everything is current, "
    "so this view is for finding the exceptions - retired alignments and "
    "streets platted but not yet built - not for reading the network.",
    [line("streets", ST_STATUS, ["interpolate", ["linear"], ["zoom"],
                                 8, 0.4, 12, 1.0, 16, 2.4])],
    legend=ST_STATUS))


# ==========================================================================
# ESN BOUNDARIES - 151 polygons, every one fully attributed. The county's
# export of this layer also contained 1,208 rows with coordinates outside
# Missouri and no attributes at all; those were dropped (see processing
# notes). The agency columns carry stray whitespace upstream, so the styles
# use the derived *_CLEAN columns - PSAP has 14 raw values for 13 real
# agencies, because one "FLORISSANT PD" ends in a carriage return and
# newline.
# ==========================================================================

ESN_PSAP = match("PSAP_CLEAN", {
    "ST LOUIS COUNTY PD": TERRA,
    "NORTH CENTRAL DISPATCH (ST ANN PD)": TEAL,
    "WEST CENTRAL DISPATCH": PLUM,
    "EAST CENTRAL DISPATCH": OLIVE,
    "BALLWIN PD": GOLD,
    "KIRKWOOD PD": RUST,
    "MARYLAND HEIGHTS PD": "#3f6f8f",
    "SUNSET HILLS PD": "#8f5f3f",
    "HAZELWOOD PD": "#5f7f5f",
    "FLORISSANT PD": "#8f3f5f",
    "BERKELEY PD": "#2f5f4f",
    "UNIVERSITY CITY PD": "#7f6f2f",
    "FERGUSON PD": SLATE,
}, fallback=GRAY)

ESN_FIREDISPATCH = match("FIREDISPATCH", {
    "CCF": TERRA,
    "ECDC": TEAL,
    "KIRKWOOD FD": PLUM,
    "GLENDALE FD": OLIVE,
    "AIRPORT FD 314 426-8100": GOLD,
}, fallback=GRAY)

ESN_POLICE = repeat_fill(["to-number", ["get", "ESN"]], 12)
ESN_FIRE = repeat_fill(["+", ["to-number", ["get", "ESN"]], 3], 12)
ESN_EMS = repeat_fill(["+", ["to-number", ["get", "ESN"]], 7], 12)

emit("esn-boundaries", "default", style(
    "esn-boundaries", "Answering point (PSAP)",
    "Which public safety answering point takes a 911 call from each area. "
    "The county police department answers for 83 of the 151 ESN areas; the "
    "rest go to twelve municipal departments and regional dispatch "
    "consortia. Colour is driven by a derived trimmed column because the "
    "county's own values carry stray whitespace.",
    [fill("esn-boundaries", ESN_PSAP, 0.7, "#ffffff55"),
     label("esn-boundaries", "MUNICIPALITY", minzoom=11)],
    legend=ESN_PSAP), default=True)

emit("esn-boundaries", "style-fire-dispatch", style(
    "esn-boundaries", "Fire dispatch centre",
    "Who dispatches fire apparatus: Central County Fire (CCF) covers 136 "
    "of 151 areas, East Central Dispatch (ECDC) nine, with Kirkwood, "
    "Glendale and the airport fire department handling their own. The "
    "county publishes these as abbreviations and no expansion of them, so "
    "the codes are shown as given.",
    [fill("esn-boundaries", ESN_FIREDISPATCH, 0.72, "#ffffff55")],
    legend=ESN_FIREDISPATCH))

emit("esn-boundaries", "style-police-agency", style(
    "esn-boundaries", "Police agency",
    "The responding police agency per area - 55 distinct agencies across "
    "151 polygons, which is too many for a legend, so colours only "
    "separate neighbours. Labels carry the municipality; read `POLICE` in "
    "the data for the agency itself.",
    [fill("esn-boundaries", ESN_POLICE, 0.7, "#ffffff55"),
     label("esn-boundaries", "POLICE_CLEAN", minzoom=12)],
    no_legend=True))

emit("esn-boundaries", "style-fire-district", style(
    "esn-boundaries", "Fire district",
    "The responding fire district per area - 42 distinct across 151 "
    "polygons. Colours separate neighbours rather than encode a category; "
    "labels name the district. Compare with the Fire Districts collection, "
    "which maps the districts as their own 60 polygons.",
    [fill("esn-boundaries", ESN_FIRE, 0.7, "#ffffff55"),
     label("esn-boundaries", "FIRE_CLEAN", minzoom=12)],
    no_legend=True))

emit("esn-boundaries", "style-ems-provider", style(
    "esn-boundaries", "EMS provider",
    "The responding ambulance service per area - 35 distinct providers. "
    "Colours separate neighbours; labels name the provider. Together with "
    "the police and fire views this shows how rarely the three services "
    "share one boundary.",
    [fill("esn-boundaries", ESN_EMS, 0.7, "#ffffff55"),
     label("esn-boundaries", "EMS_CLEAN", minzoom=12)],
    no_legend=True))


# ==========================================================================
# MUNICIPAL BOUNDARIES - 126 polygons naming 87 municipalities, plus 37
# tagged UNINCORPORATED. Derived counts; query in AGENTS.md.
# ==========================================================================

MUNI_INCORP = ["match", ["get", "MUNICIPALITY"],
               "UNINCORPORATED", "#c0b49c",
               TEAL]
MUNI_AREA = step("SQ_MILES", "#f0e7d8",
                 [0.35, "#dcc7a4", 1.0, "#c2a173", 4.35, "#a67d4b",
                  9.4, "#7f5a2e"], to_number=True)
MUNI_ID = repeat_fill(["to-number", ["get", "MUNICODE"]], 12)

emit("municipal-boundaries", "default", style(
    "municipal-boundaries", "Incorporated or unincorporated",
    "The single most important fact about any point in St. Louis County: "
    "whether a municipality governs it. 89 polygons belong to one of the "
    "87 named municipalities; 37 are unincorporated and governed directly "
    "by the county - and it is the unincorporated areas that the county's "
    "own zoning collection covers.",
    [fill("municipal-boundaries", MUNI_INCORP, 0.65, "#ffffff66"),
     label("municipal-boundaries", "MUNICIPALITY", minzoom=11)],
    legend=MUNI_INCORP), default=True)

emit("municipal-boundaries", "style-municipality", style(
    "municipal-boundaries", "Municipality",
    "Each of the 87 municipalities in its own colour, repeating so "
    "neighbours differ. A county of this many small cities is the point: "
    "several are under a third of a square mile. Labels name them from "
    "zoom 10.",
    [fill("municipal-boundaries", MUNI_ID, 0.7, "#ffffff66"),
     label("municipal-boundaries", "MUNICIPALITY", minzoom=10)],
    no_legend=True))

emit("municipal-boundaries", "style-area", style(
    "municipal-boundaries", "Municipal area",
    "Incorporated area in square miles, in quartile steps measured over "
    "the 89 incorporated polygons: under 0.35, to 1.0, to 4.35, to 9.4, "
    "and above. The largest is 67 sq mi, the smallest a rounding error - "
    "the fragmentation that drives most governance debate in the county.",
    [fill("municipal-boundaries", MUNI_AREA, 0.8, "#ffffff55")],
    legend=MUNI_AREA))

emit("municipal-boundaries", "style-reference", style(
    "municipal-boundaries", "Outline reference",
    "Boundaries as hairlines over a transparent fill, for laying under "
    "another collection without hiding it.",
    [fill("municipal-boundaries", "#00000000", 0.0),
     line("municipal-boundaries", SLATE, 0.8),
     label("municipal-boundaries", "MUNICIPALITY", minzoom=10)],
    no_legend=True))


# ==========================================================================
# FIRE DISTRICTS - 60 polygons. DISTRICT_TYPE is derived: the county's own
# FD_TYPE spells the same category two ways ("FIRE PROTECTION DISTRCT" on 25
# rows, "FIRE PROTECTION DISTRICT" on 2), which would otherwise split the
# legend in two. Nulls become UNRECORDED rather than vanishing.
# ==========================================================================

FD_TYPE_C = match("DISTRICT_TYPE", {
    "FIRE PROTECTION DISTRICT": TERRA,
    "MUNICIPAL FIRE DEPARTMENT": TEAL,
    "CONTRACT": GOLD,
    "UNRECORDED": GRAY,
}, fallback=GRAY)
FD_AREA = step("SQ_MILES", "#f0e7d8",
               [0.67, "#dcc7a4", 3.9, "#c08a5a", 9.22, "#8c5a2f"],
               to_number=True)
FD_ID = repeat_fill(["to-number", ["get", "OBJECTID"]], 12)

emit("fire-districts", "default", style(
    "fire-districts", "How fire service is provided",
    "Three ways St. Louis County gets fire protection: 27 independent fire "
    "protection districts (taxing bodies with elected boards), 19 "
    "municipal fire departments, and 12 areas served under contract. Two "
    "polygons record no type. Built from a derived column because the "
    "county's own field spells 'district' two different ways.",
    [fill("fire-districts", FD_TYPE_C, 0.7, "#ffffff55"),
     label("fire-districts", "FIRE_DISTRICT", minzoom=11)],
    legend=FD_TYPE_C), default=True)

emit("fire-districts", "style-district", style(
    "fire-districts", "District",
    "Each of the 60 fire service areas in its own colour, labelled. Use "
    "this to find a named district; use the default view to understand how "
    "it is organised.",
    [fill("fire-districts", FD_ID, 0.7, "#ffffff55"),
     label("fire-districts", "FIRE_DISTRICT", minzoom=10)],
    no_legend=True))

emit("fire-districts", "style-area", style(
    "fire-districts", "District area",
    "Service area in square miles, quartile steps: under 0.67, to 3.9, to "
    "9.22, and above, up to 62.6. The small dark-free areas are municipal "
    "departments covering one city; the large ones are rural-edge "
    "protection districts.",
    [fill("fire-districts", FD_AREA, 0.8, "#ffffff55")],
    legend=FD_AREA))

emit("fire-districts", "style-reference", style(
    "fire-districts", "Outline reference",
    "District outlines only, for overlaying on the ESN boundaries or the "
    "street network.",
    [fill("fire-districts", "#00000000", 0.0),
     line("fire-districts", "#8c2f2f", 0.9),
     label("fire-districts", "FIRE_DISTRICT", minzoom=10)],
    no_legend=True))


# ==========================================================================
# POLICE DEPARTMENTS - 103 polygons. `Precinct` is blank on 78 of them, so
# it is not the default. `Access_to_data` is the county's own note on
# whether that agency's incident data is published.
# ==========================================================================

PD_ACCESS = match("Access_to_data", {
    "Yes": "#4f7f4f",
    "No": "#8c2f2f",
    "2025 - present": GOLD,
}, fallback=GRAY)
PD_PRECINCT = match("Precinct", {
    "Affton Southwest Precinct": TERRA,
    "Central County Precinct": TEAL,
    "West County Precinct": PLUM,
    "North County Precinct": OLIVE,
    "City of Jennings Precinct": GOLD,
    "City of Fenton Precinct": RUST,
    "South (District 1)": "#3f6f8f",
    "South (District 2)": "#5f7f5f",
    "Central (District 3)": "#8f5f3f",
    "Central (District 4)": "#8f3f5f",
    "North (District 5)": "#2f5f4f",
}, fallback="#ded8cc")
PD_ID = repeat_fill(["to-number", ["get", "OBJECTID"]], 12)
PD_MUNI = repeat_fill(["+", ["to-number", ["get", "OBJECTID"]], 5], 12)

emit("police-departments", "default", style(
    "police-departments", "Police agency",
    "All 103 police jurisdictions in St. Louis County, each its own "
    "colour and labelled with the agency name. The county is policed by "
    "around a hundred separate departments; that fragmentation is the "
    "story this layer tells. Phone number, address and website are in the "
    "data for every agency.",
    [fill("police-departments", PD_ID, 0.7, "#ffffff55"),
     label("police-departments", "Police_Dep", minzoom=10)],
    no_legend=True), default=True)

emit("police-departments", "style-data-access", style(
    "police-departments", "Publishes incident data",
    "The county's own `Access_to_data` note on whether each agency's "
    "incident data is available: 77 yes, 23 no, and 3 from 2025 onward. "
    "A map of where the county's crime statistics actually come from, and "
    "where they are silent.",
    [fill("police-departments", PD_ACCESS, 0.7, "#ffffff55")],
    legend=PD_ACCESS))

emit("police-departments", "style-precinct", style(
    "police-departments", "County precinct, where assigned",
    "The eleven precinct values the county records, over the 25 polygons "
    "that carry one. The other 78 are blank upstream and render pale - "
    "mostly municipal agencies, which are not organised into county "
    "precincts. Not a complete precinct map; for that use the County "
    "Police Patrol Areas collection.",
    [fill("police-departments", PD_PRECINCT, 0.72, "#ffffff55")],
    legend=PD_PRECINCT))

emit("police-departments", "style-municipality", style(
    "police-departments", "Municipality served",
    "Coloured by the municipality each agency serves (97 distinct values "
    "in `Muni`), labelled with the municipality rather than the "
    "department - the view for answering 'who polices this city?'.",
    [fill("police-departments", PD_MUNI, 0.7, "#ffffff55"),
     label("police-departments", "Muni", minzoom=10)],
    no_legend=True))


# ==========================================================================
# COUNTY PARKS - 70 polygons. `Status` is blank on 56, so it is unusable.
# Area_Acres spans 0 to 2,118.
# ==========================================================================

PARK_SIZE = step("Area_Acres", "#eef3e6",
                 [11.2, "#cfe0bd", 69.4, "#a4c98d", 193.1, "#74a860",
                  417.9, "#45803a"], to_number=True)
PARK_ID = repeat_fill(["to-number", ["get", "OBJECTID"]], 12)
PARK_MUNI = repeat_fill(["+", ["to-number", ["get", "OBJECTID"]], 4], 12)

emit("county-parks", "default", style(
    "county-parks", "Park",
    "The 70 parks operated by St. Louis County Parks and Recreation, each "
    "labelled. Municipal parks are not included - these are the county's "
    "own holdings.",
    [fill("county-parks", PARK_ID, 0.8, "#ffffff66"),
     label("county-parks", "PARK_NAME", minzoom=11)],
    no_legend=True), default=True)

emit("county-parks", "style-size", style(
    "county-parks", "Park size",
    "Acreage in quartile steps: under 11, to 69, to 193, to 418, and "
    "above. The largest is just over 2,100 acres; a quarter of the parks "
    "are under eleven. Sized from the county's `Area_Acres` field.",
    [fill("county-parks", PARK_SIZE, 0.85, "#ffffff55")],
    legend=PARK_SIZE))

emit("county-parks", "style-municipality", style(
    "county-parks", "Municipality",
    "Parks coloured by the municipality they sit in (25 distinct values), "
    "labelled with that municipality - which county parks serve which "
    "communities.",
    [fill("county-parks", PARK_MUNI, 0.8, "#ffffff66"),
     label("county-parks", "MUNICIPALITY", minzoom=11)],
    no_legend=True))

emit("county-parks", "style-reference", style(
    "county-parks", "Outline reference",
    "Park outlines in green over a transparent fill, for overlaying on "
    "zoning, flood or street views.",
    [fill("county-parks", "#00000000", 0.0),
     line("county-parks", "#45803a", 1.0),
     label("county-parks", "PARK_NAME", minzoom=12)],
    no_legend=True))


# ==========================================================================
# ZIP CODES - 51 polygons. `Populated` is null on 49 of 51, so unusable.
# ==========================================================================

ZIP_ID = repeat_fill(["to-number", ["get", "ZIPCODE"]], 12)
ZIP_YEAR = match("EDIT_YEAR", {
    2015: "#7d5a30", 2017: "#e0d2bc", 2018: TEAL, 2020: TERRA,
}, fallback=GRAY)

emit("zip-codes", "default", style(
    "zip-codes", "ZIP code",
    "The 51 ZIP code areas covering St. Louis County, each labelled. ZIP "
    "boundaries are a postal-delivery artefact, not a unit of government - "
    "they cross municipal and county lines, so do not aggregate county "
    "statistics by them without saying so.",
    [fill("zip-codes", ZIP_ID, 0.65, "#ffffff66"),
     label("zip-codes", "ZIPTEXT", minzoom=10)],
    no_legend=True), default=True)

emit("zip-codes", "style-reference", style(
    "zip-codes", "Outline reference",
    "ZIP outlines only, for overlaying on another collection - the usual "
    "reason to want this layer at all.",
    [fill("zip-codes", "#00000000", 0.0),
     line("zip-codes", SLATE, 0.8, dash=[3, 2]),
     label("zip-codes", "ZIPTEXT", minzoom=10)],
    no_legend=True))

emit("zip-codes", "style-revised", style(
    "zip-codes", "Last revised",
    "When the county last edited each ZIP boundary: 46 of the 51 were "
    "touched in 2017, with one in 2015 and four later (2018 and 2020). "
    "Useful for spotting the handful of boundaries that have moved since "
    "the bulk revision - the rest of the layer has been stable.",
    [fill("zip-codes", ZIP_YEAR, 0.75, "#ffffff55")],
    legend=ZIP_YEAR))

emit("zip-codes", "style-labels", style(
    "zip-codes", "Labels only",
    "ZIP numbers with no fill and no outline, to annotate a map driven by "
    "a different collection.",
    [label("zip-codes", "ZIPTEXT", size=13, minzoom=9)],
    no_legend=True))


# ==========================================================================
# COUNCIL DISTRICTS - 7 polygons. The county's `COLOR` field holds packed
# signed integers, not usable colours, so it is ignored.
# ==========================================================================

CD = match("DISTRICT", {
    1: TERRA, 2: TEAL, 3: PLUM, 4: OLIVE, 5: GOLD, 6: RUST, 7: SLATE,
}, fallback=GRAY)

emit("council-districts", "default", style(
    "council-districts", "Council district",
    "The seven St. Louis County Council districts under the 2022 "
    "redistricting plan, each in its own colour and labelled. One "
    "councilmember is elected per district.",
    [fill("council-districts", CD, 0.6, "#ffffff66"),
     label("council-districts", "LONGNAME", size=13, minzoom=9)],
    legend=CD), default=True)

emit("council-districts", "style-reference", style(
    "council-districts", "Outline reference",
    "District outlines over a transparent fill, for showing which "
    "councilmember covers a feature from another collection.",
    [fill("council-districts", "#00000000", 0.0),
     line("council-districts", INK, 1.2),
     label("council-districts", "LONGNAME", size=13, minzoom=9)],
    no_legend=True))

emit("council-districts", "style-alternating", style(
    "council-districts", "Alternating fill",
    "The same seven districts in a muted two-tone so adjacent districts "
    "read apart without the colour competing with an overlay.",
    [fill("council-districts", ["match", ["%", ["get", "DISTRICT"], 2],
                                0, "#cfc0a8", "#a8bfb8"], 0.55),
     label("council-districts", "SHORTNAME", size=12, minzoom=9)],
    no_legend=True))


# ==========================================================================
# TAX CODE BOUNDARIES - 126 polygons, 88 distinct MUNICODE values. The
# county publishes no decoder for LABELTXT or VEP_ID, so neither is styled.
# ==========================================================================

TAX_ID = repeat_fill(["to-number", ["get", "MUNICODE"]], 12)
TAX_AREA = step("SQ_MILES", "#f0ece2",
                [0.35, "#d8cdb6", 1.0, "#bca98a", 4.35, "#997f5c",
                 9.4, "#6f5737"], to_number=True)
TAX_INCORP = ["match", ["get", "MUNICIPALITY"],
              "UNINCORPORATED", "#c0b49c", PLUM]

emit("tax-code-boundaries", "default", style(
    "tax-code-boundaries", "Tax code area",
    "The 126 tax code areas in St. Louis County, covering 88 distinct "
    "municipal codes. A tax code is the particular combination of taxing "
    "districts - school, fire, library, municipal - that applies to a "
    "property, so these boundaries are where a property's total levy "
    "changes.",
    [fill("tax-code-boundaries", TAX_ID, 0.7, "#ffffff66"),
     label("tax-code-boundaries", "MUNICIPALITY", minzoom=11)],
    no_legend=True), default=True)

emit("tax-code-boundaries", "style-incorporation", style(
    "tax-code-boundaries", "Incorporated or unincorporated",
    "Tax code areas split by whether a municipality taxes them, which is "
    "the single biggest determinant of the levy. Compare with the "
    "Municipal Boundaries collection: the two do not align everywhere, "
    "because taxing districts are not municipal boundaries.",
    [fill("tax-code-boundaries", TAX_INCORP, 0.65, "#ffffff66")],
    legend=TAX_INCORP))

emit("tax-code-boundaries", "style-area", style(
    "tax-code-boundaries", "Tax code area size",
    "Area in square miles, in the same quartile steps as the municipal "
    "boundaries view so the two can be read side by side.",
    [fill("tax-code-boundaries", TAX_AREA, 0.8, "#ffffff55")],
    legend=TAX_AREA))

emit("tax-code-boundaries", "style-reference", style(
    "tax-code-boundaries", "Outline reference",
    "Tax code outlines only, for overlaying on parcels or zoning.",
    [fill("tax-code-boundaries", "#00000000", 0.0),
     line("tax-code-boundaries", PLUM, 0.8),
     label("tax-code-boundaries", "MUNICIPALITY", minzoom=11)],
    no_legend=True))


# ==========================================================================
# PATROL AREAS - 8 polygons. The county has these two columns the wrong way
# round: `Population` holds the precinct NAME and `Precinct` holds a number
# 1-8. Styles use them as they actually are, and the notes record the swap.
# ==========================================================================

PATROL = match("Population", {
    "North County Precinct": TERRA,
    "Central County Precinct": TEAL,
    "Affton Southwest Precinct": PLUM,
    "South County Precinct": OLIVE,
    "Fenton Precinct": GOLD,
    "Wildwood Precinct": RUST,
    "West County Precinct": "#3f6f8f",
    "Jennings Precinct": SLATE,
}, fallback=GRAY)
PATROL_NUM = step("Precinct", "#f0e7d8",
                  [3, "#cfb48c", 5, "#ab8456", 7, "#7d5a30"],
                  to_number=True)

emit("patrol-areas", "default", style(
    "patrol-areas", "Precinct",
    "The eight patrol precincts of the St. Louis County Police "
    "Department, named and coloured. Note that the precinct name lives in "
    "the county's `Population` column and the precinct number in "
    "`Precinct` - the two are swapped upstream. The county's own item "
    "description dates these boundaries to June 2017.",
    [fill("patrol-areas", PATROL, 0.6, "#ffffff66"),
     label("patrol-areas", "Population", size=12, minzoom=9)],
    legend=PATROL), default=True)

emit("patrol-areas", "style-precinct-number", style(
    "patrol-areas", "Precinct number",
    "The same eight areas shaded by precinct number 1 to 8 - an ordered "
    "ramp for reading the numbering scheme rather than the names.",
    [fill("patrol-areas", PATROL_NUM, 0.7, "#ffffff55")],
    legend=PATROL_NUM))

emit("patrol-areas", "style-reference", style(
    "patrol-areas", "Outline reference",
    "Precinct outlines over a transparent fill, for showing which patrol "
    "area a feature from another collection falls in.",
    [fill("patrol-areas", "#00000000", 0.0),
     line("patrol-areas", "#7a1f1f", 1.4),
     label("patrol-areas", "Population", size=12, minzoom=9)],
    no_legend=True))


# ==========================================================================
# COUNTY BOUNDARY - one polygon, attributes SQ_MI only.
#
# One style. Four would mean three that say nothing: there is no column to
# classify and only one feature to classify. This is deliberate, and the
# root AGENTS.md says so.
# ==========================================================================

emit("county-boundary", "default", style(
    "county-boundary", "County outline",
    "The outer boundary of St. Louis County as a single polygon, 523 "
    "square miles by the county's own `SQ_MI` field. Note what is missing "
    "from the middle of the metropolitan area: the City of St. Louis is an "
    "independent city and not part of the county, so it is not a hole in "
    "this polygon - it simply lies outside the county's eastern edge. This "
    "collection has one style because one polygon with one numeric "
    "attribute supports exactly one honest reading.",
    [fill("county-boundary", "#e8dcc8", 0.35, "#ffffff00"),
     line("county-boundary", TERRA, 2.0)],
    no_legend=True), default=True)


def main() -> None:
    total = 0
    for coll_id, styles in STYLES.items():
        d = CATALOG / coll_rel(coll_id) / "styles"
        if not (CATALOG / coll_rel(coll_id)).exists():
            print(f"✗ no collection dir: {coll_id}")
            continue
        d.mkdir(exist_ok=True)
        defaults = [f for f, (_, dflt) in styles.items() if dflt]
        assert len(defaults) == 1, \
            f"{coll_id}: need exactly 1 default, got {defaults}"
        for fname, (obj, _) in styles.items():
            (d / f"{fname}.json").write_text(json.dumps(obj, indent=2) + "\n")
            total += 1
        print(f"  {coll_id:22} {len(styles)} styles (default: {defaults[0]})")
    print(f"{total} styles written across {len(STYLES)} collections")


if __name__ == "__main__":
    main()
