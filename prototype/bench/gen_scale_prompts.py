#!/usr/bin/env python3
"""Make a large new test set: Sonnet writes user prompts for each of the 162 skills and prompts that need no skill.

Each skill gets 3 prompts: "direct" (a clear request), "paraphrase" (no words from the name or the
description), and "buried" (a long, loose message, as from dictation, where the need is one part).
The label of a prompt is the skill that it was written for. Another skill of Tony can also fit, so
precision on this set is a lower limit. The set is for recall and false hints at scale.

Usage: gen_scale_prompts.py OUT.jsonl [--batch 9] [--none 150] [--jobs 3]
"""

import argparse
import concurrent.futures
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLAUDE = "/opt/claude-code/bin/claude"

SKILL_TASK = """You write test prompts for a skill router. A skill is a set of instructions that an AI coding agent loads for one kind of work.
For each skill in the list, write 3 prompts that a real developer could type to the agent, where this skill is the one that the agent needs:
1. "direct": a clear request for the work of the skill. You can name the tool or the file type.
2. "paraphrase": the same kind of need, but use no word from the skill name and no distinctive word from its description.
3. "buried": a long, loose message (40 to 90 words), as from voice dictation, with filler words and one or two other topics. The need for the skill is only one part of it.
Do not name the skill. Do not write "use the X skill". Vary the subjects. Write in the voice of the user.
Reply with only JSON lines, one object per prompt: {"skill": "<skill id>", "type": "direct|paraphrase|buried", "prompt": "..."}

Skills:
"""

NONE_TASK = """You write test prompts for a skill router. The agent has skills for the topics in this list. Write {n} prompts that a real developer could type to an AI coding agent, where NO skill of the list fits: general programming questions, small code edits, explanations, shell questions, chat, and questions about topics that are near a skill but do not need its instructions.
Mix short and long prompts. Write in the voice of the user. Batch number {k}: make the subjects different from other batches.
Reply with only JSON lines: {{"prompt": "..."}}

Skill topics (do not write prompts that need these):
{names}
"""


def call(text, model="sonnet"):
    cmd = [
        CLAUDE,
        "-p",
        "--model",
        model,
        "--setting-sources",
        "project",
        "--strict-mcp-config",
        "--tools",
        "",
        "--no-session-persistence",
        "--max-turns",
        "1",
    ]
    p = subprocess.run(
        cmd,
        input=text,
        capture_output=True,
        text=True,
        timeout=600,
        cwd=os.environ.get("CLAUDE_JOB_DIR", "/tmp") + "/tmp",
        check=False,
    )
    rows = []
    for line in p.stdout.splitlines():
        m = re.search(r"\{.*\}", line)
        if not m:
            continue
        try:
            rows.append(json.loads(m.group(0)))
        except ValueError:
            continue
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--batch", type=int, default=9)
    ap.add_argument("--none", type=int, default=150)
    ap.add_argument("--jobs", type=int, default=3)
    a = ap.parse_args()
    with open(os.path.join(ROOT, "data", "corpus.json")) as f:
        recs = json.load(f)
    ids = {r["id"] for r in recs}
    tasks = []
    for s in range(0, len(recs), a.batch):
        part = recs[s : s + a.batch]
        text = SKILL_TASK + "\n".join(
            f"- {r['id']}: {' '.join((r['description'] + ' ' + (r.get('when_to_use') or '')).split())[:500]}"
            for r in part
        )
        tasks.append(("skill", text))
    names = ", ".join(sorted(ids))
    for k in range(0, a.none, 30):
        tasks.append(
            (
                "none",
                NONE_TASK.format(n=min(30, a.none - k), k=k // 30 + 1, names=names),
            )
        )
    out = []
    with concurrent.futures.ThreadPoolExecutor(a.jobs) as ex:
        for n, rows in enumerate(ex.map(lambda t: (t[0], call(t[1])), tasks), 1):
            kind, rows = rows
            for r in rows:
                if (
                    kind == "skill"
                    and r.get("skill") in ids
                    and r.get("type") in ("direct", "paraphrase", "buried")
                ):
                    out.append(
                        {
                            "type": "gen-" + r["type"],
                            "prompt": r["prompt"],
                            "gold": [[r["skill"]]],
                            "also_ok": [],
                        }
                    )
                elif kind == "none" and isinstance(r.get("prompt"), str):
                    out.append(
                        {
                            "type": "gen-none",
                            "prompt": r["prompt"],
                            "gold": [],
                            "also_ok": [],
                        }
                    )
            print(n, "of", len(tasks), len(out), flush=True)
    for n, r in enumerate(out):
        r["id"] = f"gen-{n:04d}"
        r["split"] = "gen"
    with open(a.out, "w") as f:
        f.writelines(json.dumps(r) + "\n" for r in out)
    print(len(out), "prompts ->", a.out)


if __name__ == "__main__":
    sys.exit(main())
