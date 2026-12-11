#!/usr/bin/env python3
"""Post-process the READMEs `portolan readme` generates (pipeline step 7).

Four repairs, all idempotent:

1. Group README child links: the CLI doubles the group prefix
   (`business-and-industry/business-licenses` from inside
   business-and-industry/), and a bare directory href returns HTTP 400 on
   the data.source.coop gateway, which serves files only. Point each child
   at the collection's README.md, which resolves everywhere.
   Upstream report: the portolan-cli readme generator.
2. Group README child headings: title each entry with the collection's
   own title from collection.json instead of the raw id, and follow it
   with the first sentence of the collection description, so the group
   README works as a table of contents.
3. Every README whose directory has an AGENTS.md gets a pointer to it —
   the spec's documentation guidance wants the two linked.
4. The root README gets a Collections section listing the topic catalogs,
   so the catalog front page is a table of contents too.
"""

import json
import re
import sys
from pathlib import Path

CATALOG = Path(__file__).resolve().parent.parent / "catalog"

AGENTS_LINE = ("*Working with this data from code or an LLM agent? Read "
               "[AGENTS.md](AGENTS.md) — fields, quirks, joins, and "
               "runnable queries.*")


# "St. Louis County" is in almost every description here, so a sentence
# splitter that breaks on any period produces "The seven St." as a summary.
ABBREV = r"(?<!\bSt)(?<!\bMt)(?<!\bMo)(?<!\bNo)(?<!\bU\.S)(?<!\bapprox)"


def first_sentence(text: str, cap: int = 240) -> str:
    text = " ".join(text.split())
    m = re.search(ABBREV + r"[.!?](\s|$)", text)
    s = text[: m.end()].strip() if m else text
    return s if len(s) <= cap else s[: cap - 1] + "…"


def coll_meta(coll_dir: Path) -> tuple[str, str]:
    f = coll_dir / "collection.json"
    if not f.exists():
        return coll_dir.name, ""
    c = json.loads(f.read_text())
    return c.get("title") or coll_dir.name, first_sentence(c.get("description") or "")


def fix_group_readme(readme: Path) -> int:
    group = readme.parent.name
    text = readme.read_text()

    def repl(m: re.Match) -> str:
        href = m.group(2)
        parts = [p for p in href.strip("/").split("/") if p and p != "README.md"]
        while len(parts) > 1 and parts[0] == group:
            parts.pop(0)
        leaf = parts[-1]
        title, desc = coll_meta(readme.parent / leaf)
        entry = f"### [{title}]({leaf}/README.md)"
        if desc:
            entry += f"\n\n{desc}"
        return entry

    fixed = re.sub(
        r"### \[([^\]]+)\]\(((?:[\w-]+/)+(?:README\.md)?)\)(?:\n\n(?!#|\*Generated|\#\#)[^\n#][^\n]*)?",
        repl, text)
    fixed = add_agents_line(readme, fixed)
    if fixed != text:
        readme.write_text(fixed)
        return 1
    return 0


def add_agents_line(readme: Path, text: str) -> str:
    if AGENTS_LINE in text or not (readme.parent / "AGENTS.md").exists():
        return text
    # After the first heading block (title + optional lead paragraph).
    lines = text.split("\n")
    # Insert before the first '## ' section; fall back to the end.
    for i, ln in enumerate(lines):
        if ln.startswith("## "):
            return "\n".join(lines[:i] + [AGENTS_LINE, ""] + lines[i:])
    return text + "\n" + AGENTS_LINE + "\n"


BASE = "https://data.source.coop/tge-labs/st-louis-county-open-data-mirror"


def fix_quickstart(readme: Path, text: str) -> str:
    """Make the generated Quick Start run as published.

    `portolan readme` writes `gpd.read_parquet("./<id>.parquet")`, which
    only works after an undocumented download. Fetch the published URL
    with the standard library first, so the block runs anywhere geopandas
    does.
    """
    coll_dir = readme.parent
    rel = coll_dir.relative_to(CATALOG)
    name = coll_dir.name
    cj = coll_dir / "collection.json"
    is_geo = False
    if cj.exists():
        c = json.loads(cj.read_text())
        is_geo = bool(c.get("geoparquet:geometry_type")
                      or c.get("geoparquet:geometry_types"))
    old = (f'import geopandas as gpd\n\n'
           f'gdf = gpd.read_parquet("./{name}.parquet")\n'
           f'print(gdf.head())')
    if is_geo:
        new = (f'import geopandas as gpd\n'
               f'import urllib.request\n\n'
               f'url = "{BASE}/{rel}/{name}.parquet"\n'
               f'urllib.request.urlretrieve(url, "{name}.parquet")\n'
               f'gdf = gpd.read_parquet("{name}.parquet")\n'
               f'print(gdf.head())')
    else:
        # Plain tabular parquet: geopandas refuses a file with no geo
        # metadata, so the generated block could never run. pandas reads
        # the published URL directly.
        new = (f'import pandas as pd\n\n'
               f'df = pd.read_parquet("{BASE}/{rel}/{name}.parquet")\n'
               f'print(df.head())')
    return text.replace(old, new)


def fix_collection_readme(readme: Path) -> int:
    text = readme.read_text()
    fixed = fix_quickstart(readme, text)
    fixed = add_agents_line(readme, fixed)
    if fixed != text:
        readme.write_text(fixed)
        return 1
    return 0


def fix_root_readme() -> int:
    readme = CATALOG / "README.md"
    if not readme.exists():
        return 0
    text = readme.read_text()
    cat = json.loads((CATALOG / "catalog.json").read_text())
    rows = []
    for link in cat.get("links", []):
        if link.get("rel") != "child":
            continue
        group = link["href"].strip("./").split("/")[0]
        gdir = CATALOG / group
        n = len([d for d in gdir.iterdir()
                 if (d / "collection.json").exists()]) if gdir.exists() else 0
        title = link.get("title") or group
        rows.append(f"- [{title}]({group}/README.md) — "
                    f"{n} collection{'s' if n != 1 else ''}")
    section = "## Collections\n\n" + "\n".join(rows) + "\n"
    if "## Collections" in text:
        fixed = re.sub(r"## Collections\n\n(?:- .*\n)+", section, text)
    else:
        # Before the Source section the generator always writes.
        fixed = text.replace("## Source\n", section + "\n## Source\n", 1)
    fixed = add_agents_line(readme, fixed)
    if fixed != text:
        readme.write_text(fixed)
        return 1
    return 0


def main() -> int:
    n = 0
    for readme in sorted(CATALOG.glob("*/README.md")):
        n += fix_group_readme(readme)
    for readme in sorted(CATALOG.glob("*/*/README.md")):
        n += fix_collection_readme(readme)
    n += fix_root_readme()
    print(f"post-processed {n} README(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
