# Prior art for Kumodesu

Date: 2026-11-22. Taskhive task 59b0543e. The data about stars and dates comes from the GitHub API on 2026-11-22 (UTC 2026-11-23).

## 1. Verdict

Already made. The core method of Kumodesu exists in other public projects. These projects use a `UserPromptSubmit` hook, a local index of the installed skills, and a hint to the model about which skills to load. At least four public projects for Claude Code do this (section 3). The closest project is [SahilBachu/skill-issue](https://github.com/SahilBachu/skill-issue). It uses a hook, BM25 and embeddings with rank fusion, and a small fine-tuned gate model. It also has an end-to-end test in Claude Code with a significance test.

Some parts of Kumodesu are partly new, but they are engineering details, not a new idea:

1. A compiled Rust tool with one SQLite file and a warm daemon. The hook adds 19 ms at p50 and 113 ms at p95 (`docs/06-e2e-ab.md` on branch `claude/rust-sqlite-index`). skill-issue reports 282 ms at p50 on a GPU laptop. hussi9/skill-router reports 80 ms for its lexical stage.
2. Vectors of example prompts for each skill, together with the vectors of the skill text. Research already has this method for tools ([Tool2Vec](https://arxiv.org/abs/2409.02141), [Re-Invoke](https://arxiv.org/abs/2408.01875)) and for skills ([Skill2Query](https://arxiv.org/pdf/2608.16071)). We found no public Claude Code hook that uses it.
3. A test on real prompts of one user, with a holdout set and a set of prompts with dictation errors.

Kumodesu does not make the answers of the model better by itself. It loads the correct skills more often, at a small cost in tokens and time.

The problem is real and many users have it (section 5). Anthropic closed three requests for a native skill search as "not planned" ([#19445](https://github.com/anthropics/claude-code/issues/19445), [#29711](https://github.com/anthropics/claude-code/issues/29711), [#42650](https://github.com/anthropics/claude-code/issues/42650)). Thus third-party routers fill the gap at this time.

## 2. The five closest projects

| Project | Stars | Last push | Method | Cost for each prompt | Measured results | Differences from Kumodesu |
|---|---|---|---|---|---|---|
| [SahilBachu/skill-issue](https://github.com/SahilBachu/skill-issue) | 7 | 2026-09-26 | `UserPromptSubmit` hook. BM25 on name, description and body, plus `bge-small-en-v1.5` embeddings, fused with reciprocal rank fusion (top 40). A fine-tuned gate model (150M gte reranker) scores each candidate. | Median 0.6 s more for each prompt. Hook 282 ms at p50 with a GPU. No change in token cost. | 1,000 skills: exact match 77 to 93 percent, 16 fixed, 0 broken, McNemar p = 3e-5. 100 skills: 93 to 96 percent. | Python. Fine-tuned gate model in place of calibrated thresholds. Uses the skill body. No example prompts. Slower. Better statistics than Kumodesu. |
| [hussi9/skill-router](https://github.com/hussi9/skill-router) | 38 | 2026-11-04 | Hook-driven router. An enriched index (`skill_index.json`: name, use_when, keywords, project aliases) ranks skills. A small model (Haiku or Gemini Flash-Lite) breaks ties when the margin is less than 35 percent. Injects a "route card". Also an MCP server. | 80 ms lexical stage. About 1 s for the model stage, only on unsure prompts. | 109 curated prompts: path accuracy 99.1 percent, skill accuracy 100 percent when the path is correct. The author says that this set is curated and is not a field rate. | Keyword index, no vectors. Also routes the model and the subagents. No holdout test. |
| [lotusroot-kim/superskillret](https://github.com/lotusroot-kim/superskillret) | 14 | 2026-05-12 | Claude Code plugin. `UserPromptSubmit` hook talks to a local daemon on a Unix socket. ONNX INT8 encoder (SkillRet-Embedding-0.6B) and cosine search over 16,783 public skills. Injects the top K SKILL.md bodies as `additionalContext`. | About 0.1 s to encode on CPU. 5,000 to 7,000 extra tokens for each prompt at the default (top 3). | No retrieval result in the README. Only a token calibration table. | Searches a public pool, not the installed skills. Injects full bodies (many tokens), not short hints. Vectors only, no BM25. |
| [sowhan/skill-search](https://github.com/sowhan/skill-search) | 8 | 2026-06-18 | Sets all skills to `name-only` in the skill list. An MCP server (`search_skills`, `get_skill`) does vector search over the full descriptions. | 887 tokens for each turn against 7,267 for the full list (author count). | recall@1 0.67, recall@3 0.79 with `bge-small`. | The model must call an MCP tool. No hook pushes hints. Smaller recall. |
| [willingning-coder/eagle-eye](https://github.com/willingning-coder/eagle-eye) | 47 | 2026-06-01 | Plugin for Hermes Agent (`pre_llm_call` hook). Five layers: hard triggers, SQLite FTS5 BM25, fuzzy match, dense embeddings, rank fusion. | About 20 ms cached, 11 s on the first call, 403 MB memory. | "L1 real-world accuracy about 90 percent", "functional test accuracy 100 percent". No test set given. | Not for Claude Code. Same parts as Kumodesu (SQLite, BM25, vectors, fusion). Weak test data. |

## 3. Other projects that route skills for each prompt

### 3.1 Hooks or plugins for Claude Code

| Project | Stars | Last push | Method | Results |
|---|---|---|---|---|
| [pandalabs-dev/skill-router](https://github.com/pandalabs-dev/skill-router) | 1 | 2026-10-20 | Plugin. Scores the name, description and trigger phrases of each skill, and the project files. Standard library of Python only. | A hint shows on about 22 percent of prompts. At most 5 names, 400 characters. No accuracy data. |
| [Ilkegnn/skill-router](https://github.com/Ilkegnn/skill-router) | 1 | 2026-10-31 | Hook. Mode `haiku`: Claude Haiku selects the skills for each prompt. Mode `inline`: the main model gets an instruction to select. | None |
| [medjbilou/claude-skill-router](https://github.com/medjbilou/claude-skill-router) | 0 | 2026-10-19 | Plugin with a `/route` command. The user starts it. | Cites a hook whose suggestion was used about 5 percent of the time. |
| [shimo4228/jev-skill-router](https://github.com/shimo4228/jev-skill-router) | 22 | 2026-10-10 | Hook asks the Jev decision model (TypeSafe, cloud) which skill fits. The author removed it after one week. | Measurement in the README. |
| [lomeshdutta/skill-router](https://github.com/lomeshdutta/skill-router) | 5 | 2026-09-18 | Hook with Jev and skills.sh. | None |
| [studiogo/skill-router](https://github.com/studiogo/skill-router) | 0 | 2026-08-28 | `UserPromptSubmit` hook with a keyword file that the user writes. | None |
| [diet103/claude-code-infrastructure-showcase](https://github.com/diet103/claude-code-infrastructure-showcase) | 10,056 | 2026-07-13 | Prompt hook with keyword and regex rules from a file. Reviewed in `docs/01-research-report.md`, section 3.5. | None |
| [spences10/claude-skills-cli](https://github.com/spences10/claude-skills-cli) | 88 | 2026-11-18 | "forced-eval" and "llm-eval" hooks. The model must evaluate each skill. | 20 percent with a simple hook, 84 percent with forced-eval on Haiku 4.5 ([blog](https://scottspence.com/posts/how-to-make-claude-code-skills-activate-reliably)). 100 percent on 22 prompts with Sonnet 4.5 ([blog](https://scottspence.com/posts/measuring-claude-code-skill-activation-with-sandboxed-evals)). |
| [bobmatnyc/mcp-skillset](https://github.com/bobmatnyc/mcp-skillset) | 19 | 2026-03-11 | MCP tools and an optional prompt hook. MiniLM vectors and a tag graph. Reviewed in `docs/01-research-report.md`, section 3.1. | None |
| [m-taj/claude-session-skill-picker](https://github.com/m-taj/claude-session-skill-picker) | 0 | 2026-10-20 | The user selects skills in a dialog at session start. | Not automatic |
| [bluebear-io/angry-bear](https://github.com/bluebear-io/angry-bear) | 17 | 2026-11-15 | Hooks block edits until the required skills are loaded. | Enforcement, not routing |

### 3.2 MCP servers that search skills (the model must call a tool)

| Project | Stars | Last push | Method | Results |
|---|---|---|---|---|
| [JayCheng113/skill-retrieval-mcp](https://github.com/JayCheng113/skill-retrieval-mcp) | 137 | 2026-08-27 | SQLite with FTS5 and embeddings over 374 vetted skills. About 6 ms for each search. | 81.4 percent at rank 1, 90.7 percent in the top 3 on its harness. |
| [K-Dense-AI/claude-skills-mcp](https://github.com/K-Dense-AI/claude-skills-mcp) | 412 | 2026-07-20 | MiniLM vectors, top 3. | None |
| [sorcerai/skill-router](https://github.com/sorcerai/skill-router) | 9 | 2026-08-06 | Node MCP server: search, load, reindex. Token overlap, no vectors. Indexes 185 skills in 25 ms. | None |
| [modbender/skill-library-mcp](https://github.com/modbender/skill-library-mcp) | 21 | 2026-09-28 | On-demand skill loading over MCP. | None |
| [Ruhal-Doshi/skill-depot](https://github.com/Ruhal-Doshi/skill-depot) | 6 | 2026-04-17 | Semantic search over MCP. | None |
| [jestatsio/skillroute](https://github.com/jestatsio/skillroute) | 41 | 2026-11-05 | Local skill catalog in one SQLite file (FTS5 BM25), graph, traces. 15 harness packs, also a `hook` mode. | Ranked matches with confidence. No accuracy table found. |
| [cwinvestments/memstack](https://github.com/cwinvestments/memstack) | 432 | 2026-11-12 | Memory and skill framework with an MCP skill loader. | None |

### 3.3 Routers for other agents

| Project | Stars | Last push | Agent | Method | Results |
|---|---|---|---|---|---|
| [deyna256/langchain-skill-router](https://github.com/deyna256/langchain-skill-router) | 6 | 2026-10-05 | LangChain deepagents | A judge selects the skills for each turn. | 113.0k to 25.8k input tokens for each turn with 236 skills. 90 percent correct answers against 88 percent with the full catalog. |
| [eiei114/pi-skill-shiori](https://github.com/eiei114/pi-skill-shiori) | 6 | 2026-11-20 | Pi | Hides the skill catalog. SQLite FTS5 retrieval and policy triggers. | None |
| [juew/Skill-Routing-Kit](https://github.com/juew/Skill-Routing-Kit) | 119 | 2026-06-18 | Codex | Recall, then rerank by artifact, source, action and risk. No hooks. | None |
| [AtlasOmnia/hermes-tool-router](https://github.com/AtlasOmnia/hermes-tool-router) | 146 | 2026-11-10 | Hermes | Routes tools on the first turn with rules and an optional small classifier. | None |
| [kerpopule/hermes-jev-skills](https://github.com/kerpopule/hermes-jev-skills) | 1,362 | 2026-11-18 | Hermes | Jev decision model selects 1 of 377 skills, and other small decisions. | Tables in the README |
| [foryourhealth111-pixel/Vibe-Skills](https://github.com/foryourhealth111-pixel/Vibe-Skills) | 3,838 | 2026-11-09 | OpenHands and others | Workflow: makes the task clear, splits it, then selects a small number of skills. | SkillsBench with many skills: mean reward 50.3 to 71.4 percent, total tokens 29.6 percent fewer. |
| [skill-federation/skill-federation](https://github.com/skill-federation/skill-federation) | 18 | 2026-11-11 | Any | Private search of public skill catalogs. Hooks are optional. | SkillsBench: 17.5 to 22.8 percent solved. |
| [numman-ali/openskills](https://github.com/numman-ali/openskills) | 10,830 | 2026-01-18 | Any | Universal skill loader. No routing for each prompt. | None |

### 3.4 Routers for MCP tools

| Project | Stars | Last push | Method |
|---|---|---|---|
| [Anthropic Tool Search Tool](https://www.anthropic.com/engineering/advanced-tool-use) | Not applicable | 2025 | BM25 or regex search over deferred tool definitions. Tool tokens decreased from about 77,000 to 8,700. Accuracy increased from 49 to 74 percent (Opus 4). It is for tools, not for skills. |
| [choihyunsus/n2-QLN](https://github.com/choihyunsus/n2-QLN) | 55 | 2026-08-04 | Tool router and semantic search layer for MCP. |
| [spak2005/smart-mcp](https://github.com/spak2005/smart-mcp) | 14 | 2026-05-06 | FAISS embeddings over all MCP tools, shows only the relevant ones. |
| [qdrddr/clear-your-tools](https://github.com/qdrddr/clear-your-tools) | 21 | 2026-09-28 | BM25 ranking of tools for the current task. |

## 4. Papers

`docs/01-research-report.md`, part 2, already lists the papers on tool retrieval (ToolRet, ToolLLM, Tool2Vec, Re-Invoke, RAG-MCP, MCP-Zero, ScaleMCP) and on skill retrieval (SkillRet, SkillSeek, SkillsBench, Graph-of-Skills). This search found these additional papers:

| Paper | Result | Relation to Kumodesu |
|---|---|---|
| [SkillRouter, arXiv 2603.22455](https://arxiv.org/abs/2603.22455) ([code](https://github.com/zhengyanzhao1997/SkillRouter), 276 stars) | 0.6B encoder plus 0.6B reranker over about 80,000 skills. Hit@1 74.0 percent. Without the skill body, Hit@1 of the best base pipeline decreased from 68.0 to 24.0 percent. | Retrieve and rerank for skills. Not a hook. |
| [Skill Retrieval Augmentation (SRA-Bench), arXiv 2604.24594](https://arxiv.org/abs/2604.24594) ([code](https://github.com/oneal2000/SR-Agents), 111 stars) | 26,262 skills, 5,400 tasks. The model must also decide when to load a skill. Retrieval is not the only problem. | Supports the two-tier hints of Kumodesu. |
| [SkillFlow, arXiv 2504.06188](https://arxiv.org/abs/2504.06188) (COLM 2026) | Dense retrieval, cross-encoder rerank, LLM selection over about 35,000 skills. SkillsBench Pass@1 from 9.2 to 16.4 percent. No gain on Terminal-Bench. | Same pipeline shape as the Kumodesu judge arm B3. |
| [AgentSkillOS, arXiv 2603.02176](https://arxiv.org/abs/2603.02176) ([code](https://github.com/ynulihao/AgentSkillOS), 620 stars) | Retrieval and orchestration over 200,000 skills. | Larger scope (orchestration). |
| [SkillCorpus, arXiv 2607.15557](https://arxiv.org/abs/2607.15557) ([code](https://github.com/EverMind-AI/SkillCorpus), 706 stars) | Curated corpus of public skills for retrieval. | Data, not a router. |
| [SkillReason, arXiv 2608.08640](https://arxiv.org/abs/2608.08640) | SkillRouter and SkillRet lose most of their gain on implicit requests. | Real prompts are often implicit. |
| [Skill2Query, arXiv 2608.16071](https://arxiv.org/pdf/2608.16071) | Pseudo-queries from the skill structure for retrieval. | Same idea as the example prompts of Kumodesu. |
| [DSR, arXiv 2609.05824](https://arxiv.org/html/2609.05824) | Diversity-aware selection of skills that complete each other. | Kumodesu selects skills one by one. |
| [JitSkill, arXiv 2611.01701](https://arxiv.org/abs/2611.01701) | Skill retrieval at each step of a long task, from the task state. | Kumodesu routes only on the user prompt. |
| [Jiang et al., arXiv 2608.14036](https://arxiv.org/abs/2608.14036) (cited by skill-issue) | When the skill pool grows from 5 to 100, the share of correct skills among the used skills decreases from 29.6 to 3.3 percent. | Evidence of the problem. |

## 5. How large the problem is

### 5.1 Issues in anthropics/claude-code

| Issue | State | Comments | Content |
|---|---|---|---|
| [#14882](https://github.com/anthropics/claude-code/issues/14882) | Open | 20 | Skills use their full token count at startup. |
| [#81081](https://github.com/anthropics/claude-code/issues/81081) | Open | 16 | The skill list at session start cuts most descriptions under a size budget, with no message. |
| [#56448](https://github.com/anthropics/claude-code/issues/56448) | Closed | 11 | "47 skill descriptions dropped" after an update. |
| [#68677](https://github.com/anthropics/claude-code/issues/68677) | Closed | 5 | The descriptions of about 50 percent of user skills do not show. |
| [#64606](https://github.com/anthropics/claude-code/issues/64606) | Closed, not planned | 2 | The description budget cuts routing information. Skill routing fails. |
| [#46952](https://github.com/anthropics/claude-code/issues/46952) | Closed, not planned | 4 | Skill activation seems to use keyword overlap, not meaning. |
| [#22020](https://github.com/anthropics/claude-code/issues/22020) | Closed | 5 | Built-in commands disappear from autocomplete with too many skills. |
| [#19922](https://github.com/anthropics/claude-code/issues/19922) | Open | 4 | Request for skill loading transparency. |
| [#19445](https://github.com/anthropics/claude-code/issues/19445), [#29711](https://github.com/anthropics/claude-code/issues/29711), [#42650](https://github.com/anthropics/claude-code/issues/42650) | Closed, not planned | 2 each | Requests for a native "SkillSearch" like ToolSearch. |
| [#24730](https://github.com/anthropics/claude-code/issues/24730) | Closed, duplicate | 3 | Dynamic tool and skill loading. |

### 5.2 Posts and measurements

1. Scott Spence measured 20 percent activation with a simple hook and 84 percent with a forced-eval hook on Haiku 4.5. Without a hook, Haiku "basically" did not use skills ([post](https://scottspence.com/posts/how-to-make-claude-code-skills-activate-reliably), [follow-up](https://scottspence.com/posts/measuring-claude-code-skill-activation-with-sandboxed-evals)).
2. Ivan Seleznov ran 650 trials. Some hook configurations decreased activation by 30 points ([Medium](https://medium.com/@ivan.seleznov1/why-claude-code-skills-dont-activate-and-how-to-fix-it-86f679409af1)).
3. Jesse Vincent found that the description budget was 15,000 characters (about 4,000 tokens) in Claude Code 2.0.70, with no warning when it overflows ([blog.fsck.com](https://blog.fsck.com/2025/12/17/claude-code-skills-not-triggering/)).
4. A post on X says that skills do not start reliably, "half the time it ignores the trigger" ([Aakash Gupta](https://x.com/aakashgupta/status/2040888715003019433)). Another user built a private skill router ([X post](https://x.com/irushi/status/2082728904478138766)).
5. claudefa.st changed its activation hook. An uncapped keyword hook gave six to eight skills for one prompt ([post](https://claudefa.st/blog/tools/hooks/skill-activation-hook)).
6. A Substack author measured about 10,000 tokens for each prompt for 100 always-loaded descriptions ([post](https://responseawareness.substack.com/p/scaling-claude-code-skills-without)).
7. Hacker News has small threads only: "Ask HN: Too many skills, how do you pick?" ([46880072](https://news.ycombinator.com/item?id=46880072)) and "Ask HN: How do you manage skills files?" ([49598293](https://news.ycombinator.com/item?id=49598293)). No Show HN for a skill router got points.
8. The Kumodesu tests show the same problem: with all 162 skills in the list, the model loaded the correct skill for 37 to 57 percent of the prompts that needed one (`docs/04-recommendation.md`).

The count of independent projects in section 3 (more than 40, most from 2026) is also evidence. Many users have the problem, and each builds a private fix. No project has many stars. The largest router for Claude Code that uses a hook has 38 stars.

## 6. What Kumodesu can claim

These claims are correct, with the sources in this document:

1. Kumodesu is a fast implementation of a known method. The hook adds 19 ms at p50 and 113 ms at p95, with embeddings in a warm daemon.
2. Kumodesu has an end-to-end test in real Claude Code sessions, with a holdout set and prompts with dictation errors.
3. Kumodesu removes the native skill list completely and uses about 1,244 tokens in place of 20,689 for 162 skills.

Do not use these claims. Other projects did these things first:

1. "The first skill router for Claude Code".
2. "The first hook that selects skills with a local index".
3. "Hybrid search (BM25 and vectors) for skills".

Before a public release, compare Kumodesu with skill-issue and hussi9/skill-router on the same prompt set. skill-issue publishes its prompt sets and its numbers, thus this comparison is possible.

## 7. Method and queries

No public action occurred: no posts, comments, issues, stars or messages. All requests were read-only searches. No request contained the name or the email of the user.

### 7.1 GitHub repository search (`gh search repos QUERY --sort stars`)

skill router claude, skill-router, skills router claude code, claude code skills hook UserPromptSubmit, skill retrieval agent, skill search mcp, claude skills semantic search, skill activation hook, skills auto activate claude, tool router mcp semantic, mcp tool search embeddings, skill recommender claude, skill selector llm, agent skills retrieval, skills mcp server vector, claude skill finder, dynamic skill loading claude, skill discovery claude code, tool retrieval llm, mcp router bm25, skill routing, skill-routing, skills router, skill retrieval, skill vault, skill index, skills search, skill loader, skill selection, tool router, mcp router, tool search, tool retrieval, mcp gateway semantic, skill hook, skills hook, skill-activation, skill activation, skillset mcp, skills mcp, progressive disclosure skills, lazy skills, skill recall, skills index sqlite, skill embeddings, agent skill router, semantic router, tool-rag, toolrag, rag-mcp.

The search API stopped at its rate limit during the second batch. The last queries of that batch returned no data.

### 7.2 GitHub code search (`gh search code QUERY`)

`UserPromptSubmit skill embedding`, `UserPromptSubmit skills bm25`, `UserPromptSubmit "SKILL.md" additionalContext search`, `skillListingBudgetFraction`, `UserPromptSubmit skill retrieval`, `UserPromptSubmit skill fts5`, `skill_search UserPromptSubmit`, `UserPromptSubmit "suggested skills"`, `UserPromptSubmit cosine`, `UserPromptSubmit sentence_transformers`, `UserPromptSubmit fastembed`, `UserPromptSubmit sqlite-vec`, `UserPromptSubmit rank_bm25`, `UserPromptSubmit onnxruntime`, `path:hooks skill-router`, `UserPromptSubmit "skill index"`, `UserPromptSubmit "relevant skills"`, `UserPromptSubmit "skill_router"`, `UserPromptSubmit embedding language:python`, `UserPromptSubmit skills language:rust`, `UserPromptSubmit skill language:python`, `hookSpecificOutput skills embedding`.

The code search API indexes fewer files than the web search of GitHub. Many queries with three terms returned no results.

### 7.3 Issues (`gh search issues QUERY --repo anthropics/claude-code --sort comments`)

skill not triggering, skills not activating, skill listing tokens, too many skills, skill description budget, skills context tokens, skill auto invoke, skill search deferred, skills lazy load, skill semantic, skills ignored, skill invocation rate, skill tool search, skills progressive disclosure tokens, skillListingBudgetFraction, skills consume context.

### 7.4 Hacker News (`hn.algolia.com/api/v1/search`)

skill router claude, claude code skills hook, skills not triggering, skill retrieval, too many skills claude, tool search anthropic, MCP tool router, skill-issue claude, superskillret.

### 7.5 Web search (marketplaces, awesome lists, X, blogs, papers)

1. Claude Code skill search deferred skills tool search for skills 2026
2. reddit ClaudeAI skills not triggering hook too many skills router
3. news.ycombinator.com Show HN skill router Claude Code skills retrieval
4. Claude Code skill router hook embeddings skills load automatically (X only)
5. Claude Code skills activate reliably forced eval hook test results percent activation
6. r/ClaudeAI skills not being used, never triggers, too many skills
7. awesome claude code skill router plugin marketplace skill router or skill retrieval list
8. arxiv SkillRouter, SRA-Bench, Skill-Flow agent skill retrieval

The README files of these lists were searched for routing terms: [hesreallyhim/awesome-claude-code](https://github.com/hesreallyhim/awesome-claude-code), [rohitg00/awesome-claude-code-toolkit](https://github.com/rohitg00/awesome-claude-code-toolkit), [travisvn/awesome-claude-skills](https://github.com/travisvn/awesome-claude-skills), [ComposioHQ/awesome-claude-skills](https://github.com/ComposioHQ/awesome-claude-skills), [anthropics/claude-plugins-official](https://github.com/anthropics/claude-plugins-official). None of them lists a skill router for each prompt as a main entry. The plugin directories [claudepluginhub.com](https://www.claudepluginhub.com/plugins/eric861129-workflow-skill-router-plugins-claude-code-workflow-skill-router) and [awesomeclaudeplugins.com](https://awesomeclaudeplugins.com/Ilkegnn/skill-router) list some routers.

### 7.6 Limits of this search

1. Reddit was not available. The web search tool refuses reddit.com, and the JSON search of Reddit sends a redirect to a login. Evidence from Reddit is thus missing. Blogs and X posts cite the same complaints.
2. X was searched only through a general web search.
3. Stars and test results come from the README files of the projects. This search did not run their code. Their numbers come from different prompt sets and are not directly comparable with the numbers of Kumodesu.
4. Private routers (for example in the X post in section 5.2) are not visible.
