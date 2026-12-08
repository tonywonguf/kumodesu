//! Find the skill folders of a live Claude Code setup and make the corpus folder for `build`.
//!
//! skv-rs sync --home DIR --out DIR [--list keep|core|none] [--core FILE] [--manifest FILE]
//!              [--manual hint|skip]
//!
//! The command only reads the setup. It writes these files into the --out folder:
//!   corpus/ID          a link to each skill folder (the --corpus folder for `build`)
//!   sources.json       one record for each skill: id, names, source, folder, list state
//!   registered.txt     the ids that the model can load with the Skill tool
//!   overrides.json     the `skillOverrides` object that makes the native list small
//!
//! The native skill settings of the user always win:
//!   - A `skillOverrides` entry that the user wrote stays as it is. overrides.json never has
//!     an entry for that skill. --manifest FILE names the install record. Its `overrides` object
//!     has the entries that Kumodesu wrote, so the command can tell the two types apart.
//!   - A skill that the user set to `off` or `user-invocable-only` is not indexed. The user
//!     decided that the model must not start it, so the hook must not show it.
//!   - A skill with `disable-model-invocation: true` in its frontmatter is for the user to
//!     start. --manual skip does not index these skills. --manual hint (the default) does.
//!
//! The ids agree with `prototype/bench/build_corpus.py`, so the example prompts in
//! `prototype/data/examples` fit the live skills.

use anyhow::{Context, Result, bail};
use regex::Regex;
use serde_json::{Value, json};
use std::collections::{BTreeMap, HashSet};
use std::path::{Path, PathBuf};

/// Names of the built-in skills. A local skill with one of these names is not indexed.
const BUILTIN: &[&str] = &[
    "design",
    "design-sync",
    "dataviz",
    "update-config",
    "verify",
    "debug",
    "code-review",
    "simplify",
    "batch",
    "fewer-permission-prompts",
    "doctor",
    "loop",
    "schedule",
    "claude-api",
    "run",
    "run-skill-generator",
    "plugin-authoring",
    "init",
    "security-review",
    "keybindings-help",
    "artifact-design",
    "artifact-diagramming",
    "artifact-capabilities",
];
const SKIP_DIRS: &[&str] = &[".git", "node_modules", "__pycache__", ".venv", "target"];

#[derive(Debug, Clone)]
pub struct Source {
    pub id: String,
    pub name: String,
    pub live_name: String,
    /// personal, synced, plugin, plugin-off or agents
    pub source: String,
    pub plugin: String,
    pub dir: PathBuf,
    /// true when Claude Code puts the skill in its native list
    pub listed: bool,
    pub list_chars: usize,
    /// true when the frontmatter has `disable-model-invocation: true`
    pub manual: bool,
}

fn read_json(p: &Path) -> Value {
    std::fs::read(p)
        .ok()
        .and_then(|b| serde_json::from_slice(&b).ok())
        .unwrap_or(Value::Null)
}

fn sorted_dirs(p: &Path) -> Vec<PathBuf> {
    let mut v: Vec<PathBuf> = std::fs::read_dir(p)
        .map(|r| r.filter_map(|e| e.ok().map(|e| e.path())).collect())
        .unwrap_or_default();
    v.sort();
    v
}

/// Each folder below `base` that has a SKILL.md. The search does not go into a skill folder.
fn walk_skills(base: &Path, out: &mut Vec<PathBuf>) {
    if base.join("SKILL.md").is_file() {
        out.push(base.to_path_buf());
        return;
    }
    for p in sorted_dirs(base) {
        let name = p.file_name().unwrap_or_default().to_string_lossy();
        if p.is_dir() && !SKIP_DIRS.contains(&name.as_ref()) {
            walk_skills(&p, out);
        }
    }
}

/// The `name`, the list text (description and when_to_use) and the flag
/// `disable-model-invocation` from the frontmatter of a SKILL.md.
fn head(text: &str) -> Option<(String, String, bool)> {
    let fm = Regex::new(r"(?s)\A---\s*\n(.*?)\n---\s*\n?").unwrap();
    let h = fm.captures(text)?.get(1)?.as_str().to_string();
    let y: serde_yaml::Value = serde_yaml::from_str(&h).unwrap_or(serde_yaml::Value::Null);
    let get = |k: &str| -> String {
        match y.get(k) {
            Some(serde_yaml::Value::String(s)) => s.trim().to_string(),
            Some(x) if !x.is_null() => serde_yaml::to_string(x)
                .unwrap_or_default()
                .trim()
                .to_string(),
            _ => {
                // frontmatter that is not valid YAML: take the line "key: ..."
                let pre = format!("{k}:");
                h.lines()
                    .find_map(|l| l.strip_prefix(pre.as_str()))
                    .map(|r| r.trim().trim_matches(|c| c == '"' || c == '\'').to_string())
                    .unwrap_or_default()
            }
        }
    };
    Some((
        get("name"),
        format!("{} {}", get("description"), get("when_to_use"))
            .trim()
            .to_string(),
        get("disable-model-invocation").eq_ignore_ascii_case("true"),
    ))
}

fn clean_name(s: &str) -> String {
    let re = Regex::new(r"[^a-z0-9-]+").unwrap();
    re.replace_all(&s.to_lowercase(), "-")
        .trim_matches('-')
        .to_string()
}

/// All skills of the setup below `home`, in a fixed order: the personal folder, the synced
/// skills, the plugins, then `~/.agents/skills`. One skill folder and one id occur one time.
pub fn discover(home: &Path) -> Vec<Source> {
    let mut raw: Vec<(String, String, PathBuf)> = vec![]; // source, plugin, folder
    let skills = home.join(".claude/skills");
    for p in sorted_dirs(&skills) {
        if p.file_name().is_some_and(|n| n == "synced") {
            for acct in sorted_dirs(&p) {
                for s in sorted_dirs(&acct) {
                    if s.join("SKILL.md").is_file() {
                        raw.push(("synced".into(), "anthropic-skills".into(), s));
                    }
                }
            }
        } else if p.join("SKILL.md").is_file() {
            raw.push(("personal".into(), String::new(), p));
        }
    }
    let inst = read_json(&home.join(".claude/plugins/installed_plugins.json"));
    let enabled = read_json(&home.join(".claude/settings.json"));
    let plugins: BTreeMap<String, Value> = inst["plugins"]
        .as_object()
        .map(|m| m.iter().map(|(k, v)| (k.clone(), v.clone())).collect())
        .unwrap_or_default();
    for (key, val) in &plugins {
        let Some(base) = val[0]["installPath"].as_str() else {
            continue;
        };
        let plugin = key.split('@').next().unwrap_or(key).to_string();
        let on = enabled["enabledPlugins"][key].as_bool().unwrap_or(false);
        let mut found = vec![];
        walk_skills(Path::new(base), &mut found);
        for d in found {
            let kind = if on { "plugin" } else { "plugin-off" };
            raw.push((kind.into(), plugin.clone(), d));
        }
    }
    for p in sorted_dirs(&home.join(".agents/skills")) {
        if p.join("SKILL.md").is_file() {
            raw.push(("agents".into(), String::new(), p));
        }
    }
    let (mut out, mut seen_real, mut seen_id) = (vec![], HashSet::new(), HashSet::new());
    for (source, plugin, dir) in raw {
        let Ok(real) = std::fs::canonicalize(&dir) else {
            continue;
        };
        if !seen_real.insert(real.clone()) {
            continue;
        }
        let Ok(bytes) = std::fs::read(real.join("SKILL.md")) else {
            continue;
        };
        let Some((name, list_text, manual)) = head(&String::from_utf8_lossy(&bytes)) else {
            continue;
        };
        let folder = dir.file_name().unwrap_or_default().to_string_lossy();
        let name = clean_name(if name.is_empty() { &folder } else { &name });
        let mut id = name.clone();
        if !plugin.is_empty() && plugin != "anthropic-skills" {
            let short = match plugin.as_str() {
                "huggingface-skills" => "hf",
                "andrej-karpathy-skills" => "karpathy",
                p => p,
            };
            let first = plugin.split('-').next().unwrap_or("");
            if !(name.starts_with(short)
                || name.starts_with("huggingface")
                || name.starts_with(first))
            {
                id = format!("{short}-{name}");
            }
        }
        if id.is_empty() || BUILTIN.contains(&id.as_str()) || !seen_id.insert(id.clone()) {
            continue;
        }
        let live_name = if plugin.is_empty() {
            name.clone()
        } else {
            format!("{plugin}:{name}")
        };
        out.push(Source {
            id,
            live_name: live_name.clone(),
            // Claude Code does not put a skill with the flag in the list of the model
            listed: matches!(source.as_str(), "personal" | "synced" | "plugin") && !manual,
            manual,
            list_chars: live_name.chars().count() + list_text.chars().count(),
            name,
            source,
            plugin,
            dir: real,
        });
    }
    out
}

fn lines(p: &str) -> Vec<String> {
    std::fs::read_to_string(p)
        .map(|s| {
            s.lines()
                .map(|l| l.trim().to_string())
                .filter(|l| !l.is_empty() && !l.starts_with('#'))
                .collect()
        })
        .unwrap_or_default()
}

/// The `skillOverrides` entries that the user wrote: the entries of the settings file without
/// the entries that Kumodesu wrote (the `overrides` object of the install record). An entry
/// that the user changed after the install is an entry of the user.
pub fn user_overrides(home: &Path, manifest: Option<&Path>) -> BTreeMap<String, String> {
    let settings = read_json(&home.join(".claude/settings.json"));
    let own = manifest.map(read_json).unwrap_or(Value::Null);
    settings["skillOverrides"]
        .as_object()
        .map(|m| {
            m.iter()
                .filter(|(k, v)| own["overrides"][k.as_str()] != **v)
                .filter_map(|(k, v)| v.as_str().map(|v| (k.clone(), v.to_string())))
                .collect()
        })
        .unwrap_or_default()
}

/// Write the corpus links and the three data files. Returns a short report.
pub fn sync(
    home: &Path,
    out: &Path,
    list: &str,
    core_file: Option<&str>,
    manifest: Option<&Path>,
    manual: &str,
) -> Result<Value> {
    if !matches!(list, "keep" | "core" | "names" | "none") {
        bail!("--list must be keep, core, names or none");
    }
    if !matches!(manual, "hint" | "skip") {
        bail!("--manual must be hint or skip");
    }
    let user_ov = user_overrides(home, manifest);
    let src = discover(home);
    if src.is_empty() {
        bail!("no skill found below {}", home.display());
    }
    let core: Vec<String> = core_file.map(lines).unwrap_or_default();
    let corpus = out.join("corpus");
    std::fs::create_dir_all(&corpus).with_context(|| format!("make {}", corpus.display()))?;
    // remove the old links (only links: the command never removes a real folder)
    for p in sorted_dirs(&corpus) {
        if p.symlink_metadata()
            .is_ok_and(|m| m.file_type().is_symlink())
        {
            std::fs::remove_file(&p)?;
        }
    }
    let (mut registered, mut overrides) = (vec![], serde_json::Map::new());
    let mut recs = vec![];
    let mut by: BTreeMap<String, (usize, usize)> = BTreeMap::new();
    let (mut chars_before, mut chars_after) = (0usize, 0usize);
    let (mut user_off, mut user_kept, mut manual_n, mut indexed) = (vec![], vec![], 0usize, 0usize);
    for s in &src {
        // The key of an entry is the name of the skill. A plugin skill has the plugin name first.
        let user = user_ov.get(&s.name).or_else(|| user_ov.get(&s.live_name));
        if s.manual {
            manual_n += 1;
        }
        let state = match user.map(String::as_str) {
            Some("off") => "off-by-user",
            Some("user-invocable-only") => "user-only-by-user",
            _ if s.manual && manual == "skip" => "manual-skip",
            _ => "indexed",
        };
        if state != "indexed" {
            if user.is_some() {
                user_off.push(s.id.clone());
            }
            recs.push(json!({
                "id": s.id, "name": s.name, "live_name": s.live_name, "source": s.source,
                "plugin": s.plugin, "dir": s.dir, "listed": false, "hidden": false,
                "list_chars": s.list_chars, "manual": s.manual, "state": state,
                "user_override": user,
            }));
            continue;
        }
        indexed += 1;
        std::os::unix::fs::symlink(&s.dir, corpus.join(&s.id))
            .with_context(|| format!("link {}", s.id))?;
        // `skillOverrides` has no effect on plugin skills, so only the personal and the synced
        // skills can leave the native list through the settings file.
        let can_hide = matches!(s.source.as_str(), "personal" | "synced");
        let is_core = core.contains(&s.id) || core.contains(&s.name);
        // An entry of the user stays. Kumodesu does not write a second value for that skill.
        if user.is_some() {
            user_kept.push(s.id.clone());
        }
        let can_change = can_hide && user.is_none() && s.listed;
        let hide = can_change && (list == "none" || (matches!(list, "core" | "names") && !is_core));
        // In the list mode `names`, a core skill stays in the native list with its name only.
        // The Skill tool can load it, and the list has no description for it.
        let name_only = can_change && list == "names" && is_core;
        if hide {
            overrides.insert(s.name.clone(), json!("user-invocable-only"));
        } else if name_only {
            overrides.insert(s.name.clone(), json!("name-only"));
        }
        let in_list = s.listed && !hide;
        // the hook names the Skill tool only when the tool name is the id
        if in_list && s.live_name == s.id {
            registered.push(s.id.clone());
        }
        let e = by.entry(s.source.clone()).or_default();
        e.0 += 1;
        e.1 += s.list_chars;
        if s.listed {
            chars_before += s.list_chars;
        }
        if in_list {
            chars_after += if name_only {
                s.live_name.len()
            } else {
                s.list_chars
            };
        }
        recs.push(json!({
            "id": s.id, "name": s.name, "live_name": s.live_name, "source": s.source,
            "plugin": s.plugin, "dir": s.dir, "listed": s.listed, "hidden": hide,
            "name_only": name_only,
            "list_chars": s.list_chars, "manual": s.manual, "state": state,
            "user_override": user,
        }));
    }
    std::fs::write(
        out.join("sources.json"),
        serde_json::to_string_pretty(&recs)? + "\n",
    )?;
    std::fs::write(
        out.join("registered.txt"),
        registered
            .iter()
            .map(|s| format!("{s}\n"))
            .collect::<String>(),
    )?;
    std::fs::write(
        out.join("overrides.json"),
        serde_json::to_string_pretty(&Value::Object(overrides.clone()))? + "\n",
    )?;
    Ok(json!({
        "skills": indexed,
        "found": src.len(),
        "not_indexed_by_user_setting": user_off,
        "user_overrides_kept": user_kept,
        "manual": manual_n,
        "manual_mode": manual,
        "by_source": by.iter().map(|(k, v)| (k.clone(), json!({"skills": v.0, "list_chars": v.1}))).collect::<serde_json::Map<_, _>>(),
        "list": list,
        "hidden": overrides.values().filter(|v| *v == "user-invocable-only").count(),
        "name_only": overrides.values().filter(|v| *v == "name-only").count(),
        "registered": registered.len(),
        "list_chars_before": chars_before,
        "list_chars_after": chars_after,
    }))
}

#[cfg(test)]
mod tests {
    use super::*;

    /// A home folder with five personal skills and a settings file. Returns (home, out).
    fn setup(name: &str) -> (PathBuf, PathBuf) {
        let root = std::env::temp_dir().join(format!("skv-live-{}-{name}", std::process::id()));
        let _ = std::fs::remove_dir_all(&root);
        let (home, out) = (root.join("home"), root.join("out"));
        for (id, extra) in [
            ("s-off", ""),
            ("s-named", ""),
            ("s-useronly", ""),
            ("s-hidden", ""),
            ("s-plain", ""),
            ("s-manual", "disable-model-invocation: true\n"),
        ] {
            let d = home.join(".claude/skills").join(id);
            std::fs::create_dir_all(&d).unwrap();
            std::fs::write(
                d.join("SKILL.md"),
                format!(
                    "---\nname: {id}\ndescription: The test skill {id}.\n{extra}---\n\nText.\n"
                ),
            )
            .unwrap();
        }
        std::fs::create_dir_all(&out).unwrap();
        // "s-hidden" has the entry that an earlier Kumodesu install wrote. The other three
        // entries are entries of the user.
        std::fs::write(
            home.join(".claude/settings.json"),
            r#"{"skillOverrides": {"s-off": "off", "s-named": "name-only",
                "s-useronly": "user-invocable-only", "s-hidden": "user-invocable-only"}}"#,
        )
        .unwrap();
        std::fs::write(
            out.join("manifest.json"),
            r#"{"overrides": {"s-hidden": "user-invocable-only", "s-named": "user-invocable-only"}}"#,
        )
        .unwrap();
        (home, out)
    }

    fn state(out: &Path, id: &str) -> Value {
        let recs = read_json(&out.join("sources.json"));
        recs.as_array()
            .unwrap()
            .iter()
            .find(|r| r["id"] == id)
            .cloned()
            .unwrap()
    }

    #[test]
    fn entries_of_the_user_are_the_entries_that_kumodesu_did_not_write() {
        let (home, out) = setup("user");
        let all = user_overrides(&home, None);
        assert_eq!(all.len(), 4);
        let user = user_overrides(&home, Some(&out.join("manifest.json")));
        // "s-hidden" is an entry of Kumodesu. "s-named" was an entry of Kumodesu, but the user
        // changed its value, so it is an entry of the user now.
        assert_eq!(
            user.keys().collect::<Vec<_>>(),
            ["s-named", "s-off", "s-useronly"]
        );
    }

    #[test]
    fn sync_keeps_the_entries_of_the_user() {
        let (home, out) = setup("sync");
        let m = out.join("manifest.json");
        let rep = sync(&home, &out, "none", None, Some(&m), "hint").unwrap();
        assert_eq!(state(&out, "s-off")["state"], "off-by-user");
        assert_eq!(state(&out, "s-useronly")["state"], "user-only-by-user");
        assert_eq!(state(&out, "s-named")["state"], "indexed");
        assert_eq!(state(&out, "s-named")["user_override"], "name-only");
        assert_eq!(state(&out, "s-manual")["state"], "indexed");
        assert_eq!(state(&out, "s-manual")["manual"], true);
        assert_eq!(rep["skills"], 4);
        assert_eq!(rep["found"], 6);
        // a skill that the user turned off has no link in the corpus
        assert!(!out.join("corpus/s-off").exists());
        assert!(!out.join("corpus/s-useronly").exists());
        assert!(out.join("corpus/s-named").exists());
        // Kumodesu hides only the skills that have no entry of the user. A manual skill is not
        // in the native list, so it needs no entry.
        let ov = read_json(&out.join("overrides.json"));
        assert_eq!(
            ov.as_object().unwrap().keys().collect::<Vec<_>>(),
            ["s-hidden", "s-plain"]
        );
        // The Skill tool can load a name-only skill. It cannot load a hidden or a manual skill.
        let reg = std::fs::read_to_string(out.join("registered.txt")).unwrap();
        assert_eq!(reg, "s-named\n");
        let _ = std::fs::remove_dir_all(home.parent().unwrap());
    }

    #[test]
    fn list_mode_names_keeps_the_core_skills_with_the_name_only() {
        let (home, out) = setup("names");
        let core = out.join("core.txt");
        std::fs::write(&core, "s-plain\ns-off\ns-named\n").unwrap();
        let m = out.join("manifest.json");
        let rep = sync(&home, &out, "names", core.to_str(), Some(&m), "hint").unwrap();
        // A core skill with no entry of the user gets the value name-only. A skill that is not
        // a core skill goes out of the list. An entry of the user stays as it is.
        assert_eq!(
            read_json(&out.join("overrides.json")),
            json!({"s-hidden": "user-invocable-only", "s-plain": "name-only"})
        );
        assert_eq!(state(&out, "s-plain")["name_only"], true);
        assert_eq!(state(&out, "s-plain")["hidden"], false);
        assert_eq!(state(&out, "s-named")["name_only"], false);
        assert_eq!(state(&out, "s-off")["state"], "off-by-user");
        assert_eq!(rep["hidden"], 1);
        assert_eq!(rep["name_only"], 1);
        // The Skill tool can load a core skill, thus the hook can name the tool for it.
        let reg = std::fs::read_to_string(out.join("registered.txt")).unwrap();
        assert_eq!(reg, "s-named\ns-plain\n");
        // The list mode core keeps the full description of the core skill: it writes no entry.
        sync(&home, &out, "core", core.to_str(), Some(&m), "hint").unwrap();
        assert_eq!(
            read_json(&out.join("overrides.json")),
            json!({"s-hidden": "user-invocable-only"})
        );
        let _ = std::fs::remove_dir_all(home.parent().unwrap());
    }

    #[test]
    fn manual_mode_skip_does_not_index_a_manual_skill() {
        let (home, out) = setup("manual");
        let rep = sync(&home, &out, "keep", None, None, "skip").unwrap();
        assert_eq!(state(&out, "s-manual")["state"], "manual-skip");
        assert!(!out.join("corpus/s-manual").exists());
        assert_eq!(rep["manual"], 1);
        // list mode keep writes no entry
        assert_eq!(read_json(&out.join("overrides.json")), json!({}));
        assert!(sync(&home, &out, "keep", None, None, "other").is_err());
        let _ = std::fs::remove_dir_all(home.parent().unwrap());
    }
}
