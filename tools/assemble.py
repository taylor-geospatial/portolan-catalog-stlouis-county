#!/usr/bin/env python3
"""Assemble catalog/<group>/<id>/<id>.parquet from staged parquet.

Conversion settings follow the Portolan conversion defaults: zstd, a
covering bbox column with statistics, bbox row ordering, and modest row
groups so a ranged read fetches little.

Noise columns are dropped: Esri's cached shape area/length duplicate what
the geometry already carries, and the edit-tracking user columns are
internal bookkeeping. `last_edited_date` is kept - it tells a consumer how
fresh a row is.

Usage: python3 tools/assemble.py [collection-id ...]   (default: all)
"""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from sources import SOURCES, coll_rel

ROOT = Path(__file__).resolve().parent.parent
STAGING = ROOT / "staging" / "parquet"
CATALOG = ROOT / "catalog"

def lco(rows: int) -> list:
    """Conversion options. Row groups are sized so even a small collection
    gets several of them: one row group means a reader can skip nothing,
    which portolan flags as PTL-DAT-006. Aim for ~8 groups, floor 500.
    """
    rg = max(500, min(20000, rows // 8 or 1))
    return [
        "-lco", "COMPRESSION=ZSTD",
        "-lco", "WRITE_COVERING_BBOX=YES",
        "-lco", "SORT_BY_BBOX=YES",
        "-lco", f"ROW_GROUP_SIZE={rg}",
    ]

# Esri bookkeeping that adds nothing a consumer can use.
DROP = {
    "Shape__Area", "Shape__Length", "ShapeSTArea", "ShapeSTLength",
    "Shapearea", "Shapelen", "Shape.STArea()", "Shape.STLength()",
    "Shape_Leng",
    "ShapeSTAre", "ShapeSTLen", "Shape__Are", "Shape__Len",
    "created_us", "last_edite", "SUM_Shape_", "created_user", "last_edited_user",
    "geometry_bbox",
}


def columns(path: Path) -> list[str]:
    out = subprocess.run(
        ["duckdb", "-noheader", "-list", "-c",
         f"DESCRIBE SELECT * FROM read_parquet('{path}');"],
        capture_output=True, text=True, check=True).stdout
    return [ln.split("|")[0] for ln in out.strip().splitlines() if ln.strip()]


def assemble(cid: str) -> None:
    src = STAGING / f"{cid}.parquet"
    if not src.exists():
        print(f"  !! {cid}: no staged parquet at {src}")
        return
    dest_dir = CATALOG / coll_rel(cid)
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{cid}.parquet"

    rows = int(subprocess.run(
        ["duckdb", "-noheader", "-list", "-c",
         f"SELECT count(*) FROM read_parquet('{src}');"],
        capture_output=True, text=True, check=True).stdout.strip())
    keep = [c for c in columns(src) if c not in DROP]
    if "geometry" not in keep:
        print(f"  !! {cid}: no geometry column")
        return
    sel = ", ".join(f'"{c}"' for c in keep)

    if dest.exists():
        dest.unlink()
    cmd = ["ogr2ogr", "-f", "Parquet", str(dest), str(src),
           "-sql", f"SELECT {sel} FROM \"{src.stem}\"", *lco(rows)]
    # The six ArcGIS Online layers arrive in the county's native
    # ESRI:102696 (NAD83 / Missouri East, US feet). The GeoParquet we write
    # for them is correct - full PROJJSON carrying authority ESRI, code
    # 102696 - but portolan-cli 0.8.0 looks that id up as "EPSG:102696",
    # which PROJ cannot resolve, so it cannot reproject the bbox and leaves
    # the STAC extent in feet (invalid: "west longitude 752487 out of
    # range"). Until that is fixed upstream we reproject these to WGS84 so
    # the whole catalog shares one CRS and every extent is valid. Nothing is
    # lost: the fetch command in each collection's processing notes returns
    # the native coordinates straight from the county.
    if SOURCES[cid]["route"] == "agol":
        cmd += ["-s_srs", "ESRI:102696", "-t_srs", "EPSG:4326"]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        print(f"  !! {cid}: {proc.stderr[-300:]}")
        return
    # ogr2ogr's SORT_BY_BBOX does not produce row groups a reader can skip:
    # portolan flags the result PTL-DAT-006 (no locality) and PTL-DAT-007 (no
    # per-row-group stats). gpio's Hilbert ordering does, so anything with
    # more than one row group goes through it.
    if rows > 500:
        tmp = dest.with_suffix(".hilbert.parquet")
        # gpio defaults to 49,152 rows per group, which puts a mid-sized
        # collection in a single group. Aim for ~8 groups. gpio snaps a
        # request above 2,048 to a whole writer vector, so stay at or under
        # that to get the number asked for.
        rg = max(256, min(2048, rows // 8))
        h = subprocess.run(["gpio", "sort", "hilbert", str(dest), str(tmp),
                            "--add-bbox", "--row-group-size", str(rg)],
                           capture_output=True, text=True)
        if h.returncode == 0 and tmp.exists():
            tmp.replace(dest)
        else:
            print(f"  !! {cid}: hilbert sort failed: {h.stderr[-200:]}")

    size = dest.stat().st_size
    import pyarrow.parquet as pq
    rg = pq.ParquetFile(dest).metadata.num_row_groups
    print(f"  {cid:22} {len(keep)-1:2} cols  {size/1e6:7.2f} MB  "
          f"{rows} rows / {rg} row groups")


def main() -> int:
    ids = sys.argv[1:] or list(SOURCES)
    for cid in ids:
        if cid not in SOURCES:
            print(f"  !! unknown collection {cid}")
            continue
        assemble(cid)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
