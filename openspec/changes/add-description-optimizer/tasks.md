## 1. Index build

- [x] 1.1 Add the overlay to `BuildOpts` and to `db::build` (search rows from the overlay, `skills.description` from the SKILL.md file, hash rule)
- [x] 1.2 Add `--overlay FILE` to `skv-rs build`

## 2. Shared hook route

- [x] 2.1 Move the tier selection of `answer` to one function that the hook and the optimizer use
- [x] 2.2 Move the hint text to one function, for the token estimate

## 3. Optimizer

- [x] 3.1 State folder: prompt store, state file, audit log, run folders
- [x] 3.2 Model call through the command template, with one more try for a bad answer
- [x] 3.3 Test prompts from the skill body only
- [x] 3.4 Rewrite with the recipe file
- [x] 3.5 Measurement with no overlay and with all candidates, decision rule, guard, rounds
- [x] 3.6 Apply: overlay file, index build, state file, report of the run
- [x] 3.7 Subcommands `status`, `log`, `show`, `revert`

## 4. Scripts

- [x] 4.1 `kumodesu optimize` and the overlay in `kumodesu reindex`
- [x] 4.2 Installer: recipe and no-skill prompts in the data folder, opt-in timer; uninstaller removes the timer
- [x] 4.3 `scripts/test-optimize.sh` with a fake model command

## 5. Evidence

- [x] 5.1 Prototype run on a copy of the live index and on a copy with no example prompts
- [x] 5.2 Report in `docs/` and the README section
