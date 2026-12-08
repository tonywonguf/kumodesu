"""Skill Vault search core: keyword search (BM25), vector search, rank fusion, calibrated bubble, graph.

No network. No pickle. The index is JSON plus numpy arrays.
"""

import json
import math
import os
import re

import numpy as np

HOME = os.path.expanduser("~")
WORK = os.environ.get("SKV_WORK", HOME + "/.local/share/skill-research/work")
MODELS = {
    # name: folder with model.onnx and tokenizer.json, pooling type, prefix for the query text
    "minilm": {
        "dir": HOME + "/.cache/chroma/onnx_models/all-MiniLM-L6-v2/onnx",
        "pool": "mean",
        "qprefix": "",
    },
    "arctic-xs": {
        "dir": HOME + "/.local/share/skill-research/models/snowflake-arctic-embed-xs",
        "pool": "cls",
        "qprefix": "Represent this sentence for searching relevant passages: ",
    },
    "bge-small": {
        "dir": HOME + "/.local/share/skill-research/models/bge-small-en-v1.5",
        "pool": "cls",
        "qprefix": "Represent this sentence for searching relevant passages: ",
    },
}

_STOP_TEXT = (
    "a an the and or of to in on for with is are be this that it as at by from i you my me we can could "
    "would should do does did please want need like just so if then how what when which will have has had "
    "make get use using there here about into out up also some any all not no yes yeah okay ok go ahead "
    "kind sort thing things stuff really actually basically its it's im i'm dont don't know think let lets "
    "see way now them they their our your"
)
STOP = frozenset(_STOP_TEXT.split())


def read_json(path):
    with open(path) as f:
        return json.load(f)


def write_json(obj, path, indent=None):
    with open(path, "w") as f:
        json.dump(obj, f, indent=indent)


def stem(w):
    if len(w) > 5 and w.endswith("ing"):
        return w[:-3]
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 4 and w.endswith("ed"):
        return w[:-2]
    if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        return w[:-1]
    return w


def tokens(text):
    out = []
    for w in re.findall(
        r"[a-z0-9][a-z0-9+#.]*", text.lower().replace("-", " ").replace("_", " ")
    ):
        w = w.strip(".")
        if w and w not in STOP and len(w) > 1:
            out.append(stem(w))
    return out


# ---------------------------------------------------------------- keyword search


class BM25:
    """BM25 with weighted fields. `docs` is a list of {field: text}. `weights` is {field: weight}."""

    def __init__(self, k1=1.2, b=0.75):
        self.k1, self.b = k1, b
        self.post, self.dl, self.avgdl, self.n = {}, [], 0.0, 0

    def build(self, docs, weights):
        self.n = len(docs)
        for i, d in enumerate(docs):
            tf = {}
            for field, w in weights.items():
                for t in tokens(d.get(field, "")):
                    tf[t] = tf.get(t, 0.0) + w
            self.dl.append(sum(tf.values()))
            for t, v in tf.items():
                self.post.setdefault(t, []).append((i, v))
        self.avgdl = (sum(self.dl) / self.n) if self.n else 0.0
        return self

    def to_json(self):
        return {
            "k1": self.k1,
            "b": self.b,
            "post": self.post,
            "dl": self.dl,
            "avgdl": self.avgdl,
            "n": self.n,
        }

    @classmethod
    def from_json(cls, d):
        o = cls(d["k1"], d["b"])
        o.post, o.dl, o.avgdl, o.n = d["post"], d["dl"], d["avgdl"], d["n"]
        return o

    def scores(self, query):
        s = np.zeros(self.n, dtype=np.float32)
        for t in set(tokens(query)):
            pl = self.post.get(t)
            if not pl:
                continue
            idf = math.log(1 + (self.n - len(pl) + 0.5) / (len(pl) + 0.5))
            for i, tf in pl:
                s[i] += (
                    idf
                    * tf
                    * (self.k1 + 1)
                    / (tf + self.k1 * (1 - self.b + self.b * self.dl[i] / self.avgdl))
                )
        return s


# ---------------------------------------------------------------- vector search


class Embedder:
    def __init__(self, model="minilm", threads=2):
        import onnxruntime as ort
        import tokenizers

        m = MODELS[model]
        self.model, self.pool, self.qprefix = model, m["pool"], m["qprefix"]
        self.tok = tokenizers.Tokenizer.from_file(
            os.path.join(m["dir"], "tokenizer.json")
        )
        self.tok.enable_truncation(256)
        self.tok.enable_padding()
        so = ort.SessionOptions()
        so.intra_op_num_threads = threads
        so.log_severity_level = 3
        self.sess = ort.InferenceSession(
            os.path.join(m["dir"], "model.onnx"), so, providers=["CPUExecutionProvider"]
        )
        self.inputs = {i.name for i in self.sess.get_inputs()}

    def embed(self, texts, query=False, batch=64):
        out = []
        for s in range(0, len(texts), batch):
            part = [(self.qprefix + t) if query else t for t in texts[s : s + batch]]
            enc = self.tok.encode_batch(part)
            ids = np.array([e.ids for e in enc], dtype=np.int64)
            am = np.array([e.attention_mask for e in enc], dtype=np.int64)
            feeds = {"input_ids": ids, "attention_mask": am}
            if "token_type_ids" in self.inputs:
                feeds["token_type_ids"] = np.zeros_like(ids)
            h = self.sess.run(None, feeds)[0]
            if self.pool == "cls":
                v = h[:, 0]
            else:
                v = (h * am[..., None]).sum(1) / am.sum(1, keepdims=True)
            out.append(v / np.linalg.norm(v, axis=1, keepdims=True))
        return np.vstack(out).astype(np.float32)


def windows(text, size=120, step=80):
    """Cut a long prompt into word windows. A short prompt gives one window."""
    w = text.split()
    if len(w) <= size:
        return [text]
    return [
        " ".join(w[i : i + size]) for i in range(0, max(1, len(w) - size + step), step)
    ]


def parts(text, split=True, max_parts=12):
    """The query texts for the vector search: the prompt windows, plus its sentences and clauses.

    A long dictated prompt, or a prompt with two tasks, has one clause that names the need.
    """
    out = windows(text)
    if split:
        for seg in re.split(r"(?<=[.?!;])\s+|,\s+|\s+(?:and|then|also|but)\s+", text):
            seg = seg.strip()
            if len(seg.split()) >= 4 and seg not in out:
                out.append(seg)
    return out[:max_parts]


# ---------------------------------------------------------------- index


def skill_text(r):
    return f"{r['id'].replace('-', ' ')}: {r['description']} {r.get('when_to_use', '')}".strip()


def build_index(records, examples, edges, out_dir, model="minilm", embedder=None):
    """records: list of dict(id, description, when_to_use, path, load, tier, domain, headings).
    examples: {id: {"examples": [...], "terms": [...]}}. edges: {src: [{"dst", "type", "w"}]}."""
    os.makedirs(out_dir, exist_ok=True)
    emb = embedder or Embedder(model)
    texts, owner, kind = [], [], []
    for i, r in enumerate(records):
        texts.append(skill_text(r))
        owner.append(i)
        kind.append(0)
        for ex in examples.get(r["id"], {}).get("examples", []):
            texts.append(ex)
            owner.append(i)
            kind.append(1)
    vec = emb.embed(texts)
    np.savez(
        os.path.join(out_dir, f"vectors-{model}.npz"),
        vec=vec,
        owner=np.array(owner, dtype=np.int32),
        kind=np.array(kind, dtype=np.int8),
    )
    docs = []
    for r in records:
        e = examples.get(r["id"], {})
        docs.append(
            {
                "name": r["id"].replace("-", " "),
                "desc": r["description"] + " " + r.get("when_to_use", ""),
                "heads": " ".join(r.get("headings", [])),
                "examples": " ".join(e.get("examples", [])),
                "terms": " ".join(e.get("terms", [])),
            }
        )
    base = BM25().build(docs, {"name": 3.0, "desc": 1.0, "heads": 0.5})
    rich = BM25().build(
        docs, {"name": 3.0, "desc": 1.0, "heads": 0.5, "examples": 1.0, "terms": 2.0}
    )
    write_json(
        {"base": base.to_json(), "rich": rich.to_json()},
        os.path.join(out_dir, "bm25.json"),
    )
    write_json(records, os.path.join(out_dir, "skills.json"), indent=1)
    write_json(edges, os.path.join(out_dir, "graph.json"), indent=1)
    return len(records), len(texts)


class Index:
    def __init__(self, index_dir, model="minilm"):
        self.dir, self.model = index_dir, model
        self.records = read_json(os.path.join(index_dir, "skills.json"))
        self.ids = [r["id"] for r in self.records]
        self.pos = {i: n for n, i in enumerate(self.ids)}
        z = np.load(os.path.join(index_dir, f"vectors-{model}.npz"), allow_pickle=False)
        self.vec, self.owner, self.kind = z["vec"], z["owner"], z["kind"]
        b = read_json(os.path.join(index_dir, "bm25.json"))
        self.bm25 = {k: BM25.from_json(v) for k, v in b.items()}
        self.edges = read_json(os.path.join(index_dir, "graph.json"))
        cal = os.path.join(index_dir, "calibration.json")
        self.cal = read_json(cal) if os.path.exists(cal) else {}
        self._emb = None

    def embedder(self):
        if self._emb is None:
            self._emb = Embedder(self.model)
        return self._emb


# ---------------------------------------------------------------- search

DEFAULT = {
    "mode": "hybrid",
    "examples": True,
    "top": 20,
    "threshold": 0.5,
    "jump": 0.45,
    "max_k": 5,
    "graph": True,
    "graph_min": 0.35,
    "graph_max": 2,
    "rrf_k": 60,
    "split": True,
}


def cal_key(c):
    return f"{c['mode']}{'+ex' if c['examples'] else ''}{'+split' if c.get('split') else ''}"


def rank(index, query, cfg=None, qvec=None):
    """Return the candidates, best first, each with its features. No threshold here."""
    c = dict(DEFAULT, **(cfg or {}))
    n = len(index.ids)
    cos = np.zeros(n, np.float32)
    cos_desc = np.zeros(n, np.float32)
    bm = np.zeros(n, np.float32)
    bm_base = np.zeros(n, np.float32)
    if c["mode"] in ("dense", "hybrid"):
        if qvec is None:
            qvec = index.embedder().embed(parts(query, c["split"]), query=True)
        sims = (index.vec @ qvec.T).max(axis=1)
        use = np.ones(len(sims), bool) if c["examples"] else (index.kind == 0)
        cos = np.full(n, -1.0, np.float32)
        np.maximum.at(cos, index.owner[use], sims[use])
        cos_desc = np.full(n, -1.0, np.float32)
        np.maximum.at(cos_desc, index.owner[index.kind == 0], sims[index.kind == 0])
    if c["mode"] in ("bm25", "hybrid"):
        bm_base = index.bm25["base"].scores(query)
        bm = index.bm25["rich"].scores(query) if c["examples"] else bm_base
    rd = np.argsort(np.argsort(-cos, kind="stable"), kind="stable") + 1
    rb = np.argsort(np.argsort(-bm, kind="stable"), kind="stable") + 1
    if c["mode"] == "dense":
        score = cos
    elif c["mode"] == "bm25":
        score = bm
    else:
        score = 1.0 / (c["rrf_k"] + rd) + np.where(bm > 0, 1.0 / (c["rrf_k"] + rb), 0.0)
    order = np.argsort(-score, kind="stable")[: c["top"]]
    top_cos = float(cos.max()) if n else 0.0
    top_bm = float(bm.max()) if n else 0.0
    qtok = set(tokens(query))
    qlen = max(1, len(qtok))
    out = []
    for rnk, i in enumerate(order):
        out.append(
            {
                "id": index.ids[i],
                "rank": rnk + 1,
                "score": float(score[i]),
                "cos": float(cos[i]),
                "bm25": float(bm[i]),
                "cos_gap": float(cos[i]) - top_cos,
                "bm25_rel": (float(bm[i]) / top_bm) if top_bm > 0 else 0.0,
                "rank_dense": int(rd[i]),
                "rank_bm25": int(rb[i]) if bm[i] > 0 else 999,
                "qlen": qlen,
                "cos_desc": float(cos_desc[i]),
                "bm25_base": float(bm_base[i]),
                "name_hit": name_hit(index.ids[i], qtok),
            }
        )
    return out


def name_hit(skill_id, qtok):
    """Share of the words of the skill name that are in the query."""
    words = tokens(skill_id)
    return sum(1 for w in words if w in qtok) / len(words) if words else 0.0


def feature_vector(cand, mode):
    bsat = cand["bm25"] / (cand["bm25"] + 8.0)
    bnorm = cand["bm25"] / math.sqrt(cand["qlen"])
    bnorm = bnorm / (bnorm + 3.0)
    lq = math.log1p(cand["qlen"]) / 4.0
    if mode == "hybrid2":
        bbase = cand["bm25_base"] / (cand["bm25_base"] + 8.0)
        return [
            *feature_vector(cand, "hybrid"),
            cand["cos_desc"],
            bbase,
            cand["name_hit"],
            cand["cos"] * cand["bm25_rel"],
        ]
    if mode == "dense":
        return [1.0, cand["cos"], cand["cos_gap"], 1.0 / cand["rank"], lq]
    if mode == "bm25":
        return [1.0, bsat, bnorm, cand["bm25_rel"], 1.0 / cand["rank"], lq]
    return [
        1.0,
        cand["cos"],
        cand["cos_gap"],
        bsat,
        bnorm,
        cand["bm25_rel"],
        1.0 / cand["rank"],
        1.0 / cand["rank_dense"],
        1.0 / cand["rank_bm25"],
        lq,
    ]


def confidence(cand, weights, mode):
    z = float(np.dot(weights, feature_vector(cand, mode)))
    return 1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, z))))


def fit_calibration(rows, mode, steps=6000, lr=0.3, l2=1e-3):
    """rows: list of (candidate, label). Plain logistic regression with numpy.
    The result is a probability: 0.5 means that half of such results were correct on the labeled set."""
    x = np.array([feature_vector(c, mode) for c, _ in rows], dtype=np.float64)
    y = np.array([l for _, l in rows], dtype=np.float64)
    mu, sd = x.mean(0), x.std(0) + 1e-9
    mu[0], sd[0] = 0.0, 1.0
    xs = (x - mu) / sd
    w = np.zeros(x.shape[1])
    for _ in range(steps):
        p = 1 / (1 + np.exp(-xs @ w))
        g = xs.T @ (p - y) / len(y) + l2 * np.r_[0, w[1:]]
        w -= lr * g
    w_raw = w / sd
    w_raw[0] = w[0] - float(np.sum(w[1:] * mu[1:] / sd[1:]))
    return [float(v) for v in w_raw]


def select(index, cands, cfg=None, weights=None):
    """Apply the bubble: confidence threshold, score jump cut, maximum count, then graph expansion."""
    c = dict(DEFAULT, **(cfg or {}))
    w = weights or index.cal.get(cal_key(c), {}).get("weights")
    if w is None:
        raise RuntimeError(f"no calibration for {cal_key(c)}")
    scored = sorted(
        ((confidence(x, w, c["mode"]), x) for x in cands), key=lambda t: -t[0]
    )
    res, prev = [], None
    for p, x in scored:
        if p < c["threshold"] or len(res) >= c["max_k"]:
            break
        if prev is not None and p < prev * c["jump"]:
            break
        res.append(
            {
                "id": x["id"],
                "conf": round(p, 3),
                "why": "match",
                "cos": round(x["cos"], 3),
            }
        )
        prev = p
    if c["graph"] and res:
        have = {r["id"] for r in res}
        extra = []
        for r in res:
            for e in index.edges.get(r["id"], []):
                if e["dst"] in have or e["dst"] not in index.pos:
                    continue
                p = r["conf"] * e["w"]
                if p >= c["graph_min"]:
                    extra.append(
                        {
                            "id": e["dst"],
                            "conf": round(p, 3),
                            "why": f"{e['type']} {r['id']}",
                        }
                    )
        extra.sort(key=lambda t: -t["conf"])
        added = 0
        for e in extra:
            if e["id"] not in have and added < c["graph_max"]:
                res.append(e)
                have.add(e["id"])
                added += 1
    return res


PARTS_CFG = {"mode": "hybrid", "examples": True, "split": False}


def confidences(index, query, weights):
    """Run the full search on the prompt and on each clause. Return {skill id: best confidence}.

    A prompt with two tasks has one clause for each task. The clause gives the second skill a
    high confidence that the full prompt does not give.
    """
    texts = parts(query, split=True)
    vecs = index.embedder().embed(texts, query=True)
    best = {}
    for n, text in enumerate(texts):
        for c in rank(index, text, PARTS_CFG, vecs[n : n + 1]):
            p = confidence(c, weights, "hybrid")
            if p > best.get(c["id"], 0.0):
                best[c["id"]] = p
    return best


def tiers(table, t_hi, t_lo=None, max_hi=4, max_lo=3):
    """Split a confidence table into the sure tier and the gray tier (ids, best first)."""
    order = sorted(table.items(), key=lambda kv: -kv[1])
    hi = [i for i, p in order if p >= t_hi][:max_hi]
    lo = [i for i, p in order if t_lo is not None and t_lo <= p < t_hi][:max_lo]
    return hi, lo


def search(index, query, cfg=None):
    c = dict(DEFAULT, **(cfg or {}))
    return select(index, rank(index, query, c), c)
