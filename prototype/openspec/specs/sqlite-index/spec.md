# sqlite-index Specification

## Purpose

TBD - created by archiving change add-rust-sqlite-index. Update Purpose after archive.

## Requirements

### Requirement: Index in one SQLite file
The tool SHALL keep the skill records, the BM25 term counts, an FTS5 table, the vectors, the calibration weights and the graph edges in one SQLite file.

#### Scenario: Build from the corpus
- **WHEN** the operator starts `skv-rs build` on a corpus folder
- **THEN** the tool writes one SQLite file that contains each skill of the corpus

### Requirement: Same results as the JSON index
The search of the tool SHALL give the same ranked skills and the same selected skills as the Python JSON index on the 208 labeled prompts.

#### Scenario: Parity test
- **WHEN** the parity script compares the two tools on the 208 prompts
- **THEN** the top 20 skills and the selected skills are the same for each prompt

### Requirement: Incremental re-index
The tool SHALL store a content hash for each skill and SHALL read again only the skills whose hash changed.

#### Scenario: One SKILL.md changes
- **WHEN** one SKILL.md file changes and the operator starts `skv-rs build` again
- **THEN** the tool embeds only that skill and keeps the rows of all other skills

### Requirement: Usage table
The tool SHALL record each hinted skill and each loaded skill, with the time, the session id and a hash of the prompt.

#### Scenario: A hook call
- **WHEN** the prompt hook hints two skills and the model loads one of them
- **THEN** the usage table has two rows of kind `hinted` and one row of kind `loaded`
