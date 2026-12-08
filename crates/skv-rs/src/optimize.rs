//! The description optimizer: a better search text for a skill, kept only in the index.
//!
//! One run does these steps:
//! 1. Copy the live index and build the copy with no overlay. This is the "before" index.
//! 2. For each skill that was not processed, get test prompts from a model call that sees only
//!    the skill body.
//! 3. Measure the hook route on the "before" index for the test prompts of all skills and for
//!    the prompts that need no skill.
//! 4. For each new skill that has room for a gain, get a rewrite from a second model call.
//! 5. Build an "after" index with the active entries and the new rewrites, and measure again.
//!    Remove each candidate that does not pass the rule, then measure again, until all pass.
//! 6. Write the overlay file, update the live index, and write the audit log and the report.
//!
//! The SKILL.md files never change. The hint text that the model reads never changes.

use crate::db::{self, BuildOpts, Index, Overlay, OverlayEntry};
use crate::embed::Embedder;
use crate::search::{self, Query, RouteCfg};
use anyhow::{Context, Result, anyhow, bail};
use serde_json::{Value, json};
use std::collections::{BTreeMap, BTreeSet};
use std::io::{Read, Write};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicUsize, Ordering};

pub const DEFAULT_LLM_CMD: &str = "claude -p --model {model} --tools \"\" --strict-mcp-config --setting-sources project --no-session-persistence --max-turns 1";

/// The task for the call that writes the test prompts. It gets the skill bodies only.
const BLIND_TASK: &str = r#"You write test prompts for a skill router. A skill is a set of instructions that an AI coding agent loads for one kind of work. Below is the text of {k} skills (key, then the text). You do not see their names or their short descriptions.
For each skill, write {n} prompts that a real user could type to the agent, where this skill is the one that the agent needs. Write {each} of each type:
1. "direct": a clear request for the work of the skill.
2. "paraphrase": the same kind of need, in other words: use no heading word of the skill text.
3. "buried": a long, loose message (40 to 90 words), as from voice dictation, with filler words and one or two other topics. The need is only one part of it.
4. "goal": the user says only the outcome they want, not the method or the tool.
Do not write "use the skill". Vary the subjects. Write in the voice of the user.
Reply with only JSON lines, one object per prompt: {"key": "<key>", "type": "direct|paraphrase|buried|goal", "prompt": "..."}

{skills}
"#;

const KINDS: &[&str] = &["direct", "paraphrase", "buried", "goal"];
/// The number of runs that try a skill again after an error (a failed model call).
const ERROR_TRIES: u64 = 3;

pub struct Opts {
    pub db: PathBuf,
    /// the inputs of the index build (corpus, examples, domains, calibration); its overlay is not used
    pub build: BuildOpts,
    pub overlay: PathBuf,
    pub state: PathBuf,
    pub recipe: PathBuf,
    pub none_prompts: Option<PathBuf>,
    pub llm_cmd: String,
    pub rewrite_model: String,
    pub prompt_model: String,
    pub margin: i64,
    pub per_skill: usize,
    /// the largest number of new skills in one run; 0 is no limit
    pub max: usize,
    pub only: Vec<String>,
    pub again: bool,
    pub dry_run: bool,
    pub keep_index: bool,
    /// the largest number of search steps (one index build each) in one run
    pub search: usize,
    /// take the rewrites from the audit log of this run, with no model call
    pub replay: Option<String>,
    pub jobs: usize,
    pub timeout_s: u64,
    pub route: RouteCfg,
    pub registered: Vec<String>,
}

impl Opts {
    fn build_opts(&self, overlay: Overlay) -> BuildOpts {
        BuildOpts {
            overlay,
            ..self.build.clone()
        }
    }
}

// ------------------------------------------------------------------ time

/// UTC date and time parts of a Unix time.
fn civil(ts: i64) -> (i64, i64, i64, i64, i64, i64) {
    let (days, secs) = (ts.div_euclid(86400), ts.rem_euclid(86400));
    let z = days + 719468;
    let era = z.div_euclid(146097);
    let doe = z.rem_euclid(146097);
    let yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = doy - (153 * mp + 2) / 5 + 1;
    let m = if mp < 10 { mp + 3 } else { mp - 9 };
    let y = yoe + era * 400 + if m <= 2 { 1 } else { 0 };
    (y, m, d, secs / 3600, secs % 3600 / 60, secs % 60)
}

fn iso(ts: i64) -> String {
    let (y, m, d, h, mi, s) = civil(ts);
    format!("{y:04}-{m:02}-{d:02}T{h:02}:{mi:02}:{s:02}Z")
}

fn run_id(ts: i64) -> String {
    let (y, m, d, h, mi, s) = civil(ts);
    format!("{y:04}{m:02}{d:02}-{h:02}{mi:02}{s:02}")
}

/// A run id that no earlier run has. A run that starts in the same second as an earlier run
/// gets the end "-2", then "-3". The caller holds the lock of the state folder.
fn new_run_id(runs: &Path, ts: i64) -> String {
    let base = run_id(ts);
    let mut id = base.clone();
    let mut n = 2;
    while runs.join(&id).exists() {
        id = format!("{base}-{n}");
        n += 1;
    }
    id
}

// ------------------------------------------------------------------ files

fn write_atomic(path: &Path, text: &str) -> Result<()> {
    let tmp = path.with_extension("tmp");
    std::fs::write(&tmp, text).with_context(|| format!("write {}", tmp.display()))?;
    std::fs::rename(&tmp, path).with_context(|| format!("write {}", path.display()))?;
    Ok(())
}

fn read_json(path: &Path) -> Value {
    std::fs::read(path)
        .ok()
        .and_then(|b| serde_json::from_slice(&b).ok())
        .unwrap_or(Value::Null)
}

fn read_jsonl(path: &Path) -> Vec<Value> {
    std::fs::read_to_string(path)
        .map(|s| {
            s.lines()
                .filter_map(|l| serde_json::from_str(l).ok())
                .collect()
        })
        .unwrap_or_default()
}

fn append_line(path: &Path, line: &str) -> Result<()> {
    let mut f = std::fs::OpenOptions::new()
        .create(true)
        .append(true)
        .open(path)
        .with_context(|| format!("open {}", path.display()))?;
    writeln!(f, "{line}")?;
    Ok(())
}

/// The audit log: one JSON line for each event. Lines are only added.
pub struct Audit {
    path: PathBuf,
    run: String,
}

impl Audit {
    pub fn new(state: &Path, run: &str) -> Self {
        Self {
            path: state.join("audit.jsonl"),
            run: run.to_string(),
        }
    }

    /// Add one event. The time, the run and the event name come first in the line.
    pub fn add(&self, event: &str, data: Value) -> Result<()> {
        let mut line = format!(
            "{{\"ts\":{},\"run\":{},\"event\":{}",
            json!(iso(db::now())),
            json!(self.run),
            json!(event)
        );
        if let Value::Object(m) = data {
            // the skill name first, then the other fields
            if let Some(s) = m.get("skill") {
                line.push_str(&format!(",\"skill\":{s}"));
            }
            for (k, v) in &m {
                if k != "skill" {
                    line.push_str(&format!(",{}:{v}", json!(k)));
                }
            }
        }
        line.push('}');
        append_line(&self.path, &line)
    }
}

/// One run at a time. A lock that is older than 3 hours is from a run that stopped.
struct Lock(PathBuf);

impl Lock {
    fn take(path: &Path) -> Result<Self> {
        if let Ok(m) = std::fs::metadata(path) {
            let old = m
                .modified()
                .ok()
                .and_then(|t| t.elapsed().ok())
                .is_some_and(|d| d.as_secs() > 3 * 3600);
            if !old {
                bail!(
                    "a different optimizer run is in progress (lock file {}). Try again later.",
                    path.display()
                );
            }
            let _ = std::fs::remove_file(path);
        }
        std::fs::OpenOptions::new()
            .write(true)
            .create_new(true)
            .open(path)
            .and_then(|mut f| writeln!(f, "{}", std::process::id()))
            .with_context(|| format!("make the lock file {}", path.display()))?;
        Ok(Self(path.to_path_buf()))
    }
}

impl Drop for Lock {
    fn drop(&mut self) {
        let _ = std::fs::remove_file(&self.0);
    }
}

// ------------------------------------------------------------------ model calls

struct Llm<'a> {
    cmd: &'a str,
    cwd: PathBuf,
    log: PathBuf,
    timeout_s: u64,
    calls: AtomicUsize,
}

impl Llm<'_> {
    /// Send `prompt` on standard input to the model command and return its standard output.
    /// The prompt and the answer go to a file in the run folder.
    fn call(&self, model: &str, name: &str, prompt: &str) -> Result<String> {
        self.calls.fetch_add(1, Ordering::Relaxed);
        let cmd = self.cmd.replace("{model}", model);
        let mut child = std::process::Command::new("sh")
            .arg("-c")
            .arg(&cmd)
            .current_dir(&self.cwd)
            .stdin(std::process::Stdio::piped())
            .stdout(std::process::Stdio::piped())
            .stderr(std::process::Stdio::null())
            .spawn()
            .with_context(|| format!("start the model command: {cmd}"))?;
        let mut stdin = child.stdin.take().ok_or_else(|| anyhow!("no stdin"))?;
        let mut stdout = child.stdout.take().ok_or_else(|| anyhow!("no stdout"))?;
        let text = prompt.to_string();
        let writer = std::thread::spawn(move || {
            let _ = stdin.write_all(text.as_bytes());
        });
        let reader = std::thread::spawn(move || {
            let mut out = String::new();
            let _ = stdout.read_to_string(&mut out);
            out
        });
        let t0 = std::time::Instant::now();
        let status = loop {
            if let Some(st) = child.try_wait()? {
                break Some(st);
            }
            if t0.elapsed().as_secs() > self.timeout_s {
                let _ = child.kill();
                let _ = child.wait();
                break None;
            }
            std::thread::sleep(std::time::Duration::from_millis(50));
        };
        let _ = writer.join();
        let out = reader.join().unwrap_or_default();
        let note = match status {
            Some(st) if st.success() => "ok".to_string(),
            Some(st) => format!("exit {st}"),
            None => format!("no answer in {} seconds", self.timeout_s),
        };
        let _ = std::fs::write(
            self.log.join(format!("{name}.txt")),
            format!(
                "MODEL: {model}\nRESULT: {note}\n\n=== PROMPT ===\n{prompt}\n\n=== ANSWER ===\n{out}\n"
            ),
        );
        if note != "ok" {
            bail!("the model command gave {note}");
        }
        Ok(out)
    }
}

/// The JSON objects in a model answer: one for each line, or one for the full text.
fn parse_objects(text: &str) -> Vec<Value> {
    let cut = |t: &str| -> Option<Value> {
        let (a, b) = (t.find('{')?, t.rfind('}')?);
        if b < a {
            return None;
        }
        serde_json::from_str::<Value>(&t[a..=b])
            .ok()
            .filter(Value::is_object)
    };
    let rows: Vec<Value> = text.lines().filter_map(cut).collect();
    if rows.is_empty() {
        return cut(text).into_iter().collect();
    }
    rows
}

/// Do `f` for each item with `jobs` threads. The results are in the order of the items.
fn par_map<T: Sync, R: Send>(items: &[T], jobs: usize, f: impl Fn(&T) -> R + Sync) -> Vec<R> {
    let next = AtomicUsize::new(0);
    let out = std::sync::Mutex::new(Vec::new());
    std::thread::scope(|s| {
        for _ in 0..jobs.max(1).min(items.len().max(1)) {
            s.spawn(|| {
                loop {
                    let n = next.fetch_add(1, Ordering::Relaxed);
                    if n >= items.len() {
                        break;
                    }
                    let r = f(&items[n]);
                    out.lock().unwrap().push((n, r));
                }
            });
        }
    });
    let mut v = out.into_inner().unwrap();
    v.sort_by_key(|(n, _)| *n);
    v.into_iter().map(|(_, r)| r).collect()
}

// ------------------------------------------------------------------ data of a run

struct SkillRow {
    description: String,
    when_to_use: String,
    path: String,
    base: String,
}

/// One test prompt. `skill` is empty for a prompt that needs no skill.
struct Test {
    skill: String,
    kind: String,
    prompt: String,
}

/// The route of one prompt: the sure tier, the gray tier, and the length of the hint text.
#[derive(Clone)]
struct Routed {
    sure: Vec<String>,
    gray: Vec<String>,
    chars: usize,
}

fn measure(ix: &Index, qs: &[Query], o: &Opts) -> Result<Vec<Routed>> {
    qs.iter()
        .map(|q| {
            let (sure, weak) = search::route(ix, q, &o.route)?;
            let chars = search::hint_text(ix, &sure, &weak, &o.registered, &o.route.hint).len();
            let ids = |v: Vec<search::Scored>| v.into_iter().map(|(i, _)| i).collect();
            Ok(Routed {
                sure: ids(sure),
                gray: ids(weak),
                chars,
            })
        })
        .collect()
}

/// Totals of one measurement, for the log and the report.
fn summary(tests: &[Test], m: &[Routed]) -> Value {
    let (mut n, mut sure, mut any, mut none_n, mut none_hints, mut chars) = (0, 0, 0, 0, 0, 0);
    for (t, r) in tests.iter().zip(m) {
        chars += r.chars;
        if t.skill.is_empty() {
            none_n += 1;
            none_hints += r.sure.len();
        } else {
            n += 1;
            let s = r.sure.contains(&t.skill);
            sure += s as i64;
            any += (s || r.gray.contains(&t.skill)) as i64;
        }
    }
    let pct = |a: i64, b: i64| {
        if b == 0 {
            0.0
        } else {
            (1000.0 * a as f64 / b as f64).round() / 10.0
        }
    };
    json!({
        "skill_prompts": n,
        "sure_hits": sure,
        "sure_recall_pct": pct(sure, n),
        "sure_or_gray_hits": any,
        "sure_or_gray_recall_pct": pct(any, n),
        "none_prompts": none_n,
        "none_prompt_hints": none_hints,
        "hint_tokens_estimate": chars / 4,
    })
}

fn write_routes(path: &Path, tests: &[Test], m: &[Routed]) -> Result<()> {
    let mut out = String::new();
    for (n, (t, r)) in tests.iter().zip(m).enumerate() {
        out.push_str(
            &json!({"n": n, "skill": t.skill, "type": t.kind, "sure": r.sure, "gray": r.gray, "prompt": t.prompt})
                .to_string(),
        );
        out.push('\n');
    }
    std::fs::write(path, out)?;
    Ok(())
}

/// The numbers of one candidate rewrite.
#[derive(Default, Clone, serde::Serialize)]
struct Metric {
    /// test prompts of this skill
    prompts: i64,
    /// sure hints on these prompts with no overlay, and with the candidates
    before: i64,
    after: i64,
    gain: i64,
    any_before: i64,
    any_after: i64,
    /// prompts of a different skill where that skill lost its hint and this skill got a new hint
    stolen: i64,
    stolen_from: Vec<String>,
    /// new hints on prompts that need no skill
    false_none: i64,
    /// new hints on prompts of a different skill
    false_other: i64,
}

impl Metric {
    /// The reason why this candidate does not pass, or None.
    fn fails(&self, margin: i64) -> Option<String> {
        if self.stolen > 0 {
            let mut from = self.stolen_from.clone();
            from.sort();
            from.dedup();
            return Some(format!(
                "took {} hint(s) from: {}",
                self.stolen,
                from.join(", ")
            ));
        }
        if self.false_none > 0 {
            return Some(format!(
                "{} new hint(s) on prompts that need no skill",
                self.false_none
            ));
        }
        if self.gain < margin {
            return Some(format!(
                "gain {} is less than the margin {} ({} of {} hints before, {} after)",
                self.gain, margin, self.before, self.prompts, self.after
            ));
        }
        if self.false_other * 2 > self.gain {
            return Some(format!(
                "{} new hint(s) on prompts of other skills, more than half of the gain {}",
                self.false_other, self.gain
            ));
        }
        None
    }
}

fn metrics(
    tests: &[Test],
    m0: &[Routed],
    m1: &[Routed],
    cands: &Overlay,
) -> BTreeMap<String, Metric> {
    let mut out: BTreeMap<String, Metric> = cands
        .keys()
        .map(|k| (k.clone(), Metric::default()))
        .collect();
    for ((t, a), b) in tests.iter().zip(m0).zip(m1) {
        let gold = &t.skill;
        let lost = !gold.is_empty() && a.sure.contains(gold) && !b.sure.contains(gold);
        if let Some(k) = out.get_mut(gold) {
            k.prompts += 1;
            k.before += a.sure.contains(gold) as i64;
            k.after += b.sure.contains(gold) as i64;
            k.any_before += (a.sure.contains(gold) || a.gray.contains(gold)) as i64;
            k.any_after += (b.sure.contains(gold) || b.gray.contains(gold)) as i64;
        }
        for s in b.sure.iter().filter(|s| !a.sure.contains(s) && *s != gold) {
            let Some(k) = out.get_mut(s) else { continue };
            if gold.is_empty() {
                k.false_none += 1;
            } else {
                k.false_other += 1;
                if lost {
                    k.stolen += 1;
                    k.stolen_from.push(gold.clone());
                }
            }
        }
    }
    for k in out.values_mut() {
        k.gain = k.after - k.before;
    }
    out
}

/// The skills that have fewer sure hints than before, and true if the prompts that need no skill
/// have more hints than before.
fn losses<'a>(tests: &'a [Test], m0: &[Routed], m1: &[Routed]) -> (BTreeSet<&'a str>, bool) {
    let mut hits: BTreeMap<&str, (i64, i64)> = BTreeMap::new();
    let (mut none0, mut none1) = (0, 0);
    for ((t, a), b) in tests.iter().zip(m0).zip(m1) {
        if t.skill.is_empty() {
            none0 += a.sure.len();
            none1 += b.sure.len();
        } else {
            let e = hits.entry(t.skill.as_str()).or_default();
            e.0 += a.sure.contains(&t.skill) as i64;
            e.1 += b.sure.contains(&t.skill) as i64;
        }
    }
    let worse = hits
        .iter()
        .filter(|(_, (a, b))| b < a)
        .map(|(k, _)| *k)
        .collect();
    (worse, none1 > none0)
}

/// The loss as text for the audit log, or None when the guard finds no loss.
fn loss_text(tests: &[Test], m0: &[Routed], m1: &[Routed]) -> Option<String> {
    let (worse, none_more) = losses(tests, m0, m1);
    let mut parts = vec![];
    if !worse.is_empty() {
        parts.push(format!(
            "the skill {} lost a hint",
            worse.iter().copied().collect::<Vec<_>>().join(", ")
        ));
    }
    if none_more {
        parts.push("the prompts that need no skill got more hints".to_string());
    }
    (!parts.is_empty()).then(|| parts.join(", and "))
}

/// The guard after the rule: no skill has fewer hints than before, and the prompts that need no
/// skill have no more hints than before. Returns the candidates that clearly cause a loss, each
/// with its reason. If the list is empty but `loss_text` finds a loss, the cause is not clear, and
/// the caller does the search (one candidate for each step).
fn guard(
    tests: &[Test],
    m0: &[Routed],
    m1: &[Routed],
    met: &BTreeMap<String, Metric>,
) -> Vec<(String, String)> {
    let (worse, none_more) = losses(tests, m0, m1);
    if worse.is_empty() && !none_more {
        return vec![];
    }
    let mut out: BTreeMap<String, String> = BTreeMap::new();
    for ((t, a), b) in tests.iter().zip(m0).zip(m1) {
        let gold = t.skill.as_str();
        let is_lost =
            worse.contains(gold) && a.sure.contains(&t.skill) && !b.sure.contains(&t.skill);
        let is_none_more = gold.is_empty() && b.sure.len() > a.sure.len();
        if !is_lost && !is_none_more {
            continue;
        }
        for s in b.sure.iter().chain(b.gray.iter()) {
            if s != gold && met.contains_key(s) && !a.sure.contains(s) && !a.gray.contains(s) {
                let why = if is_lost {
                    format!(
                        "guard: the skill {gold} lost a hint and this skill got a new place on that prompt"
                    )
                } else {
                    "guard: a new place on a prompt that needs no skill".to_string()
                };
                out.entry(s.clone()).or_insert(why);
            }
        }
    }
    out.into_iter().collect()
}

/// One step of the search: the reason why the set with the new candidate `id` does not pass, or None.
fn trial_fails(
    tests: &[Test],
    m0: &[Routed],
    mt: &[Routed],
    met: &BTreeMap<String, Metric>,
    id: &str,
    margin: i64,
) -> Option<String> {
    if let Some(w) = met.get(id).and_then(|k| k.fails(margin)) {
        return Some(w);
    }
    for (other, k) in met {
        if let Some(w) = k.fails(margin) {
            return Some(format!(
                "with this rewrite, the rewrite of {other} does not pass: {w}"
            ));
        }
    }
    loss_text(tests, m0, mt).map(|what| format!("guard: {what} when this rewrite is added"))
}

// ------------------------------------------------------------------ state

fn state_path(state: &Path) -> PathBuf {
    state.join("state.json")
}

fn load_state(state: &Path) -> BTreeMap<String, Value> {
    match read_json(&state_path(state)) {
        Value::Object(m) => m.into_iter().collect(),
        _ => BTreeMap::new(),
    }
}

fn save_state(state: &Path, s: &BTreeMap<String, Value>) -> Result<()> {
    write_atomic(&state_path(state), &serde_json::to_string_pretty(s)?)
}

fn save_overlay(path: &Path, o: &Overlay) -> Result<()> {
    if let Some(d) = path.parent() {
        std::fs::create_dir_all(d)?;
    }
    write_atomic(path, &serde_json::to_string_pretty(o)?)
}

fn load_tests(state: &Path) -> Vec<Test> {
    read_jsonl(&state.join("prompts.jsonl"))
        .into_iter()
        .filter_map(|r| {
            Some(Test {
                skill: r["skill"].as_str()?.to_string(),
                kind: r["type"].as_str().unwrap_or("").to_string(),
                prompt: r["prompt"].as_str()?.to_string(),
            })
        })
        .collect()
}

fn skills_of(ix: &Index) -> Result<BTreeMap<String, SkillRow>> {
    let mut st = ix
        .conn
        .prepare("SELECT id, description, coalesce(when_to_use, ''), path FROM skills")?;
    let rows = st.query_map([], |r| {
        Ok((
            r.get::<_, String>(0)?,
            r.get::<_, String>(1)?,
            r.get::<_, String>(2)?,
            r.get::<_, String>(3)?,
        ))
    })?;
    let mut out = BTreeMap::new();
    for r in rows {
        let (id, description, when_to_use, path) = r?;
        out.insert(
            id,
            SkillRow {
                base: db::base_hash(&description, &when_to_use),
                description,
                when_to_use,
                path,
            },
        );
    }
    Ok(out)
}

fn body_of(id: &str, path: &str) -> String {
    let p = Path::new(path);
    std::fs::read(p)
        .ok()
        .and_then(|raw| db::read_skill(id, p, &raw))
        .map(|s| s.body)
        .unwrap_or_default()
}

fn cut(text: &str, limit: usize) -> String {
    text.chars().take(limit).collect()
}

fn clean(text: &str) -> String {
    text.split_whitespace().collect::<Vec<_>>().join(" ")
}

// ------------------------------------------------------------------ the run

/// Get test prompts for the skills in `need` from a call that sees only the skill bodies.
/// Returns the number of prompts that each skill got.
fn make_tests(
    o: &Opts,
    llm: &Llm,
    audit: &Audit,
    skills: &BTreeMap<String, SkillRow>,
    need: &[String],
) -> Result<BTreeMap<String, usize>> {
    let each = (o.per_skill / KINDS.len()).max(1);
    let ask = |ids: &[String], name: &str| -> Vec<(String, String, String)> {
        let keys: Vec<(String, &String)> = ids
            .iter()
            .enumerate()
            .map(|(n, id)| (format!("K{}", n + 1), id))
            .collect();
        let text = keys
            .iter()
            .map(|(k, id)| {
                format!(
                    "=== {k} ===\n{}",
                    cut(&body_of(id, &skills[*id].path), 4500)
                )
            })
            .collect::<Vec<_>>()
            .join("\n\n");
        let prompt = BLIND_TASK
            .replace("{k}", &keys.len().to_string())
            .replace("{n}", &(each * KINDS.len()).to_string())
            .replace("{each}", &each.to_string())
            .replace("{skills}", &text);
        let Ok(answer) = llm.call(&o.prompt_model, name, &prompt) else {
            return vec![];
        };
        parse_objects(&answer)
            .into_iter()
            .filter_map(|r| {
                let id = keys
                    .iter()
                    .find(|(k, _)| Some(k.as_str()) == r["key"].as_str())?
                    .1;
                let kind = r["type"].as_str().filter(|k| KINDS.contains(k))?;
                let p = clean(r["prompt"].as_str()?);
                (p.chars().count() > 8).then(|| (id.clone(), kind.to_string(), p))
            })
            .collect()
    };
    let batches: Vec<Vec<String>> = need.chunks(3).map(|c| c.to_vec()).collect();
    let numbered: Vec<(usize, &Vec<String>)> = batches.iter().enumerate().collect();
    let mut rows: Vec<(String, String, String)> = par_map(&numbered, o.jobs, |(n, ids)| {
        ask(ids, &format!("prompts-{:03}", n + 1))
    })
    .into_iter()
    .flatten()
    .collect();
    // one more try, alone, for a skill that got too few prompts
    let count =
        |rows: &[(String, String, String)], id: &String| rows.iter().filter(|r| &r.0 == id).count();
    let again: Vec<String> = need
        .iter()
        .filter(|id| count(&rows, id) < o.per_skill.min(4))
        .cloned()
        .collect();
    if !again.is_empty() {
        rows.retain(|r| !again.contains(&r.0));
        let extra = par_map(&again, o.jobs, |id| {
            ask(std::slice::from_ref(id), &format!("prompts-again-{id}"))
        });
        rows.extend(extra.into_iter().flatten());
    }
    let mut got = BTreeMap::new();
    let store = o.state.join("prompts.jsonl");
    for id in need {
        let mine: Vec<&(String, String, String)> = rows
            .iter()
            .filter(|r| &r.0 == id)
            .take(o.per_skill)
            .collect();
        got.insert(id.clone(), mine.len());
        if mine.len() < o.per_skill.min(4) {
            continue;
        }
        let body_sha = db::sha256(&[body_of(id, &skills[id].path).as_bytes()]);
        for (_, kind, p) in &mine {
            append_line(
                &store,
                &json!({"skill": id, "type": kind, "prompt": p, "body_sha": body_sha, "model": o.prompt_model, "at": iso(db::now())})
                    .to_string(),
            )?;
        }
        audit.add(
            "prompts",
            json!({"skill": id, "count": mine.len(), "model": o.prompt_model,
                "source": "a separate model call that got only the skill body"}),
        )?;
    }
    Ok(got)
}

/// Get one rewrite from the model. The answer must obey the limits of the recipe.
fn rewrite_one(
    o: &Opts,
    llm: &Llm,
    recipe: &str,
    id: &str,
    row: &SkillRow,
) -> Result<(String, String, Vec<String>)> {
    let desc = clean(&format!("{} {}", row.description, row.when_to_use));
    let prompt = recipe
        .replace("{id}", id)
        .replace("{desc}", &desc)
        .replace("{body}", &cut(&body_of(id, &row.path), 6000));
    let mut last = anyhow!("no answer");
    for attempt in 1..=2 {
        let answer = match llm.call(
            &o.rewrite_model,
            &format!("rewrite-{id}-{attempt}"),
            &prompt,
        ) {
            Ok(a) => a,
            Err(e) => {
                last = e;
                continue;
            }
        };
        for r in parse_objects(&answer) {
            let d = clean(r["description"].as_str().unwrap_or(""));
            let w = clean(r["when_to_use"].as_str().unwrap_or(""));
            let ex: Vec<String> = r["examples"]
                .as_array()
                .map(|a| {
                    a.iter()
                        .filter_map(|x| x.as_str().map(clean))
                        .filter(|x| x.chars().count() > 8 && x.chars().count() <= 400)
                        .take(10)
                        .collect()
                })
                .unwrap_or_default();
            let (dn, wn) = (d.chars().count(), w.chars().count());
            if !(20..=320).contains(&dn) {
                last = anyhow!("the description has {dn} characters (permitted: 20 to 320)");
            } else if wn > 480 {
                last = anyhow!("the when_to_use text has {wn} characters (permitted: 480 or less)");
            } else if d == clean(&row.description) && w == clean(&row.when_to_use) && ex.is_empty()
            {
                last = anyhow!("the rewrite is equal to the original text");
            } else {
                return Ok((d, w, ex));
            }
        }
    }
    Err(last)
}

pub fn run(o: &Opts, emb: &mut Embedder) -> Result<Value> {
    if !o.db.is_file() {
        bail!(
            "the index file {} does not exist. Build the index first.",
            o.db.display()
        );
    }
    std::fs::create_dir_all(o.state.join("runs"))?;
    let _lock = Lock::take(&o.state.join("lock"))?;
    let run = new_run_id(&o.state.join("runs"), db::now());
    let dir = o.state.join("runs").join(&run);
    std::fs::create_dir_all(dir.join("llm"))?;
    let audit = Audit::new(&o.state, &run);
    let recipe = std::fs::read_to_string(&o.recipe)
        .with_context(|| format!("read the recipe file {}", o.recipe.display()))?;
    let recipe_id = format!(
        "{}@{}",
        o.recipe
            .file_stem()
            .map(|s| s.to_string_lossy().to_string())
            .unwrap_or_default(),
        &db::sha256(&[recipe.as_bytes()])[..8]
    );
    audit.add(
        "run_start",
        json!({"recipe": recipe_id, "rewrite_model": o.rewrite_model, "prompt_model": o.prompt_model,
            "margin": o.margin, "prompts_per_skill": o.per_skill, "max_new_skills": o.max,
            "dry_run": o.dry_run, "route": o.route, "index": o.db,
            "search_limit": o.search, "replay_of": o.replay}),
    )?;
    let llm = Llm {
        cmd: &o.llm_cmd,
        cwd: dir.join("llm"),
        log: dir.join("llm"),
        timeout_s: o.timeout_s,
        calls: AtomicUsize::new(0),
    };

    // 1. the "before" index: a copy of the live index, built with no overlay
    let before_db = dir.join("before.sqlite");
    let after_db = dir.join("after.sqlite");
    db::open(&o.db)?.execute("VACUUM INTO ?1", [before_db.to_string_lossy()])?;
    db::build(
        &mut db::open(&before_db)?,
        emb,
        &o.build_opts(Overlay::new()),
    )?;
    let ix0 = Index::load(&before_db)?;
    let skills = skills_of(&ix0)?;

    // 2. the active entries. An entry is stale when its skill is gone or the original text changed.
    let mut state = load_state(&o.state);
    let mut active = db::load_overlay(&o.overlay)?;
    for (id, e) in active.clone() {
        let why = match skills.get(&id) {
            None => "the skill is not in the index",
            Some(s) if s.base != e.base => "the original description changed after the rewrite",
            _ => continue,
        };
        active.remove(&id);
        state.remove(&id);
        audit.add("stale", json!({"skill": id, "reason": why, "removed": e}))?;
    }

    // 3. the new skills of this run
    let mut targets: Vec<String> = skills
        .iter()
        .filter(|(id, _)| o.only.is_empty() || o.only.contains(id))
        .filter(|(id, s)| {
            // A skill with an error (for example a model call that failed) gets a new try in
            // the subsequent runs, ERROR_TRIES times at most.
            let st = state.get(*id);
            o.again
                || st.and_then(|v| v["base"].as_str()) != Some(&s.base)
                || st.is_some_and(|v| {
                    v["status"] == "error" && v["tries"].as_u64().unwrap_or(1) < ERROR_TRIES
                })
        })
        .map(|(id, _)| id.clone())
        .collect();
    if o.max > 0 {
        targets.truncate(o.max);
    }
    let new_skills = targets.len();
    for id in &targets {
        if let Some(e) = active.remove(id) {
            audit.add(
                "replace",
                json!({"skill": id, "reason": "the run got the flag --again", "removed": e}),
            )?;
        }
    }

    // 4. test prompts for the skills that have none
    let mut tests = load_tests(&o.state);
    let have = |tests: &[Test], id: &String| tests.iter().filter(|t| &t.skill == id).count();
    let need: Vec<String> = targets
        .iter()
        .filter(|id| have(&tests, id) < o.per_skill.min(4))
        .cloned()
        .collect();
    let mut errors: BTreeMap<String, String> = BTreeMap::new();
    if !need.is_empty() {
        let got = make_tests(o, &llm, &audit, &skills, &need)?;
        tests = load_tests(&o.state);
        for id in &need {
            if have(&tests, id) < o.per_skill.min(4) {
                errors.insert(
                    id.clone(),
                    format!(
                        "the model gave {} usable test prompts",
                        got.get(id).copied().unwrap_or(0)
                    ),
                );
            }
        }
    }
    targets.retain(|id| !errors.contains_key(id));
    tests.retain(|t| skills.contains_key(&t.skill));
    if let Some(f) = &o.none_prompts {
        for l in std::fs::read_to_string(f)
            .with_context(|| format!("read {}", f.display()))?
            .lines()
            .map(str::trim)
            .filter(|l| !l.is_empty() && !l.starts_with('#'))
        {
            tests.push(Test {
                skill: String::new(),
                kind: "none".into(),
                prompt: l.to_string(),
            });
        }
    }

    // 5. measure the "before" index
    let no_model = o.route.mode == "bm25";
    let mut queries = Vec::with_capacity(tests.len());
    for t in &tests {
        queries.push(Query::new(
            if no_model { None } else { Some(&mut *emb) },
            &t.prompt,
        )?);
    }
    let m0 = measure(&ix0, &queries, o)?;
    write_routes(&dir.join("before.jsonl"), &tests, &m0)?;
    let sum0 = summary(&tests, &m0);
    audit.add(
        "measure",
        json!({"index": "before (no overlay)", "skills": skills.len(), "result": sum0}),
    )?;

    // 6. rewrites, only for the skills that have room for the margin
    let mut skipped: BTreeMap<String, String> = BTreeMap::new();
    let mut todo = vec![];
    for id in &targets {
        let (mut n, mut hit) = (0i64, 0i64);
        for (t, r) in tests.iter().zip(&m0) {
            if &t.skill == id {
                n += 1;
                hit += r.sure.contains(id) as i64;
            }
        }
        if n - hit < o.margin {
            let why = format!(
                "no room for the margin {}: {hit} of {n} hints before the rewrite",
                o.margin
            );
            audit.add(
                "decision",
                json!({"skill": id, "decision": "skip", "reason": why, "before": hit, "prompts": n}),
            )?;
            skipped.insert(id.clone(), why);
        } else {
            todo.push(id.clone());
        }
    }
    // With --replay RUN, the rewrites come from the audit log of that run. This lets a person
    // compare two rules or two margins on the same model answers. A skill that has no rewrite in
    // that run gets a model call.
    let mut old_answers: BTreeMap<String, (String, String, Vec<String>)> = BTreeMap::new();
    if let Some(from) = &o.replay {
        for v in read_jsonl(&o.state.join("audit.jsonl")) {
            if v["event"] == "rewrite" && v["run"] == from.as_str() {
                let text = |k: &str| v["new"][k].as_str().unwrap_or("").to_string();
                let examples = v["new"]["examples"]
                    .as_array()
                    .map(|a| {
                        a.iter()
                            .filter_map(|x| x.as_str().map(String::from))
                            .collect()
                    })
                    .unwrap_or_default();
                old_answers.insert(
                    v["skill"].as_str().unwrap_or("").to_string(),
                    (text("description"), text("when_to_use"), examples),
                );
            }
        }
        if old_answers.is_empty() {
            bail!("the audit log has no rewrite of the run {from}");
        }
    }
    let answers = par_map(&todo, o.jobs, |id| match old_answers.get(id) {
        Some(a) => Ok(a.clone()),
        None => rewrite_one(o, &llm, &recipe, id, &skills[id]),
    });
    let mut cands = active.clone();
    for (id, a) in todo.iter().zip(answers) {
        let s = &skills[id];
        match a {
            Ok((description, when_to_use, examples)) => {
                let e = OverlayEntry {
                    description,
                    when_to_use,
                    examples,
                    base: s.base.clone(),
                    recipe: recipe_id.clone(),
                    run: run.clone(),
                };
                audit.add(
                    "rewrite",
                    json!({"skill": id, "recipe": recipe_id, "model": o.rewrite_model,
                        "old": {"description": s.description, "when_to_use": s.when_to_use},
                        "new": {"description": e.description, "when_to_use": e.when_to_use, "examples": e.examples},
                        "has_example_prompts": ix0.pos.get(id).is_some_and(|&i| ix0.has_ex[i]),
                        "replay_of": o.replay.as_ref().filter(|_| old_answers.contains_key(id))}),
                )?;
                cands.insert(id.clone(), e);
            }
            Err(e) => {
                errors.insert(id.clone(), format!("rewrite: {e:#}"));
            }
        }
    }
    for (id, why) in &errors {
        audit.add("error", json!({"skill": id, "reason": why}))?;
    }

    // 7. rounds: build the "after" index, measure, remove each candidate that does not pass
    let mut rejected: BTreeMap<String, (String, Metric, usize)> = BTreeMap::new();
    let mut m1 = m0.clone();
    let mut met: BTreeMap<String, Metric> = BTreeMap::new();
    let mut round = 0;
    let mut search: Option<String> = None;
    if !cands.is_empty() {
        ix0.conn
            .execute("VACUUM INTO ?1", [after_db.to_string_lossy()])?;
    }
    while !cands.is_empty() {
        round += 1;
        db::build(&mut db::open(&after_db)?, emb, &o.build_opts(cands.clone()))?;
        let ix1 = Index::load(&after_db)?;
        m1 = measure(&ix1, &queries, o)?;
        met = metrics(&tests, &m0, &m1, &cands);
        let mut out: Vec<(String, String)> = met
            .iter()
            .filter_map(|(id, k)| k.fails(o.margin).map(|why| (id.clone(), why)))
            .collect();
        let rule_ok = out.is_empty();
        if rule_ok {
            out = guard(&tests, &m0, &m1, &met);
        }
        let loss = loss_text(&tests, &m0, &m1);
        // The search starts when the guard finds a loss with no clear cause, or after 8 rounds.
        if (rule_ok && out.is_empty() && loss.is_some()) || (!out.is_empty() && round >= 8) {
            search = Some(
                loss.clone()
                    .unwrap_or_else(|| "no stable set after 8 rounds".to_string()),
            );
            out.clear();
        }
        audit.add(
            "round",
            json!({"round": round, "candidates": cands.len(),
                "removed": out.iter().map(|(id, _)| id.clone()).collect::<Vec<_>>(),
                "guard_loss": loss, "search_starts": search.is_some(),
                "result": summary(&tests, &m1)}),
        )?;
        if out.is_empty() {
            break;
        }
        for (id, why) in out {
            cands.remove(&id);
            rejected.insert(
                id.clone(),
                (why, met.get(&id).cloned().unwrap_or_default(), round),
            );
        }
        if cands.is_empty() {
            m1 = m0.clone();
            met.clear();
        }
    }

    // 7b. search: the full set has a loss with no clear cause. Add the candidates one at a time,
    // rewrites that are active first, then the largest gain first. Keep a candidate only if the
    // rule passes for each kept rewrite and the guard finds no loss. Thus one bad candidate does
    // not remove the others.
    let mut search_steps = 0;
    if let Some(why_search) = &search {
        let mut order: Vec<String> = cands.keys().cloned().collect();
        order.sort_by_key(|id| {
            (
                !active.contains_key(id),
                -met.get(id).map(|k| k.gain).unwrap_or(0),
                id.clone(),
            )
        });
        let first = met.clone();
        let mut kept = Overlay::new();
        (m1, met) = (m0.clone(), BTreeMap::new());
        let mut last_ok = true;
        for id in &order {
            if search_steps >= o.search {
                let why = format!(
                    "not measured alone: the search has a limit of {} steps for one run",
                    o.search
                );
                rejected.insert(
                    id.clone(),
                    (why, first.get(id).cloned().unwrap_or_default(), round),
                );
                continue;
            }
            search_steps += 1;
            let mut trial = kept.clone();
            trial.insert(id.clone(), cands[id].clone());
            db::build(&mut db::open(&after_db)?, emb, &o.build_opts(trial.clone()))?;
            let mt = measure(&Index::load(&after_db)?, &queries, o)?;
            let k = metrics(&tests, &m0, &mt, &trial);
            let why = trial_fails(&tests, &m0, &mt, &k, id, o.margin);
            audit.add(
                "search",
                json!({"step": search_steps, "skill": id, "accepted": why.is_none(), "reason": why,
                    "cause_of_search": why_search, "set_size": trial.len(), "metrics": k.get(id),
                    "result": summary(&tests, &mt)}),
            )?;
            last_ok = why.is_none();
            match why {
                None => (kept, m1, met) = (trial, mt, k),
                Some(w) => {
                    rejected.insert(
                        id.clone(),
                        (w, k.get(id).cloned().unwrap_or_default(), round),
                    );
                }
            }
        }
        if !last_ok {
            // the measurement index must have only the kept rewrites
            db::build(&mut db::open(&after_db)?, emb, &o.build_opts(kept.clone()))?;
        }
        cands = kept;
    }
    write_routes(&dir.join("after.jsonl"), &tests, &m1)?;
    let sum1 = summary(&tests, &m1);

    // 8. decisions
    let (mut kept, mut kept_active, mut reverted, mut refused) = (vec![], vec![], vec![], vec![]);
    for (id, k) in &met {
        let was_active = active.contains_key(id);
        let decision = if was_active { "keep_active" } else { "keep" };
        audit.add(
            "decision",
            json!({"skill": id, "decision": decision,
                "reason": format!("gain {} with the margin {}, no hint taken from another skill", k.gain, o.margin),
                "round": round, "metrics": k}),
        )?;
        if was_active {
            &mut kept_active
        } else {
            &mut kept
        }
        .push(id.clone());
    }
    for (id, (why, k, r)) in &rejected {
        let was_active = active.contains_key(id);
        let decision = if was_active { "revert" } else { "reject" };
        audit.add(
            "decision",
            json!({"skill": id, "decision": decision, "reason": why, "round": r, "metrics": k}),
        )?;
        if was_active {
            &mut reverted
        } else {
            &mut refused
        }
        .push(id.clone());
    }

    // 9. apply
    if !o.dry_run {
        save_overlay(&o.overlay, &cands)?;
        let rep = db::build(&mut db::open(&o.db)?, emb, &o.build_opts(cands.clone()))?;
        let applied =
            json!({"index_rows_changed": rep.changed.len(), "overlaid": rep.overlaid.len()});
        let at = iso(db::now());
        let tries: Vec<(String, u64)> = errors
            .iter()
            .map(|(id, _)| {
                let old = state
                    .get(id)
                    .filter(|v| v["status"] == "error" && v["base"] == skills[id].base.as_str())
                    .map_or(0, |v| v["tries"].as_u64().unwrap_or(1));
                (id.clone(), old + 1)
            })
            .collect();
        let mut put = |id: &String, status: &str, why: &str| {
            state.insert(
                id.clone(),
                json!({"base": skills[id].base, "status": status, "reason": why, "run": run, "at": at}),
            );
        };
        for id in &kept {
            put(id, "kept", "");
        }
        for id in &refused {
            put(id, "rejected", &rejected[id].0);
        }
        for id in &reverted {
            put(id, "reverted", &rejected[id].0);
        }
        for (id, why) in &skipped {
            put(id, "no_room", why);
        }
        for (id, why) in &errors {
            put(id, "error", why);
        }
        for (id, n) in tries {
            if let Some(v) = state.get_mut(&id) {
                v["tries"] = json!(n);
            }
        }
        save_state(&o.state, &state)?;
        audit.add(
            "apply",
            json!({"overlay_entries": cands.len(), "overlay_file": o.overlay, "index": applied}),
        )?;
    }
    if !o.keep_index {
        for f in [&before_db, &after_db] {
            for ext in ["", "-wal", "-shm"] {
                let _ = std::fs::remove_file(format!("{}{ext}", f.display()));
            }
        }
    }

    let result = json!({
        "run": run,
        "dry_run": o.dry_run,
        "recipe": recipe_id,
        "skills": skills.len(),
        "new_skills": new_skills,
        "kept": kept,
        "kept_active": kept_active,
        "reverted": reverted,
        "rejected": refused,
        "skipped": skipped.keys().collect::<Vec<_>>(),
        "errors": errors,
        "rounds": round,
        "search_steps": search_steps,
        "replay": o.replay,
        "model_calls": llm.calls.load(Ordering::Relaxed),
        "before": sum0,
        "after": sum1,
        "overlay_entries": cands.len(),
        "report": dir.join("report.md"),
    });
    std::fs::write(
        dir.join("report.md"),
        report(&result, &skills, &cands, &met, &rejected, &skipped),
    )?;
    write_atomic(
        &dir.join("result.json"),
        &serde_json::to_string_pretty(&result)?,
    )?;
    audit.add("run_end", result.clone())?;
    Ok(result)
}

/// The report of one run, for a person.
fn report(
    r: &Value,
    skills: &BTreeMap<String, SkillRow>,
    cands: &Overlay,
    met: &BTreeMap<String, Metric>,
    rejected: &BTreeMap<String, (String, Metric, usize)>,
    skipped: &BTreeMap<String, String>,
) -> String {
    let n = |v: &Value| v.as_array().map(|a| a.len()).unwrap_or(0);
    let mut s = format!(
        "# Kumodesu optimizer run {}\n\n",
        r["run"].as_str().unwrap_or("")
    );
    if r["dry_run"] == json!(true) {
        s.push_str(
            "This run was a dry run. The overlay file and the live index did not change.\n\n",
        );
    }
    s.push_str(&format!(
        "Recipe: `{}`. Skills in the index: {}. New skills in this run: {}. Model calls: {}. Rounds: {}. Search steps: {}.\n\n",
        r["recipe"].as_str().unwrap_or(""),
        r["skills"],
        r["new_skills"],
        r["model_calls"],
        r["rounds"],
        r["search_steps"]
    ));
    s.push_str("| Decision | Skills |\n|---|---|\n");
    for (k, label) in [
        ("kept", "Kept (new rewrite)"),
        ("kept_active", "Kept (active rewrite, measured again)"),
        (
            "reverted",
            "Reversed (active rewrite that does not pass now)",
        ),
        ("rejected", "Rejected (new rewrite)"),
        ("skipped", "Skipped (no room for the margin)"),
    ] {
        s.push_str(&format!("| {label} | {} |\n", n(&r[k])));
    }
    s.push_str(&format!(
        "| Error | {} |\n\n",
        r["errors"].as_object().map(|m| m.len()).unwrap_or(0)
    ));
    s.push_str("| Measurement | Before (no overlay) | After |\n|---|---|---|\n");
    for (k, label) in [
        ("skill_prompts", "Test prompts that need a skill"),
        ("sure_hits", "Correct skill in the sure tier"),
        ("sure_recall_pct", "Recall of the sure tier (percent)"),
        (
            "sure_or_gray_recall_pct",
            "Recall of the sure or gray tier (percent)",
        ),
        ("none_prompts", "Prompts that need no skill"),
        ("none_prompt_hints", "Hints on prompts that need no skill"),
        (
            "hint_tokens_estimate",
            "Hint text for all test prompts (tokens, estimate)",
        ),
    ] {
        s.push_str(&format!(
            "| {label} | {} | {} |\n",
            r["before"][k], r["after"][k]
        ));
    }
    let text = |id: &str| {
        skills
            .get(id)
            .map(|x| clean(&format!("{} {}", x.description, x.when_to_use)))
            .unwrap_or_default()
    };
    s.push_str("\n## Rewrites that are active after this run\n\n");
    if cands.is_empty() {
        s.push_str("None.\n");
    }
    for (id, e) in cands {
        let k = met.get(id).cloned().unwrap_or_default();
        s.push_str(&format!(
            "### {id}\n\nHints on its {} prompts: {} before, {} after. New hints on prompts of other skills: {}.\n\n- Original: {}\n- Search text: {} {}\n\n",
            k.prompts, k.before, k.after, k.false_other, text(id), e.description, e.when_to_use
        ));
    }
    s.push_str("\n## Rewrites that did not pass\n\n");
    if rejected.is_empty() {
        s.push_str("None.\n");
    }
    for (id, (why, k, round)) in rejected {
        s.push_str(&format!(
            "- {id} (round {round}): {why}. Hints on its {} prompts: {} before, {} after.\n",
            k.prompts, k.before, k.after
        ));
    }
    s.push_str("\n## Skills with no rewrite call\n\n");
    if skipped.is_empty() {
        s.push_str("None.\n");
    }
    for (id, why) in skipped {
        s.push_str(&format!("- {id}: {why}\n"));
    }
    if let Some(m) = r["errors"].as_object().filter(|m| !m.is_empty()) {
        s.push_str("\n## Errors\n\n");
        for (id, why) in m {
            s.push_str(&format!("- {id}: {}\n", why.as_str().unwrap_or("")));
        }
    }
    s.push_str("\nThe audit log `audit.jsonl` has each step of this run. The files `before.jsonl` and `after.jsonl` in this folder have the hints for each test prompt.\n");
    s
}

// ------------------------------------------------------------------ review commands

/// Remove overlay entries by hand, update the index, and record the reversal.
pub fn revert(o: &Opts, emb: &mut Embedder, ids: &[String], all: bool) -> Result<Value> {
    std::fs::create_dir_all(&o.state)?;
    let _lock = Lock::take(&o.state.join("lock"))?;
    let audit = Audit::new(&o.state, &format!("manual-{}", run_id(db::now())));
    let mut overlay = db::load_overlay(&o.overlay)?;
    let mut state = load_state(&o.state);
    let list: Vec<String> = if all {
        overlay.keys().cloned().collect()
    } else {
        ids.to_vec()
    };
    let mut done = vec![];
    for id in &list {
        let Some(e) = overlay.remove(id) else {
            eprintln!("optimize revert: the skill {id} has no active rewrite");
            continue;
        };
        if let Some(v) = state.get_mut(id) {
            v["status"] = json!("reverted_manual");
            v["at"] = json!(iso(db::now()));
        }
        audit.add(
            "revert_manual",
            json!({"skill": id, "reason": "the user reversed the rewrite", "removed": e}),
        )?;
        done.push(id.clone());
    }
    if !done.is_empty() {
        save_overlay(&o.overlay, &overlay)?;
        db::build(&mut db::open(&o.db)?, emb, &o.build_opts(overlay.clone()))?;
        save_state(&o.state, &state)?;
    }
    Ok(json!({"reverted": done, "overlay_entries": overlay.len()}))
}

pub fn status(db_path: &Path, overlay: &Path, state_dir: &Path) -> Result<String> {
    let active = db::load_overlay(overlay)?;
    let state = load_state(state_dir);
    let mut counts: BTreeMap<String, usize> = BTreeMap::new();
    for v in state.values() {
        *counts
            .entry(v["status"].as_str().unwrap_or("?").to_string())
            .or_default() += 1;
    }
    let skills: i64 = if db_path.is_file() {
        db::open(db_path)?
            .query_row("SELECT count(*) FROM skills", [], |r| r.get(0))
            .unwrap_or(0)
    } else {
        0
    };
    let mut s = format!(
        "skills in the index: {skills}\nactive rewrites: {}\nprocessed skills: {}",
        active.len(),
        state.len()
    );
    for (k, n) in &counts {
        s.push_str(&format!("\n  {k}: {n}"));
    }
    let last = read_jsonl(&state_dir.join("audit.jsonl"))
        .into_iter()
        .rev()
        .find(|e| e["event"] == "run_end");
    match last {
        Some(e) => s.push_str(&format!(
            "\nlast run: {} ({}), sure recall {} to {} percent on {} test prompts, {} model calls\nreport: {}",
            e["run"].as_str().unwrap_or(""),
            if e["dry_run"] == json!(true) { "dry run" } else { "applied" },
            e["before"]["sure_recall_pct"],
            e["after"]["sure_recall_pct"],
            e["before"]["skill_prompts"],
            e["model_calls"],
            e["report"].as_str().unwrap_or("")
        )),
        None => s.push_str("\nlast run: none"),
    }
    Ok(s)
}

/// The decisions in the audit log as a table: newest last.
/// The runs that were dry runs. Their decisions made no change.
fn dry_runs(all: &[Value]) -> BTreeSet<String> {
    all.iter()
        .filter(|e| e["event"] == "run_start" && e["dry_run"] == true)
        .filter_map(|e| e["run"].as_str().map(String::from))
        .collect()
}

pub fn log(state_dir: &Path, run: Option<&str>, skill: Option<&str>, limit: usize) -> String {
    let events = ["decision", "stale", "replace", "revert_manual", "error"];
    let all = read_jsonl(&state_dir.join("audit.jsonl"));
    let dry = dry_runs(&all);
    let rows: Vec<Value> = all
        .into_iter()
        .filter(|e| events.contains(&e["event"].as_str().unwrap_or("")))
        .filter(|e| run.is_none_or(|r| e["run"] == r))
        .filter(|e| skill.is_none_or(|s| e["skill"] == s))
        .collect();
    let skip = rows.len().saturating_sub(limit);
    let mut out = String::from("time\trun\tskill\tdecision\thints\treason\n");
    for e in rows.iter().skip(skip) {
        let k = &e["metrics"];
        let hints = if k.is_object() {
            format!("{}->{} of {}", k["before"], k["after"], k["prompts"])
        } else if e["before"].is_number() {
            format!("{} of {}", e["before"], e["prompts"])
        } else {
            "-".to_string()
        };
        let what = match e["event"].as_str().unwrap_or("") {
            "decision" => e["decision"].as_str().unwrap_or("?"),
            x => x,
        };
        let what = if dry.contains(e["run"].as_str().unwrap_or("")) {
            format!("{what} (dry run)")
        } else {
            what.to_string()
        };
        out.push_str(&format!(
            "{}\t{}\t{}\t{}\t{}\t{}\n",
            e["ts"].as_str().unwrap_or(""),
            e["run"].as_str().unwrap_or(""),
            e["skill"].as_str().unwrap_or(""),
            what,
            hints,
            e["reason"].as_str().unwrap_or("")
        ));
    }
    if rows.is_empty() {
        out.push_str("(no decisions in the audit log)\n");
    }
    out
}

/// All audit events of one skill, in time sequence.
pub fn show(state_dir: &Path, overlay: &Path, skill: &str) -> Result<String> {
    let active = db::load_overlay(overlay)?;
    let mut out = format!(
        "skill: {skill}\nactive rewrite: {}\n",
        if active.contains_key(skill) {
            "yes"
        } else {
            "no"
        }
    );
    let all = read_jsonl(&state_dir.join("audit.jsonl"));
    let dry = dry_runs(&all);
    let rows: Vec<Value> = all.into_iter().filter(|e| e["skill"] == skill).collect();
    if rows.is_empty() {
        out.push_str("The audit log has no event for this skill.\n");
    }
    for e in rows {
        let (ts, run, ev) = (
            e["ts"].as_str().unwrap_or(""),
            e["run"].as_str().unwrap_or(""),
            e["event"].as_str().unwrap_or(""),
        );
        let note = if dry.contains(run) {
            " (dry run, no change)"
        } else {
            ""
        };
        out.push_str(&format!("\n{ts}  run {run}{note}  {ev}\n"));
        match ev {
            "prompts" => out.push_str(&format!(
                "  {} test prompts from the model {} ({})\n",
                e["count"],
                e["model"].as_str().unwrap_or(""),
                e["source"].as_str().unwrap_or("")
            )),
            "rewrite" => {
                out.push_str(&format!(
                    "  recipe {}, model {}\n  old description: {}\n  old when_to_use: {}\n  new description: {}\n  new when_to_use: {}\n",
                    e["recipe"].as_str().unwrap_or(""),
                    e["model"].as_str().unwrap_or(""),
                    e["old"]["description"].as_str().unwrap_or(""),
                    e["old"]["when_to_use"].as_str().unwrap_or(""),
                    e["new"]["description"].as_str().unwrap_or(""),
                    e["new"]["when_to_use"].as_str().unwrap_or("")
                ));
                for x in e["new"]["examples"].as_array().into_iter().flatten() {
                    out.push_str(&format!(
                        "  new example prompt: {}\n",
                        x.as_str().unwrap_or("")
                    ));
                }
            }
            "decision" => {
                let k = &e["metrics"];
                out.push_str(&format!(
                    "  decision: {}\n  reason: {}\n",
                    e["decision"].as_str().unwrap_or(""),
                    e["reason"].as_str().unwrap_or("")
                ));
                if k.is_object() {
                    out.push_str(&format!(
                        "  hints on its {} prompts: {} before, {} after (sure or gray: {} before, {} after)\n  taken from other skills: {}, new hints on no-skill prompts: {}, new hints on prompts of other skills: {}\n",
                        k["prompts"], k["before"], k["after"], k["any_before"], k["any_after"],
                        k["stolen"], k["false_none"], k["false_other"]
                    ));
                }
            }
            _ => out.push_str(&format!(
                "  reason: {}\n",
                e["reason"].as_str().unwrap_or("")
            )),
        }
    }
    Ok(out)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn t(skill: &str) -> Test {
        Test {
            skill: skill.to_string(),
            kind: "direct".to_string(),
            prompt: format!("a prompt for {skill}"),
        }
    }

    fn r(sure: &[&str], gray: &[&str]) -> Routed {
        let list = |v: &[&str]| v.iter().map(|s| s.to_string()).collect();
        Routed {
            sure: list(sure),
            gray: list(gray),
            chars: 0,
        }
    }

    fn cands(ids: &[&str]) -> Overlay {
        ids.iter()
            .map(|i| (i.to_string(), OverlayEntry::default()))
            .collect()
    }

    #[test]
    fn time_text() {
        assert_eq!(civil(0), (1970, 1, 1, 0, 0, 0));
        assert_eq!(iso(1_700_000_000), "2023-11-14T22:13:20Z");
        // a leap day
        assert_eq!(iso(1_709_164_800), "2024-02-29T00:00:00Z");
        assert_eq!(run_id(1_709_164_800), "20240229-000000");
    }

    #[test]
    fn two_runs_in_one_second_get_different_ids() {
        let runs = std::env::temp_dir().join(format!("skv-run-id-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&runs);
        let ts = 1_709_164_800;
        let first = new_run_id(&runs, ts);
        assert_eq!(first, "20240229-000000");
        std::fs::create_dir_all(runs.join(&first)).unwrap();
        let second = new_run_id(&runs, ts);
        assert_eq!(second, "20240229-000000-2");
        std::fs::create_dir_all(runs.join(&second)).unwrap();
        assert_eq!(new_run_id(&runs, ts), "20240229-000000-3");
        let _ = std::fs::remove_dir_all(&runs);
    }

    #[test]
    fn objects_from_model_text() {
        let rows = parse_objects("Here are the lines:\n{\"a\": 1}\n```\n{\"b\": 2}\n```");
        assert_eq!(rows.len(), 2);
        assert_eq!(rows[1]["b"], 2);
        // one object on more than one line
        let rows = parse_objects("```json\n{\n  \"description\": \"x\"\n}\n```");
        assert_eq!(rows.len(), 1);
        assert_eq!(rows[0]["description"], "x");
        assert!(parse_objects("I cannot do this.").is_empty());
        assert!(parse_objects("[1, 2]").is_empty());
    }

    #[test]
    fn gain_and_margin() {
        let tests = vec![t("a"), t("a"), t("a")];
        let m0 = vec![r(&[], &[]), r(&[], &["a"]), r(&[], &[])];
        let m1 = vec![r(&["a"], &[]), r(&["a"], &[]), r(&[], &["a"])];
        let met = metrics(&tests, &m0, &m1, &cands(&["a"]));
        let k = &met["a"];
        assert_eq!((k.prompts, k.before, k.after, k.gain), (3, 0, 2, 2));
        assert_eq!((k.any_before, k.any_after), (1, 3));
        assert!(k.fails(2).is_none());
        assert!(k.fails(3).unwrap().contains("less than the margin"));
        assert!(guard(&tests, &m0, &m1, &met).is_empty());
    }

    #[test]
    fn a_hint_taken_from_a_different_skill() {
        // the prompt of b: b had the hint, now a has it
        let tests = vec![t("b"), t("a"), t("a")];
        let m0 = vec![r(&["b"], &[]), r(&[], &[]), r(&[], &[])];
        let m1 = vec![r(&["a"], &[]), r(&["a"], &[]), r(&["a"], &[])];
        let met = metrics(&tests, &m0, &m1, &cands(&["a"]));
        let k = &met["a"];
        assert_eq!((k.gain, k.stolen, k.false_other), (2, 1, 1));
        // this check comes before the gain check
        assert!(k.fails(2).unwrap().contains("from: b"));
        let g = guard(&tests, &m0, &m1, &met);
        assert_eq!(g.len(), 1);
        assert_eq!(g[0].0, "a");
        assert!(g[0].1.contains("lost a hint"));
    }

    #[test]
    fn a_new_hint_on_a_prompt_that_needs_no_skill() {
        let tests = vec![t(""), t("a"), t("a")];
        let m0 = vec![r(&[], &[]), r(&[], &[]), r(&[], &[])];
        let m1 = vec![r(&["a"], &[]), r(&["a"], &[]), r(&["a"], &[])];
        let met = metrics(&tests, &m0, &m1, &cands(&["a"]));
        assert_eq!(met["a"].false_none, 1);
        assert!(met["a"].fails(2).unwrap().contains("need no skill"));
        let g = guard(&tests, &m0, &m1, &met);
        assert_eq!(g.len(), 1);
        assert!(g[0].1.contains("needs no skill"));
    }

    #[test]
    fn new_hints_on_prompts_of_other_skills() {
        // a gets 2 correct hints. b keeps its hints, and a comes in addition on the prompts of b.
        let tests = vec![t("a"), t("a"), t("b"), t("b")];
        let m0 = vec![r(&[], &[]), r(&[], &[]), r(&["b"], &[]), r(&["b"], &[])];
        let one = vec![
            r(&["a"], &[]),
            r(&["a"], &[]),
            r(&["b", "a"], &[]),
            r(&["b"], &[]),
        ];
        let met = metrics(&tests, &m0, &one, &cands(&["a"]));
        assert_eq!((met["a"].false_other, met["a"].stolen), (1, 0));
        assert!(met["a"].fails(2).is_none());
        let two = vec![
            r(&["a"], &[]),
            r(&["a"], &[]),
            r(&["b", "a"], &[]),
            r(&["b", "a"], &[]),
        ];
        let met = metrics(&tests, &m0, &two, &cands(&["a"]));
        assert_eq!(met["a"].false_other, 2);
        assert!(
            met["a"]
                .fails(2)
                .unwrap()
                .contains("prompts of other skills")
        );
        // b did not lose a hint, so the guard removes nothing
        assert!(guard(&tests, &m0, &two, &met).is_empty());
    }

    #[test]
    fn guard_with_no_clear_cause() {
        // b lost its hint, and no candidate got a place on that prompt
        let tests = vec![t("b"), t("a"), t("c"), t("c"), t("c")];
        let m0 = vec![
            r(&["b"], &[]),
            r(&[], &[]),
            r(&[], &[]),
            r(&[], &[]),
            r(&[], &[]),
        ];
        let m1 = vec![
            r(&[], &[]),
            r(&["a"], &[]),
            r(&["c"], &[]),
            r(&["c"], &[]),
            r(&["c"], &[]),
        ];
        let met = metrics(&tests, &m0, &m1, &cands(&["a", "c"]));
        assert_eq!((met["a"].gain, met["c"].gain), (1, 3));
        // the guard names no candidate, and the loss text names the skill: the caller does the search
        assert!(guard(&tests, &m0, &m1, &met).is_empty());
        let loss = loss_text(&tests, &m0, &m1).unwrap();
        assert!(loss.contains("the skill b lost a hint"));
        assert!(loss_text(&tests, &m0, &m0).is_none());
    }

    #[test]
    fn a_search_step_keeps_only_a_candidate_with_no_loss() {
        // a gets 2 new hints. In the first trial nothing is lost. In the second trial b lost a hint.
        let tests = vec![t("a"), t("a"), t("b")];
        let m0 = vec![r(&[], &[]), r(&[], &[]), r(&["b"], &[])];
        let good = vec![r(&["a"], &[]), r(&["a"], &[]), r(&["b"], &[])];
        let bad = vec![r(&["a"], &[]), r(&["a"], &[]), r(&[], &[])];
        let met = metrics(&tests, &m0, &good, &cands(&["a"]));
        assert!(trial_fails(&tests, &m0, &good, &met, "a", 2).is_none());
        let met = metrics(&tests, &m0, &bad, &cands(&["a"]));
        let why = trial_fails(&tests, &m0, &bad, &met, "a", 2).unwrap();
        assert!(why.contains("the skill b lost a hint when this rewrite is added"));
        // a candidate with a gain that is less than the margin does not pass a step
        let small = vec![r(&["a"], &[]), r(&[], &[]), r(&["b"], &[])];
        let met = metrics(&tests, &m0, &small, &cands(&["a"]));
        assert!(
            trial_fails(&tests, &m0, &small, &met, "a", 2)
                .unwrap()
                .contains("less than the margin")
        );
    }

    #[test]
    fn a_gray_place_on_a_lost_prompt_is_a_cause() {
        let tests = vec![t("b"), t("a"), t("a")];
        let m0 = vec![r(&["b"], &[]), r(&[], &[]), r(&[], &[])];
        let m1 = vec![r(&[], &["b", "a"]), r(&["a"], &[]), r(&["a"], &[])];
        let met = metrics(&tests, &m0, &m1, &cands(&["a"]));
        // a did not get the sure hint on the prompt of b, so the rule lets a pass
        assert!(met["a"].fails(2).is_none());
        // the guard finds a, because a got a new gray place on that prompt
        let g = guard(&tests, &m0, &m1, &met);
        assert_eq!(g.len(), 1);
        assert_eq!(g[0].0, "a");
    }

    #[test]
    fn base_hash_follows_the_two_fields() {
        let h = db::base_hash("Resize images.", "Use for photos.");
        assert_eq!(h, db::base_hash("Resize images.", "Use for photos."));
        assert_ne!(h, db::base_hash("Resize images.", ""));
        assert_ne!(h, db::base_hash("Resize images", "Use for photos."));
    }
}
