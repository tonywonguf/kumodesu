"""Count how frequently the model loads a gold skill after a hint, for each hint tier.

Usage: follow_e2e.py RESULTS ARM,ARM... PROMPTS...
Output for each arm: the gold skills with a sure hint and the number that the model loaded, the
same for the gold skills with only a possible hint, and the same for the gold skills with no hint.
"""

import json
import sys


def rd(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def main():
    rows, arms = rd(sys.argv[1]), sys.argv[2].split(",")
    prompts = {}
    for path in sys.argv[3:]:
        prompts.update({p["id"]: p for p in rd(path)})
    for a in arms:
        n = {"sure": [0, 0], "possible": [0, 0], "none": [0, 0]}
        for r in rows:
            if r["arm"] != a or r["id"] not in prompts:
                continue
            sure, gray = set(r.get("hints") or []), set(r.get("gray") or [])
            for slot in prompts[r["id"]]["gold"]:
                tier = (
                    "sure"
                    if sure & set(slot)
                    else "possible"
                    if gray & set(slot)
                    else "none"
                )
                n[tier][0] += 1
                n[tier][1] += any(x in slot for x in r["loaded"])
        print(
            f"{a}: sure hint {n['sure'][1]}/{n['sure'][0]}, only a possible hint "
            f"{n['possible'][1]}/{n['possible'][0]}, no hint {n['none'][1]}/{n['none'][0]}"
        )


if __name__ == "__main__":
    main()
