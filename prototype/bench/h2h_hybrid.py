#!/usr/bin/env python3
"""Hybrid test: the Kumodesu R1 hints, changed by the skill-issue gate probabilities.

Usage: h2h_hybrid.py AB_DIR SKILLISSUE.jsonl RESULT.json

AB_DIR holds base.sqlite and dump-base.jsonl from ab_merge.py. SKILLISSUE.jsonl is the output of
h2h_skillissue_run.py on the same prompts. A skill that is not in the 40 gated candidates of
skill-issue has the probability 0.

Arms:
  kumodesu         the R1 hints (sure and gray), stored calibration
  veto-V           remove each Kumodesu hint with a gate probability below V
  promote          add the skills that skill-issue selects to the sure tier
  veto-V+promote   both
  gray-veto-V      remove only gray hints with a gate probability below V
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ab_merge as m


def main():
    ab = Path(sys.argv[1]).expanduser()
    si = {r["id"]: r for r in m.read_jsonl(sys.argv[2])}
    sets = m.load_sets()
    recs = m.dump(ab / "base.sqlite", [], ab / "dump-base.jsonl")
    pick, _ = m.weights_for("stored", ab / "base.sqlite", recs, sets)
    allp = [p for rows in sets.values() for p in rows]
    base = {p["key"]: m.tiers(m.table_from(recs[p["key"]], pick(p))) for p in allp}
    prob = {k: dict(r["cands"]) for k, r in si.items()}
    sel = {k: [i for i, _ in r["sel"]] for k, r in si.items()}

    def veto(k, hs, v):
        return [i for i in hs if prob[k].get(i, 0.0) >= v]

    arms = {"kumodesu": base}
    arms["promote"] = {
        k: (hi + [i for i in sel[k] if i not in hi], [i for i in lo if i not in sel[k]])
        for k, (hi, lo) in base.items()
    }
    for v in (0.02, 0.05, 0.1, 0.2, 0.37):
        arms[f"veto-{v}"] = {
            k: (veto(k, hi, v), veto(k, lo, v)) for k, (hi, lo) in base.items()
        }
        arms[f"gray-veto-{v}"] = {
            k: (hi, veto(k, lo, v)) for k, (hi, lo) in base.items()
        }
        arms[f"veto-{v}+promote"] = {
            k: (
                veto(k, hi, v) + [i for i in sel[k] if i not in hi],
                [i for i in veto(k, lo, v) if i not in sel[k]],
            )
            for k, (hi, lo) in base.items()
        }
    res = {}
    for arm, hints_of in arms.items():
        res[arm] = {name: m.score(rows, hints_of) for name, rows in sets.items()}
        pooled = m.score(allp, hints_of)
        res[arm]["pooled"] = pooled
        print(
            "{:22s} all R/P {:5.1f}/{:5.1f}  sure R/P/FH {:5.1f}/{:5.1f}/{:5.1f}  real all R/P {}".format(
                arm,
                pooled["all"]["recall"],
                pooled["all"]["precision"],
                pooled["sure"]["recall"],
                pooled["sure"]["precision"],
                pooled["sure"]["false_hint"],
                "{}/{}".format(
                    res[arm]["real"]["all"]["recall"],
                    res[arm]["real"]["all"]["precision"],
                ),
            )
        )
    Path(sys.argv[3]).write_text(json.dumps(res, indent=1) + "\n")


if __name__ == "__main__":
    main()
