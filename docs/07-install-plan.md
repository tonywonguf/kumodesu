# The install plan for a live Claude Code setup

Date: 2026-11-22. Taskhive task 2b0d802b. Update of 2026-11-23 (Murmel task 0601aafc): the default arm is R7, and the installer has the list mode `names`.

## 1. Short answer

One command installs Kumodesu in the Claude Code setup of the current user. One command removes it and restores `~/.claude/settings.json` byte for byte. The two commands passed all conditions of the install test on a copy of the setup. The live setup did not change. The install waits for the approval of the owner.

Install, from the repository folder on the default branch:

```sh
scripts/install.sh
```

The installer uses arm R7 when you give no `--arm` value. Section 2 describes the arms.

Remove:

```sh
~/.local/share/kumodesu/bin/kumodesu-uninstall
```

Stop the hints, with no uninstall:

```sh
~/.local/share/kumodesu/bin/kumodesu off
```

The install needs no sudo and no outside package. It changes only files in the home folder.

| Measured on the copy, arm R7 | Value |
|---|---|
| Conditions of the install test | 131 of 131 pass |
| Hook time for 20 prompts | 22 ms at p50, 60 ms at p95, 64 ms maximum |
| Time limit | 150 ms at p95 |
| Skills in the index | 185 |
| Skills removed from the native list | 13 |
| Core skills with only the name in the native list | 9 |
| Memory of the daemon | 151 MB |
| Stopped daemon | The prompt continues, with a correct hint in 257 to 272 ms |

## 2. The arm

An arm is one configuration of the end-to-end test (Taskhive task 24347441). The installer has one value for each arm. An arm has two parts: the hint policy of the hook, and the list mode. The list mode tells the installer which personal skills and synced skills stay in the native skill list.

| List mode | Native skill list |
|---|---|
| `none` | No personal skills and no synced skills |
| `core` | The core skills of `scripts/core-skills.txt`, each with its name and its description |
| `names` | The core skills, each with only its name (the value `name-only` in `skillOverrides`) |
| `keep` | The installer does not change the list |

| Arm | List mode | Sure limit | Possible limit | Hook search | Daemon |
|---|---|---|---|---|---|
| R1 | `none` | 0.6 | 0.15 | BM25 and vectors (`SKV_MODE=parts`) | Yes |
| R2 | `none` | 0.3 | No possible tier | BM25 only (`SKV_MODE=bm25`) | No |
| R3 | `core` | 0.6 | 0.15 | BM25 and vectors | Yes |
| R6 | `none` | 0.4 | 0.1 | BM25 and vectors | Yes |
| R7, the default | `names` | 0.4 | 0.1 | BM25 and vectors | Yes |
| R7L | `names` | 0.4 | 0.1 | BM25 and vectors | Yes |
| R7S | `names` | 0.4 | 0.1 | BM25 and vectors | Yes |

The option `--list MODE` replaces the list mode of an arm. `scripts/install.sh --policy --arm ARM` prints the hint policy and the list mode of an arm, and it installs nothing.

R7 has the hint policy of R6, which gave the highest recall in the tests, and the list mode `names`. R7L and R7S have the limits of R7 and three more rules that remove hints. The rules are the lead rule, a maximum of 3 sure skills, and a hint budget of 1,200 characters. R7S also has a strict text for a possible skill beside a sure skill. The tests used Haiku, with two runs on 979 prompts. R7L had 27 percent fewer incorrect skill loads than the hint policy of R7, and no measured recall loss. Its answer quality was lower in a test of 27 cases. R7S had 45 percent fewer incorrect loads and 2.0 points less recall. `docs/13-eval-fixes.md`, section 3.5, describes the rules and has the tests that selected R7.

The first end-to-end test named R1 as the best arm (`docs/06-e2e-ab.md`). R3 has the same hook as R1.

| Arm | Recall, 208 prompts | Recall, 68 holdout prompts | Recall, dictation prompts |
|---|---|---|---|
| Full native list (A0) | 36.8 | 56.9 | 22.6 |
| R1 | 88.6 | 93.1 | 77.4 |
| R3 | 86.8 | 94.8 | 73.6 |

The default arm keeps the core skills in the native list, for this reason. A live setup can have standing instructions. Such a setup tells the agent to load some skills by name with the Skill tool (for example from `CLAUDE.md` or from a `SessionStart` hook). With the list mode `none`, each personal skill gets the value `user-invocable-only`, and the Skill tool refuses it. One session showed the error: `Skill private-skill is disabled for model invocation in skillOverrides settings`.

The list mode `core` prevents this error, but the descriptions of the core skills add approximately 1,900 tokens to each request. The list mode `names` keeps only the names, which use approximately 90 tokens for 11 core skills. The Skill tool still loads a skill that has the value `name-only`. `docs/13-eval-fixes.md` has the test of a standing instruction for the three list modes.

For a setup with no such instructions, `scripts/install.sh --list none` gives the smallest native list. The install test passes for each of the seven arms.

## 3. Each change of the install

### 3.1 New files

| Path | Content |
|---|---|
| `~/.local/share/kumodesu/bin/` | `skv-rs` (release build, 39 MB), `kumodesu-hook`, `kumodesu`, `kumodesu-uninstall` |
| `~/.local/share/kumodesu/model/` | A copy of the embedding model all-MiniLM-L6-v2 (`model.onnx`, `tokenizer.json`, 90 MB) |
| `~/.local/share/kumodesu/data/` | Example prompts, domains, calibration weights, the core skill list |
| `~/.local/share/kumodesu/corpus/` | One link for each skill folder that the tool found |
| `~/.local/share/kumodesu/index/skills.sqlite` | The index |
| `~/.local/share/kumodesu/` | `sources.json`, `registered.txt`, `overrides.json`, `session.txt`, and the marker file `.kumodesu-install` |
| `~/.config/kumodesu/env` | The configuration. The hook and the service read this one file. |
| `~/.config/systemd/user/kumodesu.service` | The service for the daemon |
| `~/.local/state/kumodesu/` | `install.log`, `daemon.log`, `hook.jsonl`, `manifest.json`, and `backup/settings.json.DATE` |

The data folder uses 134 MB. The installer copies the model from `~/.cache/chroma/onnx_models/all-MiniLM-L6-v2/onnx`. It downloads nothing.

### 3.2 The service

The installer writes this unit file, then it does `systemctl --user daemon-reload` and `systemctl --user enable --now kumodesu.service`. `HOME` is the home folder.

```ini
[Unit]
Description=Kumodesu skill router daemon (skv-rs serve)

[Service]
Type=simple
EnvironmentFile=HOME/.config/kumodesu/env
ExecStart=HOME/.local/share/kumodesu/bin/skv-rs serve
Restart=on-failure
RestartSec=2
Nice=10
MemoryHigh=300M
MemoryMax=500M
StandardOutput=append:HOME/.local/state/kumodesu/daemon.log
StandardError=append:HOME/.local/state/kumodesu/daemon.log

[Install]
WantedBy=default.target
```

The daemon listens on the socket `$XDG_RUNTIME_DIR/kumodesu.sock`. It uses 2 threads and low priority.

### 3.3 The settings file

The installer changes `~/.claude/settings.json` last. It makes a backup first. It makes four changes:

1. It adds one entry at the end of `hooks.SessionStart`.
2. It adds one entry at the end of `hooks.UserPromptSubmit`.
3. It adds one entry at the end of `hooks.PostToolUse`, for the tools `Skill` and `Read`. This entry writes the load log: one row each time the model loads a skill. `kumodesu usage` reads the log.
4. It adds the skills that go out of the native list to the key `skillOverrides` (13 skills in the test setup). With the list mode `names`, it also adds each core skill that it can change, with the value `name-only` (9 skills in the test setup). An entry that the user wrote stays as it is.

```json
{
  "hooks": {
    "SessionStart": [
      {"hooks": [{"type": "command", "command": "HOME/.local/share/kumodesu/bin/kumodesu-hook hook-session", "timeout": 5}]}
    ],
    "UserPromptSubmit": [
      {"hooks": [{"type": "command", "command": "HOME/.local/share/kumodesu/bin/kumodesu-hook hook-prompt", "timeout": 10}]}
    ],
    "PostToolUse": [
      {"matcher": "Skill|Read", "hooks": [{"type": "command", "command": "HOME/.local/share/kumodesu/bin/kumodesu-hook log-load", "timeout": 5}]}
    ]
  },
  "skillOverrides": {
    "apple-design": "user-invocable-only",
    "built-in-browser": "user-invocable-only",
    "chrome-browser": "user-invocable-only",
    "computer-use": "user-invocable-only",
    "docs": "user-invocable-only",
    "docx": "user-invocable-only",
    "google-workspace": "user-invocable-only",
    "import-memory": "user-invocable-only",
    "morning": "user-invocable-only",
    "pdf": "user-invocable-only",
    "pptx": "user-invocable-only",
    "skill-creator": "user-invocable-only",
    "xlsx": "user-invocable-only"
  }
}
```

The value `user-invocable-only` removes a skill from the list that the agent sees. The user can still type `/NAME`. The hook still finds the skill, and the agent loads it with the Read tool.

The value `name-only` keeps the name of a skill in that list and removes the description. The agent can load such a skill with the Skill tool. Claude Code cannot change a plugin skill with `skillOverrides`, thus a core skill from a plugin keeps its description.

All other keys stay the same. The old hook entries stay, in the same sequence. The test makes sure of this.

### 3.4 What does not change

- The skill folders, the plugins, the MCP servers and the permissions
- The other hooks
- Files out of the home folder
- The repository. After the install, the tool does not use the repository folder.

## 4. The sequence of the install

1. The installer makes sure that `jq`, the settings file, the model and `cargo` are available, and that Kumodesu is not installed.
2. It builds `skv-rs` (release) at low priority and copies the files.
3. It writes the configuration and builds the index from the skill folders in the home folder.
4. It writes the unit file and starts the service.
5. It sends one test prompt through the hook. The daemon must answer with the correct skill.
6. Only then, it makes the backup and changes the settings file. It writes the new file to a temporary file and then moves it into position.
7. It writes `manifest.json` with the SHA-256 values of the settings file before and after the change.

If a step fails, the installer removes each part that it made. The settings file does not change in that case. The test starts an install with a broken index build and makes sure of this.

## 5. The effect on sessions

- A new session gets one note at its start. The note says that a hook shows the skills for each prompt.
- For each prompt, the hook adds a short block with the skills that fit, or nothing. The hook adds 18 ms at p50.
- A setup with a hook that monitors `settings.json` reloads each open session one time. This occurs at the install and at the uninstall.
- If the hook fails for any reason, it gives exit code 0 and no text. The prompt continues.

## 6. Rollback

There are three levels. Use the first level that solves the problem.

1. Stop the hints. Do `~/.local/share/kumodesu/bin/kumodesu off`. The hook stays in the settings file, but it gives no text. `kumodesu on` starts the hints again. The 13 skills stay out of the native list at this level.
2. Remove Kumodesu. Do `~/.local/share/kumodesu/bin/kumodesu-uninstall`. If the settings file did not change after the install, the command puts the backup back, byte for byte, and compares the SHA-256 value. If the settings file changed after the install, the command removes only the Kumodesu entries and keeps the other changes. `--force-restore` puts the backup back in that case too. Then the command stops and removes the service, the data folder and the configuration. The logs and the backups stay in `~/.local/state/kumodesu`.
3. Restore by hand. If the uninstall command is not available, do these steps:

```sh
cp ~/.local/state/kumodesu/backup/settings.json.DATE ~/.claude/settings.json
systemctl --user disable --now kumodesu.service
rm ~/.config/systemd/user/kumodesu.service
systemctl --user daemon-reload
```

## 7. Test evidence

`scripts/test-install.sh WORK_DIR --arm ARM` does the full test. It copies the Claude Code setup into a new home folder and starts each command with that folder as `HOME` and with an empty environment. A stub replaces `systemctl --user`. The stub starts the daemon from the `EnvironmentFile` and the `ExecStart` line of the unit file. `systemd-analyze --user verify` examines the unit file. At the end, the test makes sure that the live setup did not change.

### 7.1 Results for each arm

The test computer had a load average of 7 to 20 during the tests, because a benchmark operated at the same time. The files are in `docs/evidence/`. The `commit` field of each file shows the commit of the code.

| Arm | Conditions | Hook time p50 | p95 | Maximum | Prompts with a hint | Daemon stopped | Daemon with no answer |
|---|---|---|---|---|---|---|---|
| R1 | 130 of 130 | 18 ms | 46 ms | 46 ms | 16 of 20 | 237 to 290 ms | 1,366 ms |
| R2 | 108 of 108 | 30 ms | 56 ms | 90 ms | 18 of 20 | No daemon | No daemon |
| R3 | 130 of 130 | 26 ms | 52 ms | 53 ms | 16 of 20 | 254 to 748 ms | 1,289 ms |
| R6 | 130 of 130 | 18 ms | 48 ms | 52 ms | 17 of 20 | 258 to 285 ms | 1,287 ms |
| R7, the default | 131 of 131 | 22 ms | 60 ms | 64 ms | 17 of 20 | 332 to 366 ms | 1,387 ms |
| R7L | 131 of 131 | 18 ms | 46 ms | 48 ms | 19 of 20 | 261 to 302 ms | 1,298 ms |
| R7S | 131 of 131 | 20 ms | 53 ms | 55 ms | 19 of 20 | 232 to 262 ms | 1,350 ms |

All rows are of 2026-11-23, and the setup had 185 skills. The first tests of 2026-11-22 had 46 conditions for an arm with a daemon. The work of `docs/13-eval-fixes.md` added the other conditions.

The 20 prompts are in `scripts/test-prompts.txt`. Eight prompts have 61 to 72 words, as dictated prompts have. Nine prompts are short and need a skill. Three prompts need no skill. Each prompt starts a new hook process, as Claude Code does.

### 7.2 The conditions

| Group | What the test makes sure of |
|---|---|
| One default arm | A dry run with no `--arm` value names the default arm. The README, this plan and `docs/13-eval-fixes.md` name the same arm. The output of `--policy` for the default arm is equal to the settings of that arm in the benchmark (`prototype/bench/build_rust_arms.py`). |
| Failed install | Exit code is not 0. The settings file, the data folder and the unit file are as before. |
| Install | The settings file is valid JSON with the three new hook entries. Each old hook entry stays in the same sequence. The other keys are equal. The backup is equal to the old file. The index has the skills of the setup. The daemon is alive. A second install is refused. |
| Entries of the user | An entry that the user wrote in `skillOverrides` stays. A skill that the user set to `off` is not in the index, and the hook does not name it. |
| Skills that only the user starts | The mode `hint` keeps a skill with `disable-model-invocation: true` in the index. The mode `skip` does not. |
| New skill and `kumodesu apply` | `kumodesu reindex` does not change the settings file. `kumodesu apply --dry-run` names the new skill and changes nothing. `kumodesu apply` writes only the entry for the new skill, after a backup. A second `apply` changes nothing. |
| Update | `--update` does not change the settings file or the configuration file. `--update --arm` changes only the hint policy lines and keeps the old file as `env.prev`. |
| List mode | With the list mode `names`, each core skill that Kumodesu can change has the value `name-only`. `--update --list MODE` changes only the list mode line of the configuration file. The settings file changes only with `kumodesu apply`, and only in the key `skillOverrides`. A change back to the first mode gives the same settings. |
| Load log | A load of a hinted skill gives one row in the log. `kumodesu usage` shows it as a load after a hint. A `Read` call for a different file is not a load. `kumodesu status` reports an install with no load log entry, and `kumodesu apply` adds the entry. |
| Hook time | Each of the 20 calls gives exit code 0 and valid output. The p95 value is less than 150 ms. The daemon answered each call. |
| Fail open | Exit code 0 with a stopped daemon, a daemon that does not answer, a hook input that does not end (the hook stops at its time limit), the off switch, no index file, no binary, and no configuration file. |
| Uninstall | The settings file is equal to the old file, byte for byte, with the same file mode. The data folder, the configuration, the unit file, the daemon and the socket are removed. The logs stay. A second uninstall changes nothing. |
| Uninstall after a user change | Only the Kumodesu entries are removed. The change of the user stays. |
| Live setup | The live settings file did not change. No unit file, no data folder and no socket exist in the live home folder. |

### 7.3 Long prompts

The first test with long prompts failed the time limit. The hook needed 90 to 310 ms for a prompt of 61 to 72 words (p95 262 ms). The cause was in `crates/skv-rs/src/embed.rs`. The search splits a long prompt into parts, and each part got the padding of the full prompt. The function now makes batches of texts with almost equal token counts. The same prompts need 33 to 49 ms, and the hints are the same.

### 7.4 Real sessions

`scripts/test-session.sh` starts one real Claude Code session with only the Kumodesu hook entries of an installed copy. The prompt needs the docx skill, and docx is not in the native list.

| Model | Hook named docx | Hook time | The model loaded the SKILL.md file of docx |
|---|---|---|---|
| Haiku | Yes | 35 ms | Yes, in 2 turns |
| Opus | Yes | 58 ms | Yes, in 2 turns |

One more session showed that `skillOverrides` operates as the plan uses it in Claude Code 2.1.329. A personal skill and a synced skill with the value `user-invocable-only` were not in the skill list of the session.

On 2026-11-23, the same test passed on an installed copy of arm R7 with Haiku (5 of 5 conditions). The hook named docx in 36 ms, the model loaded the skill, and the load log had the load after the hint.

## 8. Limits

1. Kumodesu does not make the answers of the agent better by itself. It makes the agent load the correct skills automatically, at a small cost in tokens and time. The tests measured the loaded skills, the tokens and the time. A later test measured the quality of the answers (`docs/13-eval-fixes.md`, section 5). On the same task, an answer with the correct skill had 57 more rubric points on Haiku and 61 more on Opus.
2. The native list becomes only 26 percent shorter (from 37,921 to 28,056 characters). `skillOverrides` has no effect on plugin skills, and the 58 plugin skills use 23,222 characters. The option `--plugins-off KEY,KEY` sets plugins to off, but that also removes the hooks, the commands and the MCP servers of those plugins. The plan does not use it.
3. The test did not use the real `systemctl --user`. The live install is the first time that systemd starts the service.
4. An older sample of 40 prompts showed that Opus loaded a hinted skill less frequently than Haiku (after 23 of 26 correct hints). A test on 110 prompts did not show this again (`docs/13-eval-fixes.md`, section 4). Opus loaded the gold skill after 60 of 61 sure hints, as Haiku did. A stronger hint text for Opus is not necessary.
5. The index does not update automatically. After you add or change a skill, do `~/.local/share/kumodesu/bin/kumodesu reindex`. The command does not change the settings file, thus a new skill stays in the native list. A new skill has no example prompts, and the search finds it only by its name, its description and its headings. The optimizer (section 10) can give a new skill better search text.
6. If the daemon is stopped, the hook does the search in its own process, in 224 to 249 ms. If the daemon is alive but does not answer, each prompt waits 1 second and then the hook does the search (1.3 s). A client that connects to the socket and sends nothing holds the daemon for 0.5 seconds at most, because the daemon has a time limit for each read and each write. The hook has a time limit of 3 seconds for the full call (`SKV_HOOK_DEADLINE_MS`). At the limit, the hook stops with exit code 0 and no hint, and the hook log gets a line with the event `deadline`.
7. The 20 test prompts are written for the test. They are not prompts from real sessions. The recall numbers come from the end-to-end test, not from this test.
8. The time of a release build from an empty `target` folder was not measured. With a built binary, the install needed 8 to 34 seconds.

## 9. After the install

1. Do `~/.local/share/kumodesu/bin/kumodesu status`. It shows the service, the index and the hook times of the last prompts.
2. From the repository folder, do `scripts/test-session.sh WORK_DIR`. It starts one short Haiku session through the installed hook and prints PASS or FAIL for each condition.
3. Use Claude Code for a day. Then do `kumodesu usage` and read `~/.local/state/kumodesu/hook.jsonl`. Each line shows the hinted skills and the hook time for one prompt.
4. If a session behaves incorrectly, do `kumodesu off` first.

## 10. Update and the optimizer

`scripts/install.sh --update` puts the program, the scripts and the data of the repository into an install that exists. It does not change the settings file or the configuration file. It keeps the program from before the update as `~/.local/share/kumodesu/bin/skv-rs.prev`. It starts the service again and sends the test prompt through the hook.

Two options change the arm of an install that exists:

1. `--update --arm ARM` writes the hint policy of the arm to the configuration file. It keeps the old file as `~/.config/kumodesu/env.prev`.
2. `--update --list MODE` writes the list mode to the configuration file and builds the list plan again. The settings file does not change. Then do `kumodesu apply --dry-run` to see the changes of `skillOverrides`, and `kumodesu apply` to write them after a backup.

For example, this command moves an install with arm R3 to the default arm:

```sh
scripts/install.sh --update --arm R7 --list names && ~/.local/share/kumodesu/bin/kumodesu apply
```

The description optimizer is a part of the program (`docs/12-description-optimizer.md`). It makes these changes below `$HOME`:

| Path | Content |
|---|---|
| `~/.local/share/kumodesu/overlay.json` | The search text that passed the comparison, one entry for each skill |
| `~/.local/share/kumodesu/data/optimize/` | The recipe for the model and the prompts that need no skill |
| `~/.local/state/kumodesu/optimize/` | The audit log, the test prompts, the state file, and one folder for each run |

The optimizer does not change a SKILL.md file or the settings file. `kumodesu optimize revert --all` removes each entry from the overlay and builds the index again.

The option `--optimize-timer` adds the files `kumodesu-optimize.service` and `kumodesu-optimize.timer` to `~/.config/systemd/user/`. The timer does `kumodesu optimize run` one time each week. Without this option there is no timer, and the optimizer operates only when you start it. The uninstall removes the two files.
