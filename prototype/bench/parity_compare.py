#!/usr/bin/env python3
"""Compare two dump files (Python JSON index and skv-rs SQLite index), prompt by prompt.

Usage: parity_compare.py PY.jsonl RS.jsonl

A rank swap counts as a tie when the two scores differ by less than 1e-6 (float32 noise).
"""

import json
import statistics
import sys


def load(p):
    with open(p) as f:
        return {r["id"]: r for r in map(json.loads, f)}


def same_order(a, b, key, eps=1e-6):
    """True when the id lists are equal, or differ only between items with equal scores."""
    if [x[0] for x in a] == [x[0] for x in b]:
        return True, False
    if sorted(x[0] for x in a) != sorted(x[0] for x in b):
        return False, False
    sa = {x[0]: x[key] for x in a}
    for (ia, _), (ib, _) in zip([(x[0], 0) for x in a], [(x[0], 0) for x in b]):
        if ia != ib and abs(sa[ia] - sa[ib]) > eps:
            return False, False
    return True, True


def main():
    py, rs = load(sys.argv[1]), load(sys.argv[2])
    n = len(py)
    stats = {
        "prompts": n,
        "top20_equal": 0,
        "top20_tie_swaps": 0,
        "selected_equal": 0,
        "parts_top10_equal": 0,
    }
    max_cos = max_bm = max_conf = 0.0
    diffs = []
    for k, a in py.items():
        b = rs[k]
        ok, tie = same_order(a["top"], b["top"], 1)
        stats["top20_equal"] += ok
        stats["top20_tie_swaps"] += tie
        sel_ok = [x[0] for x in a["sel"]] == [x[0] for x in b["sel"]]
        stats["selected_equal"] += sel_ok
        ok2, _ = same_order(a["conf"], b["conf"], 1)
        stats["parts_top10_equal"] += ok2
        if not (ok and sel_ok and ok2):
            diffs.append(k)
        ra = {x[0]: x for x in a["top"]}
        for x in b["top"]:
            if x[0] in ra:
                max_cos = max(max_cos, abs(x[2] - ra[x[0]][2]))
                max_bm = max(max_bm, abs(x[3] - ra[x[0]][3]))
        sa = dict(map(tuple, a["sel"]))
        for i, p in b["sel"]:
            if i in sa:
                max_conf = max(max_conf, abs(p - sa[i]))
    stats.update(
        {
            "max_abs_diff_cos": max_cos,
            "max_abs_diff_bm25": max_bm,
            "max_abs_diff_selected_conf": max_conf,
            "prompts_with_a_difference": diffs,
        }
    )
    for name, d in (("python", py), ("rust", rs)):
        for f in ("find_ms", "parts_ms"):
            v = sorted(r[f] for r in d.values())
            stats[f"{name}_{f}_p50"] = round(statistics.median(v), 1)
            stats[f"{name}_{f}_p95"] = round(v[int(0.95 * (len(v) - 1))], 1)
    print(json.dumps(stats, indent=1))


if __name__ == "__main__":
    main()
