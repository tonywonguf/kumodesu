# Test results: prototype of the Skill Vault and comparison with the full skill list

Task: Taskhive 228f118a. Dates: 2026-11-21 and 2026-11-22. Phase 3 of 4.

## 1. Short answer

The best system that the tests found is arm B3. It keeps no skill in the native list. A hook searches for each prompt, a small model selects the skills, and the hook tells the main model to load them.

| Measure (208 prompts, main model Haiku) | Full list at this time (A0) | Best system (B3) |
|---|---|---|
| Skill recall | 36.8 percent | 97.4 percent |
| Skill precision | 97.7 percent | 96.6 percent |
| F1 | 53.5 | 97.0 |
| False loads on prompts that need no skill | 0.0 percent | 3.7 percent |
| Skill system tokens in the context | 20,689 | 251 |
| Time that the hook adds to each prompt | 0 | 2.5 seconds (median) |

With Sonnet as the main model (80 prompts), the full list got 50.0 percent recall and B3 got 98.4 percent.

The holdout test (section 9) and the task quality test (section 7) are not complete. Tony stopped the tests on 2026-11-22 to save tokens. On the 68 holdout prompts that have a result, the full list got 56.9 percent recall and B3 got 96.6 percent.

Two later tests are in sections 10 and 11. A lean judge call uses about 2,750 Haiku tokens, not 7,800, with the same recall. No local model was good enough to replace the Haiku call.

Definitions for this document:

- A need is one skill that a prompt needs. A prompt can have zero, one or two needs.
- Skill recall is the share of the needs for which the model loaded a correct skill.
- Skill precision is the share of the loaded skills that were correct or permitted for the prompt.
- F1 is the harmonic mean of recall and precision.
- A false load is a prompt that needs no skill, where the model loaded a skill that the labels do not permit.
- Skill system tokens are the tokens that the skill system adds to the first request. The number is the difference to a control arm with no skills (arm AN).

## 2. What was built

All code is in the git repository `~/.local/share/skill-research/prototype`, branch `skill-vault-prototype`. The OpenSpec change is `add-skill-vault-prototype`. No live skill, plugin, hook or configuration file changed.

| File | Content |
|---|---|
| `skv/core.py` | Keyword search (BM25), vector search, rank fusion, calibrated confidence, clause confidence |
| `skv/judge.py` | The call to the small model that selects from the candidates |
| `skv/cli.py` | Command `skill-vault` (search, show) and the two hook entry points |
| `bench/build_corpus.py`, `bench/build_index.py` | Copy of the local skills and the search index |
| `bench/prompts_synth.jsonl`, `bench/merge_labels.py` | The labeled prompts |
| `bench/offline_eval.py`, `bench/exp_parts.py`, `bench/exp_judge.py` | Search tests with no main model |
| `bench/build_arms.py`, `bench/run_e2e.py`, `bench/report_e2e.py` | The arms, the headless test harness and the tables |
| `bench/scale_eval.py`, `bench/exp_scale_judge.py` | Scale tests |
| `bench/quality.py` | Task quality test with a judge model |
| `results/` | Result data for each test (no prompt text) |

Data that is not in git is in `~/.local/share/skill-research/work`: the corpus copy, the index, the arm folders, the raw outputs and the private real prompts.

To make a table again, start the script from the repository folder with the Python of the `skill-scanner` tool:

```
PY=~/.local/share/uv/tools/cisco-ai-skill-scanner/bin/python
$PY bench/report_e2e.py --model haiku
$PY bench/offline_eval.py --index ~/.local/share/skill-research/work/index-minilm-exp
```

## 3. The benchmark

### 3.1 The skills

The corpus has 162 skills. They are copies of the skills on this computer: 9 personal skills, 13 skills synced from the Claude account, 63 plugin skills and 77 skills from `~/.agents/skills`. Six skills were removed because of a duplicate name or a name conflict with a built-in skill.

80 of the 162 skills are in the live list at this time. The built-in skills of Claude Code are present in each arm and are not part of the comparison.

### 3.2 The prompts

| Group | Count | Source |
|---|---|---|
| direct | 30 | Synthetic. The prompt names the product or the topic of one skill. |
| paraphrase | 40 | Synthetic. One skill is necessary, but the prompt uses other words. |
| multi | 15 | Synthetic. Two skills are necessary. |
| none | 35 | Synthetic. No skill is necessary. |
| nearmiss | 20 | Synthetic. The prompt shares a topic with a skill, but needs no skill. |
| real | 68 | Real prompts of Tony from the local history. 14 need a skill, 54 need no skill. |
| Total | 208 | 99 prompts with a need (114 needs), 109 prompts with no need |

- A Sonnet subagent wrote the synthetic prompts from the skill descriptions only. It did not see the search index.
- A second Sonnet subagent labeled all prompts with no access to the first labels. The two label sets agreed on 136 of the 140 synthetic prompts. The main session decided the 4 other cases and examined the real prompts one by one.
- 60 real prompts are a random sample of the prompt history. 8 more real prompts are prompts that came directly before a real skill load in a past session.
- Each need has a list of all skills that are correct for it, because many skills overlap.
- The real prompts are private. They are in `work/private/` and are not in git.

One label changed after the tests: prompt syn-074 got `claude-mem-build` as a correct skill for its two needs. The change applies to all arms.

### 3.3 Protection against test leakage

- The example prompts in the index come from different model calls than the benchmark prompts.
- The confidence model has 10 weights. Cross-fitting sets them: the weights for one half of the prompts come from the other half only.
- The judge has no fitted values. Its instruction text changed one time after the first offline test (the core skills became fixed candidates, and the candidate lines became longer).
- The holdout set in section 9 was made after all design choices.

## 4. Search tests with no main model

These tests measure the hints only: which skills does the hook select for a prompt?

### 4.1 Ranking

Recall at k is the share of the needs with a correct skill in the first k results.

| Method | Recall at 1 | Recall at 3 | Recall at 5 | Recall at 5, synthetic | Recall at 5, real |
|---|---|---|---|---|---|
| Keywords (BM25) | 67.5 | 82.5 | 86.8 | 89.0 | 71.4 |
| Keywords with example prompts | 79.8 | 95.6 | 96.5 | 99.0 | 78.6 |
| Vectors | 60.5 | 72.8 | 79.8 | 80.0 | 78.6 |
| Vectors with example prompts | 65.8 | 87.7 | 92.1 | 96.0 | 64.3 |
| Hybrid | 67.5 | 86.8 | 88.6 | 91.0 | 71.4 |
| Hybrid with example prompts | 80.7 | 92.1 | 94.7 | 98.0 | 71.4 |
| Hybrid with example prompts and clause split | 78.9 | 93.0 | 96.5 | 99.0 | 78.6 |

Findings:

- Example prompts add 8 to 14 points of recall at 5.
- Keyword search is as strong as vector search. This agrees with the literature.
- Real prompts are harder than synthetic prompts for each method.

### 4.2 Which hints pass: threshold, raw cosine, clause confidence, judge

"False hints" is the share of the no-need prompts that got one or more hints.

| Method | Recall | Precision | F1 | False hints | Recall, two-skill prompts | Recall, real prompts |
|---|---|---|---|---|---|---|
| Raw cosine of 0.5 or more on descriptions (the first idea of the bubble) | 28.1 | 70.6 | 40.2 | 5.5 | not measured | not measured |
| Raw cosine of 0.5 or more with example prompts | 69.3 | 46.9 | 56.0 | 20.2 | not measured | not measured |
| First 3 results, no threshold | 93.0 | 21.6 | 35.1 | 100.0 | not measured | not measured |
| Calibrated confidence 0.5, full prompt | 78.9 | 87.4 | 83.0 | 9.2 | 60.0 | 35.7 |
| Calibrated confidence 0.6, best of prompt and clauses | 80.7 | 89.9 | 85.1 | 6.4 | 73.3 | 42.9 |
| Judge on 8 candidates | 96.5 | 92.6 | 94.5 | 9.2 | 96.7 | 78.6 |
| Judge on 8 candidates plus the core skills | 99.1 | 92.9 | 95.9 | 11.9 | 100.0 | 92.9 |

Findings:

- A raw cosine value is a poor border. The value 0.5 is too strict for descriptions and too loose for example prompts.
- The calibrated confidence is much better, but it stops at an F1 of about 85.
- The judge adds 11 points of F1. The largest gain is on real prompts: recall increases from 43 to 93 percent.
- A correct skill is in the judge candidates for 111 of 114 needs with 8 candidates, and for all needs when the core skills are added.

The measured ranges of the raw cosine show why one fixed value fails. The table gives the 25th, 50th and 75th percentile of the best cosine.

| Model | Best correct skill | Best wrong skill (prompt with a need) | Best skill (prompt with no need) |
|---|---|---|---|
| all-MiniLM-L6-v2 | 0.29, 0.43, 0.52 | 0.27, 0.33, 0.41 | 0.25, 0.30, 0.38 |
| snowflake-arctic-embed-xs | 0.63, 0.67, 0.71 | 0.60, 0.63, 0.66 | 0.58, 0.62, 0.66 |
| bge-small-en-v1.5 | 0.62, 0.68, 0.73 | 0.62, 0.65, 0.67 | 0.58, 0.62, 0.65 |

With the second and the third model, almost all skills are in a bubble of 0.5 for each prompt.

### 4.3 Things that did not help

| Idea | Result |
|---|---|
| Graph expansion (add skills that a hint names in its text) | Recall stayed at 83.3. Precision decreased from 88.1 to 77.4. |
| Skills used together in past sessions as graph edges | The transcripts gave no pair with 2 or more common sessions, after the always-on skill was removed. |
| A cut at a score jump | No change for each tested value. |
| More features in the confidence model | F1 decreased from 85.1 to 80.4. The model has too few labeled prompts for more weights. |
| snowflake-arctic-embed-xs in place of all-MiniLM-L6-v2 | F1 82.1 against 85.7 at confidence 0.5. Inside the noise. |
| bge-small-en-v1.5 | F1 83.6. Inside the noise. It needs 49 ms for each prompt against 13 ms. |
| A second tier of weak hints as names only (arm B2) | The main model loaded a weak hint in few cases. Recall 85.1 in the full test. |

## 5. Full tests with headless Claude Code

### 5.1 Method

- Each session starts `claude -p` in the folder of one arm with `--setting-sources project`. The init record of each session shows that only the skills of the arm and the built-in skills loaded.
- Permitted tools: Read, Glob, Grep, Skill and the command `skill-vault`. A session has a maximum of 3 turns. This is sufficient for the skill load, which occurs in the first turn or the second turn.
- A skill counts as loaded when the Skill tool loaded it, or when the model read its `SKILL.md` file, and the tool call did not fail.
- The sessions did not include the `CLAUDE.md` file of Tony. Some rules in that file tell the model to load a skill (for example `private-skill`). Thus the recall of the full list in the live setup can be higher for those skills.

### 5.2 The arms

| Arm | Native skill list | Session block | Prompt hook |
|---|---|---|---|
| AN | No skills | None | None |
| A0 Full list | All 162 skills with descriptions | None | None |
| A1 Routers only | 11 core skills and 13 router skills | None | None |
| A2 Vault search | No skills | Domain map and search command | Pointers at confidence 0.5 |
| A3 Combined | 11 core skills and 13 router skills | Search command | Pointers at confidence 0.5 |
| A4 Thin list | All 162 names, no descriptions | Core descriptions and search command | Pointers at confidence 0.5 |
| B2 Lean vault, two tiers | No skills | 2 lines | Pointers at clause confidence 0.6, names for 0.15 to 0.6 |
| B3 Lean vault, judge | No skills | 2 lines | Pointers for the skills that the judge selects |

### 5.3 Skill choice (208 prompts in each arm, main model Haiku)

| Arm | Skill recall | Precision | F1 | False loads | Loads for each prompt |
|---|---|---|---|---|---|
| A0 Full list (method at this time) | 36.8 | 97.7 | 53.5 | 0.0 | 0.21 |
| A1 Routers only | 19.3 | 88.0 | 31.7 | 0.0 | 0.12 |
| A2 Vault search | 86.8 | 97.3 | 91.8 | 1.8 | 0.53 |
| A3 Combined | 83.3 | 96.2 | 89.3 | 3.7 | 0.51 |
| A4 Thin list with hook | 81.6 | 95.3 | 87.9 | 2.8 | 0.51 |
| B2 Lean vault, two tiers | 85.1 | 96.3 | 90.3 | 1.8 | 0.51 |
| B3 Lean vault, judge | 97.4 | 96.6 | 97.0 | 3.7 | 0.57 |

Paired comparison with the full list on the 99 prompts with a need:

| Arm | Recall difference to A0 | 95 percent interval | Prompts that only this arm got | Prompts that only A0 got |
|---|---|---|---|---|
| A1 | -20.2 | -28.8 to -11.6 | 3 | 23 |
| A2 | +47.5 | +36.9 to +58.1 | 52 | 2 |
| A3 | +44.4 | +34.3 to +54.5 | 48 | 1 |
| A4 | +43.4 | +33.8 to +53.0 | 47 | 0 |
| B2 | +45.5 | +34.8 to +55.6 | 50 | 2 |
| B3 | +56.1 | +46.5 to +66.2 | 56 | 0 |

### 5.4 Skill recall by prompt group

| Arm | direct (30) | paraphrase (40) | multi (15) | real (14) |
|---|---|---|---|---|
| A0 | 53.3 | 42.5 | 10.0 | 42.9 |
| A1 | 33.3 | 5.0 | 10.0 | 50.0 |
| A2 | 100.0 | 92.5 | 76.7 | 64.3 |
| A3 | 96.7 | 92.5 | 70.0 | 57.1 |
| A4 | 100.0 | 90.0 | 63.3 | 57.1 |
| B2 | 93.3 | 95.0 | 76.7 | 57.1 |
| B3 | 100.0 | 97.5 | 100.0 | 85.7 |

### 5.5 False loads by prompt group

| Arm | none (35) | nearmiss (20) | real with no need (54) |
|---|---|---|---|
| A0, A1 | 0.0 | 0.0 | 0.0 |
| A2 | 0.0 | 5.0 | 1.9 |
| A3 | 0.0 | 5.0 | 5.6 |
| A4 | 0.0 | 0.0 | 5.6 |
| B2 | 0.0 | 0.0 | 3.7 |
| B3 | 2.9 | 0.0 | 5.6 |

The 4 false loads of B3 are these: `private-skill` for two prompts about text that is typed into a terminal, `computer-use` for one follow-up prompt, and `karpathy-guidelines` for one prompt that asks for a code change. Two of them are cases where a person can accept the load.

### 5.6 Context tokens and time

| Arm | Tokens of the first request | Skill system tokens | Share of the full list | Input tokens for all turns | Session seconds | Hook time, median and 95th percentile |
|---|---|---|---|---|---|---|
| AN | 22,971 | 0 | 0.0 percent | 58,372 | 8.5 | no hook |
| A0 | 43,661 | 20,689 | 100.0 percent | 108,494 | 8.8 | no hook |
| A1 | 25,828 | 2,856 | 13.8 percent | 64,281 | 8.8 | no hook |
| A2 | 23,731 | 759 | 3.7 percent | 62,617 | 9.6 | 0.28 s, 0.73 s |
| A3 | 26,002 | 3,030 | 14.6 percent | 68,523 | 10.0 | 0.29 s, 0.69 s |
| A4 | 25,453 | 2,482 | 12.0 percent | 68,350 | 9.7 | 0.28 s, 0.54 s |
| B2 | 23,244 | 273 | 1.3 percent | 61,963 | 9.8 | 0.27 s, 0.50 s |
| B3 | 23,223 | 251 | 1.2 percent | 62,112 | 11.1 | 2.51 s, 4.54 s |

- The full list costs 127.7 tokens for each skill. The live list of Tony (98 skills) costs about 11,400 tokens.
- B3 costs 170 tokens when a prompt gets no hint, 311 tokens with one hint and 405 tokens with two hints. 53 percent of the prompts got one or more hints.
- The hook times include 3 to 5 parallel test sessions on the same computer.
- One judge call uses about 5,300 Haiku tokens outside the main session.
- The mean API cost of one test session was 0.0078 USD for A0 and 0.0035 USD for B3 (Haiku prices, 3 turns, judge call not included).

### 5.7 How the hook and the main model work together

| Arm | Needs prompts | The hint had a correct skill | The model loaded it after a correct hint | Loaded with no correct hint | Hints on no-need prompts | Loads after those hints |
|---|---|---|---|---|---|---|
| A2 | 99 | 88 (88.9 percent) | 88 (100 percent) | 3 of 11 | 11 of 109 | 4 |
| A3 | 99 | 88 (88.9 percent) | 85 (96.6 percent) | 3 of 11 | 11 of 109 | 4 |
| A4 | 99 | 88 (88.9 percent) | 84 (95.5 percent) | 4 of 11 | 11 of 109 | 2 |
| B2 | 99 | 85 (85.9 percent) | 84 (98.8 percent) | 5 of 14 | 7 of 109 | 2 |
| B3 | 99 | 97 (98.0 percent) | 96 (99.0 percent) | 0 of 2 | 13 of 109 | 8 |

Findings:

- The main model obeys a pointer. After a correct hint, it loaded the skill in 96 to 100 percent of cases.
- The main model is a weak second filter. After a wrong hint, it loaded the skill in 2 to 8 of 7 to 13 cases. Thus the precision of the hints must come from the hook.
- Routers and the search command have almost no use. The model opened a router in 11 of 208 sessions in arm A1 and in 1 session in arm A3. It used the search command in 1 to 7 sessions.
- More entries in the native list made the result worse, not better. A2 (no list) was better than A3 and A4 with the same hook.

### 5.8 Sonnet as the main model

80 prompts (52 with a need, 28 with no need), the same harness. The judge in B3 stays Haiku.

| Arm | Skill recall | Precision | F1 | False loads |
|---|---|---|---|---|
| A0 Full list | 50.0 | 97.2 | 66.0 | 0.0 |
| A2 Vault search | 75.8 | 100.0 | 86.2 | 0.0 |
| B3 Lean vault, judge | 98.4 | 95.4 | 96.9 | 7.1 (2 of 28) |

On the same 80 prompts, Haiku got 32.3 (A0), 80.6 (A2) and 96.8 (B3). Thus a stronger main model uses the full list better, but it still loads only half of the necessary skills. The result of B3 does not change with the main model.

Recall difference of B3 to A0 with Sonnet: +46.2 points (95 percent interval +33.6 to +59.6).

## 6. Scale tests

The scale tests add real public skill descriptions to the index. They come from one public index file with about 3,000 skills. Only the names and the descriptions were read, as data. No file was installed, and no description went into a main session.

### 6.1 Search only

| Skills in the index | Recall at 5, no example prompts | Recall at 5, example prompts for the 162 local skills | Search time | Index size |
|---|---|---|---|---|
| 162 | 88.6 | 96.5 | 0.6 ms | 2.7 MB |
| 662 | 78.1 | 95.6 | 0.9 ms | 3.9 MB |
| 1,162 | 71.9 | 95.6 | 5.1 ms | 5.0 MB |
| 2,162 | 65.8 | 93.9 | 4.5 ms | 7.3 MB |
| 2,962 | 64.0 | 93.0 | 4.5 ms | 9.1 MB |

### 6.2 Search plus judge with 2,962 skills

The judge got 12 candidates plus the core skills.

| Case | Method | Recall | Precision | F1 |
|---|---|---|---|---|
| Example prompts for the local skills | Confidence 0.6 | 65.8 | 80.4 | 72.4 |
| Example prompts for the local skills | Judge | 93.9 | 80.4 | 86.6 |
| No example prompts | Confidence 0.6 | 26.3 | 72.1 | 38.6 |
| No example prompts | Judge | 77.2 | 70.2 | 73.5 |

Findings:

- Speed and size are not a problem. 3,000 skills need 4.5 ms and 9 MB.
- The judge keeps recall high at this scale: 93.9 percent against 99.1 percent with 162 skills.
- The precision number is a lower limit. Of the 27 picks that count as wrong, 17 are public skills that do fit the prompt, for example an SQL skill for an SQL question and a Rust skill for a Rust project. The labels do not include the added skills.
- Example prompts are necessary. Each skill that enters the vault must get its example prompts.
- The first case favors the local skills, because the added skills have no example prompts. The true result with example prompts for all skills is between the two cases.

## 7. Task quality

This test is not complete. Tony stopped the tests on 2026-11-22 to save tokens. This document gives no quality number.

Method:

- 27 questions need facts from one skill.
- Each of 4 arms answers each question in a headless session with a maximum of 8 turns. The arms are AN (no skills), A0 (full list), A2 (vault search only) and B3.
- A Sonnet judge gives each answer a score against 3 rubric facts. The judge does not see the name of the arm.

Status:

| Arm | Answers saved (of 27) | Answers with a score |
|---|---|---|
| AN No skills | 17 | 2 |
| A0 Full list | 18 | 1 |
| A2 Vault search only | 18 | 1 |
| B3 Lean vault, judge | 18 | 1 |

Five scores are too few for a result.

The other tests give indirect evidence only. With B3, the main model loaded the correct skill much more often (section 5.3), and a loaded skill gives the main model its instructions. This is not a measurement of answer quality.

To complete the test, use these commands in the prototype. The runner skips the saved answers.

```
bench/quality.py run --model haiku --jobs 3
bench/quality.py judge --model haiku --jobs 3
bench/quality.py report --model haiku
```

## 8. Does each target of the design pass?

| Target from the design | Result | Pass |
|---|---|---|
| Less than 25 percent of the list tokens | 1.2 percent (B3), 3.7 percent (A2) | Yes |
| Skill recall not lower than the full list by more than 3 points | 60.6 points higher (B3 with Haiku), 48.4 points higher (B3 with Sonnet) | Yes |
| False loads less than 10 percent | 3.7 percent (Haiku), 7.1 percent (Sonnet, 2 of 28) | Yes |
| Hook adds less than 500 ms | 0.27 s without the judge (A2, B2). 2.5 s with the judge (B3). | No for B3 |
| No network call at search time | The search has none. The judge is one call to the Claude API through the login that is in use. | Changed |
| Scale to thousands of skills | Tested with 2,962 skills: recall 93.9 percent with the judge | Yes, with the limit in 6.2 |

## 9. Holdout test

The holdout set has 110 prompts: 70 synthetic prompts and 40 real prompts. The synthetic prompts are 14 direct, 24 paraphrase, 10 with two skills, 12 with no need and 10 near miss. It was made after all design choices.

### 9.1 Full test (not complete)

Tony stopped the tests on 2026-11-22 to save tokens. The table shows the sessions that are complete. All of them have synthetic prompts. No real holdout prompt has a result.

| Arm | Runs | Skill recall | Precision | F1 | False loads |
|---|---|---|---|---|---|
| A0 Full list | 69 | 56.9 | 94.4 | 71.0 | 0.0 |
| A2 Vault search only | 25 | 92.0 | 100.0 | 95.8 | no data |
| B3 Lean vault, judge | 68 | 96.6 | 100.0 | 98.2 | 0.0 |

| Skill recall by prompt type | Direct (14) | Paraphrase (24) | Two skills (10) |
|---|---|---|---|
| A0 Full list | 100.0 | 45.8 | 40.0 |
| B3 Lean vault, judge | 100.0 | 95.8 | 95.0 |

Paired comparison on the 48 prompts with a need: the recall of B3 is 36.5 points higher than the recall of A0. The 95 percent interval is 24.0 to 49.0 points. B3 got 21 prompts that A0 did not get. A0 got no prompt that B3 did not get.

The direction and the size of the result agree with the main test. The full list did better here than in the main test (56.9 against 36.8 percent), because the direct prompts name the skill.

To complete the test, use this command in the prototype. The script skips the saved sessions.

```
bench/run_e2e.py run --arms B3,A0 --model haiku --prompts ~/.local/share/skill-research/work/private/holdout.jsonl --jobs 4
```

### 9.2 Hints only, all 110 prompts (complete)

This test has no main model. It measures the hints that the hook gives, with the lean judge call of section 10.

| Selector | Recall | Precision | F1 |
|---|---|---|---|
| Lean Haiku judge | 96.9 | 95.5 | 96.2 |
| Search confidence only (no judge) | - | - | 88.6 |

## 10. Lean judge call and judge gate

Tony asked on 2026-11-22 if the judge system is the best for total token use. This test changed the judge call. It used no full test session.

### 10.1 The lean call

- One judge call used 7,776 Haiku tokens. The global `CLAUDE.md` file of the user filled 5,561 of them. The judge does not need that file.
- The variable `CLAUDE_CODE_DISABLE_CLAUDE_MDS=1` in the judge call removes the file. One call then uses about 2,750 tokens. The fixed part decreases from 5,561 to about 600 tokens.
- `DISABLE_PROMPT_CACHING=1` does not help. Do not use it.

| Judge call (208 prompts, hints only) | Haiku tokens for each call | Recall | Precision |
|---|---|---|---|
| Before | 7,776 | 99.1 | 92.9 |
| Lean, test 1 | 2,752 | 99.1 | 90.2 |
| Lean, test 2 | 2,752 | 100.0 | 90.3 |

The two lean tests differ on 4 of 208 prompts. The recall is equal. The precision of the hints is 2.7 points lower.

### 10.2 The judge gate

The gate `SKV_JUDGE_MIN` stops the judge call when no skill has that search confidence. Then the hook gives no hint.

| Prompt set | Gate | Judge calls removed | Recall of the hints |
|---|---|---|---|
| 208 prompts | none | 0 percent | 99.1 |
| 208 prompts | 0.15 | 30 percent | 97.4 |
| 208 prompts | 0.2 | 43 percent | 97.4 |
| Holdout, 110 prompts | none | 0 percent | 96.9 |
| Holdout, 110 prompts | 0.1 | 20 percent | 96.9 |
| Holdout, 110 prompts | 0.2 | 42 percent | 93.8 |

A gate of 0.1 to 0.15 is safe on the two prompt sets. A gate of 0.2 loses 3 points of recall on the holdout set.

### 10.3 The options for cost and quality

| Option | Haiku tokens for each prompt | Recall of the hints | Full test recall |
|---|---|---|---|
| No judge (search confidence only) | 0 | about 81 | 85.1 (arm B2) |
| Lean judge with gate 0.15 | about 1,900 average | about 97 | not tested |
| Lean judge on each prompt | about 2,750 | 99 | 97.4 (arm B3, with the call before the change) |

No option is better than another option on cost and on quality at the same time. The choice is a decision about cost.

For comparison: the full list of the 98 live skills is about 11,400 tokens. The main model reads these tokens again on each request, at the cache price. The judge call occurs one time for each prompt, on Haiku, outside the main context.

## 11. Local models in place of the Haiku call

Tony asked on 2026-11-22 for tests of local models: a zero-shot classifier, a local language model, and combinations with the Haiku call. A local model uses no Claude tokens.

### 11.1 Method

- The search gives 8 candidates plus the 11 core skills for each prompt, as in B3. The local model gives each candidate a score. The Haiku judge gets the same candidates.
- 4 reranker models and 3 zero-shot classifier models were tested. They are ONNX models that operate on the CPU. The largest is about 1.7 GB.
- A small logistic model combines the search confidence and the model scores. For the 208 prompts, cross-fitting sets its weights. For the 110 holdout prompts, the weights come from the 208 prompts.
- A cascade uses a local score to decide if the Haiku call is necessary.
- The local language model got the same instruction text as the Haiku judge, through Ollama.
- All jobs had a memory limit and low priority, because the computer has 16 GB of memory.

### 11.2 Local model as the selector (no Haiku call)

| Selector | 208 prompts: recall | Precision | F1 | Holdout F1 | Seconds for 19 candidates |
|---|---|---|---|---|---|
| Lean Haiku judge | 99.1 | 90.2 | 94.5 | 96.2 | 2.5 (network) |
| Search confidence only | 78.9 | 90.7 | 84.4 | 88.6 | 0 |
| Reranker ce-minilm-l6 alone | 61.4 | 52.1 | 56.3 | - | 0.15 |
| Reranker jina-turbo alone | 42.1 | 75.8 | 54.1 | - | 0.23 |
| Reranker mxbai-base-q alone | 36.0 | 43.6 | 39.4 | - | 1.59 |
| Reranker gte-modernbert alone | 55.3 | 74.2 | 63.3 | 77.5 | 1.40 |
| Zero-shot zs-modernbert alone | 7.0 | 22.2 | 10.7 | - | 2.66 |
| Zero-shot zs-deberta-base alone | 16.7 | 22.3 | 19.1 | - | 2.97 |
| Zero-shot zs-deberta-large alone | 23.7 | 32.3 | 27.3 | - | 8.60 |
| Search plus gte-modernbert | 83.3 | 82.5 | 82.9 | 85.5 | 1.40 |
| Search plus zs-deberta-base | 79.8 | 87.4 | 83.4 | 87.2 | 2.97 |
| Search plus the 2 small rerankers | 87.7 | 72.5 | 79.4 | 84.1 | 0.38 |
| Search plus all 7 local models | 78.1 | 84.7 | 81.2 | - | - |

Findings:

- No local model is near the Haiku judge. The best local selector has an F1 of 83 to 88. The Haiku judge has 94.5 to 96.2.
- The zero-shot classifiers are the worst group. Alone, they find 7 to 24 percent of the needs on the 208 prompts and 16 to 38 percent on the holdout set. A skill description is not a class name, and these models were not trained for this task.
- A reranker adds almost nothing to the search confidence. The search confidence alone has an F1 of 84.4. No combination is better than 83.4 on the 208 prompts.
- More models do not help. All 7 models together are worse than the search alone.

### 11.3 Local model as a gate for the Haiku call

| Gate (208 prompts) | Haiku calls | Recall | Precision | F1 |
|---|---|---|---|---|
| No gate | 100 percent | 99.1 | 90.2 | 94.5 |
| Search confidence, call if a skill has 0.1 or more | 74 percent | 97.4 | 92.1 | 94.7 |
| Search confidence, call if a skill has 0.2 or more | 60 percent | 97.4 | 95.1 | 96.2 |
| Search confidence, call if a skill has 0.3 or more | 50 percent | 92.1 | 96.5 | 94.2 |
| Search plus ce-minilm-l6, call if a skill has 0.05 or more | 81 percent | 97.4 | 91.5 | 94.3 |

A reranker in the gate removes at most about 10 points more of the Haiku calls than the search confidence alone, at the same recall. That is not sufficient to add a model of 88 MB to 1.7 GB to the hook. The search confidence is the gate.

### 11.4 Local language model as the judge

| Judge | Prompts | Recall | Precision | F1 | False hints | Median time |
|---|---|---|---|---|---|---|
| `qwen3-vl:2b` (Ollama) | 206 | 64.3 | 68.8 | 66.5 | 33.0 percent | 7.2 s |
| Lean Haiku judge, same prompts | 206 | 99.1 | 91.5 | 95.1 | 13.8 percent | 2.5 s |
| `qwen3:8b` (Ollama, laptop GPU), test not complete | 128 | 99.0 | 86.8 | 92.5 | 32.6 percent | 38.7 s |
| Lean Haiku judge, same prompts | 128 | 100.0 | 97.1 | 98.5 | 4.7 percent | 2.5 s |

- The 2B model is much worse than Haiku and slower.
- The 8B model finds the necessary skills as well as Haiku (recall 99.0 against 100.0). But it gives a false hint for 32.6 percent of the prompts that need no skill, against 4.7 percent for Haiku. It needs about 39 seconds for each prompt on the laptop GPU.
- The 8B test has 128 of 318 prompts. They are all synthetic prompts, which are easier than real prompts. The test stopped on 2026-11-22 at 17:28, because the laptop did not answer on the network. A job continues the test when the laptop answers again.
- The test of this model stopped at 206 of 318 prompts. The model process of Ollama grew to 8.2 GB, and the computer got low on memory. The Ollama server is outside the memory limit of the test job.
- The local model tests then moved to the laptop of Tony (GTX 1660 Ti, 6 GB), through an SSH tunnel. A test by another session on 20 prompts gave answers of equal quality on the two computers.

### 11.5 Conclusion

Keep the Haiku judge, with the lean call. Use the search confidence as an optional gate. A local model as the selector loses 8 to 12 points of F1, and a local model as the gate saves almost nothing. The 8B language model is the only local model with a recall near Haiku. Its false hints and its time of 39 seconds for each prompt are the problems.

One idea stays open: train a small local classifier on the decisions of the Haiku judge from the log of real use. This needs some weeks of log data.

The full tables are in the prototype file `results/local-models-report.md`.

## 12. Limits of these tests

- Each session has one prompt and a maximum of 3 turns. The tests do not measure long sessions, follow-up prompts with context, or needs that show only during a task.
- The main models were Haiku (all prompts) and Sonnet (80 prompts). The usual model of Tony is Opus. The direction of the result was the same for the two tested models.
- The synthetic prompts are easier than real prompts. Only 14 real prompts have a need, so the numbers for real prompts have wide intervals.
- The labels come from two model labelers and a review by the main session, not from Tony.
- The test corpus has 162 skills. The scale test uses descriptions with incomplete labels.
- The arms did not load the `CLAUDE.md` file and the hooks of Tony. In the live setup, some of those rules load skills too.
- The judge is a language model, so its output can change between calls. One prompt got the correct skill in a manual call and no skill in the test.
