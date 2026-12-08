#!/usr/bin/env python3
"""Copy the local skills to corpus/ and write data/corpus.json.

Read only for the live folders. The copy is the test corpus. No outside skill is copied.
"""

import hashlib
import json
import os
import re
import shutil

HOME = os.path.expanduser("~")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.environ.get("SKV_WORK", HOME + "/.local/share/skill-research/work")
CORPUS = os.path.join(WORK, "corpus")
BUILTIN = {
    "design",
    "design-sync",
    "dataviz",
    "update-config",
    "verify",
    "debug",
    "code-review",
    "simplify",
    "batch",
    "fewer-permission-prompts",
    "doctor",
    "loop",
    "schedule",
    "claude-api",
    "run",
    "run-skill-generator",
    "plugin-authoring",
    "init",
    "security-review",
    "keybindings-help",
    "artifact-design",
    "artifact-diagramming",
    "artifact-capabilities",
}
MAX_FILE = 512 * 1024
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "target"}


def read_json(path):
    with open(path) as fh:
        return json.load(fh)


def split_frontmatter(text):
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", text, re.DOTALL)
    if not m:
        return None, text
    return m.group(1), m.group(2)


def parse_head(head):
    import yaml

    try:
        d = yaml.safe_load(head)
    except yaml.YAMLError:
        d = None  # some frontmatter is not valid YAML: use the line parser that follows
    if isinstance(d, dict):
        return {str(k): ("" if v is None else str(v)) for k, v in d.items()}
    d, cur = {}, None
    for line in head.split("\n"):
        mm = re.match(r"^([A-Za-z_-]+):\s*(.*)$", line)
        if mm and not line.startswith(" "):
            cur = mm.group(1)
            d[cur] = mm.group(2).strip()
        elif cur and line.strip():
            d[cur] = (d[cur] + " " + line.strip()).strip()
    return {
        k: v.strip().lstrip(">|").strip().strip('"').strip("'") for k, v in d.items()
    }


def sources():
    out = []  # (source, plugin, skill_dir)
    for d in sorted(os.listdir(HOME + "/.claude/skills")):
        p = os.path.join(HOME, ".claude/skills", d)
        if d == "synced":
            for acct in sorted(os.listdir(p)):
                if not os.path.isdir(os.path.join(p, acct)):
                    continue
                for s in sorted(os.listdir(os.path.join(p, acct))):
                    if os.path.isfile(os.path.join(p, acct, s, "SKILL.md")):
                        out.append(
                            ("synced", "anthropic-skills", os.path.join(p, acct, s))
                        )
        elif os.path.isfile(os.path.join(p, "SKILL.md")):
            out.append(("personal", "", p))
    inst = read_json(HOME + "/.claude/plugins/installed_plugins.json")["plugins"]
    enabled = read_json(HOME + "/.claude/settings.json").get("enabledPlugins", {})
    for key, val in sorted(inst.items()):
        plugin = key.split("@")[0]
        base = val[0]["installPath"]
        for r, dirs, files in os.walk(base):
            dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
            if "SKILL.md" in files:
                out.append(("plugin" if enabled.get(key) else "plugin-off", plugin, r))
                dirs[:] = []
    ag = HOME + "/.agents/skills"
    for d in sorted(os.listdir(ag)):
        p = os.path.join(ag, d)
        if os.path.isfile(os.path.join(p, "SKILL.md")):
            out.append(("agents", "", p))
    return out


def main():
    if os.path.isdir(CORPUS):
        shutil.rmtree(CORPUS)
    os.makedirs(CORPUS)
    recs, seen_real, seen_id, skipped = [], set(), set(), []
    for source, plugin, sdir in sources():
        real = os.path.realpath(sdir)
        if real in seen_real:
            continue
        seen_real.add(real)
        with open(os.path.join(sdir, "SKILL.md"), errors="replace") as fh:
            text = fh.read()
        head, body = split_frontmatter(text)
        if head is None:
            skipped.append((sdir, "no frontmatter"))
            continue
        fm = parse_head(head)
        name = fm.get("name") or os.path.basename(sdir)
        name = re.sub(r"[^a-z0-9-]+", "-", name.lower()).strip("-")
        sid = name
        if plugin and plugin != "anthropic-skills":
            short = {
                "huggingface-skills": "hf",
                "andrej-karpathy-skills": "karpathy",
            }.get(plugin, plugin)
            if not name.startswith((short, "huggingface", plugin.split("-")[0])):
                sid = f"{short}-{name}"
        if sid in BUILTIN:
            skipped.append((sdir, "same name as a built-in skill"))
            continue
        if sid in seen_id:
            skipped.append((sdir, "duplicate name, first copy kept"))
            continue
        seen_id.add(sid)
        live = source in ("personal", "synced", "plugin")
        live_name = name if not plugin else f"{plugin}:{name}"
        dst = os.path.join(CORPUS, sid)
        nfiles = nbytes = 0
        for r, dirs, files in os.walk(real):
            dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
            for f in files:
                src = os.path.join(r, f)
                if os.path.islink(src) or os.path.getsize(src) > MAX_FILE:
                    continue
                rel = os.path.relpath(src, real)
                os.makedirs(os.path.dirname(os.path.join(dst, rel)), exist_ok=True)
                shutil.copyfile(src, os.path.join(dst, rel))
                nfiles += 1
                nbytes += os.path.getsize(src)
        desc = fm.get("description", "").strip()
        when = fm.get("when_to_use", "").strip()
        # write a normal frontmatter so that the folder name and the name agree
        keep = {
            k: v
            for k, v in fm.items()
            if k not in ("name", "description", "when_to_use")
        }
        import yaml

        newhead = yaml.safe_dump(
            {
                "name": sid,
                "description": desc,
                **({"when_to_use": when} if when else {}),
            },
            sort_keys=False,
            allow_unicode=True,
            width=10**6,
        ).strip()
        with open(os.path.join(dst, "SKILL.md"), "w") as fh:
            fh.write(f"---\n{newhead}\n---\n{body}")
        recs.append(
            {
                "id": sid,
                "name": name,
                "live_name": live_name,
                "source": source,
                "plugin": plugin,
                "live_listed": live,
                "description": desc,
                "when_to_use": when,
                "body_chars": len(body),
                "files": nfiles,
                "bytes": nbytes,
                "orig_path": sdir.replace(HOME, "~"),
                "sha256": hashlib.sha256(text.encode()).hexdigest(),
                "extra_frontmatter": sorted(keep.keys()),
            }
        )
    os.makedirs(os.path.join(ROOT, "data"), exist_ok=True)
    with open(os.path.join(ROOT, "data", "corpus.json"), "w") as fh:
        json.dump(recs, fh, indent=1)
    from collections import Counter

    print("skills:", len(recs), dict(Counter(r["source"] for r in recs)))
    print(
        "live listed:",
        sum(r["live_listed"] for r in recs),
        " bytes:",
        sum(r["bytes"] for r in recs),
    )
    print(
        "list chars (name + description):",
        sum(
            len(r["id"]) + len(r["description"]) + len(r["when_to_use"]) + 4
            for r in recs
        ),
    )
    for s in skipped:
        print("skipped:", s[0].replace(HOME, "~"), "-", s[1])


if __name__ == "__main__":
    main()
