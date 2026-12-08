#!/usr/bin/env python3
"""Experiment: confidence for each clause of the prompt, and a second "gray" tier of weak hints.

Method A (base): one confidence for each skill from the full prompt (the first design).
Method B (parts): the full pipeline runs on the prompt and on each clause. A skill gets its best confidence.
The calibration weights come from full prompts only, with cross-fitting.

Usage: exp_parts.py [--model minilm] [--index DIR]
"""

import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "bench"))
import offline_eval as oe

from skv import core

CFG = {"mode": "hybrid", "examples": True, "split": False}


def conf_table(index, prompt, weights, emb, use_parts, mode="hybrid"):
    """Return {skill id: best confidence} for one prompt."""
    texts = core.parts(prompt["prompt"], split=use_parts)
    vecs = emb.embed(texts, query=True)
    best = {}
    for n, text in enumerate(texts):
        for c in core.rank(index, text, CFG, vecs[n : n + 1]):
            p = core.confidence(c, weights, mode)
            if p > best.get(c["id"], 0.0):
                best[c["id"]] = p
    return best


def pick(table, t_hi, t_lo, max_hi=4, max_lo=3):
    order = sorted(table.items(), key=lambda kv: -kv[1])
    hi = [i for i, p in order if p >= t_hi][:max_hi]
    lo = (
        [i for i, p in order if t_lo <= p < t_hi and i not in hi][:max_lo]
        if t_lo is not None
        else []
    )
    return hi, lo


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="minilm")
    ap.add_argument("--index", default=f"{core.WORK}/index-minilm-exp")
    args = ap.parse_args()
    index = core.Index(args.index, args.model)
    emb = index.embedder()
    prompts = oe.read_jsonl(core.WORK + "/private/prompts.jsonl")
    ranked = {
        p["id"]: core.rank(
            index, p["prompt"], CFG, emb.embed([p["prompt"]], query=True)
        )
        for p in prompts
    }
    w = {
        s: core.fit_calibration(
            oe.training_rows([p for p in prompts if p["split"] == s], ranked), "hybrid"
        )
        for s in ("dev", "test")
    }
    tables = {}
    for use_parts in (False, True):
        tables[use_parts] = {
            p["id"]: conf_table(
                index, p, w["test" if p["split"] == "dev" else "dev"], emb, use_parts
            )
            for p in prompts
        }
    print(
        "| Method | T | Recall | Precision | F1 | False hints | Mean count | Recall two-skill | Recall real |"
    )
    print("|---|---|---|---|---|---|---|---|---|")
    multi = [p for p in prompts if p["type"] == "multi"]
    real = [p for p in prompts if p["type"] == "real"]
    for use_parts in (False, True):
        for t in (0.3, 0.4, 0.5, 0.6, 0.7):
            ch = {i: pick(tb, t, None)[0] for i, tb in tables[use_parts].items()}
            m = oe.select_metrics(prompts, ch)
            print(
                f"| {'parts' if use_parts else 'base'} | {t} | {oe.pct(m['recall'])} | {oe.pct(m['precision'])} | {oe.pct(m['f1'])} | {oe.pct(m['false_hint_rate'])} "
                f"| {m['mean_count']:.2f} | {oe.pct(oe.select_metrics(multi, ch)['recall'])} | {oe.pct(oe.select_metrics(real, ch)['recall'])} |"
            )
    print(
        "\nGray tier with parts (confident tier at T, gray tier from T_low to T, 3 names maximum)"
    )
    print(
        "| T | T_low | Recall confident | Recall confident or gray | Prompts with a gray line | Gray line on no-need prompts | Mean gray names |"
    )
    print("|---|---|---|---|---|---|---|")
    none = [p for p in prompts if not p["gold"]]
    for t in (0.5, 0.6):
        for t_lo in (0.05, 0.1, 0.15, 0.2, 0.3):
            both, hi_only, gray_n, gray_none, names = {}, {}, 0, 0, 0
            for p in prompts:
                hi, lo = pick(tables[True][p["id"]], t, t_lo)
                hi_only[p["id"]], both[p["id"]] = hi, hi + lo
                gray_n += bool(lo)
                names += len(lo)
            gray_none = sum(
                1 for p in none if len(both[p["id"]]) > len(hi_only[p["id"]])
            )
            print(
                f"| {t} | {t_lo} | {oe.pct(oe.select_metrics(prompts, hi_only)['recall'])} | {oe.pct(oe.select_metrics(prompts, both)['recall'])} "
                f"| {oe.pct(gray_n / len(prompts))} | {oe.pct(gray_none / len(none))} | {names / len(prompts):.2f} |"
            )


if __name__ == "__main__":
    main()
