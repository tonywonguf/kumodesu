#!/usr/bin/env python3
"""Head-to-head: the lexical matcher of hussi9/skill-router on the Kumodesu prompt sets.

Usage: h2h_hussi9.py HUSSI9_REPO OUT_DIR

The script imports scripts/index_match.py from a clone of
https://github.com/hussi9/skill-router (audited: standard library only, no file writes, no
network). It gives the matcher the same skill data that Kumodesu uses: the description, the
when_to_use text and the example prompts as use_when, and the terms as keywords.

Arms:
  hussi9-high     the primary skill when classify gives confidence "high"
  hussi9-highlow  the primary skill when the confidence is "high" or "low" (an upper bound for
                  the LLM tie-break, which this test does not run)
  hussi9-top3     the first 3 candidates of rank (an upper bound for a list of hints)
The result goes to OUT_DIR/h2h-hussi9.json.
"""

import importlib.util
import json
import sqlite3
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ab_merge as m

REPO = Path(__file__).resolve().parents[2]


def load_matcher(repo):
    spec = importlib.util.spec_from_file_location(
        "index_match", Path(repo) / "scripts/index_match.py"
    )
    mod = importlib.util.module_from_spec(spec)
    sys.modules["index_match"] = mod  # dataclasses need the module in sys.modules
    spec.loader.exec_module(mod)
    return mod


def build_index(db, path):
    ex = {}
    for f in sorted((REPO / "prototype/data/examples").glob("*.json")):
        ex.update(json.loads(f.read_text()))
    entries = []
    for sid, desc, when in sqlite3.connect(db).execute(
        "SELECT id, description, when_to_use FROM skills"
    ):
        e = ex.get(sid) or {}
        entries.append(
            {
                "name": sid,
                "kind": "domain",
                "description": desc or "",
                "use_when": [when or "", *e.get("examples", [])],
                "keywords": e.get("terms", []),
            }
        )
    path.write_text(json.dumps({"entries": entries}))


def main():
    mod = load_matcher(sys.argv[1])
    out = Path(sys.argv[2]).expanduser()
    idx_path = out / "hussi9-index.json"
    build_index(m.DATA / "sqlite/tony.sqlite", idx_path)
    sets = m.load_sets()
    arms = {"hussi9-high": {}, "hussi9-highlow": {}, "hussi9-top3": {}}
    ms = []
    for rows in sets.values():
        for p in rows:
            t0 = time.perf_counter()
            r = mod.classify(p["prompt"], index_path=str(idx_path))
            ms.append(1000 * (time.perf_counter() - t0))
            prim = [r.primary.name] if r.primary else []
            arms["hussi9-high"][p["key"]] = (prim if r.confidence == "high" else [], [])
            arms["hussi9-highlow"][p["key"]] = (prim, [])
            arms["hussi9-top3"][p["key"]] = ([c.name for c in r.candidates[:3]], [])
    res = {"ms_p50": round(sorted(ms)[len(ms) // 2], 1)}
    for arm, hints_of in arms.items():
        res[arm] = {
            name: m.score(rows, hints_of)["sure"] for name, rows in sets.items()
        }
        print(
            arm,
            json.dumps(
                {
                    s: (v["recall"], v["precision"], v["false_hint"])
                    for s, v in res[arm].items()
                }
            ),
        )
    print("ms p50", res["ms_p50"], "(includes the index load for each prompt)")
    (out / "h2h-hussi9.json").write_text(json.dumps(res, indent=1) + "\n")


if __name__ == "__main__":
    main()
