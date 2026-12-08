## ADDED Requirements

### Requirement: Hybrid skill search
The system SHALL rank skills for a prompt with keyword search and vector search, and SHALL join the two ranked lists with reciprocal rank fusion.

#### Scenario: A prompt names a tool
- **WHEN** the prompt contains the exact name of a skill
- **THEN** that skill is in the first three results

#### Scenario: A prompt uses other words
- **WHEN** the prompt describes the task of a skill without the words of its description
- **THEN** the vector search can put that skill in the results

### Requirement: Calibrated threshold
The system SHALL return only the results whose calibrated confidence is equal to or more than the configured threshold, with a maximum of five results.

#### Scenario: A prompt needs no skill
- **WHEN** no skill has a confidence that passes the threshold
- **THEN** the search returns an empty list

### Requirement: Graph expansion
The system SHALL add a maximum of two skills that are linked to a result by a `mentions` edge or a `used-with` edge, and SHALL give the reason for each added skill.

#### Scenario: A skill names a partner skill
- **WHEN** a result has a `mentions` edge to a skill that passes the expansion score
- **THEN** the partner skill is added with the reason "used with" and the name of the result

### Requirement: No network at search time
The system SHALL NOT make a network call when it searches.

#### Scenario: Offline search
- **WHEN** the computer has no network connection
- **THEN** the search gives the same results
