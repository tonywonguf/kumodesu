# End-to-end A/B test of the Rust hook

Date: 2026-11-22. Taskhive task 24347441. Main model: Claude Haiku.

Update of 2026-11-23 (task 0601aafc): `docs/13-eval-fixes.md` has newer tests, and two statements of this document changed. The first statement is the difference of approximately 3,100 tokens between R6 and R1. It is an error of the method, because the runs of the two arms were on different days. In one batch, the difference is 31 to 39 tokens. The second statement is the best setup. The default arm of the installer is R7, and `docs/13-eval-fixes.md`, section 3, describes it.

## 1. Short answer

Update of 2026-11-23 (task 630c9016): the best setup is now arm R6. R6 has no skills in the native skill list. A `UserPromptSubmit` hook asks the warm `skv-rs` daemon which skills fit the prompt. The hook gives two tiers of hints: sure hints (confidence 0.4 or more) and possible hints (0.1 to 0.4). The text of the possible tier tells the model to load each skill that could help. Section 3.1 gives the details. R1 (sure 0.6, possible 0.15, strict text) was the best arm of the first test.

| Prompt set | R6 recall | R1 recall | Judge (B3) recall | Native list (A0) recall |
|---|---|---|---|---|
| 208 labeled prompts | 92.1 | 88.6 | 97.4 | 36.8 |
| Holdout, 110 new prompts | 96.9 | 89.1 | not run on all 110 | not run on all 110 |
| Holdout, 68 prompts that all arms ran | 96.6 | 93.1 | 96.6 | 56.9 |
| 71 prompts with dictation errors | 86.8 | 77.4 | 98.1 | 22.6 |

R6 has more false loads than R1: 4.6 against 1.8 on the 208 prompts, 5.4 against 1.8 on the holdout, and 3.8 against 0.0 on the dictation prompts. R6 adds 4,331 tokens to the first request. R1 adds 1,244 tokens. The hook p95 of R6 is 125 to 145 ms.

The first results of R1 follow.

| Prompt set | R1 recall | Native list (A0) recall |
|---|---|---|
| 208 labeled prompts | 88.6 | 36.8 |
| Holdout, 110 new prompts | 89.1 | not run on all 110 |
| Holdout, 68 prompts that all arms ran | 93.1 | 56.9 |
| 71 prompts with dictation errors | 77.4 | 22.6 |

R1 adds 1,244 tokens to the first request. The native list adds 20,689 tokens. The hook adds 19 ms at p50 and 113 ms at p95 on the 208 prompts.

The judge arm B3 has the highest recall (97.4, 96.6 and 98.1). But B3 calls a model in the hook and adds 2.5 to 3.4 s at p50 to each prompt. This is more than the limit of 150 ms. Thus B3 stays a comparison arm.

## 2. The arms

All arms ran in headless Claude Code sessions (`claude -p`) with the same tools, at most 3 turns, and only the project settings of the arm folder.

| Arm | Native skill list | Hook |
|---|---|---|
| A0 | All 162 skills | None |
| A3 | 11 core skills and the router skills | Python hook, one tier |
| B2 | None | Python hook, two tiers, same settings as R1 |
| B3 | None | Python hook with a Haiku judge |
| R1 | None | `skv-rs` daemon, best clause, sure 0.6, possible 0.15 |
| R2 | None | `skv-rs` BM25 only, no model, no daemon, confidence 0.3 |
| R3 | The 11 core skills of A3 | Same hook as R1 |

The results for A0, A3, B2 and B3 come from task 228f118a. R1, R2 and R3 are new. The prompts of the dev half use the calibration weights of the test half, and the reverse. The holdout prompts use the weights from all 208 prompts.

## 3. Results on the 208 labeled prompts

Recall is the share of needed skills that the model loaded. Precision is the share of loaded skills that were correct. A false load is a load on a prompt that needs no skill.

| Arm | Recall | Precision | False loads | Added tokens | Session seconds | Hook ms, p50 and p95 |
|---|---|---|---|---|---|---|
| A0 | 36.8 | 97.7 | 0.0 | 20,689 | 8.8 | none |
| A3 | 83.3 | 96.2 | 3.7 | 3,030 | 10.0 | 287 and 688 |
| B2 | 85.1 | 96.3 | 1.8 | 273 | 9.8 | 274 and 504 |
| B3 | 97.4 | 96.6 | 3.7 | 251 | 11.1 | 2,506 and 4,536 |
| R1 | 88.6 | 96.5 | 1.8 | 1,244 | 8.6 | 19 and 113 |
| R2 | 82.5 | 95.5 | 3.7 | 1,222 | 8.7 | 6 and 23 |
| R3 | 86.8 | 94.7 | 3.7 | 3,122 | 8.4 | 13 and 119 |

R1 and B2 use the same search. R1 has 3.5 points more recall, and its hook is 4 times faster at p95. The cause of the recall difference is not known. One possible cause is the new text of the possible tier, which now gives the SKILL.md path for Read.

Recall by prompt type:

| Arm | Direct (30) | Paraphrase (40) | Multi-skill (15) | Real prompts of Tony (14) |
|---|---|---|---|---|
| A0 | 53.3 | 42.5 | 10.0 | 42.9 |
| B3 | 100.0 | 97.5 | 100.0 | 85.7 |
| R1 | 100.0 | 95.0 | 83.3 | 57.1 |
| R2 | 100.0 | 92.5 | 70.0 | 42.9 |
| R3 | 100.0 | 92.5 | 80.0 | 57.1 |

The real prompts are the largest gap between R1 and the judge.

### 3.1 Lower thresholds and the text of the possible tier (task 630c9016)

Tony said that recall is more important than precision here. A false load costs some tokens. A missed skill costs the quality of the work. Thus three more arms test more recall:

| Arm | Sure | Possible | Possible text | Recall | Precision | False loads | Added tokens | Hook ms p95 |
|---|---|---|---|---|---|---|---|---|
| R1 | 0.6 | 0.15 | "load one with Read only if it clearly fits" | 88.6 | 96.5 | 1.8 | 1,244 | 113 |
| R4 | 0.4 | 0.1 | as R1 | 90.3 | 96.6 | 2.8 | 4,360 | 124 |
| R5 | 0.3 | 0.1 | as R1 | 88.6 | 94.0 | 4.6 | 4,329 | 130 |
| R6 | 0.4 | 0.1 | "Load each one that could help with this task" | 92.1 | 94.4 | 4.6 | 4,331 | 126 |

Where the 114 needed skills are lost:

| Arm | Loaded | Sure hint, not loaded | Possible hint, not loaded | Never shown |
|---|---|---|---|---|
| R1 | 101 | 1 | 7 | 5 |
| R4 | 102 | 2 | 4 | 5 |
| R6 | 105 | 2 | 2 | 5 |

Findings:

1. Lower thresholds alone give little. R5 shows more hints than R4, but the model loads fewer of them.
2. The text of the possible tier is the lever that works. R6 loads 6 of the 7 possible hints that R1 did not load. Recall goes up by 3.5 points.
3. The cost of R6 is about 3,100 more tokens and 2.8 more points of false loads. On the real prompts of Tony, false loads go from 3.7 to 9.3.
4. 5 needed skills are never shown, at all settings. Only a better search or a judge can find them.

## 4. Results on the holdout prompts

The 110 holdout prompts were not used for calibration. A0 and B3 ran on 68 of them in task 228f118a.

| Arm | Recall, all 110 | Precision, all 110 | False loads, all 110 | Recall, 68 shared | False loads, 68 shared | Hook ms p95 |
|---|---|---|---|---|---|---|
| A0 | not run | not run | not run | 56.9 | 0.0 | none |
| B3 | not run | not run | not run | 96.6 | 0.0 | 6,608 |
| R1 | 89.1 | 98.4 | 1.8 | 93.1 | 0.0 | 163 |
| R2 | 89.1 | 92.3 | 7.1 | 94.8 | 10.0 | 37 |
| R3 | 92.2 | 98.5 | 1.8 | 94.8 | 0.0 | 114 |
| R6 | 96.9 | 92.1 | 5.4 | 96.6 | 5.0 | 125 |

On the shared prompts, each hook arm is 32 to 36 points better than A0 (paired test, the 95 percent intervals start above 20 points). The differences between R1, R3 and B3 are small and inside the noise of 68 prompts.

## 5. Results with dictation errors

The 71 prompts have the speech-to-text errors of `dictation_variants.py` ("skill" to "scale", "commit" to "comet", and more).

| Arm | Recall | Precision | False loads | Hook ms p95 |
|---|---|---|---|---|
| A0 | 22.6 | 100.0 | 0.0 | none |
| B3 | 98.1 | 98.1 | 0.0 | 6,563 |
| R1 | 77.4 | 97.8 | 0.0 | 327 |
| R2 | 71.7 | 100.0 | 0.0 | 95 |
| R3 | 73.6 | 95.3 | 0.0 | 207 |
| R6 | 86.8 | 96.2 | 3.8 | 145 |

The judge reads the full prompt and is not sensitive to these errors. The search arms lose 11 to 17 points. Fuzzy and phonetic matching (task 0b199722) is the next step for this problem.

The hook p95 of R1 was 327 ms in this batch. Three sessions ran at the same time, and the dictation prompts are longer. Another session (task 2b0d802b) found the cause: the clause mode pads each clause to the length of the full prompt. A fix that groups the clauses by length is in branch `claude/kumodesu-install`.

## 6. Which setup is the best

| Need | Best arm | Reason |
|---|---|---|
| No model call, at most 150 ms at p95, recall first | R6 | Best recall of the R arms on all four prompt sets, equal to the judge on the 68 shared holdout prompts |
| No model call, fewest false loads and tokens | R1 | 1.8 false loads and 1,244 tokens, but 3.5 to 9.4 points less recall than R6 |
| No daemon | R2 | 23 ms at p95, but more false loads (7.1 on the holdout) |
| Highest recall, time is not important | B3 | 96.6 to 98.1 recall, but 2.5 to 3.4 s more for each prompt |

R3 (core list plus hook) is not better than R1. It is a little better on the holdout and a little worse on the 208 prompts and the dictation prompts. It costs 1,900 more tokens. Thus a native core list is not necessary when the hook runs.

Recommendation: install R6 as the default, because recall is more important than precision for this use. Use R1 when false loads must stay low. Keep B3 as a comparison arm. Test a judge that runs only when the hook gives possible hints and no sure hint. This can bring the recall of the real prompts and the dictation prompts near B3, with the model call on only a part of the prompts.

## 7. Limits

1. Only Haiku ran the R arms. Another session found that Opus loads a correct hint less often (88.5 percent of the time). The hint text can need stronger words for Opus.
2. A0 and B3 ran on 68 of the 110 holdout prompts.
3. Each arm ran once for each prompt. A second run can change single results.
4. The hook times include the load of three parallel sessions on the computer.

## 8. How to repeat the test

1. Build the arms: `prototype/bench/build_rust_arms.py WORK target/release/skv-rs sqlite/tony.sqlite`.
2. Start the daemon: `SKV_THREADS=4 WORK/bin/skv-rs serve --db WORK/e2e.sqlite`.
3. Run: `bench/run_e2e.py run --arms R1,R2,R3 --model haiku --jobs 3`, and the same with `--prompts` for the holdout file and the dictation file.
4. Score: `bench/run_e2e.py parse --model haiku`, then `bench/report_e2e.py --model haiku --prompts FILE`.
