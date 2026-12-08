# Origin of Kumodesu

This document tells where the idea of Kumodesu came from. It also tells why the project has this name. The idea and the name are the work of Tony Wong.

## The problem that Tony saw

Tony uses Claude Code with many skills. A skill is a folder with a `SKILL.md` file that gives the agent instructions for one type of task. Tony wants a very large number of skills, so that the agent is an expert in each field.

Tony studied how skills operate in Claude Code at this time:

1. Claude Code loads skills only from `SKILL.md` folders.
2. At the start of each session, Claude Code puts the name and the description of each skill into the context of the agent.
3. The agent reads this list and decides which skill to load.
4. A plugin does not help. When a plugin is on, all of its skills are in the list.

Thus, each new skill costs tokens in every session, and the list cannot hold thousands of skills. Tony also saw that the agent often did not load the correct skill. He thought that a bad name or a bad description can be one cause.

## The idea from claude-mem

Tony uses the plugin claude-mem. claude-mem keeps the memory of the agent in a local SQLite database. It does not put all the memory into the context. Hooks and search tools find only the records that the current work needs, and the agent receives only those records.

Tony asked this question on 2026-11-22: can skills work in the same way as claude-mem? The skills go into a SQLite index, and a search gives the agent only the skills that the prompt needs.

## The first design of Tony

On 2026-11-21, Tony gave the first form of the idea:

1. Change the meaning of the prompt into a vector.
2. Find each skill in a "bubble" around that vector, for example each skill with a similarity of 50 percent or more.
3. Use a knowledge graph to add related skills.
4. Combine the best ideas of other systems into one system. If no system does this now, build it.

The research (`01-research-report.md`) found that the structure of this idea is correct. The literature supports a small core list, a routed middle level, and a searched vault. Two details changed. A fixed similarity value does not move between models, and a graph helps only when its edges contain facts that the vectors do not contain.

## Decisions of Tony

1. The skills stay in `SKILL.md` folders for now. The SQLite index is built from these folders.
2. A hook operates before each prompt and adds the matched skills (the method "idea one").
3. The hook must be fast. A heavy model in the hook is not acceptable.
4. The tests measure recall, precision, tokens and time. Each change is A/B tested.
5. The large test set comes from the public ECC repository (affaan-m/ECC), because it has many skills.
6. The Rust version uses SQLite.

## The name

The name comes from "Kumo Desu ga, Nani ka?" ("So I'm a Spider, So What?"). This story is a light novel, a web novel, and an anime. "Kumo" is the Japanese word for spider.

In the story, the spider gets multiple brains that operate in parallel. She also gets a sage structure that helps her know and analyze. Kumodesu does the same for an agent. It gives the agent many specialist skills, like many brains, and a structure that finds the correct one for each prompt.
