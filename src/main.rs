//! Paxel stage 0 compiler: one executable that checks, builds, runs and tests programs.

mod ast;
mod check;
mod codegen;
mod diag;
mod lexer;
mod parser;
mod pe;

use ast::*;
use diag::{Diag, Pos};
use std::path::{Path, PathBuf};

const VERSION: &str = "0.5.0";
const PRELUDE: &str = include_str!("../std/prelude.pxl");
const STD: &[(&str, &str)] = &[
    ("std/http", include_str!("../std/http.pxl")),
    ("std/fs", include_str!("../std/fs.pxl")),
    ("std/json", include_str!("../std/json.pxl")),
    ("std/math", include_str!("../std/math.pxl")),
    ("std/time", include_str!("../std/time.pxl")),
    ("std/encoding", include_str!("../std/encoding.pxl")),
    ("std/hash", include_str!("../std/hash.pxl")),
    ("std/csv", include_str!("../std/csv.pxl")),
];
const SPEC: &str = include_str!("../SPEC.md");
const REFERENCE: &str = include_str!("../docs/REFERENCE.md");

const USAGE: &str = "paxel <command> [file.pxl] [options]
  build <file> [-o out.exe]   compile to a native executable
  run <file> [args...]        compile and run
  test <file...>              compile and run the test blocks
  check <file...>             report errors without building
  summary <file|module>       print signatures only: a file, std/http, std/fs, std/json or core
  spec [full]                 print the short specification, or the long reference
  version                     print the compiler version
options: --json  diagnostics as JSON lines";

#[derive(PartialEq, Clone, Copy)]
enum Mode {
    Build,
    Test,
    Check,
}

struct Loader {
    prog: Program,
    seen: Vec<String>,
    tests: Vec<String>,
    /// Public names of the standard library that are loaded.
    core: Vec<String>,
}

impl Loader {
    fn add(&mut self, name: &str, src: &str, trusted: bool, dir: Option<&Path>) -> Result<(), Vec<Diag>> {
        let file = self.prog.files.len() as u16;
        self.prog.files.push(name.to_string());
        self.prog.trusted.push(trusted);
        let tokens = lexer::lex(src.as_bytes(), file, 1, 1).map_err(|d| vec![d])?;
        let unit = parser::parse(tokens)?;
        for (path, pos) in &unit.imports {
            self.import(path, *pos, dir)?;
        }
        if !trusted && !unit.globals.is_empty() {
            let pos = Pos { file, line: 1, col: 1 };
            return Err(vec![Diag::new(pos, "E050", "`global` is reserved for the standard library", "pass state through parameters or struct fields")]);
        }
        for mut f in unit.funcs {
            if f.is_test {
                f.name = format!("__test_{}", self.tests.len());
                self.tests.push(f.test_name.clone());
            } else if trusted {
                self.core.push(f.name.clone());
            } else if self.core.contains(&f.name) {
                // A program may define a function with the name of a library one. Its own
                // code then calls its version; the library keeps calling the original.
                f.name.push('\'');
            }
            self.prog.funcs.push(f);
        }
        self.prog.structs.extend(unit.structs);
        self.prog.enums.extend(unit.enums);
        self.prog.consts.extend(unit.consts);
        self.prog.globals.extend(unit.globals);
        Ok(())
    }

    fn import(&mut self, path: &str, pos: Pos, dir: Option<&Path>) -> Result<(), Vec<Diag>> {
        let key = path.trim_end_matches(".pxl");
        if let Some((name, src)) = STD.iter().find(|s| s.0 == key) {
            if !self.seen.iter().any(|s| s == name) {
                self.seen.push(name.to_string());
                self.add(name, src, true, None)?;
            }
            return Ok(());
        }
        if key.starts_with("std/") {
            let list: Vec<&str> = STD.iter().map(|s| s.0).collect();
            return Err(vec![Diag::new(pos, "E002", format!("unknown standard module '{}'", path), format!("available: {}", list.join(", ")))]);
        }
        let mut full: PathBuf = dir.unwrap_or(Path::new(".")).join(path);
        if full.extension().is_none() {
            full.set_extension("pxl");
        }
        let id = full.canonicalize().unwrap_or(full.clone()).to_string_lossy().to_string();
        if self.seen.contains(&id) {
            return Ok(());
        }
        self.seen.push(id);
        let src = std::fs::read_to_string(&full)
            .map_err(|_| vec![Diag::new(pos, "E002", format!("cannot read '{}'", full.display()), "import paths are relative to the importing file")])?;
        let display = full.to_string_lossy().replace('\\', "/");
        let parent = full.parent().map(|p| p.to_path_buf());
        self.add(&display, &src, false, parent.as_deref())
    }
}

fn escape_source(s: &str) -> String {
    s.replace('\\', "\\\\").replace('"', "\\\"").replace('$', "\\$").replace('\n', " ")
}

/// Generates the process entry function as Paxel source.
fn entry_source(l: &Loader, mode: Mode) -> Result<String, Diag> {
    if mode == Mode::Test {
        let mut s = String::from("fn __entry() {\n\t__memcheck = 1\n\tfailed := 0\n");
        for (i, name) in l.tests.iter().enumerate() {
            s.push_str(&format!("\t__test_{}() catch e {{\n\t\tfailed += 1\n\t\tprintln(\"FAIL {}: ${{e}}\")\n\t}}\n", i, escape_source(name)));
        }
        // Objects still alive after every test has returned were never released.
        s.push_str("\tif __live != 0 { println(\"leaked: ${__live} objects\") }\n");
        s.push_str(&format!("\tprintln(\"tests: ${{{} - failed}} passed, ${{failed}} failed\")\n", l.tests.len()));
        s.push_str("\tif failed > 0 { exit(1) }\n\texit(0)\n}\n");
        return Ok(s);
    }
    let pos = Pos { file: 1, line: 1, col: 1 };
    let Some(main) = l.prog.funcs.iter().find(|f| f.name == "main") else {
        return Err(Diag::new(pos, "E040", "missing `fn main()`", "add `fn main() { ... }`, or use `paxel test` to run only the tests"));
    };
    if !main.params.is_empty() || main.ret != Type::Void {
        return Err(Diag::new(main.pos, "E040", "main takes no parameters and returns nothing", "write `fn main() { ... }` or `fn main() ! { ... }`"));
    }
    Ok(if main.fallible {
        "fn __entry() {\n\tmain() catch e {\n\t\t__eprint(\"error: ${e}\\n\")\n\t\texit(1)\n\t}\n\texit(0)\n}\n".to_string()
    } else {
        "fn __entry() {\n\tmain()\n\texit(0)\n}\n".to_string()
    })
}

struct Failure {
    diags: Vec<Diag>,
    files: Vec<String>,
}

fn compile(path: &str, mode: Mode) -> Result<Vec<u8>, Failure> {
    let mut l = Loader { prog: Program::default(), seen: Vec::new(), tests: Vec::new(), core: Vec::new() };
    let fail = |l: &Loader, diags: Vec<Diag>| Failure { diags, files: l.prog.files.clone() };
    if let Err(d) = l.add("std/prelude", PRELUDE, true, None) {
        return Err(fail(&l, d));
    }
    let src = match std::fs::read_to_string(path) {
        Ok(s) => s,
        Err(e) => {
            l.prog.files.push(path.to_string());
            let d = Diag::new(Pos { file: 1, line: 1, col: 1 }, "E002", format!("cannot read file: {}", e), "");
            return Err(fail(&l, vec![d]));
        }
    };
    let dir = Path::new(path).parent().map(|p| p.to_path_buf());
    let display = path.replace('\\', "/");
    if let Err(d) = l.add(&display, &src, false, dir.as_deref()) {
        return Err(fail(&l, d));
    }
    let entry = match entry_source(&l, mode) {
        Ok(s) => s,
        Err(d) => return Err(fail(&l, vec![d])),
    };
    if let Err(d) = l.add("<entry>", &entry, true, None) {
        return Err(fail(&l, d));
    }
    let mut prog = l.prog;
    let diags = check::check(&mut prog);
    if !diags.is_empty() {
        return Err(Failure { diags, files: prog.files });
    }
    if mode == Mode::Check {
        return Ok(Vec::new());
    }
    let out = codegen::generate(&prog);
    Ok(pe::build(out.code, out.data, &out.fixups, &out.imports))
}

fn report(f: &Failure, json: bool) {
    for d in &f.diags {
        eprintln!("{}", if json { d.json(&f.files) } else { d.text(&f.files) });
    }
}

fn summary(path: &str) -> Result<String, Failure> {
    let files = vec![path.replace('\\', "/")];
    // Standard modules are embedded: `paxel summary std/http`, `paxel summary core`.
    let key = path.trim_end_matches(".pxl");
    let embedded = if key == "core" || key == "std/prelude" { Some(PRELUDE) } else { STD.iter().find(|s| s.0 == key).map(|s| s.1) };
    let src = match embedded {
        Some(s) => s.to_string(),
        None => std::fs::read_to_string(path).map_err(|e| Failure {
            diags: vec![Diag::new(Pos { file: 0, line: 1, col: 1 }, "E002", format!("cannot read file: {}", e), "")],
            files: files.clone(),
        })?,
    };
    let unit = lexer::lex(src.as_bytes(), 0, 1, 1)
        .map_err(|d| vec![d])
        .and_then(parser::parse)
        .map_err(|diags| Failure { diags, files: files.clone() })?;
    let mut out = String::new();
    for (p, _) in &unit.imports {
        out.push_str(&format!("import \"{}\"\n", p));
    }
    for (n, e) in &unit.consts {
        let v = match &e.kind {
            EK::Int(v) => v.to_string(),
            EK::Bool(b) => b.to_string(),
            EK::Str(s) => format!("{:?}", String::from_utf8_lossy(s)),
            _ => "?".into(),
        };
        out.push_str(&format!("const {} = {}\n", n, v));
    }
    for s in &unit.structs {
        let fs: Vec<String> = s.fields.iter().map(|f| format!("{} {}", f.0, f.1.show())).collect();
        out.push_str(&format!("struct {} {{ {} }}\n", s.name, fs.join(", ")));
    }
    for e in &unit.enums {
        let vs: Vec<String> = e
            .variants
            .iter()
            .map(|v| {
                if v.1.is_empty() {
                    v.0.clone()
                } else {
                    let ts: Vec<String> = v.1.iter().map(|t| t.show()).collect();
                    format!("{}({})", v.0, ts.join(", "))
                }
            })
            .collect();
        out.push_str(&format!("enum {} {{ {} }}\n", e.name, vs.join(", ")));
    }
    for f in &unit.funcs {
        if f.is_test {
            out.push_str(&format!("test \"{}\"\n", f.test_name));
            continue;
        }
        if embedded.is_some() && (f.name.starts_with("__") || f.ext.is_some()) {
            continue;
        }
        let ps: Vec<String> = f.params.iter().map(|p| format!("{} {}", p.0, p.1.show())).collect();
        let mut ret = String::new();
        if f.fallible {
            ret.push_str(" !");
        }
        if f.ret != Type::Void {
            ret.push_str(if f.fallible { "" } else { " " });
            ret.push_str(&f.ret.show());
        }
        let ext = match &f.ext {
            Some(d) => format!("extern \"{}\" ", d),
            None => String::new(),
        };
        out.push_str(&format!("{}fn {}({}){}\n", ext, f.name, ps.join(", "), ret));
    }
    Ok(out)
}

fn run_exe(bytes: &[u8], args: &[String]) -> i32 {
    let exe = std::env::temp_dir().join(format!("paxel-{}.exe", std::process::id()));
    if let Err(e) = std::fs::write(&exe, bytes) {
        eprintln!("paxel: cannot write {}: {}", exe.display(), e);
        return 1;
    }
    let status = std::process::Command::new(&exe).args(args).status();
    let _ = std::fs::remove_file(&exe);
    match status {
        Ok(s) => s.code().unwrap_or(1),
        Err(e) => {
            eprintln!("paxel: cannot run {}: {}", exe.display(), e);
            1
        }
    }
}

fn main() {
    let mut args: Vec<String> = std::env::args().skip(1).collect();
    let json = args.iter().take(3).any(|a| a == "--json");
    if json {
        let i = args.iter().position(|a| a == "--json").unwrap();
        args.remove(i);
    }
    let cmd = args.first().map(|s| s.as_str()).unwrap_or("");
    match cmd {
        "version" | "--version" => {
            println!("paxel {}", VERSION);
            return;
        }
        "spec" => {
            print!("{}", if args.get(1).map(|a| a == "full").unwrap_or(false) { REFERENCE } else { SPEC });
            return;
        }
        "build" | "run" | "test" | "check" | "summary" => {}
        _ => {
            eprintln!("{}", USAGE);
            std::process::exit(if cmd.is_empty() || cmd == "help" || cmd == "--help" { 0 } else { 1 });
        }
    }
    let Some(file) = args.get(1).cloned() else {
        eprintln!("paxel: missing file\n{}", USAGE);
        std::process::exit(1);
    };
    if cmd == "summary" {
        match summary(&file) {
            Ok(s) => print!("{}", s),
            Err(f) => {
                report(&f, json);
                std::process::exit(1);
            }
        }
        return;
    }
    // `paxel test a.pxl b.pxl` handles several files in one call.
    if (cmd == "test" || cmd == "check") && args.len() > 2 {
        use std::io::Write;
        let mut failed = false;
        for f in &args[1..] {
            print!("{}: ", f.replace('\\', "/"));
            let _ = std::io::stdout().flush();
            match compile(f, if cmd == "test" { Mode::Test } else { Mode::Check }) {
                Ok(bytes) => {
                    if cmd == "check" {
                        println!("ok");
                    } else if run_exe(&bytes, &[]) != 0 {
                        failed = true;
                    }
                }
                Err(e) => {
                    println!("errors");
                    report(&e, json);
                    failed = true;
                }
            }
        }
        std::process::exit(failed as i32);
    }
    let mode = match cmd {
        "test" => Mode::Test,
        "check" => Mode::Check,
        _ => Mode::Build,
    };
    let bytes = match compile(&file, mode) {
        Ok(b) => b,
        Err(f) => {
            report(&f, json);
            std::process::exit(1);
        }
    };
    match cmd {
        "check" => println!("ok"),
        "build" => {
            let out = match args.iter().position(|a| a == "-o") {
                Some(i) if i + 1 < args.len() => PathBuf::from(&args[i + 1]),
                _ => Path::new(&file).with_extension("exe"),
            };
            if let Err(e) = std::fs::write(&out, &bytes) {
                eprintln!("paxel: cannot write {}: {}", out.display(), e);
                std::process::exit(1);
            }
            println!("{} ({} bytes)", out.display().to_string().replace('\\', "/"), bytes.len());
        }
        _ => {
            let code = run_exe(&bytes, &args[2..]);
            std::process::exit(code);
        }
    }
}
