# Research report: how to find the right skill in a very large skill library

Task: Taskhive 228f118a. Date: 2026-11-21. Phase 1 of 4.

This report gives the facts for the design. It contains four parts:

1. The setup of Tony at this time, with measured numbers.
2. A literature review of the papers on tool retrieval and skill retrieval that changed the design.
3. A review of nine existing systems. Each review includes a security note.
4. The lessons that the design uses.

The full notes are in the `notes/` folder: `papers.md` (60 sources), `mcp-skillset.md` and `other-systems.md`. A subagent read each source. The main session did spot tests on the source code of mcp-skillset and on four papers. All spot tests agreed with the notes.

No outside code was cloned, installed or operated. All repository text was read through `gh api` and was used only as data.

## Short answer

- No existing system does all that Tony wants. The parts exist, but in different systems, and no system has a test of retrieval accuracy on real prompts.
- The idea of Tony is correct in its structure. The literature supports a small core list, a routed middle level, and a searched vault.
- Two details of the idea must change. A fixed cosine value such as 0.5 does not move between models. A knowledge graph helps only when its edges contain facts that the vectors do not contain.
- The largest risk is not retrieval. The largest risk is that the model does not load a skill that it can see. Public tests show activation rates from 20 to 100 percent for the same skills with different wording.
- Claude Code already gives the controls that the design needs: `skillOverrides`, the list budget, and the `UserPromptSubmit` hook. Tests on this computer confirmed each control.

## Part 1. The setup at this time

### Measured numbers

| Item | Value | Source |
|---|---|---|
| Skills in the live list | 98 | `skill_listing` record in the session transcript |
| Size of the live list | 45,623 characters, about 11,400 tokens | Same record. Text in `notes/live-skill-listing.txt` |
| Share of a 1M token context | 1.16 percent | `skill-budget` state file |
| Mean size of one list entry | 466 characters, about 116 tokens | Computed |
| Different skills on disk | 168 | `notes/inventory.json` |
| Skills in `~/.agents/skills` that are not in the list | 83 | Same file |

The list cost by group:

| Group | Skills | Characters |
|---|---|---|
| huggingface-skills (plugin) | 25 | 14,076 |
| Personal and built-in skills | 25 | 12,786 |
| anthropic-skills (synced from the Claude account) | 13 | 9,502 |
| claude-mem (plugin) | 30 | 8,573 |
| Three small plugins | 5 | 687 |

At 116 tokens for each skill, 1,000 skills use 116,000 tokens and 5,000 skills use 580,000 tokens. Claude Code prevents this with a budget. When the list is larger than the budget, Claude Code removes descriptions, and it starts with the skills that are used least. The names stay. A skill without a description loses the words that make the model select it. Thus the list method fails without a message when the library grows.

### Controls in Claude Code 2.1.329

A definition first: a hook is a command that Claude Code starts at a fixed event. The `UserPromptSubmit` hook starts when the user sends a prompt.

These facts come from the official documentation (code.claude.com/docs). The column "Test" shows the result of a test in an isolated scratch project on this computer.

| Control | What the documentation says | Test |
|---|---|---|
| `skillOverrides` with `"off"` | The skill is hidden from the model and from the menu | Confirmed. The skill left the list. |
| `skillOverrides` with `"name-only"` | The list shows the name without the description | Confirmed. |
| `skillOverrides` for a plugin skill | Not applicable to plugin skills | Confirmed. The plugin skill kept its full description. |
| `SLASH_COMMAND_TOOL_CHAR_BUDGET` (small value) | Descriptions are removed to fit the budget | Confirmed. With a budget of 200, all project skills became name-only. Built-in skills kept their descriptions. |
| Permission rule `Skill(name)` in `deny` | Blocks the use of the skill | The skill stayed in the list. A deny rule does not decrease the list. |
| `UserPromptSubmit` hook, `additionalContext` | The text enters the context. Limit: 10,000 characters. Timeout: 30 seconds. | Confirmed in headless mode (`claude -p`). The model used the text. |
| `--setting-sources project` | Only the project configuration loads | Confirmed. No user plugin, hook or MCP server loaded. Login worked. |
| `--bare` | Needs an API key. A subscription login does not work. | Not used. |
| Tool search for MCP tools | MCP tools are deferred by default | No equal function exists for skills. |

Three feature requests asked Anthropic for a skill tree or for hidden skills (issues 13032, 11045 and 41068). All three are closed as "not planned". No Anthropic employee answered. Thus a native solution is not near.

### Resources on this computer

- CPU: Ryzen 5 3600, 12 threads. RAM: 15 GB, about 3 GB free. No NVIDIA GPU.
- The embedding model all-MiniLM-L6-v2 is already on disk in ONNX format (`~/.cache/chroma/onnx_models`). An embedding model changes text into a vector of numbers. Texts with a near meaning get near vectors.
- A Python environment with numpy, onnxruntime and tokenizers is already on disk (the environment of the `skill-scanner` tool).
- Measured: the model loads in 0.15 seconds. One prompt embedding takes 3 milliseconds. Thus a hook can do a vector search for each prompt without a server process.

## Part 2. Literature review

The tables give the 29 sources that changed the design. `notes/papers.md` holds about 60 sources. "nDCG" is a score for the quality of a ranked list. "Recall at k" is the share of the correct items that are in the first k results.

### 2.1 Too many items in the context decrease accuracy

| Source | Main result |
|---|---|
| Anthropic, "Introducing advanced tool use" (2025). https://www.anthropic.com/engineering/advanced-tool-use | Tool definitions decreased from about 77,000 to about 8,700 tokens with the Tool Search Tool. Accuracy on MCP tests increased from 49 to 74 percent (Opus 4) and from 79.5 to 88.1 percent (Opus 4.5). Advice: keep 3 to 5 tools loaded and defer the others. |
| RAG-MCP, Gan et al. (2025). https://arxiv.org/abs/2505.03275 | Retrieval before selection decreased prompt tokens by more than 50 percent. Tool selection accuracy increased from 13.62 to 43.13 percent. |
| MCP-Zero, Fei et al. (2025). https://arxiv.org/abs/2506.01056 | The model requests tools when it needs them. Routing has two steps: server, then tool. Accuracy stays high with 2,797 tools. Token use decreased by 98 percent on APIBank. |
| LiveMCPBench, Mo et al. (2025). https://arxiv.org/abs/2508.01780 | 527 tools, 95 tasks. Retrieval errors cause almost half of all failures. |
| "How Many Tools Should an LLM Agent See?", Repantis et al. (2026). https://arxiv.org/abs/2605.24660 | An adaptive list of 7 tools gave 90.3 percent coverage. A list of 50 tools gave 90.8 percent. With Claude Sonnet 4.6, adaptive lists gave 93.1 percent selection accuracy and a fixed list of 5 gave 87.1 percent. But on a registry of 3,251 tools, a fixed list of 5 had more total coverage (64.7 against 61.9 percent). |
| SkillsBench, Li et al. (2026). https://arxiv.org/abs/2602.12670 | The mean pass rate increased from 33.9 percent without skills to 50.5 percent with selected skills. Small skills gave better results than large bundles. |

### 2.2 Which retrieval method

A definition: BM25 is a classic keyword search method. It gives a high score to rare words that the query and the document share. Dense retrieval is search with embedding vectors.

| Source | Main result |
|---|---|
| ToolRet, Shi et al. (ACL 2025). https://arxiv.org/abs/2503.01763 | 43,000 tools, 7,600 tasks. The best large model got 33.83 nDCG at 10. all-MiniLM-L6-v2 was last with 16.30. BM25 got 22.32 and was better than two dense models. A general rerank model decreased the score of the best model from 33.83 to 28.92. |
| ToolLLM, Qin et al. (2023). https://arxiv.org/abs/2307.16789 | 16,464 APIs. A retriever trained on the domain got 84.9 nDCG at 5. A general embedding model got 45.4. BM25 on raw API text got 17.0. |
| SkillRet, Kang et al. (2026). https://arxiv.org/abs/2605.05726 | 16,129 public skills and 4,392 test queries. General retrievers give poor results. Training on skill data adds 12.9 to 16.2 points of nDCG at 10. |
| SkillSeek, Yang et al. (AACL-IJCNLP 2026). https://arxiv.org/abs/2609.38822 | 230,000 skills. BM25 alone gave a pass rate equal to or better than an LLM search loop in three of four configurations. The cost for each trial decreased from 51.30 to 27.54 USD. |
| "Comparative Approaches to Agent Retrieval over Large Skill Libraries", Kolluru et al. (2026). https://arxiv.org/abs/2608.06196 | 690 skills, 117 realistic queries. A hybrid of keywords and vectors found the correct skill in the first five results in 73.5 percent of cases. Queries that the skill author writes make this number too high by up to 44 points. |
| Anthropic, "Contextual Retrieval" (2024). https://www.anthropic.com/news/contextual-retrieval | Failure rate of retrieval: 5.7 percent at the start. With a context line before each text: 3.7. With BM25 added: 2.9. With a rerank step added: 1.9. |
| Reciprocal rank fusion, Cormack et al. (SIGIR 2009) | The method adds 1/(k + rank) for each result list. It needs no calibration between the two score types. Only the citation was confirmed, not the numbers. |
| MCP Gateway, Li et al. (2026). https://arxiv.org/abs/2607.15593 | A hybrid engine gets about 98 percent recall in the first 15 results with more than 3,000 tools. |

### 2.3 Better text for each tool or skill

| Source | Main result |
|---|---|
| Tool2Vec, Moon et al. (2024). https://arxiv.org/abs/2409.02141 | The embedding of a tool comes from example queries, not from its description. Recall increased by up to 27.28 points on ToolBench. |
| Toolshed, Lumer et al. (2024). https://arxiv.org/abs/2410.14594 | Tool documents with added text and a query rewrite step increased recall at 5 by 46 to 56 percent. |
| Re-Invoke, Chen et al. (EMNLP Findings 2024). https://arxiv.org/abs/2408.01875 | An LLM writes possible queries for each tool offline. No training. nDCG at 5 increased by 20 percent for one-tool queries and by 39 percent for multi-tool queries. |
| ScaleMCP, Lumer et al. (2025). https://arxiv.org/abs/2505.06416 | 5,000 MCP servers. The name and the synthetic questions of a tool get more weight than its body. |
| HyDE, Gao et al. (2022). https://arxiv.org/abs/2212.10496 | An LLM writes a hypothetical document for the query. This closes the gap between query words and document words. It costs one LLM call for each query. |

### 2.4 Graphs

A definition: a knowledge graph is a set of items (nodes) and typed links between them (edges).

| Source | Main result |
|---|---|
| Graph RAG-Tool Fusion, Lumer et al. (2025). https://arxiv.org/abs/2502.07223 | Vector search, then a walk along dependency edges. On a tool set with 6.3 dependencies for each tool, the score increased by 71.7 points. The tool set is synthetic. |
| Graph-of-Skills, Liu et al. (2026). https://arxiv.org/abs/2604.05333 | Hybrid seeds, then Personalized PageRank in the direction of the prerequisites, with a token budget. On SkillsBench the reward increased by 7.0 points against "load all skills", and tokens decreased by 56.7 percent. A walk in the wrong direction lost 9.1 points. |
| COLT, Qu et al. (CIKM 2024). https://arxiv.org/abs/2405.16089 | A graph of queries, scenes and tools gives "used together" signals. A model with 11 million parameters with these signals was better than a model that is 30 times larger. |
| Kolluru et al. (2026), same paper as in 2.2 | Graph neighbours in place of ranked results lost 11.2 points. 98.6 percent of the typed edges linked skills that the ranker already found together. 73 percent of the missed queries were not in reach of the graph. |
| "An Empirical Study of Agent Skills' Downstream Utility", Cheng et al. (2026). https://arxiv.org/abs/2610.08875 | The same skill helped in some configurations and caused damage in others on 36.78 percent of tasks. An order by dependency was better than a plain order. |

### 2.5 Threshold or fixed count

| Source | Main result |
|---|---|
| Adaptive-k, Taguchi et al. (EMNLP 2025). https://arxiv.org/abs/2506.08479 | The count comes from the shape of the sorted scores. Results equal or better than a fixed count, with up to 10 times fewer tokens. |
| Tail-Aware Adaptive-k, Song et al. (2026). https://arxiv.org/abs/2606.11907 | The cut is at the "knee" of the score curve. Results within 2 to 3 percent of the ideal, stable between embedding models. |
| Cluster-based Adaptive Retrieval, Xu et al. (2025). https://arxiv.org/abs/2511.14769 | The cut is where the score makes a jump. Tokens decreased by 60 percent against a fixed count. |
| Steck et al. (WWW 2024). https://arxiv.org/abs/2403.05440 | Cosine similarity can give arbitrary values in some models. The advice is caution with absolute values. |
| ToolRerank, Zheng et al. (2024). https://arxiv.org/abs/2403.06551 | The cut point changes with the query: short for one-tool queries, longer for multi-tool queries. |

### 2.6 Small embedding models for a CPU

The score is the MTEB retrieval score (nDCG at 10 on 15 English tasks) from the model cards.

| Model | Parameters | Dimensions | Retrieval score |
|---|---|---|---|
| all-MiniLM-L6-v2 | 22.7 million | 384 | 41.95 |
| snowflake-arctic-embed-xs | 22.6 million | 384 | 50.15 |
| gte-small | 33.4 million | 384 | 49.46 |
| bge-small-en-v1.5 | 33.4 million | 384 | 51.68 |
| snowflake-arctic-embed-s | 33 million | 384 | 51.98 |
| potion-base-8M (static model) | 7.6 million | not given | 31.11 |
| EmbeddingGemma 300M | 300 million | 768 | no retrieval number on the card |

all-MiniLM-L6-v2 is the default of most skill search projects. It has the lowest score of the usual small models, and it was last in ToolRet. snowflake-arctic-embed-xs has the same size and 8 more points. A static model is about 70 times faster but loses much quality.

## Part 3. Existing systems

### Summary table

| System | How it finds skills | How it delivers skills | Evidence of accuracy | Risk |
|---|---|---|---|---|
| bobmatnyc/mcp-skillset | Vectors (MiniLM) plus a tag graph, weights 0.7 and 0.3 | MCP tools `find` and `skill`. Optional prompt hook. | None | Medium |
| Carlelst/skill-router | Keyword overlap with rarity weights. No vectors. | MCP tools `skill_search` and `skill_load`. Vault folder. | A test script exists. No published result. | Low |
| Hook plus ChromaDB (Substack article) | Vectors in ChromaDB | Hooks on the prompt and on file reads | None. No code published. | Not possible to rate |
| K-Dense-AI/claude-skills-mcp | Vectors (MiniLM), first 3 results | MCP tools | None | Medium. Not maintained. |
| diet103 infrastructure showcase | Keyword and regex rules in a file that a person edits | Prompt hook with a "MANDATORY" block. A second hook blocks edits. | None | Low |
| Vercel `skills` CLI with find-skills | Search API of skills.sh | A skill tells the model to do `npx skills add` | None | High |
| Router skills (Clerk, Expo) | The model reads a map in one skill | Skill tool, then a second skill | None | Low |
| Anthropic Tool Search Tool | BM25 or regex on tool names and descriptions | Deferred tool definitions | Vendor numbers (see 2.1) | Low |
| Claude Code skill list (the method at this time) | The model reads all names and descriptions | Skill tool | See "activation" | Low |

### 3.1 bobmatnyc/mcp-skillset (deep review)

Reviewed commit: f99a26ce (2026-03-11, version 0.8.6). 19 stars, one maintainer, MIT license. The last commit is 8 months old.

How the vector search works:

- Each skill becomes one text: name, description, the first 500 characters of the body, and the tags.
- The model all-MiniLM-L6-v2 changes the text into one vector with 384 dimensions. The store is ChromaDB.
- The code does not set the distance type, thus ChromaDB uses squared L2 distance. The code then computes `1 / (1 + distance)` and names the result "similarity". This number is not a cosine value. A cosine of 0.8 becomes about 0.71.
- The search has no threshold, no keyword part and no rerank step.

How the knowledge graph works:

- The graph library is NetworkX. The nodes are skills.
- Edges come from three sources: the same category, one or more shared tags, and an optional `dependencies` field.
- All skills of one category link to each other. Thus a large category becomes one dense group that gives no information.
- The search takes only the first vector result as the start point. It walks two steps. A neighbour gets the score 1.0 or 0.5.
- The final score is 0.7 times the vector score plus 0.3 times the graph score. The code comments say that tests gave these weights. The repository contains no accuracy test and no labeled queries.
- The code adds each edge in one direction only, and the search reads only edges that go out. A skill that was indexed early finds almost no neighbours. This is a defect.
- The mode `by="graph"` calls the same hybrid function. A search that uses only the graph does not exist.

What it stores: git clones of 19 public skill repositories in `~/.mcp-skillset/repos`, the ChromaDB files, the graph as a pickle file, and a SQLite file.

What goes to the network:

- Git clone and git fetch to github.com for each repository. The fetch occurs again at each server start when the copy is older than 24 hours.
- One model download from huggingface.co.
- Optional calls to api.github.com.
- Calls to openrouter.ai, for the `ask` command only.

Security note. Risk: medium.

- The server downloads skill text from 19 outside repositories and updates it automatically. This text goes into the context of the agent when the agent reads a skill. A changed repository can send instructions to the agent. The only protection is a list of about 20 regex patterns, which different wording defeats.
- The graph file is a pickle file. A pickle file can start code when a program loads it.
- An install command can add a hook to `~/.claude/settings.json`.
- The skill path is not examined for `..`. An agent can read a file with the name SKILL.md outside the skill folder.
- It has 20 direct dependencies, which include PyTorch. The estimate for RAM is 600 MB to 1.2 GB.
- Good points: `yaml.safe_load`, no shell commands with `shell=True`, no telemetry found, and write actions are refused through MCP.

Ideas to copy: a search returns only short metadata, and a second call loads the body. One vector for each skill. Size limits for descriptions. A trust level for each source.

Errors to prevent: graph edges from tags and categories only. One start point for the graph walk. A false similarity scale. Weights without a test. A heavy software stack for some hundred short texts. Automatic downloads of outside skills.

### 3.2 Carlelst/skill-router

Reviewed commit: 784a8b45 (2026-11-17). 0 stars, one author, MIT license. The repository is four days old.

- Search: keyword overlap. A rare word gets more weight. A match in the name adds points. No vectors, no threshold. The index of 185 skills takes about 25 milliseconds.
- Delivery: an MCP server with `skill_search` (returns pointers), `skill_load` (returns the full skill) and `skill_reindex`. A short instruction text tells the model about the two steps.
- Vault: a folder `~/.claude/skill-vault`. Skills there are not in the native list.
- Network: none found.

Security note. Risk: low. No network calls and one dependency. The indexer goes through symbolic links out of the skill folders. The usage log stores the queries, which can contain private text.

Ideas to copy: the vault folder. Pointers first, body second. A list of the nearest names when a name is not found. A usage log that shows if the model completed the two steps.

Weak points: no hook, thus nothing makes the model search. Keyword search does not find a prompt that uses other words.

### 3.3 Hook plus ChromaDB (Substack article)

Source: responseawareness.substack.com/p/scaling-claude-code-skills-without. No code is public.

- Search: Sentence Transformers vectors in ChromaDB. The article does not give the model name.
- Delivery: a hook on each prompt and a hook on each file read. A notice shows a maximum of 3 skills.
- Thresholds: 30 percent for a prompt, 25 percent for a file read. A skill shows again in a session only when the score is 20 percent higher.
- The article says that its numbers are examples. It gives no accuracy and no latency.

Security note. A rating is not possible without code. The described design operates local Python on each prompt and each file read, and it needs PyTorch.

Ideas to copy: a second trigger on file reads, because a file shows the true subject. A list of the skills that were shown in the session. A log of prompts that found nothing ("skill gaps").

### 3.4 K-Dense-AI/claude-skills-mcp

412 stars, Apache-2.0. The README says that the project is not maintained. Search: MiniLM vectors, cosine, first 3 results, no threshold. Delivery: three MCP tools. The backend is about 250 MB and takes 60 to 120 seconds for the first start.

Security note. Risk: medium. It downloads outside skill repositories each hour and makes them loadable. No maintainer corrects defects.

### 3.5 diet103/claude-code-infrastructure-showcase

10,056 stars, MIT. A file `skill-rules.json` holds keywords and regex patterns for each skill. A prompt hook prints a block that starts with "MANDATORY SKILL ACTIVATION REQUIRED". A second hook blocks file edits until the model used the skill.

Security note. Risk: low in the default mode. No network calls. In the optional AI mode, the prompt text goes to an outside LLM provider.

Ideas to copy: levels of force (suggest or block). A tracker that knows which skills the model loaded.

Weak points: a person must edit the rules file. This does not scale. Keywords do not find other wording.

### 3.6 Vercel `skills` CLI with find-skills

40,324 stars, MIT. A normal skill tells the model to search skills.sh and to do `npx skills add`.

Security note. Risk: high when the model can use it freely. It is a path from a prompt to the install of outside skills. The count of installs is not a safety test. This conflicts with the install audit rule of Tony.

### 3.7 Router skills (Clerk, Expo)

A router skill has a description for a full domain. Its body is a map: "for task X, use skill Y". The model loads the router, then loads the child.

The review found an important limit. In the two repositories, the children are normal skills in the same folder. They stay in the native list with their descriptions. Thus the router does not decrease the list. To hide the children, they must be outside the skill folders, and the router must give the file path. This gives one level only.

Security note. Risk: low. No code and no network.

### 3.8 Anthropic Tool Search Tool

This is the official solution for tools, not for skills. The search methods are BM25 and regex on the name, the description and the argument names. Advice from the documentation: keep 3 to 5 tools loaded, and put a short list of the available groups in the system prompt. The limit is 10,000 deferred tools.

Security note. Risk: low. No local code.

### 3.9 The activation problem

All numbers here are measurements from the community, not from Anthropic. Some come from summaries, because the original pages blocked the fetch.

| Condition | Activation rate | Source |
|---|---|---|
| No hook, usual descriptions | about 20 to 50 percent | Scott Spence, OpenCode issue 38 |
| Simple reminder hook | 20 percent | Scott Spence (50 trials) |
| Hook that forces a yes or no for each skill | 84 percent | Scott Spence (50 trials) |
| No hook, descriptions that are direct commands | 100 percent | Seleznov (650 trials, 3 skills) |
| A hook that only gives scores | 37 percent | Seleznov |

The forced method lists each skill in each prompt. Its cost grows with the library, thus it does not scale. No public measurement exists for a retrieval hook that gives only the best few skills with a direct command. The tests in phase 3 give this measurement.

## Part 4. Lessons for the design

1. Keep a small core list. The core holds the skills that are used most, and one search skill. Evidence: 2.1.
2. Use a hybrid of BM25 and vectors, joined with reciprocal rank fusion. BM25 is strong on tool text, and it costs nothing. Evidence: 2.2.
3. Do not use only all-MiniLM-L6-v2. Compare it with a better small model. Evidence: 2.2 and 2.6.
4. Add text to each skill offline: example prompts and key terms. This is the largest gain that needs no training. Evidence: 2.3.
5. Do not use a fixed cosine value from an example. Calibrate the threshold on labeled prompts for each model, and cut at a score jump. Keep a minimum and a maximum count. Evidence: 2.5.
6. Make the graph from facts that the vectors do not have. Two such facts are the links that a skill names in its text, and the skills that were used together in real sessions. Do not make edges from tags or from vector neighbours. Walk in the direction of the prerequisites. Evidence: 2.4 and 3.1.
7. Deliver pointers first and the body second. A pointer is a name, one line and a path. Evidence: 3.1, 3.2 and 3.8.
8. Use a hook for the delivery, because a search tool alone depends on the model. Give a direct command in the hook text, because wording changes activation from 20 to 100 percent. Evidence: 3.9.
9. Add a second way to search during a task, because the first prompt does not show all needs. Evidence: 2.1 (MCP-Zero) and 3.3.
10. Make the test set from realistic prompts. Prompts that copy the words of a skill make the results too good by up to 44 points. Evidence: 2.2.
11. Do not download outside skills automatically. Each new skill goes through `skill-audit` and the OK of Tony. Evidence: the security notes in part 3.
12. Use a light software stack. The corpus is some thousand short texts. PyTorch and a database server are not necessary. Evidence: 3.1 and the measurements in part 1.

## Limits of this research

- Many paper results come from the abstract only. `notes/papers.md` marks each of these.
- The community numbers for activation are small tests. Two of them come from summaries.
- The paper-search tool gave no results. The subagent found the papers through web search.
- No outside code was operated. Thus all statements about the behavior of the systems come from the source text.
