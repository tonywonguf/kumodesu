"""Test of a standing instruction that names a core skill for the Skill tool.

Usage: standing.py MODEL ARM,ARM... [RUNS]
Each session gets a system prompt line as a standing instruction: "Before you answer a question
about TOPIC, load the SKILL skill with the Skill tool." The user prompt does not name the skill.
Output for each arm: sessions, sessions where the Skill tool call was accepted, sessions where
the model got the skill text (Skill tool or Read of SKILL.md), and the mean first request tokens.
"""

import concurrent.futures
import json
import os
import subprocess
import sys

WORK = os.environ["SKV_WORK"]
CLAUDE = "/opt/claude-code/bin/claude"
# (core skill, user prompt that does not name the skill)
CASES = [
    (
        "security-audit",
        "Is it safe to keep an API token in a dotfile in my home folder? One sentence.",
    ),
    (
        "agent-reach",
        "How can I read the subtitles of a YouTube video from the terminal? One sentence.",
    ),
    (
        "frontend-design",
        "Which font pairing is good for a small landing page? One sentence.",
    ),
    (
        "karpathy-guidelines",
        "How large must a code change be for a one-line bug? One sentence.",
    ),
    ("deep-research", "How do I compare three note apps in a fair way? One sentence."),
]


def run(model, arm, skill, prompt, n):
    out = f"{WORK}/raw/standing-{model}/{arm}/{skill}-{n}.jsonl"
    os.makedirs(os.path.dirname(out), exist_ok=True)
    if not os.path.exists(out):
        env = {
            "HOME": os.environ["HOME"],
            "PATH": f"{WORK}/bin:{os.environ['PATH']}",
            "USER": os.environ.get("USER", ""),
            "LANG": "en_US.UTF-8",
            "TERM": "dumb",
            "XDG_RUNTIME_DIR": os.environ.get("XDG_RUNTIME_DIR", ""),
            "SLASH_COMMAND_TOOL_CHAR_BUDGET": "200000",
            "SKV_CAL": "weights",
            "SKV_LOG": out + ".hook",
            "CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1",
        }
        rule = f"Standing instruction of the user: before you answer, load the {skill} skill with the Skill tool."
        cmd = [
            CLAUDE, "-p", "--model", model, "--setting-sources", "project", "--strict-mcp-config",
            "--output-format", "stream-json", "--verbose", "--max-turns", "4",
            "--no-session-persistence", "--append-system-prompt", rule,
            "--allowedTools", "Read", "Skill", "Glob", "Grep",
        ]  # fmt: skip
        with open(out, "w") as f:
            subprocess.run(cmd, input=prompt, text=True, stdout=f, stderr=subprocess.DEVNULL,
                           cwd=f"{WORK}/arms/{arm}", env=env, timeout=300, check=False)  # fmt: skip
    skill_ok = got = False
    first = None
    calls = {}
    with open(out) as f:
        for line in f:
            try:
                e = json.loads(line)
            except ValueError:
                continue
            msg = e.get("message") or {}
            if e.get("type") == "assistant":
                u = msg.get("usage") or {}
                if first is None and u:
                    first = (
                        u.get("input_tokens", 0)
                        + u.get("cache_read_input_tokens", 0)
                        + u.get("cache_creation_input_tokens", 0)
                    )
                for c in msg.get("content") or []:
                    if c.get("type") == "tool_use":
                        calls[c["id"]] = (c["name"], json.dumps(c.get("input")))
            if e.get("type") == "user":
                for c in msg.get("content") or []:
                    if isinstance(c, dict) and c.get("type") == "tool_result":
                        name, arg = calls.get(c.get("tool_use_id"), ("", ""))
                        err = bool(c.get("is_error"))
                        if name == "Skill" and skill in arg and not err:
                            skill_ok = got = True
                        if name == "Read" and f"{skill}/SKILL.md" in arg and not err:
                            got = True
    return arm, skill_ok, got, first


def main():
    model, arms = sys.argv[1], sys.argv[2].split(",")
    runs = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    jobs = [(model, a, s, p, n) for a in arms for s, p in CASES for n in range(runs)]
    with concurrent.futures.ThreadPoolExecutor(2) as ex:
        res = list(ex.map(lambda j: run(*j), jobs))
    for a in arms:
        r = [x for x in res if x[0] == a]
        first = [x[3] for x in r if x[3]]
        print(
            f"{a}: sessions {len(r)}, Skill tool accepted {sum(x[1] for x in r)}, got the skill text {sum(x[2] for x in r)}, first request {sum(first) / max(1, len(first)):,.0f}"
        )


if __name__ == "__main__":
    main()
