#!/usr/bin/env python3
"""Build the search index of the test corpus: records, example prompts, graph edges, vectors.

Usage: build_index.py [--model minilm] [--out DIR]
"""

import argparse
import collections
import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from skv import core

HOME = os.path.expanduser("~")


def load_examples():
    out = {}
    for f in sorted(glob.glob(f"{ROOT}/data/examples/batch_*.json")):
        out.update(core.read_json(f))
    return out


def body_of(sid):
    with open(f"{core.WORK}/corpus/{sid}/SKILL.md", errors="replace") as f:
        text = f.read()
    return re.sub(r"^---.*?\n---\s*\n", "", text, count=1, flags=re.DOTALL)


def mention_edges(recs):
    """A -> B when the body of A names skill B in a distinctive way."""
    edges = collections.defaultdict(list)
    for a in recs:
        body = body_of(a["id"])
        for b in recs:
            if b["id"] == a["id"]:
                continue
            hit = False
            for name in {b["id"], b["name"], b["live_name"]}:
                pat = r"(?<![\w/-])" + re.escape(name) + r"(?![\w-])"
                if "-" in name or ":" in name:
                    if len(name) >= 8 and re.search(pat, body):
                        hit = True
                else:
                    near = rf"(skills?\W{{1,25}}`?{re.escape(name)}\b|\b{re.escape(name)}`?\W{{1,3}}skill\b|`/{re.escape(name)}`)"
                    if len(name) >= 4 and re.search(near, body, re.IGNORECASE):
                        hit = True
            if hit:
                edges[a["id"]].append({"dst": b["id"], "type": "mentions", "w": 0.6})
    return edges


def couse_edges(recs):
    """A <-> B when the two skills were loaded in the same session, two times or more."""
    by_live = {}
    for r in recs:
        by_live[r["live_name"]] = r["id"]
        by_live.setdefault(r["name"], r["id"])
    sess = collections.defaultdict(set)
    for f in glob.glob(HOME + "/.claude/projects/*/*.jsonl"):
        try:
            with open(f, errors="replace") as fh:
                for line in fh:
                    if '"name":"Skill"' not in line:
                        continue
                    for m in re.finditer(
                        r'"name":"Skill","input":\{"skill":"([^"]+)"', line
                    ):
                        sid = by_live.get(m.group(1))
                        if sid:
                            sess[f].add(sid)
        except OSError:
            continue
    count = collections.Counter(s for v in sess.values() for s in v)
    always = {s for s, c in count.items() if c > 0.4 * max(1, len(sess))}
    pair = collections.Counter()
    for v in sess.values():
        u = sorted(v - always)
        for i in range(len(u)):
            for j in range(i + 1, len(u)):
                pair[(u[i], u[j])] += 1
    edges = collections.defaultdict(list)
    for (a, b), c in pair.items():
        if c >= 2:
            w = round(0.5 * c / min(count[a], count[b]), 3)
            edges[a].append({"dst": b, "type": "used-with", "w": w})
            edges[b].append({"dst": a, "type": "used-with", "w": w})
    return edges, {
        "sessions": len(sess),
        "always_on": sorted(always),
        "loads": dict(count),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="minilm")
    ap.add_argument("--out", default=f"{core.WORK}/index")
    args = ap.parse_args()
    corpus = core.read_json(f"{ROOT}/data/corpus.json")
    dom = core.read_json(f"{ROOT}/data/domains.json")
    examples = load_examples()
    recs = []
    for r in corpus:
        heads = [
            h.strip("# ").strip()
            for h in re.findall(r"^#{1,3} .+$", body_of(r["id"]), re.MULTILINE)
        ][:20]
        recs.append(
            {
                "id": r["id"],
                "name": r["name"],
                "live_name": r["live_name"],
                "description": r["description"],
                "when_to_use": r["when_to_use"],
                "headings": heads,
                "domain": dom["domain"][r["id"]],
                "tier": "core" if r["id"] in dom["core"] else "vault",
                "source": r["source"],
                "path": f"{core.WORK}/corpus/{r['id']}/SKILL.md",
            }
        )
    edges = mention_edges(recs)
    cu, stats = couse_edges(recs)
    for k, v in cu.items():
        edges[k].extend(v)
    n, nv = core.build_index(recs, examples, dict(edges), args.out, model=args.model)
    nm = sum(1 for v in edges.values() for e in v if e["type"] == "mentions")
    nu = sum(1 for v in edges.values() for e in v if e["type"] == "used-with")
    core.write_json(
        {"mentions": nm, "used_with": nu, "couse": stats},
        os.path.join(args.out, "graph-stats.json"),
        indent=1,
    )
    print(
        f"skills {n}, vectors {nv}, mention edges {nm}, used-with edges {nu}, model {args.model}"
    )
    print("missing examples:", [r["id"] for r in recs if r["id"] not in examples])


if __name__ == "__main__":
    main()
