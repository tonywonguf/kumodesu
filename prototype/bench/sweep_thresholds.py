#!/usr/bin/env python3
"""Sweep the two hint thresholds of the clause mode (sure and possible) on `skv-rs dump` files.

Usage: sweep_thresholds.py LABELS.jsonl DUMP_WEIGHTS_DEV DUMP_WEIGHTS_TEST DUMP_WEIGHTS

Cross-fitting: a prompt of the dev half uses the dump made with the weights of the test half,
and the reverse. Other prompts (holdout) use the dump made with all weights.
A hint is shown when it is in the sure tier (confidence >= sure, at most 4) or in the possible
tier (possible <= confidence < sure, at most 3).
Recall: the share of needed skills that a shown hint covers. This is the upper limit of what the
model can load. Precision: the share of shown hints that are correct. False hints: the share of
prompts that need no skill and get a hint.
"""

import json
import sys


def load(path):
    with open(path) as f:
        return {r["id"]: r for r in map(json.loads, f)}


def main():
    with open(sys.argv[1]) as f:
        labels = {r["id"]: r for r in map(json.loads, f)}
    dumps = {
        "dev": load(sys.argv[3]),
        "test": load(sys.argv[2]),
        None: load(sys.argv[4]),
    }
    sures = [0.3, 0.4, 0.5, 0.6, 0.7]
    grays = [None, 0.15, 0.1, 0.05]
    rows = []
    for sure in sures:
        for gray in grays:
            need = got = shown = good = none_n = none_hit = got_sure = 0
            for k, lab in labels.items():
                d = dumps.get(lab.get("split"), dumps[None]).get(k)
                if d is None:
                    continue
                conf = d["conf"]
                hi = [i for i, p in conf if p >= sure][:4]
                lo = [i for i, p in conf if gray is not None and gray <= p < sure][:3]
                h = hi + lo
                ok = {i for g in lab["gold"] for i in g} | set(lab.get("also_ok", []))
                if lab["gold"]:
                    for g in lab["gold"]:
                        need += 1
                        got += any(i in h for i in g)
                        got_sure += any(i in hi for i in g)
                else:
                    none_n += 1
                    none_hit += bool(h)
                shown += len(h)
                good += sum(1 for i in h if i in ok)
            rows.append(
                {
                    "sure": sure,
                    "possible": gray,
                    "recall": round(100 * got / need, 1),
                    "recall_sure_only": round(100 * got_sure / need, 1),
                    "precision": round(100 * good / shown, 1) if shown else None,
                    "false_hints": round(100 * none_hit / none_n, 1)
                    if none_n
                    else None,
                    "hints_per_prompt": round(shown / len(labels), 2),
                }
            )
    for r in rows:
        print(json.dumps(r))


if __name__ == "__main__":
    main()
