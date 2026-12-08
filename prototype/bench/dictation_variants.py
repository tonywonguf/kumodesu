#!/usr/bin/env python3
"""Make dictation-error variants of a labeled prompt file.

Speech-to-text often writes a near-sounding word: Tony's dictation turns "skill" into "scale"
and "accept" into "except". This script changes such words with a fixed map and keeps only the
prompts that changed. The labels stay the same.

Usage: dictation_variants.py IN.jsonl OUT.jsonl
"""

import json
import re
import sys

SWAPS = {
    "skill": "scale",
    "skills": "scales",
    "accept": "except",
    "write": "right",
    "doc": "dock",
    "docs": "docks",
    "word": "world",
    "review": "revue",
    "test": "text",
    "tests": "texts",
    "code": "coat",
    "commit": "comet",
    "merge": "merch",
    "branch": "brunch",
    "bug": "bud",
    "fix": "fit",
    "plan": "plant",
    "notes": "nodes",
    "brief": "grief",
    "deploy": "the ploy",
    "browser": "browse her",
    "slides": "slight",
    "deck": "deg",
    "sheet": "she",
    "repo": "rebo",
    "chart": "chard",
    "latex": "la tech",
    "resume": "rezoom",
    "audit": "a dit",
}
PAT = re.compile(
    r"\b(" + "|".join(sorted(SWAPS, key=len, reverse=True)) + r")\b", re.IGNORECASE
)


def main():
    n_in = n_out = 0
    with open(sys.argv[1]) as f, open(sys.argv[2], "w") as out:
        for line in f:
            n_in += 1
            r = json.loads(line)
            new = PAT.sub(lambda m: SWAPS[m.group(1).lower()], r["prompt"])
            if new != r["prompt"]:
                r = dict(r, prompt=new, id=r["id"] + "-dict", clean=r["prompt"])
                out.write(json.dumps(r) + "\n")
                n_out += 1
    print(f"{n_out} of {n_in} prompts changed", file=sys.stderr)


if __name__ == "__main__":
    main()
