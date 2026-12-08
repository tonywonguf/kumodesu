#!/usr/bin/env python3
"""Offline search tests: no model call. Compares the search methods on the labeled prompts.

The calibration uses cross-fitting. The weights for a test prompt come from the dev prompts only,
and the weights for a dev prompt come from the test prompts only. Thus no prompt sets its own score.

Usage: offline_eval.py [--model minilm] [--index DIR] [--prompts FILE] [--out FILE]
"""

import argparse
import json
import os
import sys
import time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from skv import core

CONFIGS = [
    ("bm25", {"mode": "bm25", "examples": False, "split": False}),
    ("bm25+ex", {"mode": "bm25", "examples": True, "split": False}),
    ("dense", {"mode": "dense", "examples": False, "split": False}),
    ("dense+ex", {"mode": "dense", "examples": True, "split": False}),
    ("dense+ex+split", {"mode": "dense", "examples": True, "split": True}),
    ("hybrid", {"mode": "hybrid", "examples": False, "split": False}),
    ("hybrid+ex", {"mode": "hybrid", "examples": True, "split": False}),
    ("hybrid+ex+split", {"mode": "hybrid", "examples": True, "split": True}),
]
FINAL = "hybrid+ex+split"
T_FINAL = 0.5  # set before the tests: the "50 percent bubble" of the design
THRESHOLDS = [0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8]


def read_jsonl(path):
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


def gold_ids(p):
    return {x for slot in p["gold"] for x in slot}


def rank_metrics(prompts, ranked):
    """Slot recall at 1, 3 and 5, and the mean reciprocal rank of the first correct skill."""
    hit = {1: 0, 3: 0, 5: 0}
    slots, rr, n = 0, 0.0, 0
    for p in prompts:
        if not p["gold"]:
            continue
        ids = [c["id"] for c in ranked[p["id"]]]
        n += 1
        first = next((i + 1 for i, x in enumerate(ids) if x in gold_ids(p)), None)
        rr += 1.0 / first if first else 0.0
        for slot in p["gold"]:
            slots += 1
            for k in hit:
                if any(x in slot for x in ids[:k]):
                    hit[k] += 1
    if not slots:
        return {"n": 0}
    return {
        "n": n,
        "recall@1": hit[1] / slots,
        "recall@3": hit[3] / slots,
        "recall@5": hit[5] / slots,
        "mrr": rr / n,
    }


def select_metrics(prompts, chosen):
    """chosen: {prompt id: [skill ids]}. Slot recall, precision, false hint rate, mean count."""
    slots = hits = returned = good = none_n = none_hint = 0
    count = []
    for p in prompts:
        ids = chosen[p["id"]]
        count.append(len(ids))
        ok = gold_ids(p) | set(p.get("also_ok", []))
        returned += len(ids)
        good += sum(1 for x in ids if x in ok)
        if p["gold"]:
            for slot in p["gold"]:
                slots += 1
                hits += any(x in slot for x in ids)
        else:
            none_n += 1
            none_hint += bool(ids)
    rec = hits / slots if slots else 0.0
    prec = good / returned if returned else 1.0
    return {
        "recall": rec,
        "precision": prec,
        "f1": 2 * rec * prec / (rec + prec) if rec + prec else 0.0,
        "false_hint_rate": none_hint / none_n if none_n else 0.0,
        "mean_count": float(np.mean(count)) if count else 0.0,
        "n": len(prompts),
    }


def training_rows(prompts, ranked):
    rows = []
    for p in prompts:
        g, ok = gold_ids(p), set(p.get("also_ok", []))
        for c in ranked[p["id"]]:
            if c["id"] in ok and c["id"] not in g:
                continue  # an acceptable extra is not a clear positive or negative
            rows.append((c, 1.0 if c["id"] in g else 0.0))
    return rows


def crossfit_choose(index, prompts, ranked, cfg, weights):
    """weights: {"dev": w fitted on dev, "test": w fitted on test}. Each prompt gets the other half."""
    out = {}
    for p in prompts:
        w = weights["test" if p["split"] == "dev" else "dev"]
        out[p["id"]] = [r["id"] for r in core.select(index, ranked[p["id"]], cfg, w)]
    return out


def bootstrap(prompts, chosen, rounds=1000, seed=7):
    rng = np.random.default_rng(seed)
    vals = {"recall": [], "precision": [], "false_hint_rate": []}
    for _ in range(rounds):
        part = [prompts[i] for i in rng.integers(0, len(prompts), len(prompts))]
        m = select_metrics(part, chosen)
        for k, v in vals.items():
            v.append(m[k])
    return {
        k: [round(float(x), 3) for x in np.percentile(v, [2.5, 97.5])]
        for k, v in vals.items()
    }


def cos_stats(prompts, ranked):
    """Raw cosine of the best correct skill and of the best wrong skill (description vectors only)."""
    right, wrong_gold, wrong_none = [], [], []
    for p in prompts:
        g = gold_ids(p)
        r = [c["cos"] for c in ranked[p["id"]] if c["id"] in g]
        w = [c["cos"] for c in ranked[p["id"]] if c["id"] not in g]
        if g:
            right.append(max(r) if r else 0.0)
            wrong_gold.append(max(w))
        else:
            wrong_none.append(max(w))

    def q(v):
        return [round(float(x), 3) for x in np.percentile(v, [10, 25, 50, 75, 90])]

    return {
        "best_correct": q(right),
        "best_wrong_when_skill_needed": q(wrong_gold),
        "best_when_no_skill": q(wrong_none),
    }


def evaluate(index, prompts):
    emb = index.embedder()
    t0 = time.perf_counter()
    qvec = {
        s: {p["id"]: emb.embed(core.parts(p["prompt"], s), query=True) for p in prompts}
        for s in (False, True)
    }
    res = {"model": index.model, "skills": len(index.ids), "prompts": len(prompts)}
    res["embed_ms_per_prompt"] = round(
        1000 * (time.perf_counter() - t0) / (2 * len(prompts)), 2
    )
    res["ranking"], res["selection"], cal, ranked_all, weights_all = {}, {}, {}, {}, {}
    synth = [p for p in prompts if p["type"] != "real"]
    real = [p for p in prompts if p["type"] == "real"]
    for name, cfg in CONFIGS:
        t0 = time.perf_counter()
        ranked = {
            p["id"]: core.rank(index, p["prompt"], cfg, qvec[cfg["split"]][p["id"]])
            for p in prompts
        }
        ms = 1000 * (time.perf_counter() - t0) / len(prompts)
        ranked_all[name] = ranked
        res["ranking"][name] = {
            "all": rank_metrics(prompts, ranked),
            "synthetic": rank_metrics(synth, ranked),
            "real": rank_metrics(real, ranked),
            "search_ms": round(ms, 3),
        }
        w = {
            s: core.fit_calibration(
                training_rows([p for p in prompts if p["split"] == s], ranked),
                cfg["mode"],
            )
            for s in ("dev", "test")
        }
        w["all"] = core.fit_calibration(training_rows(prompts, ranked), cfg["mode"])
        weights_all[name] = w
        cal[core.cal_key(dict(core.DEFAULT, **cfg))] = {
            "weights": w["all"],
            "weights_dev": w["dev"],
            "weights_test": w["test"],
        }
        res["selection"][name] = {
            str(t): select_metrics(
                prompts,
                crossfit_choose(
                    index, prompts, ranked, dict(cfg, threshold=t, graph=False), w
                ),
            )
            for t in THRESHOLDS
        }

    cfg = dict(CONFIGS)[FINAL]
    ranked, w = ranked_all[FINAL], weights_all[FINAL]
    final_cfg = dict(cfg, threshold=T_FINAL, graph=False)
    chosen = crossfit_choose(index, prompts, ranked, final_cfg, w)
    res["final"] = {
        "config": FINAL,
        "threshold": T_FINAL,
        "metrics": select_metrics(prompts, chosen),
        "ci95": bootstrap(prompts, chosen),
    }
    res["final"]["chosen"] = chosen

    base = {}
    for k in (1, 3, 5):
        base[f"{FINAL} top-{k}, no threshold"] = select_metrics(
            prompts, {p["id"]: [c["id"] for c in ranked[p["id"]][:k]] for p in prompts}
        )
    for name in ("dense", "dense+ex"):
        rk = ranked_all[name]
        for t in (0.3, 0.4, 0.5, 0.6):
            ch = {
                p["id"]: [c["id"] for c in rk[p["id"]] if c["cos"] >= t][:5]
                for p in prompts
            }
            base[f"{name}, raw cosine >= {t}, max 5"] = select_metrics(prompts, ch)
    res["baselines"] = base

    res["graph"] = {}
    for label, part in (
        ("all prompts", prompts),
        ("two-skill prompts", [p for p in prompts if p["type"] == "multi"]),
    ):
        for g in (False, True):
            ch = crossfit_choose(index, part, ranked, dict(final_cfg, graph=g), w)
            res["graph"][f"{label}, graph {'on' if g else 'off'}"] = select_metrics(
                part, ch
            )

    res["ablation"] = {}
    for jump in (0.0, 0.3, 0.45, 0.6):
        for max_k in (3, 5):
            ch = crossfit_choose(
                index, prompts, ranked, dict(final_cfg, jump=jump, max_k=max_k), w
            )
            m = select_metrics(prompts, ch)
            multi = [p for p in prompts if p["type"] == "multi"]
            m["recall_two_skill"] = select_metrics(multi, ch)["recall"]
            res["ablation"][f"jump {jump}, max {max_k}"] = m

    res["by_type"] = {}
    for t in ["direct", "paraphrase", "multi", "real", "none", "nearmiss"]:
        part = [p for p in prompts if p["type"] == t]
        m = select_metrics(part, chosen)
        m.update(
            {
                k: v
                for k, v in rank_metrics(part, ranked).items()
                if k.startswith("recall@")
            }
        )
        res["by_type"][t] = m
    res["cos_stats"] = cos_stats(prompts, ranked_all["dense"])
    return res, cal


def pct(x):
    return f"{100 * x:.1f}"


def row(name, m):
    return f"| {name} | {pct(m['recall'])} | {pct(m['precision'])} | {pct(m['f1'])} | {pct(m['false_hint_rate'])} | {m['mean_count']:.2f} |"


def report(res):
    print(f"model {res['model']}, {res['skills']} skills, {res['prompts']} prompts")
    print(
        "\nRanking: slot recall at k (all prompts with a skill) and recall at 5 by source"
    )
    print("| Method | R@1 | R@3 | R@5 | MRR | R@5 synthetic | R@5 real | ms |")
    print("|---|---|---|---|---|---|---|---|")
    for name, r in res["ranking"].items():
        a = r["all"]
        print(
            f"| {name} | {pct(a['recall@1'])} | {pct(a['recall@3'])} | {pct(a['recall@5'])} | {a['mrr']:.3f} "
            f"| {pct(r['synthetic']['recall@5'])} | {pct(r['real']['recall@5'])} | {r['search_ms']} |"
        )
    head = "| Recall | Precision | F1 | False hints | Mean count |\n|---|---|---|---|---|---|"
    print("\nBubble at confidence 0.5 (cross-fitted)\n| Method " + head)
    for name, s in res["selection"].items():
        print(row(name, s["0.5"]))
    print(f"\nThreshold sweep for {FINAL}\n| Threshold " + head)
    for t, m in res["selection"][FINAL].items():
        print(row(t, m))
    print("\nBaselines\n| Method " + head)
    for name, m in res["baselines"].items():
        print(row(name, m))
    print("\nGraph\n| Case " + head)
    for name, m in res["graph"].items():
        print(row(name, m))
    print(
        "\nAblation of the cut rules\n| Rule | Recall | Precision | False hints | Mean count | Recall two-skill |\n|---|---|---|---|---|---|"
    )
    for name, m in res["ablation"].items():
        print(
            f"| {name} | {pct(m['recall'])} | {pct(m['precision'])} | {pct(m['false_hint_rate'])} | {m['mean_count']:.2f} | {pct(m['recall_two_skill'])} |"
        )
    print(
        "\nBy prompt type\n| Type | n | Recall | Precision | False hints | R@5 |\n|---|---|---|---|---|---|"
    )
    for t, m in res["by_type"].items():
        r5 = pct(m["recall@5"]) if "recall@5" in m else "-"
        print(
            f"| {t} | {m['n']} | {pct(m['recall'])} | {pct(m['precision'])} | {pct(m['false_hint_rate'])} | {r5} |"
        )
    f = res["final"]
    print(
        f"\nFinal: {f['config']} at {f['threshold']}: {json.dumps(f['metrics'])}\n95% intervals: {f['ci95']}"
    )
    print("Raw cosine percentiles 10/25/50/75/90:", res["cos_stats"])
    print("embed ms per prompt:", res["embed_ms_per_prompt"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="minilm")
    ap.add_argument("--index", default=f"{core.WORK}/index")
    ap.add_argument("--prompts", default=f"{core.WORK}/private/prompts.jsonl")
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    index = core.Index(args.index, args.model)
    res, cal = evaluate(index, read_jsonl(args.prompts))
    out = args.out or f"{ROOT}/results/offline-{args.model}.json"
    os.makedirs(os.path.dirname(out), exist_ok=True)
    core.write_json(res, out, indent=1)
    core.write_json(
        cal, os.path.join(args.index, f"calibration-{args.model}.json"), indent=1
    )
    report(res)


if __name__ == "__main__":
    main()
