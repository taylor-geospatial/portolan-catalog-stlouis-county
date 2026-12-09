#!/usr/bin/env python3
"""Register every style file as a collection asset.

`portolan add` registers the full set of styles only when it creates a
collection.json from scratch. On a --force update of an existing collection it
leaves the extra styles on disk unregistered, so a collection that has four
styles advertises one and the data browser offers no way to reach the other
three (portolan-cli 0.8.0). This registers them deterministically.

Title comes from the style's own `name`, and the asset also carries the
style's `metadata.description`, so a reader sees what a style is for before
loading it. Exactly one style keeps the `default` role (PORTO-CORE-070).
"""
import json
import pathlib
import sys

STYLE_MEDIA = "application/vnd.mapbox.style+json"


def main(argv):
    root = pathlib.Path(__file__).resolve().parent.parent / "catalog"
    changed = 0
    for cj in sorted(root.rglob("collection.json")):
        cid = cj.parent.name
        if argv and cid not in argv:
            continue
        sdir = cj.parent / "styles"
        if not sdir.is_dir():
            continue
        doc = json.loads(cj.read_text())
        assets = doc["assets"]

        # Which style is the default: keep whatever already holds the role,
        # else default.json.
        current_default = next(
            (k for k, v in assets.items()
             if "style" in v.get("roles", []) and "default" in v.get("roles", [])),
            None)

        for f in sorted(sdir.glob("*.json")):
            key = f"styles/{f.stem}"
            style = json.loads(f.read_text())
            is_default = (key == current_default
                          or (current_default is None and f.stem == "default"))
            entry = assets.get(key, {})
            entry["href"] = f"./styles/{f.name}"
            entry["type"] = STYLE_MEDIA
            if style.get("name"):
                entry["title"] = style["name"]
            desc = (style.get("metadata") or {}).get("description")
            if desc:
                entry["description"] = desc
            entry["roles"] = ["style", "default"] if is_default else ["style"]
            # file:size and file:checksum are recomputed by portolan check --fix
            entry.pop("file:size", None)
            entry.pop("file:checksum", None)
            assets[key] = entry
            changed += 1

        n = sum(1 for v in assets.values() if "style" in v.get("roles", []))
        d = sum(1 for v in assets.values() if "default" in v.get("roles", []))
        cj.write_text(json.dumps(doc, indent=2) + "\n")
        print(f"  {cid:22} {n} styles, {d} default")
    print(f"\n{changed} style assets written")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
