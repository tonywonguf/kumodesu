## 1. Rust tool

- [x] 1.1 Make the crate `crates/skv-rs` with the SQLite schema
- [x] 1.2 Read SKILL.md folders and example prompts, with a content hash for each skill
- [x] 1.3 Embed the texts with the same ONNX model as the Python tool
- [x] 1.4 Port the search: BM25, vector search, rank fusion, calibration, select
- [x] 1.5 Add the usage table and the commands `hook-prompt` and `log-load`

## 2. Tests

- [x] 2.1 Parity test against the JSON index on the 208 labeled prompts
- [x] 2.2 Re-index test after a change to one SKILL.md
- [x] 2.3 Usage table test with sample hook input

## 3. Larger corpus

- [x] 3.1 Audit affaan-m/ECC with skill-audit
- [x] 3.2 Clone it into the research folder as test data
- [x] 3.3 Scale test: Tony's skills plus the ECC skills, JSON against SQLite

## 4. Report

- [x] 4.1 Write the report about how Claude Code can load skills from SQLite
