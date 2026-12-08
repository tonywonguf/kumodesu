# Recommendation and migration plan for the skill system

Task: Taskhive 228f118a. Date: 2026-11-22. Phase 4 of 4.

Nothing in the live setup changed. Each step in this plan waits for the approval of Tony.

## 1. Recommendation

Change from "all skills in the list" to "no skill in the list, a hook selects the skills for each prompt". This is arm B3 in the tests.

The system has three parts:

1. A vault folder that holds all skills. Claude Code does not list its content.
2. A search index of the vault (keywords and vectors, with example prompts for each skill).
3. A hook on each prompt. It searches the index. A Haiku call selects the skills that the prompt needs from 8 search results plus the core skills. The hook tells the main model to load them.

## 2. What the tests show

| Measure | Full list at this time | Recommended system |
|---|---|---|
| Skill recall, 208 prompts, Haiku | 36.8 percent | 97.4 percent |
| Skill recall, 80 prompts, Sonnet | 50.0 percent | 98.4 percent |
| Skill precision | 97.7 percent | 96.6 percent |
| F1 | 53.5 | 97.0 |
| Skill recall, holdout test, 68 of 110 prompts (test not complete) | 56.9 percent | 96.6 percent |
| Skill system tokens for 162 skills | 20,689 | 251 |
| Skill system tokens for 3,000 skills | about 383,000 (not possible) | about 251 |
| Recall of the hints with 2,962 skills in the index | not possible | 93.9 percent |

The full details are in `03-test-results.md`.

The surprise of the tests: the list is not only expensive. It also works badly. With all descriptions in the context, the model loaded the right skill for only 37 to 50 percent of the needs. After a direct pointer from the hook, it loaded the skill in 96 to 100 percent of cases.

## 3. What it costs

| Cost | Value |
|---|---|
| Time for each prompt | 2.5 seconds median, 4.5 seconds for 95 percent of the prompts. Without the Haiku call: 0.3 seconds, with recall near 85 percent. |
| Haiku use | One lean call of about 2,750 Haiku tokens for each prompt of 3 words or more. It is outside the main context. The optional gate (`SKV_JUDGE_MIN=0.15`) removes about 30 percent of the calls. Then recall decreases from 99 to 97 percent in the offline test. |
| Local model in place of the Haiku call | Tested and not recommended. 7 local models and 1 local language model were worse: F1 83 to 88 against 94.5 to 96.2 for the Haiku judge (section 11 of the results). |
| False loads | 3.7 percent of the prompts that need no skill (Haiku), 7.1 percent (Sonnet, 2 of 28). A false load costs the tokens of one skill body. |
| New parts to maintain | One Python package, one hook entry, one index. Each new skill needs example prompts (one Haiku call for each skill, one time). |
| Dependence | If the hook fails, no skill is suggested. The hook fails open: the prompt continues. The command `skill-vault search` stays available. |

## 4. The target setup

| Part | Location | Notes |
|---|---|---|
| Code | New repository `~/github/skill-vault` | From the prototype branch `skill-vault-prototype`. Its own Python environment. |
| Vault | `~/.claude/skill-vault/<skill>/SKILL.md` | Skills that are not in a skill folder of Claude Code |
| Index | `~/.local/share/skill-vault/index/` | JSON and numpy files, about 3 KB for each skill |
| Hook | One `UserPromptSubmit` entry and one `SessionStart` entry in `~/.claude/settings.json` | Timeout 45 seconds, fails open |
| Session block | 2 lines, about 170 tokens | Says that the vault exists and gives the search command |
| Native list | Built-in skills, and the skills of plugins that must stay on (claude-mem), as names only | A small list budget removes their descriptions |
| Log | `~/.local/state/skill-vault/hook.jsonl` | Hints, times and loads. No prompt text. |

Things that the final system does not have, because the tests showed no value: router skills, a knowledge graph in the ranking, a fixed cosine bubble, and a second embedding model.

## 5. Migration plan

Each step is one Taskhive task. Each step has a test and a way back. A later step starts only when the step before it passed and Tony approved it.

### Step 1. Make the project repository (no live change)

- Work: move the prototype to `~/github/skill-vault` with OpenSpec, unit tests and its own Python environment. Copy the embedding model file out of the Chroma cache.
- Needs from Tony: the OK for three packages after the audit (numpy, onnxruntime, tokenizers). The prototype used the copies in the environment of the `skill-scanner` tool.
- Test: the offline tests and 20 full test sessions give the same numbers as in `03-test-results.md`.
- Way back: remove the folder.

### Step 2. Shadow mode on the live setup (7 days)

- Work: add the prompt hook in a mode that writes only to the log. It adds no text to the context. The Haiku call starts in the background, so the prompt does not wait.
- Test: after 7 days, a report compares the hints with the skills that the main model loaded in the sessions. The report gives recall, precision, hook times and failures for the real prompts of Tony with his usual model (Opus).
- Go to step 3 if the hints had a correct skill for 85 percent or more of the real loads, and no prompt was blocked.
- Way back: remove one hook entry.

### Step 3. Turn the hints on, with the list unchanged

- Work: the hook adds the pointers. The list stays as it is. This step adds tokens (170 to 400 for each prompt) and saves none.
- Evidence: no full test. The test arm for this step (full list plus the hook with the judge) has 2 of 80 sessions, because Tony stopped the tests. The hints-only test gives a correct hint for 99 percent of the needs. This step is the live test of the arm.
- Test: 7 days of use. Tony reports wrong or missing hints. The log gives the load rate after a hint.
- Way back: set the hook to shadow mode.

### Step 4. Change the list to names only

- Work: set a small list budget (`SLASH_COMMAND_TOOL_CHAR_BUDGET`), so that the descriptions leave the list and the names stay. Change the tool `skill-budget`, which increases the budget at this time. All skills stay installed, and the Skill tool loads them as before.
- Saving: about 10,000 tokens in each session (from about 11,400 to about 700 for the names).
- Evidence: arm A4 has names only and a hook with no judge. It got 81.6 percent recall against 36.8 percent for the full list (section 5.3 of the results). The same arm with the judge has 1 of 80 sessions, because Tony stopped the tests.
- Test: the list size in `/context`, and 7 days of use with no decrease of the load rate in the log.
- Way back: restore the old budget value. One line.

### Step 5. Open the vault for the skills that are on disk but not in the list

- Work: make `~/.claude/skill-vault`. Add the 77 skills of `~/.agents/skills` to the index, with example prompts. These skills are on the computer at this time, but the model cannot find them.
- Test: 30 new prompts for these skills. Target: the hook suggests the correct skill for 90 percent or more.
- Way back: remove the skills from the index.

### Step 6. Move the skill-only plugins and the rare personal skills to the vault

- Work: copy the skills of huggingface-skills (25), frontend-design and karpathy-skills to the vault and set the plugins to off. A sync script copies them again after a plugin update. Move the personal skills that had no load in 30 days.
- Needs from Tony: a decision about the MCP server of the huggingface-skills plugin (see section 6).
- Test: the same prompts as before the move give the same hints. The list in `/context` holds only built-in skills and claude-mem names.
- Way back: set the plugins to on.

### Step 7. Learning loop and weekly report

- Work: a weekly job reads the hook log. It adds real prompts that led to a load as example prompts for that skill, fits the confidence model again, and writes a short report (load rate after a hint, hints that were ignored, prompts with a manual load and no hint).
- Reason: the tests had only 20 real prompts with a need. The system must learn the wording of Tony from real use.
- Test: the report exists each week, and recall on the real prompts does not decrease.

### Step 8. Grow the vault

- Work: a command `skill-vault add <source>` that does the audit (`skill-audit`), asks Tony for the OK, makes the example prompts and updates the index.
- Test: with 1,000 or more skills in the vault, the benchmark of this research gives a hint recall of 90 percent or more.
- Rule: no automatic download of skills. The audit rule stays.

### Step 9. Research that stays open

- Give the judge the prompt before the current prompt, for follow-up prompts such as "yes, do that".
- A trigger during a task (for example on a file read), because the prompt does not show all needs.
- A test with Opus as the main model. The tests used Haiku and Sonnet.
- A faster judge path, to decrease the 2.5 seconds.
- A small local classifier that learns from the decisions of the Haiku judge in the log. It can possibly replace some of the Haiku calls.
- Complete the holdout test and the task quality test. They stopped on 2026-11-22 to save tokens. Sections 7 and 9 of the results give the commands.

## 6. Decisions for Tony

1. Is 2.5 seconds more for each prompt acceptable? Most sessions of Tony are background sessions. Suggested answer: yes, with the fast mode (0.3 seconds, no Haiku call) as a setting for interactive sessions. Note: Tony said on 2026-11-22 that the time for each prompt matters less than token use and quality.
2. The OK for the three Python packages after the audit (step 1).
3. Is the MCP server of the huggingface-skills plugin in use? If it is, it gets its own entry in the MCP configuration before the plugin goes off (step 6).
4. The name and the location of the repository. Suggested: `~/github/skill-vault`, private.

## 7. Risks

| Risk | Control |
|---|---|
| The live result with Opus and real sessions is different from the tests | Step 2 measures this before a change that the model can see |
| The hook makes each prompt slow or fails | Fail open, a 45 second limit, a fallback with no Haiku call, and one line to turn it off |
| A wrong hint loads a wrong skill | Measured: 3.7 to 7.1 percent of the no-need prompts. The weekly report shows them. |
| A skill is needed during a task and the prompt did not show it | The search command stays. Step 9 has the research for a trigger during a task. |
| A bad skill enters the vault | No automatic download. `skill-audit` and the OK of Tony for each new source. |
| A Claude Code update changes hooks or the list budget | Steps 3 and 4 each have a way back of one line. The hook has a test that operates in an isolated session. |
