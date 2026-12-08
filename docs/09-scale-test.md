# Scale test: skv-rs with 162 to 3,000 skills

Date: 2026-11-22. Taskhive task 058ed2c2. Main model of the end-to-end test: Claude Haiku.

## 1. Result

The hook of arm R1 stays fast and keeps its recall up to 3,000 skills. Its precision decreases, and it gives more hints on prompts that need no skill. Arm R2 (BM25 only) gets worse quicker: at 3,000 skills, it gives a hint on half of the prompts that need no skill.

Offline result of the search, sure hints only, 318 labeled prompts:

| Skills | R1 recall | R1 precision | R1 false hints | R1 hook p95 | R2 recall | R2 precision | R2 false hints | R2 hook p95 |
|---|---|---|---|---|---|---|---|---|
| 162 | 83.7 | 89.4 | 8.5 | 36 ms | 85.4 | 77.1 | 21.8 | 14 ms |
| 500 | 83.7 | 82.1 | 12.7 | 40 ms | 88.2 | 65.6 | 35.2 | 14 ms |
| 1,200 | 82.6 | 78.0 | 15.2 | 44 ms | 88.2 | 59.6 | 37.6 | 18 ms |
| 3,000 | 82.0 | 71.7 | 18.2 | 48 ms | 86.5 | 49.6 | 52.1 | 26 ms |

End-to-end result at 3,000 skills. The sample has 71 prompts. The values at 162 skills come from the runs of task 24347441 on the same 71 prompts.

| Arm | Skills | Recall | Precision | False loads | First request, tokens | Hook p95 |
|---|---|---|---|---|---|---|
| R1 | 162 | 87.2 | 92.1 | 5.4 | 25,287 | 140 ms |
| R1 | 3,000 | 84.6 | 91.9 | 2.7 | 27,341 | 92 ms |
| R3 | 162 | 84.6 | 94.6 | 5.4 | 27,194 | 114 ms |
| R3 | 3,000 | 82.1 | 89.2 | 8.1 | 29,208 | 329 ms |

Recommendation: keep R1 as the default arm for libraries up to 3,000 skills, and do not use R2 with more than 500 skills. Section 7 gives the reasons.

## 2. The arms

An arm is one configuration of the hook. The arms are the same as in `docs/06-e2e-ab.md`.

| Arm | Native skill list | Hook search | Daemon |
|---|---|---|---|
| R1 | No skills | BM25 and vectors, best clause (`SKV_MODE=parts`), sure hints at confidence 0.6, possible hints from 0.15 to 0.6 | Yes |
| R2 | No skills | BM25 only (`SKV_MODE=bm25`), confidence 0.3 | No |
| R3 | The 11 core skills | The same hook as R1 | Yes |

A sure hint tells the model to load the skill. A possible hint tells the model to load the skill only if it clearly fits.

## 3. The added skills

The added skills are real public skills. They come from two sources:

1. The ECC repository (affaan-m/ECC, everything-claude-code): 326 skills with a full SKILL.md file. Two other ECC skills have the same name as a skill of Tony. The test did not use them.
2. A public index file of skills (`untrusted-distractors/skills_index.json`): 2,919 usable skills with a name and a description. The file has 3,055 rows. The test did not use descriptions that are shorter than 40 characters or longer than 1,200 characters, or names that are already in the set.

The added skills are untrusted data. The script `prototype/bench/scale_rs.py` reads only their text. For each added skill, it writes a stub SKILL.md with the name, the description, `when_to_use` and the headings. These are the only fields that `skv-rs build` puts in the index. Thus the index is the same as an index of the full files. No code of an added skill started. Nothing from them went into `~/.claude`.

The script removed 12 added skills because they are copies of a skill of Tony (cosine similarity of 0.8 or more with the text of that skill). 3,233 added skills stayed. Each size uses the 162 skills of Tony and the first part of the added skills, in a fixed order: the 326 ECC skills first, then the public index in a random order (seed 0).

| Size | Skills of Tony | ECC skills | Skills from the public index |
|---|---|---|---|
| 162 | 162 | 0 | 0 |
| 500 | 162 | 326 | 12 |
| 1,200 | 162 | 326 | 712 |
| 3,000 | 162 | 326 | 2,512 |

## 4. Labels when an added skill fits a prompt

The labels name only skills of Tony. An added skill can also fit a prompt. For example, the public skill `git-workflow` fits a prompt about a commit. The report handles this in four ways:

1. Copies of a skill of Tony are not in the test (section 3).
2. Recall counts only the labeled skills of Tony. A hint for an added skill does not change the recall.
3. The strict precision counts each hint for an added skill as wrong. This value is the lowest possible precision.
4. Haiku examined a random sample of the hints for added skills at 3,000 skills. For each pair of prompt and skill, Haiku said if the skill fits. The judged precision counts the share of added hints that fit as correct. Haiku received only the prompt, the name and the description, with no tools.

| Arm, 3,000 skills | Hints for added skills | Sample | Fit | Strict precision | Judged precision | Precision on skills of Tony only |
|---|---|---|---|---|---|---|
| R1, sure hints | 25 | 25 | 18 (72 percent) | 71.7 | 79.9 | 80.9 |
| R1, sure and possible hints | 225 | 80 | 41 (51 percent) | 33.9 | 53.2 | not measured |
| R2 | 108 | 80 | 28 (35 percent) | 49.6 | 60.1 | 70.9 |

Most sure hints of R1 for added skills fit the prompt. Most hints of R2 for added skills do not fit. The precision on the skills of Tony also decreases (R1: 89.4 to 80.9). Thus the added skills also change the confidence of the skills of Tony, not only take places in the hint list.

## 5. Offline results

### 5.1 Method

The test sends each prompt to `skv-rs hook-prompt`, as Claude Code does. A new process starts for each prompt. For R1, the hook asks a test daemon on its own socket (`SKV_SOCK` in a temp folder). For R2, the hook does the BM25 search in its own process. The hook writes its hints to a log file. The time is the wall time of the hook process.

The prompts are the 208 labeled prompts and the 110 holdout prompts (318 prompts, 109 of them need no skill). The calibration weights are cross-fitted, as in the end-to-end test. A prompt of the dev half uses the weights of the test half, and the reverse. A holdout prompt uses the weights of all 208 prompts.

All heavy steps operated with `nice -n 10` and 3 threads (`SKV_THREADS=3`). Earlier tests used 4 threads.

### 5.2 Search quality

Recall is the share of needed skills that the hints cover. Precision is the share of hints that are correct (strict). A false hint is one hint or more on a prompt that needs no skill. The added share is the share of hints that name an added skill.

| Skills | Arm | Recall | Precision | Precision, skills of Tony only | False hints | Added share | Hints for each prompt |
|---|---|---|---|---|---|---|---|
| 162 | R1 | 83.7 | 89.4 | 89.4 | 8.5 | 0.0 | 0.56 |
| 162 | R2 | 85.4 | 77.1 | 77.1 | 21.8 | 0.0 | 0.71 |
| 500 | R1 | 83.7 | 82.1 | 83.3 | 12.7 | 1.5 | 0.61 |
| 500 | R2 | 88.2 | 65.6 | 69.0 | 35.2 | 5.0 | 0.89 |
| 1,200 | R1 | 82.6 | 78.0 | 82.5 | 15.2 | 5.4 | 0.64 |
| 1,200 | R2 | 88.2 | 59.6 | 69.3 | 37.6 | 14.0 | 0.97 |
| 3,000 | R1 | 82.0 | 71.7 | 80.9 | 18.2 | 11.4 | 0.69 |
| 3,000 | R2 | 86.5 | 49.6 | 70.9 | 52.1 | 30.1 | 1.13 |

R1 with the possible hints too:

| Skills | Recall | Precision | False hints | Added share | Hints for each prompt |
|---|---|---|---|---|---|
| 162 | 96.6 | 54.7 | 44.8 | 0.0 | 1.21 |
| 500 | 96.6 | 47.0 | 55.2 | 8.5 | 1.45 |
| 1,200 | 97.2 | 41.0 | 57.0 | 19.2 | 1.64 |
| 3,000 | 93.3 | 33.9 | 64.2 | 37.6 | 1.88 |

The recall of R1 decreases by less than 2 points from 162 to 3,000 skills. The skills of Tony have example prompts in the index, and the added skills have none. This gives the skills of Tony an advantage, and it is a probable cause of the stable recall.

The recall of R2 increases from 85.4 to 88.2 at 500 skills, together with more hints for each prompt. A probable cause is the BM25 weight of rare words (IDF). With more skills, the words of the skills of Tony become rarer in the full set. Their BM25 scores increase, and more skills get a confidence of more than 0.3. This also increases the false hints.

### 5.3 Time, memory and build

| Skills | R1 hook p50 | R1 hook p95 | R2 hook p50 | R2 hook p95 | Daemon memory (peak) | Daemon start | Index build | Index file |
|---|---|---|---|---|---|---|---|---|
| 162 | 14 ms | 36 ms | 11 ms | 14 ms | 160 MB (167 MB) | 0.23 s | 5.4 s | 8.3 MB |
| 500 | 16 ms | 40 ms | 13 ms | 14 ms | 161 MB (168 MB) | 0.20 s | 9.0 s | 12.0 MB |
| 1,200 | 16 ms | 44 ms | 16 ms | 18 ms | 157 MB (174 MB) | 0.22 s | 13.7 s | 16.7 MB |
| 3,000 | 19 ms | 48 ms | 24 ms | 26 ms | 168 MB (173 MB) | 0.22 s | 26.5 s | 28.9 MB |

All values are in the limit of 150 ms at p95. The memory of the daemon is almost the same at each size, because the embedding model uses most of it. The vectors of 3,000 skills (4,296 texts) use approximately 7 MB. The R2 hook loads the index from the file for each prompt. Thus its time increases more quickly than the time of R1, but it stays under 30 ms.

The index build is a first build with no old index. A build after a change reads only the changed skills (`docs/05-sqlite-index.md`, section 4).

## 6. End-to-end results

### 6.1 Method

The test used the arm folders of `prototype/bench/build_rust_arms.py` with the index of 3,000 skills. Each session is `claude -p --setting-sources project --strict-mcp-config` with Haiku, as in `prototype/bench/run_e2e.py`. The hook asked a test daemon on its own socket (`SKV_SOCK`), with 3 threads and `nice -n 10`. The R1 batch operated first, then the R3 batch, each with 3 sessions at the same time.

The 71 prompts are a stratified sample (seed 7) of the 208 labeled prompts and the 110 holdout prompts. 37 of them need no skill. Recall and precision count the skills that the model loaded. A load of an added skill is a Read of its stub, and the precision counts it as wrong. A false load is one load or more on a prompt that needs no skill.

### 6.2 Results

| Arm | Skills | Recall | Precision | False loads | Loads of added skills | First request, tokens | Session time p50 | Hook p50 | Hook p95 |
|---|---|---|---|---|---|---|---|---|---|
| R1 | 162 | 87.2 | 92.1 | 5.4 | 0 | 25,287 | 7.5 s | 22 ms | 140 ms |
| R1 | 3,000 | 84.6 | 91.9 | 2.7 | 1 | 27,341 | 8.9 s | 23 ms | 92 ms |
| R3 | 162 | 84.6 | 94.6 | 5.4 | 0 | 27,194 | 7.7 s | 19 ms | 114 ms |
| R3 | 3,000 | 82.1 | 89.2 | 8.1 | 0 | 29,208 | 9.8 s | 33 ms | 329 ms |

The recall of both arms decreased by 2.6 points from 162 to 3,000 skills. A paired bootstrap by prompt gives a 95 percent interval of -12.2 to +5.1 points for R1, and -12.5 to +5.1 points for R3. Thus the change is inside the noise of 71 prompts.

The model loaded one added skill in 142 sessions. R1 loaded `meeting-notes` (a possible hint) for a prompt about an Obsidian note of a meeting. It also loaded the correct skill `obsidian-markdown`. The model loads the sure hints and ignores most possible hints. Thus the low offline precision of the possible tier (section 5.2) does not become many wrong loads.

The first request is approximately 2,000 tokens larger at 3,000 skills. The hook gives more possible hints, and each possible hint has a short description and a path.

The hook p95 of R3 at 3,000 skills was 329 ms. 7 of 71 prompts took more than 150 ms. The R1 batch with the same daemon gave 92 ms. A separate time test at 3,000 skills, with a load average of 8 on the computer, gave these values:

| Hook callers at the same time | p50 | p95 | Maximum |
|---|---|---|---|
| 1 | 21 ms | 41 ms | 117 ms |
| 3 | 54 ms | 113 ms | 137 ms |

The daemon had 3 threads and `nice -n 10`, and 3 sessions sent prompts at the same time. The probable cause of the slow R3 prompts is this load, not the size of the index. A live setup has one prompt at a time for each session.

## 7. Recommendation

Keep R1 as the default arm for libraries up to 3,000 skills. Do not use R2 with more than 500 skills.

The reasons are:

1. The recall of R1 decreased by less than 2 points offline and by 2.6 points end to end (inside the noise).
2. The hook of R1 stays in the limit of 150 ms at p95 with one session (48 ms offline). The daemon uses 168 MB at each size.
3. The model loaded only one added skill in 142 sessions. The false loads of R1 stayed low (2.7 percent).
4. R2 gives a hint on 52 percent of the prompts that need no skill at 3,000 skills, and 30 percent of its hints name an added skill. The judge said that 65 percent of these added hints do not fit.

The precision of the sure hints of R1 decreases from 89.4 to 71.7 (79.9 judged). For a library of more than 1,000 skills, two changes can stop this decrease. Each change needs its own test:

1. Calibrate the weights again on the large index. The weights came from the index of 162 skills.
2. Write example prompts for the added skills, or increase the sure threshold from 0.6 to 0.7 for skills with no example prompts.

R3 gave no gain over R1 at 3,000 skills. It had lower recall and more false loads on this sample, and it costs 1,900 more tokens. This agrees with `docs/06-e2e-ab.md`. Use R3 only for the reason in `docs/07-install-plan.md`: standing instructions that load skills by name.

## 8. Limits

1. The added skills from the public index have only a name and a description. A real skill library has more text (headings, `when_to_use`), and thus more words for BM25.
2. Only the skills of Tony have example prompts. A large library with example prompts for each skill can give different results.
3. The labels name only skills of Tony. The judged precision depends on one Haiku judgment for each pair, and on a sample of 25 to 80 pairs.
4. The end-to-end test used 71 prompts and one session for each prompt and arm. Differences of less than 10 points are inside the noise.
5. Other sessions used the computer during the test. The times include this load.

## 9. How to do the test again

These steps use the files in `~/.local/share/skill-research`. `OUT` is a temp folder. `BIN` is a release build of `skv-rs`. `PY` is a Python with `numpy`, `onnxruntime`, `tokenizers` and `yaml`.

1. Write the stubs of the added skills: `PY -I prototype/bench/scale_rs.py corpus OUT`.
2. Build the four indexes: `PY -I prototype/bench/scale_rs.py build OUT BIN`.
3. Send the prompts to the hook: `PY -I prototype/bench/scale_rs.py offline OUT BIN`.
4. Let Haiku examine the hints for added skills: `PY -I prototype/bench/scale_rs.py judge OUT --size 3000 --n 80`.
5. Make the tables: `PY -I prototype/bench/scale_rs.py score OUT`.
6. Make the prompt sample: `PY -I prototype/bench/scale_rs.py sample OUT --n 72`.
7. Make the arms at 3,000 skills with the test socket: `SKV_SOCK=OUT/e2e.sock PY prototype/bench/build_rust_arms.py OUT/e2e BIN OUT/s3000.sqlite`. Copy `arms/A3/registered.txt` and link `corpus` and `index` from the work folder into `OUT/e2e` first.
8. Start the test daemon: `SKV_THREADS=3 SKV_SOCK=OUT/e2e.sock nice -n 10 OUT/e2e/bin/skv-rs serve --db OUT/e2e/e2e.sqlite`.
9. Do the sessions, one arm at a time: `SKV_WORK=OUT/e2e PY prototype/bench/run_e2e.py run --arms R1 --model haiku --prompts OUT/e2e-sample.jsonl --jobs 3`, then the same for R3.
10. Compare with the runs at 162 skills: `PY -I prototype/bench/scale_rs.py e2e OUT --size 3000`.

The results are in `prototype/results/scale-rs-offline.json`, `prototype/results/scale-rs-judge.json` and `prototype/results/scale-rs-e2e.json`.
