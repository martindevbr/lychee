//! IR to x86-64 machine code, the same for Windows and Linux.
//!
//! Calling convention between Lychee functions: the first four arguments travel in
//! rcx, rdx, r8 and r9, the rest in the caller's frame at [rsp + 8 * n] as seen by
//! the caller. The result comes back in rax and the error of a fallible function in
//! rdx (zero means success). rbx, rbp, rsi, rdi and r12 to r15 are preserved by the
//! callee. rsp is a multiple of 16 at every call. DLL functions are called the same
//! way, with the 32 bytes of home space the Windows convention asks for.
//!
//! A function addresses its frame from rsp, which does not move after the prologue.
//! r10 and r11 never hold a value across instructions: the emitter uses them to load
//! spilled operands and to shuffle registers.

use crate::ast::{Program, Type};
use crate::ir::{self, BinOp, Callee, Cc, FCc, Inst, Mem, Sz, UnOp, Val, V};
use crate::lower::{self, counted, Cx, StaticObj, Statics, FIRST_USER_TID};
use crate::opt;
use crate::pe::Target;
use crate::regalloc::{self, Alloc, Loc, ARG_REGS, CALLEE_ORDER, R10, R11, R8, R9, RAX, RCX, RDI, RDX, RSI, RSP};
use std::collections::HashMap;

pub struct Output {
    pub code: Vec<u8>,
    pub data: Vec<u8>,
    pub fixups: Vec<(usize, Target)>,
    /// Words of the data section that hold the address of another place in it, as offsets:
    /// where the word is, and where it points. The file writers fill them in.
    pub data_ptrs: Vec<(usize, usize)>,
    /// Words of the data section that hold the address of code: where the word is, and the
    /// offset of the code. The static objects of named functions used as values.
    pub code_ptrs: Vec<(usize, usize)>,
    pub imports: Vec<(String, String)>,
}

/// Count of a static object: large enough never to reach zero.
const IMMORTAL: u32 = 0x4000_0000;

/// Scratch registers of the emitter.
const S0: u8 = R10;
const S1: u8 = R11;

fn fits32(v: i64) -> bool {
    v >= i32::MIN as i64 && v <= i32::MAX as i64
}

fn cc_code(cc: Cc) -> u8 {
    match cc {
        Cc::Eq => 0x4,
        Cc::Ne => 0x5,
        Cc::Lt => 0xC,
        Cc::Ge => 0xD,
        Cc::Le => 0xE,
        Cc::Gt => 0xF,
        Cc::Ult => 0x2,
        Cc::Uge => 0x3,
        Cc::Ule => 0x6,
        Cc::Ugt => 0x7,
    }
}

// ---- assembler ----

struct Jump {
    /// Offset of the displacement.
    at: u32,
    label: u32,
    short: bool,
}

#[derive(Default)]
struct Asm {
    code: Vec<u8>,
    /// Offset of each label, once bound.
    labels: Vec<u32>,
    jumps: Vec<Jump>,
    /// Which jumps, in order of emission, may use the two-byte form. Empty on the first pass.
    short: Vec<bool>,
    data_fix: Vec<(u32, usize)>,
    iat_fix: Vec<(u32, usize)>,
    call_fix: Vec<(u32, usize)>,
    /// Offsets where padding to a 16-byte boundary was inserted before a loop.
    aligns: Vec<u32>,
    /// Calls: offset of the return address, packed source place, and words pushed below the
    /// frame at that call (by a release stub).
    sites: Vec<(u32, u32, u8)>,
    /// The prologue: offset after each instruction that moves rsp, and the bytes between
    /// rsp and the return address from there on.
    bounds: Vec<(u32, u32)>,
}

impl Asm {
    fn b(&mut self, x: u8) {
        self.code.push(x);
    }
    fn d32(&mut self, v: i32) {
        self.code.extend_from_slice(&v.to_le_bytes());
    }

    fn rex(&mut self, w: bool, reg: u8, idx: u8, rm: u8, force: bool) {
        let r = (w as u8) << 3 | (reg >> 3) << 2 | (idx >> 3) << 1 | (rm >> 3);
        if r != 0 || force {
            self.b(0x40 | r);
        }
    }

    /// An instruction with two register operands.
    fn rr(&mut self, w: bool, op: &[u8], reg: u8, rm: u8) {
        self.rex(w, reg, 0, rm, false);
        self.code.extend_from_slice(op);
        self.b(0xC0 | (reg & 7) << 3 | (rm & 7));
    }

    /// The same for byte registers, where sil, dil and bpl need a prefix to be named.
    fn rr8(&mut self, op: &[u8], reg: u8, rm: u8) {
        self.rex(false, reg, 0, rm, (4..8).contains(&reg) || (4..8).contains(&rm));
        self.code.extend_from_slice(op);
        self.b(0xC0 | (reg & 7) << 3 | (rm & 7));
    }

    /// An instruction with a register and a memory operand `[base + idx * scale + disp]`.
    fn rm(&mut self, w: bool, op: &[u8], reg: u8, base: u8, idx: Option<(u8, u8)>, disp: i32) {
        self.rmf(w, false, op, reg, base, idx, disp);
    }

    fn rmf(&mut self, w: bool, force: bool, op: &[u8], reg: u8, base: u8, idx: Option<(u8, u8)>, disp: i32) {
        self.rex(w, reg, idx.map_or(0, |i| i.0), base, force);
        self.code.extend_from_slice(op);
        let sib = idx.is_some() || base & 7 == 4;
        let md = if disp == 0 && base & 7 != 5 {
            0
        } else if (-128..=127).contains(&disp) {
            1
        } else {
            2
        };
        self.b(md << 6 | (reg & 7) << 3 | if sib { 4 } else { base & 7 });
        if sib {
            let (ix, sc) = match idx {
                Some((i, s)) => (i & 7, s.trailing_zeros() as u8),
                None => (4, 0),
            };
            self.b(sc << 6 | ix << 3 | (base & 7));
        }
        match md {
            1 => self.b(disp as u8),
            2 => self.d32(disp),
            _ => {}
        }
    }

    /// An instruction with a register and an operand relative to rip. Returns the offset of
    /// the displacement, which must be the last four bytes of the instruction.
    fn rip(&mut self, op: u8, reg: u8) -> u32 {
        self.rex(true, reg, 0, 0, false);
        self.b(op);
        self.b((reg & 7) << 3 | 5);
        self.d32(0);
        self.code.len() as u32 - 4
    }

    fn mov_rr(&mut self, d: u8, s: u8) {
        if d != s {
            self.rr(true, &[0x8B], d, s);
        }
    }
    fn load(&mut self, d: u8, base: u8, disp: i32) {
        self.rm(true, &[0x8B], d, base, None, disp);
    }
    fn store(&mut self, base: u8, disp: i32, s: u8) {
        self.rm(true, &[0x89], s, base, None, disp);
    }
    fn mov_ri(&mut self, d: u8, v: i64) {
        if v == 0 {
            self.rr(false, &[0x31], d, d);
        } else if v > 0 && v <= u32::MAX as i64 {
            self.rex(false, 0, 0, d, false);
            self.b(0xB8 | (d & 7));
            self.d32(v as u32 as i32);
        } else if fits32(v) {
            self.rex(true, 0, 0, d, false);
            self.b(0xC7);
            self.b(0xC0 | (d & 7));
            self.d32(v as i32);
        } else {
            self.rex(true, 0, 0, d, false);
            self.b(0xB8 | (d & 7));
            self.code.extend_from_slice(&v.to_le_bytes());
        }
    }

    /// `op d, s` for add (01), or (09), and (21), sub (29), xor (31), cmp (39), test (85).
    fn alu(&mut self, op: u8, d: u8, s: u8) {
        self.rr(true, &[op], s, d);
    }
    /// `op d, imm` by extension digit: add 0, or 1, and 4, sub 5, xor 6, cmp 7.
    fn alu_i(&mut self, ext: u8, d: u8, v: i32) {
        self.rex(true, 0, 0, d, false);
        if (-128..=127).contains(&v) {
            self.b(0x83);
            self.b(0xC0 | ext << 3 | (d & 7));
            self.b(v as u8);
        } else {
            self.b(0x81);
            self.b(0xC0 | ext << 3 | (d & 7));
            self.d32(v);
        }
    }
    fn add_i(&mut self, d: u8, v: i32) {
        match v {
            0 => {}
            1 => self.rr(true, &[0xFF], 0, d),
            -1 => self.rr(true, &[0xFF], 1, d),
            _ => self.alu_i(0, d, v),
        }
    }
    fn lea(&mut self, d: u8, base: u8, idx: Option<(u8, u8)>, disp: i32) {
        self.rm(true, &[0x8D], d, base, idx, disp);
    }
    /// Shift by a constant, by extension digit: shl 4, shr 5, sar 7.
    fn shift_i(&mut self, ext: u8, d: u8, n: u8) {
        if n != 0 {
            self.rr(true, &[0xC1], ext, d);
            self.b(n);
        }
    }
    fn push(&mut self, r: u8) {
        self.rex(false, 0, 0, r, false);
        self.b(0x50 | (r & 7));
    }
    fn pop(&mut self, r: u8) {
        self.rex(false, 0, 0, r, false);
        self.b(0x58 | (r & 7));
    }
    /// movq xmm, r64
    fn movq_xr(&mut self, x: u8, r: u8) {
        self.b(0x66);
        self.rr(true, &[0x0F, 0x6E], x, r);
    }
    /// movq r64, xmm
    fn movq_rx(&mut self, r: u8, x: u8) {
        self.b(0x66);
        self.rr(true, &[0x0F, 0x7E], x, r);
    }
    /// A scalar double instruction between xmm registers.
    fn sse(&mut self, prefix: u8, op: u8, x: u8, y: u8) {
        self.b(prefix);
        self.rr(false, &[0x0F, op], x, y);
    }
    /// movaps between xmm registers.
    fn movaps(&mut self, d: u8, s: u8) {
        if d != s {
            self.rr(false, &[0x0F, 0x28], d, s);
        }
    }
    /// movsd xmm, [base + idx * scale + disp]
    fn load_x(&mut self, x: u8, base: u8, idx: Option<(u8, u8)>, disp: i32) {
        self.b(0xF2);
        self.rm(false, &[0x0F, 0x10], x, base, idx, disp);
    }
    /// movsd [base + idx * scale + disp], xmm
    fn store_x(&mut self, x: u8, base: u8, idx: Option<(u8, u8)>, disp: i32) {
        self.b(0xF2);
        self.rm(false, &[0x0F, 0x11], x, base, idx, disp);
    }

    fn label(&mut self) -> u32 {
        self.labels.push(u32::MAX);
        self.labels.len() as u32 - 1
    }
    fn bind(&mut self, l: u32) {
        self.labels[l as usize] = self.code.len() as u32;
    }
    fn jump(&mut self, long: &[u8], short_op: u8, l: u32) {
        let short = self.short.get(self.jumps.len()).copied().unwrap_or(false);
        if short {
            self.b(short_op);
            self.b(0);
        } else {
            self.code.extend_from_slice(long);
            self.d32(0);
        }
        let at = self.code.len() as u32 - if short { 1 } else { 4 };
        self.jumps.push(Jump { at, label: l, short });
    }
    fn jmp(&mut self, l: u32) {
        self.jump(&[0xE9], 0xEB, l);
    }
    fn jcc(&mut self, cc: Cc, l: u32) {
        let c = cc_code(cc);
        self.jump(&[0x0F, 0x80 | c], 0x70 | c, l);
    }

    fn distance(&self, j: &Jump) -> i64 {
        self.labels[j.label as usize] as i64 - (j.at as i64 + if j.short { 1 } else { 4 })
    }

    /// Jumps that reach their target in one signed byte. Decided on a first pass where every
    /// jump is long; the second pass only makes code shorter, so the distances still fit.
    /// Padding before a loop can grow by up to 15 bytes on the second pass, so each padding
    /// between a jump and its target counts for that much.
    fn short_jumps(&self) -> Vec<bool> {
        self.jumps
            .iter()
            .map(|j| {
                let (a, b) = (j.at.min(self.labels[j.label as usize]), j.at.max(self.labels[j.label as usize]));
                let pads = self.aligns.iter().filter(|p| **p >= a && **p <= b).count() as i64;
                self.distance(j).abs() + 31 * pads <= 120
            })
            .collect()
    }

    /// Pads with no-op instructions up to the next multiple of 32 bytes, the unit in which processors fetch
    /// decoded instructions: a short loop across two of them can take half as long again.
    fn align_loop(&mut self) {
        const NOPS: [&[u8]; 9] = [
            &[0x90],
            &[0x66, 0x90],
            &[0x0F, 0x1F, 0x00],
            &[0x0F, 0x1F, 0x40, 0x00],
            &[0x0F, 0x1F, 0x44, 0x00, 0x00],
            &[0x66, 0x0F, 0x1F, 0x44, 0x00, 0x00],
            &[0x0F, 0x1F, 0x80, 0x00, 0x00, 0x00, 0x00],
            &[0x0F, 0x1F, 0x84, 0x00, 0x00, 0x00, 0x00, 0x00],
            &[0x66, 0x0F, 0x1F, 0x84, 0x00, 0x00, 0x00, 0x00, 0x00],
        ];
        self.aligns.push(self.code.len() as u32);
        let mut n = (32 - self.code.len() % 32) % 32;
        while n > 0 {
            let k = n.min(9);
            self.code.extend_from_slice(NOPS[k - 1]);
            n -= k;
        }
    }

    fn resolve(&mut self) {
        for k in 0..self.jumps.len() {
            let j = &self.jumps[k];
            let (at, rel) = (j.at as usize, self.distance(j));
            if j.short {
                assert!((-128..=127).contains(&rel), "internal: short jump out of range");
                self.code[at] = rel as u8;
            } else {
                self.code[at..at + 4].copy_from_slice(&(rel as i32).to_le_bytes());
            }
        }
    }
}

// ---- program ----

/// What the stack trace table says about one function.
struct Frame {
    func: usize,
    start: usize,
    end: usize,
    depth: u32,
    sites: Vec<(u32, u32, u8)>,
    bounds: Vec<(u32, u32)>,
}

struct Gen {
    code: Vec<u8>,
    data: Vec<u8>,
    fixups: Vec<(usize, Target)>,
    data_ptrs: Vec<(usize, usize)>,
    /// Data words that hold the address of a function, by function index.
    fn_ptrs: Vec<(usize, usize)>,
    /// Import slot for each extern function index.
    import_of: HashMap<usize, usize>,
    fn_off: Vec<usize>,
    calls: Vec<(usize, usize)>,
    /// Data offset of each static object that some emitted instruction uses.
    static_off: Vec<Option<usize>>,
    global_off: Vec<usize>,
    trap: usize,
    free: usize,
    /// Static string "integer overflow", the message of the checked operations.
    ovf_msg: usize,
    /// `LYCHEE_OVF=log`: an overflow prints its place and the program goes on with the
    /// wrapped result, to find every place in a program that relies on wrapping.
    ovf_log: Option<usize>,
    /// Whether functions may return ahead of their prologue.
    early: bool,
    /// For the stack trace table: each emitted function's index, code range, bytes between
    /// its rsp and its return address in the body, call sites and prologue.
    frames: Vec<Frame>,
    /// Linux: globals through the FS base. Windows: through a TLS slot.
    linux: bool,
}

pub fn generate(prog: &Program, linux: bool) -> Output {
    let opts = opt::Opts::from_env();
    let t0 = std::time::Instant::now();
    let ovf = std::env::var("LYCHEE_OVF").map_or(true, |v| v != "0");
    let mut cx = Cx { prog, index: HashMap::new(), tids: HashMap::new(), statics: Statics::default(), resizes: Vec::new(), drops: Vec::new(), fields: Default::default(), sets: Vec::new(), ovf };
    for (i, f) in prog.funcs.iter().enumerate() {
        cx.index.insert(&f.name, i);
    }
    lower::summarize(&mut cx);
    // Keep only what the program can reach from its entry point.
    let live = lower::reachable(prog, &cx.index);
    let mut g = Gen {
        early: opts.early,
        code: Vec::new(),
        data: Vec::new(),
        fixups: Vec::new(),
        data_ptrs: Vec::new(),
        fn_ptrs: Vec::new(),
        import_of: HashMap::new(),
        fn_off: vec![0; prog.funcs.len()],
        calls: Vec::new(),
        static_off: Vec::new(),
        global_off: Vec::new(),
        trap: cx.index["__trap"],
        free: cx.index["__free"],
        ovf_msg: 0,
        frames: Vec::new(),
        ovf_log: if std::env::var("LYCHEE_OVF").map_or(false, |v| v == "log") { cx.index.get("__ovf_note").copied() } else { None },
        linux,
    };
    let mut imports = Vec::new();
    for (i, f) in prog.funcs.iter().enumerate() {
        if let (true, Some(dll)) = (live[i], &f.ext) {
            g.import_of.insert(i, imports.len());
            imports.push((dll.clone(), f.sym.clone()));
        }
    }
    // The globals block of the main thread starts the data section; each thread made by
    // `spawn` gets a zeroed copy of the same size.
    for _ in &prog.globals {
        g.global_off.push(g.data.len());
        g.data.extend([0u8; 8]);
    }

    // Type table read by `__free`: an index by type id, then one descriptor per type.
    // Struct: [2][masks]. Enum: [3][index of the masks of each variant's payload]. Masks are
    // [n][n words], bit j of word w for field 64 * w + j, so any number of fields is freed.
    fn masks<'t>(tys: impl Iterator<Item = &'t Type>) -> Vec<u64> {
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
    let types_off = g.data.len();
    for w in &table {
        g.data.extend_from_slice(&w.to_le_bytes());
    }

    // Process entry: make the start of the data section the globals block of the main thread
    // (`__setgb`), publish the type table, align the stack and enter
    // `__entry`, which never returns. The calls happen before the stack is aligned for Lychee
    // code; neither stub uses the stack.
    let mut a = Asm::default();
    let mut boot = Vec::new();
    if let Some(i) = prog.globals.iter().position(|v| v.0 == "__types") {
        let at = a.rip(0x8D, RAX);
        a.data_fix.push((at, types_off));
        let at = a.rip(0x89, RAX);
        a.data_fix.push((at, g.global_off[i]));
    }
    // A Linux process starts with argc, argv and envp at rsp, which is a multiple of 16 there.
    // Keep that address for the library, then match the alignment of a Windows entry.
    if let (true, Some(i)) = (linux, prog.globals.iter().position(|v| v.0 == "__sp0")) {
        let at = a.rip(0x89, RSP);
        a.data_fix.push((at, g.global_off[i]));
        a.alu_i(5, RSP, 8);
    }
    a.alu_i(5, RSP, 0x28);
    for name in ["__setgb"] {
        let Some(&i) = cx.index.get(name) else { continue };
        let at = a.rip(0x8D, RCX);
        a.data_fix.push((at, 0));
        a.b(0xE8);
        a.d32(0);
        a.call_fix.push((a.code.len() as u32 - 4, i));
        boot.push(i);
    }
    let entry = cx.index["__entry"];
    a.b(0xE8);
    a.d32(0);
    a.call_fix.push((a.code.len() as u32 - 4, entry));
    a.b(0xCC);
    g.append(a);

    let dump = std::env::var("LYCHEE_IR").ok();
    let wanted = |name: &str| dump.as_ref().map_or(false, |d| d == "*" || d == name.trim_end_matches('\''));
    let name_of = |i: usize| prog.funcs[i].name.clone();
    let mut funcs: Vec<Option<ir::Func>> = Vec::with_capacity(prog.funcs.len());
    for (i, f) in prog.funcs.iter().enumerate() {
        funcs.push(if live[i] && f.ext.is_none() { Some(lower::lower(&mut cx, f)) } else { None });
    }
    if std::env::var("LYCHEE_TIME").is_ok() {
        eprintln!("lower {} us", t0.elapsed().as_micros());
    }
    g.ovf_msg = cx.statics.str(b"integer overflow");
    // LYCHEE_IR_ONLY=lowered, optimized or homes prints that much and stops: what
    // tests/tools/compare_ir.py compares. `homes` prints the optimized form as well.
    let only = std::env::var("LYCHEE_IR_ONLY").ok().filter(|_| dump.is_some());
    let only = only.as_deref();
    for f in funcs.iter().flatten() {
        if wanted(&f.name) && only.map_or(true, |o| o == "lowered") {
            eprintln!("; lowered\n{}", ir::dump(f, &name_of));
        }
    }
    if only == Some("lowered") {
        std::process::exit(0);
    }
    // Functions whose machine code the compiler supplies: their Lychee body is a placeholder.
    let stubs: Vec<Option<Asm>> = prog.funcs.iter().map(|f| stub_code(&f.name, prog.globals.len(), linux)).collect();
    for (i, s) in stubs.iter().enumerate() {
        if s.is_some() {
            funcs[i] = None;
        }
    }
    let t1 = std::time::Instant::now();
    if let Some(&m) = cx.index.get("main") {
        if !cx.statics.items.iter().any(|s| matches!(s, StaticObj::Func(f) if *f == m)) {
            opt::exit_releases(&mut funcs, cx.index["__entry"], m);
        }
    }
    opt::run(&mut funcs, &opts);
    let t2 = std::time::Instant::now();
    let mut ta = std::time::Duration::ZERO;

    // Inlining leaves some functions without callers: emit only what is still reached.
    let mut keep = vec![false; funcs.len()];
    let mut work = vec![entry];
    work.extend(boot);
    while let Some(i) = work.pop() {
        if std::mem::replace(&mut keep[i], true) {
            continue;
        }
        let Some(f) = &funcs[i] else { continue };
        for b in &f.blocks {
            for inst in &b.insts {
                match inst {
                    Inst::Call { f: Callee::Func(c), .. } | Inst::FnAddr(_, c) => work.push(*c),
                    Inst::Static(_, id) => {
                        if let StaticObj::Func(c) = cx.statics.items[*id] {
                            work.push(c);
                        }
                    }
                    Inst::TrapIf(..) => work.push(g.trap),
                    Inst::Bin(op, ..) if op.checked().is_some() => {
                        work.push(g.trap);
                        work.extend(g.ovf_log);
                    }
                    Inst::Release(..) => work.push(g.free),
                    _ => {}
                }
            }
        }
    }
    g.static_off = vec![None; cx.statics.items.len()];
    let mut table_fix = None;
    let mut stop_fix = None;
    for (i, s) in stubs.into_iter().enumerate() {
        if let (true, Some(code)) = (keep[i], s) {
            g.fn_off[i] = g.code.len();
            let at = g.code.len();
            g.append(code);
            match prog.funcs[i].name.as_str() {
                // lea rax, [rip - (offset + 7)]: the start of the code.
                "__code_start" => g.code[at + 3..at + 7].copy_from_slice(&(-(at as i32 + 7)).to_le_bytes()),
                "__trace_table" => table_fix = Some(at + 3),
                "__stop_word" => stop_fix = Some(at + 3),
                _ => {}
            }
        }
    }
    for (i, f) in funcs.iter().enumerate() {
        let Some(f) = f else { continue };
        if !keep[i] {
            continue;
        }
        let t3 = std::time::Instant::now();
        let al = regalloc::allocate(f);
        ta += t3.elapsed();
        if wanted(&f.name) {
            eprintln!("; optimized\n{}", ir::dump(f, &name_of));
            let homes: Vec<String> = al.intervals.iter().map(|iv| format!("v{}={}", iv.v, home(al.loc[iv.v as usize]))).collect();
            if only != Some("optimized") {
                eprintln!("; homes: {}\n; stack slots: {}\n", homes.join(" "), al.nslots);
            }
        }
        if only.is_some() {
            continue;
        }
        // Loops are aligned from the start of their function, so that must be aligned as well. A
        // function that calls itself is a loop of another kind: fib takes a tenth longer from
        // most other places. The rest are left packed, which keeps small programs small.
        let again = |n: &Inst| matches!(n, Inst::Call { f: Callee::Func(c), .. } if *c == i);
        if f.blocks.iter().any(|b| (b.depth > 0 && !b.cold) || b.insts.iter().any(again)) {
            while g.code.len() % 32 != 0 {
                g.code.push(0xCC);
            }
        }
        g.fn_off[i] = g.code.len();
        let (mut asm, mut depth) = Emit::new(&mut g, &cx.statics, f, &al, Vec::new()).run();
        let short = asm.short_jumps();
        if short.iter().any(|s| *s) {
            (asm, depth) = Emit::new(&mut g, &cx.statics, f, &al, short).run();
        }
        // A function can end with a call that never returns, the report of an error. Its return
        // address must still lie inside the function, or the stack trace takes it for the next.
        if asm.sites.iter().any(|s| s.0 as usize == asm.code.len()) {
            asm.b(0xCC);
        }
        g.frames.push(Frame { func: i, start: g.code.len(), end: g.code.len() + asm.code.len(), depth, sites: std::mem::take(&mut asm.sites), bounds: std::mem::take(&mut asm.bounds) });
        asm.resolve();
        if wanted(&f.name) {
            let hex: Vec<String> = asm.code.iter().map(|b| format!("{:02x}", b)).collect();
            eprintln!("; code: {}\n", hex.join(" "));
        }
        g.append(asm);
    }
    if only.is_some() {
        if std::env::var("LYCHEE_TIME").is_ok() {
            eprintln!("opt {} us, alloc {} us", (t2 - t1).as_micros(), ta.as_micros());
        }
        std::process::exit(0);
    }
    for (at, f) in std::mem::take(&mut g.calls) {
        let rel = g.fn_off[f] as i64 - (at as i64 + 4);
        g.code[at..at + 4].copy_from_slice(&(rel as i32).to_le_bytes());
    }
    if let Some(at) = stop_fix {
        while g.data.len() % 8 != 0 {
            g.data.push(0);
        }
        g.fixups.push((at, Target::Data(g.data.len())));
        g.data.extend([0u8; 16]);
    }
    if let Some(at) = table_fix {
        let before = g.data.len();
        let off = trace_table(&mut g, prog);
        if std::env::var("LYCHEE_TIME").is_ok() {
            eprintln!("stack trace table {} bytes", g.data.len() - before);
        }
        g.fixups.push((at, Target::Data(off)));
    }
    if std::env::var("LYCHEE_TIME").is_ok() {
        eprintln!("opt {} us, alloc {} us, alloc+emit {} us", (t2 - t1).as_micros(), ta.as_micros(), t2.elapsed().as_micros());
    }
    let code_ptrs = g.fn_ptrs.iter().map(|(at, f)| (*at, g.fn_off[*f])).collect();
    Output { code: g.code, data: g.data, fixups: g.fixups, data_ptrs: g.data_ptrs, code_ptrs, imports }
}

/// Writes the stack trace table to the data section and returns its offset. All words are
/// 8 bytes; `__trace` in the prelude reads it.
///
/// ```text
/// [number of functions] [word index of the file table]
/// per function, by address: [start | end << 32] [depth | name << 32] [sites | prologue << 32]
///   start, end: offsets in the code; depth: bytes from rsp to the return address in the body;
///   name: word index of [length][bytes]; sites: word index of [n][site...];
///   prologue: word index of [n][offset << 32 | depth ...], offsets from start
/// site: return address - start (24 bits) | words pushed below the frame << 24 |
///       file << 32 | line << 44
/// file table: [n][word index of each name]
/// ```
fn trace_table(g: &mut Gen, prog: &Program) -> usize {
    fn text(t: &mut Vec<u64>, s: &str) -> u64 {
        let at = t.len() as u64;
        t.push(s.len() as u64);
        for c in s.as_bytes().chunks(8) {
            let mut w = [0u8; 8];
            w[..c.len()].copy_from_slice(c);
            t.push(u64::from_le_bytes(w));
        }
        at
    }
    let mut frames = std::mem::take(&mut g.frames);
    // A function that calls nothing and has no frame is never on the way up from an error.
    frames.retain(|f| !f.sites.is_empty() || !f.bounds.is_empty());
    frames.sort_by_key(|f| f.start);
    let mut t: Vec<u64> = vec![frames.len() as u64, 0];
    let head = t.len();
    t.resize(head + 3 * frames.len(), 0);
    for (k, f) in frames.iter().enumerate() {
        let name = text(&mut t, &prog.funcs[f.func].name);
        let sites = t.len() as u64;
        t.push(f.sites.len() as u64);
        let mut ss = f.sites.clone();
        ss.sort_by_key(|s| s.0);
        for (ret, at, extra) in ss {
            let (file, line) = ((at >> 20) as u64, (at & 0xFFFFF) as u64);
            t.push(ret as u64 & 0xFF_FFFF | (extra as u64) << 24 | file << 32 | line << 44);
        }
        let bounds = t.len() as u64;
        t.push(f.bounds.len() as u64);
        for (off, d) in &f.bounds {
            t.push((*off as u64) << 32 | *d as u64);
        }
        let e = head + 3 * k;
        t[e..e + 3].copy_from_slice(&[f.start as u64 | (f.end as u64) << 32, f.depth as u64 | name << 32, sites | bounds << 32]);
    }
    t[1] = t.len() as u64;
    t.push(prog.files.len() as u64);
    let names = t.len();
    t.resize(names + prog.files.len(), 0);
    for (i, f) in prog.files.iter().enumerate() {
        let at = text(&mut t, f);
        t[names + i] = at;
    }
    while g.data.len() % 8 != 0 {
        g.data.push(0);
    }
    let off = g.data.len();
    for w in t {
        g.data.extend_from_slice(&w.to_le_bytes());
    }
    off
}

/// Machine code of the primitives that Lychee cannot express: the globals block of a thread,
/// atomic operations and the Linux thread start. They follow the Lychee calling convention
/// (arguments in rcx, rdx, r8, r9, result in rax) and change no callee-saved register.
fn stub_code(name: &str, nglobals: usize, linux: bool) -> Option<Asm> {
    const RET: u8 = 0xC3;
    let mut a = Asm::default();
    // A generic stub has the same code for every instance.
    let name = name.split('[').next().unwrap_or(name);
    let code: Vec<u8> = match name {
        // Makes the block at rcx the globals of the running thread.
        "__setgb" if linux => vec![
            0x48, 0x89, 0xCE, // mov rsi, rcx
            0xBF, 0x02, 0x10, 0, 0, // mov edi, ARCH_SET_FS
            0xB8, 158, 0, 0, 0, // mov eax, arch_prctl
            0x0F, 0x05, // syscall
            RET,
        ],
        // mov gs:[0x28], rcx
        "__setgb" => vec![0x65, 0x48, 0x89, 0x0C, 0x25, 0x28, 0, 0, 0, RET],
        // mov eax, size of the globals block
        "__gsize" => {
            let mut v = vec![0xB8];
            v.extend_from_slice(&((nglobals * 8) as u32).to_le_bytes());
            v.push(RET);
            v
        }
        // mov rax, rdx; xchg [rcx], rax
        "__xchg" => vec![0x48, 0x89, 0xD0, 0x48, 0x87, 0x01, RET],
        // mov rax, rdx; lock cmpxchg [rcx], r8: returns the value found
        "__cas" => vec![0x48, 0x89, 0xD0, 0xF0, 0x4C, 0x0F, 0xB1, 0x01, RET],
        // mov rax, rdx; lock xadd [rcx], rax: returns the value before the addition
        "__xadd" => vec![0x48, 0x89, 0xD0, 0xF0, 0x48, 0x0F, 0xC1, 0x01, RET],
        // pause
        "__pause" => vec![0xF3, 0x90, RET],
        // __guard(rec, f, a): saves the callee-saved registers and rec on the stack, the stack
        // pointer in rec[0], then calls f(a) (f in rdx is the hidden last argument). A normal
        // return sets rec[8] to 0. __unwind(rec) goes back to that point from anywhere deeper
        // in the same thread: rec[8] = 1 and the result 0.
        "__guard" => vec![
            0x53, 0x56, 0x57, 0x55, 0x41, 0x54, 0x41, 0x55, 0x41, 0x56, 0x41, 0x57, // push rbx rsi rdi rbp r12 r13 r14 r15
            0x51, // push rcx
            0x48, 0x89, 0x21, // mov [rcx], rsp
            0x4C, 0x89, 0xC1, // mov rcx, r8
            0xFF, 0x12, // call [rdx]
            0x59, // pop rcx
            0x48, 0xC7, 0x41, 0x08, 0, 0, 0, 0, // mov qword [rcx + 8], 0
            0x41, 0x5F, 0x41, 0x5E, 0x41, 0x5D, 0x41, 0x5C, 0x5D, 0x5F, 0x5E, 0x5B, // pop r15 ... rbx
            RET,
        ],
        "__unwind" => vec![
            0x48, 0x8B, 0x21, // mov rsp, [rcx]
            0x59, // pop rcx
            0x48, 0xC7, 0x41, 0x08, 1, 0, 0, 0, // mov qword [rcx + 8], 1
            0x31, 0xC0, // xor eax, eax
            0x41, 0x5F, 0x41, 0x5E, 0x41, 0x5D, 0x41, 0x5C, 0x5D, 0x5F, 0x5E, 0x5B, // pop r15 ... rbx
            RET,
        ],
        // Windows: the lowest committed address of the thread's stack, StackLimit in the TEB.
        "__stack_limit" if !linux => vec![0x65, 0x48, 0x8B, 0x04, 0x25, 0x10, 0, 0, 0, RET],
        // Windows: sets StackLimit in the TEB to rcx: mov gs:[0x10], rcx
        "__set_stack_limit" if !linux => vec![0x65, 0x48, 0x89, 0x0C, 0x25, 0x10, 0, 0, 0, RET],
        // Linux rt_sigreturn: the return from a signal handler.
        "__sigreturn" if linux => vec![0xB8, 15, 0, 0, 0, 0x0F, 0x05],
        // The stack pointer of the caller's body: lea rax, [rsp + 8]
        "__sp" => vec![0x48, 0x8D, 0x44, 0x24, 0x08, RET],
        // The return address of this call, an address in the caller: mov rax, [rsp]
        "__pc" => vec![0x48, 0x8B, 0x04, 0x24, RET],
        // lea rax, [rip + ...]: the start of the code, and the stack trace table (filled in
        // by `generate`).
        "__code_start" | "__trace_table" | "__stop_word" => vec![0x48, 0x8D, 0x05, 0, 0, 0, 0, RET],
        // Linux clone(flags, stack, ptid, ctid, tls). The new thread starts on the given stack,
        // whose first word is the thread record, and calls the entry function (r9) with it;
        // that function never returns.
        "__clone" if linux => vec![
            0x48, 0x89, 0xCF, // mov rdi, rcx
            0x48, 0x89, 0xD6, // mov rsi, rdx
            0x4C, 0x89, 0xC2, // mov rdx, r8
            0x4D, 0x89, 0xC2, // mov r10, r8
            0x45, 0x31, 0xC0, // xor r8d, r8d
            0xB8, 56, 0, 0, 0, // mov eax, 56
            0x0F, 0x05, // syscall
            0x48, 0x85, 0xC0, // test rax, rax
            0x74, 0x01, // jz child
            RET,
            0x48, 0x8B, 0x0C, 0x24, // child: mov rcx, [rsp]
            0x41, 0xFF, 0xD1, // call r9
            0x0F, 0x0B, // ud2
        ],
        // Linux: munmap(rcx, rdx), the stack of the running thread, then exit(0). Nothing
        // touches the stack in between.
        // Crypto and linear algebra with the instructions made for them, written by
        // src/stubs/gen.py. The Lychee side asks __cpu_crypto first and has code of its own
        // for older processors.
        "__cpu_crypto" => unhex(crate::crypto_code::CPU_CRYPTO),
        "__aes_ctr_hw" => unhex(crate::crypto_code::AES_CTR),
        "__ghash_hw" => unhex(crate::crypto_code::GHASH),
        "__sha256_hw" => unhex(crate::crypto_code::SHA256),
        "__chacha_hw" => unhex(crate::crypto_code::CHACHA20),
        "__poly_hw" => unhex(crate::crypto_code::POLY1305),
        // The bodies of these in std/crypto are the same operations in Lychee, for the interpreter.
        "__mont_mul" => unhex(crate::crypto_code::MONT_MUL),
        "__mod_add" => unhex(crate::crypto_code::MOD_ADD),
        "__mod_sub" => unhex(crate::crypto_code::MOD_SUB),
        "__x25519" => unhex(crate::crypto_code::X25519),
        "__sha512_blocks" => unhex(crate::crypto_code::SHA512),
        "__gemm_hw" => unhex(crate::crypto_code::GEMM),
        "__dot_hw" => unhex(crate::crypto_code::DOT),
        "__axpy_hw" => unhex(crate::crypto_code::AXPY),
        "__rot_hw" => unhex(crate::crypto_code::ROT),
        "__exit_thread" if linux => vec![
            0x48, 0x89, 0xCF, // mov rdi, rcx
            0x48, 0x89, 0xD6, // mov rsi, rdx
            0xB8, 11, 0, 0, 0, // mov eax, 11
            0x0F, 0x05, // syscall
            0x31, 0xFF, // xor edi, edi
            0xB8, 60, 0, 0, 0, // mov eax, 60
            0x0F, 0x05, // syscall
            0x0F, 0x0B, // ud2
        ],
        _ => return None,
    };
    a.code.extend_from_slice(&code);
    Some(a)
}

fn unhex(s: &str) -> Vec<u8> {
    (0..s.len() / 2).map(|i| u8::from_str_radix(&s[2 * i..2 * i + 2], 16).unwrap()).collect()
}

fn home(l: Loc) -> String {
    const NAMES: [&str; 16] = ["rax", "rcx", "rdx", "rbx", "rsp", "rbp", "rsi", "rdi", "r8", "r9", "r10", "r11", "r12", "r13", "r14", "r15"];
    match l {
        Loc::Reg(r) => NAMES[r as usize].to_string(),
        Loc::Stack(s) => format!("[{}]", s),
        Loc::Xmm(x) => format!("xmm{}", x),
        Loc::None => "-".to_string(),
    }
}

impl Gen {
    /// Adds finished code to the program and turns its local references into program ones.
    fn append(&mut self, a: Asm) {
        let base = self.code.len();
        for (at, off) in a.data_fix {
            self.fixups.push((base + at as usize, Target::Data(off)));
        }
        for (at, slot) in a.iat_fix {
            self.fixups.push((base + at as usize, Target::Iat(slot)));
        }
        for (at, f) in a.call_fix {
            self.calls.push((base + at as usize, f));
        }
        self.code.extend(a.code);
    }

    /// Places a static object in the data section on first use: a header that is never freed,
    /// then the payload. Returns the offset of the payload.
    fn static_at(&mut self, id: usize, statics: &[StaticObj]) -> usize {
        if let Some(o) = self.static_off[id] {
            return o;
        }
        while self.data.len() % 8 != 0 {
            self.data.push(0);
        }
        self.data.extend_from_slice(&0u64.to_le_bytes());
        self.data.extend_from_slice(&IMMORTAL.to_le_bytes());
        self.data.extend_from_slice(&0u32.to_le_bytes());
        let off = self.data.len();
        match &statics[id] {
            StaticObj::Str(s) => {
                // Length, capacity, the address of the bytes, then the bytes themselves.
                self.data.extend_from_slice(&(s.len() as u64).to_le_bytes());
                self.data.extend_from_slice(&(s.len() as u64).to_le_bytes());
                self.data_ptrs.push((off + 16, off + 24));
                self.data.extend_from_slice(&0u64.to_le_bytes());
                self.data.extend_from_slice(s);
                self.data.push(0);
            }
            StaticObj::Tag(t) => self.data.extend_from_slice(&(*t as u64).to_le_bytes()),
            StaticObj::Func(f) => {
                self.fn_ptrs.push((off, *f));
                self.data.extend_from_slice(&0u64.to_le_bytes());
            }
        }
        self.static_off[id] = Some(off);
        off
    }
}

// ---- one function ----

#[derive(Clone, Copy, PartialEq)]
enum Src {
    Reg(u8),
    /// Offset from rsp.
    Slot(i32),
    Xmm(u8),
    Imm(i64),
}

enum Stub {
    /// Frees the object in `reg`, keeping the caller-saved registers in `saved`.
    Release { entry: u32, back: u32, reg: u8, saved: u16 },
    Trap { entry: u32, msg: usize, place: usize },
    /// `LYCHEE_OVF=log`: reports an overflow and goes back.
    Note { entry: u32, back: u32, place: usize },
    /// The 64-bit divide of rax by `reg`, for operands that do not fit in 32 bits.
    Divide { entry: u32, back: u32, reg: u8 },
}

struct Emit<'e> {
    g: &'e mut Gen,
    statics: &'e [StaticObj],
    places: &'e HashMap<usize, u32>,
    f: &'e ir::Func,
    al: &'e Alloc,
    a: Asm,
    /// Bytes at the bottom of the frame for outgoing arguments.
    out_area: i32,
    frame: i32,
    pushed: Vec<u8>,
    blocks: Vec<u32>,
    stubs: Vec<Stub>,
    traps: HashMap<(usize, usize), u32>,
    /// Sweep over the intervals, for the registers that are live across a release.
    next_iv: usize,
    across: Vec<(u32, u8)>,
    /// Homes that replace the allocator's while the early return is emitted.
    over: Vec<(V, Loc)>,
    /// A load that the next instruction takes as a memory operand.
    pending: Option<(V, Mem)>,
    /// Number of reads and writes of each register.
    nuse: Vec<u32>,
    ndef: Vec<u32>,
}

impl<'e> Emit<'e> {
    fn new(g: &'e mut Gen, statics: &'e Statics, f: &'e ir::Func, al: &'e Alloc, short: Vec<bool>) -> Emit<'e> {
        let a = Asm { short, ..Asm::default() };
        Emit { g, statics: &statics.items, places: &statics.place_pos, f, al, a, out_area: 0, frame: 0, pushed: Vec::new(), blocks: Vec::new(), stubs: Vec::new(), traps: HashMap::new(), next_iv: 0, across: Vec::new(), over: Vec::new(), pending: None, nuse: Vec::new(), ndef: Vec::new() }
    }

    fn loc(&self, v: V) -> Loc {
        if let Some(o) = self.over.iter().find(|o| o.0 == v) {
            return o.1;
        }
        self.al.loc[v as usize]
    }

    /// The home of an operand when it is a machine register.
    fn reg_of(&self, v: Val) -> Option<u8> {
        match v {
            Val::V(x) => match self.loc(x) {
                Loc::Reg(r) => Some(r),
                _ => None,
            },
            Val::I(_) => None,
        }
    }

    fn slot(&self, s: u32) -> i32 {
        self.out_area + 8 * s as i32
    }

    /// A register holding the operand: its home, or the scratch register after loading it.
    fn src(&mut self, v: Val, scratch: u8) -> u8 {
        match v {
            Val::I(c) => {
                self.a.mov_ri(scratch, c);
                scratch
            }
            Val::V(x) => match self.loc(x) {
                Loc::Reg(r) => r,
                Loc::Stack(s) => {
                    let off = self.slot(s);
                    self.a.load(scratch, RSP, off);
                    scratch
                }
                Loc::Xmm(x) => {
                    self.a.movq_rx(scratch, x);
                    scratch
                }
                Loc::None => scratch,
            },
        }
    }

    fn val_src(&self, v: Val) -> Src {
        match v {
            Val::I(c) => Src::Imm(c),
            Val::V(x) => match self.loc(x) {
                Loc::Reg(r) => Src::Reg(r),
                Loc::Stack(s) => Src::Slot(self.slot(s)),
                Loc::Xmm(x) => Src::Xmm(x),
                Loc::None => Src::Imm(0),
            },
        }
    }

    /// Moves an operand into a given register.
    fn into(&mut self, r: u8, v: Val) {
        match self.val_src(v) {
            Src::Reg(s) => self.a.mov_rr(r, s),
            Src::Slot(off) => self.a.load(r, RSP, off),
            Src::Xmm(x) => self.a.movq_rx(r, x),
            Src::Imm(c) => self.a.mov_ri(r, c),
        }
    }

    /// A float register holding the operand: its home, or the scratch register given (0 or 1).
    fn src_x(&mut self, v: Val, scratch: u8) -> u8 {
        match self.val_src(v) {
            Src::Xmm(x) => return x,
            Src::Reg(r) => self.a.movq_xr(scratch, r),
            Src::Slot(off) => self.a.load_x(scratch, RSP, None, off),
            Src::Imm(0) => self.a.rr(false, &[0x0F, 0x57], scratch, scratch),
            Src::Imm(c) => {
                self.a.mov_ri(S1, c);
                self.a.movq_xr(scratch, S1);
            }
        }
        scratch
    }

    /// The float register a result is computed in: its home, or xmm0.
    fn dreg_x(&self, d: V) -> u8 {
        match self.loc(d) {
            Loc::Xmm(x) => x,
            _ => 0,
        }
    }

    /// Stores a float result computed in `x`.
    fn fin_x(&mut self, d: V, x: u8) {
        match self.loc(d) {
            Loc::Xmm(h) => self.a.movaps(h, x),
            Loc::Reg(r) => self.a.movq_rx(r, x),
            Loc::Stack(s) => {
                let off = self.slot(s);
                self.a.store_x(x, RSP, None, off);
            }
            Loc::None => {}
        }
    }

    /// The register a result is computed in: its home, or the scratch register when it lives on the stack.
    fn dreg(&self, d: V, scratch: u8) -> u8 {
        match self.loc(d) {
            Loc::Reg(r) => r,
            _ => scratch,
        }
    }

    /// Stores a result computed in `r` when its home is on the stack.
    fn fin(&mut self, d: V, r: u8) {
        match self.loc(d) {
            Loc::Reg(h) => self.a.mov_rr(h, r),
            Loc::Stack(s) => {
                let off = self.slot(s);
                self.a.store(RSP, off, r);
            }
            Loc::Xmm(x) => self.a.movq_xr(x, r),
            Loc::None => {}
        }
    }

    /// Performs a set of register writes as if all happened at once.
    fn pmove(&mut self, mut m: Vec<(u8, Src)>) {
        m.retain(|x| x.1 != Src::Reg(x.0));
        while !m.is_empty() {
            let free = (0..m.len()).find(|k| !m.iter().enumerate().any(|(j, x)| j != *k && x.1 == Src::Reg(m[*k].0)));
            match free {
                Some(k) => {
                    let (d, s) = m.remove(k);
                    match s {
                        Src::Reg(s) => self.a.mov_rr(d, s),
                        Src::Slot(off) => self.a.load(d, RSP, off),
                        Src::Xmm(x) => self.a.movq_rx(d, x),
                        Src::Imm(c) => self.a.mov_ri(d, c),
                    }
                }
                None => {
                    // Every target is still needed as a source: registers form a cycle. Swap one pair.
                    let k = m.iter().position(|x| matches!(x.1, Src::Reg(_))).unwrap();
                    let (d, s) = m.remove(k);
                    let Src::Reg(s) = s else { unreachable!() };
                    self.a.rr(true, &[0x87], d, s);
                    for x in &mut m {
                        if x.1 == Src::Reg(d) {
                            x.1 = Src::Reg(s);
                        } else if x.1 == Src::Reg(s) {
                            x.1 = Src::Reg(d);
                        }
                    }
                    m.retain(|x| x.1 != Src::Reg(x.0));
                }
            }
        }
    }

    /// Compares two operands, leaving the flags for a jump or a set.
    fn cmp(&mut self, a: Val, b: Val) {
        if let Some((t, m)) = self.pending.take() {
            let (base, idx, disp) = self.mem(&m);
            if b == Val::V(t) {
                let ra = self.reg_of(a).unwrap();
                self.a.rm(true, &[0x3B], ra, base, idx, disp);
            } else if let Val::I(c) = b {
                let small = (-128..=127).contains(&c);
                self.a.rm(true, if small { &[0x83] } else { &[0x81] }, 7, base, idx, disp);
                if small {
                    self.a.b(c as u8);
                } else {
                    self.a.d32(c as i32);
                }
            } else {
                let rb = self.reg_of(b).unwrap();
                self.a.rm(true, &[0x39], rb, base, idx, disp);
            }
            return;
        }
        let ra = self.src(a, S0);
        match b {
            Val::I(0) => self.a.alu(0x85, ra, ra),
            Val::I(c) if fits32(c) => self.a.alu_i(7, ra, c as i32),
            _ => {
                let rb = self.src(b, S1);
                self.a.alu(0x39, ra, rb);
            }
        }
    }

    /// Operands of a memory access in registers: base, index with scale, displacement.
    fn mem(&mut self, m: &Mem) -> (u8, Option<(u8, u8)>, i32) {
        let mut disp = m.disp as i64;
        let mut idx = None;
        match m.idx {
            Val::I(c) => disp = disp.wrapping_add(c.wrapping_mul(m.scale as i64)),
            Val::V(_) => idx = Some((self.src(m.idx, S1), m.scale)),
        }
        let base = self.src(m.base, S0);
        if !fits32(disp) {
            self.a.mov_ri(S1, disp);
            return (base, Some((S1, 1)), 0);
        }
        (base, idx, disp as i32)
    }

    /// Caller-saved registers holding a value that is live across the instruction at `pos`.
    fn live_across(&mut self, pos: u32) -> u16 {
        while self.next_iv < self.al.intervals.len() && self.al.intervals[self.next_iv].start <= pos {
            let iv = self.al.intervals[self.next_iv];
            if let Loc::Reg(r) = self.loc(iv.v) {
                if regalloc::CALLER_SAVED >> r & 1 != 0 {
                    self.across.push((iv.end, r));
                }
            }
            self.next_iv += 1;
        }
        self.across.retain(|x| x.0 >= pos + 2);
        self.across.iter().fold(0, |m, x| m | 1 << x.1)
    }

    /// True when the 64-bit load of `t` can become a memory operand of the instruction after
    /// it: `t` has no other use, and every register involved has a machine register as home.
    fn fusable(&self, t: V, m: &Mem, next: &Inst) -> bool {
        if self.nuse[t as usize] != 1 || self.ndef[t as usize] != 1 {
            return false;
        }
        let reg = |v: Val| if v == Val::V(t) { None } else { self.reg_of(v) };
        let Some(base) = reg(m.base) else { return false };
        let idx = match m.idx {
            Val::I(_) => None,
            v => match reg(v) {
                Some(r) => Some(r),
                None => return false,
            },
        };
        match next {
            Inst::Bin(op @ (BinOp::Add | BinOp::Sub | BinOp::And | BinOp::Or | BinOp::Xor | BinOp::AddO(_) | BinOp::SubO(_)), d, a, b) => {
                let a = if *b == Val::V(t) {
                    *a
                } else if *a == Val::V(t) && !matches!(op, BinOp::Sub | BinOp::SubO(_)) {
                    *b
                } else {
                    return false;
                };
                match (reg(a), self.loc(*d)) {
                    (Some(ra), Loc::Reg(rd)) => rd == ra || (rd != base && Some(rd) != idx),
                    _ => false,
                }
            }
            Inst::Br(_, a, b, _, _) | Inst::TrapIf(_, a, b, _, _) => {
                if *b == Val::V(t) {
                    reg(*a).is_some()
                } else if *a == Val::V(t) {
                    matches!(b, Val::I(c) if fits32(*c)) || reg(*b).is_some()
                } else {
                    false
                }
            }
            _ => false,
        }
    }

    /// Emits a return ahead of the prologue for functions that start with a test and leave at
    /// once on one side of it, like the base case of a recursion: that path then pays for no
    /// saved register and no frame. The entry block may compute up to a few values without
    /// effects. Returns the block that returns and the block where the other side continues.
    fn early_return(&mut self) -> Option<(usize, usize)> {
        let f = self.f;
        let b0 = &f.blocks[0];
        let n = b0.insts.len();
        if n > 3 {
            return None;
        }
        let Inst::Br(cc, a, b, t, e) = &b0.insts[n - 1] else { return None };
        let mut over: Vec<(V, Loc)> = f.params.iter().take(4).enumerate().map(|(k, p)| (*p, Loc::Reg(ARG_REGS[k]))).collect();
        let nparams = over.len();
        let plain = |v: &Option<Val>| match v {
            None | Some(Val::I(_)) => true,
            Some(Val::V(x)) => f.params.iter().take(4).any(|p| p == x) && self.ndef[*x as usize] == 1,
        };
        let leaves = |x: usize| match &f.blocks[x].insts[..] {
            [Inst::Ret(v, e)] => plain(v) && plain(e),
            [Inst::Static(d, _), Inst::Ret(Some(Val::V(r)), e)] => d == r && matches!(e, None | Some(Val::I(_))),
            _ => false,
        };
        let (exit, other, cc) = if *t != 0 && leaves(*t) {
            (*t, *e, *cc)
        } else if *e != 0 && leaves(*e) {
            (*e, *t, cc.negate())
        } else {
            return None;
        };
        // Values of the entry block go to registers that hold no parameter.
        let mut spare: Vec<u8> = ARG_REGS[nparams..].to_vec();
        spare.push(RAX);
        let last = regalloc::pos_of(n - 1);
        for inst in &b0.insts[..n - 1] {
            let known = |v: Val| match v {
                Val::V(x) => over.iter().any(|o| o.0 == x),
                Val::I(_) => true,
            };
            let d = match inst {
                Inst::Load(d, m, _) if matches!(m.base, Val::V(_)) && known(m.base) && known(m.idx) => *d,
                Inst::Bin(BinOp::Add | BinOp::Sub | BinOp::And | BinOp::Or | BinOp::Xor, d, a, b) if matches!(a, Val::V(_)) && known(*a) && known(*b) => *d,
                Inst::Mov(d, v) if known(*v) => *d,
                _ => return None,
            };
            let dies_here = self.al.intervals.iter().any(|iv| iv.v == d && iv.end <= last);
            if self.ndef[d as usize] != 1 || !dies_here || over.iter().any(|o| o.0 == d) {
                return None;
            }
            over.push((d, Loc::Reg(spare.pop()?)));
        }
        let known = |v: Val| match v {
            Val::V(x) => over.iter().any(|o| o.0 == x),
            Val::I(_) => true,
        };
        if !matches!(a, Val::V(_)) || !known(*a) || !known(*b) {
            return None;
        }
        self.over = over;
        for inst in &b0.insts[..n - 1] {
            self.inst(inst, 0, usize::MAX);
        }
        self.cmp(*a, *b);
        let slow = self.a.label();
        self.a.jcc(cc.negate(), slow);
        let mut m = Vec::new();
        match &f.blocks[exit].insts[..] {
            [Inst::Static(_, id), Inst::Ret(_, e)] => {
                self.static_addr(RAX, *id);
                if let Some(e) = e {
                    m.push((RDX, self.val_src(*e)));
                }
            }
            [Inst::Ret(v, e)] => {
                if let Some(v) = v {
                    m.push((RAX, self.val_src(*v)));
                }
                if let Some(e) = e {
                    m.push((RDX, self.val_src(*e)));
                }
            }
            _ => unreachable!(),
        }
        self.pmove(m);
        self.a.b(0xC3);
        self.a.bind(slow);
        self.over.clear();
        Some((exit, other))
    }

    /// The code, and the bytes between rsp and the return address in the body.
    fn run(mut self) -> (Asm, u32) {
        let f = self.f;
        self.nuse = vec![0; f.nv as usize];
        self.ndef = vec![0; f.nv as usize];
        let mut preds = vec![0u32; f.blocks.len()];
        for p in &f.params {
            self.ndef[*p as usize] += 1;
        }
        for b in &f.blocks {
            for inst in &b.insts {
                inst.uses(&mut |v| self.nuse[v as usize] += 1);
                let (d, e) = inst.defs();
                for d in [d, e].into_iter().flatten() {
                    self.ndef[d as usize] += 1;
                }
                inst.succs(&mut |t| preds[t] += 1);
            }
        }
        // Frame: outgoing arguments at the bottom, then the stack slots of spilled values.
        let mut out_words = 0;
        let mut calls = false;
        for b in &f.blocks {
            for inst in &b.insts {
                match inst {
                    Inst::Call { f: callee, args, .. } => {
                        calls = true;
                        let import = matches!(callee, Callee::Func(i) if self.g.import_of.contains_key(i));
                        if import || args.len() > 4 {
                            out_words = out_words.max(args.len().max(4));
                        }
                    }
                    Inst::Release(..) | Inst::TrapIf(..) => calls = true,
                    Inst::Bin(op, ..) if op.checked().is_some() => calls = true,
                    _ => {}
                }
            }
        }
        self.out_area = 8 * out_words as i32;
        self.pushed = CALLEE_ORDER.iter().copied().filter(|r| self.al.used >> r & 1 != 0).collect();
        self.frame = self.out_area + 8 * self.al.nslots as i32;
        if calls && (8 + 8 * self.pushed.len() as i32 + self.frame) % 16 != 0 {
            self.frame += 8;
        }
        self.blocks = (0..f.blocks.len()).map(|_| self.a.label()).collect();
        let mut resume = None;
        if (!self.pushed.is_empty() || self.frame != 0) && self.g.early {
            resume = self.early_return();
        }
        let mut depth = 0;
        for r in self.pushed.clone() {
            self.a.push(r);
            depth += 8;
            self.a.bounds.push((self.a.code.len() as u32, depth));
        }
        // Windows grows the stack one page at a time: touch every page of a large frame.
        let mut left = self.frame;
        while left >= 4096 {
            self.a.alu_i(5, RSP, 4096);
            depth += 4096;
            self.a.bounds.push((self.a.code.len() as u32, depth));
            self.a.store(RSP, 0, RAX);
            left -= 4096;
        }
        if left > 0 {
            self.a.alu_i(5, RSP, left);
            depth += left as u32;
            self.a.bounds.push((self.a.code.len() as u32, depth));
        }
        // Parameters move from the argument registers and the caller's frame to their homes.
        let mut moves = Vec::new();
        for (k, p) in f.params.iter().enumerate().take(4) {
            match self.loc(*p) {
                Loc::Reg(r) => moves.push((r, Src::Reg(ARG_REGS[k]))),
                Loc::Stack(s) => {
                    let off = self.slot(s);
                    self.a.store(RSP, off, ARG_REGS[k]);
                }
                Loc::Xmm(x) => self.a.movq_xr(x, ARG_REGS[k]),
                Loc::None => {}
            }
        }
        self.pmove(moves);
        for (k, p) in f.params.iter().enumerate().skip(4) {
            let from = self.frame + 8 * self.pushed.len() as i32 + 8 + 8 * k as i32;
            match self.loc(*p) {
                Loc::Reg(r) => self.a.load(r, RSP, from),
                Loc::Stack(s) => {
                    let off = self.slot(s);
                    self.a.load(S0, RSP, from);
                    self.a.store(RSP, off, S0);
                }
                Loc::Xmm(x) => self.a.load_x(x, RSP, None, from),
                Loc::None => {}
            }
        }
        // When nothing jumps back to the entry block, the early return has replaced it, and the
        // returning block with it unless some other block reaches that one too.
        let mut skip = vec![false; f.blocks.len()];
        if let (Some((exit, _)), 0) = (resume, preds[0]) {
            skip[0] = true;
            skip[exit] = preds[exit] == 1;
        }
        // The first block of each loop, the target of a jump from further down, starts on a
        // 32-byte boundary, as does a function with a loop.
        let mut loop_head = vec![false; f.blocks.len()];
        for (bj, b) in f.blocks.iter().enumerate() {
            if let Some(last) = b.insts.last() {
                last.succs(&mut |t| {
                    if t <= bj && f.blocks[t].depth > 0 && !f.blocks[t].cold {
                        loop_head[t] = true;
                    }
                });
            }
        }
        let mut index = 0;
        for (bi, b) in f.blocks.iter().enumerate() {
            if loop_head[bi] && !skip[bi] {
                self.a.align_loop();
            }
            self.a.bind(self.blocks[bi]);
            let next = (bi + 1..f.blocks.len()).find(|x| !skip[*x]).unwrap_or(usize::MAX);
            if skip[bi] {
                index += b.insts.len();
                if let (0, Some((_, other))) = (bi, resume) {
                    if other != next {
                        self.a.jmp(self.blocks[other]);
                    }
                }
                continue;
            }
            let mut k = 0;
            while k < b.insts.len() {
                let inst = &b.insts[k];
                if let (Inst::Bin(BinOp::FSet(cc), t, x, y), Some(Inst::Br(test @ (Cc::Ne | Cc::Eq), Val::V(u), Val::I(0), yes, no))) = (inst, b.insts.get(k + 1)) {
                    if t == u && self.nuse[*t as usize] == 1 && !matches!(cc, FCc::Eq | FCc::Ne) {
                        let (yes, no) = if *test == Cc::Ne { (*yes, *no) } else { (*no, *yes) };
                        self.float_branch(*cc, *x, *y, yes, no, next);
                        k += 2;
                        index += 2;
                        continue;
                    }
                }
                match inst {
                    Inst::Load(t, m, Sz::Q8 | Sz::Len | Sz::Buf | Sz::Obj | Sz::Ref) if k + 1 < b.insts.len() && self.fusable(*t, m, &b.insts[k + 1]) => self.pending = Some((*t, *m)),
                    _ => self.inst(inst, regalloc::pos_of(index), next),
                }
                k += 1;
                index += 1;
            }
        }
        for stub in std::mem::take(&mut self.stubs) {
            match stub {
                Stub::Release { entry, back, reg, saved } => {
                    self.a.bind(entry);
                    let regs: Vec<u8> = [RAX, RCX, RDX, R8, R9].into_iter().filter(|r| saved >> r & 1 != 0).collect();
                    for r in &regs {
                        self.a.push(*r);
                    }
                    self.a.mov_rr(RCX, reg);
                    if regs.len() % 2 == 1 {
                        self.a.alu_i(5, RSP, 8);
                    }
                    self.call_fn(self.g.free);
                    self.site(0, (regs.len() + regs.len() % 2) as u8);
                    if regs.len() % 2 == 1 {
                        self.a.alu_i(0, RSP, 8);
                    }
                    for r in regs.iter().rev() {
                        self.a.pop(*r);
                    }
                    self.a.jmp(back);
                }
                Stub::Note { entry, back, place } => {
                    self.a.bind(entry);
                    let regs = [RAX, RCX, RDX, R8, R9, R10, R11];
                    for r in regs {
                        self.a.push(r);
                    }
                    self.a.alu_i(5, RSP, 8);
                    self.static_addr(RCX, place);
                    self.call_fn(self.g.ovf_log.unwrap());
                    self.site(self.places.get(&place).copied().unwrap_or(0), 8);
                    self.a.alu_i(0, RSP, 8);
                    for r in regs.iter().rev() {
                        self.a.pop(*r);
                    }
                    self.a.jmp(back);
                }
                Stub::Divide { entry, back, reg } => {
                    self.a.bind(entry);
                    self.a.b(0x48);
                    self.a.b(0x99);
                    self.a.rr(true, &[0xF7], 7, reg);
                    self.a.jmp(back);
                }
                Stub::Trap { entry, msg, place } => {
                    self.a.bind(entry);
                    self.static_addr(RCX, msg);
                    self.static_addr(RDX, place);
                    self.call_fn(self.g.trap);
                    self.site(self.places.get(&place).copied().unwrap_or(0), 0);
                }
            }
        }
        let depth = 8 * self.pushed.len() as u32 + self.frame as u32;
        (self.a, depth)
    }

    /// Records the call just emitted for the stack trace table.
    fn site(&mut self, at: u32, extra: u8) {
        let ret = self.a.code.len() as u32;
        self.a.sites.push((ret, at, extra));
    }

    fn static_addr(&mut self, r: u8, id: usize) {
        let off = self.g.static_at(id, self.statics);
        let at = self.a.rip(0x8D, r);
        self.a.data_fix.push((at, off));
    }

    /// `op reg, [global g of the running thread]`. Linux: the FS base of each thread is its
    /// globals block, so the global is `fs:[8 * g]`. Windows: the `ArbitraryUserPointer` word of
    /// the thread environment block (`gs:[0x28]`) holds the address of the block, so the access
    /// is `mov r11, gs:[0x28]` then `op reg, [r11 + 8 * g]`.
    fn tls(&mut self, op: u8, reg: u8, g: usize) {
        let disp = 8 * g as i32;
        if self.g.linux {
            self.a.b(0x64);
            self.a.rex(true, reg, 0, 0, false);
            self.a.b(op);
            self.a.b((reg & 7) << 3 | 4);
            self.a.b(0x25);
            self.a.d32(disp);
        } else {
            self.a.code.extend_from_slice(&[0x65, 0x4C, 0x8B, 0x1C, 0x25, 0x28, 0, 0, 0]);
            self.a.rm(true, &[op], reg, R11, None, disp);
        }
    }

    fn call_fn(&mut self, idx: usize) {
        if let Some(slot) = self.g.import_of.get(&idx).copied() {
            self.a.b(0xFF);
            self.a.b(0x15);
            self.a.d32(0);
            self.a.iat_fix.push((self.a.code.len() as u32 - 4, slot));
        } else {
            self.a.b(0xE8);
            self.a.d32(0);
            self.a.call_fix.push((self.a.code.len() as u32 - 4, idx));
        }
    }

    fn epilogue(&mut self) {
        if self.frame != 0 {
            self.a.alu_i(0, RSP, self.frame);
        }
        for r in self.pushed.clone().into_iter().rev() {
            self.a.pop(r);
        }
        self.a.b(0xC3);
    }

    fn inst(&mut self, inst: &Inst, pos: u32, next: usize) {
        match inst {
            Inst::Mov(d, v) => match (self.loc(*d), *v) {
                (Loc::Reg(r), v) => self.into(r, v),
                (Loc::Xmm(x), v) => {
                    let from = self.src_x(v, x);
                    self.a.movaps(x, from);
                }
                (Loc::Stack(s), Val::I(c)) if fits32(c) => {
                    let off = self.slot(s);
                    self.a.rm(true, &[0xC7], 0, RSP, None, off);
                    self.a.d32(c as i32);
                }
                (Loc::Stack(s), v) => {
                    let r = self.src(v, S0);
                    let off = self.slot(s);
                    self.a.store(RSP, off, r);
                }
                (Loc::None, _) => {}
            },
            Inst::Bin(op, d, a, b) => self.bin(*op, *d, *a, *b),
            Inst::Un(UnOp::I2F, d, a) => {
                let ra = self.src(*a, S0);
                let x = self.dreg_x(*d);
                // The conversion keeps the upper half of its target: clear it first, so that
                // it does not wait for whatever was there.
                self.a.rr(false, &[0x0F, 0x57], x, x);
                self.a.b(0xF2);
                self.a.rr(true, &[0x0F, 0x2A], x, ra);
                self.fin_x(*d, x);
            }
            Inst::Un(UnOp::F2I, d, a) => {
                let x = self.src_x(*a, 0);
                let rd = self.dreg(*d, S0);
                self.a.b(0xF2);
                self.a.rr(true, &[0x0F, 0x2C], rd, x);
                self.fin(*d, rd);
            }
            Inst::Un(UnOp::Sqrt, d, a) => {
                let y = self.src_x(*a, 0);
                let x = self.dreg_x(*d);
                self.a.sse(0xF2, 0x51, x, y);
                self.fin_x(*d, x);
            }
            Inst::Un(UnOp::FNeg, d, a) if matches!(self.loc(*d), Loc::Xmm(_)) => {
                // Flip the sign bit.
                let y = self.src_x(*a, 0);
                let x = self.dreg_x(*d);
                self.a.mov_ri(S1, i64::MIN);
                self.a.movq_xr(1, S1);
                self.a.movaps(x, y);
                self.a.rr(false, &[0x0F, 0x57], x, 1);
            }
            Inst::Un(op, d, a) => {
                let ra = self.src(*a, S0);
                let rd = self.dreg(*d, S0);
                match op {
                    UnOp::Neg => {
                        self.a.mov_rr(rd, ra);
                        self.a.rr(true, &[0xF7], 3, rd);
                    }
                    UnOp::Not => {
                        self.a.mov_rr(rd, ra);
                        self.a.alu_i(6, rd, 1);
                    }
                    UnOp::FNeg => {
                        // Flip the sign bit.
                        self.a.mov_ri(S1, i64::MIN);
                        self.a.mov_rr(rd, ra);
                        self.a.alu(0x31, rd, S1);
                    }
                    UnOp::I2F | UnOp::F2I | UnOp::Sqrt => unreachable!(),
                    UnOp::Sext32 => self.a.rr(true, &[0x63], rd, ra),
                }
                self.fin(*d, rd);
            }
            Inst::Load(d, m, sz) => {
                let (base, idx, disp) = self.mem(m);
                if let (Loc::Xmm(x), Sz::Q8 | Sz::Obj) = (self.loc(*d), sz) {
                    self.a.load_x(x, base, idx, disp);
                    return;
                }
                let rd = self.dreg(*d, S0);
                match sz {
                    Sz::Q8 | Sz::Len | Sz::Buf | Sz::Obj | Sz::Ref => self.a.rm(true, &[0x8B], rd, base, idx, disp),
                    Sz::B1 => self.a.rm(false, &[0x0F, 0xB6], rd, base, idx, disp),
                    Sz::D4 => self.a.rm(true, &[0x63], rd, base, idx, disp),
                }
                self.fin(*d, rd);
            }
            Inst::Store(m, v, sz) => {
                let home = match v {
                    Val::V(x) => match self.loc(*x) {
                        Loc::Reg(r) => Some(r),
                        _ => None,
                    },
                    Val::I(_) => None,
                };
                let imm = match v {
                    Val::I(c) if fits32(*c) => Some(*c as i32),
                    _ => None,
                };
                let (mut base, mut idx, mut disp) = self.mem(m);
                if let (Val::V(x), Sz::Q8 | Sz::Obj) = (v, sz) {
                    if let Loc::Xmm(x) = self.loc(*x) {
                        self.a.store_x(x, base, idx, disp);
                        return;
                    }
                }
                let reg = if home.is_some() {
                    home
                } else if imm.is_some() {
                    None
                } else {
                    // The value needs a scratch register too: fold the address into one first.
                    if matches!(idx, Some((S1, _))) {
                        self.a.lea(S0, base, idx, disp);
                        (base, idx, disp) = (S0, None, 0);
                    }
                    Some(self.src(*v, S1))
                };
                match (sz, reg) {
                    (Sz::Q8 | Sz::Len | Sz::Buf | Sz::Obj | Sz::Ref, Some(r)) => self.a.rm(true, &[0x89], r, base, idx, disp),
                    (Sz::D4, Some(r)) => self.a.rm(false, &[0x89], r, base, idx, disp),
                    (Sz::B1, Some(r)) => self.a.rmf(false, (4..8).contains(&r), &[0x88], r, base, idx, disp),
                    (Sz::Q8 | Sz::Len | Sz::Buf | Sz::Obj | Sz::Ref, None) => {
                        self.a.rm(true, &[0xC7], 0, base, idx, disp);
                        self.a.d32(imm.unwrap());
                    }
                    (Sz::D4, None) => {
                        self.a.rm(false, &[0xC7], 0, base, idx, disp);
                        self.a.d32(imm.unwrap());
                    }
                    (Sz::B1, None) => {
                        self.a.rm(false, &[0xC6], 0, base, idx, disp);
                        self.a.b(imm.unwrap() as u8);
                    }
                }
            }
            // Globals live in a block per thread, reached through the thread's TLS (see `tls`).
            Inst::LoadG(d, g) => {
                let rd = self.dreg(*d, S0);
                self.tls(0x8B, rd, *g);
                self.fin(*d, rd);
            }
            Inst::StoreG(g, v) => {
                let r = self.src(*v, S0);
                self.tls(0x89, r, *g);
            }
            Inst::Static(d, id) => {
                let rd = self.dreg(*d, S0);
                self.static_addr(rd, *id);
                self.fin(*d, rd);
            }
            Inst::FnAddr(d, i) => {
                let rd = self.dreg(*d, S0);
                let at = self.a.rip(0x8D, rd);
                self.a.call_fix.push((at, *i));
                self.fin(*d, rd);
            }
            Inst::Retain(v, nullable) => {
                let r = self.src(*v, S1);
                let skip = self.a.label();
                if *nullable {
                    self.a.alu(0x85, r, r);
                    self.a.jcc(Cc::Eq, skip);
                }
                self.a.rm(false, &[0xFF], 0, r, None, -8);
                self.a.bind(skip);
            }
            Inst::Release(v, nullable) => {
                let r = self.src(*v, S1);
                let back = self.a.label();
                let entry = self.a.label();
                if *nullable {
                    self.a.alu(0x85, r, r);
                    self.a.jcc(Cc::Eq, back);
                }
                self.a.rm(false, &[0xFF], 1, r, None, -8);
                self.a.jcc(Cc::Eq, entry);
                self.a.bind(back);
                let saved = self.live_across(pos);
                self.stubs.push(Stub::Release { entry, back, reg: r, saved });
            }
            Inst::Call { dst, err, f: callee, args, at } => {
                for (k, a) in args.iter().enumerate().skip(4) {
                    let off = 8 * k as i32;
                    match *a {
                        Val::I(c) if fits32(c) => {
                            self.a.rm(true, &[0xC7], 0, RSP, None, off);
                            self.a.d32(c as i32);
                        }
                        a => {
                            let r = self.src(a, S0);
                            self.a.store(RSP, off, r);
                        }
                    }
                }
                let mut m: Vec<(u8, Src)> = args.iter().take(4).enumerate().map(|(k, a)| (ARG_REGS[k], self.val_src(*a))).collect();
                match callee {
                    Callee::Func(i) => {
                        self.pmove(m);
                        self.call_fn(*i);
                    }
                    Callee::Value(v) => {
                        m.push((S0, self.val_src(*v)));
                        self.pmove(m);
                        self.a.rr(false, &[0xFF], 2, S0);
                    }
                }
                self.site(*at, 0);
                let mut m = Vec::new();
                for (v, r) in [(dst, RAX), (err, RDX)] {
                    let Some(v) = v else { continue };
                    match self.loc(*v) {
                        Loc::Reg(d) => m.push((d, Src::Reg(r))),
                        Loc::Stack(s) => {
                            let off = self.slot(s);
                            self.a.store(RSP, off, r);
                        }
                        Loc::Xmm(x) => self.a.movq_xr(x, r),
                        Loc::None => {}
                    }
                }
                self.pmove(m);
            }
            Inst::TrapIf(cc, a, b, msg, place) => {
                if let (Val::I(x), Val::I(y)) = (*a, *b) {
                    if !cc.eval(x, y) {
                        return;
                    }
                }
                self.cmp(*a, *b);
                let entry = self.trap_entry(*msg, *place);
                self.a.jcc(*cc, entry);
            }
            Inst::Copy(d, s, n) => {
                // rep movsb
                let m = vec![(RDI, self.val_src(*d)), (RSI, self.val_src(*s)), (RCX, self.val_src(*n))];
                self.pmove(m);
                self.a.b(0xF3);
                self.a.b(0xA4);
            }
            Inst::Fill(d, n, v) => {
                // rep stosb
                let m = vec![(RDI, self.val_src(*d)), (RCX, self.val_src(*n)), (RAX, self.val_src(*v))];
                self.pmove(m);
                self.a.b(0xF3);
                self.a.b(0xAA);
            }
            Inst::Syscall(d, args) => {
                // Number in rax, arguments in rdi, rsi, rdx, r10, r8, r9. The kernel changes rcx and r11.
                let regs = [RAX, RDI, RSI, RDX, R10, R8, R9];
                let m: Vec<(u8, Src)> = regs.iter().zip(args.iter()).map(|(r, a)| (*r, self.val_src(*a))).collect();
                self.pmove(m);
                self.a.b(0x0F);
                self.a.b(0x05);
                self.fin(*d, RAX);
            }
            Inst::Jmp(t) => {
                if *t != next {
                    self.a.jmp(self.blocks[*t]);
                }
            }
            Inst::Br(cc, a, b, t, e) => {
                if let (Val::I(x), Val::I(y)) = (*a, *b) {
                    let to = if cc.eval(x, y) { *t } else { *e };
                    if to != next {
                        self.a.jmp(self.blocks[to]);
                    }
                    return;
                }
                self.cmp(*a, *b);
                if *e == next {
                    self.a.jcc(*cc, self.blocks[*t]);
                } else if *t == next {
                    self.a.jcc(cc.negate(), self.blocks[*e]);
                } else {
                    self.a.jcc(*cc, self.blocks[*t]);
                    self.a.jmp(self.blocks[*e]);
                }
            }
            Inst::Ret(v, e) => {
                let mut m = Vec::new();
                if let Some(v) = v {
                    m.push((RAX, self.val_src(*v)));
                }
                if let Some(e) = e {
                    m.push((RDX, self.val_src(*e)));
                }
                self.pmove(m);
                self.epilogue();
            }
        }
    }

    /// Compares two floats and jumps. `ja` and `jae` are not taken when either is NaN, and
    /// their opposites are, so a comparison with NaN is false both ways round.
    fn float_branch(&mut self, cc: FCc, a: Val, b: Val, yes: usize, no: usize, next: usize) {
        let (xa, xb) = (self.src_x(a, 0), self.src_x(b, 1));
        let (x, y) = if matches!(cc, FCc::Lt | FCc::Le) { (xb, xa) } else { (xa, xb) };
        let cc = if matches!(cc, FCc::Lt | FCc::Gt) { Cc::Ugt } else { Cc::Uge };
        self.a.sse(0x66, 0x2E, x, y);
        if yes == next {
            self.a.jcc(cc.negate(), self.blocks[no]);
        } else {
            self.a.jcc(cc, self.blocks[yes]);
            if no != next {
                self.a.jmp(self.blocks[no]);
            }
        }
    }

    /// The label of the stub that stops the program with this message and place, shared by
    /// every check of the function that has both.
    fn trap_entry(&mut self, msg: usize, place: usize) -> u32 {
        if let Some(l) = self.traps.get(&(msg, place)) {
            return *l;
        }
        let l = self.a.label();
        self.traps.insert((msg, place), l);
        self.stubs.push(Stub::Trap { entry: l, msg, place });
        l
    }

    /// `jo` to the overflow stub of the place.
    fn jo(&mut self, place: usize) {
        if self.g.ovf_log.is_some() {
            let (entry, back) = (self.a.label(), self.a.label());
            self.a.jump(&[0x0F, 0x80], 0x70, entry);
            self.a.bind(back);
            self.stubs.push(Stub::Note { entry, back, place });
            return;
        }
        let entry = self.trap_entry(self.g.ovf_msg, place);
        self.a.jump(&[0x0F, 0x80], 0x70, entry);
    }

    /// `+ - *` that stop the program when the signed result does not fit. The result is
    /// computed with instructions that set the overflow flag (no `lea`, no `neg`), then `jo`.
    fn checked(&mut self, op: BinOp, place: usize, d: V, a: Val, b: Val) {
        let commutes = op != BinOp::Sub;
        let (a, b) = if commutes && matches!(a, Val::I(_)) { (b, a) } else { (a, b) };
        let ra = self.src(a, S0);
        let rd = self.dreg(d, S0);
        let imm = match b {
            Val::I(c) if fits32(c) && c != i32::MIN as i64 => Some(c as i32),
            _ => None,
        };
        // The register the result is computed in, then moved to rd after the jump.
        let mut w = rd;
        if let Some(c) = imm {
            match op {
                BinOp::Mul => {
                    self.a.rr(true, if (-128..=127).contains(&c) { &[0x6B] } else { &[0x69] }, rd, ra);
                    if (-128..=127).contains(&c) {
                        self.a.b(c as u8);
                    } else {
                        self.a.d32(c);
                    }
                }
                _ => {
                    self.a.mov_rr(rd, ra);
                    self.a.alu_i(if op == BinOp::Add { 0 } else { 5 }, rd, c);
                }
            }
        } else {
            let rb = self.src(b, S1);
            if rd == rb && rd != ra {
                if commutes {
                    self.a.rr(true, if op == BinOp::Mul { &[0x0F, 0xAF] } else { &[0x03] }, rd, ra);
                } else {
                    // d = a - d: work in the scratch register.
                    w = S0;
                    self.a.mov_rr(S0, ra);
                    self.a.alu(0x29, S0, rb);
                }
            } else {
                self.a.mov_rr(rd, ra);
                if op == BinOp::Mul {
                    self.a.rr(true, &[0x0F, 0xAF], rd, rb);
                } else {
                    self.a.alu(alu_op(op), rd, rb);
                }
            }
        }
        self.jo(place);
        self.a.mov_rr(rd, w);
        self.fin(d, rd);
    }

    fn bin(&mut self, op: BinOp, d: V, a: Val, b: Val) {
        if let Some((t, m)) = self.pending.take() {
            // `d = a op [memory]`
            let a = if b == Val::V(t) { a } else { b };
            let (ra, rd) = (self.reg_of(a).unwrap(), self.reg_of(Val::V(d)).unwrap());
            let (base, idx, disp) = self.mem(&m);
            self.a.mov_rr(rd, ra);
            let plain = op.checked().map_or(op, |c| c.0);
            self.a.rm(true, &[alu_op(plain) + 2], rd, base, idx, disp);
            if let Some((_, place)) = op.checked() {
                self.jo(place);
            }
            return;
        }
        if let Some((plain, place)) = op.checked() {
            self.checked(plain, place, d, a, b);
            return;
        }
        match op {
            BinOp::Add | BinOp::Sub | BinOp::Mul | BinOp::And | BinOp::Or | BinOp::Xor => {
                let commutes = op != BinOp::Sub;
                let (a, b) = if commutes && matches!(a, Val::I(_)) { (b, a) } else { (a, b) };
                let ra = self.src(a, S0);
                let rd = self.dreg(d, S0);
                let imm = match b {
                    Val::I(c) if fits32(c) && c != i32::MIN as i64 => Some(c as i32),
                    _ => None,
                };
                if let Some(c) = imm {
                    match op {
                        BinOp::Add | BinOp::Sub => {
                            let c = if op == BinOp::Sub { -c } else { c };
                            if rd == ra {
                                self.a.add_i(rd, c);
                            } else {
                                self.a.lea(rd, ra, None, c);
                            }
                        }
                        BinOp::Mul => {
                            self.a.rr(true, if (-128..=127).contains(&c) { &[0x6B] } else { &[0x69] }, rd, ra);
                            if (-128..=127).contains(&c) {
                                self.a.b(c as u8);
                            } else {
                                self.a.d32(c);
                            }
                        }
                        _ => {
                            self.a.mov_rr(rd, ra);
                            self.a.alu_i(alu_ext(op), rd, c);
                        }
                    }
                } else {
                    let rb = self.src(b, S1);
                    match op {
                        BinOp::Add if rd != ra && rd != rb => self.a.lea(rd, ra, Some((rb, 1)), 0),
                        BinOp::Sub if rd == rb && rd != ra => {
                            // d = a - d
                            self.a.rr(true, &[0xF7], 3, rd);
                            self.a.alu(0x01, rd, ra);
                        }
                        BinOp::Mul => {
                            let other = if rd == rb { ra } else { rb };
                            if rd != rb {
                                self.a.mov_rr(rd, ra);
                            }
                            self.a.rr(true, &[0x0F, 0xAF], rd, other);
                        }
                        _ => {
                            let other = if rd == rb && commutes { ra } else { rb };
                            if !(rd == rb && commutes) {
                                self.a.mov_rr(rd, ra);
                            }
                            self.a.alu(alu_op(op), rd, other);
                        }
                    }
                }
                self.fin(d, rd);
            }
            BinOp::Min | BinOp::Max => {
                let (mut ra, mut rb) = (self.src(a, S0), self.src(b, S1));
                let rd = self.dreg(d, S0);
                if rd == rb {
                    std::mem::swap(&mut ra, &mut rb);
                }
                self.a.mov_rr(rd, ra);
                self.a.alu(0x39, rd, rb);
                self.a.rr(true, &[0x0F, if op == BinOp::Min { 0x4F } else { 0x4C }], rd, rb);
                self.fin(d, rd);
            }
            BinOp::Rol32 => {
                // 32-bit forms of rol, which also clear the upper half.
                if let Val::I(c) = b {
                    let ra = self.src(a, S0);
                    let rd = self.dreg(d, S0);
                    self.a.rr(false, &[0x8B], rd, ra);
                    if c & 31 != 0 {
                        self.a.rr(false, &[0xC1], 0, rd);
                        self.a.b((c & 31) as u8);
                    }
                    self.fin(d, rd);
                } else {
                    self.into(S0, a);
                    self.into(RCX, b);
                    self.a.rr(false, &[0x8B], S0, S0);
                    self.a.rr(false, &[0xD3], 0, S0);
                    self.fin(d, S0);
                }
            }
            BinOp::Shl | BinOp::Sar | BinOp::Shr => {
                let ext = match op {
                    BinOp::Shl => 4,
                    BinOp::Shr => 5,
                    _ => 7,
                };
                if let Val::I(c) = b {
                    let ra = self.src(a, S0);
                    let rd = self.dreg(d, S0);
                    self.a.mov_rr(rd, ra);
                    self.a.shift_i(ext, rd, (c & 63) as u8);
                    self.fin(d, rd);
                } else {
                    // The count goes in cl. Work in a scratch register, since the result may live in rcx.
                    self.into(S0, a);
                    self.into(RCX, b);
                    self.a.rr(true, &[0xD3], ext, S0);
                    self.fin(d, S0);
                }
            }
            BinOp::Div | BinOp::Rem | BinOp::MulH => {
                // rdx:rax is fixed. Keep the second operand away from both.
                let rb = match self.val_src(b) {
                    Src::Reg(r) if r != RAX && r != RDX => r,
                    _ => {
                        self.into(S1, b);
                        S1
                    }
                };
                self.into(RAX, a);
                if op == BinOp::MulH {
                    self.a.rr(true, &[0xF7], 5, rb);
                } else {
                    // When both operands fit in 32 bits and are not negative, a 32-bit
                    // unsigned divide gives the same result and is several times faster.
                    let slow = self.a.label();
                    let done = self.a.label();
                    self.a.mov_rr(S0, RAX);
                    self.a.alu(0x09, S0, rb);
                    self.a.shift_i(5, S0, 32);
                    self.a.jcc(Cc::Ne, slow);
                    self.a.rr(false, &[0x31], RDX, RDX);
                    self.a.rr(false, &[0xF7], 6, rb);
                    self.a.bind(done);
                    self.stubs.push(Stub::Divide { entry: slow, back: done, reg: rb });
                }
                self.fin(d, if op == BinOp::Div { RAX } else { RDX });
            }
            BinOp::AddO(_) | BinOp::SubO(_) | BinOp::MulO(_) => unreachable!(),
            BinOp::Set(cc) => {
                self.cmp(a, b);
                let rd = self.dreg(d, S0);
                self.a.rr8(&[0x0F, 0x90 | cc_code(cc)], 0, rd);
                self.a.rr8(&[0x0F, 0xB6], rd, rd);
                self.fin(d, rd);
            }
            BinOp::FAdd | BinOp::FSub | BinOp::FMul | BinOp::FDiv => {
                let (xa, xb) = (self.src_x(a, 0), self.src_x(b, 1));
                let xd = self.dreg_x(d);
                let code = match op {
                    BinOp::FAdd => 0x58,
                    BinOp::FSub => 0x5C,
                    BinOp::FMul => 0x59,
                    _ => 0x5E,
                };
                if xd == xb && xd != xa {
                    if matches!(op, BinOp::FAdd | BinOp::FMul) {
                        self.a.sse(0xF2, code, xd, xa);
                    } else {
                        self.a.movaps(0, xa);
                        self.a.sse(0xF2, code, 0, xb);
                        self.a.movaps(xd, 0);
                    }
                } else {
                    self.a.movaps(xd, xa);
                    self.a.sse(0xF2, code, xd, xb);
                }
                self.fin_x(d, xd);
            }
            BinOp::FSet(_) => {
                let (xa, xb) = (self.src_x(a, 0), self.src_x(b, 1));
                let rd = self.dreg(d, S0);
                match op {
                    BinOp::FSet(cc) => {
                        // Comparisons are false when either side is NaN, except `!=`.
                        let (x, y, set, parity) = match cc {
                            FCc::Lt => (xb, xa, 0x97, None),
                            FCc::Le => (xb, xa, 0x93, None),
                            FCc::Gt => (xa, xb, 0x97, None),
                            FCc::Ge => (xa, xb, 0x93, None),
                            FCc::Eq => (xa, xb, 0x94, Some((0x9B, 0x20))),
                            FCc::Ne => (xa, xb, 0x95, Some((0x9A, 0x08))),
                        };
                        self.a.sse(0x66, 0x2E, x, y);
                        self.a.rr8(&[0x0F, set], 0, S0);
                        if let Some((setp, combine)) = parity {
                            self.a.rr8(&[0x0F, setp], 0, S1);
                            self.a.rr8(&[combine], S1, S0);
                        }
                        self.a.rr8(&[0x0F, 0xB6], rd, S0);
                        self.fin(d, rd);
                        return;
                    }
                    _ => unreachable!(),
                }
            }
        }
    }
}

fn alu_op(op: BinOp) -> u8 {
    match op {
        BinOp::Add => 0x01,
        BinOp::Or => 0x09,
        BinOp::And => 0x21,
        BinOp::Sub => 0x29,
        _ => 0x31,
    }
}

fn alu_ext(op: BinOp) -> u8 {
    match op {
        BinOp::Add => 0,
        BinOp::Or => 1,
        BinOp::And => 4,
        BinOp::Sub => 5,
        _ => 6,
    }
}
