#!/usr/bin/env python3
"""Local models in place of the judge call: rerankers, zero-shot classifiers, a local language model.

prepare        save the search confidence and the candidates for each prompt
score          save the raw scores of one local ONNX model for each prompt and candidate
llm            ask a local language model (Ollama) the judge question
judge-holdout  ask the lean Haiku judge about the holdout prompts (the reference)
report         compare the selectors on the labeled prompts

The local models use no Claude tokens. They operate on the processor of this computer.
"""

import argparse
import concurrent.futures
import json
import math
import os
import re
import sys
import time
import urllib.request

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "bench"))
import exp_judge as ej
import exp_parts as ep
import offline_eval as oe

from skv import core

OUT = core.WORK + "/local"
MODELS = os.path.expanduser("~/.local/share/skill-research/models")
# kind: "rerank" has one output (relevance). "nli" has an entailment class.
KINDS = {
    "ce-minilm-l6": "rerank",
    "jina-turbo": "rerank",
    "mxbai-base-q": "rerank",
    "gte-modernbert": "rerank",
    "zs-modernbert": "nli",
    "zs-deberta-base": "nli",
    "zs-deberta-large": "nli",
}
GIST = 300
MAX_TEXTS = 6
# OLLAMA_URL: address of the Ollama server. The default is the Ollama on this computer.
# For a remote GPU: OLLAMA_URL=http://HOST:11434
OLLAMA_BASE = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
OLLAMA = f"{OLLAMA_BASE}/api/chat"
# The memory guard is only for a model that runs on this computer.
OLLAMA_LOCAL = OLLAMA_BASE.endswith(":11434")


def gist(rec):
    text = " ".join((rec["description"] + " " + rec.get("when_to_use", "")).split())
    return text if len(text) <= GIST else text[: GIST - 3] + "..."


def texts_of(prompt):
    """The full prompt first, then its clauses. A clause can name a second skill."""
    full = prompt[:2000]
    out = [full]
    for t in core.parts(prompt, split=True):
        if t not in out and len(out) < MAX_TEXTS:
            out.append(t)
    return out


def load_prompts():
    main = oe.read_jsonl(core.WORK + "/private/prompts.jsonl")
    hold = oe.read_jsonl(core.WORK + "/private/holdout.jsonl")
    return main, hold


def cmd_prepare(args):
    index = core.Index(args.index, "minilm")
    main, hold = load_prompts()
    tb = ej.tables(index, main)
    emb = index.embedder()
    ranked = {
        p["id"]: core.rank(
            index, p["prompt"], ep.CFG, emb.embed([p["prompt"]], query=True)
        )
        for p in main
    }
    w_all = core.fit_calibration(oe.training_rows(main, ranked), "hybrid")
    for p in hold:
        tb[p["id"]] = ep.conf_table(index, p, w_all, emb, True)
    core_ids = [r["id"] for r in index.records if r["tier"] == "core"]
    cands = {}
    for i, t in tb.items():
        top = [k for k, _ in sorted(t.items(), key=lambda kv: -kv[1])[: ej.N_CAND]]
        cands[i] = top + [x for x in core_ids if x not in top]
    gists = {r["id"]: gist(r) for r in index.records}
    os.makedirs(OUT, exist_ok=True)
    core.write_json(
        {"tables": tb, "cands": cands, "gists": gists, "core": core_ids},
        f"{OUT}/prepared.json",
    )
    print("prompts", len(tb), "skills", len(gists))


def prepared():
    return core.read_json(f"{OUT}/prepared.json")


def free_mb():
    """The memory that a new program can use, in megabytes (MemAvailable of the kernel)."""
    with open("/proc/meminfo") as f:
        for row in f:
            if row.startswith("MemAvailable:"):
                return int(row.split()[1]) / 1024
    return 0.0


class PairModel:
    """An ONNX model that gives one score for a pair of texts."""

    def __init__(self, name, threads):
        need = 2.2 * os.path.getsize(f"{MODELS}/{name}/model.onnx") / 2**20 + 1500
        if free_mb() < need:
            raise SystemExit(
                f"{name}: not started. Free memory {free_mb():.0f} MB, necessary {need:.0f} MB."
            )
        import onnxruntime as ort
        from tokenizers import Tokenizer

        folder = f"{MODELS}/{name}"
        cfg = core.read_json(f"{folder}/config.json")
        self.kind = KINDS[name]
        self.tok = Tokenizer.from_file(f"{folder}/tokenizer.json")
        pad_id = cfg.get("pad_token_id") or 0
        self.tok.enable_padding(pad_id=pad_id, pad_token=self.tok.id_to_token(pad_id))
        self.tok.enable_truncation(max_length=384)
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = threads
        # Keep the memory near the size of the model file: no arena, no memory plan.
        opts.enable_cpu_mem_arena = False
        opts.enable_mem_pattern = False
        self.sess = ort.InferenceSession(
            f"{folder}/model.onnx", opts, providers=["CPUExecutionProvider"]
        )
        self.inputs = [i.name for i in self.sess.get_inputs()]
        self.entail = None
        if self.kind == "nli":
            labels = {k.lower(): v for k, v in cfg["label2id"].items()}
            self.entail = labels["entailment"]

    def scores(self, pairs, batch=16):
        """Return one probability for each (first text, second text) pair."""
        order = sorted(
            range(len(pairs)), key=lambda i: len(pairs[i][0]) + len(pairs[i][1])
        )
        out = np.zeros(len(pairs))
        for k in range(0, len(order), batch):
            ids = order[k : k + batch]
            enc = self.tok.encode_batch([pairs[i] for i in ids])
            feed = {"input_ids": np.array([e.ids for e in enc], dtype=np.int64)}
            if "attention_mask" in self.inputs:
                feed["attention_mask"] = np.array(
                    [e.attention_mask for e in enc], dtype=np.int64
                )
            if "token_type_ids" in self.inputs:
                feed["token_type_ids"] = np.array(
                    [e.type_ids for e in enc], dtype=np.int64
                )
            logits = self.sess.run(None, feed)[0]
            if self.kind == "nli":
                z = logits - logits.max(axis=1, keepdims=True)
                prob = np.exp(z) / np.exp(z).sum(axis=1, keepdims=True)
                out[ids] = prob[:, self.entail]
            else:
                out[ids] = 1 / (1 + np.exp(-logits.reshape(len(ids), -1)[:, 0]))
        return out


def pair_text(kind, text, sid, gist_text):
    if kind == "nli":
        return (text, f"This message asks for the skill {sid}: {gist_text}")
    return (text, f"{sid}: {gist_text}")


def cmd_score(args):
    prep = prepared()
    main, hold = load_prompts()
    model = PairModel(args.model, args.threads)
    path = f"{OUT}/scores-{args.model}.json"
    saved = core.read_json(path) if os.path.exists(path) else {}
    max_texts = args.max_texts
    t0 = time.perf_counter()
    n_pairs = 0
    for n, p in enumerate(main + hold):
        if p["id"] in saved:
            continue
        texts = texts_of(p["prompt"])[:max_texts]
        cands = prep["cands"][p["id"]]
        pairs = [
            pair_text(model.kind, t, c, prep["gists"][c]) for t in texts for c in cands
        ]
        s = model.scores(pairs).reshape(len(texts), len(cands))
        saved[p["id"]] = {
            c: [round(float(x), 5) for x in s[:, j]] for j, c in enumerate(cands)
        }
        n_pairs += len(pairs)
        if n % 40 == 0:
            core.write_json(saved, path)
    core.write_json(saved, path)
    sec = time.perf_counter() - t0
    if n_pairs:
        core.write_json(
            {"pairs": n_pairs, "seconds": sec, "ms_per_pair": 1000 * sec / n_pairs},
            f"{OUT}/time-{args.model}.json",
        )
        print(
            f"{args.model}: {n_pairs} pairs, {1000 * sec / n_pairs:.1f} ms for each pair"
        )


def ask_ollama(model, system, user, think, timeout=300):
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "stream": False,
        # Small Qwen models think in each reply. With think on, the reply text has only the answer.
        "think": think,
        "keep_alive": "2m",
        "options": {
            "temperature": 0,
            "num_ctx": 4096,
            "num_predict": 1000,
            "num_thread": 4,
        },
    }
    req = urllib.request.Request(
        OLLAMA,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def cmd_llm(args):
    prep = prepared()
    main, hold = load_prompts()
    folder = f"{OUT}/llm-{args.model.replace(':', '-').replace('/', '-')}"
    os.makedirs(folder, exist_ok=True)
    bad = 0
    if OLLAMA_LOCAL and free_mb() < 4500:
        raise SystemExit(
            f"{args.model}: not started. Free memory {free_mb():.0f} MB, necessary 4500 MB."
        )
    for p in main + hold:
        path = f"{folder}/{p['id']}.json"
        if os.path.exists(path):
            continue
        cands = prep["cands"][p["id"]]
        lines = [f"- {c}: {prep['gists'][c]}" for c in cands]
        user = (
            "USER MESSAGE:\n<<<\n"
            + p["prompt"][:4000]
            + "\n>>>\n\nCANDIDATE SKILLS:\n"
            + "\n".join(lines)
            + "\n\nWhich candidate skills does the message need?"
        )
        t0 = time.perf_counter()
        try:
            d = ask_ollama(args.model, ej.SYSTEM, user, not args.no_think)
            text = d["message"]["content"]
            need = json.loads(re.search(r"\{.*\}", text, re.DOTALL).group(0))["need"]
            need = [x for x in need if x in cands] if isinstance(need, list) else []
        except (ValueError, KeyError, AttributeError, TypeError):
            bad += 1
            need, d = [], {}
        core.write_json(
            {
                "id": p["id"],
                "need": need,
                "ms": round(1000 * (time.perf_counter() - t0)),
                "prompt_tokens": d.get("prompt_eval_count"),
                "output_tokens": d.get("eval_count"),
            },
            path,
        )
    print("done", args.model, "bad outputs", bad)


def cmd_judge_holdout(args):
    prep = prepared()
    index = core.Index(args.index, "minilm")
    _, hold = load_prompts()
    ej.OUT, ej.GIST = f"{OUT}/judge-holdout", 300
    ej.EXTRA_ENV["CLAUDE_CODE_DISABLE_CLAUDE_MDS"] = "1"
    os.makedirs(ej.OUT, exist_ok=True)
    counts = {}
    with concurrent.futures.ThreadPoolExecutor(args.jobs) as ex:
        for r in ex.map(
            lambda p: ej.call_judge(index, p, prep["cands"][p["id"]]), hold
        ):
            key = r if r in ("ok", "skip") else "error"
            counts[key] = counts.get(key, 0) + 1
    print("done", counts)


# ---------- report ----------


def logit(x):
    x = min(max(x, 1e-4), 1 - 1e-4)
    return math.log(x / (1 - x))


def features(p, cands, table, scores, names, use_conf):
    """One row of numbers for each candidate of one prompt."""
    rows = []
    best = {}
    for m in names:
        s = scores[m][p["id"]]
        best[m] = sorted((max(s[c]) for c in cands), reverse=True)
    for c in cands:
        row = []
        if use_conf:
            row += [logit(table.get(c, 0.0))]
        for m in names:
            s = scores[m][p["id"]][c]
            top = max(s)
            other = best[m][1] if top >= best[m][0] else best[m][0]
            row += [logit(s[0]), logit(top), logit(top) - logit(other)]
        rows.append(row)
    return rows


def fit(x, y, steps=3000, lr=0.3, l2=1e-2):
    mu, sd = x.mean(axis=0), x.std(axis=0) + 1e-9
    z = (x - mu) / sd
    w, b = np.zeros(z.shape[1]), 0.0
    for _ in range(steps):
        pr = 1 / (1 + np.exp(-(z @ w + b)))
        g = pr - y
        w -= lr * (z.T @ g / len(y) + l2 * w)
        b -= lr * float(g.mean())
    return mu, sd, w, b


def predict(model, x):
    mu, sd, w, b = model
    return 1 / (1 + np.exp(-(((x - mu) / sd) @ w + b)))


def train_rows(prompts, prep, scores, names, use_conf):
    xs, ys = [], []
    for p in prompts:
        cands = prep["cands"][p["id"]]
        gold, ok = oe.gold_ids(p), set(p.get("also_ok", []))
        for c, row in zip(
            cands,
            features(p, cands, prep["tables"][p["id"]], scores, names, use_conf),
            strict=True,
        ):
            if c in ok and c not in gold:
                continue
            xs.append(row)
            ys.append(1.0 if c in gold else 0.0)
    return np.array(xs), np.array(ys)


def probs_for(model, prompts, prep, scores, names, use_conf):
    out = {}
    for p in prompts:
        cands = prep["cands"][p["id"]]
        x = np.array(
            features(p, cands, prep["tables"][p["id"]], scores, names, use_conf)
        )
        out[p["id"]] = dict(zip(cands, predict(model, x).tolist(), strict=True))
    return out


def choose(probs, thr, cap=3):
    return {
        i: [c for c, v in sorted(t.items(), key=lambda kv: -kv[1]) if v >= thr][:cap]
        for i, t in probs.items()
    }


def best_thr(prompts, probs):
    grid = [x / 100 for x in range(10, 91, 5)]
    return max(grid, key=lambda t: oe.select_metrics(prompts, choose(probs, t))["f1"])


def crossfit(main, prep, scores, names, use_conf):
    """Probabilities for each prompt from a model that did not see its split. Return (probs, thresholds)."""
    probs, thr = {}, {}
    for a, b in (("dev", "test"), ("test", "dev")):
        tr = [p for p in main if p["split"] == a]
        te = [p for p in main if p["split"] == b]
        x, y = train_rows(tr, prep, scores, names, use_conf)
        model = fit(x, y)
        thr[b] = best_thr(tr, probs_for(model, tr, prep, scores, names, use_conf))
        probs |= probs_for(model, te, prep, scores, names, use_conf)
    return probs, thr


def chosen_crossfit(main, probs, thr):
    out = {}
    for p in main:
        out |= choose({p["id"]: probs[p["id"]]}, thr[p["split"]])
    return out


def line(name, prompts, chosen, calls=0.0, extra=""):
    m = oe.select_metrics(prompts, chosen)
    multi = [p for p in prompts if p["type"] == "multi"]
    real = [p for p in prompts if p["type"] == "real"]
    return (
        f"| {name} | {oe.pct(m['recall'])} | {oe.pct(m['precision'])} | {oe.pct(m['f1'])} | {oe.pct(m['false_hint_rate'])} "
        f"| {oe.pct(oe.select_metrics(multi, chosen)['recall']) if multi else '-'} "
        f"| {oe.pct(oe.select_metrics(real, chosen)['recall']) if real else '-'} | {100 * calls:.0f} | {extra} |"
    )


HEAD = (
    "| Selector | Recall | Precision | F1 | False hints | Recall two-skill | Recall real | Haiku calls, percent | Notes |\n"
    "|---|---|---|---|---|---|---|---|---|"
)


def cascades(prompts, probs, judged, label):
    """The local model decides if the Haiku call is necessary."""
    rows = []
    for lo in (0.02, 0.05, 0.1, 0.2, 0.3):
        chosen, calls = {}, 0
        for p in prompts:
            go = max(probs[p["id"]].values()) >= lo
            calls += go
            chosen[p["id"]] = judged[p["id"]] if go else []
        rows.append(
            line(
                f"{label}: Haiku call only if a skill has {lo} or more",
                prompts,
                chosen,
                calls / len(prompts),
            )
        )
    for hi, lo in ((0.9, 0.05), (0.9, 0.1), (0.8, 0.1), (0.8, 0.2), (0.95, 0.05)):
        chosen, calls = {}, 0
        for p in prompts:
            t = probs[p["id"]]
            sure = [c for c, v in t.items() if v >= hi]
            gray = [c for c, v in t.items() if lo <= v < hi]
            if gray:
                calls += 1
                chosen[p["id"]] = judged[p["id"]]
            else:
                chosen[p["id"]] = sure[:3]
        rows.append(
            line(
                f"{label}: no call if all skills are sure (over {hi}) or unlikely (under {lo})",
                prompts,
                chosen,
                calls / len(prompts),
            )
        )
    return rows


def read_need(folder, prompts):
    out = {}
    for p in prompts:
        path = f"{folder}/{p['id']}.json"
        if os.path.exists(path):
            out[p["id"]] = core.read_json(path)
    return out


def cmd_report(_args):
    prep = prepared()
    main, hold = load_prompts()
    names = [m for m in KINDS if os.path.exists(f"{OUT}/scores-{m}.json")]
    scores = {m: core.read_json(f"{OUT}/scores-{m}.json") for m in names}
    names = [m for m in names if all(p["id"] in scores[m] for p in main + hold)]
    judged = {
        i: d["need"] for i, d in read_need(core.WORK + "/judge-cand-v3", main).items()
    }
    judged_h = {
        i: d["need"] for i, d in read_need(f"{OUT}/judge-holdout", hold).items()
    }
    llms = sorted(d for d in os.listdir(OUT) if d.startswith("llm-"))
    sets = [("the 208 prompts (cross-fit)", main, judged)]
    if len(judged_h) == len(hold):
        sets.append(
            (
                "the 110 holdout prompts (models fitted on the 208 prompts)",
                hold,
                judged_h,
            )
        )
    variants = [("search only", [], True)]
    variants += [(f"{m} alone", [m], False) for m in names]
    variants += [(f"search + {m}", [m], True) for m in names]
    small = [m for m in names if m in ("ce-minilm-l6", "jina-turbo")]
    if len(small) == 2:
        variants.append(("search + the 2 small rerankers", small, True))
    if len(names) > 1:
        variants.append(("search + all local models", names, True))
    for title, prompts, jd in sets:
        is_main = prompts is main
        print(f"\n### Results on {title}\n")
        print(HEAD)
        print(line("Haiku judge on each prompt (lean)", prompts, jd, 1.0))
        for d in llms:
            got = read_need(f"{OUT}/{d}", prompts)
            if 20 <= len(got) < len(prompts):
                # A test that is not complete: compare on the answered prompts only.
                part = [p for p in prompts if p["id"] in got]
                ms = sorted(v["ms"] for v in got.values())
                print(
                    line(
                        f"Local language model {d[4:]}, {len(part)} of {len(prompts)} prompts",
                        part,
                        {i: v["need"] for i, v in got.items()},
                        0.0,
                        f"median {ms[len(ms) // 2] / 1000:.1f} s",
                    )
                )
                print(
                    line(f"Haiku judge on the same {len(part)} prompts", part, jd, 1.0)
                )
            if len(got) == len(prompts):
                ms = sorted(v["ms"] for v in got.values())
                print(
                    line(
                        f"Local language model {d[4:]}",
                        prompts,
                        {i: v["need"] for i, v in got.items()},
                        0.0,
                        f"median {ms[len(ms) // 2] / 1000:.1f} s",
                    )
                )
        keep = {}
        for label, ms_, use_conf in variants:
            if is_main:
                probs, thr = crossfit(main, prep, scores, ms_, use_conf)
                chosen = chosen_crossfit(main, probs, thr)
                note = f"threshold {thr['dev']:.2f}, {thr['test']:.2f}"
            else:
                x, y = train_rows(main, prep, scores, ms_, use_conf)
                model = fit(x, y)
                t = best_thr(main, probs_for(model, main, prep, scores, ms_, use_conf))
                probs = probs_for(model, hold, prep, scores, ms_, use_conf)
                chosen = choose(probs, t)
                note = f"threshold {t:.2f}"
            keep[label] = probs
            print(line(f"Local: {label}", prompts, chosen, 0.0, note))
        print(f"\n### Cascades on {title}\n")
        print(HEAD)
        for label, probs in keep.items():
            if label.startswith("search"):
                for row in cascades(prompts, probs, jd, label):
                    print(row)
    print("\n### Time for each pair of texts\n")
    for m in names:
        path = f"{OUT}/time-{m}.json"
        if os.path.exists(path):
            t = core.read_json(path)
            print(
                f"- {m}: {t['ms_per_pair']:.1f} ms for each pair, {19 * t['ms_per_pair'] / 1000:.2f} s for 19 candidates"
            )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "cmd", choices=["prepare", "score", "llm", "judge-holdout", "report"]
    )
    ap.add_argument("--model", default="")
    ap.add_argument("--index", default=f"{core.WORK}/index-minilm-exp")
    ap.add_argument("--threads", type=int, default=8)
    ap.add_argument("--max-texts", type=int, default=MAX_TEXTS)
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument(
        "--no-think", action="store_true", help="for a model that cannot think"
    )
    args = ap.parse_args()
    {
        "prepare": cmd_prepare,
        "score": cmd_score,
        "llm": cmd_llm,
        "judge-holdout": cmd_judge_holdout,
        "report": cmd_report,
    }[args.cmd](args)


if __name__ == "__main__":
    main()
