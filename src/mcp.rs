//! `lychee mcp`: the compiler as a Model Context Protocol server on stdin and stdout, one
//! JSON-RPC message per line. A coding agent gets the specification, the checker, the tests
//! and a run of the program as tools, with short plain-text answers.
//!
//! Programs run with the rights of this process, as with `lychee run`; asking the person
//! before a tool runs is the client's part. What the server adds is a time limit and a limit
//! on the output it passes on, so that an endless program costs neither the session nor its
//! tokens.

use crate::lsp::{parse_json, Json};
use crate::{compile, fix_edits_of, make_executable, spec, summary, Failure, Mode, HOST, VERSION};
use std::io::{BufRead, Read, Write};
use std::panic::{catch_unwind, AssertUnwindSafe};
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

/// Protocol versions whose messages for tools are the ones used here, newest first.
const VERSIONS: [&str; 4] = ["2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05"];

const INSTRUCTIONS: &str = "Lychee is a small compiled language that you probably have not seen. Call `spec` once and read it before writing any: it is the whole language. Then `check` after each edit, `test` for the test blocks, `run` for the program. Every error ends with `fix:`, the change to make; `check` with fix=true makes the mechanical ones itself.";

/// Bytes of output passed on: the start and the end of a longer one.
const HEAD: usize = 6000;
const TAIL: usize = 2000;

fn obj(m: Vec<(&str, Json)>) -> Json {
    Json::Obj(m.into_iter().map(|(k, v)| (k.to_string(), v)).collect())
}

fn text(s: &str) -> Json {
    Json::Str(s.to_string())
}

fn tools() -> Json {
    let prop = |kind: &str, about: &str| obj(vec![("type", text(kind)), ("description", text(about))]);
    let file = ("file", prop("string", "Path of the .lych file"));
    let source = ("source", prop("string", "Program text, instead of a file"));
    let seconds = ("timeout", prop("number", "Seconds before it is stopped; 30 if left out, at most 600"));
    let words = obj(vec![("type", text("array")), ("items", obj(vec![("type", text("string"))])), ("description", text("Arguments of the program"))]);
    let tool = |name: &str, about: &str, read_only: bool, props: Vec<(&str, Json)>, required: &[&str]| {
        let mut schema = vec![("type", text("object")), ("properties", obj(props))];
        if !required.is_empty() {
            schema.push(("required", Json::Arr(required.iter().map(|r| text(r)).collect())));
        }
        obj(vec![("name", text(name)), ("description", text(about)), ("inputSchema", obj(schema)), ("annotations", obj(vec![("readOnlyHint", Json::Bool(read_only))]))])
    };
    Json::Arr(vec![
        tool("spec", "The Lychee specification: the whole language and the core library. Read it once before writing Lychee.", true, vec![("topic", prop("string", "Instead, the section of a module: http, web, ws, db, math, linalg, solve, heap or deque; or `full`, the long reference"))], &[]),
        tool("summary", "Public functions and types of a module or file: std/http, std/db, core, or a path.", true, vec![("module", prop("string", "Module name or path"))], &["module"]),
        tool("check", "Compile without running. Answers `ok` or one line per error, each with its fix.", false, vec![file.clone(), source.clone(), ("fix", prop("boolean", "Apply the mechanical fixes to the file, then check again"))], &[]),
        tool("test", "Compile and run the test blocks.", false, vec![file.clone(), source.clone(), seconds.clone()], &[]),
        tool("run", "Compile and run the program. Answers with its output and exit code.", false, vec![file, source, ("args", words), ("stdin", prop("string", "Text for standard input")), seconds], &[]),
    ])
}

fn errors(f: &Failure) -> String {
    f.diags.iter().map(|d| d.text(&f.files)).collect::<Vec<_>>().join("\n")
}

/// A directory for the files of this server, removed when it ends.
struct Scratch(PathBuf);

impl Scratch {
    fn new() -> std::io::Result<Scratch> {
        // The name must not exist yet: nobody else can then have prepared what is in it.
        let mut n = 0;
        loop {
            let d = std::env::temp_dir().join(format!("lychee-mcp-{}-{}", std::process::id(), n));
            match std::fs::create_dir(&d) {
                Ok(()) => return Ok(Scratch(d)),
                Err(e) if e.kind() == std::io::ErrorKind::AlreadyExists && n < 1000 => n += 1,
                Err(e) => return Err(e),
            }
        }
    }
}

impl Drop for Scratch {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}

/// The path to compile: the file given, or the source text written to one.
fn input(args: &Json, dir: &Path) -> Result<String, String> {
    match (args.get("file").str(), args.get("source").str()) {
        (Some(f), None) => Ok(f.to_string()),
        (None, Some(s)) => {
            let p = dir.join("main.lych");
            std::fs::write(&p, s).map_err(|e| format!("cannot write {}: {}", p.display(), e))?;
            Ok(p.display().to_string())
        }
        _ => Err("give either `file` or `source`".to_string()),
    }
}

/// Compiles, turning a crash of the compiler into a message.
fn build(path: &str, mode: Mode) -> Result<Vec<u8>, String> {
    match catch_unwind(AssertUnwindSafe(|| compile(path, mode, HOST))) {
        Ok(Ok(bytes)) => Ok(bytes),
        Ok(Err(f)) => Err(errors(&f)),
        Err(_) => Err("the compiler crashed on this program; please report it at https://github.com/martindevbr/lychee/issues".to_string()),
    }
}

/// Applies the mechanical fixes and checks again, until nothing more can be applied.
fn fix(path: &str) -> String {
    let mut applied = 0;
    for _ in 0..8 {
        let f = match catch_unwind(AssertUnwindSafe(|| compile(path, Mode::Check, HOST))) {
            Ok(Ok(_)) => return if applied == 0 { "ok".to_string() } else { format!("ok, after {} fixes written to {}", applied, path) },
            Ok(Err(f)) => f,
            Err(_) => return build(path, Mode::Check).err().unwrap_or_default(),
        };
        // Only the file asked for is changed.
        let Ok(old) = std::fs::read_to_string(path) else { return errors(&f) };
        let mut edits: Vec<_> = fix_edits_of(&f).into_iter().flatten().filter(|e| e.pos.file == crate::MAIN_FILE).collect();
        edits.sort_by_key(|e| std::cmp::Reverse((e.pos.line, e.pos.col)));
        let mut lines: Vec<String> = old.split('\n').map(|l| l.to_string()).collect();
        let mut last = (u32::MAX, 0);
        let mut count = 0;
        for e in edits {
            let (from, to) = (e.pos.col as usize - 1, (e.pos.col - 1 + e.len) as usize);
            let Some(l) = lines.get_mut(e.pos.line as usize - 1) else { continue };
            // From the end of the file to its start, and never two over the same bytes.
            let free = e.pos.line != last.0 || to < last.1;
            if free && to <= l.len() && l.is_char_boundary(from) && l.is_char_boundary(to) {
                l.replace_range(from..to, &e.text);
                last = (e.pos.line, from);
                count += 1;
            }
        }
        let new = lines.join("\n");
        if count == 0 || new == old {
            let note = if applied > 0 { format!("{} fixes written to {}; left:\n", applied, path) } else { String::new() };
            return note + &errors(&f);
        }
        if let Err(e) = std::fs::write(path, new) {
            return format!("cannot write {}: {}\n{}", path, e, errors(&f));
        }
        applied += count;
    }
    format!("{} fixes written to {}; left:\n{}", applied, path, build(path, Mode::Check).err().unwrap_or_default())
}

/// The first and last bytes of a stream, and how many there were.
#[derive(Default)]
struct Kept {
    head: Vec<u8>,
    tail: Vec<u8>,
    total: usize,
    ended: bool,
}

/// Reads a stream to its end on a thread of its own.
fn drain(mut r: impl Read + Send + 'static) -> Arc<Mutex<Kept>> {
    let kept = Arc::new(Mutex::new(Kept::default()));
    let k = kept.clone();
    std::thread::spawn(move || {
        let mut buf = [0u8; 65536];
        loop {
            let n = r.read(&mut buf).unwrap_or(0);
            let mut k = k.lock().unwrap();
            if n == 0 {
                k.ended = true;
                return;
            }
            k.total += n;
            let take = n.min(HEAD - k.head.len());
            k.head.extend_from_slice(&buf[..take]);
            k.tail.extend_from_slice(&buf[take..n]);
            if k.tail.len() > TAIL {
                let extra = k.tail.len() - TAIL;
                k.tail.drain(..extra);
            }
        }
    });
    kept
}

/// What was read. The program has ended, but something it started may still hold the stream
/// open: after a second, what has arrived is the answer.
fn shown(kept: &Mutex<Kept>) -> String {
    for _ in 0..200 {
        if kept.lock().unwrap().ended {
            break;
        }
        std::thread::sleep(Duration::from_millis(5));
    }
    let k = kept.lock().unwrap();
    let left = k.total - k.head.len() - k.tail.len();
    let mut s = String::from_utf8_lossy(&k.head).to_string();
    if left > 0 {
        s.push_str(&format!("\n[... {} bytes left out ...]\n", left));
    }
    s + &String::from_utf8_lossy(&k.tail)
}

fn execute(exe: &Path, words: &[String], stdin: &str, limit: Duration, test: bool) -> (String, bool) {
    let mut cmd = Command::new(exe);
    cmd.args(words).stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::piped());
    if test && std::env::var_os("LYCHEE_HOST").is_none() {
        cmd.env("LYCHEE_HOST", "127.0.0.1");
    }
    let mut child = match cmd.spawn() {
        Ok(c) => c,
        Err(e) => return (format!("cannot run the program: {}", e), true),
    };
    let (out, err) = (drain(child.stdout.take().unwrap()), drain(child.stderr.take().unwrap()));
    let (mut pipe, given) = (child.stdin.take().unwrap(), stdin.as_bytes().to_vec());
    std::thread::spawn(move || {
        let _ = pipe.write_all(&given);
    });
    let start = Instant::now();
    let status = loop {
        match child.try_wait() {
            Ok(Some(s)) => break Some(s),
            Ok(None) if start.elapsed() < limit => std::thread::sleep(Duration::from_millis(3)),
            _ => {
                let _ = child.kill();
                let _ = child.wait();
                break None;
            }
        }
    };
    let (out, err) = (shown(&out), shown(&err));
    let mut s = out.trim_end().to_string();
    if !err.trim().is_empty() {
        s.push_str(&format!("{}stderr:\n{}", if s.is_empty() { "" } else { "\n" }, err.trim_end()));
    }
    let end = match &status {
        Some(c) if c.success() => String::new(),
        Some(c) => format!("exit code {}", c.code().map_or("unknown (stopped by a signal)".to_string(), |c| c.to_string())),
        None => format!("stopped after {} seconds; `timeout` allows more", limit.as_secs_f64()),
    };
    if !end.is_empty() {
        s.push_str(&format!("{}{}", if s.is_empty() { "" } else { "\n" }, end));
    }
    if s.is_empty() {
        s.push_str("no output, exit code 0");
    }
    (s, !status.map_or(false, |c| c.success()))
}

/// The answer of a tool, and whether it is an error.
fn call(name: &str, args: &Json, dir: &Path) -> Result<(String, bool), String> {
    match name {
        "spec" => {
            let words: Vec<String> = args.get("topic").str().unwrap_or("").split([' ', ',']).filter(|w| !w.is_empty()).map(|w| w.to_string()).collect();
            Ok(spec(&words).map_or_else(|e| (e, true), |s| (s, false)))
        }
        "summary" => {
            let m = args.get("module").str().ok_or("give `module`, such as std/http")?;
            Ok(match summary(m) {
                Ok(s) => (s, false),
                Err(f) => (errors(&f), true),
            })
        }
        "check" if *args.get("fix") == Json::Bool(true) => {
            let path = args.get("file").str().ok_or("`fix` changes a file: give `file`, not `source`")?;
            let s = fix(path);
            let ok = s.starts_with("ok");
            Ok((s, !ok))
        }
        "check" => {
            let path = input(args, dir)?;
            Ok(build(&path, Mode::Check).map_or_else(|e| (e, true), |_| ("ok".to_string(), false)))
        }
        "test" | "run" => {
            let path = input(args, dir)?;
            let bytes = match build(&path, if name == "test" { Mode::Test } else { Mode::Build }) {
                Ok(b) => b,
                Err(e) => return Ok((e, true)),
            };
            let exe = dir.join(if cfg!(windows) { "program.exe" } else { "program" });
            std::fs::write(&exe, bytes).map_err(|e| format!("cannot write {}: {}", exe.display(), e))?;
            make_executable(&exe);
            let words: Vec<String> = args.get("args").items().iter().filter_map(|w| w.str().map(|s| s.to_string())).collect();
            let limit = match args.get("timeout") {
                Json::Num(n) if *n > 0.0 => n.min(600.0),
                _ => 30.0,
            };
            Ok(execute(&exe, &words, args.get("stdin").str().unwrap_or(""), Duration::from_secs_f64(limit), name == "test"))
        }
        _ => Err(format!("unknown tool '{}'", name)),
    }
}

fn answer(msg: &Json, dir: &Path) -> Option<Json> {
    let id = msg.get("id").clone();
    let reply = |key: &str, v: Json| Some(obj(vec![("jsonrpc", text("2.0")), ("id", id.clone()), (key, v)]));
    let fail = |code: f64, m: &str| reply("error", obj(vec![("code", Json::Num(code)), ("message", text(m))]));
    let Some(method) = msg.get("method").str() else {
        // An answer to something: this server asks nothing.
        return if matches!(msg, Json::Obj(_)) && id != Json::Null { None } else { fail(-32600.0, "not a request") };
    };
    if id == Json::Null {
        return None;
    }
    match method {
        "initialize" => {
            let asked = msg.at("params.protocolVersion").str().unwrap_or("");
            let version = VERSIONS.iter().find(|v| **v == asked).unwrap_or(&VERSIONS[0]);
            reply(
                "result",
                obj(vec![
                    ("protocolVersion", text(version)),
                    ("capabilities", obj(vec![("tools", obj(vec![]))])),
                    ("serverInfo", obj(vec![("name", text("lychee")), ("version", text(VERSION))])),
                    ("instructions", text(INSTRUCTIONS)),
                ]),
            )
        }
        "ping" => reply("result", obj(vec![])),
        "tools/list" => reply("result", obj(vec![("tools", tools())])),
        "tools/call" => {
            let name = msg.at("params.name").str().unwrap_or("");
            match call(name, msg.at("params.arguments"), dir) {
                Ok((s, bad)) => reply("result", obj(vec![("content", Json::Arr(vec![obj(vec![("type", text("text")), ("text", text(&s))])])), ("isError", Json::Bool(bad))])),
                Err(m) => fail(-32602.0, &m),
            }
        }
        _ => fail(-32601.0, &format!("unknown method '{}'", method)),
    }
}

pub fn run() -> i32 {
    let dir = match Scratch::new() {
        Ok(d) => d,
        Err(e) => {
            eprintln!("lychee: cannot create a temporary directory: {}", e);
            return 1;
        }
    };
    let mut input = std::io::stdin().lock();
    let mut line = Vec::new();
    loop {
        line.clear();
        match input.read_until(b'\n', &mut line) {
            Ok(0) | Err(_) => return 0,
            Ok(_) => {}
        }
        let s = String::from_utf8_lossy(&line);
        if s.trim().is_empty() {
            continue;
        }
        let out = match parse_json(s.trim()) {
            // Version 2025-03-26 allows several messages in one list.
            Ok(Json::Arr(ms)) => {
                let all: Vec<Json> = ms.iter().filter_map(|m| answer(m, &dir.0)).collect();
                if all.is_empty() { None } else { Some(Json::Arr(all)) }
            }
            Ok(m) => answer(&m, &dir.0),
            Err(_) => Some(obj(vec![("jsonrpc", text("2.0")), ("id", Json::Null), ("error", obj(vec![("code", Json::Num(-32700.0)), ("message", text("not JSON"))]))])),
        };
        if let Some(m) = out {
            let mut o = std::io::stdout().lock();
            if writeln!(o, "{}", m.text()).and_then(|_| o.flush()).is_err() {
                return 0;
            }
        }
    }
}
