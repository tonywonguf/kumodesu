# Credits

Kumodesu is not the first skill router for Claude Code. Other people built the same idea before it, and their work gave the ideas that this project tested. This file names each project, the idea that Kumodesu took from it, and the measured effect. The full test is in `docs/09-merge-ab.md`. The search for other projects is in `docs/08-prior-art.md`.

A "no gain" result applies only to the Kumodesu index and prompt sets. It does not say that the idea is bad in the original project.

## Projects whose ideas were merged

| Project | Idea | Effect in Kumodesu |
|---|---|---|
| [pandalabs-dev/skill-router](https://github.com/pandalabs-dev/skill-router) | Suggest each skill only once in a session | Merged as `SKV_REPEAT`. The hook does not hint a skill that the session already loaded. It saves the tokens of a repeated hint. Recall does not change, because the skill text is already in the context. |

## Projects whose ideas were tested

| Project | Idea | Effect in Kumodesu |
|---|---|---|
| [SkillRouter (arXiv 2603.22455)](https://arxiv.org/abs/2603.22455) | The full skill body is the most important signal for retrieval | Tested as body text in BM25 and as body-chunk vectors. Body text decreased recall by 6 to 9 points at equal precision. Body chunks gave the same recall with 1.3 points fewer false hints, but failed the gate on the real set by one hint. Kept as the off-by-default build knobs `SKV_BODY_W` and `SKV_BODY_CHUNKS`. |
| [SahilBachu/skill-issue](https://github.com/SahilBachu/skill-issue) | BM25 on name, description and body, plus dense vectors, fused with RRF, then a trained gate model | The full router ran head to head (`docs/10-head-to-head.md`). It gives fewer false hints and the best real-set result, but lower recall on 3 of 4 sets, and 1.6 s for each prompt on a GPU. A veto by its gate increased precision and decreased recall, so it is not merged. |
| [willingning-coder/eagle-eye](https://github.com/willingning-coder/eagle-eye) | Layers: hard triggers, BM25, fuzzy match, dense vectors, RRF | Hard triggers (a skill name in the prompt) and fuzzy terms changed no hint. Kumodesu already has the BM25, dense and RRF layers. |
| [hussi9/skill-router](https://github.com/hussi9/skill-router) | An enriched index with keywords and aliases, a list of generic words, and a winner that needs a distinct token | The name-evidence rule changed no hint. Kumodesu already indexes example prompts and terms for each skill. The matcher ran head to head (`docs/10-head-to-head.md`): it is fast (1.8 ms), and its recall is lower. Project-file signals are not tested. |
| [lotusroot-kim/superskillret](https://github.com/lotusroot-kim/superskillret) | A warm daemon on a Unix socket and a fine-tuned skill embedder | Kumodesu also uses a warm daemon on a Unix socket. The fine-tuned embedder is not tested yet (task 448077d7). |
| [sowhan/skill-search](https://github.com/sowhan/skill-search) | Show only the names of skills to Claude Code | Kumodesu uses the same approach for its small native core list. |

## Measurements by other people

These results helped the design of the hook text and the test plan:

1. Scott Spence measured skill activation with and without hooks ([post](https://scottspence.com/posts/how-to-make-claude-code-skills-activate-reliably), [follow-up](https://scottspence.com/posts/measuring-claude-code-skill-activation-with-sandboxed-evals)).
2. Ivan Seleznov ran 650 trials of hook configurations ([article](https://medium.com/@ivan.seleznov1/why-claude-code-skills-dont-activate-and-how-to-fix-it-86f679409af1)).

## Models

The vectors come from the all-MiniLM-L6-v2 sentence-transformers model, through ONNX Runtime.
