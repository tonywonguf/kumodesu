#!/usr/bin/env python3
"""Offline A/B test of the ideas from other skill routers (epic c835e316).

Usage: ab_merge.py OUT_DIR [--arms ARM,ARM]

The script uses the arm indexes that prototype/bench/ab_build.sh makes in OUT_DIR.
For each arm, it runs `skv-rs dump` with SKV_DUMP_CANDS=1 on four prompt sets:
  s208  the 208 labeled prompts (dev and test halves)
  hold  the 110 synthetic holdout prompts
  real  the 40 real holdout prompts
  dict  the 71 dictation prompts
Then it computes the confidence of each skill in Python from the candidates of each part,
and scores the R1 hints: the sure tier (>= 0.6, at most 4) and the gray tier (0.15 to 0.6,
at most 3).

Calibration:
  stored  the weights in the index (weights_dev and weights_test cross-fit on s208)
  refit   new weights from the part candidates of s208 (cross-fit on s208, all of s208
          for the other sets)

Query-time ideas (applied in Python):
  name    a skill whose id has two words or more, and that the prompt names, gets
          confidence 0.95 (idea: hard triggers of eagle-eye, name evidence of hussi9)
  slash   as name, and also "/id" for each skill
  fuzzy   a prompt word that is not in the index gets its nearest index term
          (edit distance 1, or 2 for long words) added to the prompt (idea: fuzzy layer
          of eagle-eye)

The result goes to OUT_DIR/ab-result.json and OUT_DIR/ab-table.md.
"""

import json
import os
import re
import sqlite3
import statistics
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "prototype"))
from skv import core

DATA = Path(os.environ.get("SKV_DATA", Path.home() / ".local/share/skill-research"))
BIN = REPO / "crates/skv-rs/target/release/skv-rs"
# the R1 tier thresholds; SKV_AB_THI and SKV_AB_TLO change them for a test
T_HI = float(os.environ.get("SKV_AB_THI", "0.6"))
T_LO = float(os.environ.get("SKV_AB_TLO", "0.15"))
STOP_TEXT = (
    "a an the and or of to in on for with is are be this that it as at by from i you my me we "
    "can could would should do does did please want need like just so if then how what when "
    "which will have has had make get use using there here about into out up also some any all "
    "not no yes yeah okay ok go ahead kind sort thing things stuff really actually basically "
    "its im dont know think let lets see way now them they their our your"
)
STOP = frozenset(STOP_TEXT.split())


def read_jsonl(path):
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


def load_sets():
    """Return {set name: [prompt record]}, each record with id, prompt, gold, also_ok, split."""
    priv = DATA / "work/private"
    sets = {
        "s208": read_jsonl(priv / "prompts.jsonl"),
        "hold": read_jsonl(priv / "holdout.jsonl"),
    }
    labels = {r["id"]: r for r in read_jsonl(priv / "holdout_real_labels.jsonl")}
    real = []
    for r in read_jsonl(priv / "holdout_real.jsonl"):
        lab = labels[r["id"]]
        gold = [[n, *lab["alt"]] for n in lab["need"]]
        real.append(dict(r, gold=gold, also_ok=lab["alt"] + lab["maybe"]))
    sets["real"] = real
    sets["dict"] = read_jsonl(DATA / "sqlite/prompts-dict.jsonl")
    for name, rows in sets.items():
        for r in rows:
            r["key"] = f"{name}:{r['id']}"
            r.setdefault("also_ok", [])
    return sets


def stem(w):
    n = len(w)
    if n > 5 and w.endswith("ing"):
        return w[:-3]
    if n > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    if n > 4 and w.endswith("ed"):
        return w[:-2]
    if n > 3 and w.endswith("s") and not w.endswith("ss"):
        return w[:-1]
    return w


def lev(a, b, cap):
    """Edit distance of a and b, or cap + 1 when it is larger than cap."""
    if abs(len(a) - len(b)) > cap:
        return cap + 1
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        if min(cur) > cap:
            return cap + 1
        prev = cur
    return prev[-1]


def fuzzy_fix(prompt, vocab):
    """Add the nearest index term for each long prompt word that is not in the index."""
    add = []
    for w in set(re.findall(r"[a-z]+", prompt.lower())):
        if len(w) < 6 or w in STOP or stem(w) in vocab:
            continue
        cap = 2 if len(w) >= 9 else 1
        best = None
        for t, df in vocab.items():
            if t[0] != w[0] or abs(len(t) - len(w)) > cap:
                continue
            d = lev(stem(w), t, cap)
            if d <= cap and (best is None or (d, -df) < best[0]):
                best = ((d, -df), t)
        if best:
            add.append(best[1])
    return prompt + (" " + " ".join(sorted(add)) if add else "")


def dump(db, prompts, out):
    """Run skv-rs dump with the part candidates. Skip the run when the output exists."""
    if out.exists():
        return {r["id"]: r for r in read_jsonl(out)}
    src = out.with_suffix(".prompts.jsonl")
    with open(src, "w") as f:
        f.writelines(
            json.dumps({"id": r["key"], "prompt": r["prompt"]}) + "\n" for r in prompts
        )
    env = dict(os.environ, SKV_DUMP_CANDS="1", SKV_THREADS="2")
    cmd = ["nice", "-n", "19", str(BIN), "dump", "--db", str(db), "--prompts", str(src)]
    subprocess.run([*cmd, "--out", str(out)], env=env, check=True, capture_output=True)
    return {r["id"]: r for r in read_jsonl(out)}


def table_from(rec, w):
    """The best confidence of each skill over the parts of one prompt."""
    best = {}
    for part in rec["parts"]:
        for c in part["cands"]:
            p = core.confidence(c, w, "hybrid")
            if p > best.get(c["id"], 0.0):
                best[c["id"]] = p
    return best


def fit(rows_by_prompt, prompts):
    rows = []
    for p in prompts:
        g = {i for grp in p["gold"] for i in grp}
        ok = set(p["also_ok"])
        for part in rows_by_prompt[p["key"]]["parts"]:
            for c in part["cands"]:
                if c["id"] in ok and c["id"] not in g:
                    continue
                rows.append((c, 1.0 if c["id"] in g else 0.0))
    return core.fit_calibration(rows, "hybrid")


def weights_for(cal_kind, db, recs, sets):
    """Return a function: prompt record -> weights."""
    if cal_kind == "stored":
        cal = json.loads(
            sqlite3.connect(db)
            .execute("SELECT value FROM meta WHERE key='calibration'")
            .fetchone()[0]
        )["hybrid+ex"]
        w = {
            "dev": cal["weights_dev"],
            "test": cal["weights_test"],
            "all": cal["weights"],
        }
    else:
        s208 = sets["s208"]
        w = {
            "dev": fit(recs, [p for p in s208 if p["split"] == "dev"]),
            "test": fit(recs, [p for p in s208 if p["split"] == "test"]),
            "all": fit(recs, s208),
        }

    def pick(p):
        if p["key"].startswith("s208:"):
            return w["test" if p["split"] == "dev" else "dev"]
        return w["all"]

    return pick, w


def boost(table, prompt, ids, slash):
    low = " " + re.sub(r"[-_]", " ", prompt.lower()) + " "
    for i in ids:
        words = i.split("-")
        hit = len(words) >= 2 and f" {' '.join(words)} " in low
        if slash and re.search(rf"(^|\s)/{re.escape(i)}\b", prompt.lower()):
            hit = True
        if hit:
            table[i] = max(table.get(i, 0.0), 0.95)
    return table


def tiers(table):
    order = sorted(table.items(), key=lambda kv: (-kv[1], kv[0]))
    hi = [i for i, p in order if p >= T_HI][:4]
    lo = [i for i, p in order if T_LO <= p < T_HI][:3]
    return hi, lo


def score(prompts, hints_of):
    """Recall, precision and false hints of the sure tier and of sure + gray."""
    res = {}
    for tier in ("sure", "all"):
        need = got = nh = good = none_n = none_hit = 0
        for p in prompts:
            hi, lo = hints_of[p["key"]]
            h = hi if tier == "sure" else hi + lo
            ok = {i for g in p["gold"] for i in g} | set(p["also_ok"])
            if p["gold"]:
                for g in p["gold"]:
                    need += 1
                    got += any(i in h for i in g)
            else:
                none_n += 1
                none_hit += bool(h)
            nh += len(h)
            good += sum(1 for i in h if i in ok)
        res[tier] = {
            "recall": round(100 * got / max(need, 1), 1),
            "precision": round(100 * good / max(nh, 1), 1),
            "false_hint": round(100 * none_hit / max(none_n, 1), 1),
            "hints": round(nh / max(len(prompts), 1), 2),
        }
    return res


def covered(prompts, hints_of):
    """The set of (prompt, gold group number) that sure + gray covers."""
    out = set()
    for p in prompts:
        hi, lo = hints_of[p["key"]]
        for n, g in enumerate(p["gold"]):
            if any(i in hi + lo for i in g):
                out.add((p["key"], n))
    return out


def main():
    out = Path(sys.argv[1]).expanduser()
    arms_arg = (
        sys.argv[sys.argv.index("--arms") + 1].split(",")
        if "--arms" in sys.argv
        else None
    )
    sets = load_sets()
    allp = [p for rows in sets.values() for p in rows]
    base_db = out / "base.sqlite"
    vocab = dict(
        sqlite3.connect(base_db).execute(
            "SELECT term, count(*) FROM postings GROUP BY term"
        )
    )
    fz = [dict(p, prompt=fuzzy_fix(p["prompt"], vocab)) for p in allp]
    changed = sum(
        1 for a, b in zip(allp, fz, strict=True) if a["prompt"] != b["prompt"]
    )
    print(f"fuzzy: {changed} of {len(allp)} prompts get added terms", file=sys.stderr)
    index_arms = arms_arg or [p.stem for p in sorted(out.glob("*.sqlite"))]
    results = {}
    base_cov = {}
    for ia in index_arms:
        db = out / f"{ia}.sqlite"
        ids = [r[0] for r in sqlite3.connect(db).execute("SELECT id FROM skills")]
        variants = {"": allp}
        if ia in ("base", "body03"):
            variants["+fuzzy"] = fz
        for vname, prompts in variants.items():
            recs = dump(db, prompts, out / f"dump-{ia}{vname.replace('+', '-')}.jsonl")
            ms = [recs[p["key"]]["parts_ms"] for p in prompts]
            cals = ["stored", "refit"] if ia == "base" and not vname else ["refit"]
            for cal_kind in cals:
                pick, _ = weights_for(cal_kind, db, recs, sets)
                for post in ("", "+name", "+slash"):
                    arm = f"{ia}{vname}/{cal_kind}{post}"
                    hints_of = {}
                    for p in prompts:
                        t = table_from(recs[p["key"]], pick(p))
                        if post:
                            t = boost(t, p["prompt"], ids, post == "+slash")
                        hints_of[p["key"]] = tiers(t)
                    row = {"parts_ms_p50": round(statistics.median(ms), 1)}
                    for sname, rows in sets.items():
                        keys = {p["key"] for p in rows}
                        sub = [p for p in prompts if p["key"] in keys]
                        row[sname] = score(sub, hints_of)
                        cov = covered(sub, hints_of)
                        if arm == "base/stored":
                            base_cov[sname] = cov
                        row[sname]["won"] = len(cov - base_cov[sname])
                        row[sname]["lost"] = len(base_cov[sname] - cov)
                    results[arm] = row
                    print(
                        arm,
                        json.dumps({s: row[s]["all"]["recall"] for s in sets}),
                        file=sys.stderr,
                    )
    (out / "ab-result.json").write_text(json.dumps(results, indent=1) + "\n")
    lines = [
        "| Arm | s208 R | s208 P | hold R | hold P | real R | real P | dict R | dict P | none FH | won/lost | ms p50 |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for arm, row in results.items():
        cells = []
        for s in sets:
            cells += [str(row[s]["all"]["recall"]), str(row[s]["all"]["precision"])]
        fh = row["hold"]["all"]["false_hint"]
        wl = f"+{sum(row[s]['won'] for s in sets)}/-{sum(row[s]['lost'] for s in sets)}"
        lines.append(
            f"| {arm} | "
            + " | ".join(cells)
            + f" | {fh} | {wl} | {row['parts_ms_p50']} |"
        )
    (out / "ab-table.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
