# Design: a skill system with a core, routers and a searched vault

Task: Taskhive 228f118a. Date: 2026-11-21, changed 2026-11-22. Phase 2 of 4. Sections 1 to 11 are version 1 (before the tests). Section 12 gives the changes after the tests and the final design (version 2).

The research report (`01-research-report.md`) gives the evidence. This document gives each design choice with its reason. The tests in phase 3 can change a choice. The section "Changes after the tests" at the end records each change.

The working name of the system is Skill Vault.

## 1. Goals

| Goal | Target |
|---|---|
| Scale | 5,000 skills on disk, with a context cost that does not grow with the count |
| Context cost | Less than 25 percent of the list cost at this time (11,400 tokens) |
| Skill choice | The right skill loads as frequently as with the full list, or more frequently |
| False loads | A prompt that needs no skill gets a skill hint in less than 10 percent of cases |
| Speed | Less than 500 milliseconds added to each prompt, with no server process |
| Safety | No network call at search time. No automatic download of skills. |

## 2. The problem in numbers

- The live list holds 98 skills and costs about 11,400 tokens in each session.
- In 398 saved session transcripts, the model loaded only 15 different skills. One skill (private-skill) has 88 of the 129 loads.
- Thus more than 80 listed skills cost context in each session and were not used one time.
- 83 more skills are on disk in `~/.agents/skills` and are not in the list. The model cannot find them.

## 3. Overview

A prompt goes through these steps:

1. The session starts. A `SessionStart` hook adds one short block: the core skills, the domain map and the search command.
2. The user sends a prompt. A `UserPromptSubmit` hook searches the index with the prompt text.
3. If skills pass the threshold, the hook adds a pointer for each skill. A pointer is one line with the name, a short description and the way to load the skill.
4. The model loads the skill body only if it agrees that the skill fits. For a registered skill, it uses the Skill tool. For a vault skill, it reads the file `SKILL.md`.
5. During a task, the model can search again with the command `skill-vault search "words"`.

The index contains all skills: core, registered and vault. Thus one search covers all tiers.

## 4. The tiers

### 4.1 Core skills

A core skill stays in the native list with its full description.

- Rule for membership: the skill was loaded in the last 30 days, or its trigger does not come from the prompt text. An example of the second type is "use before you make a chart". The model finds that need during the work, and the prompt hook cannot see it.
- Size limit: 12 skills.
- Reason: Anthropic advises 3 to 5 always-loaded tools. The usage data shows 15 skills in use. A limit of 12 covers real use and keeps the cost near 1,400 tokens.

### 4.2 Router skills

A router skill is one registered skill for a domain. Its body is a map of the child skills in the vault: name, one line, file path.

- The index builder writes the routers. A person does not edit them.
- A domain gets a router when it has 8 or more skills with a common source or prefix. Examples: huggingface (25), claude-mem (30), hyperframes, office documents.
- The children are in the vault, not in a skill folder. This is the important difference from the Clerk and Expo routers, where the children stay in the list.
- Reason: a router needs no search. When the prompt names the domain, the model opens the map and selects the child. It is also the fallback when the search hook fails.
- Limit: one level. A router does not point to a second router. The search does the work of the deeper levels.

### 4.3 The vault

The vault is a folder outside all skill folders: `~/.claude/skill-vault/<domain>/<skill>/SKILL.md`. Claude Code does not list its content. The cost in the context is zero until the search finds a skill.

### 4.4 Thin list for skills that cannot move

Some skills cannot move to the vault. The skills of a plugin are the example. The plugin claude-mem must stay on because of its hooks, and `skillOverrides` does not work for plugin skills.

- For these skills, the design uses the name-only list. A small value of `SLASH_COMMAND_TOOL_CHAR_BUDGET` removes the descriptions and keeps the names. The test showed that this works for plugin skills and that the Skill tool still loads a name-only skill.
- The search index contains these skills. The hook gives their descriptions when a prompt needs them.
- A name costs about 7 tokens. A full entry costs about 116 tokens.
- Because the small budget also removes the descriptions of the core skills, the `SessionStart` block repeats the core descriptions. That block is under our control and does not change with the usage counts.

## 5. The index

### 5.1 One record for each skill

| Field | Source |
|---|---|
| id, name, tier, domain, path | Folder and frontmatter |
| description, when_to_use | Frontmatter. Limit: 1,536 characters. |
| headings | The headings of the body |
| example prompts | 8 prompts that are typical for a user of this skill. An LLM writes them offline one time. The content hash of the skill is the cache key. |
| key terms | Product names, commands and file types from the body |
| content hash | SHA-256 of the file |

Reason for the example prompts: users do not write the words of the description. Tool2Vec, Re-Invoke and Toolshed measured gains of 20 to 56 percent from this type of added text. It needs no model training.

Rule against test leakage: the example prompts come from a different model call than the test prompts. The test also compares the index with and without them.

### 5.2 Storage

- `skills.json`: the records.
- `vectors.npy`: the embedding vectors, as a plain numpy file.
- `graph.json`: the edges.
- No pickle file and no database server. Reason: the corpus is small. 5,000 skills with 9 vectors each need about 70 MB as 32-bit numbers, and a full scan takes some milliseconds. mcp-skillset shows the cost of a heavy stack: 600 MB or more of RAM.
- The builder makes the index again for a skill only when its content hash changes.

## 6. The search

### 6.1 Two search methods, one fused list

- Keyword search: BM25 on the name (weight 3), the description, the example prompts and the key terms. The code is about 60 lines of Python with no dependency.
- Vector search: cosine similarity between the prompt vector and the skill vectors. A skill has one vector for its description and one for each example prompt. The skill score is the highest of these.
- Fusion: reciprocal rank fusion with k = 60. Reason: it needs no calibration between the two score types, and Anthropic uses it for the same pair.

Reason for the hybrid: BM25 finds exact names and commands ("pptx", "sway", "ffmpeg"). Vectors find other wording. ToolRet and SkillSeek show that BM25 is strong on tool text, and the Kolluru study measured the hybrid as the best plain ranker.

### 6.2 The embedding model

- Prototype: all-MiniLM-L6-v2 in ONNX format, because it is already on disk and needs no download.
- Candidate for the final system: snowflake-arctic-embed-xs. It has the same size and 8 more points on the MTEB retrieval score. The comparison needs a download, which waits for the OK of Tony (question on the task).
- Runtime: onnxruntime on the CPU. Measured cold start with the model load and one embedding: 0.3 seconds and 198 MB of RAM. No server process is necessary.
- A long prompt is cut into windows of 200 words. The skill score is the highest score of the windows. Reason: the model reads only 256 word pieces, and one long prompt can contain more than one need.

### 6.3 The bubble: which results pass

Tony proposed a bubble: each skill with a similarity of 50 percent or more passes. The design keeps the bubble and changes how the border is set.

The reason for the change: a raw cosine value has a different meaning in each model. The value 0.5 can be too strict for one model and too loose for a different model. The literature gives this warning, and the tests measure the real score ranges.

The rule:

1. Take the first 20 results of the fused list.
2. Change each score into a confidence from 0 to 100 percent. The calibration uses labeled prompts: a confidence of 50 percent means that half of the results with this score were correct on the labeled set. Thus "50 percent" keeps the meaning that Tony gave it, for each model.
3. Keep each result with a confidence of T or more. The start value of T is 50 percent. The tests select the final value.
4. Cut the list at a large score jump. If the next result has much less confidence than the result before it, stop there.
5. Limits: a minimum of 0 results and a maximum of 5 results. A prompt with no match gets no hint and costs no tokens.

Reason for the limits: an adaptive list was better than a fixed list of 5 for Claude Sonnet 4.6 (93.1 against 87.1 percent). Zero results must be possible for prompts that need no skill.

### 6.4 The knowledge graph

The graph has two edge types. Each type holds a fact that the vectors do not hold.

| Edge | Source | Meaning |
|---|---|---|
| `mentions` | The body of skill A names skill B | B is a prerequisite or a partner of A |
| `used-with` | A and B were loaded in the same session, more frequently than by chance | Users need them together |

- A name counts as a mention only if it is a distinctive name. A distinctive name has a hyphen, or it is in backticks, or the word "skill" is near it. Names such as "status" are common words and give false edges.
- Always-on skills are removed from `used-with`, because they are in each session. private-skill is the example.
- The graph does not use tags, categories or vector neighbours. Reason: mcp-skillset uses tags and categories and gets dense groups with no information. The Kolluru study found that 98.6 percent of such edges link skills that the ranker already found together.

Use at search time:

1. The results that passed the bubble are the seeds.
2. Each neighbour of a seed along a `mentions` edge gets the score of the seed times 0.6. Each neighbour along a `used-with` edge gets the score times the edge strength.
3. A neighbour enters the result when its score passes the threshold. The maximum is 2 added skills.
4. The pointer of an added skill says why it is there: "used with X".

Reason for the direction: Graph-of-Skills lost 9.1 points when the walk went in the wrong direction. The walk goes from the skill that the prompt matched to the skill that it needs.

The local data at this time: about 200 `mentions` edges after the name filter and 9 `used-with` pairs. The graph is small. The tests measure if it adds recall on prompts that need two skills. If it does not, the final system keeps the graph only for the `mentions` edges, or removes it.

## 7. Delivery

### 7.1 Choice: hooks plus a command, no MCP server in version 1

| Option | For | Against |
|---|---|---|
| MCP server with search and load tools | Standard interface | The model must decide to call it. Public tests show that it frequently does not. A server process uses RAM all the time. |
| `UserPromptSubmit` hook | Operates on each prompt without a decision of the model. Tested in headless mode. | Sees only the prompt text, not the later needs. |
| Shell command `skill-vault search` | The model can search during a task. No process when not in use. | The model must know about it. |

The design uses the hook and the shell command. The `SessionStart` block tells the model about the command. An MCP server can come later as a thin layer on the same search code. It adds nothing to the tests.

### 7.2 The text that the hooks add

The `SessionStart` block (constant, about 600 to 900 tokens):

```
Skill Vault: most skills are not in the skill list.
Core skills: <name>: <one line> (for each core skill)
Domains in the vault: <domain> (<count> skills): <topics> (one line for each domain)
Before a task in one of these domains, search: skill-vault search "<what you need>"
```

The pointer block of the prompt hook (0 to about 400 tokens):

```
Skill Vault found skills for this prompt. Load each skill that fits BEFORE you start the work.
- <name>: <description, 200 characters maximum>. Load: Skill tool, name "<name>"
- <name>: <description>. Load: Read <path>/SKILL.md
If no skill fits, ignore this block.
```

Reasons for this wording:

- A direct command increased activation from 20 percent to 84 or 100 percent in public tests. A block that only shows scores decreased it.
- The block shows no scores. The model decides from the descriptions.
- The last line permits the model to ignore a bad hint. The hint is a suggestion, and the model is the second filter.

### 7.3 Rules of the prompt hook

- It fails open. On an error or after 2 seconds, it prints nothing and the prompt continues.
- It does not show the same skill two times in one session. A small state file for each session holds the names that were shown.
- It skips prompts of less than 3 words and prompts that start with `/`.
- It writes one line for each prompt to a local log: time, the names of the hints, the scores. The log does not contain the prompt text. Reason: the usage log of skill-router stores queries, which can contain private text.

## 8. Security

| Risk | Control |
|---|---|
| A skill with bad instructions enters the vault | No automatic download. Each new skill goes through `skill-audit` and the OK of Tony, as at this time. |
| A description changes the behavior of the model through the pointer | Pointers come only from audited skills. The hook removes line breaks and cuts each description at 200 characters. |
| Path tricks in a skill id | The loader accepts only a path that resolves to a location in the vault or in a skill folder. |
| Code in index files | The index is JSON and numpy arrays. No pickle. numpy loads with `allow_pickle=False`. |
| Network use | None at search time and at index time. The example prompts are the exception: one LLM call for each new skill, through the Claude login that is already in use. |
| A defective hook blocks all prompts | Fail open, with a 2 second limit. |

## 9. Scale estimate

| Count of skills | Full list (116 tokens each) | Name-only list (7 tokens each) | Skill Vault (constant block plus hints) |
|---|---|---|---|
| 100 | 11,600 | 700 | about 1,500 |
| 1,000 | 116,000 | 7,000 | about 1,800 |
| 5,000 | 580,000 | 35,000 | about 2,200 |

The block grows only with the count of domains, not with the count of skills. The tests replace the estimates in the last column with measured values.

Search cost at 5,000 skills: one matrix product of 45,000 vectors with 384 numbers each. This takes less than 10 milliseconds on this CPU.

## 10. Test plan

### 10.1 The corpus

- 168 skills that are on this computer: the personal skills, the plugin skills and the skills in `~/.agents/skills`. The built-in skills of Claude Code are in each arm and are not part of the comparison.
- The tests use copies in a scratch folder. The live folders do not change.
- For the scale tests of the search only, distractor skills (names and descriptions) increase the corpus to 1,000 and 5,000. They never enter a model context.

### 10.2 The prompts

- 120 or more prompts, each with labels for the skills that it needs.
- Types: direct wording, other wording with no shared key words, two skills in one prompt, no skill necessary, and near misses.
- A Sonnet subagent writes them without the example prompts of the index. The main session examines the labels.
- Half of the prompts set the parameters (the threshold). The other half give the reported results.

### 10.3 The arms

Search tests (offline, no model): BM25, vectors, hybrid, hybrid with example prompts, hybrid with graph. Measures: recall, precision, rate of false hints, time.

Full tests (headless `claude -p` with an isolated configuration, Haiku for the bulk, Sonnet for a sample):

| Arm | Native list | Hook |
|---|---|---|
| A0 Full list | All 168 skills with descriptions (the method at this time) | None |
| A1 Routers only | Core skills and routers | None |
| A2 Vault search only | No skills | Pointers for all skills |
| A3 Combined | Core skills and routers | Pointers, plus the search command |
| A4 Thin list | All 168 names without descriptions | Pointers |

Measures for each arm:

- Context tokens of the first request.
- Skill recall: the share of the labeled skills that the model loaded.
- Skill precision: the share of the loaded skills that were labeled.
- False loads on prompts that need no skill.
- Task quality: an LLM judge scores the answers of a sample with a rubric from the skill content.
- Time: the hook time and the full session time.

### 10.4 What counts as success

1. The combined arm uses less than 25 percent of the list tokens of arm A0.
2. Its skill recall is not lower than that of arm A0 by more than 3 points.
3. Its false load rate is less than 10 percent.
4. The hook adds less than 500 milliseconds.

If a target fails, the report says so and the recommendation changes.

## 11. Open points for Tony

1. The download of two small embedding models for the model comparison (question on the task).
2. The plugin huggingface-skills has 25 skills and one MCP server. In the final system, its skills move to the vault and the plugin goes off. Is the MCP server of this plugin in use?
3. The file `skill-budget` at this time increases the list budget so that no description is removed. The final system needs the opposite. The migration plan replaces it.

## 12. Changes after the tests

The tests are in `03-test-results.md`. They changed seven choices. The final design is version 2.

| Choice in version 1 | Result of the tests | Choice in version 2 |
|---|---|---|
| Core skills stay in the native list | The model loaded a listed skill for only 37 percent of the needs (Haiku) and 50 percent (Sonnet). After a correct hint from the hook, it loaded the skill in 96 to 100 percent of cases. | No skill must be in the native list. The hook is the primary path. The core skills are always candidates for the judge. |
| Router skills for each domain | Routers only: recall 19 percent. In the combined arm, the model opened a router in 1 of 208 sessions. | No routers. |
| A threshold on a calibrated confidence selects the hints | Hint F1 85 at the best threshold. Real dictated prompts: recall 43 to 50 percent. | A small model (the judge) selects from the 8 best search results plus the core skills. Hint F1 95.9. Real prompts: recall 92.9 percent. The threshold stays as the fallback when the judge fails. |
| One confidence from the full prompt | A prompt with two tasks got only the first skill (recall 60 percent for two-skill prompts). | The search operates on the prompt and on each clause. A skill gets its best confidence (recall 80 percent before the judge, 100 with the judge). |
| A cut at a score jump | No effect in the ablation. | Removed. |
| Graph expansion adds linked skills to the hints | No recall gain, and precision decreased by 11 points. | The graph does not add hints. The command `skill-vault show` prints the linked skills below the skill text. |
| snowflake-arctic-embed-xs as the candidate model | The three models gave the same quality on these prompts (F1 82 to 86). all-MiniLM-L6-v2 is the fastest. | all-MiniLM-L6-v2 stays. |

Two choices of version 1 got strong support:

- Example prompts for each skill. They added 8 to 14 points of recall at 5. With about 3,000 skills in the index and no example prompts, the threshold method found only 26 percent of the needs.
- The hybrid of keyword search and vector search. Keyword search with example prompts was as good as the hybrid in the ranking, and the hybrid gave the best calibrated hints.

### 12.1 The final pipeline for one prompt

1. The `UserPromptSubmit` hook gets the prompt. A prompt of less than 3 words gets no search.
2. The hybrid search operates on the prompt and on each clause. The result is a confidence for each skill.
3. The 8 skills with the highest confidence plus the core skills go to the judge. The judge is one call to Haiku in a separate headless process. It sees the prompt and one line of 300 characters for each candidate. It returns the skills that the prompt needs, or an empty list.
4. The hook adds one pointer for each selected skill, with a direct command to load it.
5. If the judge fails or takes more than 25 seconds, the hook uses the skills with a confidence of 0.6 or more.

### 12.2 Why a judge, and what it costs

- The search finds the correct skill in the candidates in 97 to 100 percent of cases. But its scores do not separate "needed" from "related" well. A language model does this well with a short list.
- The judge call is not part of the main session. It adds no tokens to the main context. In the tests, one call used about 7,800 Haiku tokens. The global instruction file of the user filled about 5,600 of them. The lean call (2026-11-22) uses about 2,750 tokens. It gives the same recall and a hint precision that is 2.7 points lower.
- It adds time: the median of the full hook is 2.5 seconds, and 95 percent of the calls end in 4.5 seconds. Without the judge, the hook takes 0.3 seconds.
- A setting selects the mode: `judge` (best quality), `parts` (no extra model call, 0.3 seconds, recall about 85 percent) or `off`.

### 12.3 What stays in the context

| Part | Tokens |
|---|---|
| Session block (2 lines) | about 170, with the frame that Claude Code adds |
| First pointer of a prompt | about 140 |
| Each more pointer | about 95 |
| Mean for one prompt in the tests | 251 |
| Full list of the same 162 skills | 20,689 |

### 12.4 Limits of version 2

- The hook sees one prompt, not the conversation. A follow-up prompt such as "yes, do that" gets no hint. The plan is to give the judge the prompt before it too. This is not tested.
- A need that shows only during a task gets no hint. The model must use the search command. In the tests, the model used the search in 1 to 3 percent of sessions.
- The plugin claude-mem must stay on, and its 30 skills stay registered. The thin list (names only) keeps their cost near 7 tokens for each skill.
- The built-in skills of Claude Code stay in the list. No control removes them.
