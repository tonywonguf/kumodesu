#!/usr/bin/env python3
"""Count where the needed skills are lost: not shown by the hook, or shown but not loaded.

Usage: miss_funnel.py LABELS.jsonl E2E.jsonl RAW_DIR ARM [ARM ...]
"""

import json
import sys


def last_prompt_event(path):
    try:
        with open(path) as f:
            ev = [json.loads(line) for line in f if line.strip()]
    except OSError:
        return {}
    ev = [e for e in ev if e.get("event") == "prompt"]
    return ev[-1] if ev else {}


def main():
    with open(sys.argv[1]) as f:
        labels = {r["id"]: r for r in map(json.loads, f)}
    with open(sys.argv[2]) as f:
        rows = [json.loads(line) for line in f]
    raw = sys.argv[3]
    for arm in sys.argv[4:]:
        c = {
            "loaded": 0,
            "shown_sure_not_loaded": 0,
            "shown_possible_not_loaded": 0,
            "not_shown": 0,
        }
        for r in rows:
            if r["arm"] != arm or r["id"] not in labels:
                continue
            d = last_prompt_event(f"{raw}/{arm}/{r['id']}.hook.jsonl")
            sure = [x[0] for x in d.get("hints", [])]
            gray = d.get("gray", [])
            for g in labels[r["id"]]["gold"]:
                if any(x in r["loaded"] for x in g):
                    c["loaded"] += 1
                elif any(x in sure for x in g):
                    c["shown_sure_not_loaded"] += 1
                elif any(x in gray for x in g):
                    c["shown_possible_not_loaded"] += 1
                else:
                    c["not_shown"] += 1
        print(json.dumps({"arm": arm, **c}))


if __name__ == "__main__":
    main()
