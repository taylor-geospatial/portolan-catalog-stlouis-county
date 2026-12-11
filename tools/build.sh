#!/usr/bin/env bash
# Rebuild the catalog from staging/parquet. Order matters.
#
# Steps 2-9 run after any change to the data or to the tools, because each
# one writes something a later step reads. Several exist only to work around
# portolan-cli 0.8.0 behaviour; each script's docstring says which.
set -euo pipefail
cd "$(dirname "$0")/.."

echo "== 1. staging -> catalog, reproject, drop noise, Hilbert order"
python3 -I tools/assemble.py

echo "== 2. per-collection .portolan/metadata.yaml"
python3 -I tools/write_metadata.py >/dev/null

echo "== 3. STAC: collections, tiles, thumbnails"
( cd catalog && portolan add . --force )

echo "== 4. column descriptions (portolan derives names and types only)"
python3 -I tools/write_columns.py | tail -1

echo "== 5. styles, then verify every match branch exists in the data"
python3 -I tools/make_styles.py >/dev/null
python3 -I tools/check_styles.py | tail -1

echo "== 6. register every style (portolan registers all only on create)"
python3 -I tools/register_styles.py | tail -1

echo "== 7. asset titles/descriptions, visual role, subcatalog sync time"
python3 -I tools/fix_assets.py | tail -1

echo "== 8. root links: city catalog, repository, issues"
python3 -I tools/add_crosslink.py >/dev/null

echo "== 8b. thumbnails over the Portolan tile service's basemap"
bash tools/start_chiitiler.sh
python3 -I tools/make_thumbnails.py | tail -1
python3 -I tools/make_thumbnails.py --groups | tail -1

echo "== 8c. subcatalog descriptions and card images"
python3 -I tools/write_group_meta.py | tail -1

echo "== 9. READMEs, then repair the generator's child links"
( cd catalog && portolan readme >/dev/null )
python3 -I tools/fix_readme_links.py

echo "== 10. agent guides, then run every recipe in them"
python3 -I tools/make_agents_county.py
python3 -I tools/check_agents_sql.py | tail -1

echo "== 11. validate"
( cd catalog && portolan check --fix >/dev/null 2>&1 || true )
( cd catalog && portolan check 2>&1 | grep -E "conform|✗" | head -3 )
( cd catalog && rashid check --json --all --no-data . 2>/dev/null | python3 -I -c \
    "import json,sys;d=json.load(sys.stdin);print(f\"rashid: {d['error_count']} errors, {d['warning_count']} warnings\")" )
