#!/usr/bin/env python3
"""Render the catalog logo from the county boundary itself.

A silhouette of the thing the catalog is about, rather than an abstract mark:
it reads at 32px as a shape, and it is drawn from the published data, so it
cannot drift from what the catalog contains. Palette matches the catalog's
styles (terra on sand), which is deliberately unlike the city catalog's blue.
"""
import pathlib
import subprocess

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt                      # noqa: E402
from matplotlib.patches import FancyBboxPatch        # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "catalog/urban-planning/county-boundary/county-boundary.parquet"
OUT = ROOT / "catalog/logo.png"

TERRA, SAND = "#8c4a2f", "#f2e6d4"

wkt = subprocess.run(
    ["duckdb", "-noheader", "-list", "-c",
     f"INSTALL spatial; LOAD spatial; "
     f"SELECT ST_AsText(ST_Simplify(geometry, 0.0015)) "
     f"FROM read_parquet('{SRC}');"],
    capture_output=True, text=True, check=True).stdout.strip()

rings = []
for chunk in wkt.replace("MULTIPOLYGON", "").split(")),"):
    pts = []
    for pair in chunk.replace("(", " ").replace(")", " ").split(","):
        bits = pair.split()
        if len(bits) == 2:
            try:
                pts.append((float(bits[0]), float(bits[1])))
            except ValueError:
                pass
    if len(pts) > 3:
        rings.append(pts)
if not rings:
    raise SystemExit("no rings parsed from the county boundary")

fig, ax = plt.subplots(figsize=(5.12, 5.12), dpi=100)
fig.patch.set_alpha(0)
ax.set_axis_off()
ax.add_patch(FancyBboxPatch((0.02, 0.02), 0.96, 0.96,
                            boxstyle="round,pad=0,rounding_size=0.14",
                            transform=ax.transAxes, facecolor=SAND,
                            edgecolor="none", zorder=0))
big = max(rings, key=len)
xs, ys = zip(*big)
pad = 0.06 * max(max(xs) - min(xs), max(ys) - min(ys))
for r in rings:
    rx, ry = zip(*r)
    ax.fill(rx, ry, facecolor=TERRA, edgecolor=TERRA, linewidth=1.2, zorder=1)
ax.set_xlim(min(xs) - pad, max(xs) + pad)
ax.set_ylim(min(ys) - pad, max(ys) + pad)
ax.set_aspect(1 / 0.78)          # rough lat correction at 38.6N
fig.savefig(OUT, transparent=True, bbox_inches="tight", pad_inches=0.02)
print(f"{OUT.relative_to(ROOT)}  {OUT.stat().st_size/1024:.1f} KB  "
      f"{len(rings)} ring(s)")
