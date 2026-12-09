# St. Louis County Open Data — Portolan catalog

The pipeline that builds a cloud-native mirror of St. Louis County,
Missouri's [Geospatial Data Center](https://gis.stlouiscountymo.gov).

**The catalog itself is published at
[source.coop/tge-labs/st-louis-county-open-data-mirror](https://source.coop/tge-labs/st-louis-county-open-data-mirror).**
Start there, or at [`catalog/AGENTS.md`](catalog/AGENTS.md) if you are an
agent.

13 collections, 88,789 features, 48 styles. The county publishes these as
ArcGIS services and file exports; none of it is queryable without
downloading a whole layer first. This mirror is GeoParquet and PMTiles with
STAC metadata.

## St. Louis City is a different place

The city separated from the county in 1876 and is an independent city with
its own government and its own open data portal. It is mirrored separately
at
[st-louis-open-data-mirror](https://source.coop/tge-labs/st-louis-open-data-mirror).
The two catalogs overlap in exactly one place: the county's street
centreline file contains 15,484 segments inside the city, mirrored as the
county published it rather than clipped.

## Building

```bash
tools/build.sh
```

Data files are not committed. They are rebuilt from `staging/` and published
to the bucket; `tools/build.sh` runs the eleven steps in order and ends by
validating with both `portolan check` and `rashid`.

`tools/sources.py` is the source of truth: one entry per collection, with
the upstream item id, the route used to fetch it, and why.

## Publishing

```bash
cd catalog
set -a; . ../.env; set +a          # remote and endpoint
portolan push                      # files under ~8 MB
python3 ../tools/push_source_coop.py push --concurrency 2   # all of them
```

Source Cooperative's S3 gateway rejects obstore's multipart uploads and
stalls on its large single-part PUTs, so `portolan push` alone cannot upload
the three biggest collections (`flood-hazard`, `streets`, `zoning`).
`tools/push_source_coop.py` runs the same command with those two uploads
routed through boto3; its docstring records what was observed and when.

The seven subcatalog `AGENTS.md` files are not uploaded by `portolan push`
either, and are copied up separately.

## What the county's exports get wrong

Four defects are documented rather than silently corrected, each beside the
original column:

| Layer | Defect |
|---|---|
| `zoning` | The GeoJSON export places the layer off the Oregon coast; the shapefile export's `.prj` is also wrong. Built from the shapefile with the source CRS overridden, verified against the county boundary. |
| `esn-boundaries` | Neither export is complete. The GeoJSON strips attributes from 1,208 of 1,359 rows; the shapefile has correct attributes but no geometry on 1,057 of 1,208. Both agree on 151 mappable polygons. |
| `fire-districts` | `FD_TYPE` is misspelled on 25 of 60 rows, so styles use a derived `DISTRICT_TYPE`. |
| `patrol-areas` | The county's `Population` and `Precinct` values are swapped relative to their column names. |

## License

St. Louis County publishes this data without an open license, under a
disclaimer that it makes no warranty for fitness of use. The collections
carry `license: other` with the county's terms as `license_url`. This mirror
adds no permissions the county did not grant.

The county's historic aerial imagery is **not** mirrored: the county states
that due to restrictions on access and usage rights, those images cannot be
shared with outside individuals or organizations.
