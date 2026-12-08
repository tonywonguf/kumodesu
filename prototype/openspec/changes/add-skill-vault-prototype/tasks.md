# Tasks

## 1. Corpus and index
- [x] 1.1 Copy the local skills to `corpus/` and write `data/corpus.json`
- [x] 1.2 Add example prompts for each skill to `data/examples.json`
- [x] 1.3 Build the index: records, vectors, graph

## 2. Search
- [x] 2.1 BM25, vector search and rank fusion
- [x] 2.2 Calibrated threshold with a score jump cut
- [x] 2.3 Graph expansion
- [x] 2.4 Command `skill-vault` with `build`, `search` and `show`

## 3. Delivery
- [x] 3.1 Session start hook and prompt hook
- [x] 3.2 Router generation

## 4. Benchmark
- [x] 4.1 Labeled prompts
- [x] 4.2 Offline search tests
- [x] 4.3 Five arms and the headless test harness
- [x] 4.4 Task quality judge (the code is complete; the test stopped at 5 scores, see section 7 of `03-test-results.md`)
- [x] 4.5 Scale test
- [x] 4.6 Result tables

## 5. Later changes

- [x] 5.1 Judge call that selects the hints (arms B2 and B3)
- [x] 5.2 Lean judge call (`CLAUDE_CODE_DISABLE_CLAUDE_MDS`) and the optional gate `SKV_JUDGE_MIN`
- [x] 5.3 Experiment with local models in place of the judge call (`bench/exp_local.py`), with `OLLAMA_URL` for the laptop
