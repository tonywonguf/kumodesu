"""Pool the runs of several prompt sets, and compare each arm with a base arm on the same prompts.

Usage: pool_e2e.py RESULTS BASE ARM,ARM... PROMPTS...
Output for each arm: recall, false loads, precision, hint characters, and the paired difference
to the base arm with a 95 percent bootstrap interval.
"""

import json
import sys

import numpy as np


def rd(path):
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


def per_prompt(r, p):
    ok = {x for g in p["gold"] for x in g} | set(p.get("also_ok", []))
    hit = sum(any(x in slot for x in r["loaded"]) for slot in p["gold"])
    wrong = sum(1 for x in r["loaded"] if x not in ok)
    return hit, len(p["gold"]), wrong, len(r["loaded"])


def boot(a, b, w=None, rounds=4000, seed=7):
    """Difference of two ratios sum(a)/sum(w) on the same prompts, with a bootstrap interval."""
    a, b = np.array(a, float), np.array(b, float)
    w = np.ones(len(a)) if w is None else np.array(w, float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(a), (rounds, len(a)))
    d = (a[idx].sum(1) - b[idx].sum(1)) / np.maximum(w[idx].sum(1), 1)
    return (
        100 * (a.sum() - b.sum()) / w.sum(),
        100 * np.percentile(d, 2.5),
        100 * np.percentile(d, 97.5),
    )


def main():
    rows, base, arms = rd(sys.argv[1]), sys.argv[2], sys.argv[3].split(",")
    prompts = {}
    for path in sys.argv[4:]:
        prompts.update({p["id"]: p for p in rd(path)})
    by = {
        a: {r["id"]: r for r in rows if r["arm"] == a and r["id"] in prompts}
        for a in [base, *arms]
    }
    print(f"{len(prompts)} prompts")
    for a in [base, *arms]:
        ids = [i for i in by[a] if i in by[base]]
        s = {i: per_prompt(by[a][i], prompts[i]) for i in ids}
        b = {i: per_prompt(by[base][i], prompts[i]) for i in ids}
        need = [i for i in ids if prompts[i]["gold"]]
        none = [i for i in ids if not prompts[i]["gold"]]
        hit, slots = sum(s[i][0] for i in need), sum(s[i][1] for i in need)
        false = sum(1 for i in none if s[i][2])
        wrong, loads = sum(s[i][2] for i in ids), sum(s[i][3] for i in ids)
        chars = np.mean([by[a][i].get("hint_chars") or 0 for i in ids])
        ctx = np.mean([by[a][i]["first_ctx"] for i in ids if by[a][i]["first_ctx"]])
        line = (
            f"{a:3s} n {len(ids):3d}  recall {100 * hit / max(1, slots):5.1f} ({hit}/{slots})  false {100 * false / max(1, len(none)):4.1f} ({false}/{len(none)})  "
            f"wrong loads {wrong:3d}  precision {100 * (loads - wrong) / max(1, loads):5.1f}  hint {chars:4.0f}  first {ctx:6.0f}"
        )
        if a != base and need and none:
            dr = boot(
                [s[i][0] for i in need],
                [b[i][0] for i in need],
                [s[i][1] for i in need],
            )
            df = boot([bool(s[i][2]) for i in none], [bool(b[i][2]) for i in none])
            line += f"\n      to {base}: recall {dr[0]:+.1f} ({dr[1]:+.1f} to {dr[2]:+.1f}), false loads {df[0]:+.1f} ({df[1]:+.1f} to {df[2]:+.1f})"
            # total input tokens of the session, as a paired difference in tokens
            both = [
                i
                for i in ids
                if by[a][i].get("total_in") and by[base][i].get("total_in")
            ]
            dt = boot(
                [by[a][i]["total_in"] for i in both],
                [by[base][i]["total_in"] for i in both],
            )
            line += f", total input {dt[0] / 100:+,.0f} ({dt[1] / 100:+,.0f} to {dt[2] / 100:+,.0f})"
        print(line)


if __name__ == "__main__":
    main()
