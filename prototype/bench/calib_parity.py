#!/usr/bin/env python3
"""Make sure that the hook model of calib_sweep.py gives the same sure hints as the real hook.

Usage: calib_parity.py OUT DB CAL --tag 3000 --sure 0.55 --noex 0.6 [--step 4]

OUT is the folder of scale_rs.py (with feats-TAG-core.jsonl). DB is the index that the hook uses,
CAL a calibration file whose key hybrid+ex holds the weights in DB. The script runs the hook in
process (no daemon) for every STEP-th core prompt and compares the hints.
"""

import argparse
import json
import os
import subprocess
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import calib_sweep as cs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("db")
    ap.add_argument("cal")
    ap.add_argument("--bin", required=True)
    ap.add_argument("--tag", default="3000")
    ap.add_argument("--sure", type=float, default=0.6)
    ap.add_argument("--noex", type=float, default=0.6)
    ap.add_argument("--step", type=int, default=4)
    a = ap.parse_args()
    with open(a.cal) as f:
        cal = json.load(f)[cs.KEY]
    fe = cs.Feats(f"{a.out}/feats-{a.tag}-core.jsonl")
    log = f"{a.out}/parity.log"
    same = diff = 0
    for p in cs.prompts("core")[:: a.step]:
        key = {"dev": "weights_test", "test": "weights_dev"}.get(p["split"], "weights")
        r = fe.rows[p["id"]]
        want = []
        if not r["skip"]:
            # the real has_ex flag of each skill is in column 10 of the features
            ex = {
                sid: row[10] > 0.5
                for ids, x in zip(r["part_ids"], r["part_x"], strict=True)
                for sid, row in zip(ids, x, strict=True)
            }
            want = cs.tiers(
                cs.table(r, np.array(cal[key])),
                lambda s, ex=ex: ex.get(s, False),
                a.sure,
                a.noex,
                0.15,
            )[0]
        if os.path.exists(log):
            os.remove(log)
        env = dict(
            os.environ,
            SKV_DB=a.db,
            SKV_SOCK=f"{a.out}/no-daemon.sock",
            SKV_MODE="parts",
            SKV_THRESHOLD=str(a.sure),
            SKV_THRESHOLD_NOEX=str(a.noex),
            SKV_GRAY="0.15",
            SKV_CAL=key,
            SKV_LOG=log,
            SKV_REGISTERED="",
            SKV_THREADS="3",
        )
        subprocess.run(
            ["nice", "-n", "10", a.bin, "hook-prompt"],
            input=json.dumps({"session_id": "parity", "prompt": p["prompt"]}).encode(),
            env=env,
            capture_output=True,
            check=False,
        )
        got = []
        if os.path.exists(log):
            with open(log) as f:
                for line in f:
                    d = json.loads(line)
                    if d.get("event") == "prompt":
                        got = [x[0] for x in d["hints"]]
        if got == want:
            same += 1
        else:
            diff += 1
            print(p["id"], "model", want, "hook", got)
    print("same", same, "diff", diff)
    return 1 if diff else 0


if __name__ == "__main__":
    sys.exit(main())
