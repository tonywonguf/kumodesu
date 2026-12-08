#!/usr/bin/env python3
"""Run SahilBachu/skill-issue on the Kumodesu prompts (head-to-head, task 448077d7).

Usage (in a venv that has skill-issue installed): h2h_skillissue_run.py CORPUS PROMPTS OUT

CORPUS is a folder of skill folders (each with SKILL.md). PROMPTS is a JSON-lines file with
id and prompt. The router uses its default configuration: bge-small vectors plus BM25 with RRF,
then the default gate ("auto": the fine-tuned gte cross-encoder on a GPU). OUT gets one JSON
line per prompt: the selected skills, the gated candidates with their probabilities, and the
times. Score the output with h2h_skillissue_score.py.
"""

import json
import sys
import time
from pathlib import Path

from skillissue.router import Router
from skillissue.skill import load_skill_dir


def main():
    corpus, prompts, out = (Path(a) for a in sys.argv[1:4])
    skills = [
        load_skill_dir(d)
        for d in sorted(corpus.iterdir())
        if (d / "SKILL.md").is_file()
    ]
    t0 = time.perf_counter()
    router = Router(skills=skills)
    router.route("warm up the models")
    print(
        f"{len(skills)} skills, gate {router.gate.name}, load {time.perf_counter() - t0:.1f} s",
        file=sys.stderr,
    )
    with open(prompts) as f, open(out, "w") as g:
        for line in f:
            r = json.loads(line)
            res = router.route(r["prompt"])
            rec = {
                "id": r["id"],
                "sel": [[c.skill.id, c.prob] for c in res.selected],
                "cands": [[c.skill.id, c.prob] for c in res.candidates],
                "threshold": res.threshold,
                "gate": res.gate,
                "ms": res.timings,
            }
            g.write(json.dumps(rec) + "\n")


if __name__ == "__main__":
    main()
