# AGENTS.md — St. Louis County Open Data (Cloud-Native Mirror)

A mirror of 13 layers (88,789 features) from St. Louis County, Missouri's Geospatial Data Center, converted to GeoParquet and PMTiles. The county publishes these as ArcGIS services and file downloads; nothing upstream is queryable without downloading a whole layer first.

## Querying this data with an agent

1. **Read this catalog's AGENTS.md tree** -- this file, then the per-group AGENTS.md linked by `rel: agents` on each `catalog.json`/`collection.json` for the layer you need -- each carries tested DuckDB queries, join keys, and quirks.

2. **Load the reading-portolan skill** -- the definitive guide for querying any Portolan catalog (STAC metadata, DuckDB over GeoParquet/Parquet, COGs, PMTiles maps, cross-collection joins). Claude Code: `/plugin marketplace add portolan-sdi/portolan-skills` then `/plugin install portolan@portolan-skills`. No plugin support? Read it raw: https://raw.githubusercontent.com/portolan-sdi/portolan-skills/main/skills/reading-portolan/SKILL.md Ground truth for the format is the [Portolan specification](https://github.com/portolan-sdi/portolan-spec).

3. Geometry here is WGS84 (EPSG:4326); see [CRS](#crs) below for the county's native CRS and the caveats on reprojecting.

4. Browsing or an LLM-ready summary: the [314maps data browser](https://research.taylorgeospatial.org/314maps/) and its [llms.txt](https://research.taylorgeospatial.org/314maps/llms.txt) mirror this catalog's data for humans and agents; [registry.portolan-sdi.org](https://registry.portolan-sdi.org) lists every other registered Portolan catalog.

## The city/county split — read this first

**St. Louis City is not in St. Louis County.** The city separated from the county in 1876 and is an independent city. They are separate jurisdictions with separate governments and separate open data portals.

This catalog covers the **county**. The **city** is mirrored separately at [the companion city catalog](https://source.coop/tge-labs/st-louis-open-data-mirror). If you are looking for city parcels, city crime, or city neighbourhoods, they are there, not here.

The one place the two overlap is `streets`: the county's street centreline file includes 15,484 segments inside the city. That is the county's own file, mirrored as published rather than clipped. Scope with `COUNTYLEFT` when you need one jurisdiction.

## Collections

### Urban Planning

- `urban-planning/county-boundary` — County Boundary, 1 features
- `urban-planning/municipal-boundaries` — Municipal Boundaries, 126 features
- `urban-planning/zoning` — Zoning in Unincorporated Areas, 2,605 features

### County Services

- `county-services/zip-codes` — ZIP Codes, 51 features
- `county-services/council-districts` — County Council Districts (2022 Plan), 7 features
- `county-services/tax-code-boundaries` — Tax Code Boundaries, 126 features

### Natural Disaster And Environmental

- `natural-disaster-and-environmental/flood-hazard` — FEMA Flood Hazard Areas, 4,120 features

### Parks

- `parks/county-parks` — County Park Boundaries, 70 features

### Emergency Communications

- `emergency-communications/esn-boundaries` — Emergency Service Number (ESN) Boundaries, 151 features
- `emergency-communications/fire-districts` — Fire Districts, 60 features

### Police

- `police/police-departments` — Police Departments, 103 features
- `police/patrol-areas` — County Police Patrol Areas, 8 features

### Transportation

- `transportation/streets` — Street Centerlines, 81,361 features

## Access patterns

Every collection has a GeoParquet and a PMTiles asset under `https://data.source.coop/tge-labs/st-louis-county-open-data-mirror/<group>/<collection>/`. Query the parquet directly over HTTP with DuckDB; no download step is needed.

```sql
INSTALL spatial; LOAD spatial;
SELECT MUNICIPALITY, MUNICODE
FROM read_parquet('https://data.source.coop/tge-labs/st-louis-county-open-data-mirror/urban-planning/municipal-boundaries/municipal-boundaries.parquet')
LIMIT 5;
```

Human-readable pages are on `source.coop`; raw bytes are on `data.source.coop`.

## CRS

All geometry is WGS84 (EPSG:4326). The county's native CRS is ESRI:102696 (NAD83 / Missouri East, US survey feet). Layers taken through the county's Hub download API arrive already reprojected to WGS84 and the native coordinates are not recoverable through that route, so the native CRS is not preserved anywhere in this catalog. Where a layer publishes an area column, that figure was computed upstream in the native CRS and is more trustworthy than an area recomputed from these geometries.

## Gotchas in this environment

`ST_Transform` and `ST_Area_Spheroid` return Infinity or NaN in DuckDB spatial 1.4.1 on macOS arm64. No recipe in this catalog reprojects or computes geodesic area; they use the publisher's area columns instead. If you need a projected area, do it outside DuckDB.

Four layers carry defects the county has not fixed, and each collection's README says so plainly: the zoning GeoJSON export lands off the Oregon coast, the ESN exports are each incomplete in a different way, the fire district type is misspelled, and the patrol area population and precinct values are swapped. None of these were silently corrected; where a derived column fixes one, the original is kept beside it.

## A cross-catalog query

County municipal boundaries and city streets come from the two different catalogs, and join over HTTP without a download:

```sql
INSTALL spatial; LOAD spatial;
-- County street segments that fall inside the City of St. Louis,
-- which is the one intentional overlap between the two catalogs.
SELECT count(*) AS city_segments_in_county_file
FROM read_parquet('https://data.source.coop/tge-labs/st-louis-county-open-data-mirror/transportation/streets/streets.parquet')
WHERE COUNTYLEFT = 'SAINT LOUIS CITY';
```

## License

St. Louis County publishes this data without an open license. The county's disclaimer applies: it makes no warranty for fitness of use, and asks that business decisions be validated with the appropriate agency first. The collections carry `license: other` with the county's terms as `license_url`. This mirror does not add permissions the county did not grant.

The county's historic aerial imagery is **not** mirrored here. The county states that due to restrictions on access and usage rights, those images cannot be shared with outside individuals or organizations.
