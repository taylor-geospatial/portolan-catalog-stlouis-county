#!/usr/bin/env python3
"""Add the related link to the companion City of St. Louis catalog.

St. Louis City and St. Louis County are separate jurisdictions - the city
separated from the county in 1876 - so the two catalogs do not duplicate each
other, but a reader who lands on one needs to know the other exists. The link
points at the source.coop page rather than data.source.coop, because it is
for a human to follow (link hygiene: human pages on source.coop, raw bytes on
data.source.coop).

`portolan add` does not preserve this link, so re-run this after any add.
"""
import json
import pathlib

CITY = "https://source.coop/tge-labs/st-louis-open-data-mirror"
REPO = "https://github.com/taylor-geospatial/portolan-catalog-stlouis-county"
TITLE = ("City of St. Louis Open Data (Cloud-Native Mirror) — the companion "
         "catalog for the independent city, which is not part of the county")

EXTRA = [
    {"rel": "related", "href": CITY, "type": "text/html", "title": TITLE},
    # The repository that builds this catalog, and where to report a problem
    # with the mirror. A defect in the data itself belongs to the county,
    # whose page is the `via` link on each collection.
    {"rel": "vcs", "href": REPO, "type": "text/html",
     "title": "Source repository: the pipeline that builds this catalog"},
    {"rel": "issues", "href": REPO + "/issues", "type": "text/html",
     "title": "Report a problem with this mirror"},
    # The catalog logo, drawn from the county boundary in this catalog by
    # tools/make_logo.py.
    {"rel": "icon", "href": "./logo.png", "type": "image/png",
     "title": "St. Louis County"},
]

cj = pathlib.Path(__file__).resolve().parent.parent / "catalog" / "catalog.json"
doc = json.loads(cj.read_text())
hrefs = {e["href"] for e in EXTRA}
doc["links"] = [l for l in doc["links"] if l.get("href") not in hrefs] + EXTRA
cj.write_text(json.dumps(doc, indent=2) + "\n")
for e in EXTRA:
    print(f"  {e['rel']:8} -> {e['href']}")
