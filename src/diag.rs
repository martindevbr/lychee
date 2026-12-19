//! Diagnostics: positions and compiler messages with a machine-applicable fix hint.

#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Pos {
    pub file: u16,
    pub line: u32,
    pub col: u32,
}

#[derive(Clone, Debug)]
pub struct Diag {
    pub pos: Pos,
    pub code: &'static str,
    pub msg: String,
    pub fix: String,
}

impl Diag {
    pub fn new(pos: Pos, code: &'static str, msg: impl Into<String>, fix: impl Into<String>) -> Diag {
        Diag { pos, code, msg: msg.into(), fix: fix.into() }
    }

    /// One line per diagnostic: `file:line:col CODE message | fix: hint`.
    pub fn text(&self, files: &[String]) -> String {
        let f = files.get(self.pos.file as usize).map(|s| s.as_str()).unwrap_or("?");
        let mut s = format!("{}:{}:{} {} {}", f, self.pos.line, self.pos.col, self.code, self.msg);
        if !self.fix.is_empty() {
            s.push_str(" | fix: ");
            s.push_str(&self.fix);
        }
        s
    }

    pub fn json(&self, files: &[String]) -> String {
        let f = files.get(self.pos.file as usize).map(|s| s.as_str()).unwrap_or("?");
        format!(
            "{{\"file\":{},\"line\":{},\"col\":{},\"code\":\"{}\",\"msg\":{},\"fix\":{}}}",
            quote(f),
            self.pos.line,
            self.pos.col,
            self.code,
            quote(&self.msg),
            quote(&self.fix)
        )
    }
}

fn quote(s: &str) -> String {
    let mut o = String::from("\"");
    for c in s.chars() {
        match c {
            '"' => o.push_str("\\\""),
            '\\' => o.push_str("\\\\"),
            '\n' => o.push_str("\\n"),
            '\r' => o.push_str("\\r"),
            '\t' => o.push_str("\\t"),
            c if (c as u32) < 0x20 => o.push_str(&format!("\\u{:04x}", c as u32)),
            c => o.push(c),
        }
    }
    o.push('"');
    o
}

/// Closest candidate by edit distance, used for "did you mean" hints.
pub fn nearest<'a>(name: &str, cands: impl Iterator<Item = &'a String>) -> Option<String> {
    let mut best: Option<(usize, &String)> = None;
    for c in cands {
        let d = distance(name, c);
        if d <= 2.max(name.len() / 3) && best.map_or(true, |b| d < b.0 || (d == b.0 && c < b.1)) {
            best = Some((d, c));
        }
    }
    best.map(|b| b.1.clone())
}

fn distance(a: &str, b: &str) -> usize {
    let a: Vec<char> = a.chars().collect();
    let b: Vec<char> = b.chars().collect();
    let mut prev: Vec<usize> = (0..=b.len()).collect();
    for i in 1..=a.len() {
        let mut cur = vec![i; b.len() + 1];
        for j in 1..=b.len() {
            let sub = prev[j - 1] + if a[i - 1] == b[j - 1] { 0 } else { 1 };
            cur[j] = sub.min(prev[j] + 1).min(cur[j - 1] + 1);
        }
        prev = cur;
    }
    prev[b.len()]
}
