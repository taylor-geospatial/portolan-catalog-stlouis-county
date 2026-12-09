#!/usr/bin/env python3
"""Verify every match/step branch in every style exists in the data.

A legend listing categories the data lacks is the most common visible
defect in a new catalog, and `portolan check` does not catch it. This walks
each style's expressions, pulls the property and its branch values, and
queries the parquet for them.

With --live it queries the published URLs instead of local files. CI uses
that form, because the data files are not committed to this repository -
they live in the Source Cooperative bucket - so there is nothing local for
CI to read.
"""
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from sources import SOURCES, coll_rel

CATALOG = Path(__file__).resolve().parent.parent / "catalog"
BASE = "https://data.source.coop/tge-labs/st-louis-county-open-data-mirror"


def distinct(parquet, prop: str) -> set:
    out = subprocess.run(
        ["duckdb", "-noheader", "-list", "-c",
         f'SELECT DISTINCT "{prop}"::VARCHAR FROM read_parquet(\'{parquet}\');'],
        capture_output=True, text=True)
    if out.returncode != 0:
        return None
    # Do NOT strip: a value that is itself whitespace is a real value.
    # The zoning layer has 5 polygons whose ZONING is a single space.
    return set(out.stdout.split("\n")[:-1])


def walk(node, found):
    """Collect (op, prop, [branch values]) from match/step expressions."""
    if isinstance(node, list) and node and node[0] in ("match", "step"):
        op = node[0]
        inp = node[1]
        # Only check a match keyed DIRECTLY on a property. repeat_fill()
        # keys on ["%", ["get", p], n], where the branch values are modulo
        # results rather than values of p, so there is nothing to verify
        # against the data.
        prop = None
        probe = inp
        while (isinstance(probe, list) and len(probe) == 2
               and probe[0] in ("to-number", "to-string")):
            probe = probe[1]
        if isinstance(probe, list) and len(probe) > 1 and probe[0] == "get":
            prop = probe[1]
        if prop:
            if op == "match":
                vals = node[2:-1][0::2]
            else:
                vals = node[3::2]
            found.append((op, prop, vals))
    if isinstance(node, list):
        for x in node:
            walk(x, found)
    elif isinstance(node, dict):
        for x in node.values():
            walk(x, found)


def main() -> int:
    live = "--live" in sys.argv
    problems = 0
    checked = 0
    for cid in SOURCES:
        cdir = CATALOG / coll_rel(cid)
        parquet = (f"{BASE}/{coll_rel(cid)}/{cid}.parquet" if live
                   else cdir / f"{cid}.parquet")
        sdir = cdir / "styles"
        if not sdir.exists():
            continue
        for sf in sorted(sdir.glob("*.json")):
            obj = json.loads(sf.read_text())
            found = []
            walk(obj.get("layers", []), found)
            for op, prop, vals in found:
                have = distinct(parquet, prop)
                if have is None:
                    print(f"✗ {cid}/{sf.name}: no column '{prop}'")
                    problems += 1
                    continue
                if op == "step":
                    continue  # numeric thresholds, not category values
                missing = [v for v in vals if str(v) not in have]
                checked += len(vals)
                if missing:
                    print(f"✗ {cid}/{sf.name}: '{prop}' branches absent "
                          f"from data: {missing[:8]}")
                    problems += 1
    where = "published URLs" if live else "local files"
    print(f"\n{checked} match branches checked against {where}; "
          f"{problems} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
