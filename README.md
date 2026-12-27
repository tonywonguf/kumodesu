# Kumodesu 🕷️

> So I'm a skill router, so what?

<p align="center">
  <img src="docs/assets/kumodesu-hero.png" alt="Four dithered spider webs side by side: four minds that work in parallel" width="600">
  <br>
  <em>Sage mode: activated. Many minds, one correct skill for each prompt.</em>
</p>

Kumodesu is a small spider that sits in front of Claude Code. Before each prompt, it looks through all of your skills and whispers the correct ones to the agent. The agent does not have to read a list of 162 skills. It gets two or three names that fit the prompt.

## The problem: too many skills, one lost agent

You install a few skills. Then a few more. Then a video tells you: "you have to use these five skills". Soon the agent carries a list of 100 skills in every session. That list costs about 20,000 tokens, and the agent still forgets to load the skill that fits.

We measured it in early tests with 162 skills. With the native skill list, Claude Haiku loaded only 37 percent of the necessary skills on 208 prompts, and 57 percent on 68 other prompts.

## The solution: one spider, many minds

The name comes from the anime "Kumo Desu ga, Nani ka?" ("So I'm a Spider, So What?"). In the story, a small spider gets many minds that think in parallel, and a sage that knows and analyzes. Kumodesu does the same work for an agent:

1. A hook runs before each prompt.
2. The hook searches a local SQLite index of your skills. The search uses keywords (BM25), vectors (MiniLM), example prompts for each skill, and a calibrated confidence for each match.
3. The agent gets only the skills that match: a "sure" tier and a short "possible" tier.

All of it runs on your computer. A warm daemon answers in 22 ms at p50 and 60 ms at p95. Nothing goes to an outside service.

## The numbers

In tests with Kumodesu (arm R7), Claude Haiku loaded 92 percent of the necessary skills on 979 prompts, and Claude Opus 98 percent on 110 prompts. A model wrote 500 of the 979 prompts. The 979-prompt test had no run without Kumodesu.

| | Native skill list | Kumodesu hook (arm R7) |
|---|---|---|
| Tokens for the skills in the first request | 20,689 | Approximately 400 |
| Time added to a prompt | 0 ms | 22 ms at p50 |

The numbers come from Claude Code sessions with 162 installed skills. `docs/13-eval-fixes.md` has the method, the limits and the numbers of the other arms.

We also tested Kumodesu against other skill routers, with their own code, on the same prompts. Kumodesu kept the highest recall (the share of needed skills that the hints cover). See `docs/10-head-to-head.md` and `docs/09-merge-ab.md`.

## What it does not do

Kumodesu does not make the answers of the agent better by itself. It makes the agent load the correct skills automatically, at a small cost in tokens and time. A good skill makes an answer better, but that effect comes from the skill. The spider only finds it.

We measured that effect on 27 tasks with a rubric (a list of facts that a correct answer must contain). On the same task, an answer with the correct skill had more points than an answer with no skill. The difference was 57 points of 100 on Haiku and 61 points on Opus. With the native skill list, Haiku loaded the correct skill for only half of the tasks. With the hook, it loaded the correct skill for each task, and the score was 17 to 28 points higher. Opus loaded the correct skill with the native list too. There, the hook gave the same score with approximately half of the input tokens. `docs/13-eval-fixes.md`, section 5, has the numbers.

## Install

You need Linux, Rust (cargo) and Claude Code. One command installs Kumodesu in the Claude Code setup of the current user. One command removes it. Read `docs/07-install-plan.md` first. It lists each change and the rollback.

```sh
scripts/install.sh
~/.local/share/kumodesu/bin/kumodesu-uninstall
```

The installer, this file, the install plan and the latest benchmark use the same hint policy: arm R7. An arm is one configuration of the benchmark. `docs/13-eval-fixes.md` has the tests that selected R7. If you prefer fewer incorrect skill loads, use `--arm R7L` or `--arm R7S`. In the tests with Haiku, R7L had 27 percent fewer incorrect loads and the same recall, but a lower answer quality in a small test. R7S had 45 percent fewer incorrect loads and 2 points less recall. The older policies stay available with `--arm R1`, `--arm R3` or `--arm R6`. For an install that exists, `scripts/install.sh --update --arm R7 --list names` changes only the program and the configuration of Kumodesu. Then `kumodesu apply` writes the list entries to the settings file of Claude Code.

With arm R7, your core skills stay in the skill list of Claude Code with only their names. A list of 11 names costs approximately 90 tokens, and an instruction such as "always load skill X first" continues to operate.

`kumodesu status` shows the daemon, the index, and the skills that Claude Code cannot hide from its own skill list. `kumodesu usage` shows which skills the spider hinted and which skills the agent loaded. `kumodesu apply` writes the list changes for skills that you added after the install. It makes a backup of the settings file first, and `kumodesu apply --dry-run` only shows the changes.

Kumodesu is free for noncommercial use only. Read the License section before you install it at work.

## Better search text for new skills

A new skill has only the description that its author wrote. Some descriptions do not use the words that a user types, and the search does not find those skills. The optimizer lets a small model write new search text for such a skill. Then it compares the hints of the hook before and after the change, on test prompts for all skills. It keeps the new text only if the skill gets clearly more correct hints and no other skill gets worse. If a kept text does not pass a later comparison, the optimizer removes it.

The new text is only in the index of Kumodesu. The SKILL.md files do not change, and the agent reads the original description. An audit log records each rewrite, each measurement, each decision and each reversal.

```sh
kumodesu optimize            # process the skills that are new
kumodesu optimize log        # the decisions, with the reason for each one
kumodesu optimize show ID    # the old text, the new text and the numbers for one skill
kumodesu optimize revert ID  # remove the new text of one skill
kumodesu optimize timer on   # do "kumodesu optimize" one time each week (off by default)
```

The gain from a new description is small when a skill has example prompts. The test results are in the report.

`docs/12-description-optimizer.md` describes the rules and the test results.

## Found a bug? Tell the spider

If something does not work, or the spider hints the wrong skill, please [open an issue](https://github.com/tonywonguf/kumodesu/issues). Any format is fine. A short note with the error text is enough.

Your agent can do it for you. Kumodesu has an `AGENTS.md` file that asks AI agents to report the problems that they find, after they ask you. Remove private data, such as prompts and paths, before you post.

## What is inside

| Folder | Content |
|---|---|
| `crates/skv-rs/` | The Rust tool: SQLite index, search, hook commands, daemon |
| `scripts/` | Installer, uninstaller, control command, install tests |
| `prototype/` | The Python prototype, the benchmark scripts and the synthetic prompts |
| `docs/` | Origin, research, design, test results and the head-to-head test |

The public repository has no real prompts of the author and no copy of his skill texts. Thus, some numbers in `docs/` come from data that is not in this repository. The scripts in `prototype/bench/` can build the same tests from your own skills.

## Thanks

Other people built skill routers before Kumodesu, and their ideas made it better. `CREDITS.md` names each project, the idea that we tested, and the measured effect. Please give them a star too.

Made by Tony Wong ([tonywonguf](https://github.com/tonywonguf)), with Claude Code as the main coding agent.

## License

Kumodesu is licensed under the PolyForm Noncommercial License 1.0.0. See `LICENSE.md` and `NOTICE`. This license is not an open source license, because it does not permit commercial use.

| Use | Permitted |
|---|---|
| Personal use, study, research and hobby projects | Yes |
| Use by a charity, a school, a public research organization or a government organization | Yes |
| Changes and copies that you share for a noncommercial purpose, with the `Required Notice` line of `NOTICE` | Yes |
| Use for the business of a company, or as a part of a product or service that you sell | No. Ask the author for a separate license. |

This table is a summary. The text of `LICENSE.md` is the rule.

The image at the top is from the anime "Kumo Desu ga, Nani ka?" (So I'm a Spider, So What?). It belongs to its rights holders and is used here as a fan reference. Kumodesu is not connected to the anime or its creators.
