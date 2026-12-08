//! The search: BM25, vector search, rank fusion, calibrated confidence, select. Port of skv/core.py.

use crate::db::Index;
use crate::embed::Embedder;
use crate::text::{parts, tokens};
use anyhow::{Result, anyhow};
use serde::Serialize;
use std::collections::{HashMap, HashSet};

#[derive(Clone, Debug, Serialize)]
pub struct Cand {
    pub id: String,
    pub rank: usize,
    pub score: f64,
    pub cos: f64,
    pub bm25: f64,
    pub cos_gap: f64,
    pub bm25_rel: f64,
    pub rank_dense: usize,
    pub rank_bm25: usize,
    pub qlen: usize,
    /// 1.0 when the skill has example prompts, else 0.0
    pub ex: f64,
}

/// BM25 scores (base, rich) for each skill, from the postings table. Same formula as core.BM25.
pub fn bm25(ix: &Index, query: &str) -> Result<(Vec<f32>, Vec<f32>)> {
    let n = ix.ids.len();
    let (k1, b) = (1.2f64, 0.75f64);
    let avg_b = ix.dl_base.iter().sum::<f64>() / n.max(1) as f64;
    let avg_r = ix.dl_rich.iter().sum::<f64>() / n.max(1) as f64;
    let mut sb = vec![0f32; n];
    let mut sr = vec![0f32; n];
    let qt: HashSet<String> = tokens(query).into_iter().collect();
    let mut st = ix
        .conn
        .prepare_cached("SELECT skill, tf_base, tf_rich FROM postings WHERE term = ?1")?;
    for t in qt {
        let rows: Vec<(String, f64, f64)> = st
            .query_map([&t], |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?)))?
            .collect::<Result<_, _>>()?;
        if rows.is_empty() {
            continue;
        }
        let df_r = rows.len() as f64;
        let df_b = rows.iter().filter(|r| r.1 > 0.0).count() as f64;
        let idf_r = (1.0 + (n as f64 - df_r + 0.5) / (df_r + 0.5)).ln();
        let idf_b = (1.0 + (n as f64 - df_b + 0.5) / (df_b + 0.5)).ln();
        for (id, tb, tr) in rows {
            let Some(&i) = ix.pos.get(&id) else { continue };
            if tb > 0.0 {
                sb[i] += (idf_b * tb * (k1 + 1.0)
                    / (tb + k1 * (1.0 - b + b * ix.dl_base[i] / avg_b)))
                    as f32;
            }
            sr[i] += (idf_r * tr * (k1 + 1.0) / (tr + k1 * (1.0 - b + b * ix.dl_rich[i] / avg_r)))
                as f32;
        }
    }
    Ok((sb, sr))
}

/// Rank of each value, best (largest) first, ties in index order. 1 is the best.
fn ranks(v: &[f32]) -> Vec<usize> {
    let mut idx: Vec<usize> = (0..v.len()).collect();
    idx.sort_by(|&a, &b| v[b].partial_cmp(&v[a]).unwrap().then(a.cmp(&b)));
    let mut r = vec![0; v.len()];
    for (n, &i) in idx.iter().enumerate() {
        r[i] = n + 1;
    }
    r
}

/// Same as core.rank with mode hybrid and examples on. `qvecs` are the query vectors (one or more parts).
pub fn rank(ix: &Index, query: &str, qvecs: &[Vec<f32>], top: usize) -> Result<Vec<Cand>> {
    let n = ix.ids.len();
    let d = ix.dim;
    let mut cos = vec![-1f32; n];
    for (row, &o) in ix.owner.iter().enumerate() {
        let v = &ix.vec[row * d..(row + 1) * d];
        let mut best = f32::NEG_INFINITY;
        for q in qvecs {
            let s: f32 = v.iter().zip(q.iter()).map(|(a, b)| a * b).sum();
            best = best.max(s);
        }
        let o = o as usize;
        if best > cos[o] {
            cos[o] = best;
        }
    }
    let (_base, bm) = bm25(ix, query)?;
    let rd = ranks(&cos);
    let rb = ranks(&bm);
    let score: Vec<f64> = (0..n)
        .map(|i| {
            1.0 / (60.0 + rd[i] as f64)
                + if bm[i] > 0.0 {
                    1.0 / (60.0 + rb[i] as f64)
                } else {
                    0.0
                }
        })
        .collect();
    let mut order: Vec<usize> = (0..n).collect();
    order.sort_by(|&a, &b| score[b].partial_cmp(&score[a]).unwrap().then(a.cmp(&b)));
    order.truncate(top);
    let top_cos = cos.iter().cloned().fold(f32::NEG_INFINITY, f32::max) as f64;
    let top_bm = bm.iter().cloned().fold(f32::NEG_INFINITY, f32::max) as f64;
    let qlen = tokens(query)
        .into_iter()
        .collect::<HashSet<_>>()
        .len()
        .max(1);
    Ok(order
        .iter()
        .enumerate()
        .map(|(r, &i)| Cand {
            id: ix.ids[i].clone(),
            rank: r + 1,
            score: score[i],
            cos: cos[i] as f64,
            bm25: bm[i] as f64,
            cos_gap: cos[i] as f64 - top_cos,
            bm25_rel: if top_bm > 0.0 {
                bm[i] as f64 / top_bm
            } else {
                0.0
            },
            rank_dense: rd[i],
            rank_bm25: if bm[i] > 0.0 { rb[i] } else { 999 },
            qlen,
            ex: if ix.has_ex[i] { 1.0 } else { 0.0 },
        })
        .collect())
}

pub fn features(c: &Cand) -> [f64; 10] {
    let bsat = c.bm25 / (c.bm25 + 8.0);
    let bnorm = c.bm25 / (c.qlen as f64).sqrt();
    let bnorm = bnorm / (bnorm + 3.0);
    let lq = (c.qlen as f64).ln_1p() / 4.0;
    [
        1.0,
        c.cos,
        c.cos_gap,
        bsat,
        bnorm,
        c.bm25_rel,
        1.0 / c.rank as f64,
        1.0 / c.rank_dense as f64,
        1.0 / c.rank_bm25 as f64,
        lq,
    ]
}

/// The calibrated confidence. An 11th weight, when present, is for the example flag of the skill.
pub fn confidence(c: &Cand, w: &[f64]) -> f64 {
    let mut z: f64 = w.iter().zip(features(c).iter()).map(|(a, b)| a * b).sum();
    if let Some(we) = w.get(10) {
        z += we * c.ex;
    }
    1.0 / (1.0 + (-z.clamp(-30.0, 30.0)).exp())
}

pub fn weights(ix: &Index, key: &str, which: &str) -> Result<Vec<f64>> {
    ix.cal[key][which]
        .as_array()
        .map(|a| a.iter().filter_map(|x| x.as_f64()).collect())
        .ok_or_else(|| anyhow!("no calibration weights {key}/{which} in the index"))
}

#[derive(Clone, Debug, Serialize)]
pub struct Hit {
    pub id: String,
    pub conf: f64,
}

/// Same as core.select without the graph: threshold, jump cut 0.45, at most 5.
pub fn select(cands: &[Cand], w: &[f64], threshold: f64) -> Vec<Hit> {
    select_with(cands, threshold, |c| confidence(c, w))
}

/// The no-model arm: BM25 only, with the "bm25+ex" calibration of the prototype.
pub fn find_bm25(ix: &Index, query: &str, threshold: f64, which: &str) -> Result<Vec<Hit>> {
    let (_, bm) = bm25(ix, query)?;
    let rb = ranks(&bm);
    let mut order: Vec<usize> = (0..bm.len()).collect();
    order.sort_by(|&a, &b| bm[b].partial_cmp(&bm[a]).unwrap().then(a.cmp(&b)));
    order.truncate(20);
    let top_bm = bm.iter().cloned().fold(0f32, f32::max) as f64;
    let qlen = tokens(query)
        .into_iter()
        .collect::<HashSet<_>>()
        .len()
        .max(1);
    let w = weights(ix, "bm25+ex", which)?;
    let cands: Vec<Cand> = order
        .iter()
        .enumerate()
        .map(|(r, &i)| Cand {
            id: ix.ids[i].clone(),
            rank: r + 1,
            score: bm[i] as f64,
            cos: 0.0,
            bm25: bm[i] as f64,
            cos_gap: 0.0,
            bm25_rel: if top_bm > 0.0 {
                bm[i] as f64 / top_bm
            } else {
                0.0
            },
            rank_dense: 999,
            rank_bm25: if bm[i] > 0.0 { rb[i] } else { 999 },
            qlen,
            ex: if ix.has_ex[i] { 1.0 } else { 0.0 },
        })
        .collect();
    Ok(select_with(&cands, threshold, |c| {
        let bsat = c.bm25 / (c.bm25 + 8.0);
        let bnorm = c.bm25 / (c.qlen as f64).sqrt();
        let bnorm = bnorm / (bnorm + 3.0);
        let lq = (c.qlen as f64).ln_1p() / 4.0;
        let f = [1.0, bsat, bnorm, c.bm25_rel, 1.0 / c.rank as f64, lq];
        let z: f64 = w.iter().zip(f.iter()).map(|(a, b)| a * b).sum();
        1.0 / (1.0 + (-z.clamp(-30.0, 30.0)).exp())
    }))
}

pub fn select_with(cands: &[Cand], threshold: f64, conf: impl Fn(&Cand) -> f64) -> Vec<Hit> {
    let mut scored: Vec<(f64, &Cand)> = cands.iter().map(|c| (conf(c), c)).collect();
    scored.sort_by(|a, b| b.0.partial_cmp(&a.0).unwrap());
    let mut res = Vec::new();
    let mut prev: Option<f64> = None;
    for (p, c) in scored {
        if p < threshold || res.len() >= 5 {
            break;
        }
        if let Some(q) = prev {
            if p < q * 0.45 {
                break;
            }
        }
        res.push(Hit {
            id: c.id.clone(),
            conf: p,
        });
        prev = Some(p);
    }
    res
}

/// Same as cli.find: the full prompt with its parts as query vectors, then select.
pub fn find(
    ix: &Index,
    emb: &mut Embedder,
    query: &str,
    threshold: f64,
    which: &str,
) -> Result<(Vec<Hit>, Vec<Cand>)> {
    let q = emb.embed(&parts(query, true, 12), true)?;
    let cands = rank(ix, query, &q, 20)?;
    let w = weights(ix, "hybrid+ex+split", which)?;
    Ok((select(&cands, &w, threshold), cands))
}

/// Same as core.confidences: the best confidence of each skill over the prompt and its clauses.
pub fn confidences(
    ix: &Index,
    emb: &mut Embedder,
    query: &str,
    which: &str,
) -> Result<HashMap<String, f64>> {
    let texts = parts(query, true, 12);
    let vecs = emb.embed(&texts, true)?;
    confidences_pre(ix, &texts, &vecs, which)
}

/// `confidences` with the parts of the prompt and their vectors already made.
pub fn confidences_pre(
    ix: &Index,
    texts: &[String],
    vecs: &[Vec<f32>],
    which: &str,
) -> Result<HashMap<String, f64>> {
    Ok(best_of(&part_tables(ix, texts, vecs, which)?))
}

/// The confidence of the candidates of each part of the prompt, one table for each part.
pub fn part_tables(
    ix: &Index,
    texts: &[String],
    vecs: &[Vec<f32>],
    which: &str,
) -> Result<Vec<HashMap<String, f64>>> {
    let w = weights(ix, "hybrid+ex", which)?;
    let mut out = Vec::with_capacity(texts.len());
    for (t, v) in texts.iter().zip(vecs.iter()) {
        let mut one: HashMap<String, f64> = HashMap::new();
        for c in rank(ix, t, std::slice::from_ref(v), 20)? {
            one.insert(c.id.clone(), confidence(&c, &w));
        }
        out.push(one);
    }
    Ok(out)
}

/// The best confidence of each skill over all parts.
pub fn best_of(parts: &[HashMap<String, f64>]) -> HashMap<String, f64> {
    let mut best: HashMap<String, f64> = HashMap::new();
    for one in parts {
        for (id, p) in one {
            let e = best.entry(id.clone()).or_insert(0.0);
            if *p > *e {
                *e = *p;
            }
        }
    }
    best
}

/// The gray tier with a sure skill: a gray skill stays only if it leads a part of the prompt.
/// It leads a part when its confidence there is higher than the confidence of each sure skill.
/// A prompt with two tasks keeps the skill of the second task. A weaker match for the same
/// part as a sure skill goes out. With no sure skill, the gray tier does not change.
pub fn lead_gate(parts: &[HashMap<String, f64>], hi: &[String], lo: Vec<String>) -> Vec<String> {
    if hi.is_empty() {
        return lo;
    }
    let at = |one: &HashMap<String, f64>, id: &String| one.get(id).copied().unwrap_or(0.0);
    lo.into_iter()
        .filter(|g| {
            parts.iter().any(|one| {
                let v = at(one, g);
                v > 0.0 && hi.iter().all(|s| v > at(one, s))
            })
        })
        .collect()
}

/// Same as core.tiers: the sure tier (at most `max_hi`) and the gray tier (at most `max_lo`),
/// best first. `t_hi` gives the sure threshold of each skill (it can differ for skills with no
/// example prompts).
pub fn tiers(
    table: &HashMap<String, f64>,
    t_hi: impl Fn(&str) -> f64,
    t_lo: Option<f64>,
    max_hi: usize,
    max_lo: usize,
) -> (Vec<String>, Vec<String>) {
    let mut order: Vec<(&String, &f64)> = table.iter().collect();
    order.sort_by(|a, b| b.1.partial_cmp(a.1).unwrap().then(a.0.cmp(b.0)));
    let hi = order
        .iter()
        .filter(|(i, p)| **p >= t_hi(i))
        .take(max_hi)
        .map(|(i, _)| (*i).clone())
        .collect();
    let lo = match t_lo {
        Some(lo) => order
            .iter()
            .filter(|(i, p)| **p >= lo && **p < t_hi(i))
            .take(max_lo)
            .map(|(i, _)| (*i).clone())
            .collect(),
        None => vec![],
    };
    (hi, lo)
}

/// The gray tier with no sure skill: it stays only if its best confidence is at least `alone`.
/// A prompt that needs no skill usually gives only weak gray candidates, so this rule saves
/// the tokens of a hint that has no use. With a sure skill, the gray tier always stays.
pub fn gray_gate(
    table: &HashMap<String, f64>,
    hi: &[String],
    lo: Vec<String>,
    alone: f64,
) -> Vec<String> {
    if hi.is_empty() && lo.first().is_some_and(|i| table[i] < alone) {
        vec![]
    } else {
        lo
    }
}

/// The settings of the hook for one request.
#[derive(Clone, Debug, Serialize)]
pub struct RouteCfg {
    /// threshold, parts or bm25
    pub mode: String,
    /// the name of the weight set in the calibration data
    pub which: String,
    pub threshold: f64,
    /// the sure threshold for skills with no example prompts
    pub threshold_noex: f64,
    pub gray: Option<f64>,
    /// the largest number of skills in the sure tier (SKV_SURE_MAX, default 4)
    pub sure_max: usize,
    /// the largest number of skills in the gray tier (SKV_GRAY_MAX, default 3)
    pub gray_max: usize,
    /// Adaptive rule (SKV_GRAY_ALONE, default 0 = off): when the sure tier is empty, the gray
    /// tier shows only if its best confidence is this value or more. A prompt with only weak
    /// candidates then gets no hint and uses no tokens.
    pub gray_alone: f64,
    /// Adaptive rule (SKV_GRAY_LEAD, default 0 = off): when the sure tier has a skill, a gray
    /// skill shows only if it leads a part of the prompt. This removes the gray skills that
    /// are only weaker matches for the same part as a sure skill.
    pub gray_lead: bool,
    pub hint: HintCfg,
}

/// The instruction of the gray tier (SKV_GRAY_TEXT).
#[derive(Clone, Copy, Debug, PartialEq, Serialize)]
pub enum GrayText {
    /// "load one with Read only if it clearly fits"
    Strict,
    /// "load each one that could help with this task"
    Open,
    /// "load a skill when the task is the work that its description names", one skill per line
    Fit,
    /// The text follows the evidence. A prompt with no sure skill and a best gray confidence of
    /// `likely` or more gets the open text. Each other prompt gets the fit text.
    Mixed,
}

/// The description length of the open text in the mixed variant. The end-to-end test measured
/// the open text with this length.
const MIXED_OPEN_DESC: usize = 90;

impl GrayText {
    pub fn parse(s: &str) -> Self {
        match s {
            "open" => Self::Open,
            "fit" => Self::Fit,
            "mixed" => Self::Mixed,
            _ => Self::Strict,
        }
    }
}

/// The settings for the text of the hint.
#[derive(Clone, Debug, Serialize)]
pub struct HintCfg {
    pub gray_text: GrayText,
    /// the largest length of a gray description in characters (SKV_GRAY_DESC, default 90)
    pub gray_desc: usize,
    /// the largest length of the full hint in characters (SKV_HINT_BUDGET, default 0 = no limit)
    pub budget: usize,
    /// the smallest gray confidence that gets the open text in the mixed variant, when the
    /// prompt has no sure skill (SKV_LIKELY, default 0.2)
    pub likely: f64,
    /// the text of the gray tier when the prompt has no sure skill (SKV_GRAY_ALONE_TEXT,
    /// default: the same text as `gray_text`)
    pub alone_text: Option<GrayText>,
}

impl Default for HintCfg {
    fn default() -> Self {
        Self {
            gray_text: GrayText::Strict,
            gray_desc: 90,
            budget: 0,
            likely: 0.2,
            alone_text: None,
        }
    }
}

/// One prompt with its parts and their vectors. `vecs` is empty when no model is loaded.
pub struct Query {
    pub prompt: String,
    pub texts: Vec<String>,
    pub vecs: Vec<Vec<f32>>,
}

impl Query {
    pub fn new(emb: Option<&mut Embedder>, prompt: &str) -> Result<Self> {
        let texts = parts(prompt, true, 12);
        let vecs = match emb {
            Some(e) => e.embed(&texts, true)?,
            None => vec![],
        };
        Ok(Self {
            prompt: prompt.to_string(),
            texts,
            vecs,
        })
    }
}

/// A skill id with its confidence.
pub type Scored = (String, f64);

/// The decision of the hook for one prompt: the sure tier and the gray tier.
/// The hook and the optimizer use this one function, so they always agree.
pub fn route(ix: &Index, q: &Query, c: &RouteCfg) -> Result<(Vec<Scored>, Vec<Scored>)> {
    let pairs = |h: Vec<Hit>| h.into_iter().map(|h| (h.id, h.conf)).collect();
    if c.mode == "bm25" {
        return Ok((
            pairs(find_bm25(ix, &q.prompt, c.threshold, &c.which)?),
            vec![],
        ));
    }
    if q.vecs.is_empty() {
        return Err(anyhow!("mode {} needs the embedding model", c.mode));
    }
    if c.mode == "parts" {
        let parts = part_tables(ix, &q.texts, &q.vecs, &c.which)?;
        let table = best_of(&parts);
        let (hi, lo) = tiers(
            &table,
            |id| {
                if ix.pos.get(id).is_some_and(|&i| ix.has_ex[i]) {
                    c.threshold
                } else {
                    c.threshold_noex
                }
            },
            c.gray,
            c.sure_max,
            c.gray_max,
        );
        let lo = gray_gate(&table, &hi, lo, c.gray_alone);
        let lo = if c.gray_lead {
            lead_gate(&parts, &hi, lo)
        } else {
            lo
        };
        let f = |v: Vec<String>| {
            v.into_iter()
                .map(|i| {
                    let p = table[&i];
                    (i, p)
                })
                .collect()
        };
        return Ok((f(hi), f(lo)));
    }
    let cands = rank(ix, &q.prompt, &q.vecs, 20)?;
    let w = weights(ix, "hybrid+ex+split", &c.which)?;
    Ok((pairs(select(&cands, &w, c.threshold)), vec![]))
}

pub fn one_line(t: &str, limit: usize) -> String {
    let t = t.split_whitespace().collect::<Vec<_>>().join(" ");
    if t.chars().count() <= limit {
        return t;
    }
    let s: String = t.chars().take(limit - 3).collect();
    format!("{}...", s.trim_end())
}

/// The text that the hook gives to the model. Empty when the two tiers are empty.
pub fn hint_text(
    ix: &Index,
    sure: &[Scored],
    weak: &[Scored],
    reg: &[String],
    h: &HintCfg,
) -> String {
    if sure.is_empty() && weak.is_empty() {
        return String::new();
    }
    let mut lines = vec![];
    if !sure.is_empty() {
        lines.push("Skill Vault found skills for this prompt. Load each skill that fits BEFORE you start the work.".to_string());
        for (id, _) in sure {
            let i = ix.pos[id];
            let how = if reg.contains(id) {
                format!("Skill tool, name \"{id}\"")
            } else {
                format!("Read {}", ix.path[i])
            };
            lines.push(format!(
                "- {id}: {} Load: {how}",
                one_line(&ix.desc[i], 200)
            ));
        }
    }
    if !weak.is_empty() {
        let best = weak.iter().map(|w| w.1).fold(0.0, f64::max);
        let base = match h.alone_text {
            Some(t) if sure.is_empty() => t,
            _ => h.gray_text,
        };
        let (text, desc) = match base {
            GrayText::Mixed if sure.is_empty() && best >= h.likely => {
                (GrayText::Open, h.gray_desc.min(MIXED_OPEN_DESC))
            }
            GrayText::Mixed => (GrayText::Fit, h.gray_desc),
            t => (t, h.gray_desc),
        };
        if text == GrayText::Fit {
            lines.push(
                "Possible matches (not sure). Load one (Read its path) only when this task is the work that its description names. A shared word is not sufficient."
                    .to_string(),
            );
            for (id, _) in weak {
                let i = ix.pos[id];
                lines.push(format!(
                    "- {id}: {} Path: {}",
                    one_line(&ix.desc[i], desc),
                    ix.path[i]
                ));
            }
        } else {
            let g: Vec<String> = weak
                .iter()
                .map(|(id, _)| {
                    let i = ix.pos[id];
                    format!("{id} ({}) at {}", one_line(&ix.desc[i], desc), ix.path[i])
                })
                .collect();
            let head = if text == GrayText::Open {
                "Also possibly related. Load each one that could help with this task (Read the path): "
            } else {
                "Possibly related skills, load one with Read only if it clearly fits: "
            };
            lines.push(format!("{head}{}", g.join("; ")));
        }
    }
    lines.push("If no skill fits, ignore this block.".to_string());
    lines.join("\n")
}

/// The hint that fits the budget: the text and the skills that it shows.
pub struct Hint {
    pub text: String,
    pub sure: Vec<Scored>,
    pub weak: Vec<Scored>,
}

/// Make the hint text. If the text is longer than the budget, remove the weakest skill and try
/// again: first the gray tier from its end, then the sure tier from its end. One skill always
/// stays, because one hint is more useful than no hint.
pub fn plan_hint(
    ix: &Index,
    sure: Vec<Scored>,
    weak: Vec<Scored>,
    reg: &[String],
    h: &HintCfg,
) -> Hint {
    let (mut sure, mut weak) = (sure, weak);
    loop {
        let text = hint_text(ix, &sure, &weak, reg, h);
        if h.budget == 0 || text.chars().count() <= h.budget || sure.len() + weak.len() <= 1 {
            return Hint { text, sure, weak };
        }
        if weak.pop().is_none() {
            sure.pop();
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// An index with three skills and no search data. The hint text needs only the ids, the
    /// descriptions and the paths.
    fn ix() -> Index {
        let ids: Vec<String> = ["alpha", "beta", "gamma"]
            .iter()
            .map(|s| s.to_string())
            .collect();
        Index {
            pos: ids
                .iter()
                .cloned()
                .enumerate()
                .map(|(i, s)| (s, i))
                .collect(),
            desc: vec![
                "Make slide decks. ".repeat(20),
                "Write word documents.".to_string(),
                "Audit code for security problems.".to_string(),
            ],
            path: ids
                .iter()
                .map(|i| format!("/skills/{i}/SKILL.md"))
                .collect(),
            tier: vec![String::new(); 3],
            dl_base: vec![1.0; 3],
            dl_rich: vec![1.0; 3],
            vec: vec![],
            dim: 0,
            owner: vec![],
            kind: vec![],
            has_ex: vec![false; 3],
            cal: serde_json::Value::Null,
            conn: rusqlite::Connection::open_in_memory().unwrap(),
            ids,
        }
    }

    fn sc(v: &[(&str, f64)]) -> Vec<Scored> {
        v.iter().map(|(i, p)| (i.to_string(), *p)).collect()
    }

    fn table(v: &[(&str, f64)]) -> HashMap<String, f64> {
        sc(v).into_iter().collect()
    }

    fn cfg(gray_text: GrayText, gray_desc: usize, budget: usize) -> HintCfg {
        HintCfg {
            gray_text,
            gray_desc,
            budget,
            likely: 0.2,
            alone_text: None,
        }
    }

    #[test]
    fn tiers_have_a_maximum_for_each_tier() {
        let t = table(&[
            ("a", 0.9),
            ("b", 0.8),
            ("c", 0.7),
            ("d", 0.3),
            ("e", 0.2),
            ("f", 0.05),
        ]);
        let (hi, lo) = tiers(&t, |_| 0.6, Some(0.1), 2, 1);
        assert_eq!(hi, ["a", "b"]);
        // "c" is a sure skill above the maximum. It does not go to the gray tier.
        assert_eq!(lo, ["d"]);
        let (hi, lo) = tiers(&t, |_| 0.6, None, 4, 3);
        assert_eq!(hi, ["a", "b", "c"]);
        assert!(lo.is_empty());
    }

    #[test]
    fn gray_tier_with_no_sure_skill_needs_the_minimum() {
        let t = table(&[("a", 0.7), ("b", 0.18), ("c", 0.12)]);
        let lo = vec!["b".to_string(), "c".to_string()];
        // no sure skill, best gray confidence below the minimum: no gray tier
        assert!(gray_gate(&t, &[], lo.clone(), 0.2).is_empty());
        // no sure skill, best gray confidence at the minimum: the full gray tier stays
        assert_eq!(gray_gate(&t, &[], lo.clone(), 0.18), lo);
        // with a sure skill, the gray tier always stays
        assert_eq!(gray_gate(&t, &["a".to_string()], lo.clone(), 0.2), lo);
        // the default (0) changes nothing
        assert_eq!(gray_gate(&t, &[], lo.clone(), 0.0), lo);
    }

    #[test]
    fn gray_skill_with_a_sure_skill_must_lead_a_part() {
        let s = |v: &[&str]| v.iter().map(|x| x.to_string()).collect::<Vec<String>>();
        // part 1: the sure skill leads, and "sibling" is a weaker match for the same part
        // part 2: "second" leads, and the sure skill is weaker there
        let parts = vec![
            table(&[("sure", 0.9), ("sibling", 0.3)]),
            table(&[("second", 0.25), ("sure", 0.05)]),
        ];
        let lo = s(&["sibling", "second", "absent"]);
        assert_eq!(lead_gate(&parts, &s(&["sure"]), lo.clone()), s(&["second"]));
        // with no sure skill, the gray tier does not change
        assert_eq!(lead_gate(&parts, &[], lo.clone()), lo);
        // a skill must be higher than each sure skill of the part
        let two = s(&["sure", "second"]);
        assert_eq!(lead_gate(&parts, &two, lo), Vec::<String>::new());
    }

    #[test]
    fn gray_text_names() {
        assert_eq!(GrayText::parse("open"), GrayText::Open);
        assert_eq!(GrayText::parse("fit"), GrayText::Fit);
        assert_eq!(GrayText::parse("mixed"), GrayText::Mixed);
        assert_eq!(GrayText::parse("strict"), GrayText::Strict);
        assert_eq!(GrayText::parse("not a name"), GrayText::Strict);
    }

    #[test]
    fn mixed_text_follows_the_evidence() {
        let ix = ix();
        let mixed = HintCfg {
            gray_text: GrayText::Mixed,
            gray_desc: 160,
            budget: 0,
            likely: 0.2,
            alone_text: None,
        };
        let open = "Load each one that could help with this task";
        let fit = "only when this task is the work that its description names";
        // no sure skill, best gray confidence at the limit: the open text
        let t = hint_text(
            &ix,
            &[],
            &sc(&[("gamma", 0.2), ("beta", 0.12)]),
            &[],
            &mixed,
        );
        assert!(t.contains(open) && !t.contains(fit));
        // no sure skill, best gray confidence below the limit: the fit text
        let t = hint_text(&ix, &[], &sc(&[("gamma", 0.19)]), &[], &mixed);
        assert!(t.contains(fit) && !t.contains(open));
        // a sure skill: the gray tier gets the fit text, also with a high gray confidence
        let t = hint_text(
            &ix,
            &sc(&[("beta", 0.9)]),
            &sc(&[("gamma", 0.35)]),
            &[],
            &mixed,
        );
        assert!(t.contains(fit) && !t.contains(open));
    }

    #[test]
    fn gray_tier_alone_can_have_its_own_text() {
        let ix = ix();
        let h = HintCfg {
            gray_text: GrayText::Open,
            alone_text: Some(GrayText::Strict),
            ..HintCfg::default()
        };
        let open = "Load each one that could help with this task";
        let strict = "load one with Read only if it clearly fits";
        // no sure skill: the text of SKV_GRAY_ALONE_TEXT
        let t = hint_text(&ix, &[], &sc(&[("gamma", 0.3)]), &[], &h);
        assert!(t.contains(strict) && !t.contains(open));
        // a sure skill: the text of SKV_GRAY_TEXT
        let t = hint_text(&ix, &sc(&[("beta", 0.9)]), &sc(&[("gamma", 0.3)]), &[], &h);
        assert!(t.contains(open) && !t.contains(strict));
    }

    #[test]
    fn hint_text_of_each_gray_variant() {
        let ix = ix();
        let (sure, weak) = (sc(&[("beta", 0.9)]), sc(&[("gamma", 0.2)]));
        let reg = vec!["beta".to_string()];
        let strict = hint_text(&ix, &sure, &weak, &reg, &cfg(GrayText::Strict, 90, 0));
        assert!(strict.contains("- beta: Write word documents. Load: Skill tool, name \"beta\""));
        assert!(strict.contains("load one with Read only if it clearly fits: gamma (Audit code"));
        let open = hint_text(&ix, &sure, &weak, &reg, &cfg(GrayText::Open, 90, 0));
        assert!(open.contains("Load each one that could help with this task"));
        let fit = hint_text(&ix, &sure, &weak, &reg, &cfg(GrayText::Fit, 90, 0));
        assert!(fit.contains("only when this task is the work that its description names"));
        assert!(fit.contains(
            "\n- gamma: Audit code for security problems. Path: /skills/gamma/SKILL.md\n"
        ));
        for t in [&strict, &open, &fit] {
            assert!(t.ends_with("If no skill fits, ignore this block."));
        }
        // a skill that is not in the Skill tool list gets its path
        let t = hint_text(&ix, &sure, &[], &[], &HintCfg::default());
        assert!(t.contains("Load: Read /skills/beta/SKILL.md"));
        assert!(!t.contains("Possibl"));
        assert_eq!(hint_text(&ix, &[], &[], &[], &HintCfg::default()), "");
    }

    #[test]
    fn gray_description_length() {
        let ix = ix();
        let weak = sc(&[("alpha", 0.2)]);
        let short = hint_text(&ix, &[], &weak, &[], &cfg(GrayText::Fit, 40, 0));
        let long = hint_text(&ix, &[], &weak, &[], &cfg(GrayText::Fit, 160, 0));
        assert_eq!(long.chars().count() - short.chars().count(), 120);
        assert!(short.contains("- alpha: Make slide decks. Make slide decks. M... Path:"));
    }

    #[test]
    fn budget_removes_the_weakest_skill_first() {
        let ix = ix();
        let (sure, weak) = (sc(&[("beta", 0.9), ("alpha", 0.7)]), sc(&[("gamma", 0.2)]));
        let fit = |budget| cfg(GrayText::Fit, 90, budget);
        let all = plan_hint(&ix, sure.clone(), weak.clone(), &[], &fit(0));
        assert_eq!((all.sure.len(), all.weak.len()), (2, 1));
        let full = all.text.chars().count();
        // one character below the full length: the gray skill goes first
        let h = plan_hint(&ix, sure.clone(), weak.clone(), &[], &fit(full - 1));
        assert_eq!((h.sure.len(), h.weak.len()), (2, 0));
        assert!(h.text.chars().count() < full && !h.text.contains("gamma"));
        // a very small budget: one skill always stays, and it is the best sure skill
        let h = plan_hint(&ix, sure.clone(), weak.clone(), &[], &fit(10));
        assert_eq!((h.sure.len(), h.weak.len()), (1, 0));
        assert_eq!(h.sure[0].0, "beta");
        // a budget that is large enough changes nothing
        let h = plan_hint(&ix, sure, weak, &[], &fit(full));
        assert_eq!(h.text, all.text);
    }
}
