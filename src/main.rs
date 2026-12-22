//! Lychee stage 0 compiler: one executable that checks, builds, runs and tests programs.

mod ast;
mod check;
mod diag;
mod elf;
#[cfg(all(target_os = "linux", target_arch = "x86_64"))]
mod host;
mod interp;
#[path = "stubs/crypto.rs"]
mod crypto_code;
mod ir;
mod lexer;
mod borrow;
mod lower;
mod lsp;
mod mcp;
mod new;
mod upgrade;
mod opt;
mod parser;
mod pe;
mod pkg;
mod regalloc;
mod scope;
mod shadow;
mod x64;

use ast::*;
use diag::{Diag, Pos};
use std::path::{Path, PathBuf};

const VERSION: &str = env!("CARGO_PKG_VERSION");
const PRELUDE: &[(&str, &str)] = &[
    ("std/prelude", include_str!("../std/prelude.lych")),
    ("std/prelude_copies", include_str!("../std/prelude_copies.lych")),
    ("std/prelude_decimals", include_str!("../std/prelude_decimals.lych")),
    ("std/prelude_floats", include_str!("../std/prelude_floats.lych")),
    ("std/prelude_format", include_str!("../std/prelude_format.lych")),
    ("std/prelude_lists", include_str!("../std/prelude_lists.lych")),
    ("std/prelude_maps", include_str!("../std/prelude_maps.lych")),
    ("std/prelude_show", include_str!("../std/prelude_show.lych")),
    ("std/prelude_sort", include_str!("../std/prelude_sort.lych")),
    ("std/prelude_system", include_str!("../std/prelude_system.lych")),
    ("std/prelude_text", include_str!("../std/prelude_text.lych")),
    ("std/prelude_threads", include_str!("../std/prelude_threads.lych")),
    ("std/prelude_trace", include_str!("../std/prelude_trace.lych")),
];
const OS_WINDOWS: &[(&str, &str)] = &[
    ("std/os_windows", include_str!("../std/os_windows.lych")),
    ("std/os_windows_files", include_str!("../std/os_windows_files.lych")),
    ("std/os_windows_net", include_str!("../std/os_windows_net.lych")),
    ("std/os_windows_run", include_str!("../std/os_windows_run.lych")),
];
const OS_LINUX: &[(&str, &str)] = &[
    ("std/os_linux", include_str!("../std/os_linux.lych")),
    ("std/os_linux_files", include_str!("../std/os_linux_files.lych")),
    ("std/os_linux_net", include_str!("../std/os_linux_net.lych")),
    ("std/os_linux_run", include_str!("../std/os_linux_run.lych")),
];
const STD: &[(&str, &str)] = &[
    ("std/http", include_str!("../std/http.lych")),
    ("std/fs", include_str!("../std/fs.lych")),
    ("std/json", include_str!("../std/json.lych")),
    ("std/math", include_str!("../std/math.lych")),
    ("std/time", include_str!("../std/time.lych")),
    ("std/encoding", include_str!("../std/encoding.lych")),
    ("std/hash", include_str!("../std/hash.lych")),
    ("std/csv", include_str!("../std/csv.lych")),
    ("std/regex", include_str!("../std/regex.lych")),
    ("std/template", include_str!("../std/template.lych")),
    ("std/url", include_str!("../std/url.lych")),
    ("std/crypto", include_str!("../std/crypto.lych")),
    ("std/db", include_str!("../std/db.lych")),
    ("std/web", include_str!("../std/web.lych")),
    ("std/ws", include_str!("../std/ws.lych")),
    ("std/heap", include_str!("../std/heap.lych")),
    ("std/deque", include_str!("../std/deque.lych")),
    ("std/linalg", include_str!("../std/linalg.lych")),
    ("std/solve", include_str!("../std/solve.lych")),
];
/// Modules that other standard modules import and that `available:` does not list: parts of a
/// module, named module_part, std/x509 and std/tls13. std/tls has one source per target.
const HIDDEN: &[(&str, &str)] = &[
    ("std/http_client", include_str!("../std/http_client.lych")),
    ("std/x509", include_str!("../std/x509.lych")),
    ("std/host", include_str!("../std/host.lych")),
    ("std/tls13", include_str!("../std/tls13.lych")),
    ("std/http_serve", include_str!("../std/http_serve.lych")),
    ("std/http_tls", include_str!("../std/http_tls.lych")),
    ("std/http_conn", include_str!("../std/http_conn.lych")),
    ("std/http_upload", include_str!("../std/http_upload.lych")),
    ("std/http_file", include_str!("../std/http_file.lych")),
    ("std/web_session", include_str!("../std/web_session.lych")),
    ("std/web_answer", include_str!("../std/web_answer.lych")),
    ("std/ws_send", include_str!("../std/ws_send.lych")),
    ("std/ws_receive", include_str!("../std/ws_receive.lych")),
    ("std/db_pages", include_str!("../std/db_pages.lych")),
    ("std/db_tree", include_str!("../std/db_tree.lych")),
    ("std/db_log", include_str!("../std/db_log.lych")),
    ("std/db_rows", include_str!("../std/db_rows.lych")),
    ("std/db_tables", include_str!("../std/db_tables.lych")),
    ("std/json_typed", include_str!("../std/json_typed.lych")),
    ("std/crypto_sha512", include_str!("../std/crypto_sha512.lych")),
    ("std/crypto_gcm", include_str!("../std/crypto_gcm.lych")),
    ("std/crypto_chacha", include_str!("../std/crypto_chacha.lych")),
    ("std/crypto_aes", include_str!("../std/crypto_aes.lych")),
    ("std/crypto_x25519", include_str!("../std/crypto_x25519.lych")),
    ("std/crypto_bignum", include_str!("../std/crypto_bignum.lych")),
    ("std/crypto_rsa", include_str!("../std/crypto_rsa.lych")),
    ("std/crypto_ecdsa", include_str!("../std/crypto_ecdsa.lych")),
    ("std/crypto_sign", include_str!("../std/crypto_sign.lych")),
    ("std/crypto_password", include_str!("../std/crypto_password.lych")),
    ("std/x509_verify", include_str!("../std/x509_verify.lych")),
    ("std/x509_pem", include_str!("../std/x509_pem.lych")),
    ("std/tls13_records", include_str!("../std/tls13_records.lych")),
    ("std/tls13_handshake", include_str!("../std/tls13_handshake.lych")),
    ("std/template_html", include_str!("../std/template_html.lych")),
    ("std/regex_parse", include_str!("../std/regex_parse.lych")),
    ("std/regex_run", include_str!("../std/regex_run.lych")),
    ("std/math_trig", include_str!("../std/math_trig.lych")),
    ("std/math_int", include_str!("../std/math_int.lych")),
    ("std/linalg_loops", include_str!("../std/linalg_loops.lych")),
    ("std/linalg_solve", include_str!("../std/linalg_solve.lych")),
    ("std/linalg_eigen", include_str!("../std/linalg_eigen.lych")),
    ("std/solve_calculus", include_str!("../std/solve_calculus.lych")),
    ("std/solve_minima", include_str!("../std/solve_minima.lych")),
];
const TLS_WINDOWS: &str = include_str!("../std/tls_windows.lych");
const TLS_LINUX: &str = include_str!("../std/tls_linux.lych");
const SPEC: &str = include_str!("../SPEC.md");
const REFERENCE: &str = include_str!("../docs/REFERENCE.md");

const USAGE: &str = "lychee <command> [file.lych] [options]
  build <file> [-o out]       compile to a native executable
  run <file> [args...]        compile and run
  test <file...>              compile and run the test blocks
  check <file...>             report errors without building
  summary <file|module>       print public signatures only: a file, a package, a std module, or core
  add <path@version>          download a package and pin it in lychee.mod and lychee.lock;
                              --from <git url or directory> when it is not https://<path>.git
  get                         download the packages that lychee.lock pins (builds stay offline)
  spec [module...|all|full]   print the short specification, the part of a module such as http, or the long reference
  lsp                         language server for editors, on stdin and stdout
  mcp                         the compiler as tools for a coding agent (Model Context Protocol)
  version                     print the compiler version
  new <template> <dir>        start a project: site, api, cli or worker
  upgrade [--force]           replace this lychee with the latest release
options, right after the command:
  --json                      diagnostics as JSON lines
  --target windows|linux      system the program is built for; default: this one";

#[derive(PartialEq, Clone, Copy)]
enum Mode {
    Build,
    Test,
    Check,
}

/// Operating system the program is compiled for.
#[derive(PartialEq, Clone, Copy)]
enum Os {
    Windows,
    Linux,
}

const HOST: Os = if cfg!(windows) { Os::Windows } else { Os::Linux };

/// Index in `Program::files` of the file named on the command line: it follows the prelude and the system layer.
const MAIN_FILE: u16 = (PRELUDE.len() + OS_WINDOWS.len()) as u16;
const _: () = assert!(OS_WINDOWS.len() == OS_LINUX.len());

/// The files that every program for a system starts with.
fn base_files(os: Os) -> impl Iterator<Item = &'static (&'static str, &'static str)> {
    PRELUDE.iter().chain(if os == Os::Linux { OS_LINUX } else { OS_WINDOWS })
}

/// The source of a standard module with that of its parts, or of the core library.
fn std_text(key: &str) -> Option<String> {
    if key == "core" || key == "std/prelude" {
        return Some(PRELUDE.iter().map(|p| p.1).collect());
    }
    let parts = format!("{}_", key);
    let main = STD.iter().chain(HIDDEN).find(|s| s.0 == key)?;
    Some(std::iter::once(main).chain(HIDDEN.iter().filter(|s| s.0.starts_with(&parts))).map(|s| s.1).collect())
}

struct Loader {
    prog: Program,
    seen: Vec<String>,
    tests: Vec<String>,
    /// Public names of the standard library that are loaded.
    core: Vec<String>,
    /// Set by the language server.
    ide: Option<Ide>,
    os: Os,
    /// Per file: its imports, as file index, path as written and alias.
    links: Vec<Vec<(u16, String, Option<String>)>>,
    /// Canonical path and file index of every user file loaded.
    user_files: Vec<(String, u16)>,
    /// The same by the path as joined, which spares asking the system for it again.
    by_path: std::collections::HashMap<PathBuf, u16>,
    /// Directory of the main file, where the search for lychee.mod starts.
    main_dir: Option<PathBuf>,
    /// The project of the main file, read at the first package import.
    project: Option<Option<pkg::Project>>,
    /// Packages whose hash was checked in this build.
    verified: Vec<String>,
}

/// Loading for the language server: errors do not stop it, and open editor buffers replace
/// the files on disk.
#[derive(Default)]
struct Ide {
    /// Syntax errors and unreadable imports.
    errors: Vec<Diag>,
    /// Text of every loaded file, by file index.
    sources: Vec<String>,
    /// Unsaved editor text by canonical path.
    open: Vec<(String, String)>,
}

impl Loader {
    fn new(ide: Option<Ide>, os: Os) -> Loader {
        Loader { prog: Program::default(), seen: Vec::new(), tests: Vec::new(), core: Vec::new(), ide, os, links: Vec::new(), user_files: Vec::new(), by_path: Default::default(), main_dir: None, project: None, verified: Vec::new() }
    }

    /// The file of a package import, from the cache, checked against lychee.lock.
    fn package_file(&mut self, path: &str) -> Result<PathBuf, (String, String)> {
        if self.project.is_none() {
            let root = self.main_dir.as_deref().and_then(pkg::find_root);
            let p = match root {
                Some(r) => Some(pkg::load_project(&r).map_err(|e| (e, format!("fix {}", pkg::MANIFEST)))?),
                None => None,
            };
            self.project = Some(p);
        }
        pkg::resolve(self.project.as_ref().and_then(|p| p.as_ref()), &pkg::cache_dir(), path, &mut self.verified)
    }

    /// Adds the main file. It is known by its path like any other, so a file that it imports
    /// can import it back.
    fn add_main(&mut self, path: &Path, src: &str) -> Result<(), Vec<Diag>> {
        let id = path.canonicalize().unwrap_or(path.to_path_buf()).to_string_lossy().to_string();
        self.user_files.push((id, MAIN_FILE));
        let dir = path.parent().map(|p| p.to_path_buf());
        self.main_dir = Some(dir.clone().unwrap_or_default());
        self.add(&path.to_string_lossy().replace('\\', "/"), src, false, dir.as_deref())
    }

    /// Settles which names each file sees, once every file is loaded.
    fn finish(&mut self) {
        scope::build(&mut self.prog, &self.links, MAIN_FILE);
    }

    /// An error that stops loading, except for the language server, which notes it and goes on.
    fn fail(&mut self, d: Vec<Diag>) -> Result<(), Vec<Diag>> {
        match &mut self.ide {
            Some(ide) => {
                ide.errors.extend(d);
                Ok(())
            }
            None => Err(d),
        }
    }

    /// Adds a file of the standard library, without the bodies of its functions.
    fn add_std(&mut self, name: &str, src: &'static str) -> Result<(), Vec<Diag>> {
        if self.ide.is_some() || check::check_everything() {
            return self.add(name, src, true, None);
        }
        let file = self.prog.files.len() as u16;
        let (tokens, unread) = lexer::lex_outline(src, file).map_err(|d| vec![d])?;
        let from = self.prog.funcs.len();
        self.add_tokens(name, src, tokens, true, None)?;
        let mut unread = unread.into_iter().peekable();
        for f in &mut self.prog.funcs[from..] {
            if f.pos.file == file && unread.peek().map_or(false, |u| u.fn_line == f.pos.line) {
                f.unread = unread.next().map(|u| (&src[u.range], u.pos));
            }
        }
        Ok(())
    }

    fn add(&mut self, name: &str, src: &str, trusted: bool, dir: Option<&Path>) -> Result<(), Vec<Diag>> {
        let file = self.prog.files.len() as u16;
        let tokens = if self.ide.is_some() {
            let (t, d) = lsp::lex_lenient(src, file);
            self.fail(d)?;
            t
        } else {
            match lexer::lex(src.as_bytes(), file, 1, 1) {
                Ok(t) => t,
                Err(d) => {
                    self.prog.files.push(name.to_string());
                    return Err(vec![d]);
                }
            }
        };
        self.add_tokens(name, src, tokens, trusted, dir)
    }

    fn add_tokens(&mut self, name: &str, src: &str, tokens: Vec<lexer::Token>, trusted: bool, dir: Option<&Path>) -> Result<(), Vec<Diag>> {
        let file = self.prog.files.len() as u16;
        self.prog.files.push(name.to_string());
        self.prog.trusted.push(trusted);
        if let Some(ide) = &mut self.ide {
            ide.sources.push(src.to_string());
        }
        let unit = match &mut self.ide {
            Some(ide) => {
                let (unit, d) = parser::parse_partial(tokens);
                ide.errors.extend(d);
                unit
            }
            None => parser::parse(tokens)?,
        };
        if self.links.len() <= file as usize {
            self.links.resize(file as usize + 1, Vec::new());
        }
        for imp in &unit.imports {
            if let Some(a) = &imp.alias {
                if self.links[file as usize].iter().any(|l| l.2.as_ref() == Some(a)) {
                    let d = Diag::new(imp.pos, "E015", format!("the name '{}' is used for two imports", a), "give each import its own name after `as`");
                    self.fail(vec![d])?;
                    continue;
                }
            }
            match self.import(&imp.path, imp.pos, dir, imp.alias.is_some()) {
                Ok(Some(g)) => self.links[file as usize].push((g, imp.path.clone(), imp.alias.clone())),
                Ok(None) => {}
                Err(d) => self.fail(d)?,
            }
        }
        if !trusted && !unit.globals.is_empty() {
            let pos = Pos { file, line: 1, col: 1 };
            self.fail(vec![Diag::new(pos, "E050", "`global` is reserved for the standard library", "pass state through parameters or struct fields")])?;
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

    /// Loads an import unless it is loaded already: the file index of a user file, `None`
    /// for a standard module.
    fn import(&mut self, path: &str, pos: Pos, dir: Option<&Path>, aliased: bool) -> Result<Option<u16>, Vec<Diag>> {
        let key = path.trim_end_matches(".lych");
        let tls = ("std/tls", if self.os == Os::Linux { TLS_LINUX } else { TLS_WINDOWS });
        let found = STD.iter().chain(HIDDEN.iter()).chain(std::iter::once(&tls)).find(|s| s.0 == key);
        if let Some((name, src)) = found {
            if aliased {
                let fix = format!("write `import \"{}\"`; standard names are visible in every file", key);
                return Err(vec![Diag::new(pos, "E002", "a standard module cannot be imported with `as`", fix)]);
            }
            if !self.seen.iter().any(|s| s == name) {
                self.seen.push(name.to_string());
                self.add_std(name, src)?;
            }
            return Ok(None);
        }
        if key.starts_with("std/") {
            let list: Vec<&str> = STD.iter().map(|s| s.0).collect();
            return Err(vec![Diag::new(pos, "E002", format!("unknown standard module '{}'", path), format!("available: {}", list.join(", ")))]);
        }
        let mut full: PathBuf = if pkg::is_package(path) {
            self.package_file(path).map_err(|(m, f)| vec![Diag::new(pos, "E002", m, f)])?
        } else {
            dir.unwrap_or(Path::new(".")).join(path)
        };
        if full.extension().is_none() {
            full.set_extension("lych");
        }
        if let Some(f) = self.by_path.get(&full) {
            return Ok(Some(*f));
        }
        let id = full.canonicalize().unwrap_or(full.clone()).to_string_lossy().to_string();
        if let Some(u) = self.user_files.iter().find(|u| u.0 == id) {
            self.by_path.insert(full, u.1);
            return Ok(Some(u.1));
        }
        let open = self.ide.as_ref().and_then(|ide| ide.open.iter().find(|o| o.0 == id)).map(|o| o.1.clone());
        self.seen.push(id);
        let src = match open {
            Some(s) => s,
            None => std::fs::read_to_string(&full)
                .map_err(|_| vec![Diag::new(pos, "E002", format!("cannot read '{}'", full.display()), "import paths are relative to the importing file")])?,
        };
        let display = full.to_string_lossy().replace('\\', "/");
        let parent = full.parent().map(|p| p.to_path_buf());
        let file = self.prog.files.len() as u16;
        self.user_files.push((self.seen.last().cloned().unwrap_or_default(), file));
        self.by_path.insert(full.clone(), file);
        self.add(&display, &src, false, parent.as_deref())?;
        Ok(Some(file))
    }
}

fn escape_source(s: &str) -> String {
    s.replace('\\', "\\\\").replace('"', "\\\"").replace('$', "\\$").replace('\n', " ")
}

/// Generates the process entry function as Lychee source, and `__cleanups`, which lets go of
/// the state that libraries keep between calls (idle connections). The test runner calls it
/// before counting leaks, and every thread calls it when it ends.
fn entry_source(l: &Loader, mode: Mode) -> Result<String, Diag> {
    let mut cleanups = String::from("fn __cleanups() {\n");
    for f in &l.prog.funcs {
        if f.name.starts_with("__cleanup_") {
            cleanups.push_str(&format!("\t{}()\n", f.name));
        }
    }
    cleanups.push_str("}\n");
    entry_main(l, mode).map(|s| s + &cleanups)
}

fn entry_main(l: &Loader, mode: Mode) -> Result<String, Diag> {
    if mode == Mode::Test {
        let mut s = String::from("fn __entry() {\n\t__os_guard(true)\n\t__memcheck = 1\n\tfailed := 0\n");
        for (i, name) in l.tests.iter().enumerate() {
            s.push_str(&format!("\t__test_{}() catch e {{\n\t\tfailed += 1\n\t\tprintln(\"FAIL {}: ${{e}}\")\n\t}}\n", i, escape_source(name)));
        }
        // Library state kept between calls is let go before counting.
        s.push_str("\t__cleanups()\n");
        // Objects still alive after every test has returned were never released, in this
        // thread or in the threads the tests started.
        s.push_str("\tleaked := __live + __thread_leaks()\n\tif leaked != 0 { println(\"leaked: ${leaked} objects\") }\n");
        s.push_str(&format!("\tprintln(\"tests: ${{{} - failed}} passed, ${{failed}} failed\")\n", l.tests.len()));
        s.push_str("\tif failed > 0 { exit(1) }\n\texit(0)\n}\n");
        return Ok(s);
    }
    let pos = Pos { file: MAIN_FILE, line: 1, col: 1 };
    let Some(main) = l.prog.funcs.iter().find(|f| f.name == "main") else {
        // A file of functions for other files to import can be checked without a main.
        if mode == Mode::Check {
            return Ok("fn __entry() {
	exit(0)
}
".to_string());
        }
        return Err(Diag::new(pos, "E040", "missing `fn main()`", "add `fn main() { ... }`, or use `lychee test` to run only the tests"));
    };
    if !main.params.is_empty() || main.ret != Type::Void {
        return Err(Diag::new(main.pos, "E040", "main takes no parameters and returns nothing", "write `fn main() { ... }` or `fn main() ! { ... }`"));
    }
    Ok(if main.fallible {
        "fn __entry() {\n\t__os_guard(true)\n\tmain() catch e {\n\t\t__eprint(\"error: ${e}\\n\")\n\t\texit(1)\n\t}\n\texit(0)\n}\n".to_string()
    } else {
        "fn __entry() {\n\t__os_guard(true)\n\tmain()\n\texit(0)\n}\n".to_string()
    })
}

struct Failure {
    diags: Vec<Diag>,
    files: Vec<String>,
}

/// True when programs run in the interpreter instead of as native executables: always in
/// the WebAssembly build of the playground, and with `LYCHEE_INTERP=1`. `LYCHEE_INTERP=check`
/// also checks every access to memory.
fn interpreted() -> bool {
    cfg!(target_family = "wasm") || std::env::var("LYCHEE_INTERP").map_or(false, |v| v != "0")
}

fn memory_check() -> bool {
    std::env::var("LYCHEE_INTERP").map_or(false, |v| v == "check")
}

/// Checks a program for the Linux target and runs it in the interpreter.
fn interpret(path: &str, mode: Mode, args: &[String]) -> Result<i32, Failure> {
    let prog = front(path, mode, Os::Linux)?;
    if !memory_check() {
        return Ok(interp::run(&prog, args, None));
    }
    // A program that starts itself again, as some tests do, has to get the interpreter.
    // LYCHEE_SELF: what follows the file are arguments, for `test` too.
    let full = |p: PathBuf| p.canonicalize().unwrap_or(p).to_string_lossy().replace('\'', "'\\''");
    let again = format!("env \"LYCHEE_SELF=$0\" '{}' {} '{}'", full(std::env::current_exe().unwrap_or_default()), if mode == Mode::Test { "test" } else { "run" }, path.replace('\'', "'\\''"));
    Ok(interp::run(&prog, args, Some(again)))
}

fn compile(path: &str, mode: Mode, os: Os) -> Result<Vec<u8>, Failure> {
    let prog = front(path, mode, os)?;
    back(prog, mode, os)
}

/// Loads and checks a program.
fn front(path: &str, mode: Mode, os: Os) -> Result<Program, Failure> {
    let loading = std::time::Instant::now();
    let mut l = Loader::new(None, os);
    let fail = |l: &Loader, diags: Vec<Diag>| Failure { diags, files: l.prog.files.clone() };
    for (name, src) in base_files(os) {
        if let Err(d) = l.add_std(name, src) {
            return Err(fail(&l, d));
        }
    }
    let src = match std::fs::read_to_string(path) {
        Ok(s) => s,
        Err(e) => {
            l.prog.files.push(path.to_string());
            let d = Diag::new(Pos { file: MAIN_FILE, line: 1, col: 1 }, "E002", format!("cannot read file: {}", e), "");
            return Err(fail(&l, vec![d]));
        }
    };
    if let Err(d) = l.add_main(Path::new(path), &src) {
        return Err(fail(&l, d));
    }
    l.finish();
    // Tests of the checking mode, and of the inside of the library under it, may use the raw
    // intrinsics: nothing they do goes unchecked.
    if memory_check() && src.starts_with("// raw memory: LYCHEE_INTERP=check") {
        l.prog.trusted[MAIN_FILE as usize] = true;
    }
    let entry = match entry_source(&l, mode) {
        Ok(s) => s,
        Err(d) => return Err(fail(&l, vec![d])),
    };
    if let Err(d) = l.add("<entry>", &entry, true, None) {
        return Err(fail(&l, d));
    }
    let mut prog = l.prog;
    let loaded = loading.elapsed();
    let started = std::time::Instant::now();
    let diags = check::check(&mut prog);
    let checked = started.elapsed();
    if !diags.is_empty() {
        return Err(Failure { diags, files: prog.files });
    }
    // LYCHEE_TIME=1 reports where the compile time goes.
    if std::env::var("LYCHEE_TIME").is_ok() {
        eprintln!("load {} us, check {} us", loaded.as_micros(), checked.as_micros());
    }
    Ok(prog)
}

/// Generates the executable of a checked program.
fn back(prog: Program, mode: Mode, os: Os) -> Result<Vec<u8>, Failure> {
    let started = std::time::Instant::now();
    if mode == Mode::Check && os == Os::Windows {
        return Ok(Vec::new());
    }
    let out = x64::generate(&prog, os == Os::Linux);
    // LYCHEE_TIME=1 reports where the compile time goes.
    if std::env::var("LYCHEE_TIME").is_ok() {
        eprintln!("generate {} us, code {} bytes", started.elapsed().as_micros(), out.code.len());
    }
    if os == Os::Windows {
        return Ok(pe::build(out.code, out.data, &out.fixups, &out.data_ptrs, &out.code_ptrs, &out.imports));
    }
    // Linux has no DLLs: an `extern` function that the program reaches cannot be linked.
    let mut diags = Vec::new();
    for (dll, sym) in &out.imports {
        if let Some(f) = prog.funcs.iter().find(|f| f.ext.as_ref() == Some(dll) && &f.sym == sym) {
            let msg = format!("extern function '{}' of {} cannot be used on Linux", f.name.trim_end_matches('\''), dll);
            diags.push(Diag::new(f.pos, "E051", msg, "use the standard library instead, or build with `--target windows`"));
        }
    }
    if !diags.is_empty() {
        return Err(Failure { diags, files: prog.files });
    }
    if mode == Mode::Check {
        return Ok(Vec::new());
    }
    Ok(elf::build(out.code, out.data, &out.fixups, &out.data_ptrs, &out.code_ptrs))
}

fn report(f: &Failure, json: bool) {
    if json {
        for line in json_lines(f) {
            eprintln!("{}", line);
        }
        return;
    }
    for d in &f.diags {
        eprintln!("{}", d.text(&f.files));
    }
}

/// What `lychee spec` prints: the language and the core library; with names of modules, their
/// sections; with `all`, the whole of SPEC.md; with `full`, the reference.
fn spec(words: &[String]) -> Result<String, String> {
    let (core, modules) = SPEC.split_once("\n## Modules in detail\n").unwrap_or((SPEC, ""));
    match words {
        [] => return Ok(format!("{}\n", core.trim_end())),
        [w] if w == "full" => return Ok(REFERENCE.to_string()),
        [w] if w == "all" => return Ok(SPEC.to_string()),
        _ => {}
    }
    let sections: Vec<(&str, &str)> = modules.split("\n### ").skip(1).filter_map(|s| s.trim_start_matches("std/").split_once('\n')).collect();
    let mut out = String::new();
    for w in words {
        let name = w.trim_start_matches("std/");
        match sections.iter().find(|s| s.0 == name) {
            Some((n, text)) => out.push_str(&format!("### {}\n{}\n\n", n, text.trim_end())),
            None if STD.iter().any(|s| s.0 == format!("std/{}", name)) => match summary(&format!("std/{}", name)) {
                Ok(s) => out.push_str(&format!("### {}\n\n`import \"std/{}\"`:\n\n```\n{}\n```\n\n", name, name, s.trim_end())),
                Err(_) => return Err(format!("no module '{}'", w)),
            },
            None => return Err(format!("no module '{}'; sections: {}, also `all` and `full`", w, sections.iter().map(|s| s.0).collect::<Vec<_>>().join(", "))),
        }
    }
    Ok(format!("{}\n", out.trim_end()))
}

/// The mechanical edits for each diagnostic of a failure.
fn fix_edits_of(f: &Failure) -> Vec<Vec<diag::Edit>> {
    match f.files.get(MAIN_FILE as usize) {
        Some(main) => lsp::fix_edits(main, &f.diags, &f.files),
        None => Vec::new(),
    }
}

/// `--json`: one object per diagnostic, with the fix as text edits where the language
/// server has a quick fix for it.
fn json_lines(f: &Failure) -> Vec<String> {
    let edits = fix_edits_of(f);
    f.diags.iter().enumerate().map(|(i, d)| d.json(&f.files, edits.get(i).map_or(&[][..], |e| &e[..]))).collect()
}

/// The public signatures of a file, a package, a standard module or the core library. A
/// file's summary includes the names it passes on: those of the files it imports without `as`.
fn summary(path: &str) -> Result<String, Failure> {
    let fail = |m: String, f: String| Failure { diags: vec![Diag::new(Pos { file: 0, line: 1, col: 1 }, "E002", m, f)], files: vec![path.to_string()] };
    // Packages come from the project of the current directory.
    let project = match pkg::find_root(Path::new(".")) {
        Some(r) => Some(pkg::load_project(&r).map_err(|e| fail(e, String::new()))?),
        None => None,
    };
    if pkg::is_package(path) && !Path::new(path).exists() {
        let file = pkg::resolve(project.as_ref(), &pkg::cache_dir(), path, &mut Vec::new()).map_err(|(m, f)| fail(m, f))?;
        return summary_file(&file.to_string_lossy(), &mut Vec::new(), project.as_ref());
    }
    summary_file(path, &mut Vec::new(), project.as_ref())
}

fn summary_file(path: &str, seen: &mut Vec<String>, project: Option<&pkg::Project>) -> Result<String, Failure> {
    let top = seen.is_empty();
    seen.push(Path::new(path).canonicalize().map_or(path.to_string(), |p| p.to_string_lossy().to_string()));
    let files = vec![path.replace('\\', "/")];
    // Standard modules are embedded: `lychee summary std/http`, `lychee summary core`.
    let key = path.trim_end_matches(".lych");
    let embedded = std_text(key);
    let src = match &embedded {
        Some(s) => s.clone(),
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
    // Private names stay out, and so do the internal names of the standard library.
    let hidden = |n: &str| scope::is_private(n);
    let mut passed = String::new();
    for imp in &unit.imports {
        let p = &imp.path;
        if embedded.is_some() && p.starts_with(&format!("{}_", key)) {
            continue;
        }
        if embedded.is_some() || p.starts_with("std/") {
            out.push_str(&format!("import \"{}\"\n", p));
            continue;
        }
        if imp.alias.is_some() {
            continue;
        }
        let file = if pkg::is_package(p) {
            match pkg::resolve(project, &pkg::cache_dir(), p, &mut Vec::new()) {
                Ok(f) => f,
                Err(_) => continue,
            }
        } else {
            let mut f = Path::new(path).parent().unwrap_or(Path::new(".")).join(p);
            if f.extension().is_none() {
                f.set_extension("lych");
            }
            f
        };
        let id = file.canonicalize().map_or(file.to_string_lossy().to_string(), |p| p.to_string_lossy().to_string());
        if !seen.contains(&id) {
            passed.push_str(&summary_file(&file.to_string_lossy(), seen, project)?);
        }
    }
    for (n, e) in unit.consts.iter().filter(|c| !hidden(&c.0)) {
        let v = match &e.kind {
            EK::Int(v) => v.to_string(),
            EK::Bool(b) => b.to_string(),
            EK::Str(s) => format!("{:?}", String::from_utf8_lossy(s)),
            _ => "?".into(),
        };
        out.push_str(&format!("const {} = {}\n", n, v));
    }
    let tps = |t: &Vec<String>| if t.is_empty() { String::new() } else { format!("[{}]", t.join(", ")) };
    for s in unit.structs.iter().filter(|s| !hidden(&s.name)) {
        let fs: Vec<String> = s.fields.iter().map(|f| format!("{} {}", f.0, f.1.show())).collect();
        out.push_str(&format!("struct {}{} {{ {} }}\n", s.name, tps(&s.tparams), fs.join(", ")));
    }
    for e in unit.enums.iter().filter(|e| !hidden(&e.name)) {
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
        out.push_str(&format!("enum {}{} {{ {} }}\n", e.name, tps(&e.tparams), vs.join(", ")));
    }
    for f in &unit.funcs {
        if f.is_test {
            if top {
                out.push_str(&format!("test \"{}\"\n", f.test_name));
            }
            continue;
        }
        if hidden(&f.name) || (embedded.is_some() && f.ext.is_some()) {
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
        out.push_str(&format!("{}fn {}{}({}){}\n", ext, f.name, tps(&f.tparams), ps.join(", "), ret));
    }
    out.push_str(&passed);
    Ok(out)
}

/// Path of a Windows file as the Linux side of WSL sees it: `C:\x\y` becomes `/mnt/c/x/y`.
fn wsl_path(p: &Path) -> String {
    let s = p.to_string_lossy().replace('\\', "/");
    let s = s.trim_start_matches("//?/");
    match s.as_bytes() {
        [d, b':', b'/', ..] if d.is_ascii_alphabetic() => format!("/mnt/{}{}", (*d as char).to_ascii_lowercase(), &s[2..]),
        _ => s.to_string(),
    }
}

#[cfg(unix)]
fn make_executable(p: &Path) {
    use std::os::unix::fs::PermissionsExt;
    let _ = std::fs::set_permissions(p, std::fs::Permissions::from_mode(0o755));
}

#[cfg(not(unix))]
fn make_executable(_: &Path) {}

/// Writes the program to a temporary file and runs it. A Linux program on a Windows host
/// runs inside WSL, in the distribution named by LYCHEE_WSL_DISTRO (default: parrot).
fn run_exe(bytes: &[u8], args: &[String], os: Os, loopback: bool, stable: Option<u64>) -> i32 {
    // LYCHEE_EXE=file writes the program there instead of running it, so that tools can
    // compare the program that `test` builds.
    if let Some(p) = std::env::var_os("LYCHEE_EXE") {
        return std::fs::write(p, bytes).is_err() as i32;
    }
    if os == Os::Windows && HOST != Os::Windows {
        eprintln!("lychee: a Windows program cannot run on this system; use `lychee build --target windows` and copy the file");
        return 1;
    }
    let ext = if os == Os::Windows { ".exe" } else { "" };
    let mut exe = std::env::temp_dir().join(format!("lychee-{}{}", std::process::id(), ext));
    // `lychee run` of one source file always uses the same path, so the Windows firewall
    // asks about a server once and remembers the answer. A second run at the same time
    // finds the file in use and takes the name with the process id.
    if let Some(key) = stable {
        let fixed = std::env::temp_dir().join(format!("lychee-run-{:016x}{}", key, ext));
        if std::fs::write(&fixed, bytes).is_ok() {
            exe = fixed;
        }
    }
    if let Err(e) = std::fs::write(&exe, bytes) {
        eprintln!("lychee: cannot write {}: {}", exe.display(), e);
        return 1;
    }
    make_executable(&exe);
    let mut cmd = if os == HOST {
        std::process::Command::new(&exe)
    } else {
        let distro = std::env::var("LYCHEE_WSL_DISTRO").unwrap_or_else(|_| "parrot".to_string());
        let mut c = std::process::Command::new("wsl.exe");
        c.args(["-d", distro.as_str(), "--exec", wsl_path(&exe).as_str()]);
        c
    };
    if loopback && std::env::var_os("LYCHEE_HOST").is_none() {
        // Test servers listen on this machine only, so the system firewall never asks.
        cmd.env("LYCHEE_HOST", "127.0.0.1");
    }
    let status = cmd.args(args).spawn().and_then(|mut child| {
        #[cfg(windows)]
        job::tie(&child);
        child.wait()
    });
    let _ = std::fs::remove_file(&exe);
    match status {
        Ok(s) => s.code().unwrap_or(1),
        Err(e) => {
            eprintln!("lychee: cannot run {}: {}", exe.display(), e);
            1
        }
    }
}

/// Ties a program that `lychee run` started to this process. Stopping `lychee` by its process
/// id, as scripts and agents do with a server they started, would otherwise leave the program
/// running and its port taken.
#[cfg(windows)]
mod job {
    use std::ffi::c_void;
    use std::os::windows::io::AsRawHandle;

    #[link(name = "kernel32")]
    extern "system" {
        fn CreateJobObjectW(security: *const c_void, name: *const u16) -> *mut c_void;
        fn SetInformationJobObject(job: *mut c_void, class: i32, info: *const c_void, size: u32) -> i32;
        fn AssignProcessToJobObject(job: *mut c_void, process: *mut c_void) -> i32;
    }

    const EXTENDED_LIMITS: i32 = 9;
    // The program ends when the last handle of the job closes, which is when this process
    // ends; what the program itself starts is not part of the job.
    const KILL_ON_JOB_CLOSE: u32 = 0x2000;
    const SILENT_BREAKAWAY_OK: u32 = 0x1000;

    /// When a call fails the program just runs without the tie. The handle stays open on purpose.
    pub fn tie(child: &std::process::Child) {
        // JOBOBJECT_EXTENDED_LIMIT_INFORMATION is 144 bytes on x64, LimitFlags at offset 16.
        let mut info = [0u64; 18];
        info[2] = (KILL_ON_JOB_CLOSE | SILENT_BREAKAWAY_OK) as u64;
        // SAFETY: plain system calls with a buffer of the documented size and live handles.
        unsafe {
            let job = CreateJobObjectW(std::ptr::null(), std::ptr::null());
            if !job.is_null() && SetInformationJobObject(job, EXTENDED_LIMITS, info.as_ptr().cast(), 144) != 0 {
                AssignProcessToJobObject(job, child.as_raw_handle().cast());
            }
        }
    }
}

/// The compiler works through nested code by calling itself, so it runs on a thread with
/// more stack than the main thread of Windows has. The system commits only what is used.
#[cfg(not(target_family = "wasm"))]
fn main() {
    let t = std::thread::Builder::new().stack_size(256 << 20).spawn(command).expect("cannot start a thread");
    if t.join().is_err() {
        std::process::exit(101);
    }
}

#[cfg(target_family = "wasm")]
fn main() {
    command();
}

fn command() {
    let mut args: Vec<String> = std::env::args().skip(1).collect();
    // `--target` is read only before the file: after it, the word belongs to the program being run.
    let mut os = HOST;
    let is_json = |a: Option<&String>| a.map_or(false, |a| a == "--json");
    let i = 1 + is_json(args.first()) as usize;
    let i = i + is_json(args.get(i)) as usize;
    if args.get(i).map_or(false, |a| a == "--target" || a.starts_with("--target=")) {
        let flag = args.remove(i);
        let value = match flag.strip_prefix("--target=") {
            Some(v) => v.to_string(),
            None if i < args.len() => args.remove(i),
            None => String::new(),
        };
        os = match value.as_str() {
            "windows" => Os::Windows,
            "linux" => Os::Linux,
            _ => {
                eprintln!("lychee: unknown target '{}'; use `--target windows` or `--target linux`", value);
                std::process::exit(1);
            }
        };
    }
    let json = args.iter().take(3).any(|a| a == "--json");
    if json {
        let i = args.iter().position(|a| a == "--json").unwrap();
        args.remove(i);
    }
    let cmd = args.first().cloned().unwrap_or_default();
    let cmd = cmd.as_str();
    match cmd {
        "version" | "--version" => {
            println!("lychee {}", VERSION);
            return;
        }
        "spec" => {
            match spec(&args[1..]) {
                Ok(s) => print!("{}", s),
                Err(e) => {
                    eprintln!("lychee: {}", e);
                    std::process::exit(1);
                }
            }
            return;
        }
        "lsp" => std::process::exit(lsp::run()),
        "mcp" => std::process::exit(mcp::run()),
        "new" => std::process::exit(new::run(&args[1..])),
        "upgrade" => std::process::exit(upgrade::run(&args[1..], VERSION)),
        "add" | "get" => std::process::exit(pkg::command(&args)),
        "build" | "run" | "test" | "check" | "summary" => {}
        _ => {
            eprintln!("{}", USAGE);
            std::process::exit(if cmd.is_empty() || cmd == "help" || cmd == "--help" { 0 } else { 1 });
        }
    }
    let Some(file) = args.get(1).cloned() else {
        eprintln!("lychee: missing file\n{}", USAGE);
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
    // `lychee test a.lych b.lych` handles several files in one call.
    if (cmd == "test" || cmd == "check") && args.len() > 2 && !(memory_check() && std::env::var_os("LYCHEE_SELF").is_some()) {
        use std::io::Write;
        let mut failed = false;
        for f in &args[1..] {
            print!("{}: ", f.replace('\\', "/"));
            let _ = std::io::stdout().flush();
            if cmd == "test" && interpreted() {
                match interpret(f, Mode::Test, &[]) {
                    Ok(code) => failed |= code != 0,
                    Err(e) => {
                        println!("errors");
                        report(&e, json);
                        failed = true;
                    }
                }
                continue;
            }
            match compile(f, if cmd == "test" { Mode::Test } else { Mode::Check }, os) {
                Ok(bytes) => {
                    if cmd == "check" {
                        println!("ok");
                    } else if run_exe(&bytes, &[], os, true, None) != 0 {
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
    if (cmd == "run" || cmd == "test") && interpreted() {
        match interpret(&file, mode, &args[2..]) {
            Ok(code) => std::process::exit(code),
            Err(f) => {
                report(&f, json);
                std::process::exit(1);
            }
        }
    }
    if cmd == "build" {
        let rest = &args[2..];
        let known = rest.is_empty() || (rest.len() == 2 && rest[0] == "-o");
        if !known {
            eprintln!("lychee: unexpected arguments after the file: {}; options such as --target go before it: lychee build --target linux {} -o out", rest.join(" "), file);
            std::process::exit(1);
        }
    }
    let bytes = match compile(&file, mode, os) {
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
                _ => Path::new(&file).with_extension(if os == Os::Windows { "exe" } else { "" }),
            };
            if let Err(e) = std::fs::write(&out, &bytes) {
                eprintln!("lychee: cannot write {}: {}", out.display(), e);
                std::process::exit(1);
            }
            if os == Os::Linux {
                make_executable(&out);
            }
            println!("{} ({} bytes)", out.display().to_string().replace('\\', "/"), bytes.len());
        }
        _ => {
            let stable = if cmd == "run" {
                use std::hash::{Hash, Hasher};
                let mut h = std::collections::hash_map::DefaultHasher::new();
                std::fs::canonicalize(&file).unwrap_or_else(|_| PathBuf::from(&file)).hash(&mut h);
                Some(h.finish())
            } else {
                None
            };
            let code = run_exe(&bytes, &args[2..], os, cmd == "test", stable);
            std::process::exit(code);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Raw access to memory stays in a known set of files: the ones that are reviewed and run
    /// under the checking mode (`LYCHEE_INTERP=check`, docs/SECURITY-REVIEW.md). A new file that
    /// needs it is added here on purpose, and one that no longer does is taken out.
    #[test]
    fn raw_memory_stays_in_known_files() {
        const RAW: &[&str] = &["crypto", "crypto_aes", "crypto_bignum", "crypto_chacha", "crypto_ecdsa", "crypto_gcm", "crypto_password", "crypto_rsa", "crypto_sha512", "crypto_sign", "crypto_x25519", "db_log", "db_pages", "db_rows", "db_tables", "db_tree", "fs", "hash", "host", "http", "http_client", "http_conn", "http_serve", "http_tls", "http_upload", "js", "linalg", "linalg_eigen", "linalg_loops", "linalg_solve", "os_chip", "os_chip_heap", "os_chip_math", "os_chip_text", "os_chip_trap", "os_linux", "os_linux_files", "os_linux_net", "os_linux_run", "os_wasm", "os_wasm_files", "os_wasm_threads", "os_windows", "os_windows_files", "os_windows_net", "os_windows_run", "prelude", "prelude_copies", "prelude_lists", "prelude_maps", "prelude_show", "prelude_sort", "prelude_system", "prelude_text", "prelude_threads", "prelude_trace", "tls13", "tls13_handshake", "tls13_records", "tls_linux", "tls_windows", "ws", "ws_receive", "ws_send"];
        // Intrinsics that take or give an address, and functions of the library that do.
        const NAMES: &[&str] = &["__ld", "__st", "__ldb", "__stb", "__copy", "__fill", "__addr", "__syscall", "__take_str", "__take_bytes", "__settid", "__call2", "__callf", "__buf", "__word", "__alloc", "__raw", "__rawfree", "__release", "__salloc", "__sfree", "__chunk", "__xchg", "__cas", "__xadd", "__move", "__memeq", "__mk", "__str_at"];
        let mut found = Vec::new();
        for e in std::fs::read_dir("std").unwrap() {
            let path = e.unwrap().path();
            let name = path.file_name().unwrap().to_string_lossy().to_string();
            let Some(name) = name.strip_suffix(".lych") else { continue };
            let src = std::fs::read_to_string(&path).unwrap();
            let raw = src.lines().map(|l| l.split("//").next().unwrap()).any(|l| {
                l.starts_with("extern ") || l.split(|c: char| !c.is_ascii_alphanumeric() && c != '_').any(|w| NAMES.contains(&w))
            });
            if raw {
                found.push(name.to_string());
            }
        }
        found.sort();
        assert_eq!(found, RAW, "the files of std that use raw memory changed");
    }

    fn std_files() -> Vec<&'static (&'static str, &'static str)> {
        [PRELUDE, OS_WINDOWS, OS_LINUX, STD, HIDDEN].into_iter().flatten().collect()
    }

    /// Programs check only the library functions they reach, so an error in another one would
    /// go unseen: this checks them all, for both systems.
    #[test]
    fn every_std_function_checks() {
        std::env::set_var("LYCHEE_CHECK", "all");
        let path = std::env::temp_dir().join(format!("lychee-std-{}.lych", std::process::id()));
        let imports: String = STD.iter().map(|s| format!("import \"{}\"\n", s.0)).collect();
        std::fs::write(&path, imports).unwrap();
        for os in [Os::Windows, Os::Linux] {
            if let Err(f) = front(&path.to_string_lossy(), Mode::Check, os) {
                panic!("{}", f.diags.iter().map(|d| d.text(&f.files)).collect::<Vec<_>>().join("\n"));
            }
        }
        std::fs::remove_file(&path).unwrap();
        std::env::remove_var("LYCHEE_CHECK");
    }

    /// Reading the library without its function bodies, and the bodies later, gives the tree of
    /// reading it whole.
    #[test]
    fn unread_bodies_are_the_same() {
        let mut unread = 0;
        for (name, src) in std_files() {
            let whole = parser::parse(lexer::lex(src.as_bytes(), 0, 1, 1).unwrap()).unwrap();
            let (tokens, bodies) = lexer::lex_outline(src, 0).unwrap();
            let outline = parser::parse(tokens).unwrap();
            assert_eq!(whole.funcs.len(), outline.funcs.len(), "{}", name);
            let mut bodies = bodies.into_iter().peekable();
            for (a, b) in whole.funcs.iter().zip(&outline.funcs) {
                let mut body = b.body.clone();
                if let Some(u) = bodies.next_if(|u| u.fn_line == b.pos.line) {
                    body = parser::parse_body(&src[u.range], u.pos).unwrap();
                    unread += 1;
                }
                assert_eq!(format!("{:?} {:?}", a.pos, a.body), format!("{:?} {:?}", b.pos, body), "{} in {}", a.name, name);
            }
            assert!(bodies.next().is_none());
        }
        assert!(unread > 1000);
    }

    /// The prelude, the system layer and the modules share one namespace of globals, and a
    /// second declaration silently becomes the same variable. In 0.11 and 0.12 the table of
    /// threads and the table of child process groups were one, so a Linux program that had
    /// used spawn sent SIGKILL to other processes when it ended.
    #[test]
    fn std_globals_have_one_owner() {
        // A program has the system layer of one target.
        for layer in ["os_windows", "os_linux", "os_wasm", "os_chip"] {
            let mut owner = std::collections::HashMap::new();
            for e in std::fs::read_dir("std").unwrap() {
                let path = e.unwrap().path();
                let name = path.file_name().unwrap().to_string_lossy().to_string();
                if (name.starts_with("os_") && !name.starts_with(layer)) || !name.ends_with(".lych") {
                    continue;
                }
                for line in std::fs::read_to_string(&path).unwrap().lines() {
                    if let Some(g) = line.strip_prefix("global ").and_then(|r| r.split_whitespace().next()) {
                        if let Some(first) = owner.insert(g.to_string(), name.clone()) {
                            panic!("global {} is declared in {} and in {}", g, first, name);
                        }
                    }
                }
            }
            assert!(owner.len() > 10);
        }
    }
}
