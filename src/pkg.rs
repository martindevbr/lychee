//! Packages: libraries kept in git repositories.
//!
//! `lychee.mod` names the project and the packages it needs; `lychee.lock` pins each
//! package, the ones they need included, to a commit and the SHA-256 of its files.
//! Packages are downloaded into a cache in the user's directory by `lychee add` and
//! `lychee get`, the only commands that use the network. A build reads the cache and checks
//! the hash of every package it imports, so it needs no network and gives the same program
//! on any machine. No code of a package runs when it is downloaded.
//!
//! `import "github.com/user/repo"` loads `lib.lych` at the root of the repository and
//! `import "github.com/user/repo/x/y"` loads `x/y.lych`.

use std::path::{Path, PathBuf};
use std::process::Command;

pub const MANIFEST: &str = "lychee.mod";
pub const LOCK: &str = "lychee.lock";

#[derive(Clone, Debug, PartialEq)]
pub struct Require {
    pub path: String,
    pub version: String,
    /// Where to download it from when it is not `https://<path>.git`: a git URL or a directory.
    pub from: Option<String>,
}

#[derive(Clone, Debug, Default, PartialEq)]
pub struct Manifest {
    pub name: String,
    pub version: String,
    /// The oldest compiler that builds the project.
    pub lychee: String,
    pub requires: Vec<Require>,
}

#[derive(Clone, Debug, PartialEq)]
pub struct Locked {
    pub path: String,
    pub version: String,
    pub commit: String,
    pub hash: String,
    /// The URL of a package that another package needs, when it is not `https://<path>.git`.
    pub source: Option<String>,
}

/// A project: the directory with `lychee.mod`, its manifest and its lock.
pub struct Project {
    pub root: PathBuf,
    pub manifest: Manifest,
    pub lock: Vec<Locked>,
}

pub fn parse_manifest(text: &str) -> Result<Manifest, String> {
    let mut m = Manifest::default();
    for (n, line) in text.lines().enumerate() {
        let line = line.trim();
        if line.is_empty() || line.starts_with("//") {
            continue;
        }
        let w: Vec<&str> = line.split_whitespace().collect();
        match (w[0], w.len()) {
            ("name", 2) => m.name = w[1].to_string(),
            ("version", 2) => m.version = w[1].to_string(),
            ("lychee", 2) => m.lychee = w[1].to_string(),
            ("require", 3) => m.requires.push(Require { path: w[1].to_string(), version: w[2].to_string(), from: None }),
            ("require", 5) if w[3] == "from" => m.requires.push(Require { path: w[1].to_string(), version: w[2].to_string(), from: Some(w[4].to_string()) }),
            _ => return Err(format!("line {}: expected `name x`, `version x`, `lychee x` or `require path version [from source]`", n + 1)),
        }
    }
    Ok(m)
}

pub fn write_manifest(m: &Manifest) -> String {
    let mut s = format!("name {}\nversion {}\nlychee {}\n", m.name, m.version, m.lychee);
    for r in &m.requires {
        s.push_str(&format!("require {} {}", r.path, r.version));
        if let Some(f) = &r.from {
            s.push_str(&format!(" from {}", f));
        }
        s.push('\n');
    }
    s
}

pub fn parse_lock(text: &str) -> Result<Vec<Locked>, String> {
    let mut out = Vec::new();
    for (n, line) in text.lines().enumerate() {
        let line = line.trim();
        if line.is_empty() || line.starts_with("//") {
            continue;
        }
        let w: Vec<&str> = line.split_whitespace().collect();
        if w.len() != 4 && !(w.len() == 6 && w[4] == "from") {
            return Err(format!("line {}: expected `path version commit hash [from url]`", n + 1));
        }
        out.push(Locked { path: w[0].into(), version: w[1].into(), commit: w[2].into(), hash: w[3].into(), source: w.get(5).map(|s| s.to_string()) });
    }
    Ok(out)
}

pub fn write_lock(lock: &[Locked]) -> String {
    let mut v = lock.to_vec();
    v.sort_by(|a, b| a.path.cmp(&b.path));
    let mut s = String::from("// Written by `lychee add` and `lychee get`: the exact commit and the SHA-256 of every package.\n");
    for l in v {
        s.push_str(&format!("{} {} {} {}", l.path, l.version, l.commit, l.hash));
        if let Some(u) = &l.source {
            s.push_str(&format!(" from {}", u));
        }
        s.push('\n');
    }
    s
}

/// The directory that holds downloaded packages: $LYCHEE_PKG, else %LOCALAPPDATA%\lychee\pkg
/// on Windows and ~/.lychee/pkg elsewhere.
pub fn cache_dir() -> PathBuf {
    if let Ok(p) = std::env::var("LYCHEE_PKG") {
        if !p.is_empty() {
            return PathBuf::from(p);
        }
    }
    if cfg!(windows) {
        if let Ok(p) = std::env::var("LOCALAPPDATA") {
            return Path::new(&p).join("lychee").join("pkg");
        }
    }
    let home = std::env::var("HOME").or_else(|_| std::env::var("USERPROFILE")).unwrap_or_else(|_| ".".into());
    Path::new(&home).join(".lychee").join("pkg")
}

/// Where a package at a commit lives in the cache.
pub fn pkg_dir(cache: &Path, path: &str, commit: &str) -> PathBuf {
    let mut d = cache.to_path_buf();
    let parts: Vec<&str> = path.split('/').collect();
    for (k, p) in parts.iter().enumerate() {
        if k + 1 == parts.len() {
            d.push(format!("{}@{}", p, commit));
        } else {
            d.push(p);
        }
    }
    d
}

/// True for an import of a package: its first part is a host name, as in `github.com/user/repo`.
pub fn is_package(import: &str) -> bool {
    let mut parts = import.split('/');
    let first = parts.next().unwrap_or("");
    first.contains('.') && !first.starts_with('.') && !first.ends_with(".lych") && parts.next().map_or(false, |p| !p.is_empty())
}

/// The module part of a package import, as `lychee add` would name it.
fn guess_module(import: &str) -> String {
    let parts: Vec<&str> = import.split('/').collect();
    parts[..parts.len().min(3)].join("/")
}

/// A full path without the `\\?\` that Windows puts in front of a canonical one, which git
/// and other tools do not read.
fn full_path(p: &Path) -> Option<PathBuf> {
    let c = p.canonicalize().ok()?;
    let s = c.to_string_lossy();
    Some(match s.strip_prefix(r"\\?\") {
        Some(rest) if !rest.starts_with("UNC") => PathBuf::from(rest),
        _ => c.clone(),
    })
}

/// The nearest directory at or above `dir` that holds lychee.mod.
pub fn find_root(dir: &Path) -> Option<PathBuf> {
    let start = if dir.as_os_str().is_empty() { Path::new(".") } else { dir };
    let mut d = full_path(start)?;
    loop {
        if d.join(MANIFEST).is_file() {
            return Some(d);
        }
        if !d.pop() {
            return None;
        }
    }
}

/// Reads the project whose root is `root`.
pub fn load_project(root: &Path) -> Result<Project, String> {
    let text = std::fs::read_to_string(root.join(MANIFEST)).map_err(|e| format!("cannot read {}: {}", MANIFEST, e))?;
    let manifest = parse_manifest(&text).map_err(|e| format!("{}: {}", MANIFEST, e))?;
    let lock = match std::fs::read_to_string(root.join(LOCK)) {
        Ok(t) => parse_lock(&t).map_err(|e| format!("{}: {}", LOCK, e))?,
        Err(_) => Vec::new(),
    };
    Ok(Project { root: root.to_path_buf(), manifest, lock })
}

/// The file a package import names, after checking that the cached package matches the lock.
/// `verified` lists the packages checked already in this build. Errors are a message and a fix.
pub fn resolve(project: Option<&Project>, cache: &Path, import: &str, verified: &mut Vec<String>) -> Result<PathBuf, (String, String)> {
    let module = guess_module(import);
    let Some(p) = project else {
        return Err((format!("package '{}' needs a {} in the project's directory", import, MANIFEST), format!("run `lychee add {}@<version>` there", module)));
    };
    // The packages of the project and the ones they need, which only the lock lists.
    let within = |path: &str| import == path || import.starts_with(&format!("{}/", path));
    let req = p.manifest.requires.iter().filter(|r| within(&r.path)).max_by_key(|r| r.path.len());
    let locked = p.lock.iter().filter(|l| within(&l.path)).max_by_key(|l| l.path.len());
    let l = match (req, locked) {
        (None, None) => return Err((format!("package '{}' is not in {}", import, MANIFEST), format!("run `lychee add {}@<version>`", module))),
        (Some(r), l) if l.map_or(true, |l| l.path.len() < r.path.len()) => match p.lock.iter().find(|l| l.path == r.path) {
            Some(l) => l,
            None => return Err((format!("package '{}' is not in {}", r.path, LOCK), "run `lychee get`".into())),
        },
        (_, Some(l)) => l,
        (Some(_), None) => unreachable!(),
    };
    if let Some(r) = p.manifest.requires.iter().find(|r| r.path == l.path) {
        if l.version != r.version {
            return Err((format!("{} has {} {} but {} asks for {}", LOCK, r.path, l.version, MANIFEST, r.version), "run `lychee get`".into()));
        }
    }
    let r = l;
    let dir = pkg_dir(cache, &l.path, &l.commit);
    if !dir.is_dir() {
        return Err((format!("package '{}' {} is not downloaded", l.path, l.version), "run `lychee get`".into()));
    }
    if !verified.contains(&l.path) {
        if hash_dir(&dir).ok().as_deref() != Some(l.hash.as_str()) {
            return Err((format!("package '{}' {} in the cache does not match {}", l.path, l.version, LOCK), "run `lychee get` to download it again".into()));
        }
        verified.push(l.path.clone());
    }
    let rest = import[r.path.len()..].trim_start_matches('/');
    let mut name = if rest.is_empty() { "lib.lych".to_string() } else { rest.to_string() };
    if Path::new(&name).extension().is_none() {
        name.push_str(".lych");
    }
    let file = dir.join(&name);
    if !file.is_file() {
        return Err((format!("package '{}' {} has no file '{}'", l.path, l.version, name), "the path after the package names a file in its repository".into()));
    }
    Ok(file)
}

// ---- SHA-256 of a directory ----

/// The files under `dir` with their paths relative to it, `.git` left out, sorted by path.
fn files_under(dir: &Path) -> std::io::Result<Vec<(String, PathBuf)>> {
    let mut out = Vec::new();
    let mut work = vec![(String::new(), dir.to_path_buf())];
    while let Some((rel, d)) = work.pop() {
        for e in std::fs::read_dir(&d)? {
            let e = e?;
            let name = e.file_name().to_string_lossy().to_string();
            if name == ".git" {
                continue;
            }
            let r = if rel.is_empty() { name.clone() } else { format!("{}/{}", rel, name) };
            if e.file_type()?.is_dir() {
                work.push((r, e.path()));
            } else {
                out.push((r, e.path()));
            }
        }
    }
    out.sort();
    Ok(out)
}

/// `sha256-<hex>` of the files under `dir`: for each file in path order, its path, a line
/// break, its length in bytes, a line break and its bytes.
pub fn hash_dir(dir: &Path) -> std::io::Result<String> {
    let mut data = Vec::new();
    for (rel, p) in files_under(dir)? {
        let bytes = std::fs::read(&p)?;
        data.extend_from_slice(format!("{}\n{}\n", rel, bytes.len()).as_bytes());
        data.extend_from_slice(&bytes);
    }
    Ok(format!("sha256-{}", hex(&sha256(&data))))
}

fn hex(b: &[u8]) -> String {
    b.iter().map(|x| format!("{:02x}", x)).collect()
}

pub fn sha256(data: &[u8]) -> [u8; 32] {
    const K: [u32; 64] = [
        0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5, 0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f,
        0x4a7484aa, 0x5cb0a9dc, 0x76f988da, 0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85, 0xa2bfe8a1, 0xa81a664b,
        0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070, 0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3, 0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7,
        0xc67178f2,
    ];
    let mut h: [u32; 8] = [0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19];
    let mut msg = data.to_vec();
    let bits = (data.len() as u64).wrapping_mul(8);
    msg.push(0x80);
    while msg.len() % 64 != 56 {
        msg.push(0);
    }
    msg.extend_from_slice(&bits.to_be_bytes());
    for block in msg.chunks(64) {
        let mut w = [0u32; 64];
        for i in 0..16 {
            w[i] = u32::from_be_bytes([block[4 * i], block[4 * i + 1], block[4 * i + 2], block[4 * i + 3]]);
        }
        for i in 16..64 {
            let s0 = w[i - 15].rotate_right(7) ^ w[i - 15].rotate_right(18) ^ (w[i - 15] >> 3);
            let s1 = w[i - 2].rotate_right(17) ^ w[i - 2].rotate_right(19) ^ (w[i - 2] >> 10);
            w[i] = w[i - 16].wrapping_add(s0).wrapping_add(w[i - 7]).wrapping_add(s1);
        }
        let mut v = h;
        for i in 0..64 {
            let s1 = v[4].rotate_right(6) ^ v[4].rotate_right(11) ^ v[4].rotate_right(25);
            let ch = (v[4] & v[5]) ^ (!v[4] & v[6]);
            let t1 = v[7].wrapping_add(s1).wrapping_add(ch).wrapping_add(K[i]).wrapping_add(w[i]);
            let s0 = v[0].rotate_right(2) ^ v[0].rotate_right(13) ^ v[0].rotate_right(22);
            let maj = (v[0] & v[1]) ^ (v[0] & v[2]) ^ (v[1] & v[2]);
            let t2 = s0.wrapping_add(maj);
            v = [t1.wrapping_add(t2), v[0], v[1], v[2], v[3].wrapping_add(t1), v[4], v[5], v[6]];
        }
        for i in 0..8 {
            h[i] = h[i].wrapping_add(v[i]);
        }
    }
    let mut out = [0u8; 32];
    for i in 0..8 {
        out[4 * i..4 * i + 4].copy_from_slice(&h[i].to_be_bytes());
    }
    out
}

// ---- downloading ----

/// A package path: parts of letters, digits, `.`, `_` and `-`, the first a host name.
fn valid_path(p: &str) -> bool {
    is_package(p) && p.split('/').all(|s| !s.is_empty() && s != "." && s != ".." && !s.starts_with('-') && s.bytes().all(|b| b.is_ascii_alphanumeric() || b"._-".contains(&b)))
}

fn valid_version(v: &str) -> bool {
    !v.is_empty() && !v.starts_with('-') && v.bytes().all(|b| b.is_ascii_alphanumeric() || b"._+-/".contains(&b))
}

/// Compares versions like v1.10.2 by their numbers.
fn version_cmp(a: &str, b: &str) -> std::cmp::Ordering {
    let nums = |s: &str| -> Vec<u64> { s.trim_start_matches('v').split(|c: char| !c.is_ascii_digit()).filter(|x| !x.is_empty()).map(|x| x.parse().unwrap_or(0)).collect() };
    nums(a).cmp(&nums(b)).then_with(|| a.cmp(b))
}

fn run(cmd: &mut Command) -> Result<String, String> {
    let out = cmd.output().map_err(|e| format!("cannot run {:?}: {}", cmd.get_program(), e))?;
    if !out.status.success() {
        let err = String::from_utf8_lossy(&out.stderr).trim().to_string();
        return Err(if err.is_empty() { format!("{:?} failed", cmd.get_program()) } else { err });
    }
    Ok(String::from_utf8_lossy(&out.stdout).trim().to_string())
}

fn have(tool: &str) -> bool {
    Command::new(tool).arg("--version").output().map_or(false, |o| o.status.success())
}

fn git() -> Command {
    let mut c = Command::new("git");
    // Files exactly as committed, whatever the user's settings.
    c.args(["-c", "core.autocrlf=false", "-c", "core.eol=lf"]);
    c
}

/// Downloads `path` at `version` (a tag, a branch or a commit) into the cache, or checks the
/// copy already there. With `commit`, the download must be that commit. Gives the commit and
/// the hash.
fn fetch(path: &str, version: &str, from: Option<&str>, commit: Option<&str>, cache: &Path) -> Result<(String, String), String> {
    if let Some(c) = commit {
        let dir = pkg_dir(cache, path, c);
        if dir.is_dir() {
            return Ok((c.to_string(), hash_dir(&dir).map_err(|e| e.to_string())?));
        }
    }
    std::fs::create_dir_all(cache).map_err(|e| format!("cannot create {}: {}", cache.display(), e))?;
    let tmp = cache.join(format!(".tmp-{}-{}", std::process::id(), path.replace('/', "_")));
    let _ = std::fs::remove_dir_all(&tmp);
    let src = tmp.join("src");
    let r = download(path, version, from, commit, &src);
    let r = r.and_then(|got| {
        if commit.map_or(false, |c| c != got) {
            return Err(format!("{} {} is commit {}, but {} has {}", path, version, got, LOCK, commit.unwrap()));
        }
        let dir = pkg_dir(cache, path, &got);
        if !dir.is_dir() {
            let staged = tmp.join("pkg");
            copy_tree(&src, &staged).map_err(|e| format!("cannot copy the package: {}", e))?;
            std::fs::create_dir_all(dir.parent().unwrap()).map_err(|e| e.to_string())?;
            std::fs::rename(&staged, &dir).map_err(|e| format!("cannot write {}: {}", dir.display(), e))?;
        }
        Ok((got, hash_dir(&dir).map_err(|e| e.to_string())?))
    });
    let _ = std::fs::remove_dir_all(&tmp);
    r
}

/// Gets the files of a package into `dst` with git, or for github.com without git as an
/// archive over HTTPS with curl or PowerShell. Gives the commit.
fn download(path: &str, version: &str, from: Option<&str>, commit: Option<&str>, dst: &Path) -> Result<String, String> {
    let url = from.map(|s| s.to_string()).unwrap_or_else(|| format!("https://{}.git", path));
    if have("git") {
        let shallow = commit.is_none() && run(git().args(["clone", "--quiet", "--depth", "1", "--branch", version, "--"]).arg(&url).arg(dst)).is_ok();
        if !shallow {
            let _ = std::fs::remove_dir_all(dst);
            run(git().args(["clone", "--quiet", "--no-checkout", "--"]).arg(&url).arg(dst)).map_err(|e| format!("cannot download {}: {}", url, e))?;
            run(git().arg("-C").arg(dst).args(["checkout", "--quiet", commit.unwrap_or(version), "--"])).map_err(|e| format!("{} has no version {}: {}", url, commit.unwrap_or(version), e))?;
        }
        return run(git().arg("-C").arg(dst).args(["rev-parse", "HEAD"]));
    }
    let parts: Vec<&str> = path.split('/').collect();
    if from.is_some() || parts.len() < 3 || parts[0] != "github.com" {
        return Err("git is not installed; without it only github.com packages can be downloaded".into());
    }
    let (user, repo) = (parts[1], parts[2]);
    let sha = match commit {
        Some(c) => c.to_string(),
        None => http_text(&format!("https://api.github.com/repos/{}/{}/commits/{}", user, repo, version), "application/vnd.github.sha")?,
    };
    if sha.len() != 40 || !sha.bytes().all(|b| b.is_ascii_hexdigit()) {
        return Err(format!("github.com did not give the commit of {} {}", path, version));
    }
    std::fs::create_dir_all(dst).map_err(|e| e.to_string())?;
    let archive = dst.with_extension("tar.gz");
    http_file(&format!("https://codeload.github.com/{}/{}/tar.gz/{}", user, repo, sha), &archive)?;
    run(Command::new("tar").args(["-xzf"]).arg(&archive).arg("-C").arg(dst).arg("--strip-components=1"))?;
    let _ = std::fs::remove_file(&archive);
    Ok(sha)
}

fn http_text(url: &str, accept: &str) -> Result<String, String> {
    if have("curl") {
        return run(Command::new("curl").args(["-fsSL", "-H", &format!("Accept: {}", accept), url]));
    }
    let script = format!("(Invoke-WebRequest -UseBasicParsing -Headers @{{Accept='{}'}} -Uri '{}').Content", accept, url);
    run(Command::new("powershell").args(["-NoProfile", "-NonInteractive", "-Command", &script]))
}

fn http_file(url: &str, out: &Path) -> Result<(), String> {
    if have("curl") {
        return run(Command::new("curl").args(["-fsSL", "-o"]).arg(out).arg(url)).map(|_| ());
    }
    let script = format!("Invoke-WebRequest -UseBasicParsing -Uri '{}' -OutFile '{}'", url, out.display());
    run(Command::new("powershell").args(["-NoProfile", "-NonInteractive", "-Command", &script])).map(|_| ())
}

fn copy_tree(from: &Path, to: &Path) -> std::io::Result<()> {
    std::fs::create_dir_all(to)?;
    for (rel, p) in files_under(from)? {
        let dst = to.join(&rel);
        if let Some(d) = dst.parent() {
            std::fs::create_dir_all(d)?;
        }
        std::fs::copy(&p, &dst)?;
    }
    Ok(())
}

// ---- commands ----

/// Adds packages to the lock, the ones they need included. A package already locked at a
/// version at least as new is kept.
fn lock_tree(want: Vec<Require>, lock: &mut Vec<Locked>, cache: &Path, compiler: &str, log: &mut Vec<String>) -> Result<(), String> {
    // The packages asked for first; the ones they need carry their source into the lock.
    let mut work: Vec<(Require, bool)> = want.into_iter().map(|r| (r, true)).collect();
    while let Some((r, direct)) = work.pop() {
        if !valid_path(&r.path) || !valid_version(&r.version) {
            return Err(format!("'{}@{}' is not a package path and version, like github.com/user/repo@v1.2.0", r.path, r.version));
        }
        let pinned = lock.iter().position(|l| l.path == r.path);
        if let Some(i) = pinned {
            if version_cmp(&lock[i].version, &r.version) != std::cmp::Ordering::Less {
                continue;
            }
        }
        let (commit, hash) = fetch(&r.path, &r.version, r.from.as_deref(), None, cache)?;
        log.push(format!("{} {} {}", r.path, r.version, &commit[..commit.len().min(12)]));
        let source = if direct { None } else { r.from.clone() };
        let entry = Locked { path: r.path.clone(), version: r.version.clone(), commit: commit.clone(), hash, source };
        match pinned {
            Some(i) => lock[i] = entry,
            None => lock.push(entry),
        }
        // The packages it needs, by their own lychee.mod. Only a URL source travels: a
        // directory is the author's own.
        let dir = pkg_dir(cache, &r.path, &commit);
        if let Ok(text) = std::fs::read_to_string(dir.join(MANIFEST)) {
            let m = parse_manifest(&text).map_err(|e| format!("{} of {}: {}", MANIFEST, r.path, e))?;
            if !m.lychee.is_empty() && version_cmp(&m.lychee, compiler) == std::cmp::Ordering::Greater {
                return Err(format!("{} {} needs lychee {} or newer; this is {}", r.path, r.version, m.lychee, compiler));
            }
            for mut d in m.requires {
                if d.from.as_deref().map_or(false, |f| !f.contains("://")) {
                    d.from = None;
                }
                work.push((d, false));
            }
        }
    }
    Ok(())
}

fn read_or_new(root: &Path) -> Result<Project, String> {
    if root.join(MANIFEST).is_file() {
        return load_project(root);
    }
    let name = root.file_name().map(|n| n.to_string_lossy().to_string()).unwrap_or_else(|| "app".into());
    let manifest = Manifest { name, version: "0.1.0".into(), lychee: crate::VERSION.rsplitn(2, '.').last().unwrap_or("0.10").to_string(), requires: Vec::new() };
    Ok(Project { root: root.to_path_buf(), manifest, lock: Vec::new() })
}

fn save(p: &Project) -> Result<(), String> {
    std::fs::write(p.root.join(MANIFEST), write_manifest(&p.manifest)).map_err(|e| format!("cannot write {}: {}", MANIFEST, e))?;
    std::fs::write(p.root.join(LOCK), write_lock(&p.lock)).map_err(|e| format!("cannot write {}: {}", LOCK, e))
}

/// `lychee add ...` and `lychee get` in the current directory; the exit code.
pub fn command(args: &[String]) -> i32 {
    let root = full_path(Path::new(".")).unwrap_or_else(|| PathBuf::from("."));
    let cache = cache_dir();
    let r = match args.first().map(|s| s.as_str()) {
        Some("add") => {
            let mut spec = None;
            let mut from = None;
            let mut k = 1;
            while k < args.len() {
                if args[k] == "--from" && k + 1 < args.len() {
                    from = Some(args[k + 1].clone());
                    k += 2;
                } else if let Some(f) = args[k].strip_prefix("--from=") {
                    from = Some(f.to_string());
                    k += 1;
                } else {
                    spec = Some(args[k].clone());
                    k += 1;
                }
            }
            match spec {
                Some(s) => add(&root, &s, from.as_deref(), &cache),
                None => Err("write the package: `lychee add github.com/user/repo@v1.0.0`".into()),
            }
        }
        _ => {
            if !root.join(MANIFEST).is_file() {
                Err(format!("no {} here; add a package first: `lychee add github.com/user/repo@v1.0.0`", MANIFEST))
            } else {
                get(&root, &cache)
            }
        }
    };
    match r {
        Ok(log) => {
            for l in &log {
                println!("downloaded {}", l);
            }
            println!("ok");
            0
        }
        Err(e) => {
            eprintln!("lychee: {}", e);
            1
        }
    }
}

/// `lychee add path@version [--from source]` in the project at `root`.
pub fn add(root: &Path, spec: &str, from: Option<&str>, cache: &Path) -> Result<Vec<String>, String> {
    let Some((path, version)) = spec.rsplit_once('@') else {
        return Err(format!("write the version: `lychee add {}@v1.0.0`", spec));
    };
    let mut p = read_or_new(root)?;
    let from = from.map(|f| {
        // A directory is kept relative to the project, as written.
        f.to_string()
    });
    let req = Require { path: path.to_string(), version: version.to_string(), from: from.clone() };
    let abs_from = from.as_ref().map(|f| if f.contains("://") || Path::new(f).is_absolute() { f.clone() } else { root.join(f).to_string_lossy().to_string() });
    let mut log = Vec::new();
    // The version asked for replaces the locked one, newer or older.
    p.lock.retain(|l| l.path != path);
    lock_tree(vec![Require { from: abs_from, ..req.clone() }], &mut p.lock, cache, crate::VERSION, &mut log)?;
    match p.manifest.requires.iter_mut().find(|r| r.path == path) {
        Some(r) => *r = req,
        None => p.manifest.requires.push(req),
    }
    save(&p)?;
    Ok(log)
}

/// `lychee get`: downloads what lychee.lock pins and checks it; locks what lychee.mod asks
/// for and the lock does not have yet.
pub fn get(root: &Path, cache: &Path) -> Result<Vec<String>, String> {
    let mut p = load_project(root)?;
    let mut log = Vec::new();
    for l in p.lock.clone() {
        let dir = pkg_dir(cache, &l.path, &l.commit);
        if dir.is_dir() && hash_dir(&dir).ok().as_deref() == Some(l.hash.as_str()) {
            continue;
        }
        let _ = std::fs::remove_dir_all(&dir);
        let from = match p.manifest.requires.iter().find(|r| r.path == l.path) {
            Some(r) => r.from.clone().map(|f| if f.contains("://") || Path::new(&f).is_absolute() { f } else { root.join(f).to_string_lossy().to_string() }),
            None => l.source.clone(),
        };
        let (_, hash) = fetch(&l.path, &l.version, from.as_deref(), Some(&l.commit), cache)?;
        if hash != l.hash {
            let _ = std::fs::remove_dir_all(&dir);
            return Err(format!("{} {} at commit {} does not match the hash in {}; its history was rewritten or the lock was edited", l.path, l.version, l.commit, LOCK));
        }
        log.push(format!("{} {} {}", l.path, l.version, &l.commit[..l.commit.len().min(12)]));
    }
    let missing: Vec<Require> = p
        .manifest
        .requires
        .iter()
        .filter(|r| !p.lock.iter().any(|l| l.path == r.path && l.version == r.version))
        .map(|r| Require { from: r.from.clone().map(|f| if f.contains("://") || Path::new(&f).is_absolute() { f } else { root.join(f).to_string_lossy().to_string() }), ..r.clone() })
        .collect();
    if !missing.is_empty() {
        for r in &missing {
            p.lock.retain(|l| l.path != r.path);
        }
        lock_tree(missing, &mut p.lock, cache, crate::VERSION, &mut log)?;
        save(&p)?;
    }
    Ok(log)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn sha256_known_values() {
        assert_eq!(hex(&sha256(b"")), "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");
        assert_eq!(hex(&sha256(b"abc")), "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
        let long = vec![b'a'; 1000];
        assert_eq!(hex(&sha256(&long)), "41edece42d63e8d9bf515a9ba6932e1c20cbc9f5a5d134645adb5db1b9737ea3");
    }

    #[test]
    fn manifest_and_lock_round_trip() {
        let text = "name example.com/me/app\nversion 0.1.0\nlychee 0.10\nrequire github.com/a/csv v1.2.0\nrequire example.com/b/x v0.3.0 from ../x\n";
        let m = parse_manifest(text).unwrap();
        assert_eq!(m.requires.len(), 2);
        assert_eq!(m.requires[1].from.as_deref(), Some("../x"));
        assert_eq!(write_manifest(&m), text);
        assert!(parse_manifest("require a").is_err());
        let lock = vec![
            Locked { path: "z.com/a/b".into(), version: "v1".into(), commit: "c1".into(), hash: "sha256-1".into(), source: Some("https://git.example/b".into()) },
            Locked { path: "a.com/a/b".into(), version: "v2".into(), commit: "c2".into(), hash: "sha256-2".into(), source: None },
        ];
        let t = write_lock(&lock);
        let back = parse_lock(&t).unwrap();
        assert_eq!(back[0].path, "a.com/a/b");
        assert_eq!(back[1], lock[0]);
        assert_eq!(back.len(), 2);
    }

    #[test]
    fn which_imports_are_packages() {
        assert!(is_package("github.com/user/repo"));
        assert!(is_package("github.com/user/repo/sub/file"));
        assert!(is_package("example.com/x"));
        assert!(!is_package("lib.lych"));
        assert!(!is_package("../x/lib.lych"));
        assert!(!is_package("modules/csv"));
        assert!(!is_package("std/json"));
        assert!(valid_path("github.com/user/repo") && !valid_path("github.com/../x") && !valid_path("github.com/-x/y"));
        assert!(valid_version("v1.2.0") && !valid_version("--upload-pack=x"));
        assert_eq!(version_cmp("v1.10.0", "v1.9.3"), std::cmp::Ordering::Greater);
    }

    fn sh(dir: &Path, args: &[&str]) {
        let ok = Command::new("git").current_dir(dir).args(["-c", "user.name=t", "-c", "user.email=t@t", "-c", "core.autocrlf=false"]).args(args).output().unwrap();
        assert!(ok.status.success(), "git {:?}: {}", args, String::from_utf8_lossy(&ok.stderr));
    }

    /// A git repository with the files given, committed and tagged.
    fn repo(dir: &Path, files: &[(&str, &str)], tag: &str) {
        if !dir.join(".git").exists() {
            std::fs::create_dir_all(dir).unwrap();
            sh(dir, &["init", "-q", "."]);
        }
        for (p, text) in files {
            let f = dir.join(p);
            std::fs::create_dir_all(f.parent().unwrap()).unwrap();
            std::fs::write(f, text).unwrap();
        }
        sh(dir, &["add", "."]);
        sh(dir, &["commit", "-q", "-m", tag]);
        sh(dir, &["tag", tag]);
    }

    fn check(main: &Path) -> String {
        match crate::compile(&main.to_string_lossy(), crate::Mode::Check, crate::HOST) {
            Ok(_) => "ok".into(),
            Err(f) => f.diags.iter().map(|d| format!("{} {}", d.code, d.msg)).collect::<Vec<_>>().join("\n"),
        }
    }

    /// Packages from local git repositories: add, transitive packages, builds from the cache,
    /// a changed cache, get, a newer version needed by a package, and errors.
    #[test]
    fn packages_from_local_repositories() {
        if !have("git") {
            eprintln!("git is not installed: package test skipped");
            return;
        }
        let w = full_path(&std::env::temp_dir()).unwrap().join(format!("lychee-pkg-test-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&w);
        let cache = w.join("cache");
        // The loader reads the cache from the environment; this is the only test that sets it.
        std::env::set_var("LYCHEE_PKG", &cache);
        let util = w.join("repos").join("util");
        let csv = w.join("repos").join("csv");
        repo(&util, &[("lib.lych", "fn shout(s str) str {\n\treturn upper(s) + \"!\"\n}\n")], "v0.1.0");
        let util_url = format!("file://{}", util.to_string_lossy().replace('\\', "/"));
        let csv_mod = format!("name example.com/acme/csv\nversion 1.0.0\nlychee 0.10\nrequire example.com/acme/util v0.1.0 from {}\n", util_url);
        repo(
            &csv,
            &[
                ("lib.lych", "import \"example.com/acme/util\"\n\nfn parse(line str) []str {\n\treturn split(line, \",\")\n}\n\nfn loud(s str) str {\n\treturn shout(_same(s))\n}\n\nfn _same(s str) str {\n\treturn s\n}\n"),
                ("extra/more.lych", "fn count(s str) int {\n\treturn len(s)\n}\n"),
                ("lychee.mod", &csv_mod),
            ],
            "v1.0.0",
        );
        let proj = w.join("proj");
        std::fs::create_dir_all(&proj).unwrap();
        let main = proj.join("main.lych");
        std::fs::write(&main, "import \"example.com/acme/csv\" as csv\nimport \"example.com/acme/csv/extra/more\"\n\nfn main() {\n\tprintln(csv.parse(\"a,b\"), csv.loud(\"hi\"), count(\"abc\"))\n}\n").unwrap();

        // Before lychee add.
        assert!(check(&main).contains("needs a lychee.mod"), "{}", check(&main));
        let log = add(&proj, "example.com/acme/csv@v1.0.0", Some("../repos/csv"), &cache).unwrap();
        assert_eq!(log.len(), 2, "{:?}", log);
        let p = load_project(&proj).unwrap();
        assert_eq!(p.manifest.requires, vec![Require { path: "example.com/acme/csv".into(), version: "v1.0.0".into(), from: Some("../repos/csv".into()) }]);
        assert_eq!(p.lock.len(), 2);
        assert!(p.lock.iter().all(|l| l.commit.len() == 40 && l.hash.starts_with("sha256-")));
        assert_eq!(check(&main), "ok");
        // Private names of a package stay in it.
        std::fs::write(proj.join("bad.lych"), "import \"example.com/acme/csv\"\n\nfn main() {\n\tx := _same(\"a\")\n\ty := count(\"b\")\n}\n").unwrap();
        let bad = check(&proj.join("bad.lych"));
        assert!(bad.starts_with("E052 '_same' is private") && !bad.contains("shout"), "{}", bad);
        // The cache is checked against the lock on every build.
        let csv_dir = pkg_dir(&cache, "example.com/acme/csv", &p.lock[0].commit);
        let lib = csv_dir.join("lib.lych");
        let text = std::fs::read_to_string(&lib).unwrap();
        std::fs::write(&lib, format!("{}// changed\n", text)).unwrap();
        assert!(check(&main).contains("does not match lychee.lock"), "{}", check(&main));
        // lychee get downloads it again; a missing package too.
        assert_eq!(get(&proj, &cache).unwrap().len(), 1);
        assert_eq!(check(&main), "ok");
        std::fs::remove_dir_all(pkg_dir(&cache, "example.com/acme/util", &p.lock[1].commit)).unwrap();
        assert!(check(&main).contains("is not downloaded"), "{}", check(&main));
        let log = get(&proj, &cache).unwrap();
        assert_eq!(log.len(), 1, "{:?}", log);
        assert_eq!(check(&main), "ok");
        assert_eq!(load_project(&proj).unwrap().lock, p.lock);
        // A new version of csv that needs a newer util: the lock moves both.
        repo(&util, &[("lib.lych", "fn shout(s str) str {\n\treturn upper(s) + \"!!\"\n}\n")], "v0.2.0");
        repo(&csv, &[("lychee.mod", &csv_mod.replace("v0.1.0", "v0.2.0"))], "v1.1.0");
        add(&proj, "example.com/acme/csv@v1.1.0", Some("../repos/csv"), &cache).unwrap();
        let q = load_project(&proj).unwrap();
        assert_eq!(q.lock.iter().map(|l| l.version.as_str()).collect::<Vec<_>>(), vec!["v1.1.0", "v0.2.0"]);
        assert_eq!(check(&main), "ok");
        // Errors.
        std::fs::write(proj.join("other.lych"), "import \"example.com/nobody/thing\"\n\nfn main() {\n}\n").unwrap();
        assert!(check(&proj.join("other.lych")).contains("E002 package 'example.com/nobody/thing' is not in lychee.mod"));
        assert!(add(&proj, "example.com/acme/csv", None, &cache).is_err());
        assert!(add(&proj, "example.com/acme/csv@v9.9.9", Some("../repos/csv"), &cache).is_err());
        assert!(add(&proj, "../evil@v1", None, &cache).is_err());
        // A package that needs a newer compiler.
        repo(&csv, &[("lychee.mod", "name example.com/acme/csv\nversion 2.0.0\nlychee 99.0\n")], "v2.0.0");
        let e = add(&proj, "example.com/acme/csv@v2.0.0", Some("../repos/csv"), &cache).unwrap_err();
        assert!(e.contains("needs lychee 99.0"), "{}", e);
        let _ = std::fs::remove_dir_all(&w);
    }
}
