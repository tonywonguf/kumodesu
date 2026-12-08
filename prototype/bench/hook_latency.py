#!/usr/bin/env python3
"""Measure the added time of the prompt hook, one new process for each prompt, as Claude Code starts it.

Usage: hook_latency.py SKV_RS_BINARY DB PROMPTS.jsonl [--cold N] [--python-hook CMD]

Arms: warm daemon (skv-rs serve) and cold in-process (no daemon). Prints p50, p95, max in ms
and the resident memory of the daemon.
"""

import json
import os
import statistics
import subprocess
import sys
import tempfile
import time


def run_hook(cmd, prompt, envv):
    data = json.dumps({"session_id": "latency-test", "prompt": prompt})
    t = time.perf_counter()
    subprocess.run(cmd, input=data.encode(), env=envv, capture_output=True, check=False)
    return 1000 * (time.perf_counter() - t)


def summary(ms):
    v = sorted(ms)
    return {
        "n": len(v),
        "p50": round(statistics.median(v), 1),
        "p95": round(v[int(0.95 * (len(v) - 1))], 1),
        "max": round(v[-1], 1),
    }


def rss_mb(pid):
    with open(f"/proc/{pid}/status") as f:
        for line in f:
            if line.startswith("VmRSS:"):
                return round(int(line.split()[1]) / 1024, 1)
    return None


def main():
    binary, db, src = sys.argv[1], sys.argv[2], sys.argv[3]
    cold_n = int(sys.argv[sys.argv.index("--cold") + 1]) if "--cold" in sys.argv else 30
    with open(src) as f:
        prompts = [json.loads(line)["prompt"] for line in f]
    tmp = tempfile.mkdtemp()
    envv = dict(os.environ, SKV_DB=db, SKV_SOCK=f"{tmp}/skv.sock", SKV_THRESHOLD="0.3")
    out = {}
    # cold: no daemon is listening
    out["cold_in_process"] = summary(
        [run_hook([binary, "hook-prompt"], p, envv) for p in prompts[:cold_n]]
    )
    t = time.perf_counter()
    d = subprocess.Popen(
        [binary, "serve", "--db", db], env=envv, stderr=subprocess.PIPE
    )
    while not os.path.exists(envv["SKV_SOCK"]):
        time.sleep(0.005)
    out["daemon_start_ms"] = round(1000 * (time.perf_counter() - t), 1)
    try:
        run_hook([binary, "hook-prompt"], "warm up the daemon please now", envv)
        out["warm_daemon"] = summary(
            [run_hook([binary, "hook-prompt"], p, envv) for p in prompts]
        )
        out["daemon_rss_mb"] = rss_mb(d.pid)
        out["empty_process_ms"] = summary(
            [run_hook(["/bin/true"], "x", envv) for _ in range(50)]
        )
    finally:
        d.terminate()
        d.wait()
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
