#!/usr/bin/env python3
"""Scale test of the full hint pipeline: search plus judge with about 2,960 skills in the index.

The 2,800 added skills are real public descriptions (data only, see scale_eval.py).
Two cases:
  ex     the 162 local skills have example prompts, the added skills do not (best case)
  noex   no skill has example prompts (worst case)

  exp_scale_judge.py run --case ex     build the index, call the judge for each prompt
  exp_scale_judge.py report --case ex  metrics
"""

import argparse
import concurrent.futures
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "bench"))
import exp_judge as ej
import offline_eval as oe
import scale_eval

from skv import core, judge

N_DISTRACT = 2800
N_CAND = 12


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run", "report"])
    ap.add_argument("--case", default="ex", choices=["ex", "noex"])
    ap.add_argument("--jobs", type=int, default=4)
    args = ap.parse_args()
    idx_dir = f"{core.WORK}/index-scale-{args.case}"
    out = f"{core.WORK}/judge-scale-{args.case}"
    os.makedirs(out, exist_ok=True)
    records = core.read_json(core.WORK + "/index/skills.json")
    if not os.path.exists(f"{idx_dir}/skills.json"):
        emb = core.Embedder("minilm")
        pool, _ = scale_eval.load_distractors(records, emb)
        random.Random(11).shuffle(pool)
        for r in pool:
            r["tier"] = "vault"
        examples = {}
        if args.case == "ex":
            for name in sorted(os.listdir(f"{ROOT}/data/examples")):
                examples.update(core.read_json(f"{ROOT}/data/examples/{name}"))
        core.build_index(
            records + pool[:N_DISTRACT],
            examples,
            {},
            idx_dir,
            model="minilm",
            embedder=emb,
        )
    index = core.Index(idx_dir, "minilm")
    prompts = oe.read_jsonl(core.WORK + "/private/prompts.jsonl")
    tb = ej.tables(index, prompts)
    core_ids = [r["id"] for r in records if r["tier"] == "core"]
    cands = {}
    for i, t in tb.items():
        top = [k for k, _ in sorted(t.items(), key=lambda kv: -kv[1])[:N_CAND]]
        cands[i] = top + [x for x in core_ids if x not in top]
    slots = sum(len(p["gold"]) for p in prompts)
    ceil = sum(any(x in s for x in cands[p["id"]]) for p in prompts for s in p["gold"])
    print(
        f"{len(index.ids)} skills. A correct skill is in the candidates for {ceil} of {slots} needs ({100 * ceil / slots:.1f} percent)."
    )
    if args.cmd == "run":

        def one(p):
            path = f"{out}/{p['id']}.json"
            if os.path.exists(path):
                return "skip"
            recs = [index.records[index.pos[i]] for i in cands[p["id"]]]
            try:
                need, ms = judge.judge(p["prompt"], recs, f"{core.WORK}/arms/AN")
            except Exception as err:  # noqa: BLE001 - one failed call must not stop the batch
                return f"error {p['id']}: {err}"
            core.write_json({"id": p["id"], "need": need, "ms": ms}, path)
            return "ok"

        counts = {}
        with concurrent.futures.ThreadPoolExecutor(args.jobs) as ex:
            for r in ex.map(one, prompts):
                key = r if r in ("ok", "skip") else "error"
                counts[key] = counts.get(key, 0) + 1
                if key == "error":
                    print(r)
        print("done", counts)
    part = [p for p in prompts if os.path.exists(f"{out}/{p['id']}.json")]
    chosen = {p["id"]: core.read_json(f"{out}/{p['id']}.json")["need"] for p in part}
    m = oe.select_metrics(part, chosen)
    real = oe.select_metrics([p for p in part if p["type"] == "real"], chosen)
    thr = oe.select_metrics(
        prompts, {p["id"]: core.tiers(tb[p["id"]], 0.6)[0] for p in prompts}
    )
    print(
        "| Case | Skills | Method | Recall | Precision | F1 | False hints | Recall real |\n|---|---|---|---|---|---|---|---|"
    )
    print(
        f"| {args.case} | {len(index.ids)} | threshold 0.6 | {oe.pct(thr['recall'])} | {oe.pct(thr['precision'])} | {oe.pct(thr['f1'])} | {oe.pct(thr['false_hint_rate'])} | - |"
    )
    print(
        f"| {args.case} | {len(index.ids)} | judge, {N_CAND} candidates plus core ({len(part)} prompts) | {oe.pct(m['recall'])} | {oe.pct(m['precision'])} | {oe.pct(m['f1'])} | {oe.pct(m['false_hint_rate'])} | {oe.pct(real['recall'])} |"
    )


if __name__ == "__main__":
    main()
