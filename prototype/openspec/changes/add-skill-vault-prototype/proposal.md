# Change: add the Skill Vault prototype

## Why

The skill list of Claude Code costs about 116 tokens for each skill in each session. This method cannot hold thousands of skills. Taskhive task 228f118a asks for a prototype of a tiered system (core skills, routers, a searched vault) and for tests that compare it with the full list.

## What Changes

- Add a search package `skv` with keyword search (BM25), vector search, rank fusion, a calibrated threshold and a small graph.
- Add a command `skill-vault` (build, search, show) and two hook scripts (session start, prompt submit).
- Add a benchmark: a corpus copy of the local skills, labeled prompts, offline search tests and full tests with headless Claude in five arms.

## Impact

- New code only, in this scratch repository. The live skills, plugins, hooks and configuration of the user do not change.
- Design: `../02-design.md`. Results: `../03-test-results.md`.
