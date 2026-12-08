# 09. Merge test: ideas from other skill routers

Date: 2026-11-22. Task: epic c835e316. Prior-art report: `docs/08-prior-art.md`.

## 1. Result

No retrieval idea from the other projects makes the Kumodesu hints better. At equal precision, the current search (BM25 plus MiniLM vectors, fused with RRF, with the stored calibration) keeps the highest recall of all arms. One idea is merged: a repeat filter. The filter does not hint a skill that the session already loaded. It saves tokens and cannot remove a skill that is not in the context. The test does not include the trained models of skill-issue and superskillret. Those tests need a download and an install audit first (task 448077d7).

## 2. Method

The test is offline. It uses no Claude calls.

1. `prototype/bench/ab_build.sh` builds one SQLite index for each index arm. The build knobs are `SKV_BODY_W` (weight of the skill body in the BM25 field) and `SKV_BODY_CHUNKS` (number of body chunks to embed as vectors).
2. `prototype/bench/ab_merge.py` runs `skv-rs dump` on each index with `SKV_DUMP_CANDS=1`. The dump writes the candidates of each part of the prompt. The script then computes the confidence table in Python and applies the query-time ideas.
3. `prototype/bench/ab_sweep.py` moves the two tier thresholds of each arm. It finds the best recall at a precision that is not lower than the precision of the current version.
4. `prototype/bench/ab_gate.py` measures an index through the Rust search only. It compares the result with `docs/evidence/baseline-r1.json`.

The hints are the R1 hints of the hook: the sure tier (confidence 0.6 or more, at most 4) and the gray tier (0.15 to 0.6, at most 3). Recall is the share of needed skills that the hints cover. Precision is the share of hints that are correct or acceptable. The false-hint rate is the share of no-skill prompts that get a sure hint.

The four prompt sets:

| Set | Prompts | Source |
|---|---|---|
| s208 | 208 | Labeled prompts. Cross-fit: a dev prompt uses the weights fitted on the test half, and the reverse. |
| hold | 110 | Synthetic holdout prompts. No prompt was used for a fit. |
| real | 40 | Real prompts of the user, 9 needed skills. One skill is 11 points of recall. |
| dict | 71 | Prompts with dictation errors. |

## 3. Arms and sources

| Arm | Idea | Source |
|---|---|---|
| body03, body10 | Skill body text in the BM25 field, weight 0.3 or 1.0 | SkillRouter (arXiv 2603.22455): the full body is the decisive signal. skill-issue: BM25 on name, description and body. |
| chunk4 | Up to 4 body chunks of about 600 characters as extra vectors | SkillRouter. skill-issue (dense vectors of the skill text). |
| body03chunk4 | Both | As above |
| +name | A skill whose id of two words or more appears in the prompt gets confidence 0.95 | eagle-eye (L1 hard triggers). hussi9/skill-router (a winner needs a distinct token). |
| +slash | As +name, and also "/id" | eagle-eye, hussi9/skill-router |
| +fuzzy | A long prompt word that is not in the index gets its nearest index term (edit distance 1, or 2 for long words) | eagle-eye (L3 fuzzy layer) |
| refit | New calibration weights from the part candidates | Kumodesu (control for the index arms) |
| repeat filter | Do not hint a skill again in the same session | pandalabs-dev/skill-router (each skill once per session) |

## 4. Results with the default thresholds

Sure plus gray, recall (R) and precision (P) in percent. Won and lost count the needed skills that an arm covers and the current version does not, and the reverse. The full table is in `docs/evidence/ab-table.md`.

| Arm | s208 R | s208 P | hold R | real R | dict R | won/lost |
|---|---|---|---|---|---|---|
| base/stored (current) | 95.6 | 56.1 | 98.4 | 55.6 | 90.6 | +0/-0 |
| base/refit | 96.5 | 41.0 | 100.0 | 66.7 | 92.5 | +4/-0 |
| chunk4/refit | 96.5 | 41.7 | 100.0 | 77.8 | 92.5 | +5/-0 |
| body03/refit | 94.7 | 42.6 | 100.0 | 66.7 | 88.7 | +4/-4 |
| body10/refit | 93.9 | 43.4 | 100.0 | 66.7 | 88.7 | +4/-5 |
| body03chunk4/refit | 95.6 | 41.7 | 100.0 | 66.7 | 90.6 | +4/-2 |

The refit arms give more recall because they give more hints. Their precision is 13 to 15 points lower. Thus, section 5 compares the arms at equal precision. The +name, +slash and +fuzzy ideas changed no hint on any set. The names of the skills already give a high BM25 score. The dictation errors are sound errors, not spelling errors, so edit distance does not find them.

## 5. Results at equal precision

The sweep pools the four sets. Each arm must reach precision 55.7 or more, and a false-hint rate of 10.0 or less.

| Arm | Recall | Precision | False hints | Thresholds (sure/gray) |
|---|---|---|---|---|
| base/stored (current) | 93.8 | 55.7 | 9.0 | 0.60/0.15 |
| chunk4/stored | 93.8 | 55.7 | 7.7 | 0.65/0.15 |
| chunk4/refit | 92.1 | 62.1 | 9.0 | 0.65/0.30 |
| base/refit | 91.2 | 61.5 | 9.9 | 0.60/0.30 |
| body03chunk4/refit | 89.6 | 57.9 | 6.8 | 0.65/0.30 |
| body03/refit | 88.3 | 58.2 | 9.9 | 0.60/0.30 |
| body03/stored | 87.1 | 62.1 | 7.2 | 0.50/0.15 |
| body10/refit | 86.7 | 59.0 | 7.7 | 0.65/0.30 |
| body10/stored | 85.0 | 55.8 | 9.9 | 0.55/0.20 |

No arm has a higher recall than the current version. The chunk4 arm has the same recall with fewer false hints. The gate rejects it on the real set: the real precision falls from 30.8 to 29.6, because of one more wrong hint. The body text in BM25 decreases recall by 6 to 9 points. The result differs from SkillRouter. A possible cause: Kumodesu already indexes example prompts and the headings of each skill, and the body adds common words that match many prompts.

## 6. What is merged

1. The repeat filter, `SKV_REPEAT` in `crates/skv-rs/src/main.rs`. The default is `loaded`: the hook does not hint a skill that this session already loaded with the Skill tool or with Read. `hinted` also drops a skill that an earlier prompt hinted. `off` turns the filter off. The test is `prototype/bench/repeat_test.sh`. The filter needs the PostToolUse hook `skv-rs log-load`. Without that hook, the filter has no data and changes nothing.
2. The build knobs `SKV_BODY_W` and `SKV_BODY_CHUNKS`. Both are 0 by default, so the default index does not change. The knob values are part of the content hash, so a change of a knob builds the index again.
3. `SKV_DUMP_CANDS=1` for `skv-rs dump`, for the A/B scripts.

## 7. Regression gate

`prototype/bench/ab_gate.py DB --out RESULT.json --base docs/evidence/baseline-r1.json` fails when one set has:

1. A lower recall of sure plus gray.
2. A precision of sure plus gray that is more than 1 point lower.
3. A false-hint rate of the sure tier that is more than 1 point higher.

Gate runs on 2026-11-22:

| Index | Result |
|---|---|
| base, built by the merged code | baseline |
| tony.sqlite, built by the old code | PASS (identical numbers) |
| chunk4 | FAIL (real precision) |
| chunk4 with sure threshold 0.65 | FAIL (real precision) |

Run the gate after each change to the search, the index build or the calibration.

## 8. Limits

1. The real set has only 9 needed skills. One skill changes the real recall by 11 points.
2. The test is offline. The end-to-end recall of Claude Code with the hook is in `docs/06-e2e-ab.md`. The merged change does not change the hints of a first prompt, so those numbers stay valid.
3. The trained gate of skill-issue (a 150M gte model) is tested in `docs/10-head-to-head.md`. The SkillRet embedder of superskillret is not tested.
4. Project-file signals (hussi9/skill-router, pandalabs-dev/skill-router) are not tested, because the prompt sets have no project folder.
