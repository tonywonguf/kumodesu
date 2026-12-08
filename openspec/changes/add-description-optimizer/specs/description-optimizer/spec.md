## ADDED Requirements

### Requirement: Overlay text in the index build

The build MUST take an overlay file that gives a search text for some skills. For a skill with an active overlay entry, the keyword rows and the description vector MUST come from the overlay text. The SKILL.md file and the column `skills.description` MUST NOT change.

#### Scenario: Active entry

- **WHEN** the overlay file has an entry for a skill and the `base` hash of the entry is equal to the hash of the original fields
- **THEN** the build writes the keyword rows and the description vector from the overlay text, and `skills.description` has the original description

#### Scenario: Stale entry

- **WHEN** the description in the SKILL.md file changed after the rewrite
- **THEN** the build ignores the entry and uses the original text

#### Scenario: Removed entry

- **WHEN** an entry is removed from the overlay file and the build operates again
- **THEN** the index rows of the skill are equal to the rows of a build with no overlay

#### Scenario: No overlay file

- **WHEN** the build gets no overlay file
- **THEN** the hash of each skill is equal to the hash of the version before this change, and the build embeds no skill again

### Requirement: Separate calls for test prompts and rewrite

The optimizer MUST get the test prompts of a skill from a model call that gets only the body of the SKILL.md file. The rewrite call MUST NOT get the test prompts.

#### Scenario: Body only

- **WHEN** the optimizer makes test prompts for a skill
- **THEN** the text that it sends to the model has no name, no description and no rewrite of the skill

### Requirement: Measurement gate

The optimizer MUST compare the hook search with no overlay against the hook search with all candidate entries, for the test prompts of all skills and for prompts that need no skill. It MUST keep a rewrite only when the gain on the prompts of the skill is the margin or more, no other skill lost a hint to it, and it has no new hint on a prompt that needs no skill.

#### Scenario: Clear gain

- **WHEN** a rewrite gives 2 or more new hints on the 8 prompts of its skill and changes no hint of another skill
- **THEN** the optimizer writes the entry to the overlay file and updates the index

#### Scenario: Gain less than the margin

- **WHEN** a rewrite gives fewer new hints than the margin
- **THEN** the optimizer does not keep the entry and records the reason

#### Scenario: Hint taken from another skill

- **WHEN** another skill loses a hint on one of its prompts and the rewritten skill gets a new hint on that prompt
- **THEN** the optimizer does not keep the entry and records the two skill names

#### Scenario: Loss with no clear cause

- **WHEN** a skill has fewer hints after the candidates are in the index, and no candidate got a new hint on the lost prompts
- **THEN** the optimizer adds the candidates one at a time, keeps only a candidate that causes no loss, and records each step in the audit log

#### Scenario: No room

- **WHEN** a skill has so many hints before the rewrite that the margin is not possible
- **THEN** the optimizer makes no rewrite call for the skill and records the reason

### Requirement: Automatic reversal

Each run MUST measure each active entry again with the same rule. The optimizer MUST remove an entry that does not pass, and the next build MUST restore the original index rows of the skill.

#### Scenario: Entry stops to pass

- **WHEN** an active entry passed in an earlier run and does not pass in this run
- **THEN** the optimizer removes the entry, updates the index, and records a reversal with the reason

#### Scenario: Manual reversal

- **WHEN** the user does `optimize revert` for a skill
- **THEN** the optimizer removes the entry, updates the index, and records a manual reversal

### Requirement: Audit log

The optimizer MUST append one JSON line to the audit log for each rewrite (with the old text and the new text), each measurement, each decision (with its numbers and its reason) and each reversal. It MUST NOT change or erase earlier lines. The commands `optimize log` and `optimize show` MUST show the log in a form that a person can read.

#### Scenario: Review of one skill

- **WHEN** the user does `optimize show` for a skill
- **THEN** the output shows the original text, each rewrite, the hints before and after, and each decision with its reason, in time sequence

#### Scenario: Dry run

- **WHEN** the user does `optimize run --dry-run`
- **THEN** the optimizer writes the log and the report of the run, and the overlay file and the index do not change

### Requirement: Configurable model command

The optimizer MUST call the model through a command template from the configuration. The command gets the prompt on standard input and gives the answer on standard output.

#### Scenario: Fake command in a test

- **WHEN** the configuration gives a script as the model command
- **THEN** the optimizer completes a run with no network connection
