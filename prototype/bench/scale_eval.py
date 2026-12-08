#!/usr/bin/env python3
"""Scale test of the search: add real public skill descriptions as distractors and measure again.

The distractors come from one public index file (names and descriptions only). They are data for
the offline search test. They never enter a model context, and no file of them is installed.

Usage: scale_eval.py [--model minilm] [--sizes 0,500,1000,2000,2992]
"""

import argparse
import json
import os
import random
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "bench"))
import offline_eval

from skv import core

DISTRACTORS = core.WORK + "/untrusted-distractors/skills_index.json"


def load_distractors(records, emb):
    """Usable public descriptions, without the ones that are the same skill as a corpus skill."""
    rows = core.read_json(DISTRACTORS)
    names = {r["id"] for r in records} | {r["name"] for r in records}
    out, seen = [], set()
    for r in rows:
        desc, name = r.get("description"), r.get("name") or r.get("id")
        if (
            not isinstance(desc, str)
            or not isinstance(name, str)
            or not 40 <= len(desc) <= 1200
        ):
            continue
        sid = "x-" + "".join(c if c.isalnum() else "-" for c in name.lower())[:60]
        if name in names or sid in seen:
            continue
        seen.add(sid)
        out.append(
            {
                "id": sid,
                "name": name,
                "description": " ".join(desc.split()),
                "when_to_use": "",
                "headings": [],
                "path": "",
            }
        )
    own = emb.embed([core.skill_text(r) for r in records])
    theirs = emb.embed([core.skill_text(r) for r in out])
    near = (theirs @ own.T).max(axis=1)
    kept = [r for r, s in zip(out, near, strict=True) if s < 0.8]
    return kept, len(out) - len(kept)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="minilm")
    ap.add_argument("--sizes", default="0,500,1000,2000,2800")
    args = ap.parse_args()
    records = core.read_json(core.WORK + "/index/skills.json")
    prompts = offline_eval.read_jsonl(core.WORK + "/private/prompts.jsonl")
    examples = {}
    for name in sorted(os.listdir(f"{ROOT}/data/examples")):
        examples.update(core.read_json(f"{ROOT}/data/examples/{name}"))
    emb = core.Embedder(args.model)
    pool, dropped = load_distractors(records, emb)
    random.Random(11).shuffle(pool)
    print(
        f"distractors usable: {len(pool)}, removed as near copies of a corpus skill: {dropped}"
    )
    res = {
        "model": args.model,
        "distractor_pool": len(pool),
        "removed_near_copies": dropped,
        "sizes": {},
    }
    for n in [int(x) for x in args.sizes.split(",")]:
        recs = records + pool[:n]
        with tempfile.TemporaryDirectory() as tmp:
            t0 = time.perf_counter()
            core.build_index(recs, examples, {}, tmp, model=args.model, embedder=emb)
            build_s = time.perf_counter() - t0
            size_mb = (
                sum(os.path.getsize(os.path.join(tmp, f)) for f in os.listdir(tmp))
                / 1e6
            )
            index = core.Index(tmp, args.model)
            index._emb = emb
            r, _ = offline_eval.evaluate(index, prompts)
        row = {
            "skills": len(recs),
            "build_s": round(build_s, 1),
            "index_mb": round(size_mb, 1),
        }
        for cfg in ("bm25", "dense", "hybrid", "hybrid+ex+split"):
            rk = r["ranking"][cfg]
            row[cfg] = {
                "recall@1": rk["all"]["recall@1"],
                "recall@5": rk["all"]["recall@5"],
                "recall@5_real": rk["real"]["recall@5"],
                "search_ms": rk["search_ms"],
                "bubble": {
                    k: r["selection"][cfg]["0.5"][k]
                    for k in ("recall", "precision", "false_hint_rate", "mean_count")
                },
            }
        res["sizes"][str(n)] = row
        h, f = row["hybrid"], row["hybrid+ex+split"]
        print(
            f"{len(recs):5d} skills | hybrid no examples R@1 {100 * h['recall@1']:.1f} R@5 {100 * h['recall@5']:.1f} "
            f"bubble rec {100 * h['bubble']['recall']:.1f} prec {100 * h['bubble']['precision']:.1f} false {100 * h['bubble']['false_hint_rate']:.1f} "
            f"| with examples R@1 {100 * f['recall@1']:.1f} R@5 {100 * f['recall@5']:.1f} bubble rec {100 * f['bubble']['recall']:.1f} "
            f"prec {100 * f['bubble']['precision']:.1f} false {100 * f['bubble']['false_hint_rate']:.1f} | search {f['search_ms']} ms, index {row['index_mb']} MB, build {row['build_s']} s",
            flush=True,
        )
    core.write_json(res, f"{ROOT}/results/scale-{args.model}.json", indent=1)
    print(json.dumps({"vector_bytes_per_skill_with_8_examples": 9 * 384 * 4}))


if __name__ == "__main__":
    main()
