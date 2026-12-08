#!/usr/bin/env python3
"""Write the results of the Python JSON index for a prompt file, in the format of `skv-rs dump`.

Usage: parity_dump.py PROMPTS.jsonl OUT.jsonl [INDEX_DIR]
"""

import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from skv import cli, core


def main():
    src, dst = sys.argv[1], sys.argv[2]
    if len(sys.argv) > 3:
        os.environ["SKV_INDEX"] = sys.argv[3]
    t0 = time.perf_counter()
    index = cli.load_index()
    index.embedder()
    load_ms = 1000 * (time.perf_counter() - t0)
    weights = index.cal["hybrid+ex"]["weights"]
    with open(src) as f, open(dst, "w") as out:
        for line in f:
            r = json.loads(line)
            t1 = time.perf_counter()
            sel, cands = cli.find(index, r["prompt"], 0.3)
            find_ms = 1000 * (time.perf_counter() - t1)
            t2 = time.perf_counter()
            table = core.confidences(index, r["prompt"], weights)
            parts_ms = 1000 * (time.perf_counter() - t2)
            conf = sorted(table.items(), key=lambda kv: (-kv[1], kv[0]))[:10]
            out.write(
                json.dumps(
                    {
                        "id": r["id"],
                        "top": [
                            [c["id"], c["score"], c["cos"], c["bm25"]] for c in cands
                        ],
                        "sel": [[s["id"], s["conf"]] for s in sel],
                        "conf": [[i, p] for i, p in conf],
                        "find_ms": find_ms,
                        "parts_ms": parts_ms,
                    }
                )
                + "\n"
            )
    print(f"load_ms {load_ms:.1f}", file=sys.stderr)


if __name__ == "__main__":
    main()
