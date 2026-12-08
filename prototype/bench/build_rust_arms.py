#!/usr/bin/env python3
"""Make the arm folders for the end-to-end test of the Rust hook (skv-rs).

Usage: build_rust_arms.py WORK SKV_RS_BINARY SQLITE [EXTRA_ARMS.json] [--no-copy] [--only=ARMS]

R1  no native skills; hook = skv-rs warm daemon, best clause, sure 0.6, gray 0.15
R2  no native skills; hook = skv-rs BM25 only (no model, no daemon), confidence 0.3
R3  the 11 core skills of arm A3 (no router skills) are native; hook as in R1
R4  as R1, sure 0.4, possible 0.1 (more recall)
R5  as R1, sure 0.3, possible 0.1 (most recall)
R6  as R4, with the open text for the possible tier ("load each one that could help")
R7  the arm that scripts/install.sh installs by default: the hint policy of R6, and the core
    skills are native with the name only (skillOverrides name-only) (docs/13-eval-fixes.md)
R7L as R7, with the lead rule, 3 sure skills at most, a hint budget of 1,200 characters, and the
    strict text for a weak possible skill with no sure skill
R7S as R7L, with the strict text for a possible skill beside a sure skill (the mixed text)

EXTRA_ARMS.json adds test arms: {"NAME": {"SKV_THRESHOLD": "0.4", ...}}. Each one is as R1
with the given settings. The key "_core": true puts the core skills in the native list, as in R3.
"_core": "names" does the same and gives each core skill the value name-only in skillOverrides.

The script copies the binary to WORK/bin/skv-rs and the index to WORK/e2e.sqlite. With
--no-copy it writes only the arm folders. With --only=NAME,NAME it writes only the folders of
those arms. Use the two options together to add an arm while a batch uses the binary, the index
and the other arm folders.
The arm folders are research copies. They do not change the live setup.
If SKV_SOCK is set, the arms use that daemon socket.
"""

import json
import os
import shutil
import sqlite3
import sys

SESSION = (
    "Skill Vault: {count} skills are installed, but {where}. A hook shows the skills that fit "
    "each prompt. To load a skill: read its SKILL.md file with the Read tool, or use the "
    "Skill tool when the hook says so."
)

ARMS = {
    "R1": ({"SKV_MODE": "parts", "SKV_THRESHOLD": "0.6", "SKV_GRAY": "0.15"}, False),
    "R2": ({"SKV_MODE": "bm25", "SKV_THRESHOLD": "0.3"}, False),
    "R3": ({"SKV_MODE": "parts", "SKV_THRESHOLD": "0.6", "SKV_GRAY": "0.15"}, True),
    "R4": ({"SKV_MODE": "parts", "SKV_THRESHOLD": "0.4", "SKV_GRAY": "0.1"}, False),
    "R5": ({"SKV_MODE": "parts", "SKV_THRESHOLD": "0.3", "SKV_GRAY": "0.1"}, False),
    "R6": (
        {
            "SKV_MODE": "parts",
            "SKV_THRESHOLD": "0.4",
            "SKV_GRAY": "0.1",
            "SKV_GRAY_TEXT": "open",
        },
        False,
    ),
    "R7": (
        {
            "SKV_MODE": "parts",
            "SKV_THRESHOLD": "0.4",
            "SKV_GRAY": "0.1",
            "SKV_GRAY_TEXT": "open",
        },
        "names",
    ),
    "R7L": (
        {
            "SKV_MODE": "parts",
            "SKV_THRESHOLD": "0.4",
            "SKV_GRAY": "0.1",
            "SKV_GRAY_TEXT": "open",
            "SKV_GRAY_ALONE_TEXT": "mixed",
            "SKV_SURE_MAX": "3",
            "SKV_GRAY_LEAD": "1",
            "SKV_HINT_BUDGET": "1200",
        },
        "names",
    ),
    "R7S": (
        {
            "SKV_MODE": "parts",
            "SKV_THRESHOLD": "0.4",
            "SKV_GRAY": "0.1",
            "SKV_GRAY_TEXT": "mixed",
            "SKV_SURE_MAX": "3",
            "SKV_GRAY_LEAD": "1",
            "SKV_HINT_BUDGET": "1200",
        },
        "names",
    ),
}


def copy_program_and_index(work, binary, sqlite, db):
    os.makedirs(f"{work}/bin", exist_ok=True)
    # Copy to a new file and move it into position. A direct copy fails while a daemon operates
    # the old program ("Text file busy").
    shutil.copy2(binary, f"{work}/bin/skv-rs.new")
    os.replace(f"{work}/bin/skv-rs.new", f"{work}/bin/skv-rs")
    # Copy with the SQLite backup API, and remove the old journal files first. A plain file copy
    # over a WAL database that keeps its old -wal and -shm files corrupts the new database.
    for ext in ("", "-wal", "-shm"):
        if os.path.exists(db + ext):
            os.remove(db + ext)
    with sqlite3.connect(sqlite) as src, sqlite3.connect(db) as dst:
        src.backup(dst)
    with sqlite3.connect(db) as c:
        ok = c.execute("PRAGMA integrity_check").fetchone()[0]
    if ok != "ok":
        sys.exit(f"the copy of the index is not valid: {ok}")


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    only = [a[7:].split(",") for a in sys.argv[1:] if a.startswith("--only=")]
    work, binary, sqlite = args[:3]
    arms = dict(ARMS)
    if len(args) > 3:
        with open(args[3], encoding="utf-8") as f:
            for name, env in json.load(f).items():
                # true: the core skills are native. "names": they are native with the value
                # name-only in skillOverrides (the list shows the name with no description).
                native = env.pop("_core", False)
                arms[name] = ({"SKV_MODE": "parts", **env}, native)
    if only:
        arms = {name: arms[name] for name in only[0]}
    db = f"{work}/e2e.sqlite"
    if "--no-copy" not in sys.argv:
        copy_program_and_index(work, binary, sqlite, db)
    count = sqlite3.connect(db).execute("SELECT count(*) FROM skills").fetchone()[0]
    with open(f"{work}/arms/A3/registered.txt", encoding="utf-8") as f:
        core = [line.strip() for line in f if line.strip()]
    for name, (env, native) in arms.items():
        d = f"{work}/arms/{name}"
        if os.path.exists(d):
            shutil.rmtree(d)
        os.makedirs(f"{d}/.claude/skills")
        reg = core if native else []
        for s in reg:
            os.symlink(f"{work}/corpus/{s}", f"{d}/.claude/skills/{s}")
        with open(f"{d}/registered.txt", "w", encoding="utf-8") as f:
            f.writelines(s + "\n" for s in reg)
        where = (
            "only the core skills are in the skill list"
            if native
            else "they are not in the skill list"
        )
        with open(f"{d}/session.txt", "w", encoding="utf-8") as f:
            f.write(SESSION.format(count=f"{count:,}", where=where) + "\n")
        hook = lambda cmd: [
            {
                "hooks": [
                    {
                        "type": "command",
                        "command": f"{work}/bin/skv-rs {cmd}",
                        "timeout": 10,
                    }
                ]
            }
        ]
        settings = {
            "env": {
                "SKV_DB": db,
                "SKV_REGISTERED": f"{d}/registered.txt",
                "SKV_SESSION": f"{d}/session.txt",
                "SKV_THREADS": "4",
                **env,
                # a test daemon uses its own socket, not the socket of the live daemon
                **(
                    {"SKV_SOCK": os.environ["SKV_SOCK"]}
                    if "SKV_SOCK" in os.environ
                    else {}
                ),
            },
            "hooks": {
                "SessionStart": hook("hook-session"),
                "UserPromptSubmit": hook("hook-prompt"),
            },
        }
        if native == "names":
            settings["skillOverrides"] = {s: "name-only" for s in reg}
        with open(f"{d}/.claude/settings.json", "w", encoding="utf-8") as f:
            json.dump(settings, f, indent=1)
        meta = {
            "name": name,
            "budget": "200000",
            "hooks": True,
            "routers": False,
            "registered": len(reg),
        }
        with open(f"{d}/arm.json", "w", encoding="utf-8") as f:
            json.dump(meta, f, indent=1)
        print(name, "native", len(reg), env)


if __name__ == "__main__":
    main()
