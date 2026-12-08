//! Sentence embeddings with ONNX Runtime: the same model, pooling and truncation as core.Embedder.

use anyhow::{Result, anyhow, bail};
use ort::value::Tensor;
use std::path::Path;

pub struct Embedder {
    session: ort::session::Session,
    tok: tokenizers::Tokenizer,
    inputs: Vec<String>,
    cls: bool,
    qprefix: String,
}

fn ort_env() -> Result<ort::environment::Environment> {
    static ENV: std::sync::OnceLock<ort::environment::Environment> = std::sync::OnceLock::new();
    if let Some(e) = ENV.get() {
        return Ok(e.clone());
    }
    let e = ort::init()
        .with_name("skv-rs")
        .build()
        .map_err(|e| anyhow!("{e}"))?;
    Ok(ENV.get_or_init(|| e).clone())
}

impl Embedder {
    /// `dir` holds model.onnx and tokenizer.json. `pool` is "mean" or "cls".
    pub fn load(dir: &Path, pool: &str, qprefix: &str, threads: usize) -> Result<Self> {
        let session = ort::session::Session::builder(&ort_env()?)
            .map_err(|e| anyhow!("{e}"))?
            .with_execution_providers([ort::ep::CPU::default().with_arena_allocator(false).build()])
            .map_err(|e| anyhow!("{e}"))?
            .with_intra_threads(threads)
            .map_err(|e| anyhow!("{e}"))?
            .with_inter_threads(1)
            .map_err(|e| anyhow!("{e}"))?
            .commit_from_file(dir.join("model.onnx"))
            .map_err(|e| anyhow!("{e}"))?;
        let mut tok = tokenizers::Tokenizer::from_file(dir.join("tokenizer.json"))
            .map_err(|e| anyhow!("{e}"))?;
        tok.with_padding(None);
        tok.with_truncation(Some(tokenizers::TruncationParams {
            max_length: 256,
            ..Default::default()
        }))
        .map_err(|e| anyhow!("{e}"))?;
        let inputs = session
            .inputs()
            .iter()
            .map(|i| i.name().to_string())
            .collect();
        Ok(Self {
            session,
            tok,
            inputs,
            cls: pool == "cls",
            qprefix: qprefix.to_string(),
        })
    }

    /// Unit vectors, one for each text. A query text gets the query prefix of the model.
    /// The texts go to the model in batches of almost equal token counts. Thus a short text
    /// does not get the padding of a long text, and the vectors stay the same.
    pub fn embed(&mut self, texts: &[String], query: bool) -> Result<Vec<Vec<f32>>> {
        let part: Vec<String> = texts
            .iter()
            .map(|t| {
                if query {
                    format!("{}{}", self.qprefix, t)
                } else {
                    t.clone()
                }
            })
            .collect();
        let enc = self
            .tok
            .encode_batch(part, true)
            .map_err(|e| anyhow!("{e}"))?;
        let mut order: Vec<usize> = (0..enc.len()).collect();
        order.sort_by_key(|&i| enc[i].len());
        let mut out: Vec<Vec<f32>> = vec![Vec::new(); enc.len()];
        let mut start = 0;
        while start < order.len() {
            let first = enc[order[start]].len().max(1);
            let limit = first + first / 4 + 4;
            let mut end = start + 1;
            while end < order.len() && end - start < 32 && enc[order[end]].len() <= limit {
                end += 1;
            }
            let group = &order[start..end];
            start = end;
            let b = group.len();
            let len = group
                .iter()
                .map(|&i| enc[i].len())
                .max()
                .unwrap_or(0)
                .max(1);
            let mut ids = vec![0i64; b * len];
            let mut mask = vec![0i64; b * len];
            for (i, &g) in group.iter().enumerate() {
                for (j, &t) in enc[g].get_ids().iter().enumerate() {
                    ids[i * len + j] = t as i64;
                    mask[i * len + j] = 1;
                }
            }
            let shape = vec![b as i64, len as i64];
            let mut feed: Vec<(String, ort::session::SessionInputValue)> = Vec::new();
            for name in &self.inputs {
                let data = match name.as_str() {
                    "input_ids" => ids.clone(),
                    "attention_mask" => mask.clone(),
                    "token_type_ids" => vec![0i64; b * len],
                    other => bail!("model wants unknown input {other}"),
                };
                feed.push((
                    name.clone(),
                    Tensor::from_array((shape.clone(), data))?.into(),
                ));
            }
            let res = self.session.run(feed)?;
            let (hs, h) = res[0].try_extract_tensor::<f32>()?;
            let dim = hs[2] as usize;
            for (i, &g) in group.iter().enumerate() {
                let mut v = vec![0f32; dim];
                if self.cls {
                    v.copy_from_slice(&h[i * len * dim..i * len * dim + dim]);
                } else {
                    let mut n = 0f32;
                    for j in 0..len {
                        if mask[i * len + j] == 1 {
                            let row = &h[(i * len + j) * dim..(i * len + j + 1) * dim];
                            for k in 0..dim {
                                v[k] += row[k];
                            }
                            n += 1.0;
                        }
                    }
                    for x in v.iter_mut() {
                        *x /= n;
                    }
                }
                let norm = v.iter().map(|x| x * x).sum::<f32>().sqrt();
                for x in v.iter_mut() {
                    *x /= norm;
                }
                out[g] = v;
            }
        }
        Ok(out)
    }
}
