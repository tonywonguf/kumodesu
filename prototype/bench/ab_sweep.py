#!/usr/bin/env python3
"""Recall at equal precision: sweep the gray threshold of each arm (epic c835e316).

Usage: ab_sweep.py OUT_DIR

It reads the dumps that ab_merge.py wrote in OUT_DIR. For each arm and calibration, it moves
the low threshold of the gray tier and the high threshold of the sure tier. It keeps the
settings whose pooled precision (all four sets) is at least the precision of base/stored, and
prints the best pooled recall of those settings. The result goes to OUT_DIR/ab-sweep.json.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ab_merge as m


def pooled(prompts, hints_of):
    need = got = nh = good = none_n = none_hit = 0
    for p in prompts:
        hi, lo = hints_of[p["key"]]
        h = hi + lo
        ok = {i for g in p["gold"] for i in g} | set(p["also_ok"])
        for g in p["gold"]:
            need += 1
            got += any(i in h for i in g)
        if not p["gold"]:
            none_n += 1
            none_hit += bool(hi)
        nh += len(h)
        good += sum(1 for i in h if i in ok)
    return 100 * got / need, 100 * good / max(nh, 1), 100 * none_hit / max(none_n, 1)


def tiers(table, t_hi, t_lo):
    order = sorted(table.items(), key=lambda kv: (-kv[1], kv[0]))
    return [i for i, p in order if p >= t_hi][:4], [
        i for i, p in order if t_lo <= p < t_hi
    ][:3]


def main():
    out = Path(sys.argv[1]).expanduser()
    sets = m.load_sets()
    allp = [p for rows in sets.values() for p in rows]
    tables = {}
    for ia in ("base", "chunk4", "body03", "body03chunk4", "body10"):
        db = out / f"{ia}.sqlite"
        recs = {r["id"]: r for r in m.read_jsonl(out / f"dump-{ia}.jsonl")}
        for cal in ("stored", "refit"):
            pick, _ = m.weights_for(cal, db, recs, sets)
            tables[f"{ia}/{cal}"] = {
                p["key"]: m.table_from(recs[p["key"]], pick(p)) for p in allp
            }
    ref = {k: tiers(t, 0.6, 0.15) for k, t in tables["base/stored"].items()}
    r0, p0, f0 = pooled(allp, ref)
    print(f"base/stored at 0.6/0.15: R {r0:.1f} P {p0:.1f} FH {f0:.1f}")
    res = {"reference": [r0, p0, f0]}
    for arm, tab in tables.items():
        best = None
        for t_hi in (0.5, 0.55, 0.6, 0.65, 0.7, 0.75, 0.8):
            for t_lo in (0.1, 0.15, 0.2, 0.25, 0.3, 0.35, 0.4, 0.45, 0.5):
                if t_lo > t_hi:
                    continue
                h = {k: tiers(t, t_hi, t_lo) for k, t in tab.items()}
                r, p, f = pooled(allp, h)
                if p >= p0 and f <= f0 + 1.0 and (best is None or r > best[0]):
                    best = (r, p, f, t_hi, t_lo)
        res[arm] = best
        print(
            arm, "none" if best is None else "R {:.1f} P {:.1f} FH {:.1f} at {:.2f}/{:.2f}".format(*best)
        )
    (out / "ab-sweep.json").write_text(json.dumps(res, indent=1) + "\n")


if __name__ == "__main__":
    main()
