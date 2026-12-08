#!/usr/bin/env python3
"""Full tests: start headless Claude Code in each arm folder for each prompt, then parse the output.

Each session loads the project configuration of the arm only. The live skills, plugins, hooks and MCP
servers of the user do not load. Tools: Read, Glob, Grep, Skill and the command skill-vault.

Usage:
  run_e2e.py run --arms A0,A3 --model haiku [--jobs 3] [--limit N] [--types direct,real] [--turns 5]
                 [--tag b2] [--user-md]
  run_e2e.py parse --model haiku [--tag b2]   write results/e2e-MODEL[-TAG].jsonl from the raw outputs

A run that is already on disk is not started again. A usage limit stops the batch.

The tag names one batch. Compare the tokens of two arms only in one batch, because the base
context of Claude Code changes with its version and with the files that it loads. By default a
session does not load the CLAUDE.md files of the user (CLAUDE_CODE_DISABLE_CLAUDE_MDS=1), so the
personal instructions of the user do not change the result. --user-md loads them, as in the
runs before 2026-11-23.
"""

import argparse
import concurrent.futures
import json
import os
import re
import subprocess
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from skv import core

CLAUDE = "/opt/claude-code/bin/claude"
RAW = core.WORK + "/raw"
STOP = threading.Event()
TOOLS = ["Read", "Glob", "Grep", "Skill", "Bash(skill-vault:*)"]


def read_jsonl(path):
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


def limit_hit(stdout, stderr):
    """True when the session stopped because of a usage limit. Only the result record counts,
    because the answer text of a normal run can contain the words "usage limit"."""
    for line in stdout.splitlines():
        if '"type":"result"' not in line:
            continue
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("is_error") and (
            d.get("api_error_status") == 429
            or re.search(r"hit your .{0,12}limit|usage limit", str(d.get("result", "")))
        ):
            return True
    return '"type":"result"' not in stdout and bool(
        re.search(r"hit your .{0,12}limit|rate_limit_error", stdout + stderr)
    )


def run_one(arm, prompt, model, turns, tag="", user_md=False):
    out_dir = f"{RAW}/{model}{tag}/{arm}"  # the tag starts with "-" or is empty
    os.makedirs(out_dir, exist_ok=True)
    out = f"{out_dir}/{prompt['id']}.jsonl"
    hook_log = f"{out_dir}/{prompt['id']}.hook.jsonl"
    if os.path.exists(out) or STOP.is_set():
        return "skip"
    meta = core.read_json(f"{core.WORK}/arms/{arm}/arm.json")
    env = {
        "HOME": os.environ["HOME"],
        "PATH": f"{core.WORK}/bin:{os.environ['PATH']}",
        "USER": os.environ.get("USER", ""),
        "LANG": "en_US.UTF-8",
        "TERM": "dumb",
        "XDG_RUNTIME_DIR": os.environ.get("XDG_RUNTIME_DIR", ""),
        "SLASH_COMMAND_TOOL_CHAR_BUDGET": meta["budget"],
        # cross-fitting: a prompt of the dev half uses the calibration of the test half
        "SKV_CAL": {"dev": "weights_test", "test": "weights_dev"}.get(
            prompt.get("split"), "weights"
        ),
        "SKV_LOG": hook_log,
    }
    if not user_md:
        env["CLAUDE_CODE_DISABLE_CLAUDE_MDS"] = "1"
    cmd = [
        CLAUDE,
        "-p",
        "--model",
        model,
        "--setting-sources",
        "project",
        "--strict-mcp-config",
    ]
    cmd += [
        "--output-format",
        "stream-json",
        "--verbose",
        "--max-turns",
        str(turns),
        "--no-session-persistence",
    ]
    cmd += ["--allowedTools", *TOOLS]
    if os.path.exists(hook_log):
        os.remove(hook_log)
    t0 = time.time()
    try:
        p = subprocess.run(
            cmd,
            input=prompt["prompt"],
            capture_output=True,
            text=True,
            timeout=300,
            cwd=f"{core.WORK}/arms/{arm}",
            env=env,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return "timeout"
    text = p.stdout
    if limit_hit(text, p.stderr):
        STOP.set()
        return "limit"
    if '"type":"result"' not in text:
        return f"no result (exit {p.returncode}): {(p.stderr or text)[-200:]}"
    with open(out + ".tmp", "w") as f:
        f.write(text)
        f.write(
            json.dumps({"type": "harness", "wall_s": round(time.time() - t0, 2)}) + "\n"
        )
    os.replace(out + ".tmp", out)
    return "ok"


def suffix(args):
    """The batch tag as a part of a folder name or a file name."""
    return f"-{args.tag}" if args.tag else ""


def cmd_run(args):
    prompts = read_jsonl(args.prompts)
    if args.types:
        prompts = [p for p in prompts if p["type"] in args.types.split(",")]
    if args.ids:
        prompts = [p for p in prompts if p["id"] in args.ids.split(",")]
    if args.reverse:
        prompts = prompts[::-1]
    if args.limit:
        prompts = prompts[: args.limit]
    jobs = [(a, p) for p in prompts for a in args.arms.split(",")]
    counts = {}
    with concurrent.futures.ThreadPoolExecutor(args.jobs) as ex:
        futs = {
            ex.submit(run_one, a, p, args.model, args.turns, suffix(args), args.user_md): (
                a,
                p["id"],
            )
            for a, p in jobs
        }
        for n, fut in enumerate(concurrent.futures.as_completed(futs), 1):
            r = fut.result()
            key = r if r in ("ok", "skip", "limit", "timeout") else "error"
            counts[key] = counts.get(key, 0) + 1
            if key == "error":
                print(futs[fut], r, flush=True)
            if n % 25 == 0:
                print(f"{n}/{len(jobs)} {counts}", flush=True)
    print("done", counts, "STOPPED BY USAGE LIMIT" if STOP.is_set() else "")
    return 3 if STOP.is_set() else 0


def parse_run(path, ids):
    """Read one raw output. Return the loads, the tokens and the times."""
    loaded, routers, searches, tool_err = [], [], 0, {}
    pending, first_ctx, res, wall, answer, init_skills = {}, None, {}, None, "", None
    for d in read_jsonl(path):
        t = d.get("type")
        if t == "system" and d.get("subtype") == "init":
            init_skills = len(d.get("skills", []))
        elif t == "assistant":
            u = d["message"].get("usage", {})
            if first_ctx is None and u:
                first_ctx = (
                    u.get("input_tokens", 0)
                    + u.get("cache_creation_input_tokens", 0)
                    + u.get("cache_read_input_tokens", 0)
                )
            for c in d["message"].get("content", []):
                if c.get("type") == "tool_use":
                    pending[c["id"]] = c
                elif c.get("type") == "text":
                    answer = c["text"]
        elif t == "user":
            content = d["message"].get("content", [])
            for c in content if isinstance(content, list) else []:
                if c.get("type") == "tool_result":
                    tool_err[c.get("tool_use_id")] = bool(c.get("is_error"))
        elif t == "result":
            res = d
        elif t == "harness":
            wall = d["wall_s"]
    for tid, c in pending.items():
        if tool_err.get(tid, False):
            continue
        name, inp = c["name"], c.get("input", {})
        sid = None
        if name == "Skill":
            sk = str(inp.get("skill", ""))
            if sk.startswith("vault-"):
                routers.append(sk)
            sid = sk if sk in ids else None
        elif name == "Read":
            m = re.search(r"/corpus/([^/]+)/SKILL\.md$", str(inp.get("file_path", "")))
            sid = m.group(1) if m and m.group(1) in ids else None
        elif name == "Bash":
            cmd = str(inp.get("command", ""))
            if "skill-vault search" in cmd:
                searches += 1
            m = re.search(r"skill-vault show ([\w-]+)", cmd)
            sid = m.group(1) if m and m.group(1) in ids else None
        if sid and sid not in loaded:
            loaded.append(sid)
    u = res.get("usage", {})
    return {
        "loaded": loaded,
        "routers": routers,
        "searches": searches,
        "first_ctx": first_ctx,
        "init_skills": init_skills,
        "turns": res.get("num_turns"),
        "total_in": u.get("input_tokens", 0)
        + u.get("cache_creation_input_tokens", 0)
        + u.get("cache_read_input_tokens", 0),
        "out_tokens": u.get("output_tokens", 0),
        "cost": res.get("total_cost_usd"),
        "api_ms": res.get("duration_api_ms"),
        "wall_s": wall,
        "subtype": res.get("subtype"),
        "answer_chars": len(answer),
    }


def cmd_parse(args):
    ids = set(core.Index(core.WORK + "/index").ids)
    rows = []
    base = f"{RAW}/{args.model}{suffix(args)}"
    for arm in sorted(os.listdir(base)):
        for name in sorted(os.listdir(f"{base}/{arm}")):
            if not name.endswith(".jsonl") or name.endswith(".hook.jsonl"):
                continue
            pid = name[: -len(".jsonl")]
            row = {"arm": arm, "id": pid, **parse_run(f"{base}/{arm}/{name}", ids)}
            hook = f"{base}/{arm}/{pid}.hook.jsonl"
            row["hints"], row["gray"], row["hint_chars"], row["hook_ms"] = [], [], 0, None
            if os.path.exists(hook):
                for h in read_jsonl(hook):
                    if h.get("event") == "prompt":
                        row["hints"] = [x[0] for x in h.get("hints", [])]
                        row["gray"] = h.get("gray", [])
                        row["hint_chars"] = h.get("chars", 0)
                        row["hook_ms"] = h.get("ms")
                    elif h.get("event") == "error":
                        row["hook_error"] = h.get("error")
            rows.append(row)
    out = f"{ROOT}/results/e2e-{args.model}{suffix(args)}.jsonl"
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w") as f:
        f.writelines(json.dumps(r) + "\n" for r in rows)
    print(len(rows), "runs ->", out)
    return 0


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--arms", default="A0,A1,A2,A3,A4")
    r.add_argument("--model", default="haiku")
    r.add_argument("--prompts", default=f"{core.WORK}/private/prompts.jsonl")
    r.add_argument("--jobs", type=int, default=3)
    r.add_argument("--limit", type=int, default=0)
    r.add_argument("--types", default="")
    r.add_argument("--ids", default="")
    r.add_argument("--turns", type=int, default=3)
    r.add_argument("--reverse", action="store_true", help="start from the last prompt")
    r.add_argument("--tag", default="", help="the name of the batch, added to the folder name")
    r.add_argument("--user-md", action="store_true", help="load the CLAUDE.md files of the user")
    p = sub.add_parser("parse")
    p.add_argument("--model", default="haiku")
    p.add_argument("--tag", default="")
    args = ap.parse_args()
    return cmd_run(args) if args.cmd == "run" else cmd_parse(args)


if __name__ == "__main__":
    sys.exit(main())
