#!/usr/bin/env python3
"""Score a `skv-rs dump` file against the labels: recall, precision, false hints, tokens, time.

Usage: eval_dump.py LABELS.jsonl DUMP.jsonl DB.sqlite [--only IDS_FILE]

Arms:
  hybrid@T  the full prompt (BM25 + vectors), confidence threshold T
  parts@T   the best confidence over the prompt and its clauses, threshold T, at most 4
  bm25@T    BM25 only (no model), threshold T
Recall: the share of needed skills (gold groups) that the hints cover.
Precision: the share of hints that are gold or also acceptable.
False hints: the share of no-skill prompts that get one hint or more.
Tokens: the size of the hook text in tokens (characters / 4).
"""

import json
import sqlite3
import statistics
import sys


def p95(v):
    v = sorted(v)
    return round(v[int(0.95 * (len(v) - 1))], 1) if v else 0.0


def main():
    labels = {}
    with open(sys.argv[1]) as f:
        for line in f:
            r = json.loads(line)
            labels[r["id"]] = r
    with open(sys.argv[2]) as f:
        dump = {r["id"]: r for r in map(json.loads, f)}
    db = sqlite3.connect(sys.argv[3])
    desc = dict(
        db.execute("SELECT id, description || ' ' || coalesce(path, '') FROM skills")
    )
    ids = set(dump) & set(labels)
    if "--only" in sys.argv:
        with open(sys.argv[sys.argv.index("--only") + 1]) as f:
            ids &= {line.strip() for line in f}

    def hints(arm, t, r):
        if arm == "hybrid":
            return [i for i, p in r["sel"] if p >= t]
        if arm == "bm25":
            return [i for i, p in r["sel_bm25"] if p >= t]
        return [i for i, p in r["conf"] if p >= t][:4]

    arms = [
        ("hybrid", 0.3),
        ("hybrid", 0.5),
        ("parts", 0.5),
        ("parts", 0.6),
        ("bm25", 0.3),
        ("bm25", 0.5),
    ]
    rows = []
    for arm, t in arms:
        need = got = nh = good = none_n = none_hit = 0
        toks = []
        for k in ids:
            lab, r = labels[k], dump[k]
            h = hints(arm, t, r)
            ok = {i for g in lab["gold"] for i in g} | set(lab.get("also_ok", []))
            if lab["gold"]:
                for g in lab["gold"]:
                    need += 1
                    got += any(i in h for i in g)
            else:
                none_n += 1
                none_hit += bool(h)
            nh += len(h)
            good += sum(1 for i in h if i in ok)
            toks.append(
                0
                if not h
                else (30 + sum(len(i) + min(200, len(desc.get(i, ""))) + 20 for i in h))
                / 4
            )
        ms_key = {"hybrid": "find_ms", "parts": "parts_ms", "bm25": "bm25_ms"}[arm]
        ms = [dump[k][ms_key] for k in ids]
        rows.append(
            {
                "arm": f"{arm}@{t}",
                "prompts": len(ids),
                "recall": round(got / need, 3) if need else None,
                "precision": round(good / nh, 3) if nh else None,
                "false_hint_rate": round(none_hit / none_n, 3) if none_n else None,
                "hints_per_prompt": round(nh / len(ids), 2),
                "tokens_mean": round(statistics.mean(toks), 1),
                "search_ms_p50": round(statistics.median(ms), 1),
                "search_ms_p95": p95(ms),
            }
        )
    print(json.dumps(rows))


if __name__ == "__main__":
    main()
