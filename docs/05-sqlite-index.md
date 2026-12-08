# The skill index in SQLite, in Rust

Date: 2026-11-22. Taskhive task 2d7bed36.

## 1. Short answer

The Rust tool `skv-rs` keeps the skill index in one SQLite file. On the 208 labeled prompts, it gives the same results as the Python JSON index. When one SKILL.md changes, a new build reads only that skill. A usage table records each hinted skill and each loaded skill.

For loading skills from SQLite, the tests support the hook method. A `UserPromptSubmit` hook searches the SQLite file and tells the model which skills to load. The model loads each skill with the Skill tool or with Read. The SKILL.md folders stay the source of truth.

The hook fits the time limit of 150 ms at p95 in two ways:

1. A warm daemon (a process that stays in memory) keeps the embedding model loaded. The added time is 14 ms at p50 and 100 ms at p95.
2. A BM25 search with no model needs no daemon. The added time is 12 ms at p95. Its recall is 2 to 5 points lower on clean prompts.

## 2. What the tool does

`skv-rs` is in `crates/skv-rs`. It has these commands:

| Command | What it does |
|---|---|
| `build` | Reads the SKILL.md folders and the example prompts, and writes the SQLite file. It reads again only the skills whose content hash changed. |
| `search` | Prints the skills that fit some words. |
| `dump` | Writes the results for a file of prompts. The tests use it. |
| `hook-prompt` | The `UserPromptSubmit` hook. It asks the daemon first. If no daemon answers, it does the search itself. |
| `serve` | The daemon. It keeps the model and the index in memory and answers on a Unix socket. |
| `log-load` | A `PostToolUse` hook for the Skill tool and Read. It writes a row of kind `loaded`. |
| `usage` | Prints the hinted and loaded counts for each skill. |

The SQLite file has these tables:

| Table | Content |
|---|---|
| `skills` | One row for each skill: name, description, headings, path, tier, content hash, BM25 document lengths |
| `postings` | The weighted term counts for BM25, one row for each term and skill |
| `fts` | An FTS5 full-text table of the same text |
| `vectors` | The vectors of the skill text and of each example prompt, as float32 BLOBs |
| `meta` | The calibration weights |
| `edges` | The graph edges between skills |
| `usage` | One row for each hinted, gray or loaded skill: time, session id, hash of the prompt, skill, confidence |

The search reads the BM25 counts from the `postings` table, not from the FTS5 rank function. The reason is parity. FTS5 has its own BM25 formula and its own tokenizer, and its ranks are different from the ranks of the prototype. The FTS5 table stays for text queries and for later tests.

The vector search compares the query with each vector in memory. For 1,784 vectors, this takes less than 1 ms. Thus the sqlite-vec extension is not necessary at this size.

## 3. Parity with the JSON index

The test runs the Python tool and the Rust tool on the same 208 prompts and compares the results.

| Measure | Result |
|---|---|
| Same top 20 skills, same order | 208 of 208 prompts |
| Same selected skills | 208 of 208 prompts |
| Same top 10 of the clause method | 208 of 208 prompts |
| Largest cosine difference | 0.0000008 |
| Largest BM25 difference | 0.000008 |
| Search time, Python, p50 and p95 | 24 ms and 139 ms |
| Search time, Rust, p50 and p95 | 12 ms and 110 ms |

Both tools had the model in memory for this time measurement.

## 4. Re-index after one change

The test copies the 162 skills, builds the index, and adds a line to the frontmatter of one SKILL.md (`pptx`). Then it builds again.

| Build | Skills read again | Texts embedded | Time |
|---|---|---|---|
| First build | 162 | 1,458 | 18.6 s |
| After the change to `pptx` | 1 | 9 | 0.6 s |
| With no change | 0 | 0 | 9 ms |

The vectors of the other 161 skills did not change. The FTS5 row of `pptx` has the new text.

## 5. Usage table

A test prompt asked for a PowerPoint deck and a Word document. The hook wrote two rows of kind `hinted` (`docx` and `pptx`). Then `log-load` received a Skill tool call for `pptx` and a Read of the `docx` SKILL.md. It wrote two rows of kind `loaded`. The table keeps a hash of the prompt, not the prompt text.

Another session now logs all skill use to `~/.local/state/skill-usage/usage.jsonl`. The usage table can import that file later.

## 6. The larger corpus from ECC

The repo affaan-m/ECC (everything-claude-code) has 328 English skills in `skills/`. `skill-audit` found many risk signals: 165 critical findings from the Cisco scanner and 57 critical pattern hits. Most hits are in its hook scripts, tests and security documents. I did not run any of its code. I read only the SKILL.md text.

The clone is in `~/.local/share/skill-research/ecc`. Nothing from it is in the live setup: no skill, plugin, hook or MCP server.

The scale index has 488 skills: the 162 skills of Tony plus 326 ECC skills (two ECC names were the same as names of Tony's skills). Only the skills of Tony have example prompts. The labels name only the skills of Tony. Thus a hint for an ECC skill counts as wrong, also when the ECC skill fits the prompt.

## 7. Results

### 7.1 Search quality, no model call

These are hint results of the search alone, before the main model reads them. The calibration weights came from the same 208 prompts. Thus these numbers are a little too high for new prompts.

| Arm | Skills | Recall | Precision | False hints on no-skill prompts | Hints for each prompt | Hook tokens | Search time p95 |
|---|---|---|---|---|---|---|---|
| Full prompt, confidence 0.3 | 162 | 85.1 | 80.4 | 18.3 | 0.66 | 42 | 71 ms |
| Full prompt, confidence 0.5 | 162 | 80.7 | 88.6 | 9.2 | 0.55 | 35 | 71 ms |
| Best clause, confidence 0.6 | 162 | 80.7 | 92.5 | 4.6 | 0.51 | 32 | 77 ms |
| BM25 only, confidence 0.3 | 162 | 83.3 | 76.7 | 21.1 | 0.70 | 44 | 0.2 ms |
| BM25 only, confidence 0.5 | 162 | 76.3 | 89.7 | 8.3 | 0.51 | 33 | 0.2 ms |
| Full prompt, confidence 0.5 | 488 | 81.6 | 81.0 | 13.8 | 0.61 | 38 | 77 ms |
| Best clause, confidence 0.6 | 488 | 82.5 | 82.9 | 11.0 | 0.59 | 37 | 80 ms |
| BM25 only, confidence 0.5 | 488 | 78.9 | 82.4 | 14.7 | 0.60 | 38 | 0.3 ms |

Recall did not decrease with three times more skills. Precision decreased by 6 to 10 points, and false hints increased. The native skill list costs 20,689 tokens. The hook text costs 32 to 44 tokens on average.

For comparison, the full end-to-end tests of task 228f118a (main model Haiku) gave these results: the native list loaded the correct skill for 36.8 percent of the needs. The hook with a Haiku judge (arm B3) loaded it for 97.4 percent, but it added 2.5 s for each prompt.

### 7.2 Dictation errors

The test changed words of 71 prompts as speech-to-text does: "skill" to "scale", "accept" to "except", "write" to "right", "commit" to "comet", and 25 more. The labels did not change.

| Arm (162 skills) | Recall, clean | Recall, dictation errors |
|---|---|---|
| Full prompt, confidence 0.3 | 88.7 | 66.0 |
| Best clause, confidence 0.5 | 88.7 | 66.0 |
| BM25 only, confidence 0.3 | 84.9 | 73.6 |

Dictation errors decrease recall by 11 to 23 points. The vector search loses more than BM25. Fuzzy and phonetic matching are the next step for this problem.

### 7.3 Time and memory of the hook

Each value is the time of one new hook process, as Claude Code starts it, over the 208 prompts.

| Arm | Skills | p50 | p95 | Memory |
|---|---|---|---|---|
| Cold, model loaded in each process | 162 | 452 ms | 548 ms | not measured |
| Warm daemon, 4 threads | 162 | 13 ms | 78 ms | 155 MB |
| Warm daemon, 4 threads | 488 | 14 ms | 100 ms | 174 MB |
| BM25 only, no daemon | 162 | 10 ms | 11 ms | small |
| BM25 only, no daemon | 488 | 12 ms | 13 ms | small |

The daemon starts in 0.2 to 0.4 s. The first daemon test gave 262 ms at p95. The cause was a disk sync for each usage row. With `PRAGMA synchronous = NORMAL` (safe with WAL), p95 decreased to 102 ms with 2 threads. The computer had a load average of 12 during these tests.

### 7.4 Size

| Index | Size |
|---|---|
| JSON and numpy files, 162 skills | 2.7 MB |
| SQLite, 162 skills | 8.1 MB |
| SQLite, 488 skills | 11.6 MB |

The SQLite file is larger because it also keeps the FTS5 table and the text of each vector.

## 8. How Claude Code can load skills from SQLite

Claude Code reads skills only from SKILL.md folders. Three methods can bring skills from SQLite to the model:

| Method | How it works | What the tests show |
|---|---|---|
| A. Hook injection | A `UserPromptSubmit` hook searches SQLite and adds the names and paths of the skills that fit. The model loads them with the Skill tool or Read. | Supported. Recall 97.4 percent end to end with a judge, 81 to 87 percent with the search alone. The search fits in 150 ms with a daemon or with BM25 only. |
| B. MCP `load_skill` tool | An MCP server gives a tool that returns the text of a skill from SQLite. | The model must decide to call the tool. This is the same choice that fails with the native list (36.8 percent). The tool is useful only together with a hint. Method A already gives a path that Read can open, so method B adds no gain now. |
| C. SKILL.md folders made from SQLite | SQLite is the source, and a script writes the SKILL.md folders. | This keeps native loading, with its token cost and its low recall. It is useful to export a small native core list. |

Recommendation: use method A. Keep the SKILL.md folders as the source, and keep SQLite as an index that `skv-rs build` makes from them. Keep a small native core list for the skills that the hook misses. Another session reports the `skillOverrides` setting: `name-only` lists only the name, and `user-invocable-only` hides a skill from the model but keeps `/name`. I did not test these settings.

## 9. Limits

1. The calibration weights came from the same 208 prompts. The holdout set gives the fair number.
2. This task ran no new end-to-end Claude Code sessions. The end-to-end numbers come from task 228f118a.
3. The dictation map is synthetic. It uses the two errors that Tony named and 27 similar ones.
4. No change was made to the live skills, hooks or settings.

## 10. How to repeat the tests

These commands use the files in `~/.local/share/skill-research`. The parity test also needs the Python environment of the prototype.

1. Build the tool: `cargo build --release` in `crates/skv-rs`.
2. Build the index: `skv-rs build --db tony.sqlite --corpus work/corpus --examples prototype/data/examples --order order.txt --domains prototype/data/domains.json --cal work/index/calibration-minilm.json`.
3. Parity: `prototype/bench/parity_dump.py`, `skv-rs dump`, then `prototype/bench/parity_compare.py`.
4. Re-index: `prototype/bench/reindex_test.sh`.
5. Quality: `prototype/bench/dictation_variants.py`, `skv-rs dump`, then `prototype/bench/eval_dump.py`.
6. Time: `prototype/bench/hook_latency.py`.
