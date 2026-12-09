#!/usr/bin/env python3
"""Run every SQL block in every AGENTS.md.

The recipes are written against the published https:// URLs, which do not
exist until the catalog is pushed. This rewrites them to the local files and
runs each one, so a recipe cannot ship untested. After the push, run it with
--live to execute them against the real URLs instead.
"""
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
CAT = ROOT / "catalog"
BASE = "https://data.source.coop/tge-labs/st-louis-county-open-data-mirror"
BLOCK = re.compile(r"```sql\n(.*?)```", re.S)


def main(argv):
    live = "--live" in argv
    ok = bad = 0
    failures = []
    for md in sorted(CAT.rglob("AGENTS.md")):
        for sql in BLOCK.findall(md.read_text()):
            q = sql if live else sql.replace(BASE, str(CAT))
            if "INSTALL spatial" not in q:
                q = "INSTALL spatial; LOAD spatial;\n" + q
            r = subprocess.run(["duckdb", "-noheader", "-list", "-c", q],
                               capture_output=True, text=True)
            label = f"{md.relative_to(CAT)}: {sql.strip().splitlines()[0][:60]}"
            if r.returncode == 0:
                ok += 1
            else:
                bad += 1
                failures.append((label, r.stderr.strip().splitlines()[0][:160]
                                 if r.stderr.strip() else "no stderr"))
    for label, err in failures:
        print(f"  FAIL {label}\n       {err}")
    where = "published URLs" if live else "local files"
    print(f"\n{ok + bad} recipes run against {where}: {ok} ok, {bad} failed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
