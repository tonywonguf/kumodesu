## Why

The hook finds a skill from its name, its description and its example prompts. Many descriptions are vague, too long, or do not say when to use the skill. A skill of a new user has no example prompts. An offline test (Murmel task e4179268) shows that a rewrite of the search text gives 13 to 20 more points of recall for skills with no example prompts at 3,000 and 9,403 skills.

The owner of the repository wants this to operate by itself, for each new skill, with a measurement before a rewrite stays, and with an audit trail for review.

## What Changes

- `skv-rs build` gets the flag `--overlay FILE`. The overlay file gives a search text (description and when-to-use text) for some skills. The index uses this text for the keyword search and for the vector search. The SKILL.md file does not change. The hint text that the model reads does not change.
- New command `skv-rs optimize` with the subcommands `run`, `status`, `log`, `show` and `revert`.
- `optimize run` does these steps: a model call writes test prompts from the skill body only, a second model call rewrites the search text with one fixed recipe, and the search of the hook is compared before and after for the prompts of all skills. A rewrite stays only when it passes the gate. Each run also measures the rewrites that are active, and it reverses each one that does not pass.
- An append-only audit log records each rewrite, each measurement, each decision and each reversal.
- The control command `kumodesu` gets `optimize`. `kumodesu reindex` passes the overlay file to the build.
- The installer gets the opt-in flag `--optimize-timer`, which installs a weekly user timer.

## Capabilities

### New Capabilities

- `description-optimizer`: index-side rewrite of the search text of a skill, with a measurement gate, automatic reversal and an audit log.

### Modified Capabilities

None. This repository had no OpenSpec specifications before this change.

## Impact

- Code: `crates/skv-rs/src/db.rs` (overlay in the build), `crates/skv-rs/src/main.rs` (shared route function, new command), new file `crates/skv-rs/src/optimize.rs`, `scripts/kumodesu`, `scripts/install.sh`, `scripts/uninstall.sh`, new test `scripts/test-optimize.sh`, new data folder `prototype/data/optimize/`.
- Data: new file `overlay.json` in the data folder, new folder `optimize/` in the state folder.
- Cost: two model calls for each skill that the optimizer processes. The search comparison uses no model call.
- Risk: a rewrite can take hints from another skill. The gate and the reversal control this risk. The original text is always in the SKILL.md file.
- Not in this change: a rewrite of the real SKILL.md file (Option B), and the use of the live hook log (hinted, then loaded) as a second signal.
