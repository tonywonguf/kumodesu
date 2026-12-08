#!/usr/bin/env python3
"""Score the skill-issue head-to-head output on the four Kumodesu prompt sets.

Usage: h2h_skillissue_score.py OUT.jsonl RESULT.json

Arms:
  skillissue        the skills that skill-issue selects (gate probability at or above its
                    threshold, at most 3), as sure hints
  skillissue-top3   the first 3 gated candidates (an upper bound for a list of hints)
"""

import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ab_merge as m


def main():
    recs = {r["id"]: r for r in m.read_jsonl(sys.argv[1])}
    sets = m.load_sets()
    arms = {
        "skillissue": {k: ([i for i, _ in r["sel"]], []) for k, r in recs.items()},
        "skillissue-top3": {
            k: ([i for i, _ in r["cands"][:3]], []) for k, r in recs.items()
        },
    }
    ms = [r["ms"]["total"] for r in recs.values()]
    res = {
        "gate": next(iter(recs.values()))["gate"],
        "ms_p50": round(statistics.median(ms), 1),
        "ms_p95": round(sorted(ms)[int(0.95 * (len(ms) - 1))], 1),
    }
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
    print("gate", res["gate"], "ms p50", res["ms_p50"], "p95", res["ms_p95"])
    Path(sys.argv[2]).write_text(json.dumps(res, indent=1) + "\n")


if __name__ == "__main__":
    main()
