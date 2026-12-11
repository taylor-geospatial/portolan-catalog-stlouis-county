#!/usr/bin/env python3
"""Render each collection's thumbnail over a vector basemap.

The basemap comes from https://tiles.portolan-sdi.org/, the Portolan tile
service: a MapLibre style, vector tiles, fonts and sprites on one public
host, so the thumbnail gets street context and place labels without an API
key and without Esri's raster canvas.

Usage:
    python3 tools/make_thumbnails.py [collection-id ...]

Needs chiitiler listening on $PORT (tools/start_chiitiler.sh) and a local
PMTiles file per collection.
"""
import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CATALOG = ROOT / "catalog"
WORK = Path(os.environ.get("WORK", "/tmp/portolan-thumbs"))
PORT = os.environ.get("PORT", "13579")
# 900 px at quality 78: still sharp on a retina card (the browser draws
# these at 350-700 px) and about half the bytes of 1024 at 88, which
# matters because 20 of them are committed to the repository.
SIZE = int(os.environ.get("SIZE", "900"))
QUALITY = int(os.environ.get("QUALITY", "78"))
TILES = "https://tiles.portolan-sdi.org"
# Grayscale, not the colour basemap: the county's own palette is what the
# card should read as data. protomaps-light draws its own green parks and
# blue water, which compete with a thematic fill and make a sparse layer
# look like basemap decoration.
BASEMAP = os.environ.get("BASEMAP", "protomaps-grayscale")
TARGET_ASPECT = 1.5
MARGIN = 0.08

# Collections whose features are too small to read at the county's full
# extent. Each is (centre lon, centre lat, zoom), chosen from a measured
# cluster rather than by eye; see tools/README or the commit that added it.
WINDOWS = {
    "county-parks": (-90.50, 38.52, 11.6),
    # The parks subcatalog holds only that collection, so it needs the same
    # window; at the county's extent 70 small polygons read as nothing.
    "parks": (-90.50, 38.52, 11.6),
}


def basemap_style():
    """Fetch the basemap style once and inline its tile URLs.

    A MapLibre `url` source makes the renderer fetch TileJSON itself, which
    it does not always do; the tiles array is unambiguous.
    """
    cache = WORK / f"{BASEMAP}.json"
    if not cache.exists():
        WORK.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(
                f"{TILES}/basemaps/styles/{BASEMAP}.json", timeout=30) as r:
            cache.write_bytes(r.read())
    style = json.loads(cache.read_text())
    for key, src in style.get("sources", {}).items():
        url = src.pop("url", None)
        if url:
            tj_cache = WORK / f"tilejson-{key}.json"
            if not tj_cache.exists():
                with urllib.request.urlopen(url, timeout=30) as r:
                    tj_cache.write_bytes(r.read())
            tj = json.loads(tj_cache.read_text())
            src["tiles"] = tj["tiles"]
            src["minzoom"] = tj.get("minzoom", 0)
            src["maxzoom"] = tj.get("maxzoom", 15)
    return style


def read_collection(cdir: Path):
    c = json.loads((cdir / "collection.json").read_text())
    style = thumb = thumb_type = None
    for a in c.get("assets", {}).values():
        roles = a.get("roles", [])
        if "style" in roles and "default" in roles:
            style = cdir / a["href"].lstrip("./")
        if "thumbnail" in roles:
            thumb = cdir / a["href"].lstrip("./")
            thumb_type = a.get("type", "image/jpeg")
    pmtiles = None
    for l in c.get("links", []):
        if l.get("rel") == "pmtiles":
            pmtiles = cdir / l["href"].lstrip("./")
    bbox = c["extent"]["spatial"]["bbox"][0]
    return dict(style=style, pmtiles=pmtiles, thumb=thumb,
                fmt=(thumb_type or "image/jpeg").split("/")[-1],
                bbox=bbox, count=c.get("table:row_count"))


def frame(bbox):
    """Reshape to 3:2 in Web Mercator, keeping the centre."""
    import math

    def y(lat):
        lat = max(min(lat, 85.0511), -85.0511)
        return math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))

    def lat(y_):
        return math.degrees(2 * math.atan(math.exp(y_)) - math.pi / 2)

    w, s, e, n = bbox
    # Both axes in Web Mercator units, or the aspect ratio is out by the
    # 180/pi between degrees of longitude and mercator y.
    x0, x1 = math.radians(w), math.radians(e)
    y0, y1 = y(s), y(n)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    dx = (x1 - x0) * (1 + MARGIN) or 1e-4
    dy = (y1 - y0) * (1 + MARGIN) or 1e-4
    # Grow the short axis only, so nothing is cropped out of the frame.
    if dx / dy < TARGET_ASPECT:
        dx = dy * TARGET_ASPECT
    else:
        dy = dx / TARGET_ASPECT
    return "%.6f,%.6f,%.6f,%.6f" % (
        math.degrees(cx - dx / 2), lat(cy - dy / 2),
        math.degrees(cx + dx / 2), lat(cy + dy / 2))


def window(lon, lat, zoom):
    """A 3:2 frame of SIZE pixels centred on a point, at a chosen zoom."""
    import math

    span_x = 360.0 / (2 ** zoom) * (SIZE / 256.0)       # degrees of longitude
    span_y = span_x / TARGET_ASPECT * math.cos(math.radians(lat))
    return "%.6f,%.6f,%.6f,%.6f" % (lon - span_x / 2, lat - span_y / 2,
                                    lon + span_x / 2, lat + span_y / 2)


def build_style(meta, use_basemap=True, labels=True):
    data = json.loads(Path(meta["style"]).read_text())
    header = Path(meta["pmtiles"]).open("rb").read(127)
    minz, maxz = header[100], header[101]
    src = {"type": "vector",
           "tiles": ["pmtiles://%s/{z}/{x}/{y}" % meta["pmtiles"]],
           "minzoom": minz, "maxzoom": maxz}
    sources = {k: dict(src) for k in data.get("sources", {})} or {"data": src}
    # The collection's own symbol layers need fonts the published style does
    # not name; the basemap's labels carry the place context instead.
    layers = [l for l in data.get("layers", []) if l.get("type") != "symbol"]

    out = {"version": 8, "sources": sources,
           "layers": [{"id": "bg", "type": "background",
                       "paint": {"background-color": "#ffffff"}}]}
    if use_basemap:
        base = basemap_style()
        out["glyphs"] = base.get("glyphs")
        out["sprite"] = base.get("sprite")
        out["sources"].update(base["sources"])
        base_layers = base["layers"]
        if not labels:
            base_layers = [l for l in base_layers if l.get("type") != "symbol"]
        out["layers"] += base_layers
    out["layers"] += layers
    return out


def group_style(cdirs):
    """One style drawing every collection in a subcatalog, bottom to top.

    Source keys are namespaced per collection: two collections both call
    their source `data`, and merging them would silently drop one.
    """
    base = basemap_style()
    out = {"version": 8, "glyphs": base.get("glyphs"),
           "sprite": base.get("sprite"),
           "sources": dict(base["sources"]),
           "layers": [{"id": "bg", "type": "background",
                       "paint": {"background-color": "#ffffff"}}]
           + base["layers"]}
    for cdir in cdirs:
        m = read_collection(cdir)
        if not (m["style"] and m["pmtiles"]):
            continue
        header = Path(m["pmtiles"]).open("rb").read(127)
        data = json.loads(Path(m["style"]).read_text())
        prefix = cdir.name
        for key in (data.get("sources") or {"data": None}):
            out["sources"][f"{prefix}:{key}"] = {
                "type": "vector",
                "tiles": ["pmtiles://%s/{z}/{x}/{y}" % m["pmtiles"]],
                "minzoom": header[100], "maxzoom": header[101]}
        for layer in data.get("layers", []):
            if layer.get("type") == "symbol":
                continue
            layer = dict(layer)
            layer["id"] = f"{prefix}-{layer['id']}"
            layer["source"] = f"{prefix}:{layer.get('source', 'data')}"
            out["layers"].append(layer)
    return out


def group_bbox(cdirs):
    boxes = [read_collection(c)["bbox"] for c in cdirs]
    return [min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[2] for b in boxes), max(b[3] for b in boxes)]


def render(style, bbox, size, outfile, fmt, quality):
    url = (f"http://localhost:{PORT}/clip.{fmt}"
           f"?bbox={bbox}&size={size}&quality={quality}")
    body = json.dumps({"style": style})
    r = subprocess.run(
        ["curl", "-s", "-X", "POST", url, "-H", "Content-Type: application/json",
         "--data-binary", "@-", "-o", str(outfile), "-w", "%{http_code}"],
        input=body, capture_output=True, text=True)
    return r.stdout.strip()


def render_groups(wanted):
    """A card image for each subcatalog: every collection it holds, drawn
    together over the basemap."""
    rows = []
    for cat in sorted(CATALOG.glob("*/catalog.json")):
        gdir = cat.parent
        if wanted and gdir.name not in wanted:
            continue
        cdirs = sorted(d.parent for d in gdir.glob("*/collection.json"))
        if not cdirs:
            continue
        out = gdir / f"{gdir.name}.thumb.jpg"
        bbox = (window(*WINDOWS[gdir.name]) if gdir.name in WINDOWS
                else frame(group_bbox(cdirs)))
        code = render(group_style(cdirs), bbox, SIZE, out, "jpeg", QUALITY)
        size = out.stat().st_size if code == "200" else 0
        print(f"{gdir.name:34s} http={code} collections={len(cdirs)} "
              f"bytes={size}")
        rows.append((gdir.name, code))
    bad = [r for r in rows if r[1] != "200"]
    print(f"\n{len(rows)} group image(s), {len(bad)} problem(s)")
    return 1 if bad else 0


def main():
    WORK.mkdir(parents=True, exist_ok=True)
    args = [a for a in sys.argv[1:] if a != "--groups"]
    if "--groups" in sys.argv:
        return render_groups(set(args))
    wanted = set(args)
    rows = []
    for cj in sorted(CATALOG.glob("*/*/collection.json")):
        cdir = cj.parent
        if wanted and cdir.name not in wanted:
            continue
        m = read_collection(cdir)
        if not (m["style"] and m["pmtiles"] and m["thumb"]):
            print(f"skip {cdir.name}: missing style, pmtiles or thumbnail")
            continue
        if cdir.name in WINDOWS:
            bbox = window(*WINDOWS[cdir.name])
        else:
            bbox = frame(m["bbox"])
        style = build_style(m)
        (WORK / "style.json").write_text(json.dumps(style))
        code = render(style, bbox, SIZE, m["thumb"], m["fmt"], QUALITY)
        # Gate 1: the same frame with the data alone, against an empty frame.
        probe = build_style(m, use_basemap=False)
        render(probe, bbox, 256, WORK / "probe.png", "png", 100)
        blank = {"version": 8, "sources": {}, "layers": [
            {"id": "bg", "type": "background",
             "paint": {"background-color": "#ffffff"}}]}
        render(blank, bbox, 256, WORK / "blank.png", "png", 100)
        ps = (WORK / "probe.png").stat().st_size
        bs = (WORK / "blank.png").stat().st_size
        gate = ("FAIL-empty" if (WORK / "probe.png").read_bytes()
                == (WORK / "blank.png").read_bytes()
                else "WARN-sparse" if ps < bs * 1.15 else "PASS")
        size = m["thumb"].stat().st_size if code == "200" else 0
        if code != "200":
            print(f"FAIL {cdir.name} http={code}: "
                  f"{m['thumb'].read_text(errors='replace')[:120]}")
        rows.append((cdir.name, code, gate, ps, bs, size))
        print(f"{cdir.name:28s} http={code} gate1={gate:11s} "
              f"probe={ps:6d} blank={bs:6d} bytes={size}")
    bad = [r for r in rows if r[1] != "200" or r[2] == "FAIL-empty"]
    print(f"\n{len(rows)} rendered, {len(bad)} problem(s)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
