#!/usr/bin/env python3
"""Calibration and threshold test of the R1 hook (skv-rs, mode parts) at 162 to 3,000 skills.

The script uses the candidate features that `skv-rs feats` writes. With them it can fit new
calibration weights and compute the hook result for many weights and thresholds, with no new
hook process. The `hook` subcommand makes sure that the computed result is the same as the
result of the real hook.

Usage (OUT is the folder of scale_rs.py; BIN is a release build of skv-rs with `feats`):
  calib_sweep.py draws OUT --seeds 1,2          more random draws of the added skills at 3,000
  calib_sweep.py feats OUT BIN                  features for each index and prompt set
  calib_sweep.py sweep OUT                      fit the weights, sweep the thresholds, write OUT/sweep.json
  calib_sweep.py export OUT --weights NAME      write the calibration file for the chosen weights

Heavy steps run with nice 10 and 3 threads.
"""

import argparse
import json
import os
import random
import subprocess
import sys
import time
import zlib

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "bench"))
import scale_rs
from skv import core

RES = os.path.expanduser("~/.local/share/skill-research")
SETS = {
    "core": [core.WORK + "/private/prompts.jsonl"],
    "holdout": [core.WORK + "/private/holdout.jsonl"],
    "dict": [RES + "/sqlite/prompts-dict.jsonl"],
    "gen": [core.WORK + "/private/gen_scale.jsonl"],
}
SIZES = [162, 500, 1200, 3000]
KEY = "hybrid+ex"


def read_jsonl(path):
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


def prompts(name):
    return [p for f in SETS[name] for p in read_jsonl(f)]


def indexes(out):
    """(tag, size, db) for each index: seed 0 at each size, and the other draws at 3,000."""
    v = [(f"{n}", n, f"{out}/s{n}.sqlite") for n in SIZES]
    for f in sorted(os.listdir(out)):
        if f.startswith("s3000d") and f.endswith(".sqlite"):
            v.append((f[1:-7], 3000, f"{out}/{f}"))
    v += [
        (f"{n}x", n, f"{out}/s{n}x.sqlite")
        for n in SIZES
        if os.path.exists(f"{out}/s{n}x.sqlite")
    ]
    return v


def noex_half(sid):
    """Half of Tony's skills lose their example prompts in the "x" indexes (a stable choice by name)."""
    return zlib.crc32(sid.encode()) % 2 == 1


def cmd_noex(a):
    """The "x" indexes: the same skills as the seed-0 indexes, but half of Tony's skills have no
    example prompts. They act as new skills that Tony installs and gives no examples."""
    src = scale_rs.DATA + "/examples"
    dst = f"{a.out}/examples-half"
    os.makedirs(dst, exist_ok=True)
    gone = 0
    for f in sorted(os.listdir(src)):
        d = core.read_json(f"{src}/{f}")
        keep = {k: v for k, v in d.items() if not noex_half(k)}
        gone += len(d) - len(keep)
        core.write_json(keep, f"{dst}/{f}")
    print("skills without examples:", gone, flush=True)
    for n in SIZES:
        db = f"{a.out}/s{n}x.sqlite"
        if os.path.exists(db):
            continue
        t = time.perf_counter()
        subprocess.run(
            scale_rs.NICE
            + [
                a.bin,
                "build",
                "--db",
                db,
                "--corpus",
                f"{a.out}/c{n}",
                "--examples",
                dst,
                "--order",
                scale_rs.ORDER,
                "--domains",
                scale_rs.DATA + "/domains.json",
                "--cal",
                scale_rs.CAL,
            ],
            env=scale_rs.env3(),
            capture_output=True,
            check=True,
        )
        print("noex", n, round(time.perf_counter() - t, 1), "s", flush=True)


def cmd_draws(a):
    """Another random order of the public pool (the 326 ECC skills stay), at 3,000 skills."""
    meta = core.read_json(f"{a.out}/added.json")
    ecc = [r for r in meta["order"] if r["src"] == "ecc"]
    pool = [r for r in meta["order"] if r["src"] != "ecc"]
    own = scale_rs.tony_ids()
    for seed in [int(s) for s in a.seeds.split(",")]:
        rng = random.Random(seed)
        order = ecc + rng.sample(pool, len(pool))
        d = f"{a.out}/c3000d{seed}"
        if not os.path.isdir(d):
            os.makedirs(d)
            for s in own:
                os.symlink(f"{scale_rs.TONY}/{s}", f"{d}/{s}")
            for r in order[: 3000 - len(own)]:
                os.symlink(f"{a.out}/added/{r['id']}", f"{d}/{r['id']}")
        db = f"{a.out}/s3000d{seed}.sqlite"
        if os.path.exists(db):
            continue
        t = time.perf_counter()
        subprocess.run(
            scale_rs.NICE
            + [
                a.bin,
                "build",
                "--db",
                db,
                "--corpus",
                d,
                "--examples",
                scale_rs.DATA + "/examples",
                "--order",
                scale_rs.ORDER,
                "--domains",
                scale_rs.DATA + "/domains.json",
                "--cal",
                scale_rs.CAL,
            ],
            env=scale_rs.env3(),
            capture_output=True,
            check=True,
        )
        print("draw", seed, round(time.perf_counter() - t, 1), "s", flush=True)


def cmd_feats(a):
    for tag, _n, db in indexes(a.out):
        for name, files in SETS.items():
            out = f"{a.out}/feats-{tag}-{name}.jsonl"
            if os.path.exists(out) or not all(os.path.exists(f) for f in files):
                continue
            src = f"{a.out}/prompts-{name}.jsonl"
            with open(src, "w") as f:
                f.writelines(json.dumps(p) + "\n" for p in prompts(name))
            t = time.perf_counter()
            subprocess.run(
                scale_rs.NICE
                + [a.bin, "feats", "--db", db, "--prompts", src, "--out", out + ".tmp"],
                env=scale_rs.env3(),
                check=True,
            )
            os.replace(out + ".tmp", out)
            print(tag, name, round(time.perf_counter() - t, 1), "s", flush=True)


# ------------------------------------------------------------------ the model of the hook


class Feats:
    """The candidates of one index and one prompt set, as numpy arrays."""

    def __init__(self, path):
        self.rows = {}
        for r in read_jsonl(path):
            full = r["full"]
            parts = r["parts"]
            self.rows[r["id"]] = {
                "skip": r["skip"],
                "full_ids": [c[0] for c in full],
                "full_x": np.array([c[1:] for c in full], dtype=np.float64),
                "part_ids": [[c[0] for c in p] for p in parts],
                "part_x": [
                    np.array([c[1:] for c in p], dtype=np.float64) for p in parts
                ],
            }


def design(x, with_ex):
    return x if with_ex else x[:, :10]


def fit(rows, with_ex, steps=4000, lr=0.3, l2=1e-3):
    """Logistic regression, as core.fit_calibration. rows: list of (feature row, label)."""
    x = np.array([design(r[None, :], with_ex)[0] for r, _ in rows])
    y = np.array([lab for _, lab in rows])
    mu, sd = x.mean(0), x.std(0) + 1e-9
    mu[0], sd[0] = 0.0, 1.0
    xs = (x - mu) / sd
    w = np.zeros(x.shape[1])
    for _ in range(steps):
        p = 1 / (1 + np.exp(-xs @ w))
        g = xs.T @ (p - y) / len(y) + l2 * np.r_[0, w[1:]]
        w -= lr * g
    raw = w / sd
    raw[0] = w[0] - float(np.sum(w[1:] * mu[1:] / sd[1:]))
    return raw


def training_rows(ps, feats):
    """Candidates of the full prompt: 1 for a gold skill, 0 for others. An also_ok extra is left out."""
    rows = []
    for p in ps:
        r = feats.rows.get(p["id"])
        if not r:
            continue
        g = {i for grp in p["gold"] for i in grp}
        ok = set(p.get("also_ok", []))
        for sid, x in zip(r["full_ids"], r["full_x"], strict=True):
            if sid in ok and sid not in g:
                continue
            rows.append((x, 1.0 if sid in g else 0.0))
    return rows


def table(r, w):
    """The confidence of each skill: the best over the parts, as search::confidences."""
    best = {}
    for ids, x in zip(r["part_ids"], r["part_x"], strict=True):
        if not len(ids):
            continue
        z = design(x, len(w) > 10) @ w
        p = 1 / (1 + np.exp(-np.clip(z, -30, 30)))
        for sid, v in zip(ids, p, strict=True):
            if v > best.get(sid, 0.0):
                best[sid] = float(v)
    return best


def tiers(tab, has_ex, t_hi, t_noex, t_lo):
    order = sorted(tab.items(), key=lambda kv: (-kv[1], kv[0]))
    th = lambda sid: t_hi if has_ex(sid) else t_noex
    hi = [s for s, p in order if p >= th(s)][:4]
    lo = [s for s, p in order if t_lo <= p < th(s)][:3]
    return hi, lo


def metrics(ps, hints, own, noex=frozenset()):
    """noex: the skills with no example prompts in this index. recall_noex counts only the gold
    groups where no skill has examples."""
    need = got = nh = good = n_own = good_own = added = none_n = none_hit = 0
    need_x = got_x = 0
    pairs = []
    for p in ps:
        h = hints[p["id"]]
        ok = {i for g in p["gold"] for i in g} | set(p.get("also_ok", []))
        if p["gold"]:
            for g in p["gold"]:
                need += 1
                hit = any(i in h for i in g)
                got += hit
                if all(i in noex for i in g):
                    need_x += 1
                    got_x += hit
        else:
            none_n += 1
            none_hit += bool(h)
        nh += len(h)
        for i in h:
            good += i in ok
            if i in own:
                n_own += 1
                good_own += i in ok
            else:
                added += 1
                pairs.append((p["id"], i))
    return {
        "recall": round(100 * got / need, 1) if need else None,
        "recall_noex": round(100 * got_x / need_x, 1) if need_x else None,
        "recall_ex": round(100 * (got - got_x) / (need - need_x), 1)
        if need > need_x
        else None,
        "precision": round(100 * good / nh, 1) if nh else None,
        "precision_own": round(100 * good_own / n_own, 1) if n_own else None,
        "false_hints": round(100 * none_hit / none_n, 1) if none_n else None,
        "added_share": round(100 * added / nh, 1) if nh else 0.0,
        "hints": round(nh / len(ps), 2),
        "_pairs": pairs,
    }


# ------------------------------------------------------------------ sweep


def split_of(p):
    """The half of a prompt for cross-fitting. Generated prompts are split by their skill, so that
    the prompts of one skill are all in the same half."""
    if p.get("split") in ("dev", "test"):
        return p["split"]
    if p.get("split") == "gen":
        k = p["gold"][0][0] if p["gold"] else p["id"]
        return "dev" if zlib.crc32(("split:" + k).encode()) % 2 == 0 else "test"
    return "all"


def other(p):
    return {"dev": "test", "test": "dev"}.get(split_of(p), "all")


def cmd_sweep(a):
    own = set(scale_rs.tony_ids())
    old = core.read_json(scale_rs.CAL)[KEY]
    sets = {s: prompts(s) for s in SETS if all(os.path.exists(f) for f in SETS[s])}
    feats = {}
    for tag, _n, _db in indexes(a.out):
        for s in sets:
            f = f"{a.out}/feats-{tag}-{s}.jsonl"
            if os.path.exists(f):
                feats[(tag, s)] = Feats(f)
    fam = (
        (lambda t: t.endswith("x"))
        if a.family == "x"
        else (lambda t: not t.endswith("x"))
    )
    feats = {k: v for k, v in feats.items() if fam(k[0])}
    tags = sorted({t for t, _ in feats}, key=lambda t: (len(t), t))
    main = [t for t in tags if "d" not in t]
    has_ex = {}
    for fe in feats.values():
        for r in fe.rows.values():
            for ids, x in zip(r["part_ids"], r["part_x"], strict=True):
                for sid, row in zip(ids, x, strict=True):
                    has_ex[sid] = row[10] > 0.5
    noex = frozenset(k for k, v in has_ex.items() if not v)
    tune = ["core", "gen"] if "gen" in sets else ["core"]

    def rows_for(tags_, sets_, half):
        out = []
        for t in tags_:
            for s in sets_:
                ps = [p for p in sets[s] if half == "all" or split_of(p) == half]
                out += training_rows(ps, feats[(t, s)])
        return out

    # weight sets: {name: {tag: {"dev": w, "test": w, "all": w}}}. "dev" is fit on the dev half and
    # is used for test-half prompts, and the reverse.
    W = {
        "old": {
            t: {
                "dev": np.array(old["weights_dev"]),
                "test": np.array(old["weights_test"]),
                "all": np.array(old["weights"]),
            }
            for t in tags
        }
    }
    halves = ("dev", "test", "all")
    for with_ex in (False, True):
        sfx = "+ex" if with_ex else ""
        W["refit" + sfx] = {
            t: {h: fit(rows_for([t], tune, h), with_ex) for h in halves} for t in tags
        }
        pc = {h: fit(rows_for(main, ["core"], h), with_ex) for h in halves}
        W["pooled-core" + sfx] = {t: pc for t in tags}
        if "gen" in sets:
            pg = {h: fit(rows_for(main, tune, h), with_ex) for h in halves}
            W["pooled" + sfx] = {t: pg for t in tags}
        print("fit", sfx or "base", flush=True)

    cache = {}

    def tables(wname, tag, s):
        """For each prompt: the skills with confidence, best first, as (skill, conf, has_ex)."""
        k = (wname, tag, s)
        if k not in cache:
            fe = feats[(tag, s)]
            cache[k] = {}
            for p in sets[s]:
                r = fe.rows[p["id"]]
                if r["skip"]:
                    cache[k][p["id"]] = []
                    continue
                tab = table(r, W[wname][tag][other(p)])
                order = sorted(tab.items(), key=lambda kv: (-kv[1], kv[0]))
                cache[k][p["id"]] = [
                    (sid, v, has_ex.get(sid, False)) for sid, v in order
                ]
        return cache[k]

    def run(wname, tag, s, t_hi, t_noex, t_lo=0.15, tier="sure"):
        hints = {}
        for pid, order in tables(wname, tag, s).items():
            hi = [sid for sid, v, e in order if v >= (t_hi if e else t_noex)][:4]
            if tier == "sure":
                hints[pid] = hi
            else:
                hints[pid] = (
                    hi
                    + [
                        sid
                        for sid, v, e in order
                        if t_lo <= v < (t_hi if e else t_noex)
                    ][:3]
                )
        return metrics(sets[s], hints, own, noex)

    def run_tune(wname, tag, t_hi, t_noex):
        """The tune data is the core prompts and the generated prompts together."""
        ms = [run(wname, tag, s, t_hi, t_noex) for s in tune]
        ps = [p for s in tune for p in sets[s]]
        hints = {}
        for s in tune:
            for pid, order in tables(wname, tag, s).items():
                hints[pid] = [
                    sid for sid, v, e in order if v >= (t_hi if e else t_noex)
                ][:4]
        m = metrics(ps, hints, own, noex)
        m.pop("_pairs")
        m["by_set"] = {
            s: {k: v for k, v in x.items() if k != "_pairs"}
            for s, x in zip(tune, ms, strict=True)
        }
        return m

    grid_hi = [round(float(x), 2) for x in np.arange(0.30, 0.91, 0.05)]
    res = {
        "tags": tags,
        "tune": tune,
        "sets": {s: len(v) for s, v in sets.items()},
        "weights": {},
        "grid": [],
    }
    for wname in W:
        res["weights"][wname] = {
            t: {h: [round(float(x), 5) for x in w] for h, w in W[wname][t].items()}
            for t in (main if wname.startswith("refit") else main[:1])
        }
    for wname in W:
        for t_hi in grid_hi:
            for t_noex in [x for x in grid_hi if x >= t_hi]:
                m = {t: run_tune(wname, t, t_hi, t_noex) for t in main}
                res["grid"].append(
                    {
                        "weights": wname,
                        "t_hi": t_hi,
                        "t_noex": t_noex,
                        "min_recall": min(v["recall"] for v in m.values()),
                        "max_false": max(v["false_hints"] for v in m.values()),
                        "min_precision": min(v["precision"] for v in m.values()),
                        "mean_precision": round(
                            sum(v["precision"] for v in m.values()) / len(m), 1
                        ),
                        "by_size": m,
                    }
                )
        print("grid", wname, flush=True)
    base = next(
        r
        for r in res["grid"]
        if r["weights"] == "old" and r["t_hi"] == 0.6 and r["t_noex"] == 0.6
    )
    res["baseline"] = base
    # The selection rule, fixed before the sweep. Targets come from the current setting at 162 skills
    # on the same tune data: f0 (false hints) and p0 (strict precision). "strict": at every size, false
    # hints <= f0 and precision >= p0. "loose": false hints <= f0 + 5 and precision >= p0 - 10. In each
    # rule: the highest worst-size recall; ties go to the higher mean precision.
    # the targets always come from the current setting on the normal 162 index (see sweep.json)
    if a.family == "x":
        b0 = core.read_json(f"{a.out}/sweep.json")["baseline"]["by_size"]["162"]
    else:
        b0 = base["by_size"]["162"]
    f0, p0 = b0["false_hints"], b0["precision"]
    res["targets"] = {"f0": f0, "p0": p0}
    res["best"] = {}
    for rule, df, dp in (("strict", 0, 0), ("loose", 5, -10)):
        for wname in W:
            ok = [
                r
                for r in res["grid"]
                if r["weights"] == wname
                and r["max_false"] <= f0 + df
                and r["min_precision"] >= p0 + dp
            ]
            if ok:
                res["best"][f"{rule}/{wname}"] = max(
                    ok, key=lambda r: (r["min_recall"], r["mean_precision"])
                )
    # score the baseline and each best setting on every index and every prompt set
    res["eval"] = {}
    cands = [("old@0.6", base)] + [
        (f"{k}@{v['t_hi']}/{v['t_noex']}", v) for k, v in res["best"].items()
    ]
    for e in filter(None, a.extra.split(",")):
        w, hi, nx = e.split(":")
        cands.append(
            (
                f"pick/{w}@{hi}/{nx}",
                {"weights": w, "t_hi": float(hi), "t_noex": float(nx)},
            )
        )
    for name, b in cands:
        ev = {}
        for t in tags:
            for s in sets:
                m = run(b["weights"], t, s, b["t_hi"], b["t_noex"])
                pairs = m.pop("_pairs")
                anyt = {}
                for t_lo in (0.1, 0.15, 0.2, 0.3):
                    ma = run(
                        b["weights"], t, s, b["t_hi"], b["t_noex"], t_lo, tier="any"
                    )
                    anyt[str(t_lo)] = {
                        k: ma[k]
                        for k in ("recall", "precision", "false_hints", "hints")
                    }
                ev[f"{t}/{s}"] = {
                    "sure": m,
                    "any": anyt,
                    "added_pairs": pairs if t == "3000" else [],
                }
        res["eval"][name] = ev
    core.write_json(res, f"{a.out}/sweep{a.family}.json")
    print("targets f0", f0, "p0", p0)
    keys = ("min_recall", "max_false", "min_precision", "mean_precision")
    print("baseline", {k: base[k] for k in keys})
    for k, v in sorted(
        res["best"].items(), key=lambda kv: (kv[0].split("/")[0], -kv[1]["min_recall"])
    ):
        print(k, v["t_hi"], v["t_noex"], {x: v[x] for x in keys})


def cmd_export(a):
    """Write a calibration file: the old file with the chosen weights in the key hybrid+ex."""
    res = core.read_json(f"{a.out}/sweep.json")
    cal = core.read_json(scale_rs.CAL)
    w = res["weights"][a.weights][res["tags"][0]]
    cal[KEY + "@162"] = cal[KEY]
    cal[KEY] = {
        "weights": w["all"],
        "weights_dev": w["dev"],
        "weights_test": w["test"],
        "source": a.weights,
    }
    core.write_json(cal, a.file, indent=1)
    print("wrote", a.file)


def cmd_e2esample(a):
    """The end-to-end sample: the 71 prompts of the scale test, 30 dictation prompts and 8 generated
    prompts of each type. A generated prompt gets its cross-fit half (split_of) as its split."""
    rng = random.Random(11)
    old = read_jsonl(f"{a.out}/e2e-sample.jsonl")
    dic = prompts("dict")
    rng.shuffle(dic)
    gen = prompts("gen")
    pick = []
    for t in ("gen-direct", "gen-paraphrase", "gen-buried", "gen-none"):
        v = [p for p in gen if p["type"] == t]
        rng.shuffle(v)
        pick += v[:8]
    for p in pick:
        p["split"] = split_of(p)
    rows = old + dic[:30] + pick
    with open(f"{a.out}/e2e-sample2.jsonl", "w") as f:
        f.writelines(json.dumps(p) + "\n" for p in rows)
    print(len(rows), "prompts")


def cmd_e2ecmp(a):
    """Compare the end-to-end runs of R1 (current), R1N and R1C on the same prompts, with a paired
    bootstrap of the change in recall and in false loads against R1."""
    e = f"{a.out}/e2e"
    ps = read_jsonl(f"{a.out}/e2e-sample2.jsonl")
    own = set(scale_rs.tony_ids())
    arms = tuple(k for k in ("R1", "R1N", "R1C", "R1b") if os.path.isdir(f"{e}/raw/haiku/{k}"))
    rows = {k: scale_rs.e2e_rows(f"{e}/raw/haiku/{k}", ps, own) for k in arms}
    common = [p for p in ps if all(p["id"] in r for r in rows.values())]
    groups = {"all": common,
              "scale-test": [p for p in common if not p["id"].endswith("-dict") and not p["id"].startswith("gen-")],
              "dict": [p for p in common if p["id"].endswith("-dict")],
              "gen": [p for p in common if p["id"].startswith("gen-")]}
    res = {"prompts": len(common), "groups": {}}
    for g, v in groups.items():
        res["groups"][g] = {}
        for k in arms:
            m = scale_rs.e2e_metrics(v, rows[k])
            m.pop("_per")
            res["groups"][g][k] = m
    rng = random.Random(5)

    def per(k):
        out = []
        for p in common:
            r = rows[k][p["id"]]
            hit = sum(any(i in r["loaded"] for i in g) for g in p["gold"])
            false = (not p["gold"]) and bool(r["loaded"] or r["added"])
            out.append((hit, len(p["gold"]), int(false), int(not p["gold"])))
        return out

    base = per("R1")
    for k in arms[1:]:
        new = per(k)
        dr, df = [], []
        for _ in range(4000):
            idx = [rng.randrange(len(base)) for _ in base]
            n = sum(base[i][1] for i in idx) or 1
            m = sum(base[i][3] for i in idx) or 1
            dr.append(100 * (sum(new[i][0] for i in idx) - sum(base[i][0] for i in idx)) / n)
            df.append(100 * (sum(new[i][2] for i in idx) - sum(base[i][2] for i in idx)) / m)
        dr.sort()
        df.sort()
        res[f"{k}-vs-R1"] = {"recall_ci95": [round(dr[100], 1), round(dr[3899], 1)],
                             "false_ci95": [round(df[100], 1), round(df[3899], 1)]}
    core.write_json(res, f"{a.out}/e2e-calib.json", indent=1)
    print(json.dumps(res, indent=1))


def cmd_table(a):
    """Print the report tables: recall (and recall of skills with no examples), precision and false
    hints of the current setting (A) and the two candidates (B, C) at each size."""
    names = {"old@0.6": "A", "pick/old@0.6/0.7": "B", "pick/pooled@0.55/0.6": "C"}
    for fam in ("", "x"):
        r = core.read_json(f"{a.out}/sweep{fam}.json")
        for s in ("holdout", "dict", "gen", "core"):
            print(f"## {fam or 'normal'} {s}")
            for n, lab in names.items():
                row = []
                for t in SIZES:
                    m = r["eval"][n][f"{t}{fam}/{s}"]["sure"]
                    rx = f"/{m['recall_noex']}" if fam else ""
                    row.append(f"{m['recall']}{rx} {m['precision']} {m['false_hints']}")
                print(f"  {lab}", " | ".join(row))
        for n, lab in names.items():
            for s in ("holdout", "dict"):
                d = [r["eval"][n].get(f"{t}/{s}") for t in ("3000", "3000d1", "3000d2")]
                if all(d):
                    print("draws", lab, s, [(x["sure"]["recall"], x["sure"]["precision"], x["sure"]["false_hints"]) for x in d])


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    for c in ("draws", "noex", "feats", "sweep", "export", "e2esample", "e2ecmp", "table"):
        s = sub.add_parser(c)
        s.add_argument("out")
        if c in ("draws", "noex", "feats"):
            s.add_argument("bin")
        s.add_argument("--seeds", default="1,2")
        s.add_argument("--weights", default="")
        s.add_argument("--file", default="")
        s.add_argument(
            "--extra",
            default="",
            help="more settings to score, as weights:sure:noex,...",
        )
        s.add_argument(
            "--family",
            default="",
            help='"" for the normal indexes, "x" for the indexes where half of the skills have no examples',
        )
    a = ap.parse_args()
    a.out = os.path.abspath(a.out)
    return globals()["cmd_" + a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
