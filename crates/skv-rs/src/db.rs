//! The SQLite file: schema, incremental build from SKILL.md folders, and load for search.

use crate::embed::Embedder;
use crate::text::tokens;
use anyhow::{Context, Result};
use regex::Regex;
use rusqlite::{Connection, params};
use serde_json::Value;
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, HashMap};
use std::path::{Path, PathBuf};

pub const SCHEMA: &str = r#"
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;
CREATE TABLE IF NOT EXISTS skills (
  id TEXT PRIMARY KEY, ord INTEGER NOT NULL, name TEXT, description TEXT, when_to_use TEXT,
  headings TEXT, path TEXT, tier TEXT, domain TEXT,
  hash TEXT NOT NULL, dl_base REAL NOT NULL, dl_rich REAL NOT NULL, indexed_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS postings (
  term TEXT NOT NULL, skill TEXT NOT NULL, tf_base REAL NOT NULL, tf_rich REAL NOT NULL,
  PRIMARY KEY (term, skill)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS postings_skill ON postings(skill);
CREATE VIRTUAL TABLE IF NOT EXISTS fts USING fts5(
  id UNINDEXED, name, description, headings, examples, terms, tokenize = 'porter unicode61');
CREATE TABLE IF NOT EXISTS vectors (
  skill TEXT NOT NULL, kind INTEGER NOT NULL, seq INTEGER NOT NULL, text TEXT NOT NULL, vec BLOB NOT NULL,
  PRIMARY KEY (skill, kind, seq)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS edges (src TEXT NOT NULL, dst TEXT NOT NULL, type TEXT NOT NULL, w REAL NOT NULL);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS usage (
  id INTEGER PRIMARY KEY, ts INTEGER NOT NULL, session TEXT, prompt_hash TEXT, skill TEXT NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('hinted', 'gray', 'loaded')), conf REAL, mode TEXT);
CREATE INDEX IF NOT EXISTS usage_skill ON usage(skill, kind);
"#;

pub fn open(path: &Path) -> Result<Connection> {
    let c = Connection::open(path).with_context(|| format!("open {}", path.display()))?;
    c.execute_batch(SCHEMA)?;
    c.busy_timeout(std::time::Duration::from_millis(2000))?;
    Ok(c)
}

pub fn now() -> i64 {
    std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_secs() as i64)
        .unwrap_or(0)
}

pub fn sha256(parts: &[&[u8]]) -> String {
    let mut h = Sha256::new();
    for p in parts {
        h.update(p);
        h.update([0u8]);
    }
    h.finalize().iter().map(|b| format!("{b:02x}")).collect()
}

/// The search text of one skill from the optimizer. The SKILL.md file does not change.
#[derive(Clone, Debug, Default, PartialEq, serde::Serialize, serde::Deserialize)]
pub struct OverlayEntry {
    pub description: String,
    #[serde(default)]
    pub when_to_use: String,
    /// example prompts, used only when the skill has none from the examples folder
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub examples: Vec<String>,
    /// hash of the original description and when_to_use text: a changed original makes the entry stale
    pub base: String,
    #[serde(default)]
    pub recipe: String,
    #[serde(default)]
    pub run: String,
}

pub type Overlay = BTreeMap<String, OverlayEntry>;

pub fn base_hash(description: &str, when_to_use: &str) -> String {
    sha256(&[description.as_bytes(), when_to_use.as_bytes()])
}

/// Read the overlay file. A file that does not exist gives an empty overlay.
pub fn load_overlay(path: &Path) -> Result<Overlay> {
    match std::fs::read(path) {
        Ok(raw) => serde_json::from_slice(&raw).with_context(|| format!("read {}", path.display())),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(Overlay::new()),
        Err(e) => Err(e).with_context(|| format!("read {}", path.display())),
    }
}

#[derive(Default, Clone)]
pub struct BuildOpts {
    pub corpus: Vec<PathBuf>,
    pub examples: Option<PathBuf>,
    pub order: Option<PathBuf>,
    pub domains: Option<PathBuf>,
    pub cal: Option<PathBuf>,
    pub graph: Option<PathBuf>,
    pub overlay: Overlay,
}

#[derive(Default, Debug, serde::Serialize)]
pub struct BuildReport {
    pub skills: usize,
    pub added: Vec<String>,
    pub changed: Vec<String>,
    pub unchanged: usize,
    pub removed: Vec<String>,
    pub embedded_texts: usize,
    /// skills whose search text comes from the overlay
    pub overlaid: Vec<String>,
    /// skills whose overlay entry was ignored, because the original text changed
    pub stale: Vec<String>,
    pub ms: u128,
}

pub struct Skill {
    pub id: String,
    pub name: String,
    pub description: String,
    pub when_to_use: String,
    pub headings: Vec<String>,
    pub path: String,
    pub body: String,
}

fn yaml_str(v: &serde_yaml::Value, k: &str) -> String {
    match v.get(k) {
        Some(serde_yaml::Value::String(s)) => s.trim().to_string(),
        Some(x) if !x.is_null() => serde_yaml::to_string(x)
            .unwrap_or_default()
            .trim()
            .to_string(),
        _ => String::new(),
    }
}

/// Read one SKILL.md. The folder name is the id. Returns None when the file has no frontmatter.
pub fn read_skill(id: &str, path: &Path, raw: &[u8]) -> Option<Skill> {
    let text = String::from_utf8_lossy(raw).to_string();
    let fm_re = Regex::new(r"(?s)\A---(.*?)\n---\s*\n").unwrap();
    let cap = fm_re.captures(&text)?;
    let head = cap.get(1).unwrap().as_str();
    let body = &text[cap.get(0).unwrap().end()..];
    let y: serde_yaml::Value = serde_yaml::from_str(head).unwrap_or(serde_yaml::Value::Null);
    let mut description = yaml_str(&y, "description");
    if description.is_empty() {
        // frontmatter that is not valid YAML: take the line "description: ..."
        for line in head.lines() {
            if let Some(rest) = line.strip_prefix("description:") {
                description = rest
                    .trim()
                    .trim_matches(|c| c == '"' || c == '\'')
                    .to_string();
            }
        }
    }
    let h_re = Regex::new(r"(?m)^#{1,3} .+$").unwrap();
    let headings = h_re
        .find_iter(body)
        .map(|m| {
            m.as_str()
                .trim_matches(|c| c == '#' || c == ' ')
                .trim()
                .to_string()
        })
        .take(20)
        .collect();
    let name = yaml_str(&y, "name");
    Some(Skill {
        id: id.to_string(),
        name: if name.is_empty() {
            id.to_string()
        } else {
            name
        },
        description,
        when_to_use: yaml_str(&y, "when_to_use"),
        headings,
        // the real path, so that a corpus folder of links gives the path of the live skill
        path: std::fs::canonicalize(path)
            .unwrap_or_else(|_| path.to_path_buf())
            .display()
            .to_string(),
        body: body.to_string(),
    })
}

/// Weighted term counts of one skill, as BM25.build in core.py.
fn term_counts(fields: &[(&str, f64)]) -> (BTreeMap<String, f64>, f64) {
    let mut tf: BTreeMap<String, f64> = BTreeMap::new();
    for (text, w) in fields {
        for t in tokens(text) {
            *tf.entry(t).or_insert(0.0) += w;
        }
    }
    let dl = tf.values().sum();
    (tf, dl)
}

fn load_examples(dir: &Option<PathBuf>) -> Result<HashMap<String, Value>> {
    let mut out = HashMap::new();
    let Some(dir) = dir else { return Ok(out) };
    let mut files: Vec<PathBuf> = std::fs::read_dir(dir)?
        .filter_map(|e| e.ok().map(|e| e.path()))
        .filter(|p| p.extension().is_some_and(|x| x == "json"))
        .collect();
    files.sort();
    for f in files {
        let v: Value = serde_json::from_slice(&std::fs::read(&f)?)?;
        if let Value::Object(m) = v {
            out.extend(m);
        }
    }
    Ok(out)
}

fn str_list(v: Option<&Value>) -> Vec<String> {
    v.and_then(|x| x.as_array())
        .map(|a| {
            a.iter()
                .filter_map(|s| s.as_str().map(String::from))
                .collect()
        })
        .unwrap_or_default()
}

/// The body as plain words: no code blocks, no link targets, no markup characters.
fn body_plain(body: &str) -> String {
    let code = Regex::new(r"(?s)```.*?```").unwrap();
    let link = Regex::new(r"\]\([^)]*\)").unwrap();
    let s = code.replace_all(body, " ");
    let s = link.replace_all(&s, "]");
    s.chars()
        .map(|c| if "#*`>|_[]".contains(c) { ' ' } else { c })
        .collect()
}

/// The first `max` body chunks of about 600 characters, split at paragraphs. Each chunk starts
/// with the skill name, so that the vector keeps the topic of the skill (idea from SkillRouter).
fn body_chunk_texts(name: &str, body: &str, max: usize) -> Vec<String> {
    let plain = body_plain(body);
    let mut out = Vec::new();
    let mut cur = String::new();
    for para in plain.split("\n\n") {
        let p = para.split_whitespace().collect::<Vec<_>>().join(" ");
        if p.len() < 40 {
            continue;
        }
        if !cur.is_empty() && cur.len() + p.len() > 600 {
            out.push(format!("{name}: {cur}"));
            cur.clear();
            if out.len() >= max {
                return out;
            }
        }
        if !cur.is_empty() {
            cur.push(' ');
        }
        cur.push_str(&p);
    }
    if !cur.is_empty() && out.len() < max {
        out.push(format!("{name}: {cur}"));
    }
    out
}

pub fn skill_text(id: &str, desc: &str, when: &str) -> String {
    format!("{}: {} {}", id.replace('-', " "), desc, when)
        .trim()
        .to_string()
}

pub fn build(conn: &mut Connection, emb: &mut Embedder, o: &BuildOpts) -> Result<BuildReport> {
    let t0 = std::time::Instant::now();
    let examples = load_examples(&o.examples)?;
    // SKV_BODY_W: weight of the body text in the rich BM25 field (0 = headings only).
    // SKV_BODY_CHUNKS: number of body chunks to embed as vectors of kind 2 (0 = none).
    let body_w: f64 = std::env::var("SKV_BODY_W")
        .ok()
        .and_then(|v| v.parse().ok())
        .unwrap_or(0.0);
    let body_chunks: usize = std::env::var("SKV_BODY_CHUNKS")
        .ok()
        .and_then(|v| v.parse().ok())
        .unwrap_or(0);
    // list the skill folders: each folder of a corpus root that has a SKILL.md
    let mut found: BTreeMap<String, PathBuf> = BTreeMap::new();
    for root in &o.corpus {
        for e in std::fs::read_dir(root).with_context(|| format!("read {}", root.display()))? {
            let p = e?.path().join("SKILL.md");
            if p.is_file() {
                let id = p
                    .parent()
                    .unwrap()
                    .file_name()
                    .unwrap()
                    .to_string_lossy()
                    .to_string();
                found.entry(id).or_insert(p);
            }
        }
    }
    let old: HashMap<String, String> = {
        let mut st = conn.prepare("SELECT id, hash FROM skills")?;
        st.query_map([], |r| Ok((r.get(0)?, r.get(1)?)))?
            .collect::<Result<_, _>>()?
    };
    let mut rep = BuildReport::default();
    let tx = conn.transaction()?;
    for (id, path) in &found {
        let raw = std::fs::read(path)?;
        let ex = examples.get(id).cloned().unwrap_or(Value::Null);
        // an overlay entry is active only while the original text is the text that it rewrote
        let mut parsed = None;
        let mut active: Option<&OverlayEntry> = None;
        if let Some(e) = o.overlay.get(id) {
            parsed = read_skill(id, path, &raw);
            match &parsed {
                Some(s) if base_hash(&s.description, &s.when_to_use) == e.base => active = Some(e),
                _ => rep.stale.push(id.clone()),
            }
        }
        // The body knobs change the index, so they are part of the hash when one is on.
        // With no active entry and no body knob, the hash is the hash of the versions before
        // the overlay, so an update does not build the full index again.
        let knobs = if body_w > 0.0 || body_chunks > 0 {
            format!("{body_w} {body_chunks}")
        } else {
            String::new()
        };
        let hash = match active {
            Some(e) => sha256(&[
                &raw,
                ex.to_string().as_bytes(),
                serde_json::to_string(e)?.as_bytes(),
                knobs.as_bytes(),
            ]),
            None => sha256(&[&raw, ex.to_string().as_bytes(), knobs.as_bytes()]),
        };
        if active.is_some() {
            rep.overlaid.push(id.clone());
        }
        if old.get(id) == Some(&hash) {
            rep.unchanged += 1;
            continue;
        }
        let Some(s) = parsed.or_else(|| read_skill(id, path, &raw)) else {
            continue;
        };
        let mut exs = str_list(ex.get("examples"));
        let terms = str_list(ex.get("terms"));
        // the search text: the overlay text when an entry is active, else the text of the SKILL.md file
        let (sdesc, swhen) = match active {
            Some(e) => (e.description.as_str(), e.when_to_use.as_str()),
            None => (s.description.as_str(), s.when_to_use.as_str()),
        };
        if let Some(e) = active {
            if exs.is_empty() {
                exs = e.examples.clone();
            }
        }
        let name = s.id.replace('-', " ");
        let desc = format!("{sdesc} {swhen}");
        let heads = s.headings.join(" ");
        let (exj, termj) = (exs.join(" "), terms.join(" "));
        let (base, dl_base) = term_counts(&[(&name, 3.0), (&desc, 1.0), (&heads, 0.5)]);
        let body_txt = if body_w > 0.0 {
            body_plain(&s.body)
        } else {
            String::new()
        };
        let (rich, dl_rich) = term_counts(&[
            (&name, 3.0),
            (&desc, 1.0),
            (&heads, 0.5),
            (&exj, 1.0),
            (&termj, 2.0),
            (&body_txt, body_w),
        ]);
        for t in ["postings", "vectors"] {
            tx.execute(&format!("DELETE FROM {t} WHERE skill = ?1"), [id])?;
        }
        tx.execute("DELETE FROM fts WHERE id = ?1", [id])?;
        tx.execute(
            "INSERT OR REPLACE INTO skills (id, ord, name, description, when_to_use, headings, path, hash, dl_base, dl_rich, indexed_at)
             VALUES (?1, 0, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?9, ?10)",
            params![id, s.name, s.description, s.when_to_use, serde_json::to_string(&s.headings)?, s.path, hash, dl_base, dl_rich, now()],
        )?;
        {
            let mut ins = tx.prepare(
                "INSERT INTO postings (term, skill, tf_base, tf_rich) VALUES (?1, ?2, ?3, ?4)",
            )?;
            for (t, r) in &rich {
                ins.execute(params![t, id, base.get(t).copied().unwrap_or(0.0), r])?;
            }
        }
        tx.execute(
            "INSERT INTO fts (id, name, description, headings, examples, terms) VALUES (?1, ?2, ?3, ?4, ?5, ?6)",
            params![id, name, desc, heads, exj, termj],
        )?;
        let mut texts = vec![skill_text(id, sdesc, swhen)];
        texts.extend(exs.iter().cloned());
        let n_ex = texts.len();
        if body_chunks > 0 {
            texts.extend(body_chunk_texts(&name, &s.body, body_chunks));
        }
        let vecs = emb.embed(&texts, false)?;
        rep.embedded_texts += texts.len();
        {
            let mut ins = tx.prepare(
                "INSERT INTO vectors (skill, kind, seq, text, vec) VALUES (?1, ?2, ?3, ?4, ?5)",
            )?;
            for (n, (t, v)) in texts.iter().zip(vecs.iter()).enumerate() {
                let blob: Vec<u8> = v.iter().flat_map(|x| x.to_le_bytes()).collect();
                let kind = match n {
                    0 => 0,
                    n if n < n_ex => 1,
                    _ => 2,
                };
                ins.execute(params![id, kind, n as i64, t, blob])?;
            }
        }
        if old.contains_key(id) {
            rep.changed.push(id.clone())
        } else {
            rep.added.push(id.clone())
        }
    }
    for id in old.keys().filter(|k| !found.contains_key(*k)) {
        for t in ["postings", "vectors"] {
            tx.execute(&format!("DELETE FROM {t} WHERE skill = ?1"), [id])?;
        }
        tx.execute("DELETE FROM fts WHERE id = ?1", [id])?;
        tx.execute("DELETE FROM skills WHERE id = ?1", [id])?;
        rep.removed.push(id.clone());
    }
    // order: the order file first (the order of the JSON index), then the other ids by name
    let mut ord: Vec<String> = Vec::new();
    if let Some(f) = &o.order {
        for l in std::fs::read_to_string(f)?
            .lines()
            .map(str::trim)
            .filter(|l| !l.is_empty())
        {
            if found.contains_key(l) {
                ord.push(l.to_string());
            }
        }
    }
    for id in found.keys() {
        if !ord.contains(id) {
            ord.push(id.clone());
        }
    }
    for (n, id) in ord.iter().enumerate() {
        tx.execute(
            "UPDATE skills SET ord = ?1 WHERE id = ?2",
            params![n as i64, id],
        )?;
    }
    if let Some(f) = &o.domains {
        let d: Value = serde_json::from_slice(&std::fs::read(f)?)?;
        let core: Vec<String> = str_list(d.get("core"));
        for id in found.keys() {
            let dom = d["domain"].get(id).and_then(|x| x.as_str()).unwrap_or("");
            let tier = if core.contains(id) { "core" } else { "vault" };
            tx.execute(
                "UPDATE skills SET tier = ?1, domain = ?2 WHERE id = ?3",
                params![tier, dom, id],
            )?;
        }
    }
    if let Some(f) = &o.cal {
        tx.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('calibration', ?1)",
            [std::fs::read_to_string(f)?],
        )?;
    }
    if let Some(f) = &o.graph {
        let g: Value = serde_json::from_slice(&std::fs::read(f)?)?;
        tx.execute("DELETE FROM edges", [])?;
        if let Value::Object(m) = g {
            for (src, list) in m {
                for e in list.as_array().into_iter().flatten() {
                    tx.execute(
                        "INSERT INTO edges (src, dst, type, w) VALUES (?1, ?2, ?3, ?4)",
                        params![src, e["dst"].as_str(), e["type"].as_str(), e["w"].as_f64()],
                    )?;
                }
            }
        }
    }
    tx.commit()?;
    rep.skills = found.len();
    rep.ms = t0.elapsed().as_millis();
    Ok(rep)
}

/// The data that the search needs, read from the SQLite file into memory.
pub struct Index {
    pub ids: Vec<String>,
    pub pos: HashMap<String, usize>,
    pub desc: Vec<String>,
    pub path: Vec<String>,
    /// core or vault: not used by the search at this time
    #[allow(dead_code)]
    pub tier: Vec<String>,
    pub dl_base: Vec<f64>,
    pub dl_rich: Vec<f64>,
    pub vec: Vec<f32>,
    pub dim: usize,
    pub owner: Vec<u32>,
    /// 0: the skill text, 1: an example prompt
    #[allow(dead_code)]
    pub kind: Vec<u8>,
    /// true when the skill has example prompts (vectors of kind 1)
    pub has_ex: Vec<bool>,
    pub cal: Value,
    pub conn: Connection,
}

impl Index {
    pub fn load(path: &Path) -> Result<Self> {
        let conn = open(path)?;
        let mut ids = Vec::new();
        let (mut desc, mut paths, mut tier, mut dl_base, mut dl_rich) =
            (vec![], vec![], vec![], vec![], vec![]);
        {
            let mut st = conn.prepare(
                "SELECT id, description, path, coalesce(tier, ''), dl_base, dl_rich FROM skills ORDER BY ord",
            )?;
            let mut rows = st.query([])?;
            while let Some(r) = rows.next()? {
                ids.push(r.get::<_, String>(0)?);
                desc.push(r.get(1)?);
                paths.push(r.get(2)?);
                tier.push(r.get(3)?);
                dl_base.push(r.get(4)?);
                dl_rich.push(r.get(5)?);
            }
        }
        let pos: HashMap<String, usize> = ids
            .iter()
            .enumerate()
            .map(|(n, i)| (i.clone(), n))
            .collect();
        let (mut vec, mut owner, mut kind, mut dim) = (Vec::new(), Vec::new(), Vec::new(), 0);
        {
            let mut st = conn.prepare("SELECT skill, kind, vec FROM vectors")?;
            let mut rows = st.query([])?;
            while let Some(r) = rows.next()? {
                let id: String = r.get(0)?;
                let blob: Vec<u8> = r.get(2)?;
                dim = blob.len() / 4;
                vec.extend(
                    blob.chunks_exact(4)
                        .map(|b| f32::from_le_bytes([b[0], b[1], b[2], b[3]])),
                );
                owner.push(pos[&id] as u32);
                kind.push(r.get::<_, i64>(1)? as u8);
            }
        }
        let mut has_ex = vec![false; ids.len()];
        for (o, k) in owner.iter().zip(kind.iter()) {
            if *k == 1 {
                has_ex[*o as usize] = true;
            }
        }
        let cal: Value = conn
            .query_row(
                "SELECT value FROM meta WHERE key = 'calibration'",
                [],
                |r| r.get::<_, String>(0),
            )
            .ok()
            .and_then(|s| serde_json::from_str(&s).ok())
            .unwrap_or(Value::Null);
        Ok(Self {
            ids,
            pos,
            desc,
            path: paths,
            tier,
            dl_base,
            dl_rich,
            vec,
            dim,
            owner,
            kind,
            has_ex,
            cal,
            conn,
        })
    }
}
