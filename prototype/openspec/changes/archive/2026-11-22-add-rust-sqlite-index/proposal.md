## Why

The skill index of the prototype is a set of JSON and numpy files. A full build is necessary after each change to a skill. No record of the hinted and loaded skills exists. Tony wants one SQLite file, a tool in Rust, and a test on a much larger set of skills.

## What Changes

- Add `skv-rs`, a Rust tool that builds and searches the index in one SQLite file.
- The SQLite file has an FTS5 table, a table for the BM25 term counts, a table for the vectors, a content-hash column for each skill, and a usage table.
- The search gives the same result as the Python tool on the 208 labeled prompts.
- A new build reads only the skills whose SKILL.md text changed.
- Add a test corpus from the public repo affaan-m/ECC. It stays in the research folder as test data only.
- Add a short report about how Claude Code can load skills from SQLite.

## Out of scope

- No change to the live skills, hooks or settings of Tony.
- SKILL.md folders stay the source of truth.

## Impact

- New crate `crates/skv-rs` in the Kumodesu repo.
- New scripts in `prototype/bench/` for the parity test and the scale test.
