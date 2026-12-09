#!/usr/bin/env python3
"""Write catalog/<group>/<id>/.portolan/metadata.yaml for every collection.

Everything here is derived from tools/sources.py plus the per-collection
notes below. Nothing is hand-edited in the output: change this file or
sources.py and re-run, then `portolan add . --force`.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from sources import (SOURCES, AGOL, HUB_DL, NATIVE_CRS, coll_rel,
                     portal_page)

ROOT = Path(__file__).resolve().parent.parent
CATALOG = ROOT / "catalog"

HOST = ("TGE Labs",
        "https://github.com/taylor-geospatial/portolan-catalog-stlouis-county")

DISCLAIMER = (
    "St. Louis County attaches this disclaimer to the dataset rather than a "
    "license grant: \"St. Louis County makes no warranty for fitness of use "
    "for a particular purpose express or implied, with respect to this map "
    "product... Do not make business decisions based on this data before "
    "validating your decision with the appropriate agency.\""
)

# CRS sentences, one per ingest route.
CRS_HUB = (
    "Fetched through the county's ArcGIS Hub download API because the "
    "upstream service host (`maps.stlouisco.com`) returns HTTP 403 to "
    "automated clients. The Hub reprojects its exports, so this collection "
    "is in WGS84 (EPSG:4326) and the county's native State Plane "
    "coordinates are not recoverable through this route."
)
CRS_HUB_SHP = (
    "Fetched as the county's ArcGIS Hub shapefile export, because its "
    "GeoJSON export of this layer is defective (see below). The shapefile "
    "was reprojected to WGS84 (EPSG:4326) for consistency with the rest of "
    "this catalog; the county's native CRS is ESRI:102696 (NAD83 / "
    "Missouri East, US survey feet)."
)
CRS_AGOL = (
    f"Queried directly from the county's ArcGIS Online feature service with "
    f"`outSR=102696`, so this collection keeps the county's native CRS "
    f"(`{NATIVE_CRS}`, NAD83 / Missouri East, US survey feet)."
)

# Per-collection extra notes. Keyed by collection id. Each is either
# attested (the county said it), researched with a citation, or derived
# with the query recorded in the collection's AGENTS.md.
NOTES = {
    "zoning": (
        "District code meanings are NOT published by St. Louis County in any "
        "machine-readable form: the layer exposes a bare `ZONING` string with "
        "no coded-value domain, and the service's `drawingInfo` is null. The "
        "names used in this collection's styles and column notes come from a "
        "third-party reproduction of St. Louis County Revised Ordinances "
        "section 1003.030, 'Establishment of Districts', at "
        "[Zoneomics](https://www.zoneomics.com/code/saint-louis-county-unincorporated-MO/chapter_4) "
        "(amendment note O. No. 26111, 6-30-15). That is a republisher, not "
        "the county; the authoritative text is Chapter 1003 of the county "
        "ordinances. The `FP` prefix seen on codes such as `FPR2` and `FPC8` "
        "corresponds to the ordinance's `FP` Flood Plain district.\n"
        "UPSTREAM DEFECT: the county's GeoJSON export of this layer declares "
        "WGS84 but returns coordinates around longitude -130, latitude 41 - "
        "off the Oregon coast, roughly 3,000 km from St. Louis County. The "
        "shapefile export is correct, so this collection is built from that "
        "instead. Its `.prj` is also wrong (it names State Plane Missouri "
        "East while the coordinates are Web Mercator), so the conversion "
        "overrides the declared CRS with EPSG:3857 and reprojects from "
        "there. The result matches the county boundary collection's extent "
        "to four decimal places.\n"
        "Minimum lot sizes from the same table order the residential "
        "districts by density: R-1 one acre, R-1A 22,000 sq ft, R-2 15,000, "
        "R-3 10,000, R-4 7,500, R-5 6,000, R-6A 4,000, R-6AA 3,000, R-6 "
        "2,000, R-7 1,750, R-8 500. Note that R-6A and R-6AA permit LARGER "
        "lots than R-6, so the codes do not sort alphabetically by density."
    ),
    "flood-hazard": (
        "This collection merges two sublayers of the county's `AGS_Zoning` "
        "service: Special Flood Hazard Areas (1% annual chance, sublayer 1, "
        "2,150 features) and Other Flood Areas (0.2% annual chance, sublayer "
        "2, 1,970 features), for 4,120 features. The service's third flood "
        "sublayer, FEMA Floodway (sublayer 4, 59 features), was NOT added "
        "separately: its 59 geometries are identical to the 59 rows of "
        "sublayer 1 where `FLOODWAY = 'FLOODWAY'`, verified by comparing "
        "total area and with `ST_Equals` (all 59 matched). Publishing it as "
        "its own collection would have duplicated those features. The "
        "floodway is instead a value of the derived `ZONE_CLASS` column, so "
        "it is still separately styleable and mappable.\n"
        "`SOURCE_SUBLAYER` records which sublayer each row came from. "
        "`FLD_ZONE` carries FEMA's own zone codes (AE, AH, A, AO); their "
        "definitions are FEMA's, see the "
        "[FEMA flood zone glossary](https://www.fema.gov/glossary/flood-zones). "
        "The county's DCAT feed describes every sublayer of this service as "
        "'Zoning District Boundaries', which is wrong for the flood "
        "sublayers; the description here was not copied from it."
    ),
    "streets": (
        "The county maintains this centerline file for the wider "
        "metropolitan core, not just the county. Derived from the published "
        "data: 65,415 segments have `COUNTYLEFT = 'SAINT LOUIS COUNTY'`, "
        "15,484 have `'SAINT LOUIS CITY'`, and the remainder fall in "
        "Jefferson, Franklin, St. Charles and Madison counties. The city "
        "segments overlap the companion City of St. Louis catalog's own "
        "`streets` collection; this is the one intentional overlap between "
        "the two catalogs. Filter on `COUNTYLEFT` to get county-only "
        "geometry."
    ),
    "municipal-boundaries": (
        "Derived from the published data: 126 polygons naming 87 distinct "
        "municipalities, plus 37 polygons tagged `UNINCORPORATED`. A "
        "municipality may appear as several polygons where its territory is "
        "not contiguous."
    ),
    "esn-boundaries": (
        "An Emergency Service Number identifies a combination of responding "
        "agencies, so a 911 call can be routed. The county populates "
        "`MUNICIPALITY`, `POLICE`, `FIRE`, `EMS`, `PSAP`, `FIREDISPATCH` and "
        "`EMSDISPATCH` per polygon, which makes this one of the richest "
        "layers in the catalog for styling: 151 polygons, one per distinct "
        "ESN, naming 13 dispatch centres. `PRECINCT` is present in the "
        "schema but null on every row; it is kept so the schema matches "
        "the source, and no style uses it.\n"
        "UPSTREAM DEFECT: neither of the county's two exports of this layer "
        "is complete, and they fail in different ways. The GeoJSON export "
        "returns 1,359 rows, of which only 151 are intact; the other 1,208 "
        "have every attribute stripped to null and coordinates near "
        "longitude 7, latitude 9 - the Gulf of Guinea - while declaring "
        "WGS84. The shapefile export returns 1,208 rows with correct State "
        "Plane coordinates and correct attributes on the same row, but "
        "1,057 of them carry no geometry: 906 are attribute-only records "
        "and 151 are empty shells. The two exports agree on how much of "
        "this layer is actually mappable, which is 151 polygons, so this "
        "collection is built from the shapefile export filtered to the "
        "records that have a geometry. The attribute-only records are not "
        "included; a consumer who needs them should go to the source.\n"
        "The agency name columns carry stray whitespace upstream. Derived "
        "against this collection's 151 rows: `PSAP` has 14 distinct raw "
        "values but 13 real agencies, because one `FLORISSANT PD` carries a "
        "trailing carriage return and newline. `POLICE` collapses from 54 "
        "to 53 and `EMS` from 35 to 34 the same way; `FIRE` is already "
        "clean at 42. The derived `PSAP_CLEAN`, `POLICE_CLEAN`, "
        "`FIRE_CLEAN` and `EMS_CLEAN` columns trim and collapse that "
        "whitespace; the originals are kept unchanged alongside them. "
        "Styles use the derived columns."
    ),
    "fire-districts": (
        "The county's `FD_TYPE` spells one category two ways: "
        "`FIRE PROTECTION DISTRCT` on 25 polygons and "
        "`FIRE PROTECTION DISTRICT` on 2. Styling on the raw column would "
        "split one category across two legend entries, so a derived "
        "`DISTRICT_TYPE` column normalizes the spelling and maps the two "
        "null rows to `UNRECORDED`. `FD_TYPE` is kept unchanged."
    ),
    "tax-code-boundaries": (
        "A tax code is the combination of taxing districts that applies to a "
        "property. The county publishes no decoder for the `LABELTXT` and "
        "`VEP_ID` integers, so they are carried through undescribed rather "
        "than guessed at."
    ),
    "patrol-areas": (
        "The county's own item description records this layer as 'Current St. "
        "Louis County Patrol areas. Updated: June 27, 2017', so the "
        "boundaries may predate later precinct changes. The county also "
        "publishes a second, differently-named patrol-area item; this "
        "collection mirrors `SLCPD_Patrol_Areas`."
    ),
}


def fetch_cmd(cid: str) -> str:
    s = SOURCES[cid]
    if s["route"] == "agol":
        return (f"curl -G '{AGOL}/{s['service_name']}/FeatureServer/0/query' "
                f"--data-urlencode 'where=1=1' --data-urlencode 'outFields=*' "
                f"--data-urlencode 'outSR=102696' --data-urlencode 'f=json'")
    if s["route"] == "hub-shp":
        return (f"curl -L '{HUB_DL}/{s['item']}/shapefile"
                f"?layers={s.get('sublayer')}' -o layer.zip")
    sub = s.get("sublayer")
    if sub == "1+2":
        return (f"curl -L '{HUB_DL}/{s['item']}/geojson?layers=1'  # and layers=2")
    return f"curl -L '{HUB_DL}/{s['item']}/geojson?layers={sub}'"


def write(cid: str) -> None:
    s = SOURCES[cid]
    d = CATALOG / coll_rel(cid) / ".portolan"
    d.mkdir(parents=True, exist_ok=True)

    crs = {"agol": CRS_AGOL, "hub-shp": CRS_HUB_SHP}.get(
        s["route"], CRS_HUB)
    notes = [
        f"Mirrored from the St. Louis County Geospatial Data Center on "
        f"2026-12-09. Upstream service: {s['service'] if 'service' in s else AGOL + '/' + s['service_name'] + '/FeatureServer'}",
        crs,
    ]
    if cid in NOTES:
        notes.append(NOTES[cid])
    notes.append(f"Fetch command:\n\n    {fetch_cmd(cid)}\n")
    notes.append(DISCLAIMER)

    lines = [
        f"title: {s['title']!r}",
        "description: |",
    ]
    for ln in s["description"].split("\n"):
        lines.append(f"  {ln}")
    lines += [
        f"source_url: {portal_page(cid)!r}",
        f"attribution: {'St. Louis County GIS Service Center'!r}",
        "providers:",
        f"  - name: \"St. Louis County — {s['department']}\"",
        "    roles: [\"producer\", \"licensor\"]",
        f"    url: {portal_page(cid)!r}",
        f"  - name: {HOST[0]!r}",
        "    roles: [\"host\"]",
        f"    url: {HOST[1]!r}",
        "processing_notes: |",
    ]
    for block in notes:
        for ln in block.split("\n"):
            lines.append(f"  {ln}" if ln else "")
        lines.append("")

    (d / "metadata.yaml").write_text("\n".join(lines).rstrip() + "\n")
    print(f"  {cid}")


def main() -> int:
    for cid in (sys.argv[1:] or list(SOURCES)):
        write(cid)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
