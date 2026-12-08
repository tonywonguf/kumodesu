## Context

`skv-rs build` reads each SKILL.md file and writes four things for a skill: the row in `skills`, the keyword rows in `postings` and `fts`, and the vectors. The hook text for the model comes from `skills.description`. The search uses only `postings` and `vectors`.

Murmel task e4179268 found the recipe: a short description (verb first, with the tool and file type names) plus 4 to 6 quoted user requests. This change makes the recipe a product function.

## Goals / Non-Goals

Goals:

- The SKILL.md files and the hint text do not change.
- One measurement gate decides. A model does not decide.
- One removed entry restores the original state of a skill.
- A reviewer can read each step in one log.
- The function operates for a user who has only the `claude` command, or a different model command.

Non-Goals:

- A rewrite of the real SKILL.md file (Option B).
- A decision from the live hook log. The log is too small at this time.

## Decisions

1. The overlay is a JSON file, not a table in the index. The index is a product of its inputs, and a user can erase it and build it again. The overlay is an input, as the example prompts are.
2. The overlay changes only the search rows. The column `skills.description` keeps the original text, thus the model reads the text of the author in the hint. A bad rewrite can then change only which skill the hook finds. It cannot tell the model a false thing about the skill. The gate measures exactly the part that changes.
3. An overlay entry has the hash of the original fields (`base`). If the author changes the description, the hash is different, the build ignores the entry, and the next run processes the skill again.
4. The hash of a skill row includes the overlay entry only when an entry is active. Thus an upgrade does not embed all skills again.
5. The test prompts come from a call that gets only the skill body. It does not get the name, the description or the rewrite. The rewrite call does not get the test prompts. The two calls are separate processes.
6. The comparison is "no overlay" against "all candidates". Candidates are the active entries plus the new rewrites. Thus each run measures the active entries again, and the reversal needs no second procedure.
7. Decision rule for a candidate skill S, with the sure tier of the hook as "hint":
   - `gain`: hints on the prompts of S after, minus before. It must be the margin or more (default 2 of 8 prompts).
   - `stolen`: prompts of a different skill where that skill lost its hint and S got a new hint. It must be 0.
   - `false_none`: new hints of S on prompts that need no skill. It must be 0.
   - `false_other`: new hints of S on prompts of a different skill. It must be half of `gain` or less.
8. A changed text changes the word statistics of the full index, thus a skill can lose a hint with no clear cause. After the rule passes for each candidate, a guard makes sure that no skill has fewer hints than before and that the no-skill prompts have no more hints than before. If the guard fails, the optimizer removes the candidates that got new hints on the lost prompts, and it measures again. If it finds no such candidate, or if 8 rounds give no stable set, it starts a search. The search adds the candidates one at a time (the active rewrites first, then the largest gain first). A candidate stays only if the rule passes for each rewrite in the set and the guard finds no loss. The search has a limit of 40 steps for one run, and each step is one index build. The first prototype showed that the older design (remove the candidate with the smallest gain) removed all candidates that passed the rule.
9. A skill that has no room for the margin (for example 7 or 8 hints of 8 before) gets no rewrite call. The log records the reason.
10. The model command is a shell command template in `KUMODESU_LLM_CMD`. The prompt goes to standard input and the answer comes from standard output. The automatic tests use a fake command, thus they need no network.
11. Language: Rust, in the `skv-rs` binary. The comparison needs the same search code as the hook, and a second language in the install adds a dependency for each user.

## Risks / Trade-offs

- [8 prompts for each skill are a small sample] → the margin, the strict rule for other skills, and a new measurement in each run.
- [The test prompts come from a model, not from real users] → a later change can add the hook log as a second signal.
- [Model cost] → no rewrite call for a skill with no room, a limit for each run (`--max`), and the timer is opt-in.
- [The model output is not valid JSON or is too long] → the optimizer makes sure that the output obeys the limits, tries one more time, and then records an error for the skill.

## Migration Plan

The change adds files only. With no overlay file, the build gives the same index rows as before. To remove the function, erase `overlay.json` and do `kumodesu reindex`.
