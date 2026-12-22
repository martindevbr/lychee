//! Runs a program without machine code, by interpreting the optimized intermediate form.
//!
//! This is how the browser playground runs Lychee: the compiler is built for
//! `wasm32-wasip1`, and there it has no x86-64 to run. `LYCHEE_INTERP=1` selects the same
//! path on a normal build, so that the interpreter can be checked against the native
//! programs with the test suites.
//!
//! The program sees a Linux process. The standard library is the one of the Linux target
//! (std/os_linux.lych), and its system calls are answered here: standard input and output,
//! clocks, random bytes, memory pages, and files kept in memory for the length of the run.
//! Networking and child processes answer "not supported". Threads are green threads that
//! take turns, switched every few thousand instructions and at every futex wait.
//!
//! Memory is one flat array of bytes. Objects have the same layout as in native programs,
//! so the runtime in the prelude (the allocator, `__free`, the leak count) runs unchanged.
//! Function addresses are made up (`FN_BASE + 16 * index`): nothing but a call reads them.
//! Stack traces come from the interpreter's own frames, in the format of `__trace`.
//!
//! `LYCHEE_INTERP=check` also looks up every access to memory in a map of what the program
//! may touch (src/shadow.rs) and stops with exit code 3 at the first one outside a live
//! block. On Linux the system calls then go to the real system (src/host.rs), so that programs
//! with sockets, files and child processes can be checked too. docs/PLAYGROUND.md describes it.
//! In that mode a program may also mark bytes as secret. What is computed from them is secret
//! too, and the program stops when a secret decides a branch or an address (`taint`).

use crate::ast::Program;
use crate::ir::{self, BinOp, Callee, FCc, Inst, Mem, Sz, UnOp, Val, V};
use crate::lower::{self, counted, Cx, StaticObj, Statics, FIRST_USER_TID};
use crate::opt;
use crate::shadow::{self, Block, Kind, Shadow, Use, Who};
use std::collections::{HashMap, HashSet};
use std::io::{Read, Write};

/// Address of the first byte of memory. Lower addresses, including 0, fault.
const BASE: i64 = 0x10000;
/// Function `i` has the address `FN_BASE + 16 * i`.
const FN_BASE: i64 = 0x7000_0000_0000;
/// Reference count of static objects: never reaches zero.
const IMMORTAL: u32 = 0x4000_0000;
/// Frames of one thread before a stack overflow is reported.
const MAX_FRAMES: usize = 100_000;
/// Instructions a thread runs before the next one takes its turn.
const SLICE: u32 = 20_000;
/// Most memory the program may have, in bytes.
const MAX_MEM: usize = 1 << 30;
/// The same in the checking mode, where freed blocks are not used again at once.
const MAX_MEM_CHECK: usize = if cfg!(target_pointer_width = "64") { 3usize.wrapping_shl(30) } else { 1 << 30 };
/// Exit code of a program that the checking mode stopped.
const BAD_ACCESS: i32 = 3;
/// Size class in the headers of the checking mode. Not 0, which is that of static objects.
const CHECKED_CLASS: i64 = 127;
/// System calls of the checking mode go to the real system.
const HOST: bool = cfg!(all(target_os = "linux", target_arch = "x86_64"));

#[derive(Clone, Copy, PartialEq)]
enum Native {
    None,
    Setgb,
    Gsize,
    Xchg,
    Cas,
    Xadd,
    Nop,
    Zero,
    Guard,
    Unwind,
    StopWord,
    Clone,
    ExitThread,
    Trace,
    /// The allocator, replaced in the checking mode only.
    New(Kind),
    Drop(Kind),
    /// `__alloc_as(n, type id)`, `__new32(head)` and `__new48(head)`: objects whose type is known.
    Typed,
    Sized(i64),
    /// `__text(n)`: the object of a text of n bytes.
    Text,
    /// `__tail` (true: only at a multiple of 8) and `__piece`: 1 to 7 bytes of a text as a word.
    Masked(bool),
    /// `__room`: the bytes of a block, which has no size class to tell them.
    Room,
}

fn native_of(name: &str, check: bool) -> Native {
    if check {
        match name {
            "__alloc" => return Native::New(Kind::Object),
            "__alloc_as" => return Native::Typed,
            "__new32" => return Native::Sized(24),
            "__new48" => return Native::Sized(40),
            "__room" => return Native::Room,
            "__text" => return Native::Text,
            "__tail" => return Native::Masked(true),
            "__piece" => return Native::Masked(false),
            "__raw" => return Native::New(Kind::Raw),
            "__salloc" => return Native::New(Kind::Shared),
            "__chunk" => return Native::New(Kind::Chunk),
            "__release" => return Native::Drop(Kind::Object),
            "__rawfree" => return Native::Drop(Kind::Raw),
            "__sfree" => return Native::Drop(Kind::Shared),
            _ => {}
        }
    }
    match name.split('[').next().unwrap_or(name) {
        "__setgb" => Native::Setgb,
        "__gsize" => Native::Gsize,
        "__xchg" => Native::Xchg,
        "__cas" => Native::Cas,
        "__xadd" => Native::Xadd,
        "__pause" | "__sigreturn" | "__stack_limit" | "__set_stack_limit" => Native::Nop,
        "__sp" | "__pc" | "__code_start" | "__trace_table" => Native::Zero,
        "__guard" => Native::Guard,
        "__unwind" => Native::Unwind,
        "__stop_word" => Native::StopWord,
        "__clone" => Native::Clone,
        "__exit_thread" => Native::ExitThread,
        "__trace" => Native::Trace,
        _ => Native::None,
    }
}

/// What does not change while the program runs.
struct Code<'p> {
    prog: &'p Program,
    funcs: Vec<Option<ir::Func>>,
    natives: Vec<Native>,
    /// Address of each static object.
    statics: Vec<i64>,
    /// Packed source position of each place text, by static index.
    place_pos: HashMap<usize, u32>,
    trap: usize,
    fault: usize,
    free: usize,
    ovf_msg: usize,
    stop_word: i64,
    nglobals: usize,
    /// Globals of the prelude that the checking allocator keeps up to date.
    live_count: usize,
    free_lists: usize,
}

struct Frame {
    f: u32,
    block: u32,
    ip: u32,
    regs: Vec<i64>,
    /// Registers of the caller that receive the result and the error.
    dst: Option<V>,
    err: Option<V>,
    /// Packed position of the call this frame is making, for stack traces.
    at: u32,
    /// Nonzero for the frame that `__guard(rec, ...)` started: rec.
    guard: i64,
    /// Which registers hold secrets; empty until a program marks some.
    taint: Vec<bool>,
}

struct Thread {
    frames: Vec<Frame>,
    /// Address of the thread's globals block.
    gb: i64,
    /// Futex word the thread sleeps on.
    wait: Option<i64>,
    /// When it wakes up by itself.
    until: Option<std::time::Instant>,
    /// Word cleared and woken when the thread ends (CLONE_CHILD_CLEARTID).
    ctid: i64,
    done: bool,
    overflow: bool,
    /// The last thing the thread did was a system call that has to wait (checking mode).
    blocked: bool,
    /// When that call was first tried.
    since: Option<std::time::Instant>,
}

impl Thread {
    fn new(gb: i64, ctid: i64) -> Thread {
        Thread { frames: Vec::new(), gb, wait: None, until: None, ctid, done: false, overflow: false, blocked: false, since: None }
    }
}

enum OpenFile {
    Std(i64),
    File { path: String, pos: usize, append: bool },
    Dir { path: String, listed: bool },
}

struct Vfs {
    files: HashMap<String, (Vec<u8>, i64)>,
    dirs: HashSet<String>,
    fds: Vec<Option<OpenFile>>,
}

impl Vfs {
    fn new() -> Vfs {
        let dirs = ["/", "/home", "/home/lychee", "/tmp"].iter().map(|s| s.to_string()).collect();
        Vfs { files: HashMap::new(), dirs, fds: vec![Some(OpenFile::Std(0)), Some(OpenFile::Std(1)), Some(OpenFile::Std(2))] }
    }

    fn resolve(path: &str) -> String {
        let full = if path.starts_with('/') { path.to_string() } else { format!("/home/lychee/{}", path) };
        let mut parts: Vec<&str> = Vec::new();
        for p in full.split('/') {
            match p {
                "" | "." => {}
                ".." => {
                    parts.pop();
                }
                p => parts.push(p),
            }
        }
        format!("/{}", parts.join("/"))
    }

    fn parent(path: &str) -> String {
        match path.rfind('/') {
            Some(0) | None => "/".to_string(),
            Some(i) => path[..i].to_string(),
        }
    }

    fn add_fd(&mut self, f: OpenFile) -> i64 {
        if let Some(i) = self.fds.iter().position(|f| f.is_none()) {
            self.fds[i] = Some(f);
            return i as i64;
        }
        self.fds.push(Some(f));
        self.fds.len() as i64 - 1
    }
}

struct Vm {
    mem: Vec<u8>,
    threads: Vec<Thread>,
    cur: usize,
    next_tid: i64,
    vfs: Vfs,
    start: std::time::Instant,
    rng: u64,
    stdin_done: bool,
    /// Regions given back with munmap, by size, for the next mmap of the same size.
    unmapped: Vec<(i64, usize)>,
    /// Paths locked with flock, and the descriptor that holds each lock.
    locks: HashMap<String, i64>,
    /// The checking mode: what each byte may be used for.
    shadow: Option<Box<Shadow>>,
    /// Limits set with SO_RCVTIMEO and SO_SNDTIMEO, in milliseconds, by descriptor.
    #[cfg_attr(not(target_os = "linux"), allow(dead_code))]
    limits: HashMap<(i64, bool), i64>,
    /// Command that runs this program again, and the script made of it for `exe_path`.
    #[cfg_attr(not(target_os = "linux"), allow(dead_code))]
    again: String,
    script: Option<String>,
    /// Set once the program has marked a secret, with the arguments of the call being made
    /// that are secret.
    secrets: bool,
    secret_args: Vec<bool>,
}

enum Stop {
    Exit(i32),
    /// The system call has to wait: run the other threads, then make it again.
    #[cfg_attr(not(target_os = "linux"), allow(dead_code))]
    Again,
}

fn now_unix() -> (i64, i64) {
    match std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH) {
        Ok(d) => (d.as_secs() as i64, d.subsec_nanos() as i64),
        Err(_) => (0, 0),
    }
}

impl Vm {
    fn ok(&self, a: i64, n: usize) -> Option<usize> {
        let i = a.checked_sub(BASE)?;
        if i < 0 {
            return None;
        }
        let i = i as usize;
        if i.checked_add(n)? > self.mem.len() {
            return None;
        }
        Some(i)
    }

    /// Index of the n bytes at a when the program may use them this way.
    #[inline]
    fn may(&self, a: i64, n: usize, how: Use) -> Option<usize> {
        let i = self.ok(a, n);
        let Some(sh) = &self.shadow else { return i };
        if n == 0 {
            return Some(0);
        }
        match i {
            Some(i) if sh.allows(i, n, how) => Some(i),
            _ => {
                sh.bad.set(Some((a, n, how)));
                None
            }
        }
    }

    fn mark(&mut self, a: i64, n: usize, state: u8) {
        if let Some(sh) = &mut self.shadow {
            sh.mark((a - BASE) as usize, n, state);
        }
    }

    fn ld(&self, a: i64, sz: Sz) -> Option<i64> {
        Some(match sz {
            Sz::B1 => self.mem[self.may(a, 1, Use::Byte)?] as i64,
            Sz::D4 => {
                let i = self.may(a, 4, Use::Read)?;
                i32::from_le_bytes(self.mem[i..i + 4].try_into().unwrap()) as i64
            }
            Sz::Q8 | Sz::Len | Sz::Buf | Sz::Obj | Sz::Ref => {
                let i = self.may(a, 8, Use::Read)?;
                i64::from_le_bytes(self.mem[i..i + 8].try_into().unwrap())
            }
        })
    }

    /// `__tail` and `__piece` of the prelude: the n bytes at a, 1 to 7, as a word with zeros
    /// above them. A native program reads the whole aligned words that hold them. This looks
    /// at the n bytes as at any others, so what lies around them cannot matter, and refuses
    /// the rest of those words where it is not of the same block: a header or freed memory.
    /// Blocks start at a multiple of 8 and their real size is one (`block_size`), so a word
    /// with one byte of a block has no byte of another.
    fn masked(&self, a: i64, n: i64, aligned: bool) -> Result<i64, String> {
        if !(1..=7).contains(&n) {
            return Err(format!("a masked read of {} bytes, where only 1 to 7 are right", n));
        }
        if aligned && a % 8 != 0 {
            return Err(format!("a masked read at {:#x}, which is not a multiple of 8", a));
        }
        let Some(i) = self.may(a, n as usize, Use::ReadMany) else { return Ok(0) };
        let (from, to) = (i & !7, (i + n as usize + 7) & !7);
        if let Some(sh) = &self.shadow {
            let around = |s: &u8| matches!(*s & !shadow::SECRET, shadow::NONE | shadow::RW | shadow::RO);
            if to > self.mem.len() || !sh.map.get(from..to.min(sh.map.len())).map_or(false, |s| s.iter().all(around)) {
                return Err(format!("a masked read at {:#x} reaches the memory of another block", a));
            }
        }
        let mut w = [0; 8];
        w[..n as usize].copy_from_slice(&self.mem[i..i + n as usize]);
        Ok(i64::from_le_bytes(w))
    }

    fn st(&mut self, a: i64, v: i64, sz: Sz) -> Option<()> {
        match sz {
            Sz::B1 => {
                let i = self.may(a, 1, Use::PutByte)?;
                self.mem[i] = v as u8;
            }
            Sz::D4 => {
                let i = self.may(a, 4, Use::Write)?;
                self.mem[i..i + 4].copy_from_slice(&(v as i32).to_le_bytes());
            }
            Sz::Q8 | Sz::Len | Sz::Buf | Sz::Obj | Sz::Ref => {
                let i = self.may(a, 8, Use::Write)?;
                self.mem[i..i + 8].copy_from_slice(&v.to_le_bytes());
            }
        }
        Some(())
    }

    fn ld32(&self, a: i64) -> Option<u32> {
        let i = self.may(a, 4, Use::Read)?;
        Some(u32::from_le_bytes(self.mem[i..i + 4].try_into().unwrap()))
    }

    fn st32(&mut self, a: i64, v: u32) -> Option<()> {
        let i = self.may(a, 4, Use::Write)?;
        self.mem[i..i + 4].copy_from_slice(&v.to_le_bytes());
        Some(())
    }

    fn bytes(&self, a: i64, n: i64) -> Option<&[u8]> {
        if n < 0 {
            return None;
        }
        let i = self.may(a, n as usize, Use::ReadMany)?;
        Some(&self.mem[i..i + n as usize])
    }

    fn cstr(&self, a: i64) -> Option<String> {
        let i = self.may(a, 1, Use::ReadMany)?;
        let n = self.mem[i..].iter().position(|b| *b == 0)?;
        self.may(a, n + 1, Use::ReadMany)?;
        Some(String::from_utf8_lossy(&self.mem[i..i + n]).to_string())
    }

    /// Zeroed pages: a region given back earlier, or new memory.
    fn map(&mut self, n: usize) -> Option<i64> {
        let n = (n + 4095) & !4095;
        if let Some(k) = self.unmapped.iter().position(|u| u.1 == n) {
            let (p, _) = self.unmapped.swap_remove(k);
            let i = (p - BASE) as usize;
            self.mem[i..i + n].fill(0);
            self.mark(p, n, shadow::RW);
            return Some(p);
        }
        let p = self.grow(n)?;
        self.mark(p, n, shadow::RW);
        Some(p)
    }

    fn unmap(&mut self, p: i64, n: usize) {
        let n = (n + 4095) & !4095;
        if p >= BASE && p % 4096 == 0 && self.ok(p, n).is_some() && n > 4096 {
            self.unmapped.push((p, n));
            self.mark(p, n, shadow::FREED);
        }
    }

    /// Zeroed memory at the end of the address space, aligned to a page.
    fn grow(&mut self, n: usize) -> Option<i64> {
        let at = (self.mem.len() + 4095) & !4095;
        let end = at.checked_add((n + 4095) & !4095)?;
        if end > if self.shadow.is_some() { MAX_MEM_CHECK } else { MAX_MEM } {
            return None;
        }
        self.mem.resize(end, 0);
        Some(BASE + at as i64)
    }

    /// A string object that is never freed, laid out as a string literal.
    fn immortal_str(&mut self, s: &[u8]) -> i64 {
        let Some(p) = self.grow(16 + 24 + s.len() + 1) else { return 0 };
        let o = p + 16;
        if let Some(sh) = &mut self.shadow {
            sh.head((o - BASE) as usize);
        }
        self.mark(o, 24 + s.len() + 1, shadow::RW);
        let _ = self.st32(o - 8, IMMORTAL);
        let _ = self.st(o, s.len() as i64, Sz::Q8);
        let _ = self.st(o + 8, s.len() as i64, Sz::Q8);
        let _ = self.st(o + 16, o + 24, Sz::Q8);
        let i = (o + 24 - BASE) as usize;
        self.mem[i..i + s.len()].copy_from_slice(s);
        self.mark(o, 24 + s.len() + 1, shadow::RO);
        o
    }

    /// Makes a block of n zeroed bytes in the checking mode. Its header is that of the prelude
    /// with a size class of its own; `__room` gives exactly n, so a list or a text whose
    /// capacity comes from it has no room beyond the block.
    fn new_block(&mut self, n: i64, kind: Kind, owner: i64, made: Who) -> Option<i64> {
        let n = usize::try_from(n.max(1)).ok()?;
        if n > MAX_MEM_CHECK {
            return None;
        }
        let total = Shadow::total(n);
        let sh = self.shadow.as_mut().unwrap();
        let p = match sh.reuse(total) {
            Some(p) => p,
            None => {
                if sh.end - sh.next < total as i64 {
                    let want = total.max(1 << 20);
                    let at = self.grow(want)?;
                    let sh = self.shadow.as_mut().unwrap();
                    sh.next = at;
                    sh.end = at + want as i64;
                }
                let sh = self.shadow.as_mut().unwrap();
                sh.next += total as i64;
                sh.next - total as i64 + 16
            }
        };
        let i = (p - BASE) as usize;
        self.mem[i - 16..i - 16 + total].fill(0);
        let sh = self.shadow.as_mut().unwrap();
        sh.mark(i - 16, total, shadow::NONE);
        if kind != Kind::Chunk {
            sh.head(i);
        }
        sh.mark(i, n, shadow::RW);
        sh.blocks.insert(p, Block { n, kind, owner, live: true, made, freed: [0; 6] });
        if kind != Kind::Chunk {
            let count = (kind == Kind::Object) as i64;
            let _ = self.st(p - 8, count | CHECKED_CLASS << 56, Sz::Q8);
        }
        Some(p)
    }

    /// Gives a block back in the checking mode, or says what is wrong with doing that.
    fn end_block(&mut self, p: i64, kind: Kind, freed: Who) -> Result<(), String> {
        let sh = self.shadow.as_mut().unwrap();
        let Some(b) = sh.blocks.get_mut(&p) else { return Err(format!("free of {:#x}, where no block starts", p)) };
        if !b.live {
            return Err("free of a block that was freed before".to_string());
        }
        if b.kind != kind {
            return Err(format!("a block from {} given to {}", b.kind.maker(), kind.freer()));
        }
        b.live = false;
        b.freed = freed;
        let n = b.n;
        let i = (p - BASE) as usize;
        sh.mark(i - 8, n + 8, shadow::FREED);
        sh.retire(p, n);
        self.mem[i - 8..i + n].fill(0xDD);
        Ok(())
    }

    /// The blocks of a thread that ended go away with it.
    fn end_heap(&mut self, owner: i64) {
        let Some(sh) = &mut self.shadow else { return };
        let mine: Vec<(i64, Kind)> = sh.blocks.iter().filter(|(_, b)| b.live && b.owner == owner).map(|(p, b)| (*p, b.kind)).collect();
        for (p, kind) in mine {
            let _ = self.end_block(p, kind, [0; 6]);
        }
    }

    fn random(&mut self) -> u64 {
        // splitmix64
        self.rng = self.rng.wrapping_add(0x9E37_79B9_7F4A_7C15);
        let mut z = self.rng;
        z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
        z ^ (z >> 31)
    }
}

/// Text of the trace of the running thread, as `__trace` in the prelude writes it.
/// With `all`, the functions of the runtime are listed too.
fn trace(code: &Code, th: &Thread, all: bool) -> String {
    let mut out = String::new();
    let (mut last, mut same, mut shown, mut hidden) = (String::new(), 0, 0, 0);
    let more = |out: &mut String, n: usize, what: &str| {
        if n > 0 {
            out.push_str(&format!("  ... {}{}", n, what));
        }
    };
    for fr in th.frames.iter().rev() {
        let n = &code.prog.funcs[fr.f as usize].name;
        let name = if n.starts_with("__lambda") {
            "function literal".to_string()
        } else if n.starts_with("__test_") {
            "test".to_string()
        } else if n.starts_with("__") && !all {
            continue;
        } else {
            n.split('(').next().unwrap_or(n).replace('\'', "")
        };
        let mut line = format!("  at {}", name);
        let (file, ln) = ((fr.at >> 20) as usize, fr.at & 0xFFFFF);
        if ln != 0 && file < code.prog.files.len() {
            line.push_str(&format!(" ({}:{})", code.prog.files[file], ln));
        }
        if shown == 40 {
            hidden += 1;
        } else if line == last {
            same += 1;
        } else {
            more(&mut out, same, " more frames of the line above\n");
            same = 0;
            out.push_str(&line);
            out.push('\n');
            last = line;
            shown += 1;
        }
    }
    more(&mut out, same, " more frames of the line above\n");
    more(&mut out, hidden, " more frames\n");
    out
}

/// The innermost functions of the running thread, for the history of a block.
fn who(vm: &Vm) -> Who {
    let mut w = [0; 6];
    for (slot, fr) in w.iter_mut().zip(vm.threads[vm.cur].frames.iter().rev()) {
        *slot = fr.f + 1;
    }
    w
}

/// Ends a program that the checking mode caught, with what it did and where.
fn stop_bad(vm: &Vm, code: &Code, what: &str, about: Option<&Block>) -> ! {
    let _ = std::io::stdout().flush();
    let names = |w: &Who| {
        let v: Vec<&str> = w.iter().filter(|f| **f != 0).map(|f| code.prog.funcs[*f as usize - 1].name.as_str()).collect();
        v.join(" < ")
    };
    eprintln!("memory check: {}", what);
    eprint!("{}", trace(code, &vm.threads[vm.cur], true));
    if let Some(b) = about {
        eprintln!("  the block was made in {}", names(&b.made));
        if !b.live {
            eprintln!("  and freed in {}", if b.freed[0] == 0 { "the end of its thread".to_string() } else { names(&b.freed) });
        }
    }
    let _ = std::io::stderr().flush();
    std::process::exit(BAD_ACCESS)
}

/// Ends the program when the checking mode refused its last access.
fn check_bad(vm: &Vm, code: &Code) {
    let Some(sh) = &vm.shadow else { return };
    let Some((a, n, how)) = sh.bad.take() else { return };
    let verb = if matches!(how, Use::Write | Use::PutByte | Use::WriteMany) { "write" } else { "read" };
    // The first byte that is not allowed says more than the first byte of the access.
    let state = |k: i64| vm.ok(a.wrapping_add(k), 1).and_then(|i| sh.map.get(i).copied());
    let first = (0..n as i64).find(|k| state(*k).map_or(true, |_| !sh.allows((a + k - BASE) as usize, 1, how))).unwrap_or(0);
    let (place, block) = sh.describe(a.wrapping_add(first));
    let place = match state(first) {
        Some(shadow::RO) => "constant data of the program".to_string(),
        Some(shadow::HEAD | shadow::CLASS | shadow::TYPE) => format!("the header of a block; {}", place),
        _ => place,
    };
    stop_bad(vm, code, &format!("{} of {} bytes at {:#x}, where byte {} is not allowed: {}", verb, n, a, first, place), block)
}

/// Runs the program and returns its exit code. `check` turns the checking mode on; it is the
/// shell command that runs the same program again.
pub fn run(prog: &Program, args: &[String], check: Option<String>) -> i32 {
    let again = check.clone().unwrap_or_default();
    let check = check.is_some();
    let opts = opt::Opts::from_env();
    let ovf = std::env::var("LYCHEE_OVF").map_or(true, |v| v != "0");
    let mut cx = Cx { prog, index: HashMap::new(), tids: HashMap::new(), statics: Statics::default(), resizes: Vec::new(), drops: Vec::new(), fields: Default::default(), sets: Vec::new(), ovf };
    for (i, f) in prog.funcs.iter().enumerate() {
        cx.index.insert(&f.name, i);
    }
    lower::summarize(&mut cx);
    let live = lower::reachable(prog, &cx.index);

    // The type table read by `__free`, as in x64::generate.
    fn masks<'t>(tys: impl Iterator<Item = &'t crate::ast::Type>) -> Vec<u64> {
        let mut words = vec![0u64];
        for (j, t) in tys.enumerate() {
            if words.len() <= j / 64 {
                words.push(0);
            }
            if counted(t).is_some() {
                words[j / 64] |= 1 << (j % 64);
            }
        }
        while words.len() > 1 && words[words.len() - 1] == 0 {
            words.pop();
        }
        let mut out = vec![words.len() as u64];
        out.extend(words);
        out
    }
    let ntypes = FIRST_USER_TID + prog.structs.len() + prog.enums.len();
    let mut table: Vec<u64> = vec![0; ntypes];
    for (i, s) in prog.structs.iter().enumerate() {
        let tid = FIRST_USER_TID + i;
        cx.tids.insert(&s.name, tid as u32);
        table[tid] = table.len() as u64;
        table.push(2);
        table.extend(masks(s.fields.iter().map(|f| &f.1)));
    }
    for (i, e) in prog.enums.iter().enumerate() {
        let tid = FIRST_USER_TID + prog.structs.len() + i;
        cx.tids.insert(&e.name, tid as u32);
        table[tid] = table.len() as u64;
        table.push(3);
        let at = table.len();
        table.extend(std::iter::repeat(0).take(e.variants.len()));
        for (v, (_, tys)) in e.variants.iter().enumerate() {
            table[at + v] = table.len() as u64;
            table.extend(masks(tys.iter()));
        }
    }

    let natives: Vec<Native> = prog.funcs.iter().map(|f| native_of(&f.name, check)).collect();
    let mut funcs: Vec<Option<ir::Func>> = Vec::with_capacity(prog.funcs.len());
    for (i, f) in prog.funcs.iter().enumerate() {
        funcs.push(if live[i] && f.ext.is_none() && natives[i] == Native::None { Some(lower::lower(&mut cx, f)) } else { None });
    }
    let ovf_msg = cx.statics.str(b"integer overflow");
    if let Some(&m) = cx.index.get("main") {
        if !cx.statics.items.iter().any(|s| matches!(s, StaticObj::Func(f) if *f == m)) {
            opt::exit_releases(&mut funcs, cx.index["__entry"], m);
        }
    }
    opt::run(&mut funcs, &opts);

    // Data: the globals block of the main thread, the type table, the static objects.
    let mut data: Vec<u8> = vec![0; prog.globals.len() * 8];
    let types_off = data.len();
    for w in &table {
        data.extend_from_slice(&w.to_le_bytes());
    }
    let types_end = data.len();
    // Where each static object starts and ends.
    let mut spans = Vec::new();
    let mut statics = Vec::with_capacity(cx.statics.items.len());
    let mut fn_words = Vec::new();
    for s in &cx.statics.items {
        while data.len() % 8 != 0 {
            data.push(0);
        }
        data.extend_from_slice(&0u64.to_le_bytes());
        data.extend_from_slice(&IMMORTAL.to_le_bytes());
        data.extend_from_slice(&0u32.to_le_bytes());
        let off = data.len();
        statics.push(BASE + off as i64);
        match s {
            StaticObj::Str(b) => {
                data.extend_from_slice(&(b.len() as u64).to_le_bytes());
                data.extend_from_slice(&(b.len() as u64).to_le_bytes());
                data.extend_from_slice(&(BASE + off as i64 + 24).to_le_bytes());
                data.extend_from_slice(b);
                data.push(0);
            }
            StaticObj::Tag(t) => data.extend_from_slice(&(*t as u64).to_le_bytes()),
            StaticObj::Func(f) => {
                fn_words.push(*f);
                data.extend_from_slice(&(FN_BASE + 16 * *f as i64).to_le_bytes());
            }
        }
        spans.push((off, data.len()));
    }
    while data.len() % 8 != 0 {
        data.push(0);
    }
    let stop_word = BASE + data.len() as i64;
    data.extend([0u8; 16]);
    // What a Linux process finds at its stack pointer: argc, argv, a zero, the environment
    // (empty unless the program meets the real system), a zero.
    let sp0 = BASE + data.len() as i64;
    let argv: Vec<String> = std::iter::once("main".to_string()).chain(args.iter().cloned()).collect();
    let envs: Vec<String> = if check && HOST { std::env::vars_os().map(|(k, v)| format!("{}={}", k.to_string_lossy(), v.to_string_lossy())).collect() } else { Vec::new() };
    let words = 1 + argv.len() + 1 + envs.len() + 1;
    let mut text_at = data.len() + words * 8;
    let mut block = Vec::new();
    let mut texts = Vec::new();
    block.extend_from_slice(&(argv.len() as u64).to_le_bytes());
    for a in &argv {
        block.extend_from_slice(&(BASE + text_at as i64).to_le_bytes());
        texts.extend_from_slice(a.as_bytes());
        texts.push(0);
        text_at += a.len() + 1;
    }
    block.extend_from_slice(&0u64.to_le_bytes());
    for e in &envs {
        block.extend_from_slice(&(BASE + text_at as i64).to_le_bytes());
        texts.extend_from_slice(e.as_bytes());
        texts.push(0);
        text_at += e.len() + 1;
    }
    block.extend_from_slice(&0u64.to_le_bytes());
    data.extend(block);
    data.extend(texts);

    let g = |name: &str| prog.globals.iter().position(|v| v.0 == name);
    if let Some(i) = g("__types") {
        data[i * 8..i * 8 + 8].copy_from_slice(&(BASE + types_off as i64).to_le_bytes());
    }
    if let Some(i) = g("__sp0") {
        data[i * 8..i * 8 + 8].copy_from_slice(&sp0.to_le_bytes());
    }

    let seed = {
        use std::hash::{BuildHasher, Hasher};
        let mut h = std::collections::hash_map::RandomState::new().build_hasher();
        h.write_u64(now_unix().1 as u64);
        h.finish()
    };
    let code = Code {
        prog,
        funcs,
        natives,
        statics,
        place_pos: cx.statics.place_pos.clone(),
        trap: cx.index["__trap"],
        fault: cx.index["__fault"],
        free: cx.index["__free"],
        ovf_msg,
        stop_word,
        nglobals: prog.globals.len(),
        live_count: g("__live").unwrap_or(0),
        free_lists: g("__free_lists").unwrap_or(0),
    };
    let shadow = check.then(|| {
        let mut sh = Box::new(Shadow::new());
        sh.mark(0, types_off, shadow::RW);
        sh.mark(types_off, types_end - types_off, shadow::RO);
        for (from, to) in spans {
            sh.head(from);
            sh.mark(from, to - from, shadow::RO);
        }
        sh.mark((stop_word - BASE) as usize, 16, shadow::RW);
        let at = (sp0 - BASE) as usize;
        sh.mark(at, data.len() - at, shadow::RO);
        sh
    });
    let mut vm = Vm { mem: data, threads: Vec::new(), cur: 0, next_tid: 2, vfs: Vfs::new(), start: std::time::Instant::now(), rng: seed, stdin_done: false, unmapped: Vec::new(), locks: HashMap::new(), shadow, limits: HashMap::new(), again, script: None, secrets: false, secret_args: Vec::new() };
    let entry = cx.index["__entry"];
    let main = Thread::new(BASE, 0);
    vm.threads.push(main);
    call(&mut vm, &code, entry, &[], None, None, 0);
    let code = match schedule(&mut vm, &code) {
        Stop::Exit(c) => c,
        Stop::Again => 0,
    };
    let _ = std::io::stdout().flush();
    if let Some(p) = &vm.script {
        let _ = std::fs::remove_file(p);
    }
    code
}

fn schedule(vm: &mut Vm, code: &Code) -> Stop {
    // Turns in a row that ended in a system call that has to wait.
    let mut idle = 0;
    loop {
        let n = vm.threads.len();
        let first = vm.threads.iter().filter_map(|t| t.until).min();
        if first.map_or(false, |f| f <= std::time::Instant::now()) {
            for t in vm.threads.iter_mut().filter(|t| t.until == first) {
                t.wait = None;
                t.until = None;
            }
        }
        let mut found = false;
        for k in 0..n {
            let t = (vm.cur + k) % n;
            if !vm.threads[t].done && vm.threads[t].wait.is_none() {
                vm.cur = t;
                found = true;
                break;
            }
        }
        if !found {
            if vm.threads.iter().all(|t| t.done) {
                return Stop::Exit(0);
            }
            if let Some(f) = first {
                let _ = std::io::stdout().flush();
                std::thread::sleep(f.saturating_duration_since(std::time::Instant::now()));
                continue;
            }
            eprintln!("trap: every thread is waiting for another one (deadlock)");
            return Stop::Exit(2);
        }
        if let Some(s) = slice(vm, code) {
            return s;
        }
        idle = if std::mem::take(&mut vm.threads[vm.cur].blocked) { idle + 1 } else { 0 };
        if idle > 0 && idle >= vm.threads.iter().filter(|t| !t.done && t.wait.is_none()).count() {
            std::thread::sleep(std::time::Duration::from_micros(300));
            idle = 0;
        }
        vm.cur = (vm.cur + 1) % vm.threads.len();
    }
}

/// A block made in place of the allocators of the prelude, with their counts kept up to date.
fn new_native(vm: &mut Vm, code: &Code, kind: Kind, n: i64) -> i64 {
    let gb = vm.threads[vm.cur].gb;
    // The address of the free lists tells threads apart (std/ws.lych).
    let lists = gb + 8 * code.free_lists as i64;
    if kind != Kind::Chunk && vm.ld(lists, Sz::Q8) == Some(0) {
        let l = vm.new_block(512, Kind::Chunk, gb, who(vm)).unwrap_or(0);
        let _ = vm.st(lists, l, Sz::Q8);
    }
    let w = who(vm);
    let Some(p) = vm.new_block(n, kind, if kind == Kind::Shared { 0 } else { gb }, w) else {
        stop_bad(vm, code, &format!("no memory for a block of {} bytes", n), None);
    };
    if kind == Kind::Object {
        let live = gb + 8 * code.live_count as i64;
        let n = vm.ld(live, Sz::Q8).unwrap_or(0);
        let _ = vm.st(live, n + 1, Sz::Q8);
    }
    p
}

/// Calls function `f` in the running thread: a native answers at once, a Lychee function
/// gets a new frame.
fn call(vm: &mut Vm, code: &Code, f: usize, args: &[i64], dst: Option<V>, err: Option<V>, guard: i64) {
    let set = |vm: &mut Vm, v: i64| {
        if let (Some(d), Some(fr)) = (dst, vm.threads[vm.cur].frames.last_mut()) {
            fr.regs[d as usize] = v;
        }
    };
    let arg = |k: usize| args.get(k).copied().unwrap_or(0);
    match code.natives[f] {
        Native::None => {}
        Native::Setgb => {
            vm.threads[vm.cur].gb = arg(0);
            return;
        }
        Native::Gsize => return set(vm, code.nglobals as i64 * 8),
        Native::Xchg => {
            let old = vm.ld(arg(0), Sz::Q8);
            match old {
                Some(o) => {
                    let _ = vm.st(arg(0), arg(1), Sz::Q8);
                    set(vm, o)
                }
                None => fault(vm, code, "invalid memory access"),
            }
            return;
        }
        Native::Cas => {
            match vm.ld(arg(0), Sz::Q8) {
                Some(o) => {
                    if o == arg(1) {
                        let _ = vm.st(arg(0), arg(2), Sz::Q8);
                    }
                    set(vm, o)
                }
                None => fault(vm, code, "invalid memory access"),
            }
            return;
        }
        Native::Xadd => {
            match vm.ld(arg(0), Sz::Q8) {
                Some(o) => {
                    let _ = vm.st(arg(0), o.wrapping_add(arg(1)), Sz::Q8);
                    set(vm, o)
                }
                None => fault(vm, code, "invalid memory access"),
            }
            return;
        }
        Native::Nop => return,
        Native::Zero => return set(vm, 0),
        Native::StopWord => return set(vm, code.stop_word),
        Native::Trace => {
            let t = trace(code, &vm.threads[vm.cur], false);
            let s = vm.immortal_str(t.as_bytes());
            return set(vm, s);
        }
        Native::Guard => {
            // __guard(rec, f, a): f(a), where f is a function value; the value itself is the
            // hidden last argument of the call.
            let (rec, fv, a) = (arg(0), arg(1), arg(2));
            let Some(target) = vm.ld(fv, Sz::Q8).and_then(|c| func_index(code, c)) else {
                return fault(vm, code, "invalid memory access");
            };
            call(vm, code, target, &[a, fv], dst, err, rec);
            return;
        }
        Native::Unwind => {
            let rec = arg(0);
            let th = &mut vm.threads[vm.cur];
            let Some(k) = th.frames.iter().rposition(|f| f.guard == rec) else { return };
            let fr = &th.frames[k];
            let (d, e) = (fr.dst, fr.err);
            th.frames.truncate(k);
            th.overflow = false;
            if let Some(caller) = th.frames.last_mut() {
                if let Some(d) = d {
                    caller.regs[d as usize] = 0;
                }
                if let Some(e) = e {
                    caller.regs[e as usize] = 0;
                }
            }
            let _ = vm.st(rec + 8, 1, Sz::Q8);
            return;
        }
        Native::Clone => {
            // __clone(flags, stack, ptid, entry): the new thread calls entry([stack]).
            let (stack, ptid, entry) = (arg(1), arg(2), arg(3));
            let Some(t) = vm.ld(stack, Sz::Q8) else { return fault(vm, code, "invalid memory access") };
            let Some(target) = func_index(code, entry) else { return fault(vm, code, "invalid memory access") };
            let tid = vm.next_tid;
            vm.next_tid += 1;
            let _ = vm.st32(ptid, tid as u32);
            let th = Thread::new(0, ptid);
            vm.threads.push(th);
            let me = vm.cur;
            vm.cur = vm.threads.len() - 1;
            call(vm, code, target, &[t], None, None, 0);
            vm.cur = me;
            return set(vm, tid);
        }
        Native::Typed | Native::Sized(_) => {
            // The object is that of __alloc; the type id is in the header, at p - 4.
            let (mut n, tid) = if let Native::Sized(n) = code.natives[f] { (n, arg(0) >> 32 & 0xFF_FFFF) } else { (arg(0), arg(1)) };
            // A struct has the bytes of its fields, not those of the rounded size.
            if let (Native::Sized(_), Some(s)) = (code.natives[f], code.prog.structs.get((tid as usize).wrapping_sub(FIRST_USER_TID))) {
                n = s.fields.len() as i64 * 8;
            }
            // The compiler gives a list literal the capacity of its whole block.
            if tid < 4 {
                n = lower::block_size(lower::block_class(n)) - 8;
            }
            let p = new_native(vm, code, Kind::Object, n);
            let _ = vm.st(p - 8, 1 | tid << 32 | CHECKED_CLASS << 56, Sz::Q8);
            return set(vm, p);
        }
        Native::Text => {
            // One byte more than the text, for the zero after it, and no room beyond that.
            let n = arg(0);
            let p = new_native(vm, code, Kind::Object, n.saturating_add(25));
            for (at, v) in [(0, n), (8, n), (16, p + 24)] {
                let _ = vm.st(p + at, v, Sz::Q8);
            }
            return set(vm, p);
        }
        Native::Masked(aligned) => {
            let (p, n) = (arg(0), arg(1));
            if vm.secrets && vm.secret_args.iter().any(|s| *s) {
                stop_bad(vm, code, "a secret decides the address or the length of a masked read", None);
            }
            let v = vm.masked(p, n, aligned);
            check_bad(vm, code);
            let v = v.unwrap_or_else(|e| stop_bad(vm, code, &e, None));
            // What comes from secret bytes stays secret.
            if vm.secrets && vm.shadow.as_ref().map_or(false, |sh| sh.secret((p - BASE) as usize, n as usize)) {
                let me = vm.cur;
                if let (Some(d), Some(fr)) = (dst, vm.threads[me].frames.last_mut()) {
                    fr.taint[d as usize] = true;
                }
            }
            return set(vm, v);
        }
        Native::Room => {
            let Some(n) = vm.shadow.as_ref().and_then(|s| s.blocks.get(&arg(0))).filter(|b| b.live).map(|b| b.n) else {
                let about = vm.shadow.as_ref().and_then(|s| s.blocks.get(&arg(0)));
                stop_bad(vm, code, &format!("the size of {:#x}, where no live block starts", arg(0)), about);
            };
            return set(vm, n as i64);
        }
        Native::New(kind) => {
            let p = new_native(vm, code, kind, arg(0));
            return set(vm, p);
        }
        Native::Drop(kind) => {
            let w = who(vm);
            if let Err(e) = vm.end_block(arg(0), kind, w) {
                let about = vm.shadow.as_ref().and_then(|s| s.blocks.get(&arg(0)));
                stop_bad(vm, code, &e, about);
            }
            if kind == Kind::Object {
                let live = vm.threads[vm.cur].gb + 8 * code.live_count as i64;
                let n = vm.ld(live, Sz::Q8).unwrap_or(0);
                let _ = vm.st(live, n - 1, Sz::Q8);
            }
            return;
        }
        Native::ExitThread => {
            vm.end_heap(vm.threads[vm.cur].gb);
            vm.unmap(arg(0), arg(1).max(0) as usize);
            end_thread(vm);
            return;
        }
    }
    let Some(func) = &code.funcs[f] else {
        let name = &code.prog.funcs[f].name;
        let msg = format!("the playground cannot call '{}' (a function of a system library)", name.trim_end_matches('\''));
        return trap_text(vm, code, &msg);
    };
    let th = &mut vm.threads[vm.cur];
    if th.frames.len() >= MAX_FRAMES && !th.overflow {
        th.overflow = true;
        // The function that did not fit is the first line of the trace, as in native programs.
        th.frames.push(Frame { f: f as u32, block: 0, ip: 0, regs: vec![0; func.nv as usize], dst, err, at: 0, guard, taint: vec![false; func.nv as usize] });
        return fault(vm, code, "stack overflow");
    }
    if th.frames.len() >= MAX_FRAMES + 10_000 {
        eprintln!("trap: stack overflow while reporting a stack overflow");
        let _ = std::io::stderr().flush();
        std::process::exit(2);
    }
    let mut regs = vec![0i64; func.nv as usize];
    for (p, a) in func.params.iter().zip(args) {
        regs[*p as usize] = *a;
    }
    let mut taint = Vec::new();
    if vm.secrets {
        taint = vec![false; func.nv as usize];
        for (p, a) in func.params.iter().zip(vm.secret_args.drain(..)) {
            taint[*p as usize] = a;
        }
    }
    th.frames.push(Frame { f: f as u32, block: 0, ip: 0, regs, dst, err, at: 0, guard, taint });
}

fn func_index(code: &Code, addr: i64) -> Option<usize> {
    let d = addr.checked_sub(FN_BASE)?;
    if d < 0 || d % 16 != 0 || (d / 16) as usize >= code.funcs.len() {
        return None;
    }
    Some((d / 16) as usize)
}

fn end_thread(vm: &mut Vm) {
    let th = &mut vm.threads[vm.cur];
    th.done = true;
    th.frames.clear();
    let ctid = th.ctid;
    if ctid != 0 {
        let _ = vm.st32(ctid, 0);
        wake(vm, ctid, i64::MAX);
    }
}

fn wake(vm: &mut Vm, addr: i64, n: i64) -> i64 {
    let mut k = 0;
    for t in vm.threads.iter_mut() {
        if k < n && t.wait == Some(addr) {
            t.wait = None;
            t.until = None;
            k += 1;
        }
    }
    k
}

/// Stops the running thread with a runtime error: `__trap(msg, place)`.
fn trap(vm: &mut Vm, code: &Code, msg: usize, place: usize) {
    if let Some(fr) = vm.threads[vm.cur].frames.last_mut() {
        fr.at = code.place_pos.get(&place).copied().unwrap_or(0);
    }
    let (m, p) = (code.statics[msg], code.statics[place]);
    call(vm, code, code.trap, &[m, p], None, None, 0);
}

fn trap_text(vm: &mut Vm, code: &Code, msg: &str) {
    let m = vm.immortal_str(msg.as_bytes());
    let p = vm.immortal_str(b"playground");
    call(vm, code, code.trap, &[m, p], None, None, 0);
}

/// A fault the hardware would raise: `__fault(what, sp, pc)`.
fn fault(vm: &mut Vm, code: &Code, what: &str) {
    check_bad(vm, code);
    let m = vm.immortal_str(what.as_bytes());
    call(vm, code, code.fault, &[m, 0, 0], None, None, 0);
}

#[inline]
fn val(regs: &[i64], v: Val) -> i64 {
    match v {
        Val::V(x) => regs[x as usize],
        Val::I(c) => c,
    }
}

fn addr(regs: &[i64], m: &Mem) -> i64 {
    val(regs, m.base).wrapping_add(val(regs, m.idx).wrapping_mul(m.scale as i64)).wrapping_add(m.disp as i64)
}

fn fcc(c: FCc, a: f64, b: f64) -> bool {
    match c {
        FCc::Eq => a == b,
        FCc::Ne => a != b,
        FCc::Lt => a < b,
        FCc::Le => a <= b,
        FCc::Gt => a > b,
        FCc::Ge => a >= b,
    }
}

fn f(x: i64) -> f64 {
    f64::from_bits(x as u64)
}

fn fb(x: f64) -> i64 {
    x.to_bits() as i64
}

/// System call numbers that no Linux has, for tests of the checking mode: the n bytes at p
/// become secret, or public again.
const MARK_SECRET: i64 = 9001;
const MARK_PUBLIC: i64 = 9002;

/// Answers of these are for everybody to see, although they are made from secrets.
const PUBLIC_ANSWERS: &[&str] = &["__cr_same", "same_bytes", "same_text"];

fn mark_secret(vm: &mut Vm, code: &Code, p: i64, n: i64, on: bool) {
    let i = vm.may(p, n.max(0) as usize, Use::ReadMany);
    check_bad(vm, code);
    if let (Some(i), Some(sh)) = (i, &mut vm.shadow) {
        sh.set_secret(i, n.max(0) as usize, on);
    }
    if !vm.secrets {
        vm.secrets = true;
        for fr in vm.threads.iter_mut().flat_map(|t| t.frames.iter_mut()) {
            fr.taint = vec![false; fr.regs.len()];
        }
    }
}

/// Follows secrets through the next instruction of the running thread, before it runs. A secret
/// that decides where the program goes, which address it touches, or how long a division
/// takes ends the program.
fn taint(vm: &mut Vm, code: &Code) {
    vm.secret_args.clear();
    let me = vm.cur;
    let n = vm.threads[me].frames.len();
    let fr = &vm.threads[me].frames[n - 1];
    let inst = &code.funcs[fr.f as usize].as_ref().unwrap().blocks[fr.block as usize].insts[fr.ip as usize];
    let t = |v: &Val| matches!(v, Val::V(x) if fr.taint[*x as usize]);
    let mem = |m: &Mem| t(&m.base) || t(&m.idx);
    let index = |a: i64| a.wrapping_sub(BASE) as usize;
    let size = |sz: &Sz| match sz {
        Sz::B1 => 1,
        Sz::D4 => 4,
        _ => 8,
    };
    let sh = vm.shadow.as_ref().unwrap();
    // The register that is set and whether it becomes secret; the bytes likewise.
    let mut reg: Option<(V, bool)> = None;
    let mut bytes: Option<(usize, usize, bool)> = None;
    let mut bad = "";
    match inst {
        Inst::Mov(d, a) | Inst::Un(_, d, a) => reg = Some((*d, t(a))),
        Inst::Bin(op, d, a, b) => {
            let s = t(a) || t(b);
            if s && matches!(op, BinOp::Div | BinOp::Rem | BinOp::FDiv) {
                bad = "the time of a division";
            }
            reg = Some((*d, s));
        }
        Inst::Load(d, m, sz) => {
            if mem(m) {
                bad = "the address of a read";
            }
            reg = Some((*d, sh.secret(index(addr(&fr.regs, m)), size(sz))));
        }
        Inst::Store(m, v, sz) => {
            if mem(m) {
                bad = "the address of a write";
            }
            bytes = Some((index(addr(&fr.regs, m)), size(sz), t(v)));
        }
        Inst::LoadG(d, g) => reg = Some((*d, sh.secret(index(vm.threads[me].gb + 8 * *g as i64), 8))),
        Inst::StoreG(g, v) => bytes = Some((index(vm.threads[me].gb + 8 * *g as i64), 8, t(v))),
        Inst::Static(d, _) | Inst::FnAddr(d, _) | Inst::Syscall(d, _) => reg = Some((*d, false)),
        Inst::Retain(v, _) | Inst::Release(v, _) => {
            if t(v) {
                bad = "the address of an object";
            }
        }
        Inst::Call { dst, err, f, args, .. } => {
            if matches!(f, Callee::Value(v) if t(v)) {
                bad = "which function is called";
            }
            let secret: Vec<bool> = args.iter().map(|a| t(a)).collect();
            let (dst, err) = (*dst, *err);
            vm.secret_args = secret;
            let fr = &mut vm.threads[me].frames[n - 1];
            for d in [dst, err].into_iter().flatten() {
                fr.taint[d as usize] = false;
            }
        }
        Inst::TrapIf(_, a, b, _, _) | Inst::Br(_, a, b, _, _) => {
            if t(a) || t(b) {
                bad = "a branch";
            }
        }
        Inst::Copy(d, s, k) => {
            if t(d) || t(s) || t(k) {
                bad = "the address or the length of a copy";
            }
            let (d, s, k) = (index(val(&fr.regs, *d)), index(val(&fr.regs, *s)), val(&fr.regs, *k).max(0) as usize);
            let from: Vec<bool> = (0..k).map(|i| sh.secret(s.wrapping_add(i), 1)).collect();
            let sh = vm.shadow.as_mut().unwrap();
            for (i, on) in from.into_iter().enumerate() {
                sh.set_secret(d.wrapping_add(i), 1, on);
            }
        }
        Inst::Fill(d, k, v) => {
            if t(d) || t(k) {
                bad = "the address or the length of a fill";
            }
            bytes = Some((index(val(&fr.regs, *d)), val(&fr.regs, *k).max(0) as usize, t(v)));
        }
        Inst::Jmp(_) => {}
        Inst::Ret(v, e) => {
            let public = PUBLIC_ANSWERS.contains(&code.prog.funcs[fr.f as usize].name.as_str());
            let (v, e) = (v.as_ref().map_or(false, |v| t(v)) && !public, e.as_ref().map_or(false, |e| t(e)));
            let (dst, err) = (fr.dst, fr.err);
            if n > 1 {
                let caller = &mut vm.threads[me].frames[n - 2];
                for (d, on) in [(dst, v), (err, e)] {
                    if let Some(d) = d {
                        caller.taint[d as usize] = on;
                    }
                }
            }
        }
    }
    if !bad.is_empty() {
        stop_bad(vm, code, &format!("a secret decides {}", bad), None);
    }
    if let Some((d, on)) = reg {
        vm.threads[me].frames[n - 1].taint[d as usize] = on;
    }
    if let (Some((i, k, on)), Some(sh)) = (bytes, &mut vm.shadow) {
        if i.checked_add(k).map_or(false, |e| e <= sh.map.len()) {
            sh.set_secret(i, k, on);
        }
    }
}

/// Runs the current thread for one slice. Returns when the program ends.
fn slice(vm: &mut Vm, code: &Code) -> Option<Stop> {
    let me = vm.cur;
    let mut budget = SLICE;
    let mut argv: Vec<i64> = Vec::new();
    loop {
        if vm.cur != me || vm.threads[me].done || vm.threads[me].wait.is_some() {
            return None;
        }
        budget = budget.saturating_sub(1);
        if budget == 0 {
            return None;
        }
        if vm.secrets && !vm.threads[me].frames.is_empty() {
            taint(vm, code);
        }
        let th = &mut vm.threads[me];
        let Some(fr) = th.frames.last_mut() else {
            // The entry function returned.
            return Some(Stop::Exit(0));
        };
        let func = code.funcs[fr.f as usize].as_ref().unwrap();
        let inst = &func.blocks[fr.block as usize].insts[fr.ip as usize];
        fr.ip += 1;
        let r = &mut fr.regs;
        match inst {
            Inst::Mov(d, a) => r[*d as usize] = val(r, *a),
            Inst::Bin(op, d, a, b) => {
                let (x, y) = (val(r, *a), val(r, *b));
                let v = match op {
                    BinOp::Add => x.wrapping_add(y),
                    BinOp::Sub => x.wrapping_sub(y),
                    BinOp::Mul => x.wrapping_mul(y),
                    BinOp::And => x & y,
                    BinOp::Or => x | y,
                    BinOp::Xor => x ^ y,
                    BinOp::Shl => x.wrapping_shl(y as u32 & 63),
                    BinOp::Sar => x.wrapping_shr(y as u32 & 63),
                    BinOp::Shr => ((x as u64) >> (y as u32 & 63)) as i64,
                    BinOp::Div => {
                        if y == 0 {
                            fault(vm, code, "division by zero");
                            continue;
                        }
                        x.wrapping_div(y)
                    }
                    BinOp::Rem => {
                        if y == 0 {
                            fault(vm, code, "division by zero");
                            continue;
                        }
                        x.wrapping_rem(y)
                    }
                    BinOp::MulH => ((x as i128 * y as i128) >> 64) as i64,
                    BinOp::AddO(p) | BinOp::SubO(p) | BinOp::MulO(p) => {
                        let res = match op {
                            BinOp::AddO(_) => x.checked_add(y),
                            BinOp::SubO(_) => x.checked_sub(y),
                            _ => x.checked_mul(y),
                        };
                        match res {
                            Some(v) => v,
                            None => {
                                let p = *p;
                                trap(vm, code, code.ovf_msg, p);
                                continue;
                            }
                        }
                    }
                    BinOp::Min => x.min(y),
                    BinOp::Max => x.max(y),
                    BinOp::Rol32 => (x as u32).rotate_left(y as u32 & 31) as i64,
                    BinOp::Set(c) => c.eval(x, y) as i64,
                    BinOp::FAdd => fb(f(x) + f(y)),
                    BinOp::FSub => fb(f(x) - f(y)),
                    BinOp::FMul => fb(f(x) * f(y)),
                    BinOp::FDiv => fb(f(x) / f(y)),
                    BinOp::FSet(c) => fcc(*c, f(x), f(y)) as i64,
                };
                r[*d as usize] = v;
            }
            Inst::Un(op, d, a) => {
                let x = val(r, *a);
                r[*d as usize] = match op {
                    UnOp::Neg => x.wrapping_neg(),
                    UnOp::Not => x ^ 1,
                    UnOp::FNeg => fb(-f(x)),
                    UnOp::I2F => fb(x as f64),
                    // cvttsd2si: NaN and values out of range give the "integer indefinite".
                    UnOp::F2I => {
                        let v = f(x);
                        if v.is_nan() || v >= 9.223372036854775808e18 || v < -9.223372036854775808e18 {
                            i64::MIN
                        } else {
                            v as i64
                        }
                    }
                    UnOp::Sqrt => fb(f(x).sqrt()),
                    UnOp::Sext32 => x as i32 as i64,
                };
            }
            Inst::Load(d, m, sz) => {
                let (d, a) = (*d, addr(r, m));
                match vm.ld(a, *sz) {
                    Some(v) => vm.threads[me].frames.last_mut().unwrap().regs[d as usize] = v,
                    None => fault(vm, code, "invalid memory access"),
                }
            }
            Inst::Store(m, v, sz) => {
                let (a, v) = (addr(r, m), val(r, *v));
                if vm.st(a, v, *sz).is_none() {
                    fault(vm, code, "invalid memory access");
                }
            }
            Inst::LoadG(d, g) => {
                let (d, a) = (*d, th.gb + 8 * *g as i64);
                match vm.ld(a, Sz::Q8) {
                    Some(v) => vm.threads[me].frames.last_mut().unwrap().regs[d as usize] = v,
                    None => fault(vm, code, "invalid memory access"),
                }
            }
            Inst::StoreG(g, v) => {
                let (a, v) = (th.gb + 8 * *g as i64, val(r, *v));
                if vm.st(a, v, Sz::Q8).is_none() {
                    fault(vm, code, "invalid memory access");
                }
            }
            Inst::Static(d, id) => r[*d as usize] = code.statics[*id],
            Inst::FnAddr(d, i) => r[*d as usize] = FN_BASE + 16 * *i as i64,
            Inst::Retain(v, nullable) => {
                let p = val(r, *v);
                if *nullable && p == 0 {
                    continue;
                }
                match vm.ld32(p - 8) {
                    Some(c) => {
                        let _ = vm.st32(p - 8, c.wrapping_add(1));
                    }
                    None => fault(vm, code, "invalid memory access"),
                }
            }
            Inst::Release(v, nullable) => {
                let p = val(r, *v);
                if *nullable && p == 0 {
                    continue;
                }
                match vm.ld32(p - 8) {
                    Some(c) => {
                        let c = c.wrapping_sub(1);
                        let _ = vm.st32(p - 8, c);
                        if c == 0 {
                            vm.threads[me].frames.last_mut().unwrap().at = 0;
                            call(vm, code, code.free, &[p], None, None, 0);
                        }
                    }
                    None => fault(vm, code, "invalid memory access"),
                }
            }
            Inst::Call { dst, err, f: callee, args, at } => {
                argv.clear();
                argv.extend(args.iter().map(|a| val(r, *a)));
                fr.at = *at;
                let target = match callee {
                    Callee::Func(i) => Some(*i),
                    Callee::Value(v) => func_index(code, val(r, *v)),
                };
                let (dst, err) = (*dst, *err);
                match target {
                    Some(t) => {
                        // The error register reads zero unless the callee fails.
                        if let Some(e) = err {
                            r[e as usize] = 0;
                        }
                        call(vm, code, t, &argv, dst, err, 0)
                    }
                    None => fault(vm, code, "invalid memory access"),
                }
            }
            Inst::TrapIf(cc, a, b, msg, place) => {
                if cc.eval(val(r, *a), val(r, *b)) {
                    let (m, p) = (*msg, *place);
                    trap(vm, code, m, p);
                }
            }
            Inst::Copy(d, s, n) => {
                let (d, s, n) = (val(r, *d), val(r, *s), val(r, *n));
                if n <= 0 {
                    continue;
                }
                match (vm.may(d, n as usize, Use::WriteMany), vm.may(s, n as usize, Use::ReadMany)) {
                    (Some(di), Some(si)) => {
                        let n = n as usize;
                        if di > si && di < si + n {
                            // rep movsb copies forward, one byte at a time.
                            for k in 0..n {
                                vm.mem[di + k] = vm.mem[si + k];
                            }
                        } else {
                            vm.mem.copy_within(si..si + n, di);
                        }
                    }
                    _ => fault(vm, code, "invalid memory access"),
                }
            }
            Inst::Fill(d, n, v) => {
                let (d, n, v) = (val(r, *d), val(r, *n), val(r, *v));
                if n <= 0 {
                    continue;
                }
                match vm.may(d, n as usize, Use::WriteMany) {
                    Some(di) => vm.mem[di..di + n as usize].fill(v as u8),
                    None => fault(vm, code, "invalid memory access"),
                }
            }
            Inst::Syscall(d, a) => {
                let d = *d;
                let w: [i64; 7] = [val(r, a[0]), val(r, a[1]), val(r, a[2]), val(r, a[3]), val(r, a[4]), val(r, a[5]), val(r, a[6])];
                if vm.shadow.is_some() && (w[0] == MARK_SECRET || w[0] == MARK_PUBLIC) {
                    mark_secret(vm, code, w[1], w[2], w[0] == MARK_SECRET);
                    continue;
                }
                let done = if HOST && vm.shadow.is_some() { real_syscall(vm, code, w) } else { syscall(vm, code, w) };
                check_bad(vm, code);
                match done {
                    Err(Stop::Again) => {
                        let th = &mut vm.threads[me];
                        th.blocked = true;
                        th.since.get_or_insert_with(std::time::Instant::now);
                        th.frames.last_mut().unwrap().ip -= 1;
                        return None;
                    }
                    Ok(v) => {
                        vm.threads[me].since = None;
                        if let Some(fr) = vm.threads[me].frames.last_mut() {
                            fr.regs[d as usize] = v;
                        }
                    }
                    Err(s) => return Some(s),
                }
            }
            Inst::Jmp(t) => {
                fr.block = *t as u32;
                fr.ip = 0;
            }
            Inst::Br(cc, a, b, t, e) => {
                fr.block = if cc.eval(val(r, *a), val(r, *b)) { *t } else { *e } as u32;
                fr.ip = 0;
            }
            Inst::Ret(v, e) => {
                let (v, e) = (v.map(|v| val(r, v)), e.map(|e| val(r, e)));
                let done = th.frames.pop().unwrap();
                if done.guard != 0 {
                    let _ = vm.st(done.guard + 8, 0, Sz::Q8);
                }
                let th = &mut vm.threads[me];
                match th.frames.last_mut() {
                    Some(caller) => {
                        if let (Some(d), Some(v)) = (done.dst, v) {
                            caller.regs[d as usize] = v;
                        }
                        if let (Some(d), Some(e)) = (done.err, e) {
                            caller.regs[d as usize] = e;
                        }
                    }
                    None => {
                        if me == 0 {
                            return Some(Stop::Exit(0));
                        }
                        end_thread(vm);
                        return None;
                    }
                }
            }
        }
    }
}

const ENOENT: i64 = -2;
const EBADF: i64 = -9;
const EAGAIN: i64 = -11;
const ENOMEM: i64 = -12;
const EFAULT: i64 = -14;
const EEXIST: i64 = -17;
const ENOTDIR: i64 = -20;
const EISDIR: i64 = -21;
const EINVAL: i64 = -22;
const ENOTTY: i64 = -25;
const ENOSYS: i64 = -38;
const EAFNOSUPPORT: i64 = -97;

/// Answers a Linux system call: [number, six arguments].
fn syscall(vm: &mut Vm, code: &Code, w: [i64; 7]) -> Result<i64, Stop> {
    let _ = code;
    let a = &w[1..];
    Ok(match w[0] {
        // read
        0 => sys_read(vm, a[0], a[1], a[2], None),
        // write
        1 => sys_write(vm, a[0], a[1], a[2], None),
        // pread64, pwrite64
        17 => sys_read(vm, a[0], a[1], a[2], Some(a[3])),
        18 => sys_write(vm, a[0], a[1], a[2], Some(a[3])),
        // open
        2 => sys_open(vm, a[0], a[1]),
        // close
        3 => {
            let fd = a[0] as usize;
            match vm.vfs.fds.get_mut(fd) {
                Some(f @ Some(_)) => {
                    *f = None;
                    vm.locks.retain(|_, h| *h != a[0]);
                    0
                }
                _ => EBADF,
            }
        }
        // fstat
        5 => sys_fstat(vm, a[0], a[1]),
        // lseek
        8 => {
            let (fd, off, whence) = (a[0] as usize, a[1], a[2]);
            let len = match vm.vfs.fds.get(fd) {
                Some(Some(OpenFile::File { path, .. })) => vm.vfs.files.get(path).map_or(0, |f| f.0.len()) as i64,
                Some(Some(_)) => return Ok(-29),
                _ => return Ok(EBADF),
            };
            let Some(Some(OpenFile::File { pos, .. })) = vm.vfs.fds.get_mut(fd) else { return Ok(EBADF) };
            let new = match whence {
                0 => off,
                1 => *pos as i64 + off,
                2 => len + off,
                _ => return Ok(EINVAL),
            };
            if new < 0 {
                return Ok(EINVAL);
            }
            *pos = new as usize;
            new
        }
        // mmap: anonymous memory only
        9 => {
            if a[4] != -1 {
                return Ok(ENOSYS);
            }
            match vm.map(a[1].max(0) as usize) {
                Some(p) => p,
                None => ENOMEM,
            }
        }
        // munmap: whole regions only, kept for the next mmap of that size
        11 => {
            vm.unmap(a[0], a[1].max(0) as usize);
            0
        }
        // mprotect, madvise
        10 | 28 => 0,
        // rt_sigaction, rt_sigprocmask, sigaltstack: no signals reach the program
        13 | 14 | 131 => 0,
        // ioctl: no terminal
        16 => ENOTTY,
        // nanosleep
        35 => {
            let (s, ns) = (vm.ld(a[0], Sz::Q8).unwrap_or(0), vm.ld(a[0] + 8, Sz::Q8).unwrap_or(0));
            if s > 0 || ns > 0 {
                let _ = std::io::stdout().flush();
                std::thread::sleep(std::time::Duration::new(s.max(0) as u64, ns.clamp(0, 999_999_999) as u32));
            }
            0
        }
        // getpid
        39 => 1,
        // socket and the rest of the network
        41 => EAFNOSUPPORT,
        // fork, vfork, execve, pipe2, kill
        57 | 58 | 59 | 293 => ENOSYS,
        62 => 0,
        // exit, exit_group
        60 | 231 => {
            let _ = std::io::stdout().flush();
            let _ = std::io::stderr().flush();
            return Err(Stop::Exit(a[0] as i32));
        }
        // flock: LOCK_EX and LOCK_UN, between descriptors of this program
        73 => {
            let Some(Some(OpenFile::File { path, .. })) = vm.vfs.fds.get(a[0] as usize) else { return Ok(EBADF) };
            let path = path.clone();
            if a[1] & 8 != 0 {
                vm.locks.retain(|_, h| *h != a[0]);
                return Ok(0);
            }
            match vm.locks.get(&path) {
                Some(h) if *h != a[0] => EAGAIN,
                _ => {
                    vm.locks.insert(path, a[0]);
                    0
                }
            }
        }
        // fsync, fdatasync, chmod
        74 | 75 | 90 => 0,
        // ftruncate
        77 => {
            let fd = a[0] as usize;
            let Some(Some(OpenFile::File { path, .. })) = vm.vfs.fds.get(fd) else { return Ok(EBADF) };
            let path = path.clone();
            let t = now_unix().0;
            if let Some(file) = vm.vfs.files.get_mut(&path) {
                file.0.resize(a[1].max(0) as usize, 0);
                file.1 = t;
            }
            0
        }
        // getcwd
        79 => {
            let s = b"/home/lychee\0";
            if a[1] < s.len() as i64 {
                return Ok(-34);
            }
            match vm.may(a[0], s.len(), Use::WriteMany) {
                Some(i) => {
                    vm.mem[i..i + s.len()].copy_from_slice(s);
                    s.len() as i64
                }
                None => EFAULT,
            }
        }
        // rename
        82 => {
            let (Some(from), Some(to)) = (vm.cstr(a[0]), vm.cstr(a[1])) else { return Ok(EFAULT) };
            let (from, to) = (Vfs::resolve(&from), Vfs::resolve(&to));
            match vm.vfs.files.remove(&from) {
                Some(f) => {
                    vm.vfs.files.insert(to, f);
                    0
                }
                None => ENOENT,
            }
        }
        // mkdir
        83 => {
            let Some(p) = vm.cstr(a[0]) else { return Ok(EFAULT) };
            let p = Vfs::resolve(&p);
            if vm.vfs.dirs.contains(&p) || vm.vfs.files.contains_key(&p) {
                EEXIST
            } else if !vm.vfs.dirs.contains(&Vfs::parent(&p)) {
                ENOENT
            } else {
                vm.vfs.dirs.insert(p);
                0
            }
        }
        // rmdir
        84 => {
            let Some(p) = vm.cstr(a[0]) else { return Ok(EFAULT) };
            let p = Vfs::resolve(&p);
            if vm.vfs.dirs.remove(&p) {
                0
            } else {
                ENOENT
            }
        }
        // unlink
        87 => {
            let Some(p) = vm.cstr(a[0]) else { return Ok(EFAULT) };
            let p = Vfs::resolve(&p);
            if vm.vfs.dirs.contains(&p) {
                EISDIR
            } else if vm.vfs.files.remove(&p).is_some() {
                0
            } else {
                ENOENT
            }
        }
        // readlink
        89 => ENOENT,
        // setpgid, prctl
        109 | 157 => 0,
        // arch_prctl
        158 => 0,
        // futex
        202 => {
            let (p, op, v) = (a[0], a[1] & 127, a[2]);
            match op {
                0 | 9 => {
                    let Some(cur) = vm.ld32(p) else { return Ok(EFAULT) };
                    if cur != v as u32 {
                        EAGAIN
                    } else {
                        let mut until = None;
                        if a[3] != 0 {
                            let (Some(s), Some(ns)) = (vm.ld(a[3], Sz::Q8), vm.ld(a[3] + 8, Sz::Q8)) else { return Ok(EFAULT) };
                            let span = std::time::Duration::new(s.max(0) as u64, ns.clamp(0, 999_999_999) as u32);
                            until = std::time::Instant::now().checked_add(span);
                        }
                        let th = &mut vm.threads[vm.cur];
                        th.wait = Some(p);
                        th.until = until;
                        0
                    }
                }
                1 | 10 => wake(vm, p, a[2]),
                _ => ENOSYS,
            }
        }
        // getdents64
        217 => sys_getdents(vm, a[0], a[1], a[2]),
        // clock_gettime
        228 => {
            let (s, ns) = if a[0] == 0 {
                now_unix()
            } else {
                let d = vm.start.elapsed();
                (d.as_secs() as i64 + 1, d.subsec_nanos() as i64)
            };
            if vm.st(a[1], s, Sz::Q8).is_none() || vm.st(a[1] + 8, ns, Sz::Q8).is_none() {
                return Ok(EFAULT);
            }
            0
        }
        // getrandom
        318 => {
            let (p, n) = (a[0], a[1].max(0));
            let Some(i) = vm.may(p, n as usize, Use::WriteMany) else { return Ok(EFAULT) };
            for k in 0..n as usize {
                let b = vm.random() as u8;
                vm.mem[i + k] = b;
            }
            n
        }
        _ => ENOSYS,
    })
}

#[cfg(not(all(target_os = "linux", target_arch = "x86_64")))]
fn real_syscall(vm: &mut Vm, code: &Code, w: [i64; 7]) -> Result<i64, Stop> {
    syscall(vm, code, w)
}

/// Makes a system call of the program for real, in the checking mode. Every buffer the kernel
/// reads or fills is checked first, and its address in the program becomes the real one.
#[cfg(all(target_os = "linux", target_arch = "x86_64"))]
fn real_syscall(vm: &mut Vm, code: &Code, w: [i64; 7]) -> Result<i64, Stop> {
    use crate::host::{self, sys};
    let n = w[0];
    let mut a = [w[1], w[2], w[3], w[4], w[5], w[6]];
    if host::asked_to_stop() {
        let _ = vm.st(code.stop_word, 1, Sz::Q8);
    }
    // Whether the call has waited for as long as it may; -1 is for ever.
    let late = |vm: &Vm, ms: i64| ms >= 0 && vm.threads[vm.cur].since.map_or(ms == 0, |s| s.elapsed().as_millis() as i64 >= ms);
    macro_rules! ptr {
        ($k:expr, $n:expr, $how:expr) => {{
            let size: i64 = $n;
            let Some(i) = (if size < 0 { None } else { vm.may(a[$k], size as usize, $how) }) else { return Ok(EFAULT) };
            a[$k] = unsafe { vm.mem.as_mut_ptr().add(i) } as i64;
        }};
    }
    macro_rules! text {
        ($k:expr) => {{
            if vm.cstr(a[$k]).is_none() {
                return Ok(EFAULT);
            }
            a[$k] = unsafe { vm.mem.as_mut_ptr().add((a[$k] - BASE) as usize) } as i64;
        }};
    }
    // Waiting for a descriptor, up to the limit of its socket.
    macro_rules! wait_fd {
        ($write:expr) => {
            if !host::ready(a[0], $write) {
                if late(vm, vm.limits.get(&(a[0], $write)).copied().unwrap_or(-1)) {
                    return Ok(EAGAIN);
                }
                return Err(Stop::Again);
            }
        };
    }
    match n {
        // Memory, threads and signal stacks belong to the interpreter.
        9 | 10 | 11 | 14 | 28 | 131 | 158 | 202 => return syscall(vm, code, w),
        // rt_sigaction: the stop signals are caught for the program, the rest left alone
        13 => {
            if a[1] != 0 && vm.may(a[1], 32, Use::ReadMany).is_some() && matches!(a[0], 1 | 2 | 15) {
                host::catch(a[0]);
            }
            if a[2] != 0 {
                if let Some(i) = vm.may(a[2], 32, Use::WriteMany) {
                    vm.mem[i..i + 32].fill(0);
                }
            }
            return Ok(0);
        }
        60 | 231 => return Err(Stop::Exit(a[0] as i32)),
        // read, recvfrom
        0 | 45 => {
            ptr!(1, a[2], Use::WriteMany);
            wait_fd!(false);
        }
        // write, sendto
        1 | 44 => {
            ptr!(1, a[2], Use::ReadMany);
            wait_fd!(true);
        }
        // accept, accept4
        43 | 288 => wait_fd!(false),
        17 => ptr!(1, a[2], Use::WriteMany),
        18 => ptr!(1, a[2], Use::ReadMany),
        // open, mkdir, rmdir, unlink, chmod
        2 | 83 | 84 | 87 | 90 => text!(0),
        82 => {
            text!(0);
            text!(1);
        }
        89 => {
            // The executable is the interpreter: exe_path gives a script that runs the program.
            if vm.cstr(a[0]).as_deref() == Some("/proc/self/exe") {
                use std::os::unix::fs::PermissionsExt;
                // A program started by itself has the script of the first, so that both see one path.
                let first = std::env::var("LYCHEE_SELF").ok().filter(|p| vm.script.is_none() && std::path::Path::new(p).is_file());
                if vm.script.is_none() && first.is_none() {
                    let p = std::env::temp_dir().join(format!("lychee-check-{}", std::process::id())).to_string_lossy().to_string();
                    let made = std::fs::write(&p, format!("#!/bin/sh\nexec {} \"$@\"\n", vm.again));
                    if made.and_then(|_| std::fs::set_permissions(&p, std::fs::Permissions::from_mode(0o755))).is_err() {
                        return Ok(ENOENT);
                    }
                    vm.script = Some(p);
                }
                let p = first.or(vm.script.clone()).unwrap().into_bytes();
                let len = p.len().min(a[2].max(0) as usize);
                let Some(i) = vm.may(a[1], len, Use::WriteMany) else { return Ok(EFAULT) };
                vm.mem[i..i + len].copy_from_slice(&p[..len]);
                return Ok(len as i64);
            }
            text!(0);
            ptr!(1, a[2], Use::WriteMany);
        }
        5 => ptr!(1, 144, Use::WriteMany),
        // stat, lstat, access
        4 | 6 => {
            text!(0);
            ptr!(1, 144, Use::WriteMany);
        }
        21 => text!(0),
        16 => ptr!(2, 60, Use::WriteMany),
        // connect, bind
        42 | 49 => ptr!(1, a[2], Use::ReadMany),
        // setsockopt; SO_RCVTIMEO and SO_SNDTIMEO are kept here, since no call waits in the kernel
        54 => {
            if a[1] == 1 && (a[2] == 20 || a[2] == 21) {
                let ms = vm.ld(a[3], Sz::Q8).unwrap_or(0) * 1000 + vm.ld(a[3] + 8, Sz::Q8).unwrap_or(0) / 1000;
                vm.limits.insert((a[0], a[2] == 21), if ms == 0 { -1 } else { ms });
            }
            ptr!(3, a[4], Use::ReadMany);
        }
        // getsockname, getpeername
        51 | 52 => {
            let len = vm.ld32(a[2]).unwrap_or(0) as i64;
            ptr!(1, len, Use::WriteMany);
            ptr!(2, 4, Use::WriteMany);
        }
        55 => {
            let len = vm.ld32(a[4]).unwrap_or(0) as i64;
            ptr!(3, len, Use::WriteMany);
            ptr!(4, 4, Use::WriteMany);
        }
        3 => {
            vm.limits.remove(&(a[0], false));
            vm.limits.remove(&(a[0], true));
        }
        // poll, epoll_wait
        7 | 232 => {
            let k = if n == 7 { 2 } else { 3 };
            if n == 7 {
                ptr!(0, a[1] * 8, Use::WriteMany);
            } else {
                ptr!(1, a[2] * 12, Use::WriteMany);
            }
            let ms = std::mem::replace(&mut a[k], 0);
            let r = sys(n, a);
            if r != 0 || late(vm, ms) {
                return Ok(r);
            }
            return Err(Stop::Again);
        }
        233 => ptr!(3, 12, Use::ReadMany),
        // nanosleep
        35 => {
            let ms = vm.ld(a[0], Sz::Q8).unwrap_or(0) * 1000 + vm.ld(a[0] + 8, Sz::Q8).unwrap_or(0) / 1_000_000;
            return if late(vm, ms) { Ok(0) } else { Err(Stop::Again) };
        }
        // wait4: WNOHANG
        61 => {
            if a[1] != 0 {
                ptr!(1, 4, Use::WriteMany);
            }
            let waits = a[2] & 1 == 0;
            a[2] |= 1;
            let r = sys(n, a);
            return if r == 0 && waits { Err(Stop::Again) } else { Ok(r) };
        }
        // fork: only the thread that calls it goes on in the child
        57 => {
            let r = sys(n, a);
            if r == 0 {
                vm.script = None;
                let me = vm.cur;
                for (k, t) in vm.threads.iter_mut().enumerate() {
                    t.done |= k != me;
                }
            }
            return Ok(r);
        }
        // execve: the two arrays of addresses are made again with the real ones
        59 => {
            text!(0);
            let mut lists: [Vec<i64>; 2] = [Vec::new(), Vec::new()];
            for (k, list) in lists.iter_mut().enumerate() {
                let mut at = a[1 + k];
                loop {
                    let Some(p) = vm.ld(at, Sz::Q8) else { return Ok(EFAULT) };
                    if p == 0 {
                        break;
                    }
                    if vm.cstr(p).is_none() {
                        return Ok(EFAULT);
                    }
                    list.push(unsafe { vm.mem.as_ptr().add((p - BASE) as usize) } as i64);
                    at += 8;
                }
                list.push(0);
            }
            a[1] = lists[0].as_ptr() as i64;
            a[2] = lists[1].as_ptr() as i64;
            return Ok(sys(n, a));
        }
        293 => ptr!(0, 8, Use::WriteMany),
        // socketpair, for tests/fuzz/parsers.lych
        53 => ptr!(3, 8, Use::WriteMany),
        79 => ptr!(0, a[1], Use::WriteMany),
        // sched_getaffinity: two processors, so that servers start two workers
        204 => {
            let _ = vm.st(a[2], 3, Sz::Q8);
            return Ok(8);
        }
        217 => ptr!(1, a[2], Use::WriteMany),
        228 => ptr!(1, 16, Use::WriteMany),
        302 => {
            if a[2] != 0 {
                ptr!(2, 16, Use::ReadMany);
            }
            if a[3] != 0 {
                ptr!(3, 16, Use::WriteMany);
            }
        }
        318 => ptr!(0, a[1], Use::WriteMany),
        // No addresses: lseek, dup2, getpid, socket, shutdown, listen, kill, fcntl, flock, fsync,
        // fdatasync, ftruncate, setpgid, prctl, epoll_create1
        8 | 33 | 39 | 41 | 48 | 50 | 62 | 72 | 73 | 74 | 75 | 77 | 109 | 157 | 291 => {}
        _ => {
            eprintln!("memory check: system call {} is not known to src/interp.rs", n);
            return Err(Stop::Exit(BAD_ACCESS));
        }
    }
    Ok(sys(n, a))
}

fn sys_read(vm: &mut Vm, fd: i64, p: i64, n: i64, at: Option<i64>) -> i64 {
    if n < 0 {
        return EINVAL;
    }
    let Some(i) = vm.may(p, n as usize, Use::WriteMany) else { return EFAULT };
    let n = n as usize;
    match vm.vfs.fds.get_mut(fd as usize) {
        Some(Some(OpenFile::Std(0))) => {
            if vm.stdin_done {
                return 0;
            }
            let _ = std::io::stdout().flush();
            match std::io::stdin().read(&mut vm.mem[i..i + n]) {
                Ok(0) => {
                    vm.stdin_done = true;
                    0
                }
                Ok(k) => k as i64,
                Err(_) => 0,
            }
        }
        Some(Some(OpenFile::File { path, pos, .. })) => {
            let Some(file) = vm.vfs.files.get(path.as_str()) else { return EBADF };
            let from = at.map_or(*pos, |a| a.max(0) as usize);
            let k = file.0.len().saturating_sub(from).min(n);
            vm.mem[i..i + k].copy_from_slice(&file.0[from..from + k]);
            if at.is_none() {
                *pos += k;
            }
            k as i64
        }
        Some(Some(OpenFile::Dir { .. })) => EISDIR,
        _ => EBADF,
    }
}

fn sys_write(vm: &mut Vm, fd: i64, p: i64, n: i64, at: Option<i64>) -> i64 {
    let Some(bytes) = vm.bytes(p, n).map(|b| b.to_vec()) else { return EFAULT };
    let bytes = &bytes[..];
    match vm.vfs.fds.get_mut(fd as usize) {
        Some(Some(OpenFile::Std(1))) => {
            let mut o = std::io::stdout().lock();
            let _ = o.write_all(bytes);
            let _ = o.flush();
            n
        }
        Some(Some(OpenFile::Std(2))) => {
            let _ = std::io::stdout().flush();
            let mut o = std::io::stderr().lock();
            let _ = o.write_all(bytes);
            let _ = o.flush();
            n
        }
        Some(Some(OpenFile::File { path, pos, append })) => {
            let Some(file) = vm.vfs.files.get_mut(path.as_str()) else { return EBADF };
            let from = match at {
                Some(a) => a.max(0) as usize,
                None if *append => file.0.len(),
                None => *pos,
            };
            if file.0.len() < from + bytes.len() {
                file.0.resize(from + bytes.len(), 0);
            }
            file.0[from..from + bytes.len()].copy_from_slice(bytes);
            file.1 = now_unix().0;
            if at.is_none() {
                *pos = from + bytes.len();
            }
            n
        }
        Some(Some(_)) => EBADF,
        _ => EBADF,
    }
}

fn sys_open(vm: &mut Vm, p: i64, flags: i64) -> i64 {
    let Some(path) = vm.cstr(p) else { return EFAULT };
    let path = Vfs::resolve(&path);
    let write = flags & 3 != 0;
    if vm.vfs.dirs.contains(&path) {
        if write {
            return EISDIR;
        }
        return vm.vfs.add_fd(OpenFile::Dir { path, listed: false });
    }
    if flags & 65536 != 0 {
        return if vm.vfs.files.contains_key(&path) { ENOTDIR } else { ENOENT };
    }
    let t = now_unix().0;
    match vm.vfs.files.get_mut(&path) {
        Some(f) => {
            if flags & 128 != 0 && flags & 64 != 0 {
                return EEXIST;
            }
            if flags & 512 != 0 && write {
                f.0.clear();
                f.1 = t;
            }
        }
        None => {
            if flags & 64 == 0 {
                return ENOENT;
            }
            if !vm.vfs.dirs.contains(&Vfs::parent(&path)) {
                return ENOENT;
            }
            vm.vfs.files.insert(path.clone(), (Vec::new(), t));
        }
    }
    vm.vfs.add_fd(OpenFile::File { path, pos: 0, append: flags & 1024 != 0 })
}

fn sys_fstat(vm: &mut Vm, fd: i64, st: i64) -> i64 {
    let (mode, size, mtime): (i64, i64, i64) = match vm.vfs.fds.get(fd as usize) {
        Some(Some(OpenFile::Std(_))) => (0o020620, 0, 0),
        Some(Some(OpenFile::Dir { .. })) => (0o040755, 4096, 0),
        Some(Some(OpenFile::File { path, .. })) => match vm.vfs.files.get(path) {
            Some(f) => (0o100644, f.0.len() as i64, f.1),
            None => return EBADF,
        },
        _ => return EBADF,
    };
    let Some(i) = vm.may(st, 144, Use::WriteMany) else { return EFAULT };
    vm.mem[i..i + 144].fill(0);
    let _ = vm.st32(st + 24, mode as u32);
    let _ = vm.st(st + 48, size, Sz::Q8);
    let _ = vm.st(st + 88, mtime, Sz::Q8);
    0
}

fn sys_getdents(vm: &mut Vm, fd: i64, p: i64, n: i64) -> i64 {
    let Some(Some(OpenFile::Dir { path, listed })) = vm.vfs.fds.get_mut(fd as usize) else { return ENOTDIR };
    if *listed {
        return 0;
    }
    *listed = true;
    let dir = path.clone();
    let prefix = if dir == "/" { "/".to_string() } else { format!("{}/", dir) };
    let mut names: Vec<(String, u8)> = Vec::new();
    for f in vm.vfs.files.keys() {
        if let Some(rest) = f.strip_prefix(&prefix) {
            if !rest.contains('/') {
                names.push((rest.to_string(), 8));
            }
        }
    }
    for d in vm.vfs.dirs.iter() {
        if let Some(rest) = d.strip_prefix(&prefix) {
            if !rest.is_empty() && !rest.contains('/') {
                names.push((rest.to_string(), 4));
            }
        }
    }
    names.sort();
    let mut out = Vec::new();
    for (k, (name, kind)) in names.iter().enumerate() {
        let len = (19 + name.len() + 1 + 7) & !7;
        let mut rec = vec![0u8; len];
        rec[0..8].copy_from_slice(&(k as u64 + 1).to_le_bytes());
        rec[8..16].copy_from_slice(&(k as u64 + 1).to_le_bytes());
        rec[16..18].copy_from_slice(&(len as u16).to_le_bytes());
        rec[18] = *kind;
        rec[19..19 + name.len()].copy_from_slice(name.as_bytes());
        out.extend(rec);
    }
    if out.len() as i64 > n {
        return EINVAL;
    }
    let Some(i) = vm.may(p, out.len(), Use::WriteMany) else { return EFAULT };
    vm.mem[i..i + out.len()].copy_from_slice(&out);
    out.len() as i64
}
