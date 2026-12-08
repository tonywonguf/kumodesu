## ADDED Requirements

### Requirement: Prompt hook gives pointers
The prompt hook SHALL add one pointer for each search result, with the name, a description of 200 characters maximum, and the way to load the skill.

#### Scenario: A vault skill matches
- **WHEN** the search returns a skill that is not registered
- **THEN** the pointer gives the path of its `SKILL.md` file

#### Scenario: No skill matches
- **WHEN** the search returns an empty list
- **THEN** the hook prints nothing

### Requirement: Fail open
The prompt hook SHALL print nothing and exit with code 0 when an error occurs or when the search takes more than 2 seconds.

#### Scenario: The index is missing
- **WHEN** the index files do not exist
- **THEN** the hook exits with code 0 and prints nothing

### Requirement: Path guard
The `show` command SHALL refuse a skill path that resolves to a location outside the configured skill roots.

#### Scenario: A path with parent folder steps
- **WHEN** the requested id contains `..`
- **THEN** the command refuses the request
