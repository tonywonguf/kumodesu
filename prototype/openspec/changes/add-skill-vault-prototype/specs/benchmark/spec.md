## ADDED Requirements

### Requirement: Reproducible benchmark
The benchmark SHALL contain a labeled prompt set of 100 or more prompts, which includes prompts that need no skill, and scripts that make the result tables again from the saved outputs.

#### Scenario: Results are made again
- **WHEN** a person starts the report script on the saved outputs
- **THEN** the script prints the same tables

### Requirement: Isolated test sessions
Each full test SHALL start Claude Code with the project configuration only, so that the live skills, plugins, hooks and MCP servers of the user do not load.

#### Scenario: A test session starts
- **WHEN** an arm session starts
- **THEN** its init record lists only the skills of the arm and the built-in skills
