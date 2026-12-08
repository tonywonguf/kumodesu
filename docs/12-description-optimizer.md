# The description optimizer

Date: 2026-11-23. Murmel task 90265838. OpenSpec change: `openspec/changes/add-description-optimizer`. Model of the prototype runs: Claude Haiku.

## 1. Result

The optimizer operates as designed. It writes new search text with a model, measures the hook before and after, keeps only the text that passes the rule, records each step, and reverses a text that stops to pass. Three prototype runs with real Haiku calls on the 162 skills of the live setup gave these numbers:

| Run | Index | Recipe | Kept | Sure hints before | Sure hints after |
|---|---|---|---|---|---|
| P1 | Copy of the live index (each skill has example prompts) | B1 (description) | 10 of 147 | 487 of 1,210 (40.2%) | 511 (42.2%) |
| P2 | Same skills, no example prompts | B1 (description) | 15 of 162 | 144 (11.9%) | 183 (15.1%) |
| P3 | Same skills, no example prompts | BE1 (description and 8 example prompts) | 6 of 162 | 144 (11.9%) | 174 (14.4%) |

Three conclusions follow:

1. A new description alone gives a small gain: 2.0 points of sure recall on the live index and 3.2 points on the index with no example prompts. No skill got worse, and the false hints on no-skill prompts did not increase.
2. Example prompts are the large lever. The live index, which has example prompts, gets 40.2% where the index with no example prompts gets 11.9%. In P3, the index with all 162 rewrites of recipe BE1 got 522 sure hints (43.1%), and no skill had fewer sure hints than before. But the strict rule kept only 6 of them. The rule examines one skill at a time, and example prompts help as a set: when a part of the skills gets example prompts, the other skills lose hints to them. A second measurement with hand-labeled prompts from a different source confirms the gain (section 8.6): on the holdout prompts, the sure recall is 58.3% with no example prompts, 87.5% with the full BE1 set and 93.8% with the example prompts of the live install.
3. Option B (a change to the real SKILL.md files) has no support from these numbers. The gain from a new description is too small to change the files of an author.

The recommendation is: keep option A with recipe B1 as it is now, and design a decision for a full set of example prompts as the next step (section 10).

## 2. Terms

| Term | Meaning |
|---|---|
| Search text | The text of a skill that the index uses for the keyword search and for the vector of the skill. Without the optimizer, it is the name and the description from the SKILL.md file. |
| Rewrite | New search text for one skill, written by a model from the recipe. It has two fields: `description` and `when_to_use`. |
| Overlay | The file `overlay.json`. It has one entry for each rewrite that is active. The index build reads it. |
| Hint | A line that the hook gives to the agent for a prompt. A sure hint tells the agent to load the skill. A possible hint (gray) tells the agent to load the skill only if it clearly fits. |
| Test prompts | Prompts that a user could type for a skill. A model writes 8 for each skill, 2 of each type: direct, paraphrase, buried (the need is one part of a long message) and goal (the user gives only the outcome). |
| No-skill prompts | 77 prompts that need no skill (`prototype/data/optimize/none-prompts.txt`). A hint for one of them is a false hint. |
| Gain | The number of sure hints on the test prompts of a skill after the rewrite, minus the number before. |
| Margin | The smallest gain that keeps a rewrite. The default is 2. |
| Recipe | The instruction text for the rewrite call (`prototype/data/optimize/B1.txt`). The audit log records the name and the hash of the recipe. |

## 3. What the optimizer does

The optimizer changes only the index of Kumodesu. It does not change a SKILL.md file. The agent reads the original description in the hint, because the column `skills.description` keeps the text of the author. Thus a bad rewrite can change which skill the hook finds, but it cannot tell the agent a false thing about a skill.

One run of `kumodesu optimize` does these steps:

1. It finds the skills that have no decision yet. A skill is new for the optimizer if it was not processed, or if its author changed the name or the description.
2. It gets test prompts for each skill that has none. This is a separate model call. The call gets only the body of the skill, under a neutral key. It does not get the name, the description or a rewrite.
3. It measures the hook with no overlay on all test prompts and on the no-skill prompts. This is the "before" result.
4. For each new skill that has room for the margin, it asks the model for a rewrite. This call does not get the test prompts. A skill that has 7 or 8 sure hints of 8 gets no call.
5. It builds a second index with all candidates. The candidates are the rewrites that are active plus the new rewrites. It measures the hook again on the same prompts. This is the "after" result.
6. It applies the decision rule of section 4 to each candidate. It removes the candidates that do not pass and measures again, for 8 rounds at most.
7. If the guard of section 4 finds a loss that has no clear cause, the optimizer starts a search. The search adds the candidates one at a time and keeps a candidate only if no skill gets worse.
8. It writes the overlay, builds the live index, and writes the report of the run. With `--dry-run`, it does not do this step.

Because each run measures the active rewrites again, a rewrite that stops to pass is removed in that run. This is the automatic reversal. It needs no second procedure.

An overlay entry records the hash of the original name and description. If the author changes one of them, the hash is different, the build ignores the entry, and the next run processes the skill again.

## 4. The decision rule

The model does not decide. The measurement decides. A candidate for skill S stays only if all four conditions are true:

| Value | Meaning | Condition |
|---|---|---|
| `gain` | Sure hints on the prompts of S after, minus before | The margin or more (default 2) |
| `stolen` | Prompts of a different skill where that skill lost its sure hint and S got a new one | 0 |
| `false_none` | New sure hints of S on no-skill prompts | 0 |
| `false_other` | New sure hints of S on prompts of a different skill | Half of `gain` or less |

After the rule, a guard examines the full result. No skill can have fewer sure hints than before, and the no-skill prompts cannot have more hints than before. If the guard finds a loss, the optimizer removes the candidates that got new hints on the lost prompts. Then it measures again.

Some losses have no clear cause. A rewrite changes the word statistics of the full index, and thus the score of a different skill can go below the threshold when no candidate got a new hint. For such a loss, and when 8 rounds give no stable set, the optimizer starts a search:

1. It starts with an empty set.
2. It puts the candidates in order: the active rewrites first, then the largest gain first.
3. It adds one candidate to the set, builds the index, and measures.
4. The candidate stays if the rule passes for it and for each rewrite in the set, and if the guard finds no loss. If not, the candidate goes out, and the audit log records the reason.
5. It does steps 3 and 4 for each candidate, for 40 steps at most in one run (`--search N`). A candidate above the limit is rejected with that reason.

Each search step is one index build (approximately 3 seconds for 162 skills). The first prototype showed why the search is necessary: without it, the guard removed all 12 candidates that passed the rule.

The rule is strict for a reason. 8 prompts for each skill are a small sample, and a model wrote them. A rewrite that helps only a little stays out.

## 5. Commands

```sh
kumodesu optimize                 # process the new skills (20 at most for each run) and measure the active rewrites again
kumodesu optimize run --dry-run   # the same steps, but the overlay and the live index do not change
kumodesu optimize status          # the number of active rewrites and of skills with no decision
kumodesu optimize log             # one line for each decision, with the reason
kumodesu optimize show ID         # the original text, the search text and the numbers of each run for one skill
kumodesu optimize revert ID       # remove the rewrite of one skill
kumodesu optimize revert --all    # remove all rewrites
```

Options of `run`: `--max N` (new skills for each run, 0 for no limit), `--margin N`, `--only ID,ID`, `--again` (process skills that have a decision), `--jobs N` (parallel model calls, default 3), `--search N` (search steps for each run, default 40), `--replay RUN` (take the rewrites from the audit log of an earlier run, with no new model call for those skills).

A skill whose model call fails gets a new try in the subsequent runs, 3 tries at most.

```sh
kumodesu optimize timer on        # a systemd user timer that does "kumodesu optimize" one time each week
kumodesu optimize timer off       # remove the timer
kumodesu optimize timer status
```

Configuration, as environment variables or in `~/.config/kumodesu/env`:

| Variable | Default | Meaning |
|---|---|---|
| `KUMODESU_LLM_CMD` | `claude -p --model {model} --tools "" --strict-mcp-config --setting-sources project --no-session-persistence --max-turns 1` | The model command. The prompt goes to standard input, the answer comes from standard output. |
| `KUMODESU_OPT_REWRITE_MODEL` | `haiku` | The value of `{model}` for the rewrite call |
| `KUMODESU_OPT_PROMPT_MODEL` | `haiku` | The value of `{model}` for the test prompt call |
| `KUMODESU_OPT_TIMEOUT_S` | `300` | Time limit of one model call |
| `KUMODESU_OPT_RECIPE` | `B1` | The recipe file in `data/optimize/` |

The timer is opt-in, because each run can make model calls. The installer option `--optimize-timer` does `kumodesu optimize timer on`. The timer service has a low priority (`Nice=10`) and a memory limit of 1 GB. `scripts/install.sh --update` puts a new program version into an install that exists.

## 6. The audit trail

All files are in `~/.local/state/kumodesu/optimize/`. The optimizer only adds lines to `audit.jsonl`. It does not change or erase a line.

| File | Content |
|---|---|
| `audit.jsonl` | One JSON line for each step, with the time and the run |
| `prompts.jsonl` | The test prompts of each skill, with the model and the time |
| `state.json` | The last decision for each skill |
| `runs/RUN/report.md` | The report of one run for a reader |
| `runs/RUN/before.jsonl`, `after.jsonl` | The sure and possible hints for each test prompt, before and after |
| `runs/RUN/llm/*.txt` | The full input and the full answer of each model call |
| `runs/RUN/result.json` | The numbers of the run |

Events in `audit.jsonl`:

| Event | Content |
|---|---|
| `run_start` | The recipe with its hash, the models, the margin, the thresholds of the hook, and if the run is a dry run |
| `prompts` | New test prompts for a skill, and their source |
| `stale` | An overlay entry whose original text changed |
| `measure`, `round` | The numbers of one measurement, the candidates that a round removed, the loss that the guard found, and if a search starts |
| `search` | One search step: the candidate, accepted or not, the reason, the size of the set, and the numbers |
| `rewrite` | A model call for a rewrite, with the old text and the new text. In a replay, it names the run that the rewrite comes from. |
| `decision` | `skip`, `keep`, `keep_active`, `reject` or `revert` for one skill, with the four values of the rule and the reason as a sentence |
| `apply` | The original text and the search text of each rewrite that is active after the run |
| `error` | A model call that gave no usable answer |
| `revert_manual` | A rewrite that a person removed with `kumodesu optimize revert` |
| `run_end` | The before and after numbers of the run |

To review one skill, do `kumodesu optimize show ID`. To review one run, read `runs/RUN/report.md`. To reverse a decision, do `kumodesu optimize revert ID`.

## 7. Tests

| Test | Result |
|---|---|
| Unit tests (`cargo test`) | 12 of 12 pass. They include the decision rule, the guard, one search step, the parser of the model answer and the hash of an entry. |
| `scripts/test-optimize.sh` (fake model command, no network) | All 32 conditions pass: keep, skip (no room), reject (margin), reject (false hint on a no-skill prompt), model error, 3 tries for a skill with an error, dry run, second run with no model call for a processed skill, automatic reversal, manual reversal, replay, stale entry, no change to a SKILL.md file, original description in the hint, and valid JSON in each audit line. |
| `scripts/test-install.sh --arm R3` (copy of the home folder) | 60 of 60 conditions pass. They include the update of an install that exists, the timer commands (`on`, `off`, `status`), the fail-open condition for a hook input that does not end, and the uninstall. Hook time in the test: p50 17 ms, p95 48 ms. |
| Hook parity | The new program and the installed program give the same hook output, byte for byte, for 100 prompts (72 with a hint) on copies of the live index. The comparison was done with the final program. |
| Build | `cargo build --release` gives no warnings. |

## 8. Prototype with real Haiku

All runs used a copy of the live index data. The live index, the live overlay and the SKILL.md files did not change. The hook configuration was the configuration of the live install (arm R3: mode `parts`, sure threshold 0.6, gray threshold 0.15). The model was Claude Haiku through `claude -p`.

### 8.1 Test prompts

54 model calls gave 1,210 test prompts for 162 skills. 130 skills got 8 prompts, 14 skills got 7, and 18 skills got 4. All runs used the same test prompts and the same 77 no-skill prompts.

### 8.2 P1: copy of the live index, recipe B1

147 skills had room for the margin and got a rewrite call. 15 skills had 7 or 8 sure hints of 8 and got no call. Model calls: 201 (54 for test prompts, 147 for rewrites).

| Value | Before | After |
|---|---|---|
| Sure hints for the correct skill | 487 (40.2%) | 511 (42.2%) |
| Sure or possible hints for the correct skill | 794 (65.6%) | 795 (65.7%) |
| No-skill prompts with a sure hint | 4 of 77 | 4 of 77 |
| Estimated tokens of all hints | 147,174 | 148,100 |

Decisions: 10 kept, 137 rejected, 15 with no room. The reasons for the 137: gain less than the margin (122), negative gain (6), new hints on no-skill prompts (4), hints taken from a different skill (2), a loss that the search found (2), too many new hints on prompts of other skills (1).

The first version of the guard kept 0 rewrites. 12 candidates passed the rule, but two skills lost a hint with no clear cause, and the guard removed the candidate with the smallest gain in each round until none was left. The search step replaced that design. The replay of the same 147 rewrites with the search made no model call, did 12 search steps, kept 10 and rejected 2 for a loss of a different skill.

Kept: claude-mem-build-and-release, claude-mem-design-is, cli-anything-openproperty, emil-design-eng, huggingface-community-evals, huggingface-tool-builder, karpathy-guidelines, prototype, research, setup-ts-deep-modules.

With all 147 candidates in the index, the sure hints were 550, but 8 skills lost a hint and the sure hints on no-skill prompts went from 4 to 8. Thus the rule is necessary.

### 8.3 P2: no example prompts, recipe B1

P2 used the 147 rewrites of P1 again (replay) and made 15 model calls for the skills that had no room in P1.

| Value | Before | After |
|---|---|---|
| Sure hints for the correct skill | 144 (11.9%) | 183 (15.1%) |
| Sure or possible hints for the correct skill | 322 (26.6%) | 355 (29.3%) |
| No-skill prompts with a sure hint | 1 of 77 | 1 of 77 |
| Estimated tokens of all hints | 53,647 | 57,714 |

Decisions: 15 kept, 147 rejected. The search did 24 steps. One fragile prompt of the skill claude-mem-backup-setup blocked 9 candidates.

### 8.4 P3: no example prompts, recipe BE1

Recipe BE1 asks the model for a description, a `when_to_use` text and 8 example prompts. The index build uses the example prompts of an overlay entry only when the skill has none of its own. Model calls: 162.

| Value | Before | All 162 candidates | After the rule |
|---|---|---|---|
| Sure hints for the correct skill | 144 (11.9%) | 522 (43.1%) | 174 (14.4%) |
| Sure or possible hints for the correct skill | 322 (26.6%) | 873 (72.1%) | 347 (28.7%) |
| No-skill prompts with a sure hint | 1 of 77 | 4 of 77 | 1 of 77 |
| Estimated tokens of all hints | 53,647 | 148,862 | 64,585 |

With all 162 candidates, no skill had fewer sure hints than before. The set failed for two reasons: 3 new sure hints on no-skill prompts, and 74 candidates that did not pass the rule for one skill. The most frequent reasons in the final decisions were a gain less than the margin (52) and too many new hints on prompts of other skills (35). After the first removal, the skills that lost their rewrite also lost hints to the skills that kept one. After 5 rounds, the search started and used all 40 steps. Decisions: 6 kept, 156 rejected. 29 of the 156 were not measured alone because of the search limit.

An experiment with a rule for the full set gave a second data point. The experiment is a dry run with the same 162 rewrites, and its code is not in the program. In this rule, a candidate fails only if it takes a hint from a different skill, gets a new hint on a no-skill prompt, or has a negative gain. Round 1 removed 5 candidates. With the other 157, the sure hints were 506 (41.8%), the sure or possible hints were 852 (70.4%), and no skill had fewer sure hints than before. But 2 of the 77 no-skill prompts had a sure hint, 1 more than before, with no clear cause. The guard permits no new false hint, thus the search started and kept 21 rewrites (18.4%). The decision for a full set thus depends on one question: is 1 more false hint on 77 no-skill prompts acceptable for 362 more correct hints.

The number 43.1% can have a bias. The same model wrote the test prompts and the example prompts from the same skill body, in separate calls. Section 8.6 gives a measurement with prompts from a different source.

### 8.5 Sure recall for each prompt type

Each cell is: sure hints, then sure or possible hints, as a percentage of the prompts of that type.

| Type | P1 before | P1 after | P2 before | P2 after | P3 after the rule |
|---|---|---|---|---|---|
| Direct | 72.2 / 89.6 | 75.1 / 90.0 | 39.2 / 64.1 | 45.6 / 66.7 | 41.1 / 65.4 |
| Paraphrase | 36.2 / 65.4 | 37.9 / 65.0 | 2.3 / 12.3 | 4.5 / 14.9 | 4.5 / 15.9 |
| Buried | 38.2 / 69.6 | 41.0 / 70.0 | 5.1 / 21.5 | 8.5 / 25.3 | 8.5 / 22.2 |
| Goal | 13.4 / 37.1 | 14.0 / 37.1 | 0.3 / 7.7 | 1.0 / 9.7 | 2.7 / 10.4 |

A description alone finds almost only the direct prompts. Example prompts are the reason that the live index finds paraphrase and buried prompts.

### 8.6 The full BE1 set on hand-labeled prompts

The repository has two sets of prompts with labels that do not come from the optimizer: `prototype/bench/prompts_synth.jsonl` (140 prompts, 85 with a correct skill) and `prototype/bench/holdout_synth.jsonl` (70 prompts, 48 with a correct skill). Three index copies got the same prompts through the hook: no example prompts, the full BE1 set of P3 (162 overlay entries, no rule), and the example prompts of the live install. A prompt is a hit when the hook names one of its correct skills.

| Prompt set | Value | No example prompts | Full BE1 set | Live example prompts |
|---|---|---|---|---|
| Holdout (48) | Sure hit | 28 (58.3%) | 42 (87.5%) | 45 (93.8%) |
| Holdout (48) | Sure or possible hit | 40 (83.3%) | 48 (100%) | 48 (100%) |
| Holdout (22 with no correct skill) | Prompts with a sure hint | 1 | 2 | 2 |
| Bench (85) | Sure hit | 39 (45.9%) | 63 (74.1%) | 79 (92.9%) |
| Bench (85) | Sure or possible hit | 65 (76.5%) | 76 (89.4%) | 85 (100%) |
| Bench (55 with no correct skill) | Prompts with a sure hint | 0 | 2 | 2 |

The example prompts that one Haiku call makes for each skill give most of the gain of the example prompts of the live install, and the false hints are equal. Earlier work used the bench set to fit the calibration of the hook and used the holdout set only to score (report 10). Thus the holdout set is the better comparison. The holdout set is small (48 prompts).

### 8.7 Time limit for the hook

The hook log of the live install had one prompt that took 28,110 ms through the daemon, at a time of heavy load on the computer. The cause is not known. The program now stops a hook call after 3 seconds (`SKV_HOOK_DEADLINE_MS`). The hook then gives no hint, the prompt continues, and the hook log gets a `deadline` event. The hook log also records the time of each call and the wait for the input, thus the next case has data.

## 9. Limits

1. Kumodesu and the optimizer do not make the answers of the agent better. They help the agent find the correct skill at a small cost.
2. The test prompts are synthetic. A model wrote them from the body of the skill. Real prompts of a user can be different. The hook log of the real prompts is the better signal, and the optimizer does not use it yet.
3. 8 prompts for each skill are a small sample. In the prototype, 18 skills got only 4 prompts and 14 skills got 7, because the model answer for their group had fewer usable prompts.
4. One fragile prompt can block many candidates. In the second prototype, one prompt of one skill lost its hint for 9 different candidates, and the search rejected all 9.
5. Round 1 measures all candidates together. The numbers of a rejected candidate in the audit log come from that measurement, not from a measurement of the candidate alone.
6. The model is not deterministic. A second run with `--again` can give a different rewrite. The measurement decides, thus the safety does not depend on the model. A replay (`--replay RUN`) uses the recorded rewrites again and is deterministic.
7. The run id has a resolution of one second. Two runs that start in the same second write to the same run folder. A lock for the state folder is not there yet.
8. A search step costs one index build. The limit of 40 steps for one run keeps a run short, and a candidate above the limit waits for a later run with `--again`.
9. In P3, the same model wrote the test prompts and the example prompts from the same skill body. Thus the P3 numbers can be higher than the numbers for real prompts. The hand-labeled sets of section 8.6 do not have this bias, but they are small (48 and 85 prompts with a correct skill).

## 10. Next steps

1. Use the hook log as a second signal: a kept rewrite must not increase the hints that the agent did not use.
2. Design a decision for a full set of example prompts (recipe BE1) for the skills that have none. The rule for one skill at a time rejects a set that gives 43.1% in place of 11.9% on the test prompts and 87.5% in place of 58.3% on the holdout prompts. A rule for the full set is necessary: for example, no skill has fewer sure hints, and the false hints on no-skill prompts stay below a limit. The experiment of section 8.4 shows that such a rule keeps 157 of 162 rewrites (41.8%) if it permits 1 more false hint. Murmel task 32b04d89 has this work.
3. Do not start option B (a change to the real SKILL.md files) on this evidence. The gain from a new description alone is too small.
4. Add the metric of another work stream: the tokens that the hook puts into the context for each prompt.
5. Give the guard a tolerance for one fragile prompt, and measure if this keeps more good rewrites.
6. Add a lock for the state folder and a run id that cannot collide.
7. Measure the optimizer with the thresholds of arm R6, if R6 replaces R3.
