//! Language server: `lychee lsp` speaks the Language Server Protocol 3.17 on stdin and
//! stdout. Every change rechecks the document with the compiler's own lexer, parser and
//! checker. The checker records local declarations and the type of every expression, and
//! the queries (hover, definition, completion and the rest) are answered from that record
//! and from the tokens of each file.

use crate::ast::*;
use crate::check::{self, Decl, Note, Record, Target, Written};
use crate::diag::{Diag, Edit, Pos};
use crate::lexer::{self, Part, Tok, Token};
use crate::{entry_source, Ide, Loader, Mode, Os, HOST, MAIN_FILE, OS_LINUX, OS_WINDOWS, PRELUDE, STD, VERSION};
use std::cell::RefCell;
use std::collections::HashMap;
use std::io::{BufRead, Write};
use std::panic::{catch_unwind, AssertUnwindSafe};
use std::path::{Path, PathBuf};
use std::rc::Rc;

// ---- JSON ----

#[derive(Clone, Debug, PartialEq)]
pub enum Json {
    Null,
    Bool(bool),
    Num(f64),
    Str(String),
    Arr(Vec<Json>),
    Obj(Vec<(String, Json)>),
}

static NULL: Json = Json::Null;

impl Json {
    pub fn get(&self, key: &str) -> &Json {
        if let Json::Obj(m) = self {
            if let Some((_, v)) = m.iter().find(|(k, _)| k == key) {
                return v;
            }
        }
        &NULL
    }
    /// A nested member: `j.at("position.line")`.
    pub fn at(&self, path: &str) -> &Json {
        path.split('.').fold(self, |j, k| j.get(k))
    }
    pub fn str(&self) -> Option<&str> {
        match self {
            Json::Str(s) => Some(s),
            _ => None,
        }
    }
    fn int(&self) -> Option<i64> {
        match self {
            Json::Num(n) => Some(*n as i64),
            _ => None,
        }
    }
    fn u32(&self) -> u32 {
        self.int().unwrap_or(0).max(0) as u32
    }
    pub fn items(&self) -> &[Json] {
        match self {
            Json::Arr(a) => a,
            _ => &[],
        }
    }
    pub fn text(&self) -> String {
        let mut o = String::new();
        self.write(&mut o);
        o
    }
    fn write(&self, o: &mut String) {
        match self {
            Json::Null => o.push_str("null"),
            Json::Bool(b) => o.push_str(if *b { "true" } else { "false" }),
            Json::Num(n) => {
                if n.fract() == 0.0 && n.abs() < 1e15 {
                    o.push_str(&(*n as i64).to_string())
                } else {
                    o.push_str(&n.to_string())
                }
            }
            Json::Str(s) => quote_into(s, o),
            Json::Arr(a) => {
                o.push('[');
                for (i, v) in a.iter().enumerate() {
                    if i > 0 {
                        o.push(',');
                    }
                    v.write(o);
                }
                o.push(']');
            }
            Json::Obj(m) => {
                o.push('{');
                for (i, (k, v)) in m.iter().enumerate() {
                    if i > 0 {
                        o.push(',');
                    }
                    quote_into(k, o);
                    o.push(':');
                    v.write(o);
                }
                o.push('}');
            }
        }
    }
}

fn quote_into(s: &str, o: &mut String) {
    o.push('"');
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
}

fn obj(pairs: Vec<(&str, Json)>) -> Json {
    Json::Obj(pairs.into_iter().map(|(k, v)| (k.to_string(), v)).collect())
}

fn js(s: impl Into<String>) -> Json {
    Json::Str(s.into())
}

fn num(n: impl Into<f64>) -> Json {
    Json::Num(n.into())
}

pub fn parse_json(s: &str) -> Result<Json, String> {
    let mut p = JsonParser { b: s.as_bytes(), i: 0 };
    let v = p.value()?;
    p.ws();
    if p.i != p.b.len() {
        return Err(format!("unexpected text at byte {}", p.i));
    }
    Ok(v)
}

struct JsonParser<'a> {
    b: &'a [u8],
    i: usize,
}

impl<'a> JsonParser<'a> {
    fn ws(&mut self) {
        while self.i < self.b.len() && matches!(self.b[self.i], b' ' | b'\t' | b'\n' | b'\r') {
            self.i += 1;
        }
    }
    fn eat(&mut self, c: u8) -> bool {
        self.ws();
        if self.b.get(self.i) == Some(&c) {
            self.i += 1;
            return true;
        }
        false
    }
    fn word(&mut self, w: &str, v: Json) -> Result<Json, String> {
        if self.b[self.i..].starts_with(w.as_bytes()) {
            self.i += w.len();
            return Ok(v);
        }
        Err(format!("bad literal at byte {}", self.i))
    }
    fn value(&mut self) -> Result<Json, String> {
        self.ws();
        match self.b.get(self.i) {
            None => Err("unexpected end of input".into()),
            Some(b'{') => {
                self.i += 1;
                let mut m = Vec::new();
                if self.eat(b'}') {
                    return Ok(Json::Obj(m));
                }
                loop {
                    self.ws();
                    let k = self.string()?;
                    if !self.eat(b':') {
                        return Err(format!("expected ':' at byte {}", self.i));
                    }
                    m.push((k, self.value()?));
                    if self.eat(b',') {
                        continue;
                    }
                    if self.eat(b'}') {
                        return Ok(Json::Obj(m));
                    }
                    return Err(format!("expected ',' or '}}' at byte {}", self.i));
                }
            }
            Some(b'[') => {
                self.i += 1;
                let mut a = Vec::new();
                if self.eat(b']') {
                    return Ok(Json::Arr(a));
                }
                loop {
                    a.push(self.value()?);
                    if self.eat(b',') {
                        continue;
                    }
                    if self.eat(b']') {
                        return Ok(Json::Arr(a));
                    }
                    return Err(format!("expected ',' or ']' at byte {}", self.i));
                }
            }
            Some(b'"') => Ok(Json::Str(self.string()?)),
            Some(b't') => self.word("true", Json::Bool(true)),
            Some(b'f') => self.word("false", Json::Bool(false)),
            Some(b'n') => self.word("null", Json::Null),
            Some(_) => {
                let start = self.i;
                while self.i < self.b.len() && matches!(self.b[self.i], b'-' | b'+' | b'.' | b'e' | b'E' | b'0'..=b'9') {
                    self.i += 1;
                }
                std::str::from_utf8(&self.b[start..self.i])
                    .ok()
                    .and_then(|t| t.parse::<f64>().ok())
                    .map(Json::Num)
                    .ok_or_else(|| format!("bad value at byte {}", start))
            }
        }
    }
    fn string(&mut self) -> Result<String, String> {
        if self.b.get(self.i) != Some(&b'"') {
            return Err(format!("expected a string at byte {}", self.i));
        }
        self.i += 1;
        let mut out: Vec<u8> = Vec::new();
        loop {
            let Some(&c) = self.b.get(self.i) else { return Err("unterminated string".into()) };
            self.i += 1;
            match c {
                b'"' => break,
                b'\\' => {
                    let Some(&e) = self.b.get(self.i) else { return Err("unterminated string".into()) };
                    self.i += 1;
                    match e {
                        b'n' => out.push(b'\n'),
                        b't' => out.push(b'\t'),
                        b'r' => out.push(b'\r'),
                        b'b' => out.push(8),
                        b'f' => out.push(12),
                        b'/' | b'\\' | b'"' => out.push(e),
                        b'u' => {
                            let mut cp = self.hex4()?;
                            if (0xD800..0xDC00).contains(&cp) && self.b[self.i..].starts_with(b"\\u") {
                                self.i += 2;
                                let lo = self.hex4()?;
                                cp = 0x10000 + ((cp - 0xD800) << 10) + (lo.wrapping_sub(0xDC00) & 0x3FF);
                            }
                            let ch = char::from_u32(cp).unwrap_or('\u{FFFD}');
                            let mut buf = [0; 4];
                            out.extend_from_slice(ch.encode_utf8(&mut buf).as_bytes());
                        }
                        _ => return Err(format!("bad escape at byte {}", self.i)),
                    }
                }
                c => out.push(c),
            }
        }
        String::from_utf8(out).map_err(|_| "string is not UTF-8".to_string())
    }
    fn hex4(&mut self) -> Result<u32, String> {
        let h = self
            .b
            .get(self.i..self.i + 4)
            .and_then(|h| std::str::from_utf8(h).ok())
            .and_then(|h| u32::from_str_radix(h, 16).ok())
            .ok_or_else(|| "bad \\u escape".to_string())?;
        self.i += 4;
        Ok(h)
    }
}

// ---- text positions ----

/// A file's text with its line starts. The compiler counts columns in bytes from 1; the
/// protocol counts lines from 0 and columns in UTF-16 units.
struct Text {
    src: String,
    starts: Vec<usize>,
}

impl Text {
    fn new(src: String) -> Text {
        let mut starts = vec![0];
        for (i, b) in src.bytes().enumerate() {
            if b == b'\n' {
                starts.push(i + 1);
            }
        }
        Text { src, starts }
    }

    /// Line `n`, counted from 1, without its line break.
    fn line(&self, n: u32) -> &str {
        let k = n.max(1) as usize - 1;
        let Some(&a) = self.starts.get(k) else { return "" };
        let b = self.starts.get(k + 1).map_or(self.src.len(), |e| e - 1);
        self.src[a..b.max(a)].trim_end_matches('\r')
    }

    /// Protocol position of a compiler position.
    fn lsp(&self, line: u32, col: u32) -> (u32, u32) {
        let l = self.line(line);
        let want = (col.max(1) - 1) as usize;
        let mut units = 0;
        for (i, c) in l.char_indices() {
            if i >= want {
                break;
            }
            units += c.len_utf16();
        }
        (line.max(1) - 1, units as u32)
    }

    /// Byte column, counted from 1, of a protocol position.
    fn col(&self, line0: u32, ch: u32) -> u32 {
        let l = self.line(line0 + 1);
        let mut units = 0;
        for (i, c) in l.char_indices() {
            if units >= ch as usize {
                return i as u32 + 1;
            }
            units += c.len_utf16();
        }
        l.len() as u32 + 1
    }

    /// Byte offset of a protocol position.
    fn offset(&self, line0: u32, ch: u32) -> usize {
        let Some(&start) = self.starts.get(line0 as usize) else { return self.src.len() };
        (start + (self.col(line0, ch) - 1) as usize).min(self.src.len())
    }

    fn range(&self, pos: Pos, len: u32) -> Json {
        let (l, c) = self.lsp(pos.line, pos.col);
        let (l2, c2) = self.lsp(pos.line, pos.col + len);
        lsp_range(l, c, l2, c2)
    }
}

fn lsp_range(l: u32, c: u32, l2: u32, c2: u32) -> Json {
    obj(vec![("start", obj(vec![("line", num(l)), ("character", num(c))])), ("end", obj(vec![("line", num(l2)), ("character", num(c2))]))])
}

fn utf16_len(s: &str) -> usize {
    s.chars().map(|c| c.len_utf16()).sum()
}

// ---- tokens ----

/// Lexes a file that may not lex: the line of each error is blanked out (keeping every
/// position) and lexing starts again, so one bad string does not hide the whole file.
pub fn lex_lenient(src: &str, file: u16) -> (Vec<Token>, Vec<Diag>) {
    let mut diags = Vec::new();
    let mut text = src.as_bytes().to_vec();
    loop {
        match lexer::lex(&text, file, 1, 1) {
            Ok(t) => return (t, diags),
            Err(d) => {
                let line = d.pos.line;
                diags.push(d);
                if diags.len() >= 20 {
                    return (vec![Token { tok: Tok::Eof, pos: Pos { file, line: 1, col: 1 } }], diags);
                }
                let mut l = 1;
                for b in text.iter_mut() {
                    if *b == b'\n' {
                        l += 1;
                    } else if l == line {
                        *b = b' ';
                    }
                }
            }
        }
    }
}

/// The tokens of a file in order, including the code inside `${ }` of strings.
fn flatten(toks: Vec<Token>, nested: bool, out: &mut Vec<Token>) {
    for t in toks {
        if nested && matches!(t.tok, Tok::Newline | Tok::Eof) {
            continue;
        }
        if let Tok::Str(parts) = &t.tok {
            let code: Vec<Vec<Token>> = parts
                .iter()
                .filter_map(|p| match p {
                    Part::Code(c) => Some(c.clone()),
                    _ => None,
                })
                .collect();
            out.push(t);
            for c in code {
                flatten(c, true, out);
            }
        } else {
            out.push(t);
        }
    }
}

fn tlen(t: &Token) -> u32 {
    match &t.tok {
        Tok::Ident(s) => s.len() as u32,
        Tok::Kw(k) => k.len() as u32,
        Tok::Sym(s) => s.len() as u32,
        _ => 1,
    }
}

fn ident(t: &Token) -> Option<&str> {
    match &t.tok {
        Tok::Ident(s) => Some(s),
        _ => None,
    }
}

fn is_sym(t: &Token, s: &str) -> bool {
    matches!(t.tok, Tok::Sym(x) if x == s)
}

fn before(a: Pos, b: Pos) -> bool {
    (a.line, a.col) < (b.line, b.col)
}

/// Index of the bracket that closes the one at `open`.
fn matching(toks: &[Token], open: usize) -> Option<usize> {
    let (o, c) = match toks.get(open)?.tok {
        Tok::Sym("(") => ("(", ")"),
        Tok::Sym("[") => ("[", "]"),
        Tok::Sym("{") => ("{", "}"),
        _ => return None,
    };
    let mut depth = 0;
    for (k, t) in toks.iter().enumerate().skip(open) {
        if is_sym(t, o) {
            depth += 1;
        } else if is_sym(t, c) {
            depth -= 1;
            if depth == 0 {
                return Some(k);
            }
        }
    }
    None
}

/// Index of the `{` of the innermost block around token `i`.
fn enclosing_brace(toks: &[Token], i: usize) -> Option<usize> {
    let mut depth = 0;
    for k in (0..i).rev() {
        if is_sym(&toks[k], "}") {
            depth += 1;
        } else if is_sym(&toks[k], "{") {
            if depth == 0 {
                return Some(k);
            }
            depth -= 1;
        }
    }
    None
}

fn str_text(t: &Token) -> String {
    match &t.tok {
        Tok::Str(parts) => parts
            .iter()
            .map(|p| match p {
                Part::Lit(b) => String::from_utf8_lossy(b).to_string(),
                Part::Code(_) => "${...}".to_string(),
            })
            .collect(),
        _ => String::new(),
    }
}

/// The text between the first `open` and the next `close`.
fn between(s: &str, open: char, close: char) -> Option<&str> {
    let a = s.find(open)? + open.len_utf8();
    let b = s[a..].find(close)? + a;
    Some(&s[a..b])
}

/// A name as written: without the `'` of a program's own version of a library function and
/// without the `@k` of a name defined in several files.
fn plain(name: &str) -> &str {
    crate::scope::written(name)
}

// ---- builtins ----

struct Builtin {
    name: &'static str,
    params: &'static [&'static str],
    ret: &'static str,
    doc: &'static str,
}

/// The functions the checker handles itself, which have no Lychee source to read docs from.
const BUILTINS: &[Builtin] = &[
    Builtin { name: "print", params: &["values..."], ret: "", doc: "Prints the values separated by spaces, without a line break. Any value prints: structs, enums, lists and maps in literal form." },
    Builtin { name: "println", params: &["values..."], ret: "", doc: "Prints the values separated by spaces, then a line break. With no values it prints an empty line." },
    Builtin { name: "eprintln", params: &["values..."], ret: "", doc: "Prints like println, to standard error." },
    Builtin { name: "len", params: &["x"], ret: "int", doc: "Length of a str (in bytes), a list or a map." },
    Builtin { name: "append", params: &["xs []T", "v T"], ret: "[]T", doc: "Adds `v` at the end of the list. Lists are shared, so `append(xs, v)` as a statement changes `xs` itself." },
    Builtin { name: "remove", params: &["xs []T", "i int"], ret: "[]T", doc: "Removes the item at index `i`, in place." },
    Builtin { name: "make", params: &["type", "n int"], ret: "", doc: "`make([]T, n)` is a list of n zero items (n must be 0 when the items are str, lists or structs). `make(map[K]V)` is an empty map." },
    Builtin { name: "str", params: &["x"], ret: "str", doc: "Text form of any value. A `[]byte` becomes its text." },
    Builtin { name: "int", params: &["x"], ret: "int", doc: "Converts a byte, a bool or a float (dropping the fraction) to int. Text is read with `parse_int(s)?`." },
    Builtin { name: "byte", params: &["x int"], ret: "byte", doc: "The lowest 8 bits of an int." },
    Builtin { name: "float", params: &["x int"], ret: "float", doc: "Converts an int to float. Text is read with `parse_float(s)?`." },
    Builtin { name: "sqrt", params: &["x float"], ret: "float", doc: "Square root." },
    Builtin { name: "has", params: &["m map[K]V", "key K"], ret: "bool", doc: "True when the map has the key." },
    Builtin { name: "delete", params: &["m map[K]V", "key K"], ret: "", doc: "Removes the key from the map." },
    Builtin { name: "keys", params: &["m map[K]V"], ret: "[]K", doc: "The keys of the map, as a new list." },
    Builtin { name: "embed", params: &["file str"], ret: "str", doc: "The contents of a file, read when the program is compiled and carried in the executable. The path is plain text in quotes, relative to the source file." },
    Builtin { name: "sort", params: &["xs []T", "before fn(T, T) bool"], ret: "", doc: "Sorts the list in place, keeping equal items in order. `before(a, b)` is true when `a` goes first." },
];

fn builtin(name: &str) -> Option<&'static Builtin> {
    BUILTINS.iter().find(|b| b.name == name)
}

/// Builtins that may be called with method syntax on a value of this type.
fn builtin_methods(t: &Type) -> &'static [&'static str] {
    match t {
        Type::Slice(_) => &["len", "append", "remove", "sort", "str"],
        Type::Map(..) => &["len", "has", "delete", "keys", "str"],
        Type::Str => &["len"],
        _ => &["str"],
    }
}

fn builtin_ret(name: &str, recv: Option<&Type>) -> Option<Type> {
    Some(match name {
        "len" => Type::Int,
        "str" | "embed" => Type::Str,
        "int" => Type::Int,
        "float" | "sqrt" => Type::Float,
        "byte" => Type::Byte,
        "has" => Type::Bool,
        "append" | "remove" => recv?.clone(),
        "keys" => match recv? {
            Type::Map(k, _) => Type::Slice(k.clone()),
            _ => return None,
        },
        _ => return None,
    })
}

const KEYWORDS: &[&str] = &[
    "fn", "struct", "enum", "match", "import", "const", "test", "extern", "if", "else", "while", "for", "in", "return", "fail", "break", "continue", "assert", "var", "true", "false", "none", "catch", "or",
];

const TYPES: &[&str] = &["int", "float", "byte", "bool", "str", "map"];

const SNIPPETS: &[(&str, &str, &str)] = &[
    ("fn", "fn ${1:name}(${2}) {\n\t$0\n}", "function"),
    ("main", "fn main() {\n\t$0\n}", "main function"),
    ("struct", "struct ${1:Name} {\n\t${2:field} ${3:int}\n}", "struct definition"),
    ("enum", "enum ${1:Name} {\n\t${2:Variant}(${3:int})\n\t${4:Empty}\n}", "enum definition"),
    ("match", "match ${1:value} {\n\t${2:Variant}(${3:x}) {\n\t\t$0\n\t}\n\telse { }\n}", "match on an enum"),
    ("for", "for ${1:i} in 0..${2:n} {\n\t$0\n}", "loop over a range"),
    ("foreach", "for ${1:x} in ${2:list} {\n\t$0\n}", "loop over a list"),
    ("if", "if ${1:cond} {\n\t$0\n}", "if block"),
    ("ifopt", "if ${1:v} := ${2:maybe} {\n\t$0\n}", "unwrap an optional"),
    ("while", "while ${1:cond} {\n\t$0\n}", "while loop"),
    ("catch", "catch e {\n\t$0\n}", "handle an error"),
    ("test", "test \"${1:name}\" {\n\tassert ${0:true}\n}", "test block"),
];

// ---- analysis ----

/// One check of a document and everything it imports.
struct Analysis {
    prog: Program,
    rec: Record,
    /// Errors of every loaded file.
    diags: Vec<Diag>,
    texts: Vec<Text>,
    /// What was loaded: standard module names and canonical paths of the user files.
    deps: Vec<String>,
    toks: RefCell<HashMap<u16, Rc<Vec<Token>>>>,
}

fn analyze(path: &Path, text: &str, open: Vec<(String, String)>) -> Analysis {
    let mut l = Loader::new(Some(Ide { open, ..Ide::default() }), HOST);
    let _ = l.add("std/prelude", PRELUDE, true, None);
    let layer = if HOST == Os::Linux { ("std/os_linux", OS_LINUX) } else { ("std/os_windows", OS_WINDOWS) };
    let _ = l.add(layer.0, layer.1, true, None);
    let display = path.to_string_lossy().replace('\\', "/");
    l.main_dir = Some(path.parent().map(|p| p.to_path_buf()).unwrap_or_default());
    let _ = l.add(&display, text, false, path.parent());
    l.finish();
    let ide = l.ide.take().unwrap_or_default();
    let mut syntax = ide.errors;
    // The entry also defines __cleanups, which the prelude calls.
    let entry = entry_source(&l, Mode::Check).unwrap_or_else(|d| {
        syntax.push(d);
        "fn __cleanups() {\n}\n".to_string()
    });
    let _ = l.add("<entry>", &entry, true, None);
    let deps = l.seen.clone();
    let mut prog = l.prog;
    let loaded = std::time::Instant::now();
    let (checked, rec) = check::check_recorded(&mut prog);
    if std::env::var("LYCHEE_TIME").is_ok() {
        eprintln!("lychee lsp: check {} us, {} notes", loaded.elapsed().as_micros(), rec.notes.len());
    }
    // A statement dropped after a syntax error leaves names undeclared and paths without a
    // return; later errors in that function are left out until the syntax is fixed.
    let start_of = |p: Pos| prog.funcs.iter().filter(|f| f.pos.file == p.file && !before(p, f.pos)).map(|f| f.pos).max_by_key(|q| (q.line, q.col));
    let broken: Vec<(Pos, Option<Pos>)> = syntax.iter().map(|d| (d.pos, start_of(d.pos))).collect();
    // Items that did not parse at all: uses of their names are not reported either.
    let mut lost: Vec<String> = Vec::new();
    if !syntax.is_empty() {
        for (file, src) in ide.sources.iter().enumerate() {
            if prog.trusted.get(file).copied().unwrap_or(true) {
                continue;
            }
            let toks = lex_lenient(src, file as u16).0;
            for w in toks.windows(2) {
                if let (Tok::Kw("fn" | "struct" | "enum" | "const"), Some(n)) = (&w[0].tok, ident(&w[1])) {
                    let known = prog.funcs.iter().any(|f| plain(&f.name) == n) || prog.structs.iter().any(|s| s.name == n) || prog.enums.iter().any(|e| e.name == n) || prog.consts.iter().any(|c| c.0 == n);
                    if w[0].pos.col == 1 && !known {
                        lost.push(format!("'{}'", n));
                    }
                }
            }
        }
    }
    let mut diags = syntax;
    for d in checked {
        let f = start_of(d.pos);
        let hidden = lost.iter().any(|n| d.msg.contains(n.as_str())) || f.is_some() && broken.iter().any(|(p, g)| *g == f && p.file == d.pos.file && (!before(d.pos, *p) || Some(d.pos) == f));
        if !hidden {
            diags.push(d);
        }
    }
    diags.sort_by_key(|d| (d.pos.file, d.pos.line, d.pos.col));
    let texts = ide.sources.into_iter().map(Text::new).collect();
    Analysis { prog, rec, diags, texts, deps, toks: RefCell::new(HashMap::new()) }
}

/// What a name in the source refers to.
#[derive(Clone, Debug, PartialEq)]
enum Sym {
    /// Function index and slot.
    Local(usize, usize),
    Func(String),
    /// Struct and field.
    Field(String, String),
    Variant(String),
    /// A struct or an enum.
    Type(String),
    Const(String),
    Builtin(String),
    /// Something without a name, shown by its type.
    Value(Type),
    Module(String),
}

/// A place in a file: file index, start, length in bytes.
type Spot = (u16, Pos, u32);

impl Analysis {
    fn text(&self, file: u16) -> &Text {
        static EMPTY: std::sync::OnceLock<Text> = std::sync::OnceLock::new();
        self.texts.get(file as usize).unwrap_or_else(|| EMPTY.get_or_init(|| Text::new(String::new())))
    }

    fn toks(&self, file: u16) -> Rc<Vec<Token>> {
        if let Some(t) = self.toks.borrow().get(&file) {
            return t.clone();
        }
        let mut out = Vec::new();
        flatten(lex_lenient(&self.text(file).src, file).0, false, &mut out);
        let rc = Rc::new(out);
        self.toks.borrow_mut().insert(file, rc.clone());
        rc
    }

    fn is_user(&self, file: u16) -> bool {
        !self.prog.trusted.get(file as usize).copied().unwrap_or(true)
    }

    /// The token under a position. A name wins over other tokens, and a cursor right after a
    /// name counts as on it.
    fn tok_at(&self, file: u16, line: u32, col: u32) -> Option<usize> {
        let toks = self.toks(file);
        let mut best: Option<(u8, usize)> = None;
        for (i, t) in toks.iter().enumerate() {
            if t.pos.line != line {
                continue;
            }
            let (a, b) = (t.pos.col, t.pos.col + tlen(t));
            let rank = if col >= a && col < b {
                if ident(t).is_some() {
                    3
                } else {
                    2
                }
            } else if col == b && ident(t).is_some() {
                1
            } else {
                continue;
            };
            if best.map_or(true, |(r, _)| rank > r) {
                best = Some((rank, i));
            }
        }
        best.map(|b| b.1)
    }

    /// First token at or after `from` that is the name `name`.
    fn name_after(&self, file: u16, from: Pos, name: &str) -> Option<Pos> {
        let toks = self.toks(file);
        let start = toks.partition_point(|t| before(t.pos, from));
        toks[start..].iter().take(400).find(|t| ident(t) == Some(name)).map(|t| t.pos)
    }

    fn index_of(&self, file: u16, pos: Pos) -> Option<usize> {
        let toks = self.toks(file);
        let k = toks.partition_point(|t| before(t.pos, pos));
        (k < toks.len() && toks[k].pos == pos).then_some(k)
    }

    /// Where the name of a local is written.
    fn decl_pos(&self, d: &Decl) -> Pos {
        self.name_after(d.pos.file, d.pos, &d.name).unwrap_or(d.pos)
    }

    /// Where the name of a noted expression is written: after the dot for `.name`.
    fn note_name(&self, n: &Note) -> Option<Spot> {
        let name = match &n.written {
            Written::Name(s) | Written::Call(s) | Written::Field(s) | Written::Method(s) | Written::Struct(s) => s,
            Written::Expr => return None,
        };
        let pos = match n.written {
            Written::Field(_) | Written::Method(_) => {
                let toks = self.toks(n.pos.file);
                let k = self.index_of(n.pos.file, n.pos)?;
                let t = toks.get(k + 1)?;
                if ident(t) != Some(name.as_str()) {
                    return None;
                }
                t.pos
            }
            // The arm `csv.Num(x)` is noted at `csv`.
            Written::Name(_) => {
                let toks = self.toks(n.pos.file);
                let k = self.index_of(n.pos.file, n.pos)?;
                match ident(&toks[k]) {
                    Some(w) if w == name => n.pos,
                    _ if toks.get(k + 1).map_or(false, |t| is_sym(t, ".")) && toks.get(k + 2).and_then(ident) == Some(name.as_str()) => toks[k + 2].pos,
                    _ => return None,
                }
            }
            _ => n.pos,
        };
        Some((n.pos.file, pos, name.len() as u32))
    }

    fn func_named(&self, name: &str) -> Option<&Func> {
        self.prog.funcs.iter().find(|f| f.name == name && !f.is_test)
    }

    /// The function a call written in `file` finds.
    fn func_called(&self, file: u16, name: &str) -> Option<&Func> {
        self.func_named(&self.internal(file, name)).or_else(|| self.func_named(name))
    }

    /// The internal name of a name written in `file` (`Row`, or `csv.Row` through an alias),
    /// or the name itself.
    fn internal(&self, file: u16, name: &str) -> String {
        if let Some((a, m)) = name.split_once('.') {
            return self.member(file, a, m).unwrap_or_else(|| name.to_string());
        }
        match self.prog.scopes.get(file as usize).and_then(|s| s.as_ref()).and_then(|s| s.names.get(name)) {
            Some(v) if v.len() == 1 => v[0].clone(),
            _ => name.to_string(),
        }
    }

    /// The file that `import "..." as a` names in `file`.
    fn alias(&self, file: u16, a: &str) -> Option<u16> {
        self.prog.scopes.get(file as usize)?.as_ref()?.aliases.get(a).copied()
    }

    /// The internal name of `a.name` written in `file`.
    fn member(&self, file: u16, a: &str, name: &str) -> Option<String> {
        let g = self.alias(file, a)?;
        let v = self.prog.exports.get(g as usize)?.get(name)?;
        if v.len() == 1 { Some(v[0].clone()) } else { None }
    }

    /// The import alias written at token `i` of `file`, unless a local has that name there.
    fn alias_at(&self, file: u16, i: usize) -> Option<u16> {
        let toks = self.toks(file);
        let t = toks.get(i)?;
        let a = ident(t)?;
        if i > 0 && is_sym(&toks[i - 1], ".") || !toks.get(i + 1).map_or(false, |n| is_sym(n, ".")) {
            return None;
        }
        if self.local_type(file, t.pos, a).is_some() {
            return None;
        }
        self.alias(file, a)
    }

    /// What an internal name of the program is.
    fn sym_of(&self, n: &str) -> Option<Sym> {
        if self.func_named(n).is_some() {
            return Some(Sym::Func(n.to_string()));
        }
        if self.struct_def(n).is_some() || self.enum_def(n).is_some() {
            return Some(Sym::Type(n.to_string()));
        }
        if self.enum_of_variant(n).is_some() {
            return Some(Sym::Variant(n.to_string()));
        }
        if self.prog.consts.iter().any(|c| c.0 == n) {
            return Some(Sym::Const(n.to_string()));
        }
        None
    }

    /// True when a definition with this internal name is seen in `file` without a prefix:
    /// always for the standard library.
    fn visible_def(&self, file: u16, n: &str) -> bool {
        let Some(Some(sc)) = self.prog.scopes.get(file as usize) else { return true };
        let w = plain(n);
        match sc.names.get(w) {
            Some(v) => v.iter().any(|x| x == n),
            None => !self.prog.homes.get(w).map_or(false, |d| d.iter().any(|x| x.1 == n)),
        }
    }

    /// The function a position is in.
    fn func_at(&self, file: u16, pos: Pos) -> Option<usize> {
        self.prog
            .funcs
            .iter()
            .enumerate()
            .filter(|(_, f)| f.pos.file == file && f.ext.is_none() && !before(pos, f.pos))
            .max_by_key(|(_, f)| (f.pos.line, f.pos.col))
            .map(|(i, _)| i)
    }

    /// Field or variant names inside the braces of the definition at `def`.
    fn members(&self, file: u16, def: Pos) -> Vec<(String, Pos)> {
        let toks = self.toks(file);
        let Some(start) = self.index_of(file, def) else { return Vec::new() };
        let Some(open) = (start..toks.len().min(start + 40)).find(|&k| is_sym(&toks[k], "{")) else { return Vec::new() };
        let close = matching(&toks, open).unwrap_or(toks.len() - 1);
        let mut out = Vec::new();
        let mut depth = 0;
        for k in open + 1..close {
            let t = &toks[k];
            if is_sym(t, "(") || is_sym(t, "[") {
                depth += 1;
            } else if is_sym(t, ")") || is_sym(t, "]") {
                depth -= 1;
            }
            let prev = &toks[k - 1];
            let starts = k == open + 1 || matches!(prev.tok, Tok::Newline | Tok::Sym(",") | Tok::Sym(";"));
            if let Some(n) = ident(t) {
                if depth == 0 && starts {
                    out.push((n.to_string(), t.pos));
                }
            }
        }
        out
    }

    /// The name token of a top-level `const`.
    fn const_def(&self, name: &str) -> Option<Spot> {
        let w = plain(name);
        for (i, (_, e)) in self.prog.consts.iter().enumerate() {
            if self.prog.consts[i].0 != name {
                continue;
            }
            let file = e.pos.file;
            let toks = self.toks(file);
            for k in 1..toks.len() {
                if ident(&toks[k]) == Some(w) && matches!(toks[k - 1].tok, Tok::Kw("const")) && toks[k - 1].pos.col == 1 {
                    return Some((file, toks[k].pos, w.len() as u32));
                }
            }
        }
        None
    }

    fn struct_def(&self, name: &str) -> Option<&StructDef> {
        self.prog.structs.iter().find(|s| s.name == name)
    }

    fn enum_def(&self, name: &str) -> Option<&EnumDef> {
        self.prog.enums.iter().find(|e| e.name == name)
    }

    fn enum_of_variant(&self, v: &str) -> Option<&EnumDef> {
        self.prog.enums.iter().find(|e| e.variants.iter().any(|x| x.0 == v))
    }

    /// `(position, variant)` of every match arm in a file.
    fn arms(&self, file: u16) -> Vec<(Pos, String)> {
        fn walk(body: &[Stmt], out: &mut Vec<(Pos, String)>) {
            for s in body {
                match &s.kind {
                    SK::If(_, a, b) | SK::IfLet(_, _, _, a, b) => {
                        walk(a, out);
                        walk(b, out);
                    }
                    SK::While(_, b) | SK::ForRange(_, _, _, _, _, b) | SK::ForEach(_, _, _, _, b) => walk(b, out),
                    SK::Match(_, arms, els, _) => {
                        for a in arms {
                            out.push((a.pos, a.variant.clone()));
                            walk(&a.body, out);
                        }
                        if let Some(e) = els {
                            walk(e, out);
                        }
                    }
                    _ => {}
                }
            }
        }
        let mut out = Vec::new();
        for f in self.prog.funcs.iter().filter(|f| f.pos.file == file) {
            walk(&f.body, &mut out);
        }
        out
    }

    /// For a name followed by `:` inside `Name{ }`: the struct.
    fn literal_key(&self, file: u16, i: usize) -> Option<String> {
        let toks = self.toks(file);
        if !toks.get(i + 1).map_or(false, |t| is_sym(t, ":")) {
            return None;
        }
        let mut depth = 0;
        for k in (0..i).rev() {
            let t = &toks[k];
            if is_sym(t, ")") || is_sym(t, "]") || is_sym(t, "}") {
                depth += 1;
            } else if is_sym(t, "(") || is_sym(t, "[") {
                if depth == 0 {
                    return None;
                }
                depth -= 1;
            } else if is_sym(t, "{") {
                if depth == 0 {
                    let s = ident(toks.get(k.checked_sub(1)?)?)?;
                    let s = match k >= 3 && is_sym(&toks[k - 2], ".") {
                        true => format!("{}.{}", ident(&toks[k - 3]).unwrap_or(""), s),
                        false => s.to_string(),
                    };
                    return self.struct_def(&self.internal(file, &s)).map(|d| d.name.clone());
                }
                depth -= 1;
            }
        }
        None
    }

    /// The keys written in the struct literal whose name is at `pos`.
    fn literal_keys(&self, file: u16, pos: Pos) -> Vec<(String, Pos)> {
        let toks = self.toks(file);
        let Some(k) = self.index_of(file, pos) else { return Vec::new() };
        if !toks.get(k + 1).map_or(false, |t| is_sym(t, "{")) {
            return Vec::new();
        }
        let close = matching(&toks, k + 1).unwrap_or(toks.len() - 1);
        let mut out = Vec::new();
        let mut depth = 0;
        for j in k + 2..close {
            let t = &toks[j];
            if is_sym(t, "(") || is_sym(t, "[") || is_sym(t, "{") {
                depth += 1;
            } else if is_sym(t, ")") || is_sym(t, "]") || is_sym(t, "}") {
                depth -= 1;
            }
            if depth == 0 && toks.get(j + 1).map_or(false, |n| is_sym(n, ":")) {
                if let Some(n) = ident(t) {
                    out.push((n.to_string(), t.pos));
                }
            }
        }
        out
    }

    /// A definition written at token `i`: function, struct, enum, field, variant or const.
    fn def_at(&self, file: u16, i: usize) -> Option<Sym> {
        let toks = self.toks(file);
        let t = &toks[i];
        let name = ident(t)?;
        for f in self.prog.funcs.iter().filter(|f| f.pos.file == file && !f.is_test && plain(&f.name) == name) {
            if self.name_after(file, f.pos, name) == Some(t.pos) {
                return Some(Sym::Func(f.name.clone()));
            }
        }
        for s in self.prog.structs.iter().filter(|s| s.pos.file == file) {
            if plain(&s.name) == name && self.name_after(file, s.pos, name) == Some(t.pos) {
                return Some(Sym::Type(s.name.clone()));
            }
            if self.members(file, s.pos).iter().any(|m| m.1 == t.pos) {
                return Some(Sym::Field(s.name.clone(), name.to_string()));
            }
        }
        for e in self.prog.enums.iter().filter(|e| e.pos.file == file) {
            if plain(&e.name) == name && self.name_after(file, e.pos, name) == Some(t.pos) {
                return Some(Sym::Type(e.name.clone()));
            }
            if self.members(file, e.pos).iter().any(|m| m.1 == t.pos) {
                let v = e.variants.iter().find(|v| plain(&v.0) == name).map_or(name.to_string(), |v| v.0.clone());
                return Some(Sym::Variant(v));
            }
        }
        if i > 0 && matches!(toks[i - 1].tok, Tok::Kw("const")) && toks[i - 1].pos.col == 1 {
            return Some(Sym::Const(self.internal(file, name)));
        }
        None
    }

    /// What the name at token `i` refers to.
    fn sym_at(&self, file: u16, i: usize) -> Option<Sym> {
        let toks = self.toks(file);
        let t = &toks[i];
        let name = ident(t)?;
        let after_dot = i > 0 && is_sym(&toks[i - 1], ".");
        // `csv.parse`: a name of the file imported as csv; `csv` itself names that file.
        if after_dot && i >= 2 {
            if let Some(g) = self.alias_at(file, i - 2) {
                let n = self.prog.exports.get(g as usize).and_then(|m| m.get(name)).filter(|v| v.len() == 1).map(|v| v[0].clone())?;
                return self.sym_of(&n);
            }
        }
        if let Some(g) = self.alias_at(file, i) {
            return Some(Sym::Module(self.prog.files[g as usize].clone()));
        }
        let at = if after_dot { toks[i - 1].pos } else { t.pos };
        let mut best: Option<&Note> = None;
        for n in self.rec.notes.iter().filter(|n| n.pos == at) {
            let fits = match &n.written {
                Written::Name(w) | Written::Call(w) | Written::Struct(w) => !after_dot && w == name,
                Written::Field(w) | Written::Method(w) => after_dot && w == name,
                Written::Expr => false,
            };
            if fits && best.map_or(true, |b| matches!(b.target, Target::None)) {
                best = Some(n);
            }
        }
        if let Some(n) = best {
            match &n.target {
                Target::Local(s) => return Some(Sym::Local(n.func, *s)),
                Target::Func(f) => return Some(Sym::Func(f.clone())),
                Target::Field(s, k) => {
                    if let Some(f) = self.struct_def(s).and_then(|d| d.fields.get(*k)) {
                        return Some(Sym::Field(s.clone(), f.0.clone()));
                    }
                }
                Target::Variant(v) => return Some(Sym::Variant(v.clone())),
                Target::None => match &n.written {
                    Written::Struct(s) => return Some(Sym::Type(s.clone())),
                    Written::Name(w) if self.prog.consts.iter().any(|c| c.0 == *w) => return Some(Sym::Const(w.clone())),
                    Written::Call(w) | Written::Method(w) if builtin(w).is_some() => return Some(Sym::Builtin(w.clone())),
                    _ => {}
                },
            }
        }
        if !after_dot {
            for d in self.rec.decls.iter().filter(|d| d.pos.file == file && d.name == name) {
                if self.decl_pos(d) == t.pos {
                    return Some(Sym::Local(d.func, d.slot));
                }
            }
            if let Some(s) = self.def_at(file, i) {
                return Some(s);
            }
            if let Some(s) = self.literal_key(file, i) {
                return Some(Sym::Field(s, name.to_string()));
            }
            let n = self.internal(file, name);
            if self.arms(file).iter().any(|a| a.0 == t.pos) {
                return Some(Sym::Variant(n));
            }
            if self.struct_def(&n).is_some() || self.enum_def(&n).is_some() {
                return Some(Sym::Type(n));
            }
            if self.enum_of_variant(&n).is_some() {
                return Some(Sym::Variant(n));
            }
            if self.prog.consts.iter().any(|c| c.0 == n) {
                return Some(Sym::Const(n));
            }
            if let Some(f) = self.func_called(file, name) {
                return Some(Sym::Func(f.name.clone()));
            }
            if builtin(name).is_some() {
                return Some(Sym::Builtin(name.to_string()));
            }
        }
        best.map(|n| Sym::Value(n.ty.clone()))
    }

    /// The symbol under a cursor and the span of its name.
    fn resolve(&self, file: u16, line: u32, col: u32) -> Option<(Sym, Spot)> {
        let l = self.text(file).line(line);
        if l.trim_start().starts_with("import") {
            if let (Some(a), Some(path)) = (l.find('"'), between(l, '"', '"')) {
                return Some((Sym::Module(path.to_string()), (file, Pos { file, line, col: a as u32 + 2 }, path.len() as u32)));
            }
        }
        let i = self.tok_at(file, line, col)?;
        let toks = self.toks(file);
        let t = &toks[i];
        let spot = (file, t.pos, tlen(t));
        if ident(t).is_none() {
            let n = self.rec.notes.iter().filter(|n| n.pos == t.pos).last()?;
            return Some((Sym::Value(n.ty.clone()), spot));
        }
        self.sym_at(file, i).map(|s| (s, spot))
    }

    fn local(&self, func: usize, slot: usize) -> Option<&Decl> {
        self.rec.decls.iter().find(|d| d.func == func && d.slot == slot)
    }

    /// Where a symbol is defined.
    fn definition(&self, sym: &Sym) -> Option<Spot> {
        match sym {
            Sym::Local(f, s) => {
                let d = self.local(*f, *s)?;
                Some((d.pos.file, self.decl_pos(d), d.name.len() as u32))
            }
            Sym::Func(name) => {
                let f = self.func_named(name)?;
                let n = plain(&f.name);
                Some((f.pos.file, self.name_after(f.pos.file, f.pos, n)?, n.len() as u32))
            }
            Sym::Field(s, field) => {
                let d = self.struct_def(s)?;
                let m = self.members(d.pos.file, d.pos).into_iter().find(|m| m.0 == *field)?;
                Some((d.pos.file, m.1, field.len() as u32))
            }
            Sym::Variant(v) => {
                let e = self.enum_of_variant(v)?;
                let w = plain(v);
                let m = self.members(e.pos.file, e.pos).into_iter().find(|m| m.0 == w)?;
                Some((e.pos.file, m.1, w.len() as u32))
            }
            Sym::Type(n) => {
                let pos = self.struct_def(n).map(|s| s.pos).or_else(|| self.enum_def(n).map(|e| e.pos))?;
                let w = plain(n);
                Some((pos.file, self.name_after(pos.file, pos, w)?, w.len() as u32))
            }
            Sym::Module(path) => {
                let f = self.prog.files.iter().position(|f| f == path)?;
                Some((f as u16, Pos { file: f as u16, line: 1, col: 1 }, 0))
            }
            Sym::Const(n) => self.const_def(n),
            _ => None,
        }
    }

    /// Every place a symbol is written in the program's own files, its definition included.
    fn references(&self, sym: &Sym) -> Vec<Spot> {
        let mut out: Vec<Spot> = Vec::new();
        if let Some(d) = self.definition(sym) {
            out.push(d);
        }
        let user = |f: u16| self.is_user(f);
        match sym {
            Sym::Local(f, s) => {
                for n in self.rec.notes.iter().filter(|n| n.func == *f && matches!(n.target, Target::Local(x) if x == *s)) {
                    out.extend(self.note_name(n));
                }
            }
            Sym::Func(name) => {
                for n in self.rec.notes.iter().filter(|n| user(n.pos.file) && matches!(&n.target, Target::Func(x) if x == name)) {
                    out.extend(self.note_name(n));
                }
            }
            Sym::Field(s, field) => {
                let k = self.struct_def(s).and_then(|d| d.fields.iter().position(|f| f.0 == *field));
                for n in self.rec.notes.iter().filter(|n| user(n.pos.file)) {
                    match (&n.target, &n.written) {
                        (Target::Field(x, i), _) if x == s && Some(*i) == k => out.extend(self.note_name(n)),
                        (_, Written::Struct(x)) if x == s => {
                            for (key, pos) in self.literal_keys(n.pos.file, n.pos) {
                                if key == *field {
                                    out.push((n.pos.file, pos, field.len() as u32));
                                }
                            }
                        }
                        _ => {}
                    }
                }
            }
            Sym::Variant(v) => {
                // Uses and match arms both have notes.
                for n in self.rec.notes.iter().filter(|n| user(n.pos.file) && matches!(&n.target, Target::Variant(x) if x == v)) {
                    out.extend(self.note_name(n));
                }
                // `csv.Num` and the `Num` of an arm written `csv.Num(x)`.
                let w = plain(v);
                for file in (0..self.texts.len() as u16).filter(|f| user(*f)) {
                    let toks = self.toks(file);
                    for k in 2..toks.len() {
                        if ident(&toks[k]) == Some(w) && is_sym(&toks[k - 1], ".") && self.alias_at(file, k - 2).is_some() && self.sym_at(file, k).as_ref() == Some(sym) {
                            out.push((file, toks[k].pos, w.len() as u32));
                        }
                    }
                }
            }
            Sym::Type(name) | Sym::Const(name) => {
                // Type names in annotations are not expressions; find them as tokens.
                let w = plain(name);
                for file in (0..self.texts.len() as u16).filter(|f| user(*f)) {
                    let toks = self.toks(file);
                    for (k, t) in toks.iter().enumerate() {
                        let qualified = k >= 2 && is_sym(&toks[k - 1], ".") && self.alias_at(file, k - 2).is_some();
                        if ident(t) == Some(w) && (qualified || !(k > 0 && is_sym(&toks[k - 1], "."))) {
                            let local = self.rec.notes.iter().any(|n| n.pos == t.pos && matches!(n.target, Target::Local(_)));
                            if !local && (self.sym_at(file, k).as_ref() == Some(sym) || self.def_at(file, k).as_ref() == Some(sym)) {
                                out.push((file, t.pos, w.len() as u32));
                            }
                        }
                    }
                }
            }
            _ => {}
        }
        out.sort_by_key(|s| (s.0, s.1.line, s.1.col));
        out.dedup();
        out
    }

    /// The `//` lines right above a line.
    fn doc(&self, file: u16, line: u32) -> String {
        let t = self.text(file);
        let mut lines = Vec::new();
        let mut l = line;
        while l > 1 {
            l -= 1;
            let s = t.line(l).trim();
            let Some(c) = s.strip_prefix("//") else { break };
            lines.push(c.strip_prefix(' ').unwrap_or(c).to_string());
        }
        lines.reverse();
        lines.join("\n")
    }

    fn module_of(&self, file: u16) -> String {
        let n = &self.prog.files[file as usize];
        if n == "std/prelude" || n.starts_with("std/os_") {
            "the core library".to_string()
        } else {
            format!("`{}`", n)
        }
    }

    fn hover(&self, sym: &Sym, main_dir: Option<&Path>) -> Option<String> {
        let code = |s: &str| format!("```lychee\n{}\n```", s);
        Some(match sym {
            Sym::Local(f, s) => {
                let d = self.local(*f, *s)?;
                let param = self.prog.funcs.get(*f).map_or(false, |func| func.pos == d.pos);
                format!("{}{}", code(&format!("{} {}", d.name, d.ty.show())), if param { "\n\nparameter" } else { "" })
            }
            Sym::Func(name) => {
                let f = self.func_named(name)?;
                let mut s = code(&sig_label(f).0);
                let doc = self.doc(f.pos.file, f.pos.line);
                if !doc.is_empty() {
                    s.push_str("\n\n");
                    s.push_str(&doc);
                }
                if !self.is_user(f.pos.file) {
                    s.push_str(&format!("\n\nFrom {}.", self.module_of(f.pos.file)));
                }
                s
            }
            Sym::Field(st, field) => {
                let d = self.struct_def(st)?;
                let ft = &d.fields.iter().find(|f| f.0 == *field)?.1;
                code(&format!("{}.{} {}", plain(st), field, ft.show()))
            }
            Sym::Variant(v) => {
                let e = self.enum_of_variant(v)?;
                let tys = &e.variants.iter().find(|x| x.0 == *v)?.1;
                format!("{}\n\nVariant of enum `{}`{}.", code(&variant_label(plain(v), tys)), plain(&e.name), self.from_file(e.pos.file))
            }
            Sym::Type(n) => {
                let (pos, body) = if let Some(s) = self.struct_def(n) {
                    let fs: Vec<String> = s.fields.iter().map(|f| format!("\t{} {}", f.0, f.1.show())).collect();
                    (s.pos, format!("struct {} {{\n{}\n}}", plain(n), fs.join("\n")))
                } else {
                    let e = self.enum_def(n)?;
                    let vs: Vec<String> = e.variants.iter().map(|v| format!("\t{}", variant_label(plain(&v.0), &v.1))).collect();
                    (e.pos, format!("enum {} {{\n{}\n}}", plain(n), vs.join("\n")))
                };
                let doc = self.doc(pos.file, pos.line);
                if doc.is_empty() {
                    code(&body)
                } else {
                    format!("{}\n\n{}", code(&body), doc)
                }
            }
            Sym::Const(n) => {
                let (_, e) = self.prog.consts.iter().find(|c| c.0 == *n)?;
                let v = match &e.kind {
                    EK::Int(v) => v.to_string(),
                    EK::Float(v) => v.to_string(),
                    EK::Bool(b) => b.to_string(),
                    EK::Str(s) => format!("{:?}", String::from_utf8_lossy(s)),
                    _ => "?".into(),
                };
                code(&format!("const {} = {}", plain(n), v))
            }
            Sym::Builtin(n) => {
                let b = builtin(n)?;
                format!("{}\n\n{}\n\nBuilt into the compiler.", code(&builtin_label(b).0), b.doc)
            }
            Sym::Value(t) => code(&t.show()),
            Sym::Module(path) => {
                let key = if path.starts_with("std/") {
                    path.clone()
                } else if crate::pkg::is_package(path) {
                    package_file(main_dir, path)?.to_string_lossy().to_string()
                } else {
                    main_dir.map_or(PathBuf::from(path), |d| d.join(path)).to_string_lossy().to_string()
                };
                let s = crate::summary(&key).ok()?;
                code(s.trim_end())
            }
        })
    }

    /// For a hover: " in `lib.lych`" for a name of another user file, which may be private.
    fn from_file(&self, file: u16) -> String {
        if file == MAIN_FILE || !self.is_user(file) {
            return String::new();
        }
        format!(" in `{}`", self.prog.files[file as usize].rsplit('/').next().unwrap_or(""))
    }

    /// Locals and parameters that can be named at a position, the innermost last.
    fn visible(&self, file: u16, at: Pos) -> Vec<&Decl> {
        let Some(fi) = self.func_at(file, at) else { return Vec::new() };
        let mut out: Vec<&Decl> = Vec::new();
        for d in self.rec.decls.iter().filter(|d| d.func == fi && d.name != "_" && !d.name.starts_with("__")) {
            let np = self.decl_pos(d);
            if !before(np, at) {
                continue;
            }
            if let Some(end) = self.scope_end(d, np) {
                if before(end, at) {
                    continue;
                }
            }
            out.retain(|o| o.name != d.name);
            out.push(d);
        }
        out
    }

    /// The closing brace of the block a local belongs to.
    fn scope_end(&self, d: &Decl, name: Pos) -> Option<Pos> {
        let file = d.pos.file;
        let toks = self.toks(file);
        let ni = self.index_of(file, name)?;
        let si = self.index_of(file, d.pos).unwrap_or(ni);
        // A loop variable, a parameter, `if v :=`, `catch e` and a match binding belong to
        // the block that follows; any other local to the block it is written in.
        let header = matches!(toks[si].tok, Tok::Kw("for") | Tok::Kw("if") | Tok::Kw("fn") | Tok::Kw("test"))
            || (ni > 0 && matches!(toks[ni - 1].tok, Tok::Kw("catch")))
            || (si != ni && ident(&toks[si]).is_some() && ni > 0 && matches!(toks[ni - 1].tok, Tok::Sym("(") | Tok::Sym(",")));
        let open = if header {
            let mut depth = 0;
            let mut found = None;
            for k in ni..toks.len() {
                let t = &toks[k];
                if is_sym(t, "(") || is_sym(t, "[") {
                    depth += 1;
                } else if is_sym(t, ")") || is_sym(t, "]") {
                    depth -= 1;
                } else if is_sym(t, "{") && depth == 0 {
                    found = Some(k);
                    break;
                }
            }
            found?
        } else {
            enclosing_brace(&toks, ni)?
        };
        matching(&toks, open).map(|k| toks[k].pos)
    }

    /// Type of a local named at a position.
    fn local_type(&self, file: u16, at: Pos, name: &str) -> Option<Type> {
        self.visible(file, at).into_iter().rev().find(|d| d.name == name).map(|d| d.ty.clone())
    }
}

fn sig_label(f: &Func) -> (String, Vec<(usize, usize)>) {
    sig_parts(&f.name, &f.params, &f.ret, f.fallible)
}

/// `fn name(a int, b str) !T`, with the span of each parameter in UTF-16 units.
fn sig_parts(name: &str, params: &[(String, Type)], ret: &Type, fallible: bool) -> (String, Vec<(usize, usize)>) {
    let mut s = format!("fn {}(", plain(name));
    let mut spans = Vec::new();
    for (i, (n, t)) in params.iter().enumerate() {
        if i > 0 {
            s.push_str(", ");
        }
        let a = utf16_len(&s);
        s.push_str(&format!("{} {}", n, t.show()));
        spans.push((a, utf16_len(&s)));
    }
    s.push(')');
    if fallible {
        s.push_str(" !");
    }
    if *ret != Type::Void {
        if !fallible {
            s.push(' ');
        }
        s.push_str(&ret.show());
    }
    (s, spans)
}

fn builtin_label(b: &Builtin) -> (String, Vec<(usize, usize)>) {
    let mut s = format!("fn {}(", b.name);
    let mut spans = Vec::new();
    for (i, p) in b.params.iter().enumerate() {
        if i > 0 {
            s.push_str(", ");
        }
        let a = utf16_len(&s);
        s.push_str(p);
        spans.push((a, utf16_len(&s)));
    }
    s.push(')');
    if !b.ret.is_empty() {
        s.push(' ');
        s.push_str(b.ret);
    }
    (s, spans)
}

fn variant_label(v: &str, tys: &[Type]) -> String {
    if tys.is_empty() {
        v.to_string()
    } else {
        let ts: Vec<String> = tys.iter().map(|t| t.show()).collect();
        format!("{}({})", v, ts.join(", "))
    }
}

// ---- paths and URIs ----

fn uri_to_path(uri: &str) -> PathBuf {
    let rest = uri.strip_prefix("file://").unwrap_or(uri);
    let b = rest.as_bytes();
    let mut bytes = Vec::new();
    let mut i = 0;
    while i < b.len() {
        let hex = |c: u8| (c as char).to_digit(16);
        if b[i] == b'%' && i + 2 < b.len() {
            if let (Some(h), Some(l)) = (hex(b[i + 1]), hex(b[i + 2])) {
                bytes.push((h * 16 + l) as u8);
                i += 3;
                continue;
            }
        }
        bytes.push(b[i]);
        i += 1;
    }
    let mut s = String::from_utf8_lossy(&bytes).to_string();
    let sb = s.as_bytes();
    if cfg!(windows) && sb.len() >= 3 && sb[0] == b'/' && sb[1].is_ascii_alphabetic() && sb[2] == b':' {
        s.remove(0);
    }
    PathBuf::from(s)
}

fn path_to_uri(p: &str) -> String {
    let s = p.replace('\\', "/");
    let s = s.trim_start_matches("//?/");
    let mut out = String::from("file://");
    if !s.starts_with('/') {
        out.push('/');
    }
    for b in s.bytes() {
        match b {
            b'A'..=b'Z' | b'a'..=b'z' | b'0'..=b'9' | b'-' | b'.' | b'_' | b'~' | b'/' | b':' => out.push(b as char),
            _ => out.push_str(&format!("%{:02X}", b)),
        }
    }
    out
}

fn canonical(p: &Path) -> String {
    p.canonicalize().unwrap_or_else(|_| p.to_path_buf()).to_string_lossy().to_string()
}

/// The embedded standard library is written out once to a temporary folder, so that "go to
/// definition" can open it.
fn std_dir() -> PathBuf {
    std::env::temp_dir().join(format!("lychee-{}", VERSION))
}

fn std_source(name: &str) -> Option<&'static str> {
    match name {
        "std/prelude" => Some(PRELUDE),
        "std/os_windows" => Some(OS_WINDOWS),
        "std/os_linux" => Some(OS_LINUX),
        _ => STD.iter().find(|s| s.0 == name).map(|s| s.1),
    }
}

fn std_file(name: &str) -> Option<PathBuf> {
    let src = std_source(name)?;
    let path = std_dir().join(format!("{}.lych", name));
    if std::fs::metadata(&path).map(|m| m.len() as usize != src.len()).unwrap_or(true) {
        let _ = std::fs::create_dir_all(path.parent()?);
        std::fs::write(&path, src).ok()?;
    }
    Some(path)
}

// ---- the server ----

struct Doc {
    uri: String,
    path: PathBuf,
    canon: String,
    text: String,
    an: Option<Rc<Analysis>>,
    dirty: bool,
}

struct Server {
    docs: Vec<Doc>,
    shutdown: bool,
    exit: Option<i32>,
    snippets: bool,
    /// Functions of the standard modules, for completion with an automatic import.
    std_funcs: Option<Vec<(&'static str, Func)>>,
}

type Reply = Result<Json, (i64, String)>;

fn send(msg: &Json) {
    let body = msg.text();
    let mut out = std::io::stdout().lock();
    let _ = write!(out, "Content-Length: {}\r\n\r\n{}", body.len(), body);
    let _ = out.flush();
}

fn read_message(r: &mut impl BufRead) -> Option<String> {
    let mut len: Option<usize> = None;
    loop {
        let mut line = String::new();
        if r.read_line(&mut line).ok()? == 0 {
            return None;
        }
        let line = line.trim_end();
        if line.is_empty() {
            if len.is_some() {
                break;
            }
            continue;
        }
        if let Some(v) = line.strip_prefix("Content-Length:") {
            len = v.trim().parse().ok();
        }
    }
    let mut buf = vec![0; len?];
    r.read_exact(&mut buf).ok()?;
    Some(String::from_utf8_lossy(&buf).to_string())
}

/// Runs the server until the client sends `exit` or closes stdin. Returns the exit code.
pub fn run() -> i32 {
    let (tx, rx) = std::sync::mpsc::channel::<Json>();
    std::thread::spawn(move || {
        let stdin = std::io::stdin();
        let mut r = stdin.lock();
        while let Some(m) = read_message(&mut r) {
            match parse_json(&m) {
                Ok(j) => {
                    if tx.send(j).is_err() {
                        break;
                    }
                }
                Err(e) => eprintln!("lychee lsp: bad message: {}", e),
            }
        }
    });
    let mut s = Server { docs: Vec::new(), shutdown: false, exit: None, snippets: true, std_funcs: None };
    while let Ok(m) = rx.recv() {
        s.handle(m);
        // Changes that arrived meanwhile are applied before checking, so a burst of
        // keystrokes costs one check.
        while s.exit.is_none() {
            match rx.try_recv() {
                Ok(m) => s.handle(m),
                Err(_) => break,
            }
        }
        if let Some(code) = s.exit {
            return code;
        }
        s.flush();
    }
    if s.shutdown {
        0
    } else {
        1
    }
}

fn pos_of(p: &Json) -> (u32, u32) {
    (p.at("position.line").u32(), p.at("position.character").u32())
}

impl Server {
    fn handle(&mut self, m: Json) {
        let Some(method) = m.get("method").str().map(|s| s.to_string()) else { return };
        let id = m.get("id").clone();
        let params = m.get("params").clone();
        let r = catch_unwind(AssertUnwindSafe(|| self.dispatch(&method, &params)));
        if id == Json::Null {
            return;
        }
        let msg = match r {
            Ok(Ok(v)) => obj(vec![("jsonrpc", js("2.0")), ("id", id), ("result", v)]),
            Ok(Err((code, text))) => obj(vec![("jsonrpc", js("2.0")), ("id", id), ("error", obj(vec![("code", num(code as f64)), ("message", js(text))]))]),
            Err(_) => obj(vec![("jsonrpc", js("2.0")), ("id", id), ("error", obj(vec![("code", num(-32603)), ("message", js("internal error"))]))]),
        };
        send(&msg);
    }

    fn dispatch(&mut self, method: &str, p: &Json) -> Reply {
        let uri = p.at("textDocument.uri").str().unwrap_or("").to_string();
        match method {
            "initialize" => {
                if let Json::Bool(b) = p.at("initializationOptions.snippets") {
                    self.snippets = *b;
                }
                Ok(capabilities())
            }
            "initialized" | "$/cancelRequest" | "$/setTrace" | "workspace/didChangeConfiguration" => Ok(Json::Null),
            "shutdown" => {
                self.shutdown = true;
                Ok(Json::Null)
            }
            "exit" => {
                self.exit = Some(if self.shutdown { 0 } else { 1 });
                Ok(Json::Null)
            }
            "textDocument/didOpen" => {
                let text = p.at("textDocument.text").str().unwrap_or("").to_string();
                let path = uri_to_path(&uri);
                let canon = canonical(&path);
                self.docs.retain(|d| d.uri != uri);
                self.docs.push(Doc { uri, path, canon, text, an: None, dirty: true });
                self.changed(self.docs.len() - 1);
                Ok(Json::Null)
            }
            "textDocument/didChange" => {
                let Some(i) = self.doc(&uri) else { return Ok(Json::Null) };
                for ch in p.get("contentChanges").items() {
                    let new = ch.get("text").str().unwrap_or("");
                    match ch.get("range") {
                        Json::Null => self.docs[i].text = new.to_string(),
                        r => {
                            let t = Text::new(std::mem::take(&mut self.docs[i].text));
                            let a = t.offset(r.at("start.line").u32(), r.at("start.character").u32());
                            let b = t.offset(r.at("end.line").u32(), r.at("end.character").u32()).max(a);
                            let mut s = t.src;
                            s.replace_range(a..b, new);
                            self.docs[i].text = s;
                        }
                    }
                }
                self.changed(i);
                Ok(Json::Null)
            }
            "textDocument/didSave" => {
                // A saved file may be imported by any open document.
                for d in self.docs.iter_mut() {
                    d.dirty = true;
                }
                Ok(Json::Null)
            }
            "textDocument/didClose" => {
                if let Some(i) = self.doc(&uri) {
                    self.changed(i);
                    self.docs.remove(i);
                    send(&obj(vec![("jsonrpc", js("2.0")), ("method", js("textDocument/publishDiagnostics")), ("params", obj(vec![("uri", js(uri)), ("diagnostics", Json::Arr(Vec::new()))]))]));
                }
                Ok(Json::Null)
            }
            "textDocument/hover" => {
                let Some((i, an)) = self.fresh(&uri) else { return Ok(Json::Null) };
                let (l, c) = pos_of(p);
                let t = an.text(MAIN_FILE);
                let Some((sym, spot)) = an.resolve(MAIN_FILE, l + 1, t.col(l, c)) else { return Ok(Json::Null) };
                let dir = self.docs[i].path.parent().map(|d| d.to_path_buf());
                let Some(md) = an.hover(&sym, dir.as_deref()) else { return Ok(Json::Null) };
                let md = crate::scope::shown(&md);
                Ok(obj(vec![("contents", obj(vec![("kind", js("markdown")), ("value", js(md))])), ("range", t.range(spot.1, spot.2))]))
            }
            "textDocument/definition" => {
                let Some((i, an)) = self.fresh(&uri) else { return Ok(Json::Null) };
                let (l, c) = pos_of(p);
                let col = an.text(MAIN_FILE).col(l, c);
                let Some((sym, _)) = an.resolve(MAIN_FILE, l + 1, col) else { return Ok(Json::Null) };
                if let Sym::Module(path) = &sym {
                    let target = if path.starts_with("std/") {
                        std_file(path.trim_end_matches(".lych"))
                    } else if crate::pkg::is_package(path) {
                        package_file(self.docs[i].path.parent(), path)
                    } else {
                        let mut f = self.docs[i].path.parent().map_or(PathBuf::from(path), |d| d.join(path));
                        if f.extension().is_none() {
                            f.set_extension("lych");
                        }
                        Some(f)
                    };
                    let Some(target) = target else { return Ok(Json::Null) };
                    return Ok(obj(vec![("uri", js(self.uri_of_path(&target.to_string_lossy()))), ("range", lsp_range(0, 0, 0, 0))]));
                }
                match an.definition(&sym) {
                    Some(spot) => Ok(self.location(i, &an, spot)),
                    None => Ok(Json::Null),
                }
            }
            "textDocument/references" => {
                let Some((i, an)) = self.fresh(&uri) else { return Ok(Json::Null) };
                let (l, c) = pos_of(p);
                let col = an.text(MAIN_FILE).col(l, c);
                let Some((sym, _)) = an.resolve(MAIN_FILE, l + 1, col) else { return Ok(Json::Null) };
                let with_decl = !matches!(p.at("context.includeDeclaration"), Json::Bool(false));
                let def = an.definition(&sym);
                let refs = an.references(&sym).into_iter().filter(|s| with_decl || Some(*s) != def).map(|s| self.location(i, &an, s)).collect();
                Ok(Json::Arr(refs))
            }
            "textDocument/prepareRename" => {
                let Some((_, an)) = self.fresh(&uri) else { return Ok(Json::Null) };
                let (l, c) = pos_of(p);
                let t = an.text(MAIN_FILE);
                let Some((sym, spot)) = an.resolve(MAIN_FILE, l + 1, t.col(l, c)) else { return Ok(Json::Null) };
                renameable(&an, &sym)?;
                Ok(obj(vec![("range", t.range(spot.1, spot.2)), ("placeholder", js(t.line(spot.1.line).get((spot.1.col - 1) as usize..(spot.1.col - 1 + spot.2) as usize).unwrap_or("")))]))
            }
            "textDocument/rename" => {
                let Some((i, an)) = self.fresh(&uri) else { return Ok(Json::Null) };
                let (l, c) = pos_of(p);
                let col = an.text(MAIN_FILE).col(l, c);
                let Some((sym, _)) = an.resolve(MAIN_FILE, l + 1, col) else { return Err((-32602, "nothing to rename here".into())) };
                renameable(&an, &sym)?;
                let new = p.get("newName").str().unwrap_or("").to_string();
                let valid = new.bytes().next().map_or(false, |b| b.is_ascii_alphabetic() || b == b'_') && new.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_') && !KEYWORDS.contains(&new.as_str());
                if !valid {
                    return Err((-32602, format!("'{}' is not a valid name", new)));
                }
                if matches!(sym, Sym::Type(_) | Sym::Variant(_)) && !type_like(&new) {
                    return Err((-32602, "struct, enum and variant names start with an uppercase letter".into()));
                }
                let refs = an.references(&sym);
                // A name starting with `_` is seen only in its own file.
                if new.starts_with('_') && !matches!(sym, Sym::Local(..) | Sym::Field(..)) {
                    if let Some((home, _, _)) = an.definition(&sym) {
                        if refs.iter().any(|r| r.0 != home) {
                            return Err((-32602, format!("'{}' would be private to its file, but other files use it", new)));
                        }
                    }
                }
                let mut changes: Vec<(String, Json)> = Vec::new();
                for (file, pos, len) in refs {
                    let u = self.uri_of(i, &an, file);
                    let edit = obj(vec![("range", an.text(file).range(pos, len)), ("newText", js(new.clone()))]);
                    match changes.iter_mut().find(|c| c.0 == u) {
                        Some((_, Json::Arr(a))) => a.push(edit),
                        _ => changes.push((u, Json::Arr(vec![edit]))),
                    }
                }
                Ok(obj(vec![("changes", Json::Obj(changes))]))
            }
            "textDocument/documentSymbol" => {
                let Some((_, an)) = self.fresh(&uri) else { return Ok(Json::Null) };
                Ok(Json::Arr(outline(&an, MAIN_FILE)))
            }
            "textDocument/completion" => {
                let Some((i, an)) = self.fresh(&uri) else { return Ok(Json::Null) };
                let (l, c) = pos_of(p);
                let items = self.completion(i, &an, l, c);
                Ok(obj(vec![("isIncomplete", Json::Bool(false)), ("items", Json::Arr(items))]))
            }
            "textDocument/signatureHelp" => {
                let Some((_, an)) = self.fresh(&uri) else { return Ok(Json::Null) };
                let (l, c) = pos_of(p);
                Ok(signature_help(&an, l, c).unwrap_or(Json::Null))
            }
            "textDocument/codeAction" => {
                let Some((_, an)) = self.fresh(&uri) else { return Ok(Json::Null) };
                let (a, b) = (p.at("range.start.line").u32(), p.at("range.end.line").u32());
                let mut out = Vec::new();
                for d in an.diags.iter().filter(|d| d.pos.file == MAIN_FILE && d.pos.line >= a + 1 && d.pos.line <= b + 1) {
                    let Some((title, edits)) = quick_fix(&an, d) else { continue };
                    let t = an.text(d.pos.file);
                    let edits: Vec<Json> = edits.into_iter().map(|e| obj(vec![("range", t.range(e.pos, e.len)), ("newText", js(e.text))])).collect();
                    out.push(obj(vec![
                        ("title", js(title)),
                        ("kind", js("quickfix")),
                        ("isPreferred", Json::Bool(true)),
                        ("diagnostics", Json::Arr(vec![lsp_diag(&an, d)])),
                        ("edit", obj(vec![("changes", Json::Obj(vec![(uri.clone(), Json::Arr(edits))]))])),
                    ]));
                }
                Ok(Json::Arr(out))
            }
            _ => Err((-32601, format!("unknown method {}", method))),
        }
    }

    fn doc(&self, uri: &str) -> Option<usize> {
        self.docs.iter().position(|d| d.uri == uri)
    }

    /// Marks a document for checking, with every open document that imports it.
    fn changed(&mut self, i: usize) {
        self.docs[i].dirty = true;
        let canon = self.docs[i].canon.clone();
        for d in self.docs.iter_mut() {
            if d.an.as_ref().map_or(false, |a| a.deps.contains(&canon)) {
                d.dirty = true;
            }
        }
    }

    fn flush(&mut self) {
        for i in 0..self.docs.len() {
            if self.docs[i].dirty {
                self.analyze(i);
            }
        }
    }

    fn fresh(&mut self, uri: &str) -> Option<(usize, Rc<Analysis>)> {
        let i = self.doc(uri)?;
        if self.docs[i].dirty {
            self.analyze(i);
        }
        self.docs[i].an.clone().map(|a| (i, a))
    }

    fn analyze(&mut self, i: usize) {
        self.docs[i].dirty = false;
        // The copies of the standard library opened from "go to definition" are not checked.
        if self.docs[i].path.starts_with(std_dir()) {
            return;
        }
        let open: Vec<(String, String)> = self.docs.iter().enumerate().filter(|(k, _)| *k != i).map(|(_, d)| (d.canon.clone(), d.text.clone())).collect();
        let path = self.docs[i].path.clone();
        let text = self.docs[i].text.clone();
        let started = std::time::Instant::now();
        match catch_unwind(AssertUnwindSafe(|| analyze(&path, &text, open))) {
            Ok(an) => self.docs[i].an = Some(Rc::new(an)),
            Err(_) => eprintln!("lychee lsp: checking {} failed", path.display()),
        }
        if std::env::var("LYCHEE_TIME").is_ok() {
            eprintln!("lychee lsp: checked {} in {} us", path.display(), started.elapsed().as_micros());
        }
        self.publish(i);
    }

    fn publish(&self, i: usize) {
        let d = &self.docs[i];
        let Some(an) = &d.an else { return };
        let diags: Vec<Json> = an.diags.iter().map(|x| lsp_diag(an, x)).collect();
        send(&obj(vec![
            ("jsonrpc", js("2.0")),
            ("method", js("textDocument/publishDiagnostics")),
            ("params", obj(vec![("uri", js(d.uri.clone())), ("diagnostics", Json::Arr(diags))])),
        ]));
    }

    fn uri_of_path(&self, path: &str) -> String {
        let canon = canonical(Path::new(path));
        match self.docs.iter().find(|d| d.canon == canon) {
            Some(d) => d.uri.clone(),
            None => path_to_uri(path),
        }
    }

    fn uri_of(&self, doc: usize, an: &Analysis, file: u16) -> String {
        if file == MAIN_FILE {
            return self.docs[doc].uri.clone();
        }
        let name = &an.prog.files[file as usize];
        if !an.is_user(file) {
            if let Some(p) = std_file(name) {
                return path_to_uri(&p.to_string_lossy());
            }
        }
        self.uri_of_path(name)
    }

    fn location(&self, doc: usize, an: &Analysis, spot: Spot) -> Json {
        obj(vec![("uri", js(self.uri_of(doc, an, spot.0))), ("range", an.text(spot.0).range(spot.1, spot.2))])
    }

    fn completion(&mut self, doc: usize, an: &Analysis, line0: u32, ch: u32) -> Vec<Json> {
        let t = an.text(MAIN_FILE);
        let col = t.col(line0, ch);
        let at = Pos { file: MAIN_FILE, line: line0 + 1, col };
        let upto = t.line(line0 + 1).get(..(col - 1) as usize).unwrap_or("");
        let item = |label: &str, kind: u32, detail: String, sort: &str| obj(vec![("label", js(label)), ("kind", num(kind)), ("detail", js(detail)), ("sortText", js(format!("{}{}", sort, label)))]);
        let mut out = Vec::new();
        // Module names inside `import "`.
        if upto.trim_start().starts_with("import") && upto.matches('"').count() == 1 {
            let q = upto.rfind('"').unwrap();
            let start = utf16_len(&upto[..q + 1]) as u32;
            for (name, _) in STD {
                out.push(obj(vec![
                    ("label", js(*name)),
                    ("kind", num(9)),
                    ("textEdit", obj(vec![("range", lsp_range(line0, start, line0, ch)), ("newText", js(*name))])),
                    ("filterText", js(*name)),
                ]));
            }
            return out;
        }
        let word = upto.bytes().rev().take_while(|b| b.is_ascii_alphanumeric() || *b == b'_').count();
        let before_word = &upto[..upto.len() - word];
        if let Some(recv) = before_word.strip_suffix('.') {
            // `csv.`: the public names of the file imported as csv.
            let alias = recv.bytes().rev().take_while(|b| b.is_ascii_alphanumeric() || *b == b'_').count();
            let (head, a) = recv.split_at(recv.len() - alias);
            if !a.is_empty() && !head.ends_with('.') && an.local_type(MAIN_FILE, at, a).is_none() {
                if let Some(g) = an.alias(MAIN_FILE, a) {
                    let mut names: Vec<(&String, &Vec<String>)> = an.prog.exports.get(g as usize).map(|m| m.iter().collect()).unwrap_or_default();
                    names.sort();
                    for (w, ns) in names {
                        let Some(n) = ns.first().filter(|_| ns.len() == 1) else { continue };
                        match an.sym_of(n) {
                            Some(Sym::Func(_)) => out.push(item(w, 3, an.func_named(n).map(|f| sig_label(f).0).unwrap_or_default(), "0")),
                            Some(Sym::Type(_)) => out.push(item(w, if an.struct_def(n).is_some() { 22 } else { 13 }, String::new(), "0")),
                            Some(Sym::Variant(_)) => out.push(item(w, 20, String::new(), "0")),
                            Some(Sym::Const(_)) => out.push(item(w, 21, String::new(), "0")),
                            _ => {}
                        }
                    }
                    return out;
                }
            }
            match receiver(an, at, recv) {
                Some(Recv::Enum(e)) => {
                    if let Some(e) = an.enum_def(&e) {
                        for (v, tys) in &e.variants {
                            out.push(item(v, 20, variant_label(v, tys), "0"));
                        }
                    }
                }
                Some(Recv::Ty(ty)) => {
                    if let Type::Struct(s) = &ty {
                        if let Some(d) = an.struct_def(s) {
                            for (f, ft) in &d.fields {
                                out.push(item(f, 5, ft.show(), "0"));
                            }
                        }
                    }
                    // `x.f(a)` calls `f(x, a)`: every function whose first parameter takes x,
                    // seen in this file or public in the file that defines the type of x.
                    let home = match &ty {
                        Type::Struct(s) => an.struct_def(s).map(|d| d.pos.file).or_else(|| an.enum_def(s).map(|e| e.pos.file)),
                        _ => None,
                    };
                    let reachable = |f: &Func| an.visible_def(MAIN_FILE, &f.name) || home.map_or(false, |h| an.prog.exports.get(h as usize).and_then(|m| m.get(plain(&f.name))).map_or(false, |v| v.contains(&f.name)));
                    let mut seen: Vec<&str> = Vec::new();
                    for f in an.prog.funcs.iter().filter(|f| !f.is_test && !f.name.starts_with("__") && f.params.first().map_or(false, |p| p.1 == ty) && reachable(f)) {
                        let n = plain(&f.name);
                        if !seen.contains(&n) {
                            seen.push(n);
                            out.push(item(n, 2, sig_label(f).0, "1"));
                        }
                    }
                    for b in builtin_methods(&ty) {
                        out.push(item(b, 2, builtin_label(builtin(b).unwrap()).0, "2"));
                    }
                }
                None => {}
            }
            return out;
        }
        // A field name inside `Name{ }`.
        let offset = t.offset(line0, ch) - word;
        if let Some(d) = literal_at(&t.src, offset).and_then(|s| an.struct_def(&an.internal(MAIN_FILE, &s))) {
            for (f, ft) in &d.fields {
                let mut it = item(f, 5, ft.show(), "0");
                if let Json::Obj(m) = &mut it {
                    m.push(("insertText".into(), js(format!("{}: ", f))));
                }
                out.push(it);
            }
        }
        for d in an.visible(MAIN_FILE, at) {
            out.push(item(&d.name, 6, d.ty.show(), "0"));
        }
        let mut seen: Vec<String> = Vec::new();
        for f in an.prog.funcs.iter().filter(|f| !f.is_test && !f.name.starts_with("__") && an.visible_def(MAIN_FILE, &f.name)) {
            let n = plain(&f.name).to_string();
            if !seen.contains(&n) {
                out.push(item(&n, 3, sig_label(f).0, if an.is_user(f.pos.file) { "1" } else { "2" }));
                seen.push(n);
            }
        }
        for b in BUILTINS {
            let mut it = item(b.name, 3, builtin_label(b).0, "2");
            if let Json::Obj(m) = &mut it {
                m.push(("documentation".into(), js(b.doc)));
            }
            out.push(it);
        }
        for s in an.prog.structs.iter().filter(|s| an.visible_def(MAIN_FILE, &s.name)) {
            out.push(item(plain(&s.name), 22, "struct".into(), "1"));
        }
        for e in an.prog.enums.iter().filter(|e| an.visible_def(MAIN_FILE, &e.name)) {
            out.push(item(plain(&e.name), 13, "enum".into(), "1"));
            for (v, tys) in &e.variants {
                out.push(item(plain(v), 20, format!("{} of {}", variant_label(plain(v), tys), plain(&e.name)), "1"));
            }
        }
        for (n, e) in an.prog.consts.iter().filter(|c| an.visible_def(MAIN_FILE, &c.0)) {
            out.push(item(plain(n), 21, format!("const {}", e.ty.show()), "1"));
        }
        // Import aliases.
        if let Some(Some(sc)) = an.prog.scopes.get(MAIN_FILE as usize) {
            for (_, path, alias) in &sc.links {
                if let Some(a) = alias {
                    out.push(item(a, 9, format!("import \"{}\"", path), "1"));
                }
            }
        }
        for k in KEYWORDS.iter().chain(TYPES) {
            out.push(item(k, 14, String::new(), "3"));
        }
        if self.snippets {
            for (label, body, what) in SNIPPETS {
                out.push(obj(vec![
                    ("label", js(*label)),
                    ("kind", num(15)),
                    ("detail", js(*what)),
                    ("insertText", js(*body)),
                    ("insertTextFormat", num(2)),
                    ("sortText", js(format!("3{}", label))),
                ]));
            }
        }
        // Functions of standard modules not imported yet, with the import added on accept.
        let toks = an.toks(MAIN_FILE);
        let last_import = toks.iter().filter(|t| matches!(t.tok, Tok::Kw("import")) && t.pos.col == 1).map(|t| t.pos.line).max().unwrap_or(0);
        let std_funcs = self.std_funcs.get_or_insert_with(std_functions);
        for (module, f) in std_funcs.iter() {
            if an.prog.files.iter().any(|x| x == module) || seen.iter().any(|s| *s == f.name) {
                continue;
            }
            let edit = obj(vec![("range", lsp_range(last_import, 0, last_import, 0)), ("newText", js(format!("import \"{}\"\n", module)))]);
            out.push(obj(vec![
                ("label", js(f.name.clone())),
                ("kind", num(3)),
                ("detail", js(format!("{}  (import \"{}\")", sig_label(f).0, module))),
                ("sortText", js(format!("4{}", f.name))),
                ("additionalTextEdits", Json::Arr(vec![edit])),
            ]));
        }
        let _ = doc;
        out
    }
}

fn capabilities() -> Json {
    obj(vec![
        (
            "capabilities",
            obj(vec![
                ("positionEncoding", js("utf-16")),
                ("textDocumentSync", obj(vec![("openClose", Json::Bool(true)), ("change", num(2)), ("save", obj(vec![("includeText", Json::Bool(false))]))])),
                ("hoverProvider", Json::Bool(true)),
                ("definitionProvider", Json::Bool(true)),
                ("referencesProvider", Json::Bool(true)),
                ("renameProvider", obj(vec![("prepareProvider", Json::Bool(true))])),
                ("documentSymbolProvider", Json::Bool(true)),
                ("completionProvider", obj(vec![("triggerCharacters", Json::Arr(vec![js("."), js("\"")]))])),
                ("signatureHelpProvider", obj(vec![("triggerCharacters", Json::Arr(vec![js("("), js(",")]))])),
                ("codeActionProvider", obj(vec![("codeActionKinds", Json::Arr(vec![js("quickfix")]))])),
            ]),
        ),
        ("serverInfo", obj(vec![("name", js("lychee")), ("version", js(VERSION))])),
    ])
}

fn renameable(an: &Analysis, sym: &Sym) -> Result<(), (i64, String)> {
    if !matches!(sym, Sym::Local(..) | Sym::Func(_) | Sym::Field(..) | Sym::Variant(_) | Sym::Type(_) | Sym::Const(_)) {
        return Err((-32602, "only names defined in the program can be renamed".into()));
    }
    match an.definition(sym) {
        Some((file, _, _)) if an.is_user(file) => Ok(()),
        Some(_) => Err((-32602, "names of the standard library cannot be renamed".into())),
        None => Err((-32602, "the definition of this name was not found".into())),
    }
}

/// The file of a package import, for a document in `dir`.
fn package_file(dir: Option<&Path>, path: &str) -> Option<PathBuf> {
    let root = crate::pkg::find_root(dir?)?;
    let project = crate::pkg::load_project(&root).ok()?;
    crate::pkg::resolve(Some(&project), &crate::pkg::cache_dir(), path, &mut Vec::new()).ok()
}

fn std_functions() -> Vec<(&'static str, Func)> {
    let mut out = Vec::new();
    for (name, src) in STD {
        let Ok(toks) = lexer::lex(src.as_bytes(), 0, 1, 1) else { continue };
        let (unit, _) = crate::parser::parse_partial(toks);
        for f in unit.funcs {
            if !f.is_test && f.ext.is_none() && !f.name.starts_with("__") {
                out.push((*name, f));
            }
        }
    }
    out
}

fn lsp_diag(an: &Analysis, d: &Diag) -> Json {
    let mut msg = d.msg.clone();
    if !d.fix.is_empty() {
        msg.push_str("\nfix: ");
        msg.push_str(&d.fix);
    }
    let range = if d.pos.file == MAIN_FILE {
        let len = an.index_of(MAIN_FILE, d.pos).map_or(1, |k| tlen(&an.toks(MAIN_FILE)[k]));
        an.text(MAIN_FILE).range(d.pos, len)
    } else {
        // An error in an imported file shows on the import line of this one.
        let file = an.prog.files.get(d.pos.file as usize).cloned().unwrap_or_default();
        msg = format!("{}:{}:{}: {}", file, d.pos.line, d.pos.col, msg);
        let toks = an.toks(MAIN_FILE);
        let base = Path::new(&file).file_name().map(|n| n.to_string_lossy().to_string()).unwrap_or_default();
        let import = toks.iter().enumerate().find(|(k, t)| matches!(t.tok, Tok::Kw("import")) && toks.get(k + 1).map_or(false, |s| str_text(s).ends_with(base.trim_end_matches(".lych")) || str_text(s).ends_with(&base)));
        let first = toks.iter().find(|t| matches!(t.tok, Tok::Kw("import")));
        match import.map(|x| x.1).or(first) {
            Some(t) => an.text(MAIN_FILE).range(t.pos, 6),
            None => lsp_range(0, 0, 0, 1),
        }
    };
    obj(vec![("range", range), ("severity", num(1)), ("code", js(d.code)), ("source", js("lychee")), ("message", js(msg))])
}

/// The mechanical edits for the diagnostics of a failed compile, for `--json`. `files` are
/// the file names of that compile. Each result belongs to the diagnostic at the same index
/// and is empty when its fix is not mechanical.
pub fn fix_edits(path: &str, diags: &[Diag], files: &[String]) -> Vec<Vec<Edit>> {
    let none = || diags.iter().map(|_| Vec::new()).collect();
    let Ok(src) = std::fs::read_to_string(path) else { return none() };
    let Ok(an) = catch_unwind(AssertUnwindSafe(|| analyze(Path::new(path), &src, Vec::new()))) else { return none() };
    diags
        .iter()
        .map(|d| {
            // The analysis loads the same files; each is found by name to be sure.
            let name = files.get(d.pos.file as usize);
            let Some(file) = an.prog.files.iter().position(|f| Some(f) == name) else { return Vec::new() };
            if !an.is_user(file as u16) {
                return Vec::new();
            }
            let d = Diag { pos: Pos { file: file as u16, ..d.pos }, ..d.clone() };
            quick_fix(&an, &d).map(|q| q.1).unwrap_or_default()
        })
        .collect()
}

/// The edit a diagnostic's fix describes, when it is mechanical.
fn quick_fix(an: &Analysis, d: &Diag) -> Option<(String, Vec<Edit>)> {
    let file = d.pos.file;
    let t = an.text(file);
    let toks = an.toks(file);
    let at = an.index_of(file, d.pos);
    let quoted = between(&d.msg, '\'', '\'');
    let fix = d.fix.as_str();
    let replace = |pos: Pos, len: u32, new: &str| Edit { pos, len, text: new.to_string() };
    let named = |name: &str| an.name_after(file, d.pos, name).map(|p| (p, name.len() as u32));
    let word = |s: &str| !s.is_empty() && s.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_');
    if let Some(w) = fix.strip_prefix("did you mean `").and_then(|r| r.strip_suffix("`?")) {
        let (p, l) = named(quoted?)?;
        return Some((format!("Change to `{}`", w), vec![replace(p, l, w)]));
    }
    if d.code == "E014" && d.msg.starts_with("unknown type") {
        let w = fix.strip_prefix("use `")?.split('`').next()?;
        if word(w) {
            let (p, l) = named(quoted?)?;
            return Some((format!("Change to `{}`", w), vec![replace(p, l, w)]));
        }
    }
    if fix.starts_with("add `?` to pass it up") {
        let i = at?;
        let open = (i..toks.len().min(i + 3)).find(|&k| is_sym(&toks[k], "("))?;
        let close = &toks[matching(&toks, open)?];
        return Some(("Pass the error up with `?`".into(), vec![replace(Pos { col: close.pos.col + 1, ..close.pos }, 0, "?")]));
    }
    if fix == "remove the '?'" && is_sym(&toks[at?], "?") {
        return Some(("Remove the `?`".into(), vec![replace(d.pos, 1, "")]));
    }
    if fix == "write `else if`" {
        let len = tlen(&toks[at?]);
        return Some(("Change to `else if`".into(), vec![replace(d.pos, len, "else if")]));
    }
    if d.code == "E017" {
        let op = toks.iter().find(|x| x.pos.line == d.pos.line && !before(x.pos, d.pos) && is_sym(x, ":="))?;
        return Some(("Assign with `=`".into(), vec![replace(op.pos, 2, "=")]));
    }
    if fix == "capitalize the name" {
        let q = quoted?;
        let (p, l) = named(q)?;
        let mut c = q.to_string();
        c[..1].make_ascii_uppercase();
        return Some((format!("Rename to `{}`", c), vec![replace(p, l, &c)]));
    }
    if fix.starts_with("there are no visibility modifiers") {
        let k = at?;
        let len = tlen(&toks[k]);
        let next = t.line(d.pos.line).as_bytes().get((d.pos.col - 1 + len) as usize) == Some(&b' ');
        return Some(("Remove this word".into(), vec![replace(d.pos, len + next as u32, "")]));
    }
    None
}

/// What a `.` follows: a value of some type, or the name of an enum.
enum Recv {
    Ty(Type),
    Enum(String),
}

enum Seg {
    Name(String),
    Call(String),
    Index,
}

/// The type of the expression written right before a `.`, read from the text: names,
/// fields, calls and indexing.
fn receiver(an: &Analysis, at: Pos, s: &str) -> Option<Recv> {
    let b = s.as_bytes();
    let mut i = b.len();
    let mut segs = Vec::new();
    let is_word = |c: u8| c.is_ascii_alphanumeric() || c == b'_';
    loop {
        if i == 0 {
            break;
        }
        let c = b[i - 1];
        if c == b')' || c == b']' {
            let (open, close) = if c == b')' { (b'(', b')') } else { (b'[', b']') };
            let mut depth = 0;
            let mut j = i;
            loop {
                if j == 0 {
                    return None;
                }
                j -= 1;
                if b[j] == close {
                    depth += 1;
                } else if b[j] == open {
                    depth -= 1;
                    if depth == 0 {
                        break;
                    }
                }
            }
            i = j;
            if open == b'[' {
                segs.push(Seg::Index);
                continue;
            }
            let end = i;
            while i > 0 && is_word(b[i - 1]) {
                i -= 1;
            }
            if i == end {
                return None;
            }
            segs.push(Seg::Call(s[i..end].to_string()));
        } else if is_word(c) {
            let end = i;
            while i > 0 && is_word(b[i - 1]) {
                i -= 1;
            }
            segs.push(Seg::Name(s[i..end].to_string()));
        } else {
            return None;
        }
        if i > 0 && b[i - 1] == b'.' {
            i -= 1;
            continue;
        }
        break;
    }
    segs.reverse();
    let mut it = segs.into_iter();
    let mut ty = match it.next()? {
        Seg::Name(n) => match an.local_type(at.file, at, &n) {
            Some(t) => t,
            None if an.enum_def(&an.internal(at.file, &n)).is_some() => return Some(Recv::Enum(an.internal(at.file, &n))),
            None => an.prog.consts.iter().find(|c| c.0 == an.internal(at.file, &n))?.1.ty.clone(),
        },
        Seg::Call(n) => match an.func_called(at.file, &n) {
            Some(f) => f.ret.clone(),
            None => match an.enum_of_variant(&an.internal(at.file, &n)) {
                Some(e) => Type::Struct(e.name.clone()),
                None => builtin_ret(&n, None)?,
            },
        },
        Seg::Index => return None,
    };
    for seg in it {
        ty = match seg {
            Seg::Name(f) => match &ty {
                Type::Struct(s) => an.struct_def(s)?.fields.iter().find(|x| x.0 == f)?.1.clone(),
                _ => return None,
            },
            Seg::Call(m) => match an.func_called(at.file, &m) {
                Some(f) => f.ret.clone(),
                None => builtin_ret(&m, Some(&ty))?,
            },
            Seg::Index => match &ty {
                Type::Slice(e) => (**e).clone(),
                Type::Map(_, v) => (**v).clone(),
                Type::Str => Type::Byte,
                _ => return None,
            },
        };
    }
    Some(Recv::Ty(ty))
}

/// For a cursor where a field name of a struct literal goes (right after `Name{` or a
/// comma inside it): the struct name.
fn literal_at(src: &str, offset: usize) -> Option<String> {
    let b = src.as_bytes();
    let mut i = offset.min(b.len());
    while i > 0 && b[i - 1].is_ascii_whitespace() {
        i -= 1;
    }
    if i == 0 || !(b[i - 1] == b'{' || b[i - 1] == b',') {
        return None;
    }
    let limit = i.saturating_sub(4000);
    let mut depth = 0;
    loop {
        if i <= limit {
            return None;
        }
        i -= 1;
        match b[i] {
            b')' | b']' | b'}' => depth += 1,
            b'(' | b'[' => {
                if depth == 0 {
                    return None;
                }
                depth -= 1;
            }
            b'{' if depth == 0 => break,
            b'{' => depth -= 1,
            _ => {}
        }
    }
    let end = i;
    while i > 0 && (b[i - 1].is_ascii_alphanumeric() || b[i - 1] == b'_') {
        i -= 1;
    }
    let name = &src[i..end];
    if src[..i].trim_end().ends_with("struct") {
        return None;
    }
    Some(name.to_string()).filter(|n| type_like(n))
}

/// The call around the cursor: function name, whether it uses method syntax, and how many
/// commas precede the cursor.
fn call_at(src: &str, offset: usize) -> Option<(String, bool, usize)> {
    let b = src.as_bytes();
    let mut i = offset.min(b.len());
    let limit = i.saturating_sub(4000);
    let mut depth = 0;
    let mut commas = 0;
    loop {
        if i <= limit {
            return None;
        }
        i -= 1;
        match b[i] {
            b')' | b']' | b'}' => depth += 1,
            b'(' if depth == 0 => break,
            b'(' | b'[' | b'{' => {
                if depth == 0 {
                    return None;
                }
                depth -= 1;
            }
            b',' if depth == 0 => commas += 1,
            b'"' => {
                // Skip back over a string literal.
                while i > limit {
                    i -= 1;
                    if b[i] == b'"' && (i == 0 || b[i - 1] != b'\\') {
                        break;
                    }
                }
            }
            _ => {}
        }
    }
    let end = i;
    while i > 0 && (b[i - 1].is_ascii_alphanumeric() || b[i - 1] == b'_') {
        i -= 1;
    }
    if i == end {
        return None;
    }
    let method = i > 0 && b[i - 1] == b'.';
    Some((src[i..end].to_string(), method, commas))
}

fn signature_help(an: &Analysis, line0: u32, ch: u32) -> Option<Json> {
    let t = an.text(MAIN_FILE);
    let (name, method, commas) = call_at(&t.src, t.offset(line0, ch))?;
    let active = commas + method as usize;
    let at = Pos { file: MAIN_FILE, line: line0 + 1, col: t.col(line0, ch) };
    let (label, spans, doc) = if let Some(Type::Fn(ps, r, fallible)) = an.local_type(MAIN_FILE, at, &name) {
        let params: Vec<(String, Type)> = ps.iter().enumerate().map(|(k, p)| (format!("p{}", k + 1), p.clone())).collect();
        let (l, s) = sig_parts(&name, &params, &r, fallible);
        (l, s, String::new())
    } else if let Some(f) = an.func_called(MAIN_FILE, &name) {
        let (l, s) = sig_label(f);
        (l, s, an.doc(f.pos.file, f.pos.line))
    } else if let Some(b) = builtin(&name) {
        let (l, s) = builtin_label(b);
        (l, s, b.doc.to_string())
    } else {
        let v = an.internal(MAIN_FILE, &name);
        let e = an.enum_of_variant(&v)?;
        let tys = &e.variants.iter().find(|x| x.0 == v)?.1;
        let mut l = format!("{}(", name);
        let mut s = Vec::new();
        for (k, ty) in tys.iter().enumerate() {
            if k > 0 {
                l.push_str(", ");
            }
            let a = utf16_len(&l);
            l.push_str(&ty.show());
            s.push((a, utf16_len(&l)));
        }
        l.push(')');
        (l, s, format!("Variant of enum `{}`.", e.name))
    };
    let params: Vec<Json> = spans.iter().map(|(a, b)| obj(vec![("label", Json::Arr(vec![num(*a as f64), num(*b as f64)]))])).collect();
    let mut sig = vec![("label", js(label)), ("parameters", Json::Arr(params))];
    if !doc.is_empty() {
        sig.push(("documentation", obj(vec![("kind", js("markdown")), ("value", js(doc))])));
    }
    Some(obj(vec![("signatures", Json::Arr(vec![obj(sig)])), ("activeSignature", num(0)), ("activeParameter", num(active as f64))]))
}

/// Document symbols, read from the tokens so that they survive errors.
fn outline(an: &Analysis, file: u16) -> Vec<Json> {
    let toks = an.toks(file);
    let t = an.text(file);
    let starts: Vec<usize> = (0..toks.len())
        .filter(|&i| toks[i].pos.col == 1 && matches!(toks[i].tok, Tok::Kw("fn") | Tok::Kw("struct") | Tok::Kw("enum") | Tok::Kw("const") | Tok::Kw("test") | Tok::Kw("extern")))
        .collect();
    let sym = |name: String, detail: String, kind: u32, range: Json, sel: Json, children: Vec<Json>| {
        let mut v = vec![("name", js(name)), ("detail", js(detail)), ("kind", num(kind)), ("range", range), ("selectionRange", sel)];
        if !children.is_empty() {
            v.push(("children", Json::Arr(children)));
        }
        obj(v)
    };
    let mut out = Vec::new();
    for (k, &s) in starts.iter().enumerate() {
        let mut e = starts.get(k + 1).copied().unwrap_or(toks.len()) - 1;
        while e > s && matches!(toks[e].tok, Tok::Newline | Tok::Eof) {
            e -= 1;
        }
        let (sp, ep) = (toks[s].pos, toks[e].pos);
        let (l1, c1) = t.lsp(sp.line, sp.col);
        let (l2, c2) = t.lsp(ep.line, ep.col + tlen(&toks[e]));
        let range = lsp_range(l1, c1, l2, c2);
        let kw = match toks[s].tok {
            Tok::Kw(k) => k,
            _ => continue,
        };
        let name_i = if kw == "extern" { (s..e.min(s + 4)).find(|&j| matches!(toks[j].tok, Tok::Kw("fn"))).map(|j| j + 1) } else { Some(s + 1) };
        let Some(ni) = name_i.filter(|&j| j < toks.len()) else { continue };
        let nt = &toks[ni];
        let sel = t.range(nt.pos, tlen(nt));
        match kw {
            "test" => out.push(sym(format!("test \"{}\"", str_text(nt)), String::new(), 12, range, sel, Vec::new())),
            "fn" | "extern" => {
                let Some(n) = ident(nt) else { continue };
                let detail = an.prog.funcs.iter().find(|f| f.pos == sp).map(|f| sig_label(f).0).unwrap_or_default();
                out.push(sym(n.to_string(), detail, 12, range, sel, Vec::new()));
            }
            "const" => {
                let Some(n) = ident(nt) else { continue };
                out.push(sym(n.to_string(), String::new(), 14, range, sel, Vec::new()));
            }
            _ => {
                let Some(n) = ident(nt) else { continue };
                let is_struct = kw == "struct";
                let children = an
                    .members(file, sp)
                    .into_iter()
                    .map(|(m, p)| {
                        let r = t.range(p, m.len() as u32);
                        let detail = if is_struct {
                            an.struct_def(&an.internal(file, n)).and_then(|d| d.fields.iter().find(|f| f.0 == m)).map(|f| f.1.show()).unwrap_or_default()
                        } else {
                            String::new()
                        };
                        sym(m, detail, if is_struct { 8 } else { 22 }, r.clone(), r, Vec::new())
                    })
                    .collect();
                out.push(sym(n.to_string(), String::new(), if is_struct { 23 } else { 10 }, range, sel, children));
            }
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn json_round_trip() {
        let s = r#"{"a":[1,2.5,"x\n\u00e9\ud83d\ude00"],"b":{"c":null,"d":true}}"#;
        let j = parse_json(s).unwrap();
        assert_eq!(j.at("a").items()[2].str(), Some("x\né\u{1F600}"));
        assert_eq!(parse_json(&j.text()).unwrap(), j);
    }

    #[test]
    fn utf16_columns() {
        let t = Text::new("a := \"é😀\" + b\n".to_string());
        // `+` is byte 15 counted from 1, after é (2 bytes, 1 unit) and the emoji (4 bytes, 2 units).
        assert_eq!(t.lsp(1, 15), (0, 11));
        assert_eq!(t.col(0, 11), 15);
    }

    #[test]
    fn uris() {
        if cfg!(windows) {
            assert_eq!(uri_to_path("file:///c%3A/x%20y/a.lych"), PathBuf::from("c:/x y/a.lych"));
            assert_eq!(path_to_uri("C:\\x y\\a.lych"), "file:///C:/x%20y/a.lych");
        } else {
            assert_eq!(uri_to_path("file:///tmp/x%20y/a.lych"), PathBuf::from("/tmp/x y/a.lych"));
            assert_eq!(path_to_uri("/tmp/x y/a.lych"), "file:///tmp/x%20y/a.lych");
        }
    }

    #[test]
    fn json_diagnostics_carry_edits() {
        let dir = std::env::temp_dir().join(format!("lychee-json-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let path = dir.join("a.lych").to_string_lossy().replace('\\', "/");
        std::fs::write(&path, "fn main() {\n\tcount := 1\n\tprintln(cout)\n\tx := parse_int(\"3\")\n\tcount := x\n}\n").unwrap();
        let Err(f) = crate::compile(&path, Mode::Check, HOST) else { panic!("expected errors") };
        let lines = crate::json_lines(&f);
        let _ = std::fs::remove_dir_all(&dir);
        assert_eq!(lines.len(), 3);
        assert!(lines[0].contains("\"code\":\"E010\"") && lines[0].ends_with("\"edits\":[{\"line\":3,\"col\":10,\"end_line\":3,\"end_col\":14,\"text\":\"count\"}]}"), "{}", lines[0]);
        assert!(lines[1].contains("\"edits\":[{\"line\":4,\"col\":21,\"end_line\":4,\"end_col\":21,\"text\":\"?\"}]"), "{}", lines[1]);
        assert!(lines[2].contains("\"edits\":[{\"line\":5,\"col\":8,\"end_line\":5,\"end_col\":10,\"text\":\"=\"}]"), "{}", lines[2]);
        for l in &lines {
            assert!(parse_json(l).is_ok(), "{}", l);
        }
    }

    #[test]
    fn call_context() {
        assert_eq!(call_at("x := f(a, g(1, 2), ", 19), Some(("f".to_string(), false, 2)));
        assert_eq!(call_at("xs.append(", 10), Some(("append".to_string(), true, 0)));
        assert_eq!(call_at("f(\"a, b\", ", 10), Some(("f".to_string(), false, 1)));
    }
}
