# 10. Head-to-head test: Kumodesu, hussi9/skill-router and skill-issue

Date: 2026-11-23. Task: 448077d7 (epic c835e316). The merge test of single ideas is in `docs/09-merge-ab.md`.

## 1. Result

Kumodesu keeps the highest recall of the three routers. Recall is the share of needed skills that the hints cover. skill-issue gives fewer and more correct hints, but it finds fewer needed skills. Its gate model also needs 1.6 s for each prompt on a GPU. The hook limit of Kumodesu is 150 ms. The hussi9/skill-router matcher is fast, but its recall is much lower.

A hybrid test used the skill-issue gate to remove weak Kumodesu hints. Each hybrid arm increased precision and decreased recall. No arm kept the recall of Kumodesu. Thus, no part of the two routers is merged. The rule "Kumodesu never regresses" means that recall must not decrease.

## 2. Method

The test is offline. It uses no Claude calls. Each router got the same 162 skills and the same 429 prompts in the four sets of `docs/09-merge-ab.md` (s208, hold, real, dict). The scores use the same function, `score()` in `prototype/bench/ab_merge.py`.

1. Kumodesu: the R1 hints of the current hook (sure tier and gray tier, stored calibration).
2. hussi9/skill-router: `prototype/bench/h2h_hussi9.py` imports `scripts/index_match.py` from the repository. The matcher got the description, the when_to_use text, the example prompts and the terms of each skill. The test did not run the LLM tie-break of the project.
3. skill-issue: `prototype/bench/h2h_skillissue_run.py` ran the default `Router` on a laptop with a GTX 1660 Ti GPU (CUDA 12.4). The default is bge-small vectors plus BM25, fused with RRF to 40 candidates, then the fine-tuned gte cross-encoder gate (threshold 0.37, at most 3 skills). `prototype/bench/h2h_skillissue_score.py` scored the output.
4. Hybrid: `prototype/bench/h2h_hybrid.py` changed the Kumodesu hints with the gate probabilities of skill-issue.

The install audit of skill-issue came before the install: the daemon listens only on localhost, the model files have pinned sha256 values, and the code sends no telemetry. The packages went into a venv on that laptop, not on the desktop.

## 3. Results of the sure tier

Each router gives one list of hints for each prompt. The Kumodesu sure tier is the nearest equal to it. R is recall, P is precision, and FH is the false-hint rate (the share of prompts without a needed skill that get a hint). All values are percent.

| Router | s208 R / P / FH | hold R / P / FH | real R / P / FH | dict R / P / FH |
|---|---|---|---|---|
| Kumodesu sure | 80.7 / 89.9 / 6.4 | 89.1 / 88.6 / 12.5 | 22.2 / 28.6 / 16.1 | 62.3 / 94.4 / 3.8 |
| skill-issue | 71.9 / 77.5 / 9.2 | 84.4 / 86.6 / 1.8 | 33.3 / 100.0 / 0.0 | 52.8 / 94.3 / 3.8 |
| hussi9 high | 44.7 / 79.4 / 13.8 | 43.8 / 82.4 / 10.7 | 22.2 / 50.0 / 6.5 | 35.8 / 95.2 / 7.7 |
| hussi9 high or low | 73.7 / 45.5 / 92.7 | 76.6 / 47.2 / 96.4 | 44.4 / 12.8 / 96.8 | 66.0 / 55.1 / 92.3 |

Kumodesu has the highest recall on s208, hold and dict. skill-issue has the best result on the real set, but the difference is one skill of 9. skill-issue also has far fewer false hints on the hold set.

## 4. Results of the full hint list

The hook of Kumodesu also gives a gray tier. The table compares it with the first 3 candidates of the other routers. This is an upper bound for a list of hints.

| Router | s208 R / P | hold R / P | real R / P | dict R / P |
|---|---|---|---|---|
| Kumodesu sure and gray | 95.6 / 56.1 | 98.4 / 52.6 | 55.6 / 30.8 | 90.6 / 67.9 |
| skill-issue top 3 | 85.1 / 19.1 | 92.2 / 23.3 | 55.6 / 7.5 | 83.0 / 25.8 |
| hussi9 top 3 | 93.9 / 23.3 | 96.9 / 26.7 | 55.6 / 7.8 | 88.7 / 29.2 |

Kumodesu has a higher recall and a precision that is 2 to 4 times higher on each set.

## 5. Hybrid results

The four sets are pooled. "Veto V" removes each Kumodesu hint that has a gate probability lower than V. "Promote" adds the skills that skill-issue selects to the sure tier. The full data is in `docs/evidence/h2h-hybrid.json`.

| Arm | Recall, all | Precision, all | Sure recall | Sure precision | Sure FH | Real recall |
|---|---|---|---|---|---|---|
| Kumodesu (current) | 93.8 | 55.7 | 76.7 | 88.3 | 9.0 | 55.6 |
| promote | 93.8 | 53.3 | 82.9 | 79.3 | 13.1 | 55.6 |
| veto 0.02 | 87.1 | 73.3 | 73.3 | 92.6 | 5.0 | 44.4 |
| veto 0.05 | 81.7 | 79.1 | 71.2 | 93.8 | 3.6 | 33.3 |
| veto 0.37 | 69.6 | 89.0 | 62.5 | 96.9 | 1.4 | 33.3 |
| gray veto 0.02 | 90.4 | 71.7 | 76.7 | 88.3 | 9.0 | 44.4 |

The gate removes wrong hints, but it also removes correct hints. The smallest veto (0.02) loses 6.7 points of recall and one of the 9 real skills. "Promote" keeps the recall and decreases the precision. A miss costs more than an extra hint: Claude Code can ignore a wrong hint, but it cannot load a skill that it does not know about. Thus, the current Kumodesu hints stay.

## 6. Time for each prompt

| Router | p50 | p95 | Hardware |
|---|---|---|---|
| Kumodesu hook | 19 ms | 113 ms | Desktop CPU, warm daemon (`docs/06-e2e-ab.md`) |
| hussi9 matcher | 1.8 ms | not measured | Desktop CPU |
| skill-issue router | 1,633 ms | 3,239 ms | GTX 1660 Ti GPU |

The skill-issue project reports 282 ms at p50 on its own GPU laptop. The GPU of the test laptop is older, and the gate scores all 40 candidates. The desktop of the user has no GPU for this model.

## 7. Limits

1. The skill-issue gate was trained on other skills. A gate that is trained on the Kumodesu skills can give a better result. That test needs training data and a GPU.
2. The real set has 9 needed skills. One skill changes the real recall by 11 points.
3. The hussi9 LLM tie-break did not run. The "high or low" row is an upper bound for it.
4. The test is offline. It does not measure which skills Claude Code loads after a hint.
