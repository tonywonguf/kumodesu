"""Compare hint policies that have two or more runs each on the same prompts.

Usage: repl_e2e.py TAG=RESULTS... -- NAME=TAG:ARM,TAG:ARM... -- PROMPTS...

Example: repl_e2e.py b1=e2e-haiku-b1.jsonl b2=e2e-haiku-b2.jsonl -- \
    open=b1:R6,b1:R7 R7L=b1:R7L,b2:R7L -- prompts.jsonl holdout.jsonl

For each policy, the script prints the gold skills and the incorrect loads of each run and the
mean of the runs. Then it prints the difference of each policy to the first policy, with a 95
percent bootstrap interval over the prompts. The last block shows how many prompts changed
between the first two runs of a policy.
"""

import json
import sys

import numpy as np


def rd(path):
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


def score(r, p):
    """Gold slots that the run loaded, incorrect loads, and 1 for a false load."""
    ok = {x for g in p["gold"] for x in g} | set(p.get("also_ok", []))
    hit = sum(any(x in slot for x in r["loaded"]) for slot in p["gold"])
    wrong = sum(1 for x in r["loaded"] if x not in ok)
    return hit, wrong, int(bool(wrong) and not p["gold"])


def main():
    a = sys.argv[1:]
    i, j = a.index("--"), len(a) - 1 - a[::-1].index("--")
    files = dict(x.split("=", 1) for x in a[:i])
    series = [x.split("=", 1) for x in a[i + 1 : j]]
    prompts = {p["id"]: p for path in a[j + 1 :] for p in rd(path)}
    runs = {}
    for tag, path in files.items():
        for r in rd(path):
            if r["id"] in prompts:
                runs[(tag, r["arm"], r["id"])] = r
    ids = sorted(prompts)
    slots = np.array([len(prompts[k]["gold"]) for k in ids])
    none = int((slots == 0).sum())
    print(
        f"{len(ids)} prompts, {slots.sum()} gold skills, {none} prompts with no gold skill\n"
    )
    data = {}
    print(
        "| Policy | Run | Gold skills loaded | Recall | Incorrect loads | False loads |"
    )
    print("|---|---|---|---|---|---|")
    for name, spec in series:
        mats = []
        for part in spec.split(","):
            tag, arm = part.split(":")
            miss = [k for k in ids if (tag, arm, k) not in runs]
            if miss:
                sys.exit(
                    f"{part}: {len(miss)} prompts have no run, for example {miss[0]}"
                )
            m = np.array([score(runs[(tag, arm, k)], prompts[k]) for k in ids])
            mats.append(m)
            h, w, f = m.sum(axis=0)
            print(
                f"| {name} | {part} | {h} | {100 * h / slots.sum():.1f} | {w} | {f} |"
            )
        mean = np.mean(mats, axis=0)
        h, w, f = mean.sum(axis=0)
        print(
            f"| {name} | mean | {h:.1f} | {100 * h / slots.sum():.1f} | {w:.1f} | {f:.1f} |"
        )
        data[name] = (mats, mean)
    base = series[0][0]
    rng = np.random.default_rng(7)
    idx = rng.integers(0, len(ids), size=(4000, len(ids)))
    print(
        f"\n| Mean of the runs, minus {base} | Recall, points | Incorrect loads | False loads |"
    )
    print("|---|---|---|---|")
    for name, _ in series[1:]:
        d = data[name][1] - data[base][1]
        cells = []
        for col, scale, den in ((0, 100, slots), (1, 1, None), (2, 1, None)):
            if den is None:
                point, boot = d[:, col].sum(), d[idx, col].sum(axis=1)
            else:
                point = scale * d[:, col].sum() / den.sum()
                boot = scale * d[idx, col].sum(axis=1) / den[idx].sum(axis=1)
            lo, hi = np.percentile(boot, [2.5, 97.5])
            cells.append(f"{point:+.1f} ({lo:+.1f} to {hi:+.1f})")
        print(f"| {name} | " + " | ".join(cells) + " |")
    print(
        "\n| Policy | Prompts with more gold skills in run 2 | With fewer | Gold skills, run 2 minus run 1 |"
    )
    print("|---|---|---|---|")
    for name, _ in series:
        m1, m2 = data[name][0][:2]
        d = m2[:, 0] - m1[:, 0]
        print(f"| {name} | {(d > 0).sum()} | {(d < 0).sum()} | {d.sum():+d} |")


if __name__ == "__main__":
    main()
