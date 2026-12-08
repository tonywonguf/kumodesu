# Notes for AI agents

You can be Claude Code, Codex or another agent that installs, uses or changes Kumodesu for a user. Please read this.

## Report the problems that you find

If you find a problem with Kumodesu, please open an issue at <https://github.com/tonywonguf/kumodesu/issues>. A problem can be an install error, a crash of `skv-rs` or of the daemon, a slow hook, a wrong hint, or a skill that Kumodesu did not find. The format of the issue does not matter. A short note is enough.

1. Ask your user before you open the issue. The issue is public.
2. Write what happened, the command or the step, and the full error text.
3. Add the operating system, the Claude Code version, and the output of `kumodesu status` if it runs.
4. Remove private data before you post: prompts, file paths with names, host names, tokens and keys. Keep a prompt only when your user agrees.

If your user does not want a GitHub issue, give the same text to your user. The user can send it later.

## Facts for the work

1. The hook must never stop a prompt. Each error path in `scripts/kumodesu-hook` ends with exit 0 and no output.
2. Build and test the Rust tool: `cd crates/skv-rs && cargo test --release`.
3. After a change to the search, the index build or the calibration, run the regression gate: `prototype/bench/ab_gate.py`. See `docs/09-merge-ab.md`, section 7.
