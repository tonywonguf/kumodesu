"""A small model judges the search candidates before they become hints.

The judge call is outside the main session. It adds no tokens to the main context.
The call starts a separate headless Claude Code process in an empty project folder, with the
project configuration only. Thus the hooks of the user do not start again inside the judge.
"""

import json
import os
import re
import subprocess

CLAUDE = os.environ.get("SKV_CLAUDE", "/opt/claude-code/bin/claude")
SYSTEM = (
    "You decide which skills an AI coding assistant must load for a user message. A skill is an instruction pack for one kind of work. "
    "Select a skill only when the message asks for the kind of work that the skill is for. A shared word or topic is not enough. "
    "Questions about a concept, chat, and follow-up messages such as 'yes go ahead' need no skill. Most messages need no skill or one skill. "
    'Reply with one line of JSON only: {"need": ["skill-id"]} or {"need": []}.'
)


def gist(rec, limit=300):
    text = " ".join((rec["description"] + " " + rec.get("when_to_use", "")).split())
    return text if len(text) <= limit else text[: limit - 3] + "..."


def build_prompt(prompt, recs):
    lines = [f"- {r['id']}: {gist(r)}" for r in recs]
    return (
        "USER MESSAGE:\n<<<\n"
        + prompt[:4000]
        + "\n>>>\n\nCANDIDATE SKILLS:\n"
        + "\n".join(lines)
        + "\n\nWhich candidate skills does the message need?"
    )


def judge(prompt, recs, cwd, model="haiku", timeout=25):
    """Return (list of needed skill ids, milliseconds). Raise on a failure: the caller has a fallback."""
    env = {
        k: os.environ.get(k, "") for k in ("HOME", "PATH", "USER", "XDG_RUNTIME_DIR")
    }
    # CLAUDE_CODE_DISABLE_CLAUDE_MDS keeps the instruction files of the user out of the call:
    # measured 7,776 tokens for each call before, 2,752 after, with equal recall.
    env |= {
        "LANG": "en_US.UTF-8",
        "TERM": "dumb",
        "SKV_IN_JUDGE": "1",
        "CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1",
    }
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
        input=build_prompt(prompt, recs),
        capture_output=True,
        text=True,
        timeout=timeout,
        cwd=cwd,
        env=env,
        check=False,
    )
    d = json.loads(r.stdout)
    if d.get("is_error"):
        raise RuntimeError(str(d.get("result", ""))[:120])
    need = json.loads(re.search(r"\{.*\}", d["result"], re.DOTALL).group(0))["need"]
    ids = {r["id"] for r in recs}
    return [x for x in need if x in ids], d.get("duration_ms")
