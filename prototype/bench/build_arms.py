#!/usr/bin/env python3
"""Build the test arms: one scratch project folder for each arm, in the work folder.

AN no skills      nothing registered, no hook (control for the token count)
A0 full list      all skills registered with descriptions, no hook (the method at this time)
A1 routers only   core skills and router skills registered, no hook
A2 vault only     no skill registered, session block and prompt hook
A3 combined       core skills and routers registered, session block and prompt hook
A3w combined, wide bubble: same as A3 with a confidence threshold of 0.3
A4 thin list      all skills registered, names only, session block and prompt hook
B2 lean, two tiers  no skill registered, short session block, clause confidence, weak hints as names
B3 lean, judge      no skill registered, short session block, a small model selects the hints

The registered skills are symbolic links to the corpus copy. No live folder changes.
"""

import json
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from skv import core

PY = os.path.expanduser("~/.local/share/uv/tools/cisco-ai-skill-scanner/bin/python")
ARMS = core.WORK + "/arms"
BIN = core.WORK + "/bin"
BIG_BUDGET = "200000"  # no description is removed
THIN_BUDGET = "200"  # all descriptions of registered skills are removed, the names stay


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


def one_line(text, limit):
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 3].rstrip() + "..."


def router_skill(domain, topics, recs, core_ids):
    lines = [
        "---",
        f"name: vault-{domain}",
        f"description: Router for {topics}. Read this skill first for a task about these topics. It lists {len(recs)} skills and where to load each one.",
        "---",
        f"# Skills for {domain}",
        "",
        "Select the skill that fits the task. Then load it before you start the work.",
        "A skill with a file path is not in the skill list: read its file with the Read tool and obey it.",
        "",
    ]
    for r in recs:
        how = (
            "in the skill list, use the Skill tool"
            if r["id"] in core_ids
            else f"File: {r['path']}"
        )
        lines.append(f"- {r['id']}: {one_line(r['description'], 220)} ({how})")
    return "\n".join(lines) + "\n"


def session_block(kind, recs, dom, core_ids):
    n = len(recs)
    counts = {}
    for r in recs:
        counts[r["domain"]] = counts.get(r["domain"], 0) + 1
    search = 'To find a skill during a task: skill-vault search "what you need". To load a result: read its SKILL.md file with the Read tool, or use the Skill tool when the result says so.'
    if kind == "vault":
        lines = [
            f"Skill Vault: {n} skills are in a vault and are not in the skill list. Domains in the vault:"
        ]
        lines += [
            f"- {d} ({counts[d]} skills): {dom['topics'][d]}" for d in sorted(counts)
        ]
        lines.append(
            "Before a task in one of these domains, find the skill that fits. " + search
        )
    elif kind == "combined":
        lines = [
            f"Skill Vault: {n} skills exist, but only the core skills and one router skill for each domain (names start with vault-) are in the skill list.",
            "Before a task in a domain, load its router or search. " + search,
        ]
    elif kind == "lean":
        lines = [
            f"Skill Vault: {n} skills are installed, but they are not in the skill list. A hook shows the skills that fit each prompt.",
            search,
        ]
    elif kind == "nohint":
        lines = []
    else:  # thin
        lines = ["The skill list shows names only. Descriptions of the core skills:"]
        lines += [
            f"- {r['id']}: {one_line(r['description'], 160)}"
            for r in recs
            if r["id"] in core_ids
        ]
        lines.append("For each other skill, search before you load it. " + search)
    return "\n".join(lines) + "\n"


def build_arm(
    name,
    recs,
    dom,
    registered,
    routers,
    hooks,
    kind,
    threshold="0.5",
    budget=BIG_BUDGET,
    extra_env=None,
):
    arm = f"{ARMS}/{name}"
    if os.path.isdir(arm):
        shutil.rmtree(arm)
    core_ids = set(dom["core"])
    skills_dir = f"{arm}/.claude/skills"
    os.makedirs(skills_dir)
    for sid in registered:
        os.symlink(f"{core.WORK}/corpus/{sid}", f"{skills_dir}/{sid}")
    if routers:
        for d in sorted({r["domain"] for r in recs}):
            part = [r for r in recs if r["domain"] == d]
            write(
                f"{skills_dir}/vault-{d}/SKILL.md",
                router_skill(d, dom["topics"][d], part, core_ids),
            )
    write(f"{arm}/registered.txt", "\n".join(sorted(registered)) + "\n")
    settings = {}
    if hooks:
        write(f"{arm}/session.txt", session_block(kind, recs, dom, core_ids))
        settings["env"] = {
            "SKV_INDEX": core.WORK + "/index",
            "SKV_REGISTERED": f"{arm}/registered.txt",
            "SKV_SESSION": f"{arm}/session.txt",
            "SKV_THRESHOLD": threshold,
            **(extra_env or {}),
        }
        settings["hooks"] = {
            "SessionStart": [
                {
                    "hooks": [
                        {
                            "type": "command",
                            "command": f"{BIN}/skill-vault hook-session",
                            "timeout": 45,
                        }
                    ]
                }
            ],
            "UserPromptSubmit": [
                {
                    "hooks": [
                        {
                            "type": "command",
                            "command": f"{BIN}/skill-vault hook-prompt",
                            "timeout": 45,
                        }
                    ]
                }
            ],
        }
        if kind == "nohint":  # the list is complete: no session block
            del settings["hooks"]["SessionStart"]
    write(f"{arm}/.claude/settings.json", json.dumps(settings, indent=1))
    write(
        f"{arm}/arm.json",
        json.dumps(
            {
                "name": name,
                "budget": budget,
                "hooks": hooks,
                "routers": routers,
                "registered": len(registered),
            },
            indent=1,
        ),
    )
    return arm


def main():
    recs = core.read_json(core.WORK + "/index/skills.json")
    dom = core.read_json(f"{ROOT}/data/domains.json")
    all_ids = [r["id"] for r in recs]
    write(
        f"{BIN}/skill-vault",
        f'#!/bin/sh\nPYTHONPATH="{ROOT}" exec "{PY}" -m skv.cli "$@"\n',
    )
    os.chmod(f"{BIN}/skill-vault", 0o755)
    only = set(sys.argv[1].split(",")) if len(sys.argv) > 1 else None
    plan = {
        "AN": {"registered": [], "routers": False, "hooks": False, "kind": ""},
        "A0": {"registered": all_ids, "routers": False, "hooks": False, "kind": ""},
        "A1": {"registered": dom["core"], "routers": True, "hooks": False, "kind": ""},
        "A2": {"registered": [], "routers": False, "hooks": True, "kind": "vault"},
        "A3": {
            "registered": dom["core"],
            "routers": True,
            "hooks": True,
            "kind": "combined",
        },
        "A3w": {
            "registered": dom["core"],
            "routers": True,
            "hooks": True,
            "kind": "combined",
            "threshold": "0.3",
        },
        "A4": {
            "registered": all_ids,
            "routers": False,
            "hooks": True,
            "kind": "thin",
            "budget": THIN_BUDGET,
        },
        # second round: lean session block, clause confidence
        "B2": {
            "registered": [],
            "routers": False,
            "hooks": True,
            "kind": "lean",
            "threshold": "0.6",
            "extra_env": {"SKV_MODE": "parts", "SKV_GRAY": "0.15"},
        },
        "B3": {
            "registered": [],
            "routers": False,
            "hooks": True,
            "kind": "lean",
            "threshold": "0.6",
            "extra_env": {"SKV_MODE": "judge"},
        },
    }
    # migration steps: the judge hook on top of the full list, and on top of the names-only list
    plan["A0j"] = {
        "registered": all_ids,
        "routers": False,
        "hooks": True,
        "kind": "nohint",
        "threshold": "0.6",
        "extra_env": {"SKV_MODE": "judge"},
    }
    plan["A4j"] = {
        "registered": all_ids,
        "routers": False,
        "hooks": True,
        "kind": "nohint",
        "threshold": "0.6",
        "budget": THIN_BUDGET,
        "extra_env": {"SKV_MODE": "judge"},
    }
    for name, spec in plan.items():
        if only is None or name in only:
            build_arm(name, recs, dom, **spec)
    for name in sorted(os.listdir(ARMS)):
        s = f"{ARMS}/{name}/session.txt"
        size = os.path.getsize(s) if os.path.exists(s) else 0
        print(
            name,
            "registered",
            len(os.listdir(f"{ARMS}/{name}/.claude/skills")),
            "session block chars",
            size,
        )


if __name__ == "__main__":
    main()
