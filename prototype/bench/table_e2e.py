"""Print the tables of docs/13-eval-fixes.md from the parsed runs of run_e2e.py.

Usage: table_e2e.py RESULTS ARMS NAME=PROMPTS...
For each prompt set and for the pooled sets: one markdown row for each arm with the number of
runs, recall, precision, false loads, incorrect loads, hint characters, tokens of the first
request, total input tokens, and the share of the correct sure hints that the model loaded.
"""

import json
import sys

import numpy as np


def rd(path):
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


def stats(rows, prompts):
    hit = slots = wrong = loads = false = none = hint_ok = used = 0
    for r in rows:
        p = prompts[r["id"]]
        gold = {x for g in p["gold"] for x in g}
        ok = gold | set(p.get("also_ok", []))
        hit += sum(any(x in slot for x in r["loaded"]) for slot in p["gold"])
        slots += len(p["gold"])
        w = sum(1 for x in r["loaded"] if x not in ok)
        wrong += w
        loads += len(r["loaded"])
        if not p["gold"]:
            none += 1
            false += bool(w)
        elif set(r["hints"]) & gold:
            hint_ok += 1
            used += bool(set(r["loaded"]) & gold)
    mean = lambda k: np.mean([r.get(k) or 0 for r in rows]) if rows else 0
    first = [r["first_ctx"] for r in rows if r.get("first_ctx")]
    return {
        "n": len(rows),
        "recall": f"{100 * hit / max(1, slots):.1f} ({hit}/{slots})",
        "prec": f"{100 * (loads - wrong) / max(1, loads):.1f}",
        "false": f"{100 * false / max(1, none):.1f} ({false}/{none})",
        "wrong": wrong,
        "hint": f"{mean('hint_chars'):.0f}",
        "first": f"{np.mean(first):,.0f}" if first else "-",
        "total": f"{mean('total_in'):,.0f}",
        "used": f"{used}/{hint_ok}",
    }


def main():
    rows, arms = rd(sys.argv[1]), sys.argv[2].split(",")
    sets = [a.split("=", 1) for a in sys.argv[3:]]
    allp = {}
    for name, path in [*sets, ("pooled", None)]:
        prompts = allp if path is None else {p["id"]: p for p in rd(path)}
        if path is not None:
            allp.update(prompts)
        print(f"\n{name}: {len(prompts)} prompts")
        print(
            "| Arm | Runs | Recall | Precision | False load rate | Incorrect loads | Hint characters | First request | Total input | Loaded after a correct sure hint |"
        )
        for a in arms:
            rs = [r for r in rows if r["arm"] == a and r["id"] in prompts]
            if not rs:
                continue
            s = stats(rs, prompts)
            print(
                f"| {a} | {s['n']} | {s['recall']} | {s['prec']} | {s['false']} | {s['wrong']} | {s['hint']} | {s['first']} | {s['total']} | {s['used']} |"
            )


if __name__ == "__main__":
    main()
