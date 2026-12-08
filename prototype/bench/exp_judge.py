#!/usr/bin/env python3
"""Experiment: a small model (Haiku) judges the search candidates before they become hints.

The search gives 8 candidates for each prompt. The judge sees the prompt and one line for each candidate
and returns the skills that the request needs. The call is outside the main session, so it adds no
tokens to the main context. It adds about 3 seconds for each call.

  exp_judge.py run [--jobs 3]     call the judge for each prompt (outputs are kept, safe to start again)
  exp_judge.py report             metrics of the strategies
"""

import argparse
import concurrent.futures
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "bench"))
import exp_parts as ep
import offline_eval as oe

from skv import core

OUT = core.WORK + "/judge-cand"
CLAUDE = "/opt/claude-code/bin/claude"
N_CAND = 8
GIST = 170
EXTRA_ENV = {}  # v3: keeps the instruction files of the user out of the judge call
SYSTEM = (
    "You decide which skills an AI coding assistant must load for a user message. A skill is an instruction pack for one kind of work. "
    "Select a skill only when the message asks for the kind of work that the skill is for. A shared word or topic is not enough. "
    "Questions about a concept, chat, and follow-up messages such as 'yes go ahead' need no skill. Most messages need no skill or one skill. "
    'Reply with one line of JSON only: {"need": ["skill-id"]} or {"need": []}.'
)


def gist(rec):
    limit = GIST
    text = " ".join((rec["description"] + " " + rec.get("when_to_use", "")).split())
    return text if len(text) <= limit else text[: limit - 3] + "..."


def judge_prompt(index, prompt, cands):
    lines = [f"- {i}: {gist(index.records[index.pos[i]])}" for i in cands]
    return (
        "USER MESSAGE:\n<<<\n"
        + prompt[:4000]
        + "\n>>>\n\nCANDIDATE SKILLS:\n"
        + "\n".join(lines)
        + "\n\nWhich candidate skills does the message need?"
    )


def call_judge(index, p, cands, model="haiku"):
    path = f"{OUT}/{p['id']}.json"
    if os.path.exists(path):
        return "skip"
    env = (
        {k: os.environ.get(k, "") for k in ("HOME", "PATH", "USER", "XDG_RUNTIME_DIR")}
        | {"LANG": "en_US.UTF-8", "TERM": "dumb"}
        | EXTRA_ENV
    )
    cmd = [
        CLAUDE,
        "-p",
        "--model",
        model,
        "--system-prompt",
        SYSTEM,
        "--tools",
        "",
        "--disable-slash-commands",
    ]
    cmd += [
        "--setting-sources",
        "project",
        "--strict-mcp-config",
        "--no-session-persistence",
        "--output-format",
        "json",
        "--max-turns",
        "1",
    ]
    r = subprocess.run(
        cmd,
        input=judge_prompt(index, p["prompt"], cands),
        capture_output=True,
        text=True,
        timeout=120,
        cwd=f"{core.WORK}/arms/AN",
        env=env,
        check=False,
    )
    try:
        d = json.loads(r.stdout)
        need = json.loads(re.search(r"\{.*\}", d["result"], re.DOTALL).group(0))["need"]
    except (ValueError, KeyError, AttributeError, TypeError):
        return f"bad output for {p['id']}: {r.stdout[-160:]}"
    core.write_json(
        {
            "id": p["id"],
            "cands": cands,
            "need": [x for x in need if x in cands],
            "ms": d.get("duration_ms"),
            "api_ms": d.get("duration_api_ms"),
            "cost": d.get("total_cost_usd"),
            "usage": {
                k: (d.get("usage") or {}).get(k)
                for k in (
                    "input_tokens",
                    "cache_creation_input_tokens",
                    "cache_read_input_tokens",
                    "output_tokens",
                )
            },
        },
        path,
    )
    return "ok"


def tables(index, prompts):
    emb = index.embedder()
    ranked = {
        p["id"]: core.rank(
            index, p["prompt"], ep.CFG, emb.embed([p["prompt"]], query=True)
        )
        for p in prompts
    }
    w = {
        s: core.fit_calibration(
            oe.training_rows([p for p in prompts if p["split"] == s], ranked), "hybrid"
        )
        for s in ("dev", "test")
    }
    return {
        p["id"]: ep.conf_table(
            index, p, w["test" if p["split"] == "dev" else "dev"], emb, True
        )
        for p in prompts
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run", "report"])
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--index", default=f"{core.WORK}/index-minilm-exp")
    ap.add_argument(
        "--variant",
        default="v1",
        help="v2: the core skills are always candidates, longer lines. v3: v2 with a lean judge call",
    )
    args = ap.parse_args()
    index = core.Index(args.index, "minilm")
    prompts = oe.read_jsonl(core.WORK + "/private/prompts.jsonl")
    tb = tables(index, prompts)
    cands = {
        i: [k for k, _ in sorted(t.items(), key=lambda kv: -kv[1])[:N_CAND]]
        for i, t in tb.items()
    }
    if args.variant in ("v2", "v3", "v3b"):
        global OUT, GIST
        OUT, GIST = f"{core.WORK}/judge-cand-{args.variant}", 300
        if args.variant.startswith("v3"):
            EXTRA_ENV["CLAUDE_CODE_DISABLE_CLAUDE_MDS"] = "1"
        core_ids = [r["id"] for r in index.records if r["tier"] == "core"]
        cands = {i: c + [x for x in core_ids if x not in c] for i, c in cands.items()}
    os.makedirs(OUT, exist_ok=True)
    if args.cmd == "run":
        counts = {}
        with concurrent.futures.ThreadPoolExecutor(args.jobs) as ex:
            for r in ex.map(lambda p: call_judge(index, p, cands[p["id"]]), prompts):
                key = r if r in ("ok", "skip") else "error"
                counts[key] = counts.get(key, 0) + 1
                if key == "error":
                    print(r)
        print("done", counts)
        return
    judged = {
        p["id"]: core.read_json(f"{OUT}/{p['id']}.json")
        for p in prompts
        if os.path.exists(f"{OUT}/{p['id']}.json")
    }
    part = [p for p in prompts if p["id"] in judged]
    multi = [p for p in part if p["type"] == "multi"]
    real = [p for p in part if p["type"] == "real"]
    print(
        f"{len(part)} prompts with a judge output. Median judge time: {sorted(j['ms'] or 0 for j in judged.values())[len(judged) // 2]} ms"
    )
    print(
        "| Strategy | Recall | Precision | F1 | False hints | Mean count | Recall two-skill | Recall real | Judge calls |"
    )
    print("|---|---|---|---|---|---|---|---|---|")

    def show(name, chosen, calls):
        m = oe.select_metrics(part, chosen)
        print(
            f"| {name} | {oe.pct(m['recall'])} | {oe.pct(m['precision'])} | {oe.pct(m['f1'])} | {oe.pct(m['false_hint_rate'])} | {m['mean_count']:.2f} "
            f"| {oe.pct(oe.select_metrics(multi, chosen)['recall'])} | {oe.pct(oe.select_metrics(real, chosen)['recall'])} | {oe.pct(calls / len(part))} |"
        )

    for t in (0.5, 0.6):
        show(
            f"Threshold {t} only",
            {p["id"]: ep.pick(tb[p["id"]], t, None)[0] for p in part},
            0,
        )
    show(
        "Judge on all prompts (8 candidates)",
        {p["id"]: judged[p["id"]]["need"] for p in part},
        len(part),
    )
    for hi, lo in ((0.6, 0.15), (0.6, 0.05), (0.8, 0.1), (0.9, 0.05), (0.95, 0.03)):
        chosen, calls = {}, 0
        for p in part:
            t = tb[p["id"]]
            sure = [i for i, c in t.items() if c >= hi]
            gray = [i for i, c in t.items() if lo <= c < hi]
            calls += bool(gray)
            chosen[p["id"]] = sure + [i for i in judged[p["id"]]["need"] if i in gray]
        show(f"Sure at {hi}, judge for {lo} to {hi}", chosen, calls)
    for lo in (0.05, 0.15):
        chosen, calls = {}, 0
        for p in part:
            t = tb[p["id"]]
            go = any(c >= lo for c in t.values())
            calls += go
            chosen[p["id"]] = judged[p["id"]]["need"] if go else []
        show(
            f"Judge decides all, called when a candidate has {lo} or more",
            chosen,
            calls,
        )


if __name__ == "__main__":
    main()
