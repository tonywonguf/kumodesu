//! Text functions. Each one gives the same result as its twin in skv/core.py.

use regex::Regex;
use std::collections::HashSet;
use std::sync::OnceLock;

const STOP_TEXT: &str = "a an the and or of to in on for with is are be this that it as at by from i you my me we can could \
would should do does did please want need like just so if then how what when which will have has had \
make get use using there here about into out up also some any all not no yes yeah okay ok go ahead \
kind sort thing things stuff really actually basically its it's im i'm dont don't know think let lets \
see way now them they their our your";

fn stop() -> &'static HashSet<&'static str> {
    static S: OnceLock<HashSet<&'static str>> = OnceLock::new();
    S.get_or_init(|| STOP_TEXT.split_whitespace().collect())
}

pub fn stem(w: &str) -> String {
    let n = w.chars().count();
    if n > 5 && w.ends_with("ing") {
        return w[..w.len() - 3].to_string();
    }
    if n > 4 && w.ends_with("ies") {
        return format!("{}y", &w[..w.len() - 3]);
    }
    if n > 4 && w.ends_with("ed") {
        return w[..w.len() - 2].to_string();
    }
    if n > 3 && w.ends_with('s') && !w.ends_with("ss") {
        return w[..w.len() - 1].to_string();
    }
    w.to_string()
}

/// Same as core.tokens: lower case, split, strip dots, drop stop words, stem.
pub fn tokens(text: &str) -> Vec<String> {
    let low = text.to_lowercase().replace(['-', '_'], " ");
    let b = low.as_bytes();
    let mut out = Vec::new();
    let mut i = 0;
    let start_ok = |c: u8| c.is_ascii_lowercase() || c.is_ascii_digit();
    let cont_ok = |c: u8| start_ok(c) || c == b'+' || c == b'#' || c == b'.';
    while i < b.len() {
        if start_ok(b[i]) {
            let s = i;
            i += 1;
            while i < b.len() && cont_ok(b[i]) {
                i += 1;
            }
            let w = low[s..i].trim_matches('.');
            if !w.is_empty() && !stop().contains(w) && w.chars().count() > 1 {
                out.push(stem(w));
            }
        } else {
            i += 1;
        }
    }
    out
}

/// Same as core.windows: word windows of 120 words, step 80.
pub fn windows(text: &str) -> Vec<String> {
    let w: Vec<&str> = text.split_whitespace().collect();
    let (size, step) = (120usize, 80usize);
    if w.len() <= size {
        return vec![text.to_string()];
    }
    let end = std::cmp::max(1, w.len() + step - size);
    (0..end)
        .step_by(step)
        .map(|i| w[i..std::cmp::min(i + size, w.len())].join(" "))
        .collect()
}

/// Same as core.parts: the windows, then the sentences and clauses of four words or more.
pub fn parts(text: &str, split: bool, max_parts: usize) -> Vec<String> {
    static RE: OnceLock<Regex> = OnceLock::new();
    let re =
        RE.get_or_init(|| Regex::new(r"([.?!;])\s+|,\s+|\s+(?:and|then|also|but)\s+").unwrap());
    let mut out = windows(text);
    if split {
        let mut segs = Vec::new();
        let mut last = 0;
        for c in re.captures_iter(text) {
            let m = c.get(0).unwrap();
            // the punctuation stays with the sentence, as with the look-behind in Python
            let end = c.get(1).map(|g| g.end()).unwrap_or(m.start());
            segs.push(&text[last..end]);
            last = m.end();
        }
        segs.push(&text[last..]);
        for seg in segs {
            let seg = seg.trim();
            if seg.split_whitespace().count() >= 4 && !out.iter().any(|o| o == seg) {
                out.push(seg.to_string());
            }
        }
    }
    out.truncate(max_parts);
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn tok() {
        assert_eq!(
            tokens("Making the PowerPoint decks, c++ and node.js!"),
            vec!["mak", "powerpoint", "deck", "c++", "node.j"]
        );
    }
    #[test]
    fn split() {
        let p = parts(
            "fix the login bug in the app. then write a short report for the team",
            true,
            12,
        );
        assert_eq!(p.len(), 3);
        assert_eq!(p[1], "fix the login bug in the app.");
    }
}
