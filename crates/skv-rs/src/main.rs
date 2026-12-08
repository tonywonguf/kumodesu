//! skv-rs: the Skill Vault index in one SQLite file.
//!
//! skv-rs build --db FILE --corpus DIR [--corpus DIR] [--examples DIR] [--order FILE] [--domains FILE] [--cal FILE] [--graph FILE]
//! skv-rs search --db FILE [--threshold 0.3] WORDS...
//! skv-rs dump --db FILE --prompts FILE.jsonl --out FILE.jsonl     (parity and scale tests)
//! skv-rs hook-prompt      UserPromptSubmit hook: reads the hook JSON on stdin, writes usage rows
//! skv-rs log-load         PostToolUse hook for Skill and Read: writes a usage row of kind loaded
//! skv-rs usage --db FILE  counts of hinted and loaded skills
//! skv-rs sync --home DIR --out DIR [--list keep|core|none] [--core FILE] [--manifest FILE]
//!             [--manual hint|skip]                                         find the live skill folders
//! skv-rs optimize run --db FILE --corpus DIR --overlay FILE --state DIR --recipe FILE [--examples DIR]
//!        [--domains FILE] [--cal FILE] [--none-prompts FILE] [--margin 2] [--per-skill 8] [--max 20]
//!        [--only ID,ID] [--jobs 3] [--again] [--dry-run] [--keep-index] [--search 40] [--replay RUN]
//! skv-rs optimize status|log|show ID|revert ID...|revert --all     (with --db, --overlay, --state)
//!
//! The build takes --overlay FILE: the search text of the optimizer (see optimize.rs).
//!
//! Environment: SKV_DB (index file), SKV_MODEL_DIR, SKV_POOL, SKV_QPREFIX, SKV_THREADS,
//! SKV_MODE (threshold or parts), SKV_THRESHOLD, SKV_GRAY, SKV_CAL, SKV_REGISTERED,
//! SKV_HOOK_DEADLINE_MS (time limit of one hook call, default 3000, 0 = no limit).
//! For the optimizer: KUMODESU_LLM_CMD (the model command, with {model}), KUMODESU_OPT_REWRITE_MODEL,
//! KUMODESU_OPT_PROMPT_MODEL, KUMODESU_OPT_TIMEOUT_S.

mod db;
mod embed;
mod live;
mod optimize;
mod search;
mod text;

use anyhow::{Result, anyhow, bail};
use serde_json::{Value, json};
use std::io::{BufRead, Read, Write};
use std::path::PathBuf;
use std::time::Instant;

fn env(k: &str, d: &str) -> String {
    std::env::var(k).unwrap_or_else(|_| d.to_string())
}

fn embedder() -> Result<embed::Embedder> {
    let home = env("HOME", "/root");
    let dir = env(
        "SKV_MODEL_DIR",
        &format!("{home}/.cache/chroma/onnx_models/all-MiniLM-L6-v2/onnx"),
    );
    embed::Embedder::load(
        &PathBuf::from(dir),
        &env("SKV_POOL", "mean"),
        &env("SKV_QPREFIX", ""),
        env("SKV_THREADS", "2").parse().unwrap_or(2),
    )
}

/// Flags that take no value.
const BOOL_FLAGS: &[&str] = &["again", "dry-run", "keep-index", "all"];

/// Flags: --name value pairs (a flag may repeat) and the free words.
struct Args {
    flags: Vec<(String, String)>,
    words: Vec<String>,
}

impl Args {
    fn parse(v: &[String]) -> Self {
        let (mut flags, mut words) = (vec![], vec![]);
        let mut i = 0;
        while i < v.len() {
            if let Some(f) = v[i].strip_prefix("--") {
                if BOOL_FLAGS.contains(&f) {
                    flags.push((f.to_string(), "1".to_string()));
                    i += 1;
                    continue;
                }
                flags.push((f.to_string(), v.get(i + 1).cloned().unwrap_or_default()));
                i += 2;
            } else {
                words.push(v[i].clone());
                i += 1;
            }
        }
        Self { flags, words }
    }
    fn get(&self, k: &str) -> Option<String> {
        self.flags
            .iter()
            .rev()
            .find(|(f, _)| f == k)
            .map(|(_, v)| v.clone())
    }
    fn all(&self, k: &str) -> Vec<String> {
        self.flags
            .iter()
            .filter(|(f, _)| f == k)
            .map(|(_, v)| v.clone())
            .collect()
    }
    fn db(&self) -> PathBuf {
        PathBuf::from(
            self.get("db")
                .unwrap_or_else(|| env("SKV_DB", "skills.sqlite")),
        )
    }
}

/// The inputs of the index build from the flags.
fn build_opts(a: &Args) -> Result<db::BuildOpts> {
    let o = db::BuildOpts {
        corpus: a.all("corpus").into_iter().map(PathBuf::from).collect(),
        examples: a.get("examples").map(PathBuf::from),
        order: a.get("order").map(PathBuf::from),
        domains: a.get("domains").map(PathBuf::from),
        cal: a.get("cal").map(PathBuf::from),
        graph: a.get("graph").map(PathBuf::from),
        overlay: match a.get("overlay") {
            Some(f) => db::load_overlay(&PathBuf::from(f))?,
            None => db::Overlay::new(),
        },
    };
    if o.corpus.is_empty() {
        bail!("give one or more --corpus folders");
    }
    Ok(o)
}

fn cmd_build(a: &Args) -> Result<()> {
    let mut conn = db::open(&a.db())?;
    let mut emb = embedder()?;
    let o = build_opts(a)?;
    let rep = db::build(&mut conn, &mut emb, &o)?;
    println!("{}", serde_json::to_string(&rep)?);
    Ok(())
}

fn cmd_search(a: &Args) -> Result<()> {
    let ix = db::Index::load(&a.db())?;
    let mut emb = embedder()?;
    let th: f64 = a.get("threshold").unwrap_or("0.3".into()).parse()?;
    let (hits, cands) = search::find(
        &ix,
        &mut emb,
        &a.words.join(" "),
        th,
        &env("SKV_CAL", "weights"),
    )?;
    for h in &hits {
        println!(
            "{:.3}  {}  {}",
            h.conf,
            h.id,
            ix.desc[ix.pos[&h.id]].chars().take(100).collect::<String>()
        );
    }
    if hits.is_empty() {
        println!(
            "no skill above {th}. Best candidates: {}",
            cands
                .iter()
                .take(5)
                .map(|c| c.id.as_str())
                .collect::<Vec<_>>()
                .join(", ")
        );
    }
    Ok(())
}

fn cmd_dump(a: &Args) -> Result<()> {
    let t_load = Instant::now();
    let ix = db::Index::load(&a.db())?;
    let mut emb = embedder()?;
    let load_ms = t_load.elapsed().as_secs_f64() * 1000.0;
    let which = env("SKV_CAL", "weights");
    let th: f64 = a.get("threshold").unwrap_or("0.3".into()).parse()?;
    let input = std::fs::File::open(a.get("prompts").ok_or_else(|| anyhow!("--prompts"))?)?;
    let mut out = std::fs::File::create(a.get("out").ok_or_else(|| anyhow!("--out"))?)?;
    for line in std::io::BufReader::new(input).lines() {
        let r: Value = serde_json::from_str(&line?)?;
        let prompt = r["prompt"].as_str().unwrap_or("");
        let t0 = Instant::now();
        let (hits, cands) = search::find(&ix, &mut emb, prompt, th, &which)?;
        let find_ms = t0.elapsed().as_secs_f64() * 1000.0;
        let t1 = Instant::now();
        let table = search::confidences(&ix, &mut emb, prompt, &which)?;
        let parts_ms = t1.elapsed().as_secs_f64() * 1000.0;
        let t2 = Instant::now();
        let bm_hits = search::find_bm25(&ix, prompt, th, &which)?;
        let bm25_ms = t2.elapsed().as_secs_f64() * 1000.0;
        let mut conf: Vec<(String, f64)> = table.into_iter().collect();
        conf.sort_by(|x, y| y.1.partial_cmp(&x.1).unwrap().then(x.0.cmp(&y.0)));
        conf.truncate(10);
        // SKV_DUMP_CANDS=1: also write the candidates of each part, for a refit of the
        // calibration in Python (prototype/bench/ab_merge.py)
        let mut part_cands = Vec::new();
        if env("SKV_DUMP_CANDS", "0") == "1" {
            let texts = text::parts(prompt, true, 12);
            let vecs = emb.embed(&texts, true)?;
            for (t, v) in texts.iter().zip(vecs.into_iter()) {
                part_cands.push(json!({"text": t, "cands": search::rank(&ix, t, &[v], 20)?}));
            }
        }
        // SKV_DUMP_PARTS=1: also write the best skills of each part with their confidence
        let mut part_conf = Vec::new();
        if env("SKV_DUMP_PARTS", "0") == "1" {
            let texts = text::parts(prompt, true, 12);
            let vecs = emb.embed(&texts, true)?;
            for (t, v) in texts.iter().zip(vecs.into_iter()) {
                let one = search::confidences_pre(&ix, std::slice::from_ref(t), &[v], &which)?;
                let mut one: Vec<(String, f64)> = one.into_iter().collect();
                one.sort_by(|x, y| y.1.partial_cmp(&x.1).unwrap().then(x.0.cmp(&y.0)));
                one.truncate(8);
                part_conf.push(json!({"text": t, "conf": one}));
            }
        }
        let rec = json!({
            "part_conf": part_conf,
            "parts": part_cands,
            "id": r["id"],
            "top": cands.iter().map(|c| json!([c.id, c.score, c.cos, c.bm25])).collect::<Vec<_>>(),
            "sel": hits.iter().map(|h| json!([h.id, h.conf])).collect::<Vec<_>>(),
            "sel_bm25": bm_hits.iter().map(|h| json!([h.id, h.conf])).collect::<Vec<_>>(),
            "bm25_ms": bm25_ms,
            "conf": conf.iter().map(|(i, p)| json!([i, p])).collect::<Vec<_>>(),
            "find_ms": find_ms, "parts_ms": parts_ms,
        });
        writeln!(out, "{rec}")?;
    }
    eprintln!("load_ms {load_ms:.1}");
    Ok(())
}

/// Write the candidates and their features for each prompt, for calibration and threshold tests.
/// "full": the full prompt (its windows as query vectors). "parts": each part, as in `confidences`.
/// A candidate is [id, 10 features, example flag].
fn cmd_feats(a: &Args) -> Result<()> {
    let ix = db::Index::load(&a.db())?;
    let mut emb = embedder()?;
    let input = std::fs::File::open(a.get("prompts").ok_or_else(|| anyhow!("--prompts"))?)?;
    let mut out = std::fs::File::create(a.get("out").ok_or_else(|| anyhow!("--out"))?)?;
    let row = |c: &search::Cand| {
        let mut v = vec![json!(c.id)];
        v.extend(search::features(c).iter().map(|x| json!(x)));
        v.push(json!(c.ex));
        Value::Array(v)
    };
    for line in std::io::BufReader::new(input).lines() {
        let r: Value = serde_json::from_str(&line?)?;
        let prompt = r["prompt"].as_str().unwrap_or("");
        let texts = text::parts(prompt, true, 12);
        let vecs = emb.embed(&texts, true)?;
        let nw = text::parts(prompt, false, 12).len().min(vecs.len());
        let full = search::rank(&ix, prompt, &vecs[..nw], 20)?;
        let mut parts = vec![];
        for (t, v) in texts.iter().zip(vecs.iter()) {
            let c = search::rank(&ix, t, std::slice::from_ref(v), 20)?;
            parts.push(c.iter().map(row).collect::<Vec<_>>());
        }
        let rec = json!({"id": r["id"], "skip": skip(prompt),
            "full": full.iter().map(row).collect::<Vec<_>>(), "parts": parts});
        writeln!(out, "{rec}")?;
    }
    Ok(())
}

/// A setting for one request: the `_skv` object of the request first, then the environment.
/// The hook process sends its own environment in `_skv`, so one daemon serves many arms.
fn cfg(data: &Value, key: &str, var: &str, default: &str) -> String {
    data["_skv"][key]
        .as_str()
        .map(str::to_string)
        .unwrap_or_else(|| env(var, default))
}

/// The hook settings of one request. The default threshold is 0.6 for the mode parts, else 0.5.
fn route_cfg(data: &Value) -> Result<search::RouteCfg> {
    let mode = cfg(data, "mode", "SKV_MODE", "threshold");
    let threshold: f64 = cfg(
        data,
        "threshold",
        "SKV_THRESHOLD",
        if mode == "parts" { "0.6" } else { "0.5" },
    )
    .parse()?;
    // A value that is not a number gives the default. A bad setting must not stop the hook.
    let num = |key: &str, var: &str, default: f64| -> f64 {
        cfg(data, key, var, "")
            .parse::<f64>()
            .ok()
            .filter(|v| v.is_finite() && *v >= 0.0)
            .unwrap_or(default)
    };
    Ok(search::RouteCfg {
        which: cfg(data, "cal", "SKV_CAL", "weights"),
        threshold,
        threshold_noex: cfg(data, "threshold_noex", "SKV_THRESHOLD_NOEX", "")
            .parse()
            .unwrap_or(threshold),
        gray: if mode == "parts" {
            cfg(data, "gray", "SKV_GRAY", "").parse().ok()
        } else {
            None
        },
        sure_max: num("sure_max", "SKV_SURE_MAX", 4.0) as usize,
        gray_max: num("gray_max", "SKV_GRAY_MAX", 3.0) as usize,
        gray_alone: num("gray_alone", "SKV_GRAY_ALONE", 0.0),
        gray_lead: num("gray_lead", "SKV_GRAY_LEAD", 0.0) > 0.0,
        hint: search::HintCfg {
            gray_text: search::GrayText::parse(&cfg(data, "gray_text", "SKV_GRAY_TEXT", "strict")),
            gray_desc: (num("gray_desc", "SKV_GRAY_DESC", 90.0) as usize).max(20),
            budget: num("budget", "SKV_HINT_BUDGET", 0.0) as usize,
            likely: num("likely", "SKV_LIKELY", 0.2),
            alone_text: Some(cfg(data, "gray_alone_text", "SKV_GRAY_ALONE_TEXT", ""))
                .filter(|s| !s.is_empty())
                .map(|s| search::GrayText::parse(&s)),
        },
        mode,
    })
}

fn registered(path: &str) -> Vec<String> {
    std::fs::read_to_string(path)
        .map(|s| {
            s.lines()
                .map(|l| l.trim().to_string())
                .filter(|l| !l.is_empty())
                .collect()
        })
        .unwrap_or_default()
}

fn sock_path() -> PathBuf {
    let run = env("XDG_RUNTIME_DIR", "/tmp");
    PathBuf::from(env("SKV_SOCK", &format!("{run}/skv-rs.sock")))
}

/// The start of each message that Claude Code writes by itself and sends through the prompt hook:
/// the result of a background task, and the summary of a compacted session.
const AUTO_PROMPTS: &[&str] = &[
    "<task-notification>",
    "[SYSTEM NOTIFICATION",
    "This session is being continued from a previous conversation",
];

/// True when the hook must give no hint: a very short prompt, a slash command, or a message
/// that the user did not write.
fn skip(prompt: &str) -> bool {
    let p = prompt.trim_start();
    p.split_whitespace().count() < 3
        || p.starts_with('/')
        || AUTO_PROMPTS.iter().any(|a| p.starts_with(a))
}

/// Ask the warm daemon. None when no daemon answers.
fn ask_daemon(buf: &str) -> Option<String> {
    use std::os::unix::net::UnixStream;
    let mut s = UnixStream::connect(sock_path()).ok()?;
    s.set_read_timeout(Some(std::time::Duration::from_millis(
        env("SKV_DAEMON_TIMEOUT_MS", "2000").parse().unwrap_or(2000),
    )))
    .ok()?;
    let one: String = buf.lines().collect::<Vec<_>>().join(" ");
    s.write_all(format!("{one}\n").as_bytes()).ok()?;
    let mut line = String::new();
    std::io::BufReader::new(s).read_line(&mut line).ok()?;
    Some(line.trim_end().to_string())
}

/// Set when the hook starts to write its answer. After that, the deadline does not stop the hook.
static HOOK_ANSWERED: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);

fn unix_time() -> u64 {
    std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(0)
}

/// Add one line to the hook log (SKV_LOG). An error is not important here.
fn hook_log(rec: &Value) {
    if let Ok(log) = std::env::var("SKV_LOG")
        && let Ok(mut f) = std::fs::OpenOptions::new()
            .create(true)
            .append(true)
            .open(log)
    {
        let _ = writeln!(f, "{rec}");
    }
}

/// Stop the hook with no hint when the full call is too long (SKV_HOOK_DEADLINE_MS, 0 = no limit).
/// A hint is optional. A prompt that waits for the hook is the larger problem.
fn hook_deadline(t0: Instant) {
    let limit: u64 = env("SKV_HOOK_DEADLINE_MS", "3000").parse().unwrap_or(3000);
    if limit == 0 {
        return;
    }
    std::thread::spawn(move || {
        std::thread::sleep(std::time::Duration::from_millis(limit));
        if !HOOK_ANSWERED.load(std::sync::atomic::Ordering::SeqCst) {
            let ms = t0.elapsed().as_secs_f64() * 1000.0;
            hook_log(&json!({"event": "deadline", "ts": unix_time(), "ms": ms, "limit_ms": limit}));
            std::process::exit(0);
        }
    });
}

fn cmd_hook_prompt() -> Result<()> {
    let t0 = Instant::now();
    hook_deadline(t0);
    let mut buf = String::new();
    std::io::stdin().read_to_string(&mut buf)?;
    let ms_in = t0.elapsed().as_secs_f64() * 1000.0;
    let mut data: Value = serde_json::from_str(&buf)?;
    if skip(data["prompt"].as_str().unwrap_or("")) {
        return Ok(());
    }
    let mut skv = serde_json::Map::new();
    for (k, var) in [
        ("mode", "SKV_MODE"),
        ("threshold", "SKV_THRESHOLD"),
        ("gray", "SKV_GRAY"),
        ("threshold_noex", "SKV_THRESHOLD_NOEX"),
        ("cal", "SKV_CAL"),
        ("registered", "SKV_REGISTERED"),
        ("gray_text", "SKV_GRAY_TEXT"),
        ("gray_desc", "SKV_GRAY_DESC"),
        ("sure_max", "SKV_SURE_MAX"),
        ("gray_max", "SKV_GRAY_MAX"),
        ("gray_alone", "SKV_GRAY_ALONE"),
        ("gray_lead", "SKV_GRAY_LEAD"),
        ("budget", "SKV_HINT_BUDGET"),
        ("likely", "SKV_LIKELY"),
        ("gray_alone_text", "SKV_GRAY_ALONE_TEXT"),
        ("repeat", "SKV_REPEAT"),
    ] {
        if let Ok(v) = std::env::var(var) {
            skv.insert(k.into(), Value::String(v));
        }
    }
    data["_skv"] = Value::Object(skv);
    let use_daemon = cfg(&data, "mode", "SKV_MODE", "threshold") != "bm25";
    let (res, via) = match use_daemon.then(|| ask_daemon(&data.to_string())).flatten() {
        Some(o) => (serde_json::from_str(&o).unwrap_or(Value::Null), "daemon"),
        None => {
            let ix = db::Index::load(&PathBuf::from(env("SKV_DB", "skills.sqlite")))?;
            let mut emb = if env("SKV_MODE", "threshold") == "bm25" {
                None
            } else {
                Some(embedder()?)
            };
            (
                answer(&ix, emb.as_mut(), &data)?.unwrap_or(Value::Null),
                "in-process",
            )
        }
    };
    HOOK_ANSWERED.store(true, std::sync::atomic::Ordering::SeqCst);
    let out = res["out"].as_str().unwrap_or("");
    if !out.is_empty() {
        println!("{out}");
    }
    let ms = t0.elapsed().as_secs_f64() * 1000.0;
    if std::env::var("SKV_TIMING").is_ok() {
        eprintln!("hook_ms {ms:.1} via {via}");
    }
    if std::env::var("SKV_LOG").is_ok() {
        let hints: Vec<Value> = res["hints"]
            .as_array()
            .cloned()
            .unwrap_or_default()
            .into_iter()
            .map(|h| json!([h, 1.0]))
            .collect();
        // ms_in is the wait for the hook input. A large value shows a slow sender, not a slow search.
        hook_log(
            &json!({"event": "prompt", "ts": unix_time(), "session": data["session_id"], "hints": hints,
            "gray": res["gray"].as_array().cloned().unwrap_or_default(),
            "chars": res["chars"].as_u64().unwrap_or(0), "ms": ms, "ms_in": ms_in,
            "via": via, "mode": data["_skv"]["mode"]}),
        );
    }
    Ok(())
}

/// SessionStart hook: print the file SKV_SESSION as additional context (the short note of the arm).
fn cmd_hook_session() -> Result<()> {
    let mut buf = String::new();
    let _ = std::io::stdin().read_to_string(&mut buf);
    let Ok(text) = std::fs::read_to_string(env("SKV_SESSION", "")) else {
        return Ok(());
    };
    if text.trim().is_empty() {
        return Ok(());
    }
    let out = json!({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text.trim()}});
    println!("{out}");
    Ok(())
}

/// Keep the model and the index in memory and answer hook requests on a Unix socket.
/// The index loads again when its skills table changes.
fn cmd_serve(a: &Args) -> Result<()> {
    use std::os::unix::net::UnixListener;
    let dbp = a.db();
    let mut ix = db::Index::load(&dbp)?;
    let mut emb = embedder()?;
    let stamp = |ix: &db::Index| -> String {
        ix.conn
            .query_row(
                "SELECT count(*) || ':' || coalesce(max(indexed_at), 0) FROM skills",
                [],
                |r| r.get(0),
            )
            .unwrap_or_default()
    };
    let mut seen = stamp(&ix);
    let p = sock_path();
    let _ = std::fs::remove_file(&p);
    let l = UnixListener::bind(&p)?;
    eprintln!(
        "skv-rs serve: {} skills, socket {}",
        ix.ids.len(),
        p.display()
    );
    for s in l.incoming() {
        let Ok(mut s) = s else { continue };
        // A client that sends nothing must not hold the daemon: the next hook call waits behind it.
        let wait = Some(std::time::Duration::from_millis(500));
        let _ = s.set_read_timeout(wait);
        let _ = s.set_write_timeout(wait);
        let mut line = String::new();
        if std::io::BufReader::new(&s).read_line(&mut line).is_err() {
            continue;
        }
        let now = stamp(&ix);
        if now != seen {
            if let Ok(n) = db::Index::load(&dbp) {
                ix = n;
                seen = now;
            }
        }
        let out = serde_json::from_str::<Value>(&line)
            .map_err(anyhow::Error::from)
            .and_then(|d| answer(&ix, Some(&mut emb), &d))
            .unwrap_or_else(|e| {
                eprintln!("skv-rs serve error: {e:#}");
                None
            });
        let out = out.map(|v| v.to_string()).unwrap_or_default();
        let _ = s.write_all(format!("{out}\n").as_bytes());
    }
    Ok(())
}

/// The hook answer for one prompt: {"out": JSON text for Claude Code, "hints": [...], "gray": [...]},
/// or None. Writes the usage rows.
fn answer(
    ix: &db::Index,
    emb: Option<&mut embed::Embedder>,
    data: &Value,
) -> Result<Option<Value>> {
    let prompt = data["prompt"].as_str().unwrap_or("");
    if skip(prompt) {
        return Ok(None);
    }
    let c = route_cfg(data)?;
    let mode = c.mode.clone();
    let q = search::Query::new(if mode == "bm25" { None } else { emb }, prompt)?;
    let (sure, weak) = search::route(ix, &q, &c)?;
    let session = data["session_id"].as_str().unwrap_or("");
    // Repeat filter (idea from pandalabs-dev/skill-router: suggest each skill once per session).
    // SKV_REPEAT=loaded (default): drop a skill that this session already loaded, because its
    // text is in the context. SKV_REPEAT=hinted: also drop a skill that an earlier prompt of
    // this session hinted. SKV_REPEAT=off: no filter.
    let repeat = cfg(data, "repeat", "SKV_REPEAT", "loaded");
    let (sure, weak) = if session.is_empty() || repeat == "off" {
        (sure, weak)
    } else {
        let kinds = if repeat == "hinted" {
            "'loaded', 'hinted'"
        } else {
            "'loaded'"
        };
        let mut st = ix.conn.prepare(&format!(
            "SELECT DISTINCT skill FROM usage WHERE session = ?1 AND kind IN ({kinds})"
        ))?;
        let done: std::collections::HashSet<String> = st
            .query_map([session], |r| r.get(0))?
            .collect::<Result<_, _>>()?;
        let keep = |v: Vec<(String, f64)>| -> Vec<(String, f64)> {
            v.into_iter().filter(|(i, _)| !done.contains(i)).collect()
        };
        (keep(sure), keep(weak))
    };
    // The budget can remove skills. Only the skills that the hint shows go to the usage log.
    let reg = registered(&cfg(data, "registered", "SKV_REGISTERED", ""));
    let search::Hint { text, sure, weak } = search::plan_hint(ix, sure, weak, &reg, &c.hint);
    let ph = db::sha256(&[prompt.as_bytes()]);
    {
        let mut st = ix.conn.prepare(
            "INSERT INTO usage (ts, session, prompt_hash, skill, kind, conf, mode) VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7)",
        )?;
        for (kind, list) in [("hinted", &sure), ("gray", &weak)] {
            for (id, p) in list {
                st.execute(rusqlite::params![db::now(), session, ph, id, kind, p, mode])?;
            }
        }
    }
    if sure.is_empty() && weak.is_empty() {
        return Ok(None);
    }
    let chars = text.chars().count();
    let out = json!({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": text}});
    let ids = |v: &Vec<(String, f64)>| v.iter().map(|(i, _)| i.clone()).collect::<Vec<_>>();
    Ok(Some(
        json!({"out": out.to_string(), "hints": ids(&sure), "gray": ids(&weak), "chars": chars}),
    ))
}

/// The names that a Skill tool call can mean in the index, best first. A plugin skill has the
/// tool name "plugin:skill". Its index id is "plugin-skill" or "skill".
fn skill_ids(tool_name: &str) -> Vec<String> {
    let last = tool_name.rsplit(':').next().unwrap_or(tool_name);
    let mut ids = vec![tool_name.replace(':', "-")];
    if last != tool_name {
        ids.push(last.to_string());
    }
    ids
}

/// The SKILL.md path of a Read call, or None when the call reads a different file.
fn skill_path(d: &Value) -> Option<&str> {
    let p = d["tool_input"]["file_path"].as_str()?;
    p.ends_with("/SKILL.md").then_some(p)
}

fn cmd_log_load() -> Result<()> {
    let mut buf = String::new();
    std::io::stdin().read_to_string(&mut buf)?;
    let d: Value = serde_json::from_str(&buf)?;
    let tool = d["tool_name"].as_str().unwrap_or("");
    // Most Read calls are not for a skill. Stop before the database opens.
    let names = match tool {
        "Skill" => match d["tool_input"]["skill"].as_str() {
            Some(n) => skill_ids(n),
            None => return Ok(()),
        },
        "Read" if skill_path(&d).is_some() => vec![],
        _ => return Ok(()),
    };
    let conn = db::open(&PathBuf::from(env("SKV_DB", "skills.sqlite")))?;
    let find = |sql: &str, v: &str| conn.query_row(sql, [v], |r| r.get::<_, String>(0)).ok();
    let skill = match skill_path(&d) {
        Some(p) if tool == "Read" => find("SELECT id FROM skills WHERE path = ?1", p),
        // A skill that is not in the index (a built-in skill) keeps its tool name.
        _ => names
            .iter()
            .find_map(|n| find("SELECT id FROM skills WHERE id = ?1", n))
            .or_else(|| names.last().cloned()),
    };
    if let Some(s) = skill {
        conn.execute(
            "INSERT INTO usage (ts, session, prompt_hash, skill, kind, conf, mode) VALUES (?1, ?2, NULL, ?3, 'loaded', NULL, ?4)",
            rusqlite::params![db::now(), d["session_id"].as_str().unwrap_or(""), s, tool],
        )?;
    }
    Ok(())
}

/// For each skill: the hints of each tier, the loads, and the loads that came after a hint for
/// the same skill in the same session. The last number shows if the model uses the hints.
fn cmd_usage(a: &Args) -> Result<()> {
    let conn = db::open(&a.db())?;
    let mut st = conn.prepare(
        "SELECT skill, sum(kind = 'hinted'), sum(kind = 'gray'), sum(kind = 'loaded'),
                sum(kind = 'loaded' AND EXISTS (
                    SELECT 1 FROM usage h WHERE h.skill = u.skill AND h.session = u.session
                    AND h.session != '' AND h.kind IN ('hinted', 'gray') AND h.ts <= u.ts))
         FROM usage u GROUP BY skill ORDER BY 4 DESC, 2 DESC, 3 DESC, 1",
    )?;
    println!("skill\thinted\tgray\tloaded\tloaded_after_hint");
    let mut rows = st.query([])?;
    let (mut hints, mut used) = (0i64, 0i64);
    while let Some(r) = rows.next()? {
        let (h, g, l, u): (i64, i64, i64, i64) = (r.get(1)?, r.get(2)?, r.get(3)?, r.get(4)?);
        hints += h + g;
        used += u;
        println!("{}\t{h}\t{g}\t{l}\t{u}", r.get::<_, String>(0)?);
    }
    eprintln!("total: {hints} hints, {used} loads after a hint");
    Ok(())
}

/// Find the skill folders of a live setup and write the corpus links (see live.rs).
fn cmd_sync(a: &Args) -> Result<()> {
    let home = a.get("home").unwrap_or_else(|| env("HOME", "/root"));
    let out = a.get("out").ok_or_else(|| anyhow!("--out"))?;
    let rep = live::sync(
        &PathBuf::from(home),
        &PathBuf::from(out),
        &a.get("list").unwrap_or("keep".into()),
        a.get("core").as_deref(),
        a.get("manifest").map(PathBuf::from).as_deref(),
        &a.get("manual").unwrap_or("hint".into()),
    )?;
    println!("{rep}");
    Ok(())
}

/// The description optimizer (see optimize.rs).
fn cmd_optimize(a: &Args) -> Result<()> {
    let sub = a.words.first().map(String::as_str).unwrap_or("status");
    let need = |k: &str| a.get(k).map(PathBuf::from).ok_or_else(|| anyhow!("--{k}"));
    let (overlay, state) = (need("overlay")?, need("state")?);
    let num = |k: &str, d: &str| a.get(k).unwrap_or(d.into()).parse::<usize>();
    match sub {
        "status" => println!("{}", optimize::status(&a.db(), &overlay, &state)?),
        "log" => print!(
            "{}",
            optimize::log(
                &state,
                a.get("run").as_deref(),
                a.get("skill").as_deref(),
                num("n", "40")?
            )
        ),
        "show" => {
            let id = a.words.get(1).ok_or_else(|| anyhow!("give a skill name"))?;
            print!("{}", optimize::show(&state, &overlay, id)?);
        }
        "run" | "revert" => {
            let route = route_cfg(&Value::Null)?;
            let o = optimize::Opts {
                db: a.db(),
                build: build_opts(a)?,
                overlay,
                state,
                recipe: a.get("recipe").map(PathBuf::from).unwrap_or_default(),
                none_prompts: a.get("none-prompts").map(PathBuf::from),
                llm_cmd: env("KUMODESU_LLM_CMD", optimize::DEFAULT_LLM_CMD),
                rewrite_model: env("KUMODESU_OPT_REWRITE_MODEL", "haiku"),
                prompt_model: env("KUMODESU_OPT_PROMPT_MODEL", "haiku"),
                margin: a.get("margin").unwrap_or("2".into()).parse()?,
                per_skill: num("per-skill", "8")?,
                max: num("max", "20")?,
                only: a
                    .get("only")
                    .map(|s| s.split(',').map(|x| x.trim().to_string()).collect())
                    .unwrap_or_default(),
                again: a.get("again").is_some(),
                dry_run: a.get("dry-run").is_some(),
                keep_index: a.get("keep-index").is_some(),
                search: num("search", "40")?,
                replay: a.get("replay"),
                jobs: num("jobs", "3")?,
                timeout_s: env("KUMODESU_OPT_TIMEOUT_S", "300").parse().unwrap_or(300),
                registered: registered(&env("SKV_REGISTERED", "")),
                route,
            };
            let mut emb = embedder()?;
            let out = if sub == "run" {
                if !o.recipe.is_file() {
                    bail!("give the recipe file with --recipe");
                }
                optimize::run(&o, &mut emb)?
            } else {
                optimize::revert(&o, &mut emb, &a.words[1..], a.get("all").is_some())?
            };
            println!("{out}");
        }
        _ => bail!("unknown optimize command {sub}: use run, status, log, show or revert"),
    }
    Ok(())
}

/// A reader such as `grep -q` or `head` can close the pipe before the output ends. Then `println!`
/// panics. That is not an error of the command: the reader has all that it wanted. Stop with exit
/// code 0 and no message.
fn quiet_broken_pipe() {
    let default = std::panic::take_hook();
    std::panic::set_hook(Box::new(move |info| {
        let p = info.payload();
        let msg = p
            .downcast_ref::<String>()
            .map(String::as_str)
            .or_else(|| p.downcast_ref::<&str>().copied())
            .unwrap_or("");
        if msg.starts_with("failed printing to stdout") && msg.contains("Broken pipe") {
            std::process::exit(0);
        }
        default(info);
    }));
}

fn main() {
    let argv: Vec<String> = std::env::args().skip(1).collect();
    let Some(cmd) = argv.first().cloned() else {
        eprintln!(
            "usage: skv-rs build|search|dump|hook-prompt|hook-session|serve|log-load|usage|sync|optimize"
        );
        std::process::exit(2);
    };
    let a = Args::parse(&argv[1..]);
    if cmd != "serve" {
        quiet_broken_pipe();
    }
    let r = match cmd.as_str() {
        "build" => cmd_build(&a),
        "search" => cmd_search(&a),
        "dump" => cmd_dump(&a),
        "feats" => cmd_feats(&a),
        "hook-prompt" => cmd_hook_prompt(),
        "hook-session" => cmd_hook_session(),
        "serve" => cmd_serve(&a),
        "log-load" => cmd_log_load(),
        "usage" => cmd_usage(&a),
        "sync" => cmd_sync(&a),
        "optimize" => cmd_optimize(&a),
        _ => Err(anyhow!("unknown command {cmd}")),
    };
    if let Err(e) = r {
        // a hook must never block a prompt: hooks print the error and exit 0
        eprintln!("skv-rs error: {e:#}");
        let _ = std::io::stderr().flush();
        if !cmd.starts_with("hook-") && cmd != "log-load" {
            std::process::exit(1);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::{skill_ids, skill_path, skip};
    use serde_json::json;

    #[test]
    fn skill_tool_names_map_to_index_ids() {
        assert_eq!(skill_ids("docx"), ["docx"]);
        assert_eq!(skill_ids("claude-mem:do"), ["claude-mem-do", "do"]);
    }

    #[test]
    fn only_a_skill_file_counts_as_a_load() {
        let read = |p: &str| json!({"tool_name": "Read", "tool_input": {"file_path": p}});
        assert_eq!(
            skill_path(&read("/home/u/.claude/skills/docx/SKILL.md")),
            Some("/home/u/.claude/skills/docx/SKILL.md")
        );
        assert_eq!(skill_path(&read("/home/u/project/README.md")), None);
        assert_eq!(skill_path(&json!({"tool_name": "Read"})), None);
    }

    #[test]
    fn skip_is_true_for_short_prompts_and_slash_commands() {
        assert!(skip("fix it"));
        assert!(skip("/compact keep the plan and the open items"));
        assert!(!skip("make a slide deck for the board meeting"));
    }

    #[test]
    fn skip_is_true_for_messages_that_the_user_did_not_write() {
        assert!(skip(
            "<task-notification>\n<task-id>b1</task-id>\n<summary>Background command completed</summary>"
        ));
        assert!(skip(
            "[SYSTEM NOTIFICATION - NOT USER INPUT] a background agent completed the handoff"
        ));
        assert!(skip(
            "This session is being continued from a previous conversation that ran out of context."
        ));
        assert!(!skip(
            "this session must hand the work off to a background agent"
        ));
    }
}
