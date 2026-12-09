#!/usr/bin/env python3
"""Fill in asset titles, descriptions, roles, and subcatalog sync times.

rashid 0.4.0 against Portolan v0.3.0 raises three things portolan's own
`check` does not:

  PTL-AST-009 (error)   a PMTiles asset must carry the `visual` role. Seven
                        collections had `data`, which is what portolan wrote
                        or what was copied from a sibling.
  PTL-PRO-003 (error)   a mirror records its sync time in a top-level
                        `updated`. The seven subcatalogs had none.
  PTL-AST-010 (warning) every asset should have a title and a description.
                        91 assets had neither.

The descriptions are per-collection rather than one sentence repeated 13
times: a reader opening the streets tileset and a reader opening the county
boundary tileset need different warnings, and boilerplate copied across
collections is its own defect.
"""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from sources import SOURCES, GROUPS, portal_page  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent / "catalog"
GROUP_OF = {cid: g for g, cids in GROUPS.items() for cid in cids}

GROUP_TITLE = {
    "urban-planning": "Urban Planning",
    "county-services": "County Services",
    "natural-disaster-and-environmental": "Natural Disaster and Environmental",
    "parks": "Parks",
    "emergency-communications": "Emergency Communications",
    "police": "Police",
    "transportation": "Transportation",
}

# What a reader most needs to know before opening each tileset.
TILE_NOTE = {
    "county-boundary": "A single outline; useful as a clip or a frame.",
    "municipal-boundaries": "126 polygons; unincorporated county is one of "
        "the mapped values, not a gap.",
    "zoning": "Unincorporated county only. Municipal land is empty here "
        "because each municipality zones its own.",
    "zip-codes": "51 polygons.",
    "council-districts": "Seven polygons.",
    "tax-code-boundaries": "126 polygons.",
    "flood-hazard": "4,120 polygons across three merged FEMA sublayers.",
    "county-parks": "70 polygons, most of them small at low zoom.",
    "esn-boundaries": "151 polygons, one per Emergency Service Number.",
    "fire-districts": "60 polygons.",
    "police-departments": "103 polygons.",
    "patrol-areas": "Eight polygons.",
    "streets": "81,361 line segments, including 15,484 inside the City of "
        "St. Louis. Filter on STATUS and COUNTYLEFT before reading this as "
        "the county's current network.",
}

DATA_NOTE = {
    "county-boundary": "One polygon with the county's own area figure.",
    "municipal-boundaries": "Watch MUNICODE: it is 000 on all 37 "
        "unincorporated rows and will fan out a join.",
    "zoning": "Built from the county's shapefile export because its GeoJSON "
        "export lands off the Oregon coast; nine polygons are invalid "
        "upstream.",
    "zip-codes": "The Populated column is null on 49 of 51 rows.",
    "council-districts": "DISTRICT is the join key; COLOR is packed "
        "cartography, not an attribute.",
    "tax-code-boundaries": "VEP_ID identifies the tax code, but the county "
        "publishes no lookup table for it.",
    "flood-hazard": "Three FEMA sublayers merged; the 59 floodway polygons "
        "are duplicates of 59 SFHA rows and were not added twice.",
    "county-parks": "Area_Acres is measured, Deed_Acres is the legal figure, "
        "and they differ.",
    "esn-boundaries": "Use the _CLEAN agency columns: the raw ones carry "
        "whitespace that splits 13 agencies into 14 raw values.",
    "fire-districts": "Use DISTRICT_TYPE, not FD_TYPE, which the county "
        "misspells on 25 of 60 rows.",
    "police-departments": "Several column names are truncated to ten "
        "characters upstream; Access_to_data is not a clean boolean.",
    "patrol-areas": "The county's Population and Precinct values are "
        "swapped relative to their column names.",
    "streets": "Not county-only, and HWYCLASS is null on four-fifths of the "
        "segments.",
}


def main():
    changed = 0

    # Subcatalogs: a mirror records its sync time (PTL-PRO-003). Use the
    # root's, so every level of the mirror agrees on when it was synced.
    root = json.loads((ROOT / "catalog.json").read_text())
    synced = root.get("updated")
    if not synced:
        sys.exit("root catalog.json has no 'updated'; cannot propagate it")
    for group in GROUPS:
        p = ROOT / group / "catalog.json"
        doc = json.loads(p.read_text())
        doc["updated"] = synced
        p.write_text(json.dumps(doc, indent=2) + "\n")
        changed += 1
    print(f"  {len(GROUPS)} subcatalogs: updated = {synced}")

    for cid, s in SOURCES.items():
        p = ROOT / GROUP_OF[cid] / cid / "collection.json"
        doc = json.loads(p.read_text())
        a = doc["assets"]
        n = s["features"]
        title = s["title"]

        if cid in a:
            a[cid]["title"] = f"{title} — GeoParquet"
            a[cid]["description"] = (
                f"{n:,} features as GeoParquet, WGS84 (EPSG:4326), "
                "ZSTD-compressed, with a bbox covering column and "
                "Hilbert-ordered row groups so a reader can skip the parts "
                f"of the file outside a query window. {DATA_NOTE[cid]}")
        tiles = f"{cid}-tiles"
        if tiles in a:
            roles = set(a[tiles].get("roles", [])) | {"visual"}
            roles.discard("data")          # PTL-AST-009 wants visual
            a[tiles]["roles"] = sorted(roles)
            a[tiles]["title"] = f"{title} — vector tiles"
            a[tiles]["description"] = (
                f"PMTiles vector tileset, zoom 0-12, layer `{cid}`, for use "
                f"with this collection's styles. {TILE_NOTE[cid]}")
        if "documentation" in a:
            a["documentation"]["title"] = f"{title} — README"
            a["documentation"]["description"] = (
                "Generated README: what the data is, who publishes it, the "
                "column list with descriptions, and the known limitations "
                "of this layer.")
        if "thumbnail" in a:
            a["thumbnail"]["title"] = f"{title} — thumbnail"
            a["thumbnail"]["description"] = (
                f"Preview of {title.lower()} rendered with this "
                "collection's default style at full extent.")
        p.write_text(json.dumps(doc, indent=2) + "\n")
        changed += 1

    print(f"  {len(SOURCES)} collections: asset titles, descriptions, "
          "visual role")
    print(f"\n{changed} objects rewritten")


if __name__ == "__main__":
    main()
