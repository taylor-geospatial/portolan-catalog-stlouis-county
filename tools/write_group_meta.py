#!/usr/bin/env python3
"""Give each topic subcatalog a real description and a card image.

`portolan add` writes `"description": "Catalog: <id>"` for every intermediate
catalog it creates, and the browser prints exactly that on the card. This
replaces it with prose, and registers the rendered group image as a
`rel: preview` link, which is what the browser's card reads (stac-js
`Link.isPreview`).

The collection list and its feature counts are generated from the children,
so they cannot drift away from the catalog the way a typed-in number would.
Run after tools/make_thumbnails.py --groups and before `portolan readme`.
"""
import json
from pathlib import Path

CATALOG = Path(__file__).resolve().parent.parent / "catalog"

# One paragraph per group: what the group is for, and the one thing a reader
# should know before opening it. No counts here; those are derived below.
LEAD = {
    "county-services": (
        "The administrative geographies a county resident is placed in: the "
        "ZIP Codes mail is addressed to, the County Council district that "
        "elects their representative, and the tax code area that sets which "
        "districts levy on their property. None of the three nests inside "
        "another, and all three cross municipal lines."),
    "emergency-communications": (
        "The geographies behind 911 call routing. An Emergency Service "
        "Number is one combination of responding agencies - police, fire, "
        "EMS and the answering point - so these polygons are where a call "
        "is sent, not where a department has an address."),
    "natural-disaster-and-environmental": (
        "FEMA flood hazard for the county: the 1% annual chance floodplain, "
        "the 0.2% chance areas and the regulatory floodway, merged into one "
        "collection with the sublayer each polygon came from recorded on "
        "the row. The county's own feed describes all of these as zoning "
        "districts, which is wrong for every one of them."),
    "parks": (
        "County-owned park land, with both the measured and the deeded "
        "acreage. Municipal parks are not here; these are the parks the "
        "county itself owns and runs."),
    "police": (
        "Policing geography: every department that serves part of the "
        "county, and the patrol areas the county's own department divides "
        "its jurisdiction into. The county is policed by a hundred-odd "
        "separate agencies, which is the fact this group exists to show."),
    "transportation": (
        "The county's street centreline file - the address ranges and "
        "names behind 911 dispatch and address matching. It is not "
        "county-only: the file is maintained for the metropolitan core and "
        "reaches into the City of St. Louis and four neighbouring "
        "counties."),
    "urban-planning": (
        "The county's own extent, the municipalities inside it, and zoning "
        "for the land that belongs to no municipality. Zoning covers the "
        "unincorporated county only; each municipality zones its own land "
        "and none of that is published here."),
}


def main() -> None:
    n = 0
    for cat in sorted(CATALOG.glob("*/catalog.json")):
        gdir = cat.parent
        doc = json.loads(cat.read_text())
        children = []
        for cj in sorted(gdir.glob("*/collection.json")):
            c = json.loads(cj.read_text())
            children.append((c.get("title", c["id"]), c.get("table:row_count")))
        lead = LEAD.get(gdir.name)
        if not lead:
            print(f"✗ no description written for {gdir.name}")
            continue
        listing = "; ".join(
            f"**{t}** ({r:,} features)" if r else f"**{t}**"
            for t, r in children)
        doc["description"] = (
            f"{lead}\n\n{len(children)} collection"
            f"{'s' if len(children) != 1 else ''}: {listing}. "
            "Every file is GeoParquet and PMTiles, queryable over HTTP "
            "without a download.")

        thumb = gdir / f"{gdir.name}.thumb.jpg"
        links = [l for l in doc.get("links", []) if l.get("rel") != "preview"]
        if thumb.exists():
            links.append({
                "rel": "preview",
                "href": f"./{thumb.name}",
                "type": "image/jpeg",
                "title": f"{doc.get('title', gdir.name)}: "
                         "every collection in this catalog, drawn together",
            })
        doc["links"] = links
        cat.write_text(json.dumps(doc, indent=2) + "\n")
        n += 1
        print(f"✓ {gdir.name}: {len(children)} child(ren)"
              f"{', preview' if thumb.exists() else ', NO IMAGE'}")
    print(f"\n{n} subcatalog(s) written")


if __name__ == "__main__":
    main()
