# Calibration and thresholds of the R1 hook at 162 to 3,000 skills

Date: 2026-11-23. Taskhive tasks 233d1c84 (new weights on a large index) and e6347b4a (a sure threshold of 0.7 for skills with no example prompts). Main model of the end-to-end test: Claude Haiku.

## 1. Result

New weights and new thresholds do not give a better result for the user. In the offline search, two candidates increase the precision of the sure hints at 3,000 skills by 4 to 15 points. In the end-to-end test with Haiku, the two candidates change only the precision of the loads, by about 3.5 points (3 loads of added skills in 133 sessions, against 5 or 6). Recall and false loads stay in the range of the run-to-run noise of Haiku.

The largest effect in this test is not a weight or a threshold. A skill that has example prompts gets a hint for about 81% of its prompts. A skill with no example prompts gets a hint for about 35% of its prompts. No threshold closes this gap.

End-to-end result at 3,000 skills, 133 prompts, the same prompts for each arm:

| Arm | Setting | Recall | Precision | False loads | Loads of added skills | First request, tokens |
|---|---|---|---|---|---|---|
| R1 | Current: old weights, sure 0.6 | 80.0 | 88.5 | 3.5 | 6 | 27,435 |
| R1b | The same as R1, a second run (A/A) | 78.8 | 88.3 | 3.5 | 5 | 27,465 |
| R1N | Old weights, sure 0.6, no-example sure 0.7 | 77.6 | 91.9 | 3.5 | 3 | 27,511 |
| R1C | Pooled weights, sure 0.55, no-example sure 0.6 | 77.6 | 91.7 | 3.5 | 3 | 27,415 |

Paired bootstrap, 95% interval of the change against R1 (percentage points):

| Arm | Recall change | False-load change |
|---|---|---|
| R1b (no change in the setting) | -6.5 to +3.9 | 0.0 to 0.0 |
| R1N | -7.1 to +2.2 | 0.0 to 0.0 |
| R1C | -6.1 to 0.0 | 0.0 to 0.0 |

R1 and R1N gave the same sure hints for Tony's skills on all 133 prompts. Thus the recall difference between R1 and R1N comes only from Haiku, not from the hook. The A/A run R1b shows the same size of difference.

Recommendation: keep the current setting (old weights, sure threshold 0.6, the same threshold for skills with no example prompts). Do not use the no-example threshold of 0.7. Put the effort into example prompts: give each skill example prompts when it is installed. Section 7 gives the reasons.

## 2. Terms

| Term | Meaning |
|---|---|
| Sure hint | A hint that tells the model to load the skill. The confidence of the skill is at the sure threshold or more. At most 4. |
| Possible hint | A hint that tells the model to load the skill only if it clearly fits. Confidence from 0.15 to less than the sure threshold. At most 3. |
| Confidence | The output of a logistic regression over 10 features of a search candidate (vector similarity, BM25, ranks, prompt length). The weights of the regression are the calibration. |
| Example prompts | Prompts that a user can type for a skill. The index keeps their vectors next to the vector of the skill text. Only Tony's 162 skills have them. |
| No-example threshold | A separate sure threshold for skills with no example prompts (`SKV_THRESHOLD_NOEX`). |
| Recall | The percentage of the needed skills that got a sure hint (offline) or that the model loaded (end to end). |
| Precision (strict) | The percentage of hints or loads that are correct. A hint for an added skill counts as wrong. |
| False hints, false loads | The percentage of prompts that need no skill and get a hint or a load. |
| Cross-fitting | The prompts are in two halves. Weights fit on one half score the other half. No prompt is scored with weights that saw it. |

## 3. What changed in skv-rs

1. The index records for each skill if it has example prompts (`has_ex` in `db.rs`).
2. The hook reads an optional no-example sure threshold, `SKV_THRESHOLD_NOEX`. If the variable is not set, the value is the same as `SKV_THRESHOLD`. Thus the current behavior does not change.
3. The confidence can use an 11th weight for the example flag. The current calibration has 10 weights, so this weight is not used.
4. The new command `skv-rs feats` writes the search candidates and their features for each prompt and each prompt part. With this file, `prototype/bench/calib_sweep.py` calculates the hints of the hook for each set of weights and thresholds, with no new hook process.

The model of the hook in Python gives the same sure hints and possible hints as the real hook. Measured: 208 of 208 prompts at 162 and at 3,000 skills (current setting), and 52 of 52 prompts for each candidate setting (`calib_parity.py`).

## 4. The test data

| Set | Prompts | Use |
|---|---|---|
| Core | 208 (dev and test halves) | Fit and tune, cross-fitted |
| Generated | 636: 3 prompts for each of the 162 skills (direct, paraphrase, buried in a long message) and 150 prompts that need no skill. Sonnet wrote them (`gen_scale_prompts.py`). | Fit and tune, cross-fitted. The halves are made by skill, so all prompts of a skill are in the same half. |
| Holdout | 110 (70 synthetic, 40 real) | Score only |
| Dictation | 71 (voice-style prompts) | Score only |

Indexes:

| Family | Indexes | Example prompts |
|---|---|---|
| Normal | 162, 500, 1,200, 3,000 skills, plus 2 more random draws of the added skills at 3,000 | All 162 skills of Tony |
| Half-example ("x") | 162, 500, 1,200, 3,000 skills | Only 91 of Tony's skills. 71 skills, chosen by a stable hash of the name, have no example prompts. |

The half-example family is necessary. In the normal family, all labeled skills have example prompts and no added skill has a label. Thus, in the normal family, a high no-example threshold seems to cost nothing. In real use, it hides each new skill that has no example prompts. The half-example family measures this cost: recall for the 71 skills with no example prompts.

## 5. What was tried

Weights:

| Name | Fit on |
|---|---|
| old | The current calibration, fit at 162 skills |
| refit | Each index separately, core plus generated prompts |
| pooled-core | All four sizes together, core prompts only |
| pooled | All four sizes together, core plus generated prompts |
| +ex variants | The same, with the 11th weight for the example flag |

Thresholds: sure from 0.30 to 0.90 in steps of 0.05. No-example sure from the sure value to 0.90. Possible-hint threshold 0.1, 0.15, 0.2 and 0.3 for the best settings. In total, 7 weight sets and about 90 threshold pairs each, at 4 sizes, in each family.

The selection rule was written before the sweep. The targets come from the current setting at 162 skills (false hints 4.2, precision 82.3 on the tune data). "Strict": at each size, false hints at the target or less and precision at the target or more. "Loose": 5 points more false hints and 10 points less precision are permitted. In each rule, the setting with the highest recall at its worst size wins.

Two errors in the first sweep were found and corrected:

1. The baseline used a no-example threshold of 1.01. This hid all added skills. The correct baseline is 0.6 for all skills.
2. The generated prompts were put in halves with the same hash that chose the skills without example prompts. One half had only skills with example prompts. The "+ex" weights then learned "no examples means wrong" and recall fell to 2.5. A different hash corrected this.

## 6. Offline results

Values: recall, precision, false hints. In the half-example family, recall is "all / skills with no example prompts". A is the current setting. B is the old weights with a no-example threshold of 0.7. C is the pooled weights with sure 0.55 and no-example 0.6.

Holdout (110 prompts, score only):

| Family | Setting | 162 | 500 | 1,200 | 3,000 |
|---|---|---|---|---|---|
| Normal | A | 89.1, 88.6, 12.5 | 89.1, 84.7, 14.3 | 87.5, 82.4, 16.1 | 87.5, 74.4, 19.6 |
| Normal | B | 89.1, 88.6, 12.5 | 89.1, 84.7, 14.3 | 87.5, 83.6, 16.1 | 87.5, 78.2, 19.6 |
| Normal | C | 87.5, 86.6, 14.3 | 85.9, 82.6, 16.1 | 84.4, 83.8, 17.9 | 84.4, 84.1, 17.9 |
| Half-example | A | 78.1/55.0, 85.5, 8.9 | 79.7/55.0, 83.3, 10.7 | 79.7/60.0, 80.6, 12.5 | 79.7/60.0, 72.7, 17.9 |
| Half-example | B | 78.1/55.0, 86.9, 7.1 | 79.7/55.0, 87.3, 7.1 | 78.1/55.0, 82.8, 10.7 | 76.6/55.0, 76.8, 14.3 |
| Half-example | C | 75.0/55.0, 86.2, 8.9 | 75.0/55.0, 87.7, 7.1 | 76.6/55.0, 85.0, 10.7 | 73.4/55.0, 87.3, 8.9 |

Dictation (71 prompts, score only):

| Family | Setting | 162 | 500 | 1,200 | 3,000 |
|---|---|---|---|---|---|
| Normal | A | 62.3, 94.6, 3.8 | 62.3, 89.7, 7.7 | 64.2, 87.8, 7.7 | 64.2, 78.3, 15.4 |
| Normal | B | 62.3, 94.6, 3.8 | 62.3, 92.1, 7.7 | 64.2, 90.0, 7.7 | 64.2, 81.8, 11.5 |
| Normal | C | 66.0, 94.7, 3.8 | 67.9, 90.2, 11.5 | 67.9, 90.2, 11.5 | 64.2, 83.3, 15.4 |
| Half-example | A | 47.2/18.5, 93.1, 3.8 | 49.1/22.2, 93.3, 7.7 | 52.8/25.9, 88.2, 7.7 | 54.7/25.9, 77.5, 15.4 |
| Half-example | B | 43.4/11.1, 92.6, 3.8 | 45.3/14.8, 92.9, 7.7 | 50.9/22.2, 87.9, 7.7 | 52.8/22.2, 83.3, 11.5 |
| Half-example | C | 45.3/18.5, 92.6, 3.8 | 47.2/22.2, 90.0, 7.7 | 49.1/22.2, 90.3, 7.7 | 50.9/25.9, 90.6, 3.8 |

Core prompts (208, cross-fitted), normal family:

| Setting | 162 | 500 | 1,200 | 3,000 |
|---|---|---|---|---|
| A | 80.7, 89.9, 6.4 | 80.7, 80.5, 11.9 | 79.8, 75.6, 14.7 | 78.9, 70.1, 17.4 |
| B | 80.7, 89.9, 6.4 | 80.7, 80.5, 11.9 | 79.8, 78.0, 13.8 | 78.9, 72.2, 16.5 |
| C | 80.7, 82.8, 14.7 | 82.5, 79.7, 18.3 | 79.8, 77.9, 16.5 | 78.1, 73.2, 18.3 |

Cost of the no-example threshold, half-example family at 3,000 skills, old weights, sure 0.6, core plus generated prompts. Values: recall of all skills, recall of skills with no example prompts, precision, false hints.

| No-example sure | Recall | Recall, no examples | Precision | False hints |
|---|---|---|---|---|
| 0.60 (current) | 60.8 | 35.6 | 62.9 | 10.0 |
| 0.70 | 57.8 | 28.7 | 67.0 | 7.3 |
| 0.80 | 55.0 | 22.2 | 70.9 | 5.4 |
| 0.90 | 51.5 | 14.2 | 72.9 | 4.6 |

Variance: the three random draws of the added skills at 3,000 give values within 2 points of each other for each setting (for example, A on the holdout: precision 74.4, 76.2 and 73.2 at the same recall of 87.5).

What the offline results show:

1. The old weights stay good up to 3,000 skills. Weights fit on the large indexes do not give more recall at the same precision.
2. A large part of the decrease of precision at scale comes from hints for added skills. These skills have no example prompts. A no-example threshold of 0.7 removes about half of these hints, but it also removes correct hints for new skills.
3. C gets its precision gain at 3,000 skills, but it is worse at 162 skills on the core prompts (false hints 14.7 against 6.4). Most of its training rows come from the generated prompts, and it fits their style.
4. The "+ex" weights are not usable. On the normal indexes, the example flag means "this is a skill of Tony", and the weights learn that.

## 7. Why the recommendation is "no change"

1. End to end, no candidate decreases false loads (3.5 for each arm). Haiku already ignores most wrong hints.
2. The recall differences between the arms are the same size as the difference between two runs of the same arm.
3. The gain is about 3 fewer loads of added skills in 133 sessions, at 3,000 skills. At Tony's real size of 162 skills, B gives the same hints as A, and C gives more false hints.
4. B costs future skills: a new skill with no example prompts gets a hint for 29% of its prompts instead of 36%.
5. A change to the weights makes a second calibration to maintain. The data does not show a benefit that pays for it.

What gives a real improvement: example prompts. A skill with example prompts gets about 81% recall, a skill without them about 35%. Thus the next step is to make example prompts for each skill when it is installed (a model writes 5 to 10 prompts from the skill text), and to measure the effect with the half-example indexes of this test.

## 8. How to do the test again

All commands use nice 10 and 3 threads. OUT is the folder of `scale_rs.py` (corpus folders and indexes from `docs/09-scale-test.md`). BIN is a release build of skv-rs.

```sh
P=prototype/bench
$P/gen_scale_prompts.py ~/.local/share/skill-research/work/private/gen_scale.jsonl --jobs 3
$P/calib_sweep.py draws OUT BIN --seeds 1,2
$P/calib_sweep.py noex OUT BIN
$P/calib_sweep.py feats OUT BIN
$P/calib_sweep.py sweep OUT --extra old:0.6:0.7,pooled:0.55:0.6
$P/calib_sweep.py sweep OUT --family x --extra old:0.6:0.7,pooled:0.55:0.6
$P/calib_sweep.py table OUT
$P/calib_parity.py OUT DB CAL --bin BIN --sure 0.55 --noex 0.6
$P/calib_sweep.py e2esample OUT
SKV_WORK=OUT/e2e $P/run_e2e.py run --arms R1N --model haiku --prompts OUT/e2e-sample2.jsonl --jobs 3
$P/calib_sweep.py e2ecmp OUT
```

Results: `prototype/results/calib-sweep.json`, `calib-sweepx.json`, `calib-e2e.json`.

## 9. Limits

1. The generated prompts come from Sonnet. They have a style that differs from real prompts. The holdout and dictation sets are the real test.
2. Strict precision counts each hint for an added skill as wrong. Some of these hints fit. In the scale test, a Haiku judge found 79.9% precision where the strict value was 71.7%. At 3,000 skills, 9% to 13% of the hints of A go to added skills, 4% to 11% for B and 6% to 12% for C. Thus strict precision is too low by some points for all three settings, and most for A.
3. The end-to-end sample has 133 prompts. It can find a change of about 7 points in recall. It cannot find smaller changes.
4. The added skills are stubs from public libraries. A real library of 3,000 skills can have more skills that are near to Tony's skills.
