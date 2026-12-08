# The answers to the outside evaluation

Date: 2026-11-23. Murmel task 0601aafc. Main models: Claude Haiku and Claude Opus. Claude Code 2.1.329.

An outside evaluation of Kumodesu listed eight problems. This document gives the change and the measured numbers for each problem. All numbers come from real Claude Code sessions, unless the text says "offline".

## 1. Short answer

| Problem of the evaluation | Answer | Main numbers | Section |
|---|---|---|---|
| 1. R6 has more false loads and approximately 3,100 more tokens than R1 | The token number was an error of the older test method. The incorrect loads are real, and two new arms decrease them. The default arm keeps the hint policy of R6, because the two arms did not satisfy the rules for recall and quality. | In one batch, R6 uses 31 to 39 more tokens than R1. With two runs on 979 prompts, R7L has 27 percent fewer incorrect loads than the default policy and no measured recall loss. R7S has 45 percent fewer and loses 2.0 points of recall. | 3 |
| 2. Opus was not tested sufficiently | An end-to-end test on Opus is complete: 770 sessions on 110 prompts. | Recall of the default arm: 98.4 percent with 5 incorrect loads. Opus loaded 98 percent of the gold skills with a sure hint. | 4 |
| 3. The test of the answer quality was not complete | The test is complete on Haiku and Opus: 540 answers with a rubric and a judge model. | The correct skill adds 57 points of 100 on Haiku and 61 on Opus. Against the full native list, the default arm has 28 more points on Haiku. On Opus it has the same score with 46 percent fewer input tokens. | 5 |
| 4. Dictation errors lose skills | The loss is measured on two sets. The lower limits decrease it. A correction method for the words was built, measured and rejected. | With dictation errors, the default arm loaded 104 of 112 gold skills. R1 loaded 94. | 6 |
| 5. The changes to `skillOverrides` need careful handling | The installer keeps the entries of the user, and only `kumodesu apply` changes the settings file, after a backup. | 8 rules, each with conditions in the install test | 7 |
| 6. The installer, the documents and the benchmark did not agree | They name one default arm, R7. A test fails if they become different. | Install test: 131 conditions pass for the default arm | 8 |
| 7. Seven ideas | Five are in the program. Two were measured and not built. | The table of section 9 | 9 |
| 8. The license | The README gives the terms in the install section and in the license section. | | 10 |

The two most important results:

1. With the default arm, Claude Haiku loaded 92 percent of the necessary skills on 979 prompts. The skills use approximately 400 tokens in the first request. The full native list of the same setup uses 20,689 tokens.
2. Two stricter arms, R7L and R7S, remove 27 to 45 percent of the incorrect loads. They are not the default arm. R7S loses 2.0 points of recall, and R7L had a lower answer quality in a test of 27 cases. The owner of an install can select them.

## 2. The method

### 2.1 The terms

| Term | Meaning |
|---|---|
| Arm | One configuration of the benchmark |
| Gold skill | A skill that the label of a prompt names as necessary |
| Sure skill | A skill with a confidence of the sure limit or more. The hint tells the model to load it. |
| Possible skill | A skill with a confidence between the possible limit and the sure limit |
| Recall | The percentage of the gold skills that the model loaded |
| Precision | The percentage of the loaded skills that are gold skills or permitted skills |
| Incorrect load | A loaded skill that is not a gold skill and not a permitted skill |
| False load rate | The percentage of the prompts with no gold skill where the model loaded a skill |

### 2.2 The prompt sets

| Set | Prompts | Gold skills | Prompts with no gold skill | Source |
|---|---|---|---|---|
| 208 set | 208 | 114 | 109 | Written prompts and real prompts of the author, with labels |
| Holdout set | 110 | 64 | 56 | Newer prompts. The calibration did not use them. |
| Dictation set | 71 | 53 | 26 | Prompts with dictation errors from a fixed word map |
| Dictation set 2 | 90 | 59 | 40 | Holdout prompts. A model wrote 2 to 4 dictation errors into each prompt. |
| Generated set | 200 | 150 | 50 | A random sample of the 636 generated prompts of `docs/10-calibration-thresholds.md` |
| Confirmation set | 300 | 225 | 75 | A second random sample of the generated prompts, with no prompt of the generated set |
| Quality cases | 27 | 27 | 0 | Tasks with a rubric. Each task needs one skill. |

The 208 set selected the limits of arm R6 in an earlier test. The holdout set and the two samples of generated prompts did not. No decision of this work used the confirmation set before the last comparison of section 3.5. The private sets are not in the public repository.

### 2.3 The arms

| Arm | Native skill list | Sure limit | Possible limit | Text for the possible skills | Other rules |
|---|---|---|---|---|---|
| AN | No skills | No hook | No hook | No hook | The base for the token numbers |
| A0 | All 162 skills | No hook | No hook | No hook | Claude Code with no router |
| R1 | No skills | 0.6 | 0.15 | Strict: "load one only if it clearly fits" | 4 sure skills at most |
| R6 | No skills | 0.4 | 0.1 | Open: "load each one that could help" | 4 sure skills at most |
| R7 | 11 core skills, name only | 0.4 | 0.1 | Open | 4 sure skills at most. The default arm of the installer. |
| R7L | 11 core skills, name only | 0.4 | 0.1 | Open. Strict for a weak possible skill with no sure skill. | Lead rule, 3 sure skills at most, hint budget of 1,200 characters |
| R7S | 11 core skills, name only | 0.4 | 0.1 | Mixed (section 3.3) | As R7L |
| P7 | No skills | 0.4 | 0.1 | Mixed | As R7L |
| C6 | 11 core skills, name and description | 0.4 | 0.1 | Mixed | As R7L |

R7, R7L and R7S are arms of the installer. P7 and C6 are test arms for the native list. Section 3.3 has the test arms X1 to X6. `prototype/bench/eval_arms.json` has the configuration of all test arms. The 11 core skills of the benchmark are the core skills of the setup of the author. Two examples are a skill for a security audit and a skill for research.

### 2.4 The sessions

Each run is one Claude Code session (`claude -p`) with one prompt, in a project folder that has only the settings of the arm. The instruction file of the user is off. The runner puts the arms of one prompt one after the other. Thus the arms of one batch get the same Claude Code version and the same load of the service. Compare the token numbers only in one batch. Section 3.1 shows why.

The calibration of the confidence is cross-fit on the 208 set: each half of the set uses the weights of the other half. The other sets use the weights of the full 208 set.

The daemon and the sessions operated at low priority with 2 threads on a computer with 16 GB of memory. Other work operated on the computer during the tests. Thus the hook times in this document are higher than the times of `docs/07-install-plan.md`.

## 3. Problem 1: arm R6 has more false loads and more tokens than arm R1

The evaluation used two numbers of `docs/06-e2e-ab.md` for the 208 set. The first number is a false load rate of 4.6 percent for R6 against 1.8 percent for R1. The second number is approximately 3,100 more tokens for R6. The first number is correct, and this section has the change that decreases it. The second number is an error of the method of the older test.

### 3.1 The token number

The older test did the R1 runs on one day and the runs of R4, R5 and R6 on a later day. Each of the three later arms had approximately 3,100 more tokens in the first request than R1. R4 has the same hint text as R1 and had 27,332 tokens, thus the hint text is not the cause. Between the two days, the first request of all sessions became larger.

| Batch | AN | R1 | R6 | R6 minus R1 |
|---|---|---|---|---|
| Older test, 208 set, R1 and R6 on different days | 22,971 | 24,216 | 27,303 | 3,087 |
| This work, holdout set, one batch | 18,286 | 18,561 | 18,600 | 39 |
| This work, 208 set, one batch | Not measured | 18,516 | 18,547 | 31 |

The numbers are the mean tokens of the first request. In one batch, R6 uses 31 to 39 more tokens than R1 for each prompt, not 3,100. A control at the end of the batch did the AN and R1 runs again for 12 prompts, some hours after the first runs. The token numbers were equal for each prompt.

### 3.2 The source of the incorrect loads

The table shows the hints and the loads of arm R6 on 389 prompts (the holdout set, the 208 set and the dictation set). A hint is "alone" when the prompt has no sure skill.

| Hint of R6 | Confidence | Hints | Correct loads | Incorrect loads |
|---|---|---|---|---|
| Sure | 0.6 or more | 212 | 188 | 4 |
| Sure | 0.4 to 0.6 | 77 | 29 | 6 |
| Possible, with a sure skill | 0.2 to 0.4 | 71 | 7 | 6 |
| Possible, with a sure skill | 0.1 to 0.2 | 97 | 7 | 8 |
| Possible, alone | 0.2 to 0.4 | 42 | 8 | 4 |
| Possible, alone | 0.1 to 0.2 | 57 | 2 | 3 |

The possible tier gives 21 of the 31 incorrect loads and only 24 of the 241 correct loads. The cause is the open text of R6 for this tier: "Load each one that could help with this task". The model does what the text says.

### 3.3 The changes

Four changes are in the program. Each one is a setting, and the old arms did not change. The arms R7L and R7S use these settings. The default arm, R7, does not use them, and section 3.5 gives the cause.

1. The mixed text for the possible tier (`SKV_GRAY_TEXT=mixed`). With a sure skill in the hint, the possible skills get this text: "Load one only when this task is the work that its description names. A shared word is not sufficient." When the prompt has no sure skill and the best possible skill has a confidence of 0.2 or more, the open text of R6 stays. When that confidence is less than 0.2, the possible skills get the first text.
2. The lead rule (`SKV_GRAY_LEAD=1`). Section 9.3 describes it.
3. A maximum of 3 sure skills (`SKV_SURE_MAX=3`).
4. A hint budget of 1,200 characters (`SKV_HINT_BUDGET=1200`). Section 9.1 describes it.

Seven test arms compared the parts of these changes on the holdout set and the 208 set. The two sets have 318 prompts, 178 gold skills and 165 prompts with no gold skill. Each arm has a sure limit of 0.4 and a possible limit of 0.1, as R6, and no native skills.

| Arm | Change from R6 | Recall | False loads | Incorrect loads | Precision | Hint characters |
|---|---|---|---|---|---|---|
| R1 | Limits 0.6 and 0.15, strict text | 92.7 | 7 | 7 | 96.2 | 384 |
| R6 | | 95.5 | 14 | 28 | 87.2 | 474 |
| X1 | First text for all possible skills, long description, 3 sure skills | 92.1 | 7 | 10 | 94.6 | 546 |
| X2 | Long description | 95.5 | 15 | 28 | 87.2 | 515 |
| X3 | Mixed text, long description, 3 sure skills | 94.4 | 7 | 11 | 94.3 | 531 |
| X4 | Lead rule, no possible skill alone with less than 0.2, 3 sure skills | 94.4 | 15 | 21 | 90.0 | 387 |
| X5 | X4 with the strict text for possible skills alone | 94.4 | 11 | 18 | 91.1 | 385 |
| X6 | Mixed text, lead rule, 3 sure skills | 95.5 | 10 | 12 | 93.9 | 430 |

The column "False loads" is the number of the 165 prompts with no gold skill where the model loaded a skill. A long description has 160 characters for each possible skill, and the default is 90.

The results:

1. The text of the possible tier decides the incorrect loads. X4 shows 25 percent fewer skills than R6 with the same open text, and the false loads do not decrease. X3 shows almost the same skills as R6 with the mixed text, and the incorrect loads decrease from 28 to 11.
2. The first text for all possible skills (X1) loses recall, because a prompt with no sure skill needs the open text.
3. On these 318 prompts, X6 has the recall of R6 with 12 incorrect loads against 28, and with hints that are 9 percent shorter. X6 plus the hint budget is the hint policy of arm R7S. Section 3.4 has the native list, and section 3.5 has the test of the full arms on more prompts. That test changed the decision.

### 3.4 The native skill list of the default arm

A setup can have standing instructions. A standing instruction tells the agent to load a skill by name with the Skill tool, for example in the instruction file of the user. With no native skills, the Skill tool refuses such a call. For this reason, the installer kept a small set of core skills in the native list before this work (arm R3). This work measured the cost of that list, and it measured a list that has only the names.

Three arms have the hint policy of section 3.3. Only the native list is different.

| Arm | Native skill list | Tokens that the list adds to each request |
|---|---|---|
| P7 | No skills | 0 |
| C6 | 11 core skills, each with its name and its description | 1,866 |
| R7S | The same 11 skills, each with only its name (the value `name-only` in `skillOverrides`) | 91 |

A session has approximately 3 requests. Thus the full core list adds approximately 5,000 input tokens to each session, for each prompt, with or without a skill.

`prototype/bench/standing.py` is the test of a standing instruction. Each session gets one line in the system prompt: "Standing instruction of the user: before you answer, load the NAME skill with the Skill tool." The user prompt does not name the skill. The test uses five core skills, with 3 sessions for each skill on Haiku and 2 sessions on Opus.

| Model | Arm | Sessions | The Skill tool loaded the skill | The model got the skill text |
|---|---|---|---|---|
| Haiku | P7 | 15 | 0 | 8 |
| Haiku | C6 | 15 | 15 | 15 |
| Haiku | R7S | 15 | 15 | 15 |
| Opus | P7 | 10 | 0 | 5 |
| Opus | C6 | 10 | 10 | 10 |
| Opus | R7S | 10 | 10 | 10 |

With no native skills, the Skill tool refused each call. In half of those sessions, the model found the skill file with a different tool. In the other half, it answered with no skill. With only the names in the list, the standing instruction operated in each session. The token cost is 5 percent of the cost of the full core list.

Thus the arms R7, R7L and R7S use the list mode `names`. The installer has the modes `none`, `core`, `names` and `keep` (`--list MODE`).

### 3.5 The test of the full arms

The test of section 3.3 used 318 prompts and arms with no native skills. This test uses the full arms and all six prompt sets: 979 prompts, 665 gold skills and 356 prompts with no gold skill. All runs are Haiku sessions of one batch.

| Arm | Recall | Incorrect loads | Precision | False load rate | Hint characters | First request | Total input |
|---|---|---|---|---|---|---|---|
| R6 | 93.2 (620/665) | 157 | 80.5 | 4.8 (17/356) | 557 | 18,606 | 53,472 |
| R7 | 92.2 (613/665) | 156 | 80.5 | 5.6 (20/356) | 554 | 18,695 | 54,098 |
| R7L | 92.2 (613/665) | 112 | 85.1 | 4.2 (15/356) | 483 | 18,668 | 53,544 |
| R7S | 91.3 (607/665) | 83 | 88.4 | 4.2 (15/356) | 496 | 18,672 | 53,014 |

The next table shows the differences on the same prompts, with 95 percent bootstrap intervals.

| Comparison | Recall, points | False load rate, points | Total input tokens |
|---|---|---|---|
| R7 minus R6 | -1.1 (-2.3 to +0.2) | +0.8 (-0.8 to +2.5) | +626 (+108 to +1,146) |
| R7L minus R6 | -1.1 (-2.3 to +0.2) | -0.6 (-2.2 to +1.1) | +72 (-448 to +623) |
| R7S minus R6 | -2.0 (-3.5 to -0.6) | -0.6 (-2.5 to +1.4) | -458 (-966 to +52) |
| R7L minus R7 | 0.0 (-1.2 to +1.2) | -1.4 (-3.1 to +0.3) | -554 (-1,163 to +110) |
| R7S minus R7 | -0.9 (-2.4 to +0.5) | -1.4 (-3.4 to +0.6) | -1,084 (-1,605 to -578) |

The last table shows each set. Each cell has the number of gold skills that the model loaded, and then the number of incorrect loads.

| Set | Gold skills | R6 | R7 | R7L | R7S |
|---|---|---|---|---|---|
| 208 set | 114 | 107, 13 | 107, 14 | 105, 9 | 107, 8 |
| Holdout set | 64 | 63, 15 | 61, 16 | 64, 7 | 63, 4 |
| Dictation set | 53 | 47, 3 | 49, 3 | 47, 3 | 46, 2 |
| Dictation set 2 | 59 | 55, 6 | 55, 6 | 55, 3 | 54, 5 |
| Generated set | 150 | 142, 48 | 139, 50 | 139, 43 | 136, 27 |
| Confirmation set | 225 | 206, 72 | 202, 67 | 203, 47 | 201, 37 |
| All sets | 665 | 620, 157 | 613, 156 | 613, 112 | 607, 83 |

The results:

1. R6 and R7 have the same hint policy, and the hook gives them the same hints. Only the names list and the run are different. The two runs are 7 gold skills apart, which is 1.1 points. Thus a difference of 1 point between two arms is not larger than the noise of this test.
2. R7S has 47 percent fewer incorrect loads than R7 (83 against 156). It uses 1,084 fewer input tokens for each prompt, which is 2 percent. Its recall is 0.9 points lower than the recall of R7 and 2.0 points lower than the recall of R6. The interval against R6 does not include 0.
3. R7L has 28 percent fewer incorrect loads than R7 (112 against 156). It loaded the same number of gold skills as R7, and 7 fewer than R6.
4. The four labeled sets show no recall cost of the stricter arms. R6 loaded 272 of the 290 gold skills, R7 272, R7L 271 and R7S 270. The two sets of generated prompts show the cost: R6 loaded 348 of 375, R7 341, R7L 342 and R7S 337.
5. On the 208 set of the evaluation, the false load rate is 4.6 percent for R1 (5 of 109). It is 8.3 for R6, 9.2 for R7, and 6.4 for R7L and R7S.

The cause of the lost gold skills. In five of the six sets (679 prompts), 14 gold skills are a possible skill beside a different sure skill. R6 gave a hint for all 14, and the model loaded 13. R7S gave a hint for 11, because the lead rule removes 3, and the model loaded 6. The strict text tells the model to load a possible skill only when the task is clearly its work, and the model obeys. In 7 of the 14 cases, the sure skill is incorrect: the search puts an incorrect skill before the gold skill. A stricter text cannot repair an incorrect search order.

One more text was tested and rejected. It told the model to compare the possible skills with the sure skill and to load the better one. On a tuning set of 139 prompts, this text loaded 115 gold skills against 111 for R7S. On the confirmation set, it loaded 200 against 201. The gain did not occur again, thus the text is not in the program.

The two costs are different in size. An incorrect load costs input tokens: the difference between R7 and R7S is 2 percent of the input tokens of a session. A gold skill that the model does not load costs quality. On the same task, an answer with the correct skill has 57 more rubric points of 100 (section 5).

The rule for the default arm was written before the data of the confirmation set came. The rule has two parts. A stricter policy can become the default only if its recall on all prompts is not lower than the recall of R6 minus 1.0 point. From the policies that satisfy this, the policy with the fewest incorrect loads becomes the default. R7L has -1.1 points and R7S has -2.0 points. Thus no stricter policy satisfied the rule after one run.

Result 1 shows that one run cannot decide a difference of 1 point. For this reason, R7L and R7S got a second run on all 979 prompts, which is 1,958 more sessions. The open policy has two runs in the first batch: R6 and R7. The rule for the second run was written before the run. A stricter policy has no measured recall loss if its two runs together have 1,220 gold loads or more. That number is the mean of the two open runs minus 1.0 point.

| Hint policy | Gold skills loaded, run 1 | Run 2 | Mean recall | Incorrect loads, run 1 | Run 2 | Mean |
|---|---|---|---|---|---|---|
| Open (R6 and R7) | 620 | 613 | 92.7 | 157 | 156 | 156.5 |
| R7L | 613 | 615 | 92.3 | 112 | 117 | 114.5 |
| R7S | 607 | 600 | 90.8 | 83 | 89 | 86.0 |

| Mean of the two runs, minus the open policy | Recall, points | Incorrect loads |
|---|---|---|
| R7L | -0.4 (-1.4 to +0.6) | -42.0 (-60.5 to -24.0) |
| R7S | -2.0 (-3.2 to -0.8) | -70.5 (-90.0 to -52.0) |

The hook gave the same hints in the two runs of each arm. Only the decisions of the model changed. Between the two runs of one policy, 10 to 17 of the 979 prompts got a different number of gold skills. `prototype/bench/repl_e2e.py` makes these tables.

The results of the second run:

1. R7L satisfies the rule, with 1,228 gold loads in two runs. Its recall is 0.4 points lower than the recall of the open policy, and the interval includes 0. It has 27 percent fewer incorrect loads, and that interval does not include 0.
2. R7S does not satisfy the rule, with 1,207 gold loads. Its recall is 2.0 points lower, and the interval does not include 0. It has 45 percent fewer incorrect loads. The loss is in the two sets of generated prompts: -2.5 points (interval -4.2 to -1.0). On the four labeled sets, the difference is -1.2 points, and the interval includes 0.
3. The only difference between R7L and R7S is the text for a possible skill beside a sure skill. Thus the strict text of R7S is the cause of the recall loss with Haiku. The lead rule, the maximum of 3 sure skills and the hint budget have no measured recall loss.

The quality test of section 5 also got a second run on Haiku for these arms, which is 108 more answers. The rule for this run was written before the run. A stricter policy has a quality cost if two conditions are true. The mean score of its runs is lower than the mean score of the open runs. The interval of the paired difference does not include 0.

| Hint policy | Score, run 1 | Score, run 2 | Mean score | Mean minus the open policy |
|---|---|---|---|---|
| Open (R6 and R7) | 74.1 and 76.5 | 72.8 and 74.1 | 74.4 | |
| R7L | 65.4 | 67.9 | 66.7 | -7.7 (-14.8 to -1.2) |
| R7S | 70.4 | 72.8 | 71.6 | -2.8 (-8.0 to +2.5) |

By this rule, R7L has a quality cost. Three of the 27 cases give most of the difference. In each of these cases, each arm loaded the same skill and no other skill. Thus the test shows no mechanism for the difference, and 27 cases are a small sample. `prototype/bench/quality_repl.py` makes this table.

The decision uses the two rules. R7L satisfies the recall rule, but it does not satisfy the quality rule. R7S does not satisfy the recall rule. Thus the default arm R7 keeps the hint policy of R6. R7L and R7S stay in the installer for an owner who prefers fewer incorrect loads. A larger quality test can change the decision for R7L, because its recall has no measured loss and it has 27 percent fewer incorrect loads.

With Opus, the three arms loaded the same 63 of the 64 gold skills of the holdout set (section 4). They had 5, 4 and 2 incorrect loads. Section 9.3 has two rules that remove incorrect hints with no measured loss. All arms use them.

## 4. Problem 2: Opus was not tested sufficiently

The evaluation said that the benchmarks used Haiku, and that Opus loads a hinted skill less frequently. An older sample of 40 prompts gave that result: Opus loaded the skill after 23 of 26 correct hints.

This work did the end-to-end test on Opus (`claude-opus-5-5`) with the 110 prompts of the holdout set, 770 sessions in all. The table shows Opus and Haiku on the same prompts.

| Model | Arm | Recall | Precision | False load rate | Incorrect loads | First request | Total input |
|---|---|---|---|---|---|---|---|
| Opus | AN | 0.0 | No loads | 0.0 (0/56) | 0 | 17,533 | 43,122 |
| Opus | R1 | 96.9 (62/64) | 97.0 | 3.6 (2/56) | 2 | 17,808 | 50,735 |
| Opus | R6 | 98.4 (63/64) | 93.2 | 3.6 (2/56) | 5 | 17,847 | 51,493 |
| Opus | R7 | 98.4 (63/64) | 93.2 | 5.4 (3/56) | 5 | 17,936 | 48,807 |
| Opus | R7L | 98.4 (63/64) | 94.4 | 7.1 (4/56) | 4 | 17,903 | 48,961 |
| Opus | R7S | 98.4 (63/64) | 97.0 | 3.6 (2/56) | 2 | 17,906 | 48,226 |
| Opus | C6 | 96.9 (62/64) | 95.7 | 5.4 (3/56) | 3 | 19,681 | 52,903 |
| Haiku | R1 | 95.3 (61/64) | 97.0 | 3.6 (2/56) | 2 | 18,561 | 51,426 |
| Haiku | R6 | 98.4 (63/64) | 82.4 | 8.9 (5/56) | 15 | 18,600 | 53,329 |
| Haiku | R7 | 95.3 (61/64) | 80.7 | 10.7 (6/56) | 16 | 18,689 | 53,751 |
| Haiku | R7L | 100.0 (64/64) | 91.2 | 7.1 (4/56) | 7 | 18,656 | 53,985 |
| Haiku | R7S | 98.4 (63/64) | 94.5 | 5.4 (3/56) | 4 | 18,659 | 53,867 |
| Haiku | C6 | 98.4 (63/64) | 93.3 | 5.4 (3/56) | 5 | 20,434 | 57,969 |

The token columns are the mean input tokens of the first request and of the full session. The Opus runs are three batches: AN, R1 and R6, then R7S and C6, then R7 and R7L. Compare the total input only in one batch.

The second table shows how frequently each model loaded a gold skill after a hint.

| Model | Arm | Gold skills with a sure hint: loaded | Gold skills with only a possible hint: loaded |
|---|---|---|---|
| Opus | R1 | 56 of 57 | 6 of 6 |
| Opus | R6 | 60 of 61 | 3 of 3 |
| Opus | R7 | 60 of 61 | 3 of 3 |
| Opus | R7L | 60 of 61 | 3 of 3 |
| Opus | R7S | 60 of 61 | 3 of 3 |
| Haiku | R1 | 56 of 57 | 5 of 6 |
| Haiku | R6 | 60 of 61 | 3 of 3 |
| Haiku | R7 | 60 of 61 | 1 of 3 |
| Haiku | R7L | 61 of 61 | 3 of 3 |
| Haiku | R7S | 61 of 61 | 2 of 3 |

The results:

1. Opus loads a hinted gold skill as frequently as Haiku: 98 percent of the sure hints and all 18 possible hints. The older result did not occur again with this model version and these hint texts. A stronger hint text for Opus is not necessary.
2. Opus loads fewer incorrect skills than Haiku. With the open text of R6 and R7, Opus had 5 incorrect loads in each arm, and Haiku had 15 and 16.
3. On Opus, the four arms with the limits 0.4 and 0.1 have the same recall: 63 of 64 gold skills. The strict arm R7S has 2 incorrect loads against 5 for R7. Thus, on this set, the strict text has no recall cost with Opus.
4. R6 and R7 have the same hint policy. With Haiku, they loaded 63 and 61 of the 64 gold skills. This difference is the noise between two runs.
5. The hint and the names list of R7 add approximately 400 tokens to the first request of Opus (17,936 against 17,533 for AN). In one batch, R7S has 4,678 fewer total input tokens than C6 (interval 3,085 to 6,324).

A second Opus test used the 31 most difficult prompts of all sets for a strict arm. In each of these prompts, R6 names a gold skill only in the possible tier. The 31 prompts have 36 gold skills.

| Arm | Gold skills loaded (36) | Incorrect loads |
|---|---|---|
| R6 | 32 | 5 |
| R7L | 28 | 6 |
| R7S | 29 | 5 |

14 of the 36 gold skills are a possible skill beside a different sure skill. The lead rule of R7L and R7S removes the hint of 3 of them. Opus loaded 8 of the other 11 with the open text and 8 of 11 with the strict text. Thus, with Opus, the strict text loses no gold skill, and the lead rule is the cause of the full difference to R6. The selection of these prompts helps R6, because R6 defines the set.

Limit of this test: one prompt set of 110 prompts, one run for each prompt, and 31 selected prompts. The intervals for the recall differences between the arms all include 0.

## 5. Problem 3: the test of the answer quality was not complete

The evaluation said that one question had no complete answer: does the correct skill make the answer better?

### 5.1 The method

The test has 27 cases. Each case is a task that needs one skill, with a rubric. A rubric is a list of 3 facts that a correct answer must contain. The facts come from the skill text. A judge model (Claude Sonnet) gives each answer a score: the percentage of the 3 facts that the answer contains. The judge gets the question, the rubric and the answer. It does not get the name of the arm.

The intervals are 95 percent bootstrap intervals of the paired difference on the same cases.

### 5.2 The older test

The data of the older test was complete on the disk (27 cases, 4 arms, Haiku), but no report showed it. `prototype/bench/quality.py report` makes the report. A2 and B3 are arms of the first prototype: A2 has a search command, and B3 has a hook with a judge model.

| Arm | Mean score | Correct skill loaded, percent | Difference to AN | Interval |
|---|---|---|---|---|
| AN, no skills | 17.3 | 0.0 | | |
| A0, full native list | 48.1 | 66.7 | +30.9 | +13.6 to +48.1 |
| A2 | 56.8 | 88.9 | +39.5 | +23.5 to +55.6 |
| B3 | 64.2 | 96.3 | +46.9 | +33.3 to +60.5 |

On the same case, an answer with the correct skill had 49.8 more points than an answer with no skill (interval +36.8 to +62.8).

### 5.3 The new test

The new test has the arms of this document, on Haiku and on Opus: 27 cases for each arm, 432 answers in all. The token columns are the input tokens of all requests of one case.

| Model | Arm | Mean score | Correct skill loaded, percent | Difference to AN | Difference to A0 | Mean input tokens | Median input tokens |
|---|---|---|---|---|---|---|---|
| Haiku | AN | 12.3 | 0.0 | | | 65,654 | 56,225 |
| Haiku | A0 | 48.1 | 51.9 | +35.8 (+21.0 to +51.9) | | 138,696 | 118,466 |
| Haiku | R1 | 66.7 | 100.0 | +54.3 (+40.7 to +67.9) | +18.5 (+2.5 to +35.8) | 71,507 | 60,145 |
| Haiku | R6 | 74.1 | 100.0 | +61.7 (+48.1 to +74.1) | +25.9 (+13.6 to +39.5) | 74,298 | 53,888 |
| Haiku | R7 | 76.5 | 100.0 | +64.2 (+49.4 to +77.8) | +28.4 (+13.6 to +44.4) | 87,422 | 55,603 |
| Haiku | R7L | 65.4 | 100.0 | +53.1 (+37.0 to +67.9) | +17.3 (0.0 to +33.3) | 77,320 | 59,781 |
| Haiku | R7S | 70.4 | 100.0 | +58.0 (+44.4 to +70.4) | +22.2 (+7.4 to +38.3) | 70,547 | 53,849 |
| Haiku | C6 | 67.9 | 100.0 | +55.6 (+40.7 to +69.1) | +19.8 (+6.2 to +34.6) | 80,288 | 68,139 |
| Opus | AN | 19.8 | 0.0 | | | 47,886 | 52,919 |
| Opus | A0 | 82.7 | 96.3 | +63.0 (+48.1 to +76.5) | | 110,798 | 91,535 |
| Opus | R1 | 75.3 | 96.3 | +55.6 (+40.7 to +69.1) | -7.4 (-13.6 to -1.2) | 60,232 | 55,769 |
| Opus | R6 | 82.7 | 100.0 | +63.0 (+48.1 to +76.5) | 0.0 (-7.4 to +8.6) | 58,826 | 54,811 |
| Opus | R7 | 80.2 | 100.0 | +60.5 (+46.9 to +74.1) | -2.5 (-8.6 to +3.7) | 59,357 | 52,379 |
| Opus | R7L | 79.0 | 100.0 | +59.3 (+44.4 to +74.1) | -3.7 (-8.6 to +1.2) | 61,457 | 39,902 |
| Opus | R7S | 84.0 | 100.0 | +64.2 (+50.6 to +76.5) | +1.2 (-7.4 to +9.9) | 49,673 | 40,170 |
| Opus | C6 | 82.7 | 100.0 | +63.0 (+49.4 to +76.5) | 0.0 (-8.6 to +9.9) | 56,669 | 51,408 |

The results:

1. The correct skill makes the answer better. On the same case, an answer with the correct skill has 57.2 more points on Haiku (interval +44.5 to +69.6). On Opus, it has 61.0 more points (interval +47.7 to +73.5).
2. On Haiku, the full native list (A0) loaded the correct skill in only 52 percent of the cases. Each arm with the hook loaded it in all cases. The default arm R7 has 28.4 more points than A0. It uses 51,274 fewer input tokens for each case (interval 28,530 to 74,073), which is 37 percent fewer.
3. On Opus, the full native list loaded the correct skill in 96 percent of the cases. Thus the hook does not increase the score on Opus: R7 has -2.5 points against A0, and the interval includes 0. On Opus, the hook gives the same score with 46 percent fewer input tokens (59,357 against 110,798, interval of the difference 42,635 to 61,072).
4. R6 and R7 have the same hint policy. The score of R7 minus the score of R6 is +2.5 points on Haiku (interval -7.4 to +11.1). On Opus, it is -2.5 points (interval -8.6 to +3.7). This is the noise of the test.
5. On Haiku, the two arms with fewer hints have a lower score than R7. R7L has -11.1 points (interval -23.5 to 0.0), and R7S has -6.2 points (interval -12.3 to 0.0). Each of these arms loaded the correct skill in each case, and this test cannot give the cause of the difference. On Opus, the three arms are not different. R7L has -1.2 points against R7 (interval -4.9 to +2.5), and R7S has +3.7 points (interval -2.5 to +11.1).
6. On Opus, the score of R1 is 7.4 points lower than the score of A0, and the interval does not include 0.
7. On Haiku, the mean input tokens of R7 are 13,125 more than those of R6, and the medians are almost equal (55,603 and 53,888). Three cases with many tool calls make the mean of R7 high. The interval of the difference is -4,952 to +35,045 and includes 0.
8. A second run of R6, R7, R7L and R7S on Haiku gave the scores 72.8, 74.1, 67.9 and 72.8, with 108 more answers. Section 3.5 compares the two runs of each hint policy.

Limits of this test: 27 cases, one run for each case and one judge model. The facts of a rubric come from the skill. Thus the score shows if the answer uses the skill. It is not a general measure of quality.

## 6. Problem 4: dictation errors

The evaluation said that dictation errors lose skills. A dictation error is an incorrect word that a speech-to-text program writes, for example "pie test" for "pytest". This work measured the loss on two sets, and it built and measured a correction method.

### 6.1 The two sets

The older dictation set has 71 prompts. Its errors come from a fixed word map, and the map has many errors in the names of products and skills. This is the most difficult type of error. The new dictation set 2 has 90 prompts of the holdout set. A model wrote 2 to 4 dictation errors into each prompt, with no knowledge of the skills. The two sets have the clean text of each prompt.

### 6.2 The loss with no model (offline)

The table shows the percentage of the gold skills that the hook names, with the limits 0.4 and 0.1.

| Set | Gold skills | Clean text: sure hint | Clean text: sure or possible hint | Dictation text: sure hint | Dictation text: sure or possible hint |
|---|---|---|---|---|---|
| Dictation set | 53 | 94.3 | 100.0 | 75.5 | 92.5 |
| Dictation set 2 | 59 | 94.9 | 100.0 | 89.8 | 96.6 |

The dictation errors move gold skills from the sure tier to the possible tier. They also remove 3 to 8 percent of the gold skills from the hint. The possible tier keeps most of the skills that the sure tier loses.

### 6.3 The loss in real sessions

The table shows the recall of real Haiku sessions. Each set has two texts for each prompt: the clean text and the text with dictation errors.

| Set | Arm | Recall, clean text | Recall, dictation text | Loss, points | Incorrect loads, dictation text |
|---|---|---|---|---|---|
| Dictation set | R1 | 98.1 (52/53) | 77.4 (41/53) | 20.8 | 3 |
| Dictation set | R6 | 98.1 (52/53) | 88.7 (47/53) | 9.4 | 3 |
| Dictation set | R7 | 98.1 (52/53) | 92.5 (49/53) | 5.7 | 3 |
| Dictation set | R7L | 96.2 (51/53) | 88.7 (47/53) | 7.5 | 3 |
| Dictation set | R7S | 100.0 (53/53) | 86.8 (46/53) | 13.2 | 2 |
| Dictation set 2 | R1 | 94.9 (56/59) | 89.8 (53/59) | 5.1 | 1 |
| Dictation set 2 | R6 | 98.3 (58/59) | 93.2 (55/59) | 5.1 | 6 |
| Dictation set 2 | R7 | 94.9 (56/59) | 93.2 (55/59) | 1.7 | 6 |
| Dictation set 2 | R7L | 100.0 (59/59) | 93.2 (55/59) | 6.8 | 3 |
| Dictation set 2 | R7S | 98.3 (58/59) | 91.5 (54/59) | 6.8 | 5 |

The results:

1. With the older limits of R1, the errors of the word map lose 21 points of recall. With the limits 0.4 and 0.1, the loss is 6 to 13 points. Thus the lower sure limit gives back more than one third of the loss.
2. With the errors that a model wrote (dictation set 2), the loss is 2 to 7 points for each arm.
3. The two sets together have 112 gold skills. With the dictation text, R1 loaded 94 of them, R6 102, R7 104, R7L 102 and R7S 100. The differences between the four arms with the lower limits are not larger than the noise between two runs.

Dictation errors continue to lose skills. The default arm R7 loaded 108 of the 112 gold skills with the clean text and 104 with the dictation text. Section 12 has two follow-up tasks for this problem.

### 6.4 The correction method

The method gives each word a sound code. Some words of a prompt are not in the index. If such a word has the sound code of an important index word, the search also uses the index word. The test had 4 variants of the method, on the two dictation sets and on the clean sets.

| Set | Change of the gold skills with a sure hint | Change of the incorrect hints on clean prompts |
|---|---|---|
| Dictation set | +3.7 points | |
| Dictation set 2 | 0.0 points | |
| Clean sets | | 3 to 5 percent more |

The numbers are for the best variant. The method helps only on the set whose errors come from the word map, and it adds incorrect hints for clean prompts. The rule for this change was: it goes into the program only if it adds recall and adds no incorrect hints. The method did not satisfy the rule, thus it is not in the program.

The fix for dictation errors is the hint policy, not a correction of the words. The lower sure limit of 0.4 and the possible tier keep the skills that the errors make weaker.

## 7. Problem 5: the native skill list and `skillOverrides`

The evaluation said that the changes to `skillOverrides` in `~/.claude/settings.json` need careful handling. Before this work, the installer wrote its value for each skill, and a later sync was able to write the list again. These rules are in the program at this time:

| Rule | Evidence |
|---|---|
| An entry that the user wrote in `skillOverrides` stays. The install and the sync do not change it. | Install test, group "user entries" |
| A skill that the user set to `off` or `user-invocable-only` is not in the index. The hook does not name it. | Install test |
| A new skill after the install does not change the settings file. `kumodesu apply --dry-run` shows the change, and `kumodesu apply` writes it after a backup. | Install test |
| The uninstall removes what the install and `kumodesu apply` wrote, and nothing else. | Install test |
| `kumodesu status` shows the skills that are in the index and not in the list plan (drift). | Install test |
| `kumodesu status` shows the plugin skills. Claude Code cannot hide one plugin skill with `skillOverrides`. | The status output of the test install: 58 plugin skills, 23,222 characters |
| A skill with `disable-model-invocation: true` is a skill that only the user starts. `--manual hint` (the default) keeps such skills in the hints. `--manual skip` keeps them out of the index. | Install test, 5 conditions |

| With the list mode `names`, a core skill gets the value `name-only`. A change of the list mode with `--update --list MODE` changes only the configuration of Kumodesu. The settings file changes only with `kumodesu apply`, and a change back to the first mode gives the same settings file as before. | Install test, group "list mode", 12 conditions |

The install test has 131 conditions for the default arm. Section 8 has the results.

Two points stay open. The owner of an install must decide between `hint` and `skip`. 22 of the 231 gold skills of the labeled sets are skills that only the user starts. The second point is the size of the plugin skills in the native list. A small `SLASH_COMMAND_TOOL_CHAR_BUDGET` can decrease it, and a follow-up task measures that.

## 8. Problem 6: the installer, the documents and the benchmark did not agree

The evaluation found three differences. The installer had only the arms R1, R2 and R3, and its default was R3. The latest benchmark recommended R6. The install documents pointed to a separate install branch.

The changes:

1. `scripts/install.sh` has the arms R1, R2, R3, R6, R7, R7L and R7S. One variable, `DEFAULT_ARM`, holds the default, and the default is R7. The installer is in the main branch, and no document points to a separate branch.
2. `scripts/install.sh --policy` prints the hint policy and the list mode of an arm. It changes nothing.
3. `scripts/install.sh --update --arm ARM` changes the hint policy of an install that exists. `--update --list MODE` changes the list mode. The two commands do not change the settings file of Claude Code. After a change of the list mode, `kumodesu apply` writes the list entries.
4. The install test has a group "one default arm" with 6 conditions. The conditions make sure that a dry run with no `--arm` names the default arm. They also make sure that the README, the install plan and this document name the same arm. One condition compares the hint policy of the installer with the hint policy of the benchmark arm in `prototype/bench/build_rust_arms.py`. If one of the two changes and the other does not, the test fails.

The test results, on the final code of this work:

| Test | Result |
|---|---|
| Unit tests of `skv-rs` | 30 passed, 0 failed |
| `scripts/test-install.sh` for the default arm R7 | 131 conditions passed, 0 failed |
| `scripts/test-install.sh` for the arms R7L and R7S | 131 passed, 0 failed, for each arm |
| `scripts/test-install.sh` for the arms R1, R3 and R6 | 130 passed, 0 failed, for each arm |
| `scripts/test-install.sh` for arm R2, which has no daemon | 108 passed, 0 failed |
| `scripts/test-optimize.sh` | 33 passed, 0 failed |
| `scripts/test-session.sh`, a real Haiku session through an R7 install | 5 of 5 conditions. The hook named the skill in 36 ms, the model loaded it, and the load log has the row. |
| Update of an R3 install to R7 with the list mode `names`, on a copy of a real setup | The configuration changed, and the settings file did not change before `kumodesu apply`. The dry run named 9 skills. The apply changed only `skillOverrides`. |

The install test operates in a temporary home folder with a copy of the skills and the settings of the user. It does not change the live setup. `docs/evidence/` has one result file for each arm, for example `install-test-r7.json`. In the R7 test, the hook answered 20 prompts in 22 ms at p50 and 60 ms at p95. The load average of the computer was 20 during that test, because the benchmark operated at the same time.

The final tests found two defects in the program, and the two are corrected:

1. A command stopped with an error text when the reader of its output closed the pipe early, for example `kumodesu optimize log | head -n 1`. A closed pipe gives exit code 0 at this time. The optimizer test has a condition for this defect.
2. Two optimizer runs that started in the same second got the same run id, and the second run wrote into the folder of the first. The later run gets a different id at this time. A unit test makes sure of this.

The live install of the author did not change in this work. The update command is in `docs/07-install-plan.md`, section 10.

## 9. Problem 7: the ideas of the evaluation

The evaluation gave seven ideas. Each idea has a measured answer. The offline tests of this section use 954 prompts: the holdout set, the 208 set and the 636 generated prompts. In an offline test, the hook makes the hint for each prompt, and no model session starts. The base of the offline tests is test arm X6 of section 3.

| Idea | Answer | In which arms |
|---|---|---|
| A token budget for each prompt | Built: `SKV_HINT_BUDGET` | R7L and R7S: 1,200 characters |
| 2 to 3 candidates with a high confidence at most | Built: `SKV_SURE_MAX` and `SKV_GRAY_MAX` | R7L and R7S: 3 sure skills and 3 possible skills. R7: 4 and 3. |
| Adaptive retrieval: use tokens only when the task needs them | Built: the lead rule, and no hint for automatic messages | The lead rule: R7L and R7S. No hint for automatic messages: all arms. |
| Progressive disclosure | The design had it before. Section 9.4 has the sizes. | All arms |
| Feedback: did the model use the hinted skill | Built: the load log and `kumodesu usage` | All arms |
| Skill dedup | Measured. Not built, because the skill set has no duplicates. | None |
| Pruning by usage | Measured. Not built as an automatic function. | None |

The default arm R7 does not use the budget, the maximum of 3 sure skills and the lead rule. Section 3.5 gives the cause. With Haiku, R7S loses recall, and R7L had a lower answer quality in a small test. An owner who prefers shorter hints and fewer incorrect loads selects arm R7L or arm R7S.

### 9.1 The hint budget

`SKV_HINT_BUDGET` is the maximum number of characters of one hint. If a hint is longer, the hook removes the weakest possible skill, then the next one, then the weakest sure skill. One skill always stays.

| Budget | Hints | Hints of gold skills or permitted skills | Gold skills with no hint | Mean hint, characters | Longest hint |
|---|---|---|---|---|---|
| No budget | 1,508 | 664 | 32 of 664 | 538 | 1,761 |
| 1,200 | 1,455 | 664 | 32 | 526 | 1,199 |
| 1,000 | 1,340 | 659 | 32 | 492 | 999 |
| 800 | 1,190 | 644 | 41 | 452 | 800 |

A budget of 1,200 characters removes 53 hints, and none of them is a hint of a gold skill or of a permitted skill. A budget of 1,000 characters removes 5 such hints. A budget of 800 characters removes 20 such hints and loses 9 gold skills. Thus the arms R7L and R7S use 1,200 characters, which is approximately 300 tokens.

The budget does not help an arm with no lead rule. With arm X3, which has long descriptions, a budget of 1,200 characters loses 2 gold skills. With the hint policy of R6, which is the policy of the default arm R7, the budget removes 102 of 1,820 hints. 3 of them are hints of a gold skill or of a permitted skill. The mean hint becomes only 23 characters shorter (594 to 571). Thus R7 has no budget.

### 9.2 The maximum number of skills

| Setting | Hints | Hints of gold skills or permitted skills | Gold skills with no hint |
|---|---|---|---|
| 3 sure skills, 3 possible skills (X6) | 1,508 | 664 | 32 |
| 2 sure skills | 1,476 | 657 | 33 |
| 4 sure skills | 1,513 | 665 | 32 |
| 2 possible skills | 1,428 | 660 | 33 |

A maximum of 2 loses 4 to 7 correct hints and saves 5 to 19 characters for each prompt. A maximum of 4 sure skills adds 5 hints, and 1 of them is correct. Thus the arms R7L and R7S keep 3 and 3. R7 keeps the 4 sure skills of R6.

### 9.3 Adaptive retrieval

The hook adds no text when no skill has a confidence of the possible limit or more. With arm X6, 181 of the 954 prompts get no hint. Three more rules keep tokens out of prompts that do not need them:

1. The lead rule. A long prompt has parts, and the search gives a confidence for each part. When the prompt has a sure skill, a possible skill stays only if it is the best skill for one part of the prompt. The rule removes 310 of 1,818 hints (17 percent). 18 of the removed hints are hints of a gold skill or of a permitted skill, and 5 gold skills lose their only hint.
2. No hint for automatic messages. Claude Code sends the results of background tasks and the summary of a compacted session through the prompt hook. In the live log of 7 days, 23 of 64 hints went to such messages, and 19 of them named the same incorrect skill. The hook gives no hint for these messages.
3. No second hint for a loaded skill. The hook does not name a skill that the session loaded before (`SKV_REPEAT=loaded`, the default).

### 9.4 Progressive disclosure

Progressive disclosure means that the model gets the details of a skill in steps, and only when it needs them. Kumodesu has three steps:

| Step | What the model gets | Size |
|---|---|---|
| 1. Session start | One note: skills are installed, and a hook shows the skills for each prompt | Approximately 230 characters |
| 2. Each prompt | For each skill of the hint: the name, the start of the description (200 characters for a sure skill, 90 for a possible skill) and the path | 430 characters as a mean (X6, 318 prompts) |
| 3. Load | The SKILL.md file, only when the model loads the skill | 0.6 loads for each prompt |

The native list of Claude Code gives the name and the description of each skill in each session. For the 162 skills of the test setup, that list uses 20,689 tokens. Steps 1 and 2 use 287 tokens as a mean (arm X6, holdout set, first request, compared with arm AN).

The list mode `names` of section 3.4 uses the same idea for the core skills. The native list has only the name of each core skill (91 tokens for 11 skills). The model gets the description when the hook names the skill.

### 9.5 Feedback from the loads

The installer adds a `PostToolUse` hook entry for the tools `Skill` and `Read`. The entry writes one row to the load log each time the model loads a skill. `kumodesu usage` shows four numbers for each skill: the sure hints, the possible hints, the loads, and the loads after a hint in the same session. A skill with many hints and no loads has search text that is too wide. A skill with loads and no hints has search text that is too narrow.

The install test has 8 conditions for the load log and the filter for loaded skills. `scripts/test-session.sh` makes sure of the load log in a real session (section 8). An install from before this work gets the entry with `scripts/install.sh --update` and then `kumodesu apply`.

### 9.6 Skill dedup

Two skills are duplicates when they do the same work. A duplicate makes the hint longer and the choice more difficult. The test compared the description vectors of all pairs of the 162 skills. No pair has a cosine of 0.8 or more. Thus the skill set has no duplicates, and a dedup function has nothing to remove. The function was not built.

### 9.7 Pruning by usage

In the live log of 7 days, the model loaded 19 of the 162 skills (613 loads). A rule that prunes by frequency removes 143 skills. Many of them are rare and important, for example a skill for one device or for one document type. The evaluation gave the same warning.

With Kumodesu, a skill that the model does not use costs no tokens, because it is not in the native list. Pruning can only decrease the number of incorrect hints. Thus there is no automatic pruning. `kumodesu usage` gives the data, and the owner makes the decision. A follow-up task looks at the data after 30 days.

## 10. Problem 8: the license

The license is the PolyForm Noncommercial License 1.0.0. The README said this in its last section only. At this time the install section of the README says that Kumodesu is free for noncommercial use only. The license section says that the license is not an open source license, and a table shows which uses the license permits. `LICENSE.md` and `NOTICE` did not change.

## 11. Limits

1. Each prompt has one run for each arm, and two runs for R7L and R7S. Two runs of one hint policy were 2 to 7 gold skills apart on 979 prompts (section 3.5). Use the intervals, and do not read a difference of 1 point as a result.
2. The models are Haiku and Opus. There is no test with Sonnet.
3. All prompt sets use one setup with 162 skills. The labeled sets come from one author. A model wrote the prompts of the generated set and of the confirmation set, and each of those prompts needs one skill at most.
4. Each session has one prompt. A long session with many prompts has no end-to-end test. Only the install test makes sure of the filter for loaded skills.
5. The Opus tests are small: 110 prompts and 31 selected prompts.
6. The quality test has 27 cases and one judge model. Four arms have two runs on Haiku, and the other arms have one run. Three cases can change a result.
7. The token numbers change with the version of Claude Code and with the day (section 3.1). Compare them only in one batch.
8. The rules that selected the default hint policy use Haiku sessions only. With Opus, the strict arm had no recall cost on the holdout set (section 4).

## 12. Next steps

1. Do a larger quality test for R7L, with 100 cases or more. R7L has no measured recall loss and 27 percent fewer incorrect loads. Only the quality rule of section 3.5 keeps it out of the default.
2. In 7 of the 14 cases of section 3.5, the search puts an incorrect skill in the sure tier. The gold skill is in the possible tier. A better order of these skills helps each arm. This is the most useful next change to the search.
3. A larger Opus test and a Sonnet test can show if the strict arm is the better default for the stronger models.
4. Dictation errors: use the spoken forms of the product names as search text, and make a dictation set from real speech.
5. Measure a small `SLASH_COMMAND_TOOL_CHAR_BUDGET` for the plugin skills in the native list.
6. Look at the data of `kumodesu usage` after 30 days, and decide on pruning.
7. Update the live install of the author to arm R7. The command is in `docs/07-install-plan.md`, section 10.
