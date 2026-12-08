"""Compare the answer quality of hint policies that have two or more runs each on the same cases.

Usage: quality_repl.py QUALITY.json... -- NAME=ARM,ARM...

Each arm of a policy in each results file is one run of the policy. The script prints the mean
score of each run and the mean of the runs. Then it prints the paired difference of each policy
to the first policy, on the same cases, with a 95 percent bootstrap interval over the cases.
"""

import json
import sys

import numpy as np


def main():
    a = sys.argv[1:]
    i = a.index("--")
    runs = {}
    for path in a[:i]:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        for r in d["rows"]:
            runs.setdefault((d.get("tag") or path, r["arm"]), {})[r["id"]] = r
    series = [x.split("=", 1) for x in a[i + 1 :]]
    ids = sorted(set.intersection(*(set(v) for v in runs.values())))
    print(f"{len(ids)} cases\n")
    print("| Policy | Run | Mean score | Correct skill loaded | Mean input tokens |")
    print("|---|---|---|---|---|")
    data = {}
    for name, arms in series:
        mats = []
        for (tag, arm), rows in sorted(runs.items()):
            if arm not in arms.split(","):
                continue
            m = np.array(
                [
                    [
                        100 * rows[k]["score"],
                        rows[k]["right_skill"],
                        rows[k]["total_in"],
                    ]
                    for k in ids
                ]
            )
            mats.append(m)
            s, r, t = m.mean(axis=0)
            print(
                f"| {name} | {tag}:{arm} | {s:.1f} | {r * len(ids):.0f} of {len(ids)} | {t:,.0f} |"
            )
        mean = np.mean(mats, axis=0)
        s, r, t = mean.mean(axis=0)
        print(f"| {name} | mean of {len(mats)} | {s:.1f} | | {t:,.0f} |")
        data[name] = mean
    base = series[0][0]
    rng = np.random.default_rng(7)
    idx = rng.integers(0, len(ids), size=(10000, len(ids)))
    print(f"\n| Mean of the runs, minus {base} | Score, points | Input tokens |")
    print("|---|---|---|")
    for name, _ in series[1:]:
        d = data[name] - data[base]
        cells = []
        for col, fmt in ((0, "+.1f"), (2, "+,.0f")):
            lo, hi = np.percentile(d[idx, col].mean(axis=1), [2.5, 97.5])
            cells.append(f"{d[:, col].mean():{fmt}} ({lo:{fmt}} to {hi:{fmt}})")
        print(f"| {name} | " + " | ".join(cells) + " |")


if __name__ == "__main__":
    main()
