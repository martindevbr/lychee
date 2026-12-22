//! The names each user file sees. A file sees its own names, the public names of the files it
//! imports (and of the files those import, without `as`), and through `a.name` the public
//! names of a file imported with `import "path" as a`. Names starting with `_` stay in their
//! file. The standard library shares one namespace, visible everywhere.
//!
//! A name defined in more than one user file gets an internal name per file, `name@k` with
//! k the file index, except in the main file, which keeps its names. The checker turns
//! the names as written into internal names with the scope of the file they are written in.

use crate::ast::*;
use std::collections::{BTreeSet, HashMap, HashSet};
use std::sync::Arc;

/// True for a name that is visible only in its own file.
pub fn is_private(name: &str) -> bool {
    name.starts_with('_')
}

/// A name for display: without the `@k` of an internal name.
pub fn shown(s: &str) -> String {
    let b = s.as_bytes();
    let mut out = String::with_capacity(s.len());
    let mut i = 0;
    while i < b.len() {
        if b[i] == b'@' && i + 1 < b.len() && b[i + 1].is_ascii_digit() {
            i += 1;
            while i < b.len() && b[i].is_ascii_digit() {
                i += 1;
            }
            continue;
        }
        let ch = s[i..].chars().next().unwrap();
        out.push(ch);
        i += ch.len_utf8();
    }
    out
}

/// The name as written of an internal name: no `@k`, no `'`.
pub fn written(name: &str) -> &str {
    name.split('@').next().unwrap_or(name).trim_end_matches('\'')
}

/// A short alias suggested for an import path: its last part, as a name.
pub fn alias_for(path: &str) -> String {
    let last = path.trim_end_matches('/').rsplit('/').next().unwrap_or(path);
    let last = last.trim_end_matches(".lych");
    let mut s: String = last.chars().map(|c| if c.is_ascii_alphanumeric() || c == '_' { c.to_ascii_lowercase() } else { '_' }).collect();
    if s.is_empty() || s.as_bytes()[0].is_ascii_digit() {
        s.insert(0, 'm');
    }
    s
}

/// Gives clashing definitions their internal names and fills `prog.scopes`, `prog.exports`
/// and `prog.homes`. `links` holds the imports of each file: file index, path as written,
/// alias. `main` is the index of the main file.
pub fn build(prog: &mut Program, links: &[Vec<(u16, String, Option<String>)>], main: u16) {
    let nfiles = prog.files.len();
    let user = |f: u16, prog: &Program| !prog.trusted.get(f as usize).copied().unwrap_or(true);
    // Files defining each name, to find the names defined in more than one file.
    let mut files_of: HashMap<String, BTreeSet<u16>> = HashMap::new();
    let mut note = |n: &str, f: u16| {
        files_of.entry(written(n).to_string()).or_default().insert(f);
    };
    for f in &prog.funcs {
        if !f.is_test && user(f.pos.file, prog) {
            note(&f.name, f.pos.file);
        }
    }
    for s in &prog.structs {
        if user(s.pos.file, prog) {
            note(&s.name, s.pos.file);
        }
    }
    for e in &prog.enums {
        if user(e.pos.file, prog) {
            note(&e.name, e.pos.file);
            for v in &e.variants {
                note(&v.0, e.pos.file);
            }
        }
    }
    for (n, e) in &prog.consts {
        if user(e.pos.file, prog) {
            note(n, e.pos.file);
        }
    }
    let rename = |n: &mut String, f: u16| {
        if f != main && files_of.get(written(n)).map_or(false, |s| s.len() > 1) {
            n.push_str(&format!("@{}", f));
        }
    };
    let mut own: Vec<Vec<(String, String)>> = vec![Vec::new(); nfiles];
    let mut homes: HashMap<String, Vec<(u16, String)>> = HashMap::new();
    let mut add = |n: &str, f: u16, own: &mut Vec<Vec<(String, String)>>| {
        let w = written(n).to_string();
        own[f as usize].push((w.clone(), n.to_string()));
        homes.entry(w).or_default().push((f, n.to_string()));
    };
    for i in 0..prog.funcs.len() {
        let f = prog.funcs[i].pos.file;
        if prog.funcs[i].is_test || !user(f, prog) {
            continue;
        }
        rename(&mut prog.funcs[i].name, f);
        add(&prog.funcs[i].name.clone(), f, &mut own);
    }
    for i in 0..prog.structs.len() {
        let f = prog.structs[i].pos.file;
        if user(f, prog) {
            rename(&mut prog.structs[i].name, f);
            add(&prog.structs[i].name.clone(), f, &mut own);
        }
    }
    for i in 0..prog.enums.len() {
        let f = prog.enums[i].pos.file;
        if user(f, prog) {
            rename(&mut prog.enums[i].name, f);
            add(&prog.enums[i].name.clone(), f, &mut own);
            for k in 0..prog.enums[i].variants.len() {
                rename(&mut prog.enums[i].variants[k].0, f);
                add(&prog.enums[i].variants[k].0.clone(), f, &mut own);
            }
        }
    }
    for i in 0..prog.consts.len() {
        let f = prog.consts[i].1.pos.file;
        if user(f, prog) {
            rename(&mut prog.consts[i].0, f);
            add(&prog.consts[i].0.clone(), f, &mut own);
        }
    }
    // Files that import each other see the same names, unless two files define one name.
    let clash = files_of.iter().any(|(w, fs)| fs.len() > 1 && !is_private(w));
    let (exports, names) = if clash { by_growth(nfiles, links, &own, prog) } else { by_reach(nfiles, links, &own, prog) };
    let mut scopes: Vec<Option<FileScope>> = vec![None; nfiles];
    for (f, names) in names.into_iter().enumerate() {
        if !user(f as u16, prog) {
            continue;
        }
        let mut sc = FileScope { names, ..FileScope::default() };
        for (g, path, alias) in links.get(f).map(|v| v.as_slice()).unwrap_or(&[]) {
            sc.links.push((*g, path.clone(), alias.clone()));
            if let Some(a) = alias {
                sc.aliases.insert(a.clone(), *g);
            }
        }
        scopes[f] = Some(sc);
    }
    prog.scopes = scopes;
    prog.exports = exports;
    prog.homes = homes;
}

type Names = Vec<Arc<HashMap<String, Vec<String>>>>;

/// The files whose names file `f` takes over: imported without an alias.
fn passed_on<'a>(links: &'a [Vec<(u16, String, Option<String>)>], prog: &'a Program, f: usize) -> impl Iterator<Item = usize> + 'a {
    let user = |g: u16| !prog.trusted.get(g as usize).copied().unwrap_or(true);
    links.get(f).map(|v| v.as_slice()).unwrap_or(&[]).iter().filter(move |l| l.2.is_none() && l.0 as usize != f && user(l.0)).map(|l| l.0 as usize)
}

/// What each file exports and what it sees, when no two files define the same public name:
/// the names of every file it reaches. Files that reach the same ones share the table, so
/// a program of many files that import each other costs one table.
fn by_reach(nfiles: usize, links: &[Vec<(u16, String, Option<String>)>], own: &[Vec<(String, String)>], prog: &Program) -> (Names, Names) {
    let mut shared: HashMap<Vec<usize>, Arc<HashMap<String, Vec<String>>>> = HashMap::new();
    let (mut exports, mut names) = (Vec::new(), Vec::new());
    for f in 0..nfiles {
        let mut seen = vec![false; nfiles];
        let mut work = vec![f];
        while let Some(g) = work.pop() {
            if !std::mem::replace(&mut seen[g], true) {
                work.extend(passed_on(links, prog, g));
            }
        }
        let reach: Vec<usize> = (0..nfiles).filter(|&g| seen[g]).collect();
        let table = shared
            .entry(reach)
            .or_insert_with_key(|reach| {
                let public = reach.iter().flat_map(|&g| &own[g]).filter(|(w, _)| !is_private(w));
                Arc::new(public.map(|(w, n)| (w.clone(), vec![n.clone()])).collect())
            })
            .clone();
        let mut private = own[f].iter().filter(|(w, _)| is_private(w)).peekable();
        names.push(if private.peek().is_none() {
            table.clone()
        } else {
            let mut all = (*table).clone();
            all.extend(private.map(|(w, n)| (w.clone(), vec![n.clone()])));
            Arc::new(all)
        });
        exports.push(table);
    }
    (exports, names)
}

/// The same when a name has more than one definition: exports grow until they stop changing,
/// which also settles import cycles.
fn by_growth(nfiles: usize, links: &[Vec<(u16, String, Option<String>)>], own: &[Vec<(String, String)>], prog: &Program) -> (Names, Names) {
    let mut exports: Vec<HashMap<String, Vec<String>>> = vec![HashMap::new(); nfiles];
    for f in 0..nfiles {
        for (w, n) in &own[f] {
            if !is_private(w) {
                put(&mut exports[f], w, n);
            }
        }
    }
    // A file's own name hides an imported one.
    let mine: Vec<HashSet<&str>> = own.iter().map(|o| o.iter().map(|(w, _)| w.as_str()).collect()).collect();
    loop {
        let mut changed = false;
        for f in 0..nfiles {
            for g in passed_on(links, prog, f) {
                let from: Vec<(String, String)> = exports[g].iter().filter(|(w, _)| !mine[f].contains(w.as_str())).flat_map(|(w, ns)| ns.iter().map(move |n| (w.clone(), n.clone()))).collect();
                for (w, n) in from {
                    changed |= put(&mut exports[f], &w, &n);
                }
            }
        }
        if !changed {
            break;
        }
    }
    let mut names = Vec::new();
    for f in 0..nfiles {
        let mut all: HashMap<String, Vec<String>> = own[f].iter().map(|(w, n)| (w.clone(), vec![n.clone()])).collect();
        for g in passed_on(links, prog, f) {
            for (w, ns) in exports[g].iter().filter(|(w, _)| !mine[f].contains(w.as_str())) {
                for n in ns {
                    put(&mut all, w, n);
                }
            }
        }
        names.push(Arc::new(all));
    }
    (exports.into_iter().map(Arc::new).collect(), names)
}

fn put(m: &mut HashMap<String, Vec<String>>, w: &str, n: &str) -> bool {
    let e = m.entry(w.to_string()).or_default();
    if e.iter().any(|x| x == n) {
        return false;
    }
    e.push(n.to_string());
    true
}
