#!/usr/bin/env python3
"""Make the result tables of the full tests from results/e2e-MODEL.jsonl and the labeled prompts.

Usage: report_e2e.py [--model haiku]
"""

import argparse
import json
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from skv import core

ORDER = [
    "AN",
    "A0",
    "A1",
    "A2",
    "A3",
    "A3w",
    "A4",
    "B2",
    "B3",
    "A0j",
    "A4j",
    "R1",
    "R2",
    "R3",
    "R4",
    "R5",
    "R6",
    "X1",
    "X2",
    "X3",
    "X4",
    "X5",
    "X6",
    "C3",
    "C6",
    "P7",
    "R7",
    "R7L",
    "R7S",
]
NAMES = {
    "AN": "No skills (control)",
    "A0": "Full list (method at this time)",
    "A1": "Routers only",
    "A2": "Vault search only",
    "A3": "Combined",
    "A3w": "Combined, wide bubble 0.3",
    "A4": "Thin list with hook",
    "B2": "Lean vault, two hint tiers",
    "B3": "Lean vault, judge",
    "A0j": "Full list plus judge hook",
    "A4j": "Names-only list plus judge hook",
    "R1": "Rust hook, daemon, two hint tiers",
    "R2": "Rust hook, BM25 only",
    "R3": "Core list plus Rust hook",
    "R4": "Rust hook, sure 0.4, possible 0.1",
    "R5": "Rust hook, sure 0.3, possible 0.1",
    "R6": "Rust hook, sure 0.4, possible 0.1, open text",
    "X1": "Test arm: R6 values, fit text, 3 sure skills at most",
    "X2": "Test arm: R6 with a longer description",
    "X3": "Test arm: sure 0.4, possible 0.1, mixed text",
    "X4": "Test arm: R6 with the lead rule, possible alone from 0.2, 3 sure skills at most",
    "X5": "Test arm: X4 with the strict text when no sure skill exists",
    "X6": "Test arm: X3 with the lead rule and a short description",
    "C3": "Candidate: X3 plus the core list",
    "C6": "Test arm: the hint policy of R7S with the full core list",
    "P7": "Test arm: the hint policy of R7S with no native skills",
    "R7": "Default arm: the hint policy of R6, core skills with the name only",
    "R7L": "R7 with the lead rule, 3 sure skills, a hint budget, strict text for a weak possible skill alone",
    "R7S": "R7L with the mixed text for the possible skills",
}


def read_jsonl(path):
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


def gold_ids(p):
    return {x for slot in p["gold"] for x in slot}


def metrics(rows, prompts):
    slots = hits = loaded_n = good = none_n = none_load = any_hit = with_gold = 0
    for r in rows:
        p = prompts[r["id"]]
        ok = gold_ids(p) | set(p.get("also_ok", []))
        loaded_n += len(r["loaded"])
        good += sum(1 for x in r["loaded"] if x in ok)
        if p["gold"]:
            with_gold += 1
            h = [any(x in slot for x in r["loaded"]) for slot in p["gold"]]
            slots += len(h)
            hits += sum(h)
            any_hit += any(h)
        else:
            none_n += 1
            none_load += any(x not in ok for x in r["loaded"])
    return {
        "n": len(rows),
        "recall": hits / slots if slots else None,
        "precision": good / loaded_n if loaded_n else None,
        "false_load_rate": none_load / none_n if none_n else None,
        "f1": (
            2
            * (hits / slots)
            * (good / loaded_n)
            / ((hits / slots) + (good / loaded_n))
        )
        if slots and loaded_n and hits
        else None,
        "loads_per_prompt": loaded_n / len(rows) if rows else None,
        "slots": slots,
        "none_n": none_n,
    }


def pct(x):
    return "-" if x is None else f"{100 * x:.1f}"


def num(x):
    return "-" if x is None else f"{x:,.0f}"


def paired(rows_a, rows_b, prompts, rounds=2000, seed=3):
    """Recall difference a minus b on the prompts that both arms ran, with a bootstrap interval."""
    a = {r["id"]: r for r in rows_a}
    b = {r["id"]: r for r in rows_b}
    ids = [i for i in a if i in b and prompts[i]["gold"]]

    def frac(r, p):
        return float(
            np.mean([any(x in slot for x in r["loaded"]) for slot in p["gold"]])
        )

    da = np.array([frac(a[i], prompts[i]) for i in ids])
    db = np.array([frac(b[i], prompts[i]) for i in ids])
    rng = np.random.default_rng(seed)
    diffs = [
        float(np.mean((da - db)[rng.integers(0, len(ids), len(ids))]))
        for _ in range(rounds)
    ]
    return {
        "n": len(ids),
        "diff": float(np.mean(da - db)),
        "ci95": [float(x) for x in np.percentile(diffs, [2.5, 97.5])],
        "a_only": int(np.sum(da > db)),
        "b_only": int(np.sum(db > da)),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="haiku")
    ap.add_argument("--prompts", default=core.WORK + "/private/prompts.jsonl")
    ap.add_argument("--tag", default="")
    args = ap.parse_args()
    tag = "-" + args.tag.lstrip("-") if args.tag else ""
    prompts = {p["id"]: p for p in read_jsonl(args.prompts)}
    rows = [
        r
        for r in read_jsonl(f"{ROOT}/results/e2e-{args.model}{tag}.jsonl")
        if r["id"] in prompts
    ]
    arms = [a for a in ORDER if any(r["arm"] == a for r in rows)]
    by = {a: [r for r in rows if r["arm"] == a] for a in arms}
    base_ctx = {r["id"]: r["first_ctx"] for r in by.get("AN", [])}
    summary = {"model": args.model, "arms": {}}

    print(f"## Model: {args.model}\n")
    print("### Skill choice\n")
    print(
        "| Arm | Runs | Skill recall | Precision | F1 | False loads | Loads for each prompt |"
    )
    print("|---|---|---|---|---|---|---|")
    for a in arms:
        m = metrics(by[a], prompts)
        summary["arms"][a] = {"choice": m}
        print(
            f"| {a} {NAMES[a]} | {m['n']} | {pct(m['recall'])} | {pct(m['precision'])} | {pct(m['f1'])} | {pct(m['false_load_rate'])} | {m['loads_per_prompt']:.2f} |"
        )

    print("\n### Context tokens and time\n")
    print(
        "| Arm | First request tokens | Skill system tokens | Share of full list | Hint characters | Input tokens, all turns | Turns | Session seconds | Hook ms (median, p95) |"
    )
    print("|---|---|---|---|---|---|---|---|---|")
    over = {}
    for a in arms:
        rs = by[a]
        ctx = float(np.mean([r["first_ctx"] for r in rs if r["first_ctx"]]))
        common = [r for r in rs if r["id"] in base_ctx and r["first_ctx"]]
        over[a] = (
            float(np.mean([r["first_ctx"] - base_ctx[r["id"]] for r in common]))
            if common
            else None
        )
        hook = [r["hook_ms"] for r in rs if r.get("hook_ms") is not None]
        summary["arms"][a]["tokens"] = {
            "first_ctx": ctx,
            "overhead": over[a],
            "total_in": float(np.mean([r["total_in"] for r in rs])),
            "turns": float(np.mean([r["turns"] or 0 for r in rs])),
            "wall_s": float(np.mean([r["wall_s"] for r in rs if r["wall_s"]])),
            "hook_ms_median": float(np.median(hook)) if hook else None,
            "hook_ms_p95": float(np.percentile(hook, 95)) if hook else None,
            "cost": float(np.mean([r["cost"] or 0 for r in rs])),
            "hint_chars": float(np.mean([r.get("hint_chars") or 0 for r in rs])),
        }
    for a in arms:
        t = summary["arms"][a]["tokens"]
        share = (
            pct(over[a] / over["A0"])
            if over.get(a) is not None and over.get("A0")
            else "-"
        )
        hook = (
            f"{t['hook_ms_median']:.0f}, {t['hook_ms_p95']:.0f}"
            if t["hook_ms_median"] is not None
            else "-"
        )
        print(
            f"| {a} | {num(t['first_ctx'])} | {num(over[a])} | {share} | {num(t['hint_chars'])} | {num(t['total_in'])} | {t['turns']:.1f} | {t['wall_s']:.1f} | {hook} |"
        )

    print("\n### Skill recall by prompt type\n")
    types = ["direct", "paraphrase", "multi", "real"]
    print("| Arm | " + " | ".join(types) + " |")
    print("|---|" + "---|" * len(types))
    for a in arms:
        cells = []
        for t in types:
            part = [
                r
                for r in by[a]
                if prompts[r["id"]]["type"] == t and prompts[r["id"]]["gold"]
            ]
            m = metrics(part, prompts)
            cells.append(f"{pct(m['recall'])} (n={len(part)})")
            summary["arms"][a].setdefault("recall_by_type", {})[t] = m["recall"]
        print(f"| {a} | " + " | ".join(cells) + " |")

    print("\n### False loads by prompt type (prompts that need no skill)\n")
    types = ["none", "nearmiss", "real"]
    print("| Arm | " + " | ".join(types) + " |")
    print("|---|" + "---|" * len(types))
    for a in arms:
        cells = []
        for t in types:
            part = [
                r
                for r in by[a]
                if prompts[r["id"]]["type"] == t and not prompts[r["id"]]["gold"]
            ]
            m = metrics(part, prompts)
            cells.append(f"{pct(m['false_load_rate'])} (n={len(part)})")
            summary["arms"][a].setdefault("false_by_type", {})[t] = m["false_load_rate"]
        print(f"| {a} | " + " | ".join(cells) + " |")

    print("\n### How the hook and the model work together (arms with a hook)\n")
    print(
        "| Arm | Prompts with a skill need | Hint had a correct skill | Model loaded it after a correct hint | Loaded with no correct hint | Hints on prompts with no need | Loads after those hints |"
    )
    print("|---|---|---|---|---|---|---|")
    for a in arms:
        rs = by[a]
        if not any(r.get("hook_ms") is not None for r in rs):
            continue
        need = [r for r in rs if prompts[r["id"]]["gold"]]
        hint_ok = [r for r in need if set(r["hints"]) & gold_ids(prompts[r["id"]])]
        used = [r for r in hint_ok if set(r["loaded"]) & gold_ids(prompts[r["id"]])]
        no_hint = [r for r in need if r not in hint_ok]
        saved = [r for r in no_hint if set(r["loaded"]) & gold_ids(prompts[r["id"]])]
        none = [r for r in rs if not prompts[r["id"]]["gold"]]
        none_hint = [r for r in none if r["hints"]]
        none_load = [r for r in none_hint if r["loaded"]]
        summary["arms"][a]["hook"] = {
            "need": len(need),
            "hint_ok": len(hint_ok),
            "used": len(used),
            "saved_without_hint": len(saved),
            "none": len(none),
            "none_hint": len(none_hint),
            "none_load": len(none_load),
        }
        print(
            f"| {a} | {len(need)} | {len(hint_ok)} ({pct(len(hint_ok) / len(need))}) | {len(used)} ({pct(len(used) / max(1, len(hint_ok)))}) "
            f"| {len(saved)} of {len(no_hint)} | {len(none_hint)} of {len(none)} | {len(none_load)} |"
        )

    print("\n### Routers and searches\n")
    print("| Arm | Runs with a router load | Runs with a search command |")
    print("|---|---|---|")
    for a in arms:
        rs = by[a]
        rt = sum(1 for r in rs if r["routers"])
        se = sum(1 for r in rs if r["searches"])
        summary["arms"][a]["routers"] = rt
        summary["arms"][a]["searches"] = se
        print(f"| {a} | {rt} | {se} |")

    if "A0" in by:
        print("\n### Paired comparison of skill recall with the full list (A0)\n")
        print(
            "| Arm | Prompts | Recall difference to A0 | 95 percent interval | Prompts only this arm got | Prompts only A0 got |"
        )
        print("|---|---|---|---|---|---|")
        for a in arms:
            if a in ("A0", "AN"):
                continue
            d = paired(by[a], by["A0"], prompts)
            summary["arms"][a]["vs_A0"] = d
            print(
                f"| {a} | {d['n']} | {100 * d['diff']:+.1f} | {100 * d['ci95'][0]:+.1f} to {100 * d['ci95'][1]:+.1f} | {d['a_only']} | {d['b_only']} |"
            )
    core.write_json(
        summary, f"{ROOT}/results/e2e-summary-{args.model}{tag}.json", indent=1
    )


if __name__ == "__main__":
    main()
