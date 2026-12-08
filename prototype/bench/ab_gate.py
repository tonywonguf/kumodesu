#!/usr/bin/env python3
"""Regression gate for Kumodesu: the R1 hints of an index must not become worse.

Usage:
  ab_gate.py DB.sqlite --out RESULT.json                  measure only
  ab_gate.py DB.sqlite --out RESULT.json --base BASE.json  measure, then compare

The gate runs `skv-rs dump` (the Rust search, with the calibration in the index) on four
prompt sets: s208, hold, real and dict (see ab_merge.py). On s208 it uses cross-fit weights:
a dev prompt gets weights_test, and a test prompt gets weights_dev. The other sets use the
weights fitted on all of s208.

It scores the R1 hints from the confidence table of the dump: the sure tier (>= 0.6, at most
4) and the gray tier (0.15 to 0.6, at most 3).

The gate fails (exit code 1) when, on one set or more:
  1. The recall of sure + gray is lower than in BASE.json.
  2. The precision of sure + gray is more than 1 point lower.
  3. The false-hint rate of the sure tier is more than 1 point higher.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ab_merge import BIN, T_HI, T_LO, load_sets, read_jsonl, score

TOL_P, TOL_FH = 1.0, 1.0


def run_dump(db, prompts, cal, out):
    src = out.with_suffix(".prompts.jsonl")
    with open(src, "w") as f:
        f.writelines(
            json.dumps({"id": r["key"], "prompt": r["prompt"]}) + "\n" for r in prompts
        )
    env = dict(os.environ, SKV_CAL=cal, SKV_THREADS="2")
    cmd = ["nice", "-n", "19", str(BIN), "dump", "--db", str(db), "--prompts", str(src)]
    subprocess.run([*cmd, "--out", str(out)], env=env, check=True, capture_output=True)
    return {r["id"]: r for r in read_jsonl(out)}


def tiers(conf):
    hi = [i for i, p in conf if p >= T_HI][:4]
    lo = [i for i, p in conf if T_LO <= p < T_HI][:3]
    return hi, lo


def measure(db, work):
    sets = load_sets()
    s208 = sets["s208"]
    others = [p for name, rows in sets.items() if name != "s208" for p in rows]
    dev = run_dump(
        db,
        [p for p in s208 if p["split"] == "test"],
        "weights_dev",
        work / "g-dev.jsonl",
    )
    test = run_dump(
        db,
        [p for p in s208 if p["split"] == "dev"],
        "weights_test",
        work / "g-test.jsonl",
    )
    rest = run_dump(db, others, "weights", work / "g-rest.jsonl")
    recs = {**dev, **test, **rest}
    hints_of = {k: tiers(r["conf"]) for k, r in recs.items()}
    res = {name: score(rows, hints_of) for name, rows in sets.items()}
    ms = sorted(r["parts_ms"] for r in recs.values())
    res["parts_ms_p50"] = round(ms[len(ms) // 2], 1)
    return res


def compare(new, base):
    fails = []
    for s in ("s208", "hold", "real", "dict"):
        n, b = new[s], base[s]
        if n["all"]["recall"] < b["all"]["recall"]:
            fails.append(f"{s}: recall {n['all']['recall']} < {b['all']['recall']}")
        if n["all"]["precision"] < b["all"]["precision"] - TOL_P:
            fails.append(
                f"{s}: precision {n['all']['precision']} < {b['all']['precision']} - {TOL_P}"
            )
        if n["sure"]["false_hint"] > b["sure"]["false_hint"] + TOL_FH:
            fails.append(
                f"{s}: false hints {n['sure']['false_hint']} > {b['sure']['false_hint']} + {TOL_FH}"
            )
    return fails


def main():
    db = Path(sys.argv[1]).expanduser()
    out = Path(sys.argv[sys.argv.index("--out") + 1]).expanduser()
    work = out.parent / (out.stem + "-work")
    work.mkdir(parents=True, exist_ok=True)
    res = measure(db, work)
    out.write_text(json.dumps(res, indent=1) + "\n")
    for s in ("s208", "hold", "real", "dict"):
        a, su = res[s]["all"], res[s]["sure"]
        print(
            f"{s}: R {a['recall']} P {a['precision']} | sure R {su['recall']} FH {su['false_hint']}"
        )
    if "--base" in sys.argv:
        base = json.loads(Path(sys.argv[sys.argv.index("--base") + 1]).read_text())
        fails = compare(res, base)
        for f in fails:
            print("FAIL", f)
        print("GATE", "FAIL" if fails else "PASS")
        sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
