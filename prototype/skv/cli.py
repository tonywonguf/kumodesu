"""Command `skill-vault`: search the vault and show one skill. Also the two hook entry points.

skill-vault search "words"     list the skills that fit
skill-vault show ID            print one skill (with a path guard)
skill-vault hook-prompt        UserPromptSubmit hook: reads the hook JSON on stdin
skill-vault hook-session       SessionStart hook: prints the constant block

Configuration comes from the environment:
SKV_INDEX      index folder
SKV_MODEL      embedding model name (default minilm)
SKV_MODE       threshold (default), parts or judge
SKV_THRESHOLD  confidence threshold of the bubble
SKV_GRAY       lower limit of the gray tier (mode parts only)
SKV_CAL        which calibration weights to use: weights, weights_dev or weights_test
SKV_REGISTERED file with one skill id for each line: skills that the Skill tool can load
SKV_SESSION    file with the text of the session block
SKV_LOG        file for one JSON line for each hook call (no prompt text)
"""

import json
import os
import sys
import time

from skv import core, judge

MAX_DESC = 200


def env(name, default=""):
    return os.environ.get(name, default)


def load_index():
    index = core.Index(
        env("SKV_INDEX", core.WORK + "/index"), env("SKV_MODEL", "minilm")
    )
    cal_file = os.path.join(index.dir, f"calibration-{index.model}.json")
    index.cal = core.read_json(cal_file) if os.path.exists(cal_file) else {}
    return index


def registered():
    path = env("SKV_REGISTERED")
    if not path or not os.path.exists(path):
        return set()
    with open(path) as f:
        return {line.strip() for line in f if line.strip()}


def one_line(text, limit=MAX_DESC):
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 3].rstrip() + "..."


def pointer(rec, reg, why=""):
    how = (
        f'Skill tool, name "{rec["id"]}"' if rec["id"] in reg else f"Read {rec['path']}"
    )
    note = f" ({why})" if why and why != "match" else ""
    return f"- {rec['id']}{note}: {one_line(rec['description'])} Load: {how}"


def find(index, query, threshold):
    cfg = {
        "mode": "hybrid",
        "examples": True,
        "split": True,
        "threshold": threshold,
        "graph": False,
    }
    cands = core.rank(index, query, cfg)
    weights = index.cal[core.cal_key(dict(core.DEFAULT, **cfg))][
        env("SKV_CAL", "weights")
    ]
    return core.select(index, cands, cfg, weights), cands


def cmd_search(args):
    if not args:
        print('usage: skill-vault search "what you need"')
        return 2
    index = load_index()
    query = " ".join(args)
    res, cands = find(index, query, 0.3)
    reg = registered()
    if not res:
        # an explicit search always gets an answer: the best three, marked as weak
        res = [{"id": c["id"], "why": "weak match"} for c in cands[:3]]
    print(f"Skill Vault results for: {one_line(query, 80)}")
    for r in res:
        print(pointer(index.records[index.pos[r["id"]]], reg, r.get("why", "")))
    print("Load a skill only if it fits the task.")
    return 0


def cmd_show(args):
    if len(args) != 1:
        print("usage: skill-vault show ID")
        return 2
    index = load_index()
    sid = args[0]
    if sid not in index.pos:
        near = [
            c["id"]
            for c in core.rank(
                index,
                sid.replace("-", " "),
                {"mode": "bm25", "examples": False, "split": False},
            )[:5]
        ]
        print(f"No skill with the id {sid!r}. Nearest ids: {', '.join(near)}")
        return 1
    rec = index.records[index.pos[sid]]
    real = os.path.realpath(rec["path"])
    roots = [
        os.path.realpath(p) for p in env("SKV_ROOTS", core.WORK + "/corpus").split(":")
    ]
    if not any(real.startswith(r + os.sep) for r in roots):
        print("Refused: the skill file is outside the skill roots.")
        return 1
    with open(real, errors="replace") as f:
        print(f.read())
    related = [e["dst"] for e in index.edges.get(sid, [])][:5]
    if related:
        print(f"\nRelated skills in the vault: {', '.join(related)}")
    return 0


def log(entry):
    path = env("SKV_LOG")
    if path:
        with open(path, "a") as f:
            f.write(json.dumps(entry) + "\n")


def choose_hints(index, prompt):
    """Return (sure ids, gray ids, details for the log) for one prompt. SKV_MODE selects the method.

    threshold  the first method: one confidence from the full prompt
    parts      the best confidence of the prompt and its clauses, with an optional gray tier
    judge      a small model selects from the 8 best candidates plus the core skills.
               SKV_JUDGE_MIN stops the call when no skill has that confidence.
    """
    mode = env("SKV_MODE", "threshold")
    if mode == "threshold":
        res, _ = find(index, prompt, float(env("SKV_THRESHOLD", "0.5")))
        return [r["id"] for r in res], [], {}
    weights = index.cal["hybrid+ex"][env("SKV_CAL", "weights")]
    table = core.confidences(index, prompt, weights)
    t_hi = float(env("SKV_THRESHOLD", "0.6"))
    gray = env("SKV_GRAY")
    sure, weak = core.tiers(table, t_hi, float(gray) if gray else None)
    if mode != "judge":
        return sure, weak, {}
    # SKV_JUDGE_MIN: no judge call when no skill has this confidence. 0.15 removes about 30 percent of the calls.
    if max(table.values(), default=0.0) < float(env("SKV_JUDGE_MIN", "0")):
        return [], [], {"judge_skipped": True}
    order = [i for i, _ in sorted(table.items(), key=lambda kv: -kv[1])[:8]]
    order += [
        r["id"] for r in index.records if r["tier"] == "core" and r["id"] not in order
    ]
    try:
        need, ms = judge.judge(
            prompt,
            [index.records[index.pos[i]] for i in order],
            env("SKV_JUDGE_CWD", core.WORK + "/arms/AN"),
            env("SKV_JUDGE_MODEL", "haiku"),
        )
    except Exception as err:  # noqa: BLE001 - the judge is optional: on a failure the threshold result is used
        return sure, [], {"judge_error": f"{type(err).__name__}: {err}"[:160]}
    return need, [], {"judge_ms": ms, "candidates": order}


def cmd_hook_prompt(_args):
    t0 = time.perf_counter()
    if env("SKV_IN_JUDGE"):
        return 0
    data = json.load(sys.stdin)
    prompt = data.get("prompt", "")
    if len(prompt.split()) < 3 or prompt.lstrip().startswith("/"):
        log({"event": "prompt", "hints": [], "skipped": True})
        return 0
    index = load_index()
    sure, weak, extra = choose_hints(index, prompt)
    ms = round(1000 * (time.perf_counter() - t0))
    log(
        {
            "event": "prompt",
            "hints": [[i, 1.0] for i in sure],
            "gray": weak,
            "ms": ms,
            "session": data.get("session_id", ""),
            **extra,
        }
    )
    if not sure and not weak:
        return 0
    reg = registered()
    lines = []
    if sure:
        lines.append(
            "Skill Vault found skills for this prompt. Load each skill that fits BEFORE you start the work."
        )
        lines += [pointer(index.records[index.pos[i]], reg) for i in sure]
    if weak:
        gists = "; ".join(
            f"{i} ({one_line(index.records[index.pos[i]]['description'], 90)})"
            for i in weak
        )
        lines.append(
            f"Possibly related skills, load one only if it clearly fits (skill-vault show ID): {gists}"
        )
    lines.append("If no skill fits, ignore this block.")
    out = {
        "hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": "\n".join(lines),
        }
    }
    print(json.dumps(out))
    return 0


def cmd_hook_session(_args):
    path = env("SKV_SESSION")
    if not path or not os.path.exists(path):
        return 0
    with open(path) as f:
        text = f.read().strip()
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "SessionStart",
                    "additionalContext": text,
                }
            }
        )
    )
    return 0


COMMANDS = {
    "search": cmd_search,
    "show": cmd_show,
    "hook-prompt": cmd_hook_prompt,
    "hook-session": cmd_hook_session,
}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] not in COMMANDS:
        print(__doc__)
        return 2
    is_hook = argv[0].startswith("hook-")
    try:
        return COMMANDS[argv[0]](argv[1:])
    except Exception as err:  # noqa: BLE001 - fail open: a hook error must never block a prompt
        if is_hook:
            log({"event": "error", "error": f"{type(err).__name__}: {err}"})
            return 0
        print(f"skill-vault error: {type(err).__name__}: {err}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
