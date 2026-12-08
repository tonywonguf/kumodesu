#!/usr/bin/env python3
"""Task quality test: answer questions that need facts from one skill, then score the answers.

  quality.py run --model haiku     answer each case in each arm (headless Claude, 8 turns)
  quality.py judge                 a Sonnet judge scores each answer against the 3 rubric facts
  quality.py report                tables: the score of each arm, the difference to the first
                                   arm, and the score with and without the correct skill

  --arms A,B,C    the arms (the first arm is the base of the comparison)
  --tag NAME      one folder for each batch: raw/MODEL-quality-NAME and raw/judge-MODEL-NAME

The judge does not see the arm name. It sees the question, the rubric and the answer only.
"""

import argparse
import concurrent.futures
import json
import os
import random
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "bench"))
import run_e2e
from skv import core

CASES = core.WORK + "/quality_cases.jsonl"
ARMS = ["AN", "A0", "R1", "R6", "R7", "R7L", "R7S", "C6"]
TAG = [""]  # the batch tag: "" or "-NAME"
JUDGE_PROMPT = """You are a strict grader. A user asked an AI assistant a question. Decide for each of the 3 facts if the answer contains it.

A fact counts only if the answer states it clearly (the same command, name, number or rule, or an exact equivalent). A vague or partial statement does not count. Do not use your own knowledge to fill gaps.

QUESTION:
{question}

FACTS:
1. {f1}
2. {f2}
3. {f3}

ANSWER (may be empty):
<<<
{answer}
>>>

Reply with one line of JSON only, for example {{"facts": [1, 0, 1]}}. Use 1 if the answer contains the fact, 0 if not."""


def answer_of(path):
    """The final answer text of one raw output: the result text, or all assistant text if there is none."""
    texts, final = [], ""
    for d in run_e2e.read_jsonl(path):
        if d.get("type") == "assistant":
            texts += [
                c["text"]
                for c in d["message"].get("content", [])
                if c.get("type") == "text"
            ]
        elif d.get("type") == "result" and isinstance(d.get("result"), str):
            final = d["result"]
    return final if len(final) > 200 else "\n\n".join(texts)


def cmd_run(args):
    cases = run_e2e.read_jsonl(CASES)
    jobs = [(a, c) for c in cases for a in ARMS]
    counts = {}
    with concurrent.futures.ThreadPoolExecutor(args.jobs) as ex:
        futs = [
            ex.submit(run_e2e.run_one, a, c, args.model, 8, "-quality" + TAG[0])
            for a, c in jobs
        ]
        for fut in concurrent.futures.as_completed(futs):
            r = fut.result()
            counts[r if r in ("ok", "skip", "limit", "timeout") else "error"] = (
                counts.get(r, 0) + 1
            )
    print("done", counts)
    return 0


def judge_one(model, arm, case, judge_model):
    out = f"{run_e2e.RAW}/judge-{model}{TAG[0]}/{arm}/{case['id']}.json"
    raw = f"{run_e2e.RAW}/{model}-quality{TAG[0]}/{arm}/{case['id']}.jsonl"
    if os.path.exists(out) or not os.path.exists(raw):
        return "skip"
    os.makedirs(os.path.dirname(out), exist_ok=True)
    answer = answer_of(raw)[:12000]
    prompt = JUDGE_PROMPT.format(
        question=case["prompt"],
        f1=case["rubric"][0],
        f2=case["rubric"][1],
        f3=case["rubric"][2],
        answer=answer,
    )
    env = {
        k: os.environ.get(k, "") for k in ("HOME", "PATH", "USER", "XDG_RUNTIME_DIR")
    } | {"LANG": "en_US.UTF-8", "TERM": "dumb"}
    cmd = [
        run_e2e.CLAUDE,
        "-p",
        "--model",
        judge_model,
        "--setting-sources",
        "project",
        "--strict-mcp-config",
    ]
    cmd += [
        "--output-format",
        "json",
        "--max-turns",
        "1",
        "--tools",
        "",
        "--disable-slash-commands",
        "--no-session-persistence",
    ]
    p = subprocess.run(
        cmd,
        input=prompt,
        capture_output=True,
        text=True,
        timeout=300,
        cwd=f"{core.WORK}/arms/AN",
        env=env,
        check=False,
    )
    try:
        text = json.loads(p.stdout)["result"]
        facts = json.loads(re.search(r"\{.*\}", text, re.DOTALL).group(0))["facts"]
        facts = [int(bool(x)) for x in facts][:3]
    except (ValueError, KeyError, AttributeError, TypeError):
        return f"bad judge output: {p.stdout[-200:]}"
    core.write_json(
        {"id": case["id"], "arm": arm, "facts": facts, "answer_chars": len(answer)}, out
    )
    return "ok"


def cmd_judge(args):
    cases = run_e2e.read_jsonl(CASES)
    counts = {}
    with concurrent.futures.ThreadPoolExecutor(args.jobs) as ex:
        futs = [
            ex.submit(judge_one, args.model, a, c, args.judge)
            for c in cases
            for a in ARMS
        ]
        for fut in concurrent.futures.as_completed(futs):
            r = fut.result()
            key = r if r in ("ok", "skip") else "error"
            counts[key] = counts.get(key, 0) + 1
            if key == "error":
                print(r)
    print("done", counts)
    return 0


def boot(values, n=10000, seed=7):
    """The 95 percent interval of the mean, from a bootstrap on the cases."""
    if not values:
        return (0.0, 0.0)
    rnd = random.Random(seed)
    k = len(values)
    means = sorted(sum(rnd.choices(values, k=k)) / k for _ in range(n))
    return means[int(0.025 * n)], means[int(0.975 * n) - 1]


def mean(values):
    return sum(values) / len(values) if values else float("nan")


def cmd_report(args):
    cases = {c["id"]: c for c in run_e2e.read_jsonl(CASES)}
    ids = set(core.Index(core.WORK + "/index").ids)
    rows = []
    for arm in ARMS:
        for cid, case in cases.items():
            raw = f"{run_e2e.RAW}/{args.model}-quality{TAG[0]}/{arm}/{cid}.jsonl"
            jf = f"{run_e2e.RAW}/judge-{args.model}{TAG[0]}/{arm}/{cid}.json"
            if not (os.path.exists(raw) and os.path.exists(jf)):
                continue
            run = run_e2e.parse_run(raw, ids)
            j = core.read_json(jf)
            rows.append(
                {
                    "arm": arm,
                    "id": cid,
                    "skill": case["skill"],
                    "score": sum(j["facts"]) / 3,
                    "right_skill": case["skill"] in run["loaded"],
                    "loaded": run["loaded"],
                    "total_in": run["total_in"],
                    "turns": run["turns"],
                    "first_ctx": run["first_ctx"],
                }
            )
    by = {a: {r["id"]: r for r in rows if r["arm"] == a} for a in ARMS}
    arms = [a for a in ARMS if by[a]]
    summary = {"model": args.model, "tag": TAG[0].lstrip("-"), "arms": {}, "rows": rows}

    print(
        "| Arm | Cases | Mean rubric score | Correct skill loaded | Score with the skill (cases) | Score without the skill (cases) | Mean input tokens (all turns) |"
    )
    print("|---|---|---|---|---|---|---|")
    for arm in arms:
        part = list(by[arm].values())
        yes = [100 * r["score"] for r in part if r["right_skill"]]
        no = [100 * r["score"] for r in part if not r["right_skill"]]
        n = len(part)
        d = {
            "cases": n,
            "score": mean([100 * r["score"] for r in part]),
            "right_skill": 100 * len(yes) / n,
            "score_with_skill": mean(yes) if yes else None,
            "score_without_skill": mean(no) if no else None,
            "total_in": mean([r["total_in"] for r in part]),
        }
        summary["arms"][arm] = d
        cell = lambda v, k: f"{mean(v):.1f} ({k})" if v else "none (0)"
        print(
            f"| {arm} | {n} | {d['score']:.1f} | {d['right_skill']:.1f} | {cell(yes, len(yes))} | {cell(no, len(no))} | {d['total_in']:,.0f} |"
        )

    if len(arms) > 1:
        base = arms[0]
        print(f"\nDifference of the rubric score to arm {base}, on the same cases:\n")
        print(
            "| Arm | Cases | Difference in points | 95 percent interval | Cases with a higher score | Cases with a lower score |"
        )
        print("|---|---|---|---|---|---|")
        for arm in arms[1:]:
            both = sorted(set(by[arm]) & set(by[base]))
            diffs = [100 * (by[arm][i]["score"] - by[base][i]["score"]) for i in both]
            lo, hi = boot(diffs)
            summary["arms"][arm]["vs_" + base] = {
                "cases": len(both),
                "diff": mean(diffs),
                "lo": lo,
                "hi": hi,
                "higher": sum(d > 0 for d in diffs),
                "lower": sum(d < 0 for d in diffs),
            }
            print(
                f"| {arm} | {len(both)} | {mean(diffs):+.1f} | {lo:+.1f} to {hi:+.1f} | {sum(d > 0 for d in diffs)} | {sum(d < 0 for d in diffs)} |"
            )

    # The effect of the skill on the same question: for each case, the mean score of the
    # answers that had the correct skill, minus the mean score of the answers that did not.
    diffs, yes_all, no_all = [], [], []
    for cid in cases:
        yes = [
            100 * by[a][cid]["score"]
            for a in arms
            if cid in by[a] and by[a][cid]["right_skill"]
        ]
        no = [
            100 * by[a][cid]["score"]
            for a in arms
            if cid in by[a] and not by[a][cid]["right_skill"]
        ]
        yes_all += yes
        no_all += no
        if yes and no:
            diffs.append(mean(yes) - mean(no))
    if diffs:
        lo, hi = boot(diffs)
        summary["skill_effect"] = {
            "answers_with_skill": len(yes_all),
            "score_with_skill": mean(yes_all),
            "answers_without_skill": len(no_all),
            "score_without_skill": mean(no_all),
            "cases_with_both": len(diffs),
            "diff": mean(diffs),
            "lo": lo,
            "hi": hi,
        }
        print(
            f"\nAll arms together: {len(yes_all)} answers with the correct skill have a mean score of {mean(yes_all):.1f}. "
            f"{len(no_all)} answers without it have a mean score of {mean(no_all):.1f}."
        )
        print(
            f"On the {len(diffs)} cases that have the two types of answer, the skill adds {mean(diffs):+.1f} points "
            f"(95 percent interval {lo:+.1f} to {hi:+.1f})."
        )
    core.write_json(
        summary, f"{ROOT}/results/quality-{args.model}{TAG[0]}.json", indent=1
    )
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run", "judge", "report"])
    ap.add_argument("--model", default="haiku")
    ap.add_argument("--judge", default="sonnet")
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--arms", default="")
    ap.add_argument("--tag", default="")
    args = ap.parse_args()
    if args.tag:
        TAG[0] = "-" + args.tag
    if args.arms:
        ARMS[:] = args.arms.split(",")
    return {"run": cmd_run, "judge": cmd_judge, "report": cmd_report}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
