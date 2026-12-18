//! Checked tree to x86-64 machine code (Windows calling convention).
//!
//! Every value is one 64-bit word. Expressions leave their result in rax and
//! use the machine stack for temporaries. Fallible functions return the error
//! string in rdx (zero means success).
//!
//! Memory: every heap object carries a reference count. An expression of a
//! counted type yields an owned reference; whoever receives it stores it or
//! releases it. Parameters are borrowed from the caller. Locals own what they
//! hold and release it when their block ends or when control leaves early.

use crate::ast::*;
use crate::diag::Pos;
use crate::pe::Target;
use std::collections::HashMap;

pub struct Output {
    pub code: Vec<u8>,
    pub data: Vec<u8>,
    pub fixups: Vec<(usize, Target)>,
    pub imports: Vec<(String, String)>,
}

struct Loop {
    breaks: Vec<usize>,
    continues: Vec<usize>,
    /// Stack depth at loop entry.
    depth: i64,
    /// Owned slots above these marks are released by `break` and `continue`.
    break_mark: usize,
    cont_mark: usize,
    temps_mark: usize,
}

struct Gen<'a> {
    prog: &'a Program,
    code: Vec<u8>,
    data: Vec<u8>,
    fixups: Vec<(usize, Target)>,
    imports: Vec<(String, String)>,
    /// Function name to index in `prog.funcs`.
    index: HashMap<&'a str, usize>,
    /// Import slot for each extern function index.
    import_of: HashMap<usize, usize>,
    fn_off: Vec<usize>,
    calls: Vec<(usize, usize)>,
    strs: HashMap<Vec<u8>, usize>,
    /// Shared constant objects for enum variants without payload.
    tags: HashMap<usize, usize>,
    global_off: Vec<usize>,
    /// Type id stored in the header of each struct and enum object.
    tids: HashMap<&'a str, u32>,
    /// Words currently pushed on the stack inside the function body.
    depth: i64,
    nparams: usize,
    fallible: bool,
    ret_ok: Vec<usize>,
    ret: Vec<usize>,
    loops: Vec<Loop>,
    frame: i32,
    /// Register holding each slot, when the slot was promoted out of the stack.
    reg_of: Vec<Option<u8>>,
    /// Promoted registers in use by the current function, with their save offsets from rbp.
    saved: Vec<(u8, i32)>,
    slot_types: &'a [Type],
    /// Slots that currently own a counted reference, innermost last.
    owned: Vec<usize>,
    /// rbp-relative locations of owned temporaries waiting on the machine stack.
    temps: Vec<i32>,
    /// Frame slot that parks a result while locals are released.
    ret_tmp: i32,
}

/// Callee-saved registers available for locals: rbx, r12, r13, r14, r15.
const LOCAL_REGS: [u8; 5] = [3, 12, 13, 14, 15];

/// Argument registers of the Windows x64 convention: rcx, rdx, r8, r9.
const ARG_REGS: [u8; 4] = [1, 2, 8, 9];

/// Type ids with a fixed meaning for the runtime's `__free`.
const TID_REF_LIST: u32 = 1;
const FIRST_USER_TID: usize = 3;

/// Count of a static object: large enough never to reach zero.
const IMMORTAL: u32 = 0x4000_0000;

/// Some(nullable) when values of this type are reference counted.
fn counted(t: &Type) -> Option<bool> {
    match t {
        Type::Opt(_) | Type::NoneT => Some(true),
        Type::EmptyList => Some(false),
        t if t.is_ref() => Some(false),
        _ => None,
    }
}

pub fn generate(prog: &Program) -> Output {
    let mut g = Gen {
        prog,
        code: Vec::new(),
        data: Vec::new(),
        fixups: Vec::new(),
        imports: Vec::new(),
        index: HashMap::new(),
        import_of: HashMap::new(),
        fn_off: vec![0; prog.funcs.len()],
        calls: Vec::new(),
        strs: HashMap::new(),
        tags: HashMap::new(),
        global_off: Vec::new(),
        tids: HashMap::new(),
        depth: 0,
        nparams: 0,
        fallible: false,
        ret_ok: Vec::new(),
        ret: Vec::new(),
        loops: Vec::new(),
        frame: 0,
        reg_of: Vec::new(),
        saved: Vec::new(),
        slot_types: &[],
        owned: Vec::new(),
        temps: Vec::new(),
        ret_tmp: 0,
    };
    for (i, f) in prog.funcs.iter().enumerate() {
        g.index.insert(&f.name, i);
    }
    // Keep only what the program can reach from its entry point.
    let mut live = vec![false; prog.funcs.len()];
    let mut work: Vec<usize> = ["__entry", "__trap", "__alloc", "__free"].iter().filter_map(|n| g.index.get(n).copied()).collect();
    while let Some(i) = work.pop() {
        if std::mem::replace(&mut live[i], true) {
            continue;
        }
        let mut names = Vec::new();
        calls_in_stmts(&prog.funcs[i].body, &mut names);
        work.extend(names.iter().filter_map(|n| g.index.get(n.as_str()).copied()));
    }
    for (i, f) in prog.funcs.iter().enumerate() {
        if let (true, Some(dll)) = (live[i], &f.ext) {
            g.import_of.insert(i, g.imports.len());
            g.imports.push((dll.clone(), f.sym.clone()));
        }
    }
    for _ in &prog.globals {
        g.global_off.push(g.data.len());
        g.data.extend([0u8; 8]);
    }

    // Type table read by `__free`: an index by type id, then one descriptor per type.
    // Struct: [2][mask of counted fields]. Enum: [3][mask of counted payload fields per variant].
    let ntypes = FIRST_USER_TID + prog.structs.len() + prog.enums.len();
    let mut table: Vec<u64> = vec![0; ntypes];
    for (i, s) in prog.structs.iter().enumerate() {
        let tid = FIRST_USER_TID + i;
        g.tids.insert(&s.name, tid as u32);
        table[tid] = table.len() as u64;
        let mask = s.fields.iter().enumerate().fold(0u64, |m, (j, f)| if counted(&f.1).is_some() && j < 64 { m | (1 << j) } else { m });
        table.extend([2, mask]);
    }
    for (i, e) in prog.enums.iter().enumerate() {
        let tid = FIRST_USER_TID + prog.structs.len() + i;
        g.tids.insert(&e.name, tid as u32);
        table[tid] = table.len() as u64;
        table.push(3);
        for (_, tys) in &e.variants {
            let mask = tys.iter().enumerate().fold(0u64, |m, (j, t)| if counted(t).is_some() && j < 64 { m | (1 << j) } else { m });
            table.push(mask);
        }
    }
    let types_off = g.data.len();
    for w in &table {
        g.data.extend_from_slice(&w.to_le_bytes());
    }

    // Process entry: publish the type table, align the stack and enter `__entry`, which never returns.
    if let Some(i) = prog.globals.iter().position(|v| v.0 == "__types") {
        g.rip_data(&[0x48, 0x8D, 0x05], types_off);
        let off = g.global_off[i];
        g.rip_data(&[0x48, 0x89, 0x05], off);
    }
    // A Linux process starts with argc, argv and envp at rsp, which is a multiple of 16 there.
    // Keep that address for the library, then match the alignment of a Windows entry.
    if let Some(i) = prog.globals.iter().position(|v| v.0 == "__sp0") {
        let off = g.global_off[i];
        g.rip_data(&[0x48, 0x89, 0x25], off);
        g.emit(&[0x48, 0x83, 0xEC, 0x08]);
    }
    g.emit(&[0x48, 0x83, 0xEC, 0x28]);
    let entry = g.index["__entry"];
    g.emit(&[0xE8]);
    g.calls.push((g.code.len(), entry));
    g.emit(&[0, 0, 0, 0, 0xCC]);
    for (i, f) in prog.funcs.iter().enumerate() {
        if f.ext.is_none() && live[i] {
            g.fn_off[i] = g.code.len();
            g.func(f);
        }
    }
    for (at, f) in std::mem::take(&mut g.calls) {
        let rel = g.fn_off[f] as i64 - (at as i64 + 4);
        g.code[at..at + 4].copy_from_slice(&(rel as i32).to_le_bytes());
    }
    Output { code: g.code, data: g.data, fixups: g.fixups, imports: g.imports }
}

impl<'a> Gen<'a> {
    fn emit(&mut self, b: &[u8]) {
        self.code.extend_from_slice(b);
    }
    fn emit32(&mut self, v: i32) {
        self.code.extend_from_slice(&v.to_le_bytes());
    }

    fn push(&mut self) {
        self.emit(&[0x50]);
        self.depth += 1;
    }
    fn pop_rax(&mut self) {
        self.emit(&[0x58]);
        self.depth -= 1;
    }
    fn pop_rcx(&mut self) {
        self.emit(&[0x59]);
        self.depth -= 1;
    }

    /// Emits a jump with the given opcode bytes and returns the patch position.
    fn jump(&mut self, op: &[u8]) -> usize {
        self.emit(op);
        self.emit32(0);
        self.code.len() - 4
    }
    fn jmp(&mut self) -> usize {
        self.jump(&[0xE9])
    }
    fn jz(&mut self) -> usize {
        self.jump(&[0x0F, 0x84])
    }
    fn jnz(&mut self) -> usize {
        self.jump(&[0x0F, 0x85])
    }
    fn land(&mut self, at: usize) {
        let rel = self.code.len() as i64 - (at as i64 + 4);
        self.code[at..at + 4].copy_from_slice(&(rel as i32).to_le_bytes());
    }
    fn jmp_back(&mut self, target: usize) {
        self.emit(&[0xE9]);
        let rel = target as i64 - (self.code.len() as i64 + 4);
        self.emit32(rel as i32);
    }
    fn test_rax(&mut self) {
        self.emit(&[0x48, 0x85, 0xC0]);
    }

    fn disp(&self, slot: usize) -> i32 {
        if slot < self.nparams {
            16 + 8 * slot as i32
        } else {
            -8 * (slot - self.nparams + 1) as i32
        }
    }

    /// `op reg64, r/m64` (or the reverse for 0x89) between a register and a slot,
    /// which is either a promoted register or a stack location.
    fn slot_op(&mut self, op: &[u8], reg: u8, slot: usize) {
        let rex = 0x48 | ((reg >> 3) << 2);
        match self.reg_of[slot] {
            Some(r) => {
                self.emit(&[rex | (r >> 3)]);
                self.emit(op);
                self.emit(&[0xC0 | ((reg & 7) << 3) | (r & 7)]);
            }
            None => {
                self.emit(&[rex]);
                self.emit(op);
                self.emit(&[0x85 | ((reg & 7) << 3)]);
                self.emit32(self.disp(slot));
            }
        }
    }
    /// Loads the raw word of a slot, without touching its count.
    fn load(&mut self, slot: usize) {
        self.slot_op(&[0x8B], 0, slot);
    }
    fn store(&mut self, slot: usize) {
        self.slot_op(&[0x89], 0, slot);
    }
    fn load_rcx(&mut self, slot: usize) {
        self.slot_op(&[0x8B], 1, slot);
    }
    fn store_rdx(&mut self, slot: usize) {
        self.slot_op(&[0x89], 2, slot);
    }
    fn inc(&mut self, slot: usize) {
        match self.reg_of[slot] {
            Some(r) => self.emit(&[0x48 | (r >> 3), 0xFF, 0xC0 | (r & 7)]),
            None => {
                self.emit(&[0x48, 0xFF, 0x85]);
                self.emit32(self.disp(slot));
            }
        }
    }

    // ---- reference counts ----

    /// Adds a reference to the object in rax.
    fn retain_rax(&mut self, nullable: bool) {
        let skip = if nullable {
            self.test_rax();
            Some(self.jz())
        } else {
            None
        };
        self.emit(&[0xFF, 0x40, 0xF8]);
        if let Some(at) = skip {
            self.land(at);
        }
    }

    /// Drops a reference to the object in rcx and frees it when it was the last one.
    /// Clobbers the volatile registers.
    fn release_rcx(&mut self, nullable: bool) {
        let skip = if nullable {
            self.emit(&[0x48, 0x85, 0xC9]);
            Some(self.jz())
        } else {
            None
        };
        self.emit(&[0xFF, 0x49, 0xF8]);
        let alive = self.jnz();
        let words = 4 + (self.depth & 1);
        self.emit(&[0x48, 0x81, 0xEC]);
        self.emit32(words as i32 * 8);
        let f = self.index["__free"];
        self.call_fn(f);
        self.emit(&[0x48, 0x81, 0xC4]);
        self.emit32(words as i32 * 8);
        self.land(alive);
        if let Some(at) = skip {
            self.land(at);
        }
    }

    /// With an owned object on top of the stack and a result in rax: releases the object, keeps rax.
    fn release_under(&mut self) {
        self.pop_rcx();
        self.push();
        self.release_rcx(true);
        self.pop_rax();
    }

    /// rbp-relative location of the k-th word above the current stack top.
    fn temp_at(&self, k: i64) -> i32 {
        (-(self.frame as i64 + 8 * self.depth) + 8 * k) as i32
    }

    fn hold_temp(&mut self, k: i64) {
        let at = self.temp_at(k);
        self.temps.push(at);
    }

    /// Releases pending temporaries and owned slots above the given marks. State is not changed,
    /// because the code after an early exit still needs them on the normal path.
    fn release_range(&mut self, owned_from: usize, temps_from: usize) {
        for k in (temps_from..self.temps.len()).rev() {
            let d = self.temps[k];
            self.emit(&[0x48, 0x8B, 0x8D]);
            self.emit32(d);
            self.release_rcx(true);
        }
        for k in (owned_from..self.owned.len()).rev() {
            let slot = self.owned[k];
            self.load_rcx(slot);
            self.release_rcx(true);
        }
    }

    /// Evaluates a counted expression. Returns true when rax holds an owned reference that the
    /// caller must release, false when it is borrowed from a local or is a static object.
    fn eval_ref(&mut self, e: &'a Expr) -> bool {
        match &e.kind {
            EK::Local(slot) => {
                self.load(*slot);
                false
            }
            EK::Str(_) | EK::None => {
                self.expr(e);
                false
            }
            EK::EnumLit(_, args) if args.is_empty() => {
                self.expr(e);
                false
            }
            _ => {
                self.expr(e);
                counted(&e.ty).is_some()
            }
        }
    }

    fn set_tid(&mut self, tid: u32) {
        self.emit(&[0xC7, 0x40, 0xFC]);
        self.emit32(tid as i32);
    }

    // ---- operands and conditions ----

    /// True when the expression can be loaded into a register without touching rax.
    fn simple(e: &Expr) -> bool {
        match &e.kind {
            EK::Int(v) => *v >= i32::MIN as i64 && *v <= i32::MAX as i64,
            EK::Bool(_) | EK::None | EK::Local(_) => true,
            _ => false,
        }
    }

    fn simple_into_rcx(&mut self, e: &Expr) {
        self.simple_into(e, 1);
    }

    /// Loads a constant or a local into any register without touching rax.
    fn simple_into(&mut self, e: &Expr, reg: u8) {
        let value = match &e.kind {
            EK::Int(v) => *v as i32,
            EK::Bool(b) => *b as i32,
            EK::None => 0,
            EK::Local(slot) => return self.slot_op(&[0x8B], reg, *slot),
            _ => unreachable!(),
        };
        self.emit(&[0x48 | (reg >> 3), 0xC7, 0xC0 | (reg & 7)]);
        self.emit32(value);
    }

    /// Evaluates two uncounted operands: left in rax, right in rcx.
    fn operands(&mut self, l: &'a Expr, r: &'a Expr) {
        if Self::simple(r) {
            self.expr(l);
            self.simple_into_rcx(r);
        } else if Self::simple(l) {
            // The left side has no effects, so the right side may be computed first.
            self.expr(r);
            self.emit(&[0x48, 0x89, 0xC1]);
            self.expr(l);
        } else {
            self.expr(l);
            self.push();
            self.expr(r);
            self.emit(&[0x48, 0x89, 0xC1]);
            self.pop_rax();
        }
    }

    /// Emits jumps taken when `c` evaluates to `when`; returns the positions to patch.
    fn cond_jump(&mut self, c: &'a Expr, when: bool) -> Vec<usize> {
        match &c.kind {
            EK::Bool(b) => {
                if *b == when {
                    vec![self.jmp()]
                } else {
                    Vec::new()
                }
            }
            EK::Unary("!", x) => self.cond_jump(x, !when),
            EK::Binary(op, l, r) if (*op == "&&") == !when && (*op == "&&" || *op == "||") => {
                // `a && b` is false, or `a || b` is true, as soon as either side decides it.
                let mut out = self.cond_jump(l, when);
                out.extend(self.cond_jump(r, when));
                out
            }
            EK::Binary(op, l, r) if *op == "&&" || *op == "||" => {
                let skip = self.cond_jump(l, !when);
                let out = self.cond_jump(r, when);
                for at in skip {
                    self.land(at);
                }
                out
            }
            EK::Binary(op, l, r)
                if matches!(*op, "==" | "!=" | "<" | "<=" | ">" | ">=") && l.ty != Type::Float && counted(&l.ty).is_none() && counted(&r.ty).is_none() =>
            {
                self.operands(l, r);
                self.emit(&[0x48, 0x39, 0xC8]);
                // Condition codes for the comparison being true, inverted when needed.
                let cc: u8 = match *op {
                    "==" => 0x84,
                    "!=" => 0x85,
                    "<" => 0x8C,
                    "<=" => 0x8E,
                    ">" => 0x8F,
                    _ => 0x8D,
                };
                vec![self.jump(&[0x0F, if when { cc } else { cc ^ 1 }])]
            }
            _ => {
                self.expr(c);
                self.test_rax();
                vec![if when { self.jnz() } else { self.jz() }]
            }
        }
    }

    fn const_rax(&mut self, v: i64) {
        if v == 0 {
            self.emit(&[0x31, 0xC0]);
        } else if v >= i32::MIN as i64 && v <= i32::MAX as i64 {
            self.emit(&[0x48, 0xC7, 0xC0]);
            self.emit32(v as i32);
        } else {
            self.emit(&[0x48, 0xB8]);
            self.code.extend_from_slice(&v.to_le_bytes());
        }
    }

    /// Reserves a static object: a header that is never freed, then room for the payload.
    fn static_header(&mut self) -> usize {
        while self.data.len() % 8 != 0 {
            self.data.push(0);
        }
        self.data.extend_from_slice(&0u64.to_le_bytes());
        self.data.extend_from_slice(&IMMORTAL.to_le_bytes());
        self.data.extend_from_slice(&0u32.to_le_bytes());
        self.data.len()
    }

    /// Stores a string literal as [len][cap][bytes][0] and returns its data offset.
    fn literal(&mut self, s: &[u8]) -> usize {
        if let Some(o) = self.strs.get(s) {
            return *o;
        }
        let off = self.static_header();
        self.data.extend_from_slice(&(s.len() as u64).to_le_bytes());
        self.data.extend_from_slice(&(s.len() as u64).to_le_bytes());
        self.data.extend_from_slice(s);
        self.data.push(0);
        self.strs.insert(s.to_vec(), off);
        off
    }

    /// Emits a RIP-relative instruction whose displacement points into the data section.
    fn rip_data(&mut self, op: &[u8], off: usize) {
        self.emit(op);
        self.fixups.push((self.code.len(), Target::Data(off)));
        self.emit32(0);
    }

    fn call_fn(&mut self, idx: usize) {
        if let Some(slot) = self.import_of.get(&idx).copied() {
            self.emit(&[0xFF, 0x15]);
            self.fixups.push((self.code.len(), Target::Iat(slot)));
            self.emit32(0);
        } else {
            self.emit(&[0xE8]);
            self.calls.push((self.code.len(), idx));
            self.emit32(0);
        }
    }

    fn where_str(&self, pos: Pos) -> Vec<u8> {
        format!("{}:{}", self.prog.files[pos.file as usize], pos.line).into_bytes()
    }

    /// Stops the program with a message. Used for bounds and division failures.
    fn trap(&mut self, msg: &str, pos: Pos) {
        let words = 4 + (self.depth & 1);
        self.emit(&[0x48, 0x81, 0xEC]);
        self.emit32(words as i32 * 8);
        let m = self.literal(msg.as_bytes());
        let location = self.where_str(pos);
        let w = self.literal(&location);
        self.rip_data(&[0x48, 0x8D, 0x0D], m);
        self.rip_data(&[0x48, 0x8D, 0x15], w);
        let f = self.index["__trap"];
        self.call_fn(f);
    }

    fn func(&mut self, f: &'a Func) {
        self.nparams = f.params.len();
        self.fallible = f.fallible;
        self.depth = 0;
        self.ret_ok.clear();
        self.ret.clear();
        self.owned.clear();
        self.temps.clear();
        self.slot_types = &f.slot_types;
        let locals = f.nslots - self.nparams;
        // Promote the most used locals to callee-saved registers. No local can have its
        // address taken, so a register is always a valid home.
        let mut weight = vec![0u64; f.nslots];
        uses_in_stmts(&f.body, 1, &mut weight);
        let mut order: Vec<usize> = (0..f.nslots).filter(|s| weight[*s] >= 3).collect();
        order.sort_by(|a, b| weight[*b].cmp(&weight[*a]).then(a.cmp(b)));
        self.reg_of = vec![None; f.nslots];
        self.saved.clear();
        for (k, slot) in order.iter().take(LOCAL_REGS.len()).enumerate() {
            self.reg_of[*slot] = Some(LOCAL_REGS[k]);
            self.saved.push((LOCAL_REGS[k], -8 * (locals + k + 1) as i32));
        }
        self.ret_tmp = -8 * (locals + self.saved.len() + 1) as i32;
        let frame = (((locals + self.saved.len() + 1) * 8 + 15) / 16 * 16) as i32;
        self.frame = frame;
        self.emit(&[0x55, 0x48, 0x89, 0xE5]);
        self.emit(&[0x48, 0x81, 0xEC]);
        self.emit32(frame);
        for (r, off) in self.saved.clone() {
            self.emit(&[0x48 | ((r >> 3) << 2), 0x89, 0x85 | ((r & 7) << 3)]);
            self.emit32(off);
        }
        // The first four arguments arrive in rcx, rdx, r8 and r9, the rest on the stack.
        // Promoted parameters move to their register; the others go to their stack slot.
        for slot in 0..self.nparams {
            let home = 16 + 8 * slot as i32;
            match (self.reg_of[slot], slot < 4) {
                (Some(r), true) => {
                    let a = ARG_REGS[slot];
                    self.emit(&[0x48 | (r >> 3) | ((a >> 3) << 2), 0x89, 0xC0 | ((a & 7) << 3) | (r & 7)]);
                }
                (Some(r), false) => {
                    self.emit(&[0x48 | ((r >> 3) << 2), 0x8B, 0x85 | ((r & 7) << 3)]);
                    self.emit32(home);
                }
                (None, true) => {
                    let a = ARG_REGS[slot];
                    self.emit(&[0x48 | ((a >> 3) << 2), 0x89, 0x85 | ((a & 7) << 3)]);
                    self.emit32(home);
                }
                (None, false) => {}
            }
        }
        // Parameters are borrowed. One that the body assigns to becomes an owned local.
        for slot in 0..self.nparams {
            if f.assigned.contains(&slot) && counted(&f.params[slot].1).is_some() {
                self.load(slot);
                self.retain_rax(true);
                self.owned.push(slot);
            }
        }
        for s in &f.body {
            self.stmt(s);
        }
        self.release_range(0, 0);
        self.owned.clear();
        for at in std::mem::take(&mut self.ret_ok) {
            self.land(at);
        }
        if f.fallible {
            self.emit(&[0x31, 0xD2]);
        }
        for at in std::mem::take(&mut self.ret) {
            self.land(at);
        }
        for (r, off) in self.saved.clone() {
            self.emit(&[0x48 | ((r >> 3) << 2), 0x8B, 0x85 | ((r & 7) << 3)]);
            self.emit32(off);
        }
        self.emit(&[0x48, 0x89, 0xEC, 0x5D, 0xC3]);
    }

    /// A block owns the locals declared in it and releases them at its end.
    fn block(&mut self, body: &'a [Stmt]) {
        let mark = self.owned.len();
        for s in body {
            self.stmt(s);
        }
        let temps = self.temps.len();
        self.release_range(mark, temps);
        self.owned.truncate(mark);
    }

    /// Leaves the function with the value in rax, which travels out in rdx when it is an error.
    fn leave(&mut self, error: bool) {
        if !self.owned.is_empty() || !self.temps.is_empty() || error {
            self.emit(&[0x48, 0x89, 0x85]);
            self.emit32(self.ret_tmp);
            self.release_range(0, 0);
            self.emit(&[0x48, 0x8B, if error { 0x95 } else { 0x85 }]);
            self.emit32(self.ret_tmp);
        }
        let at = self.jmp();
        if self.fallible && !error {
            self.ret_ok.push(at);
        } else {
            self.ret.push(at);
        }
    }

    fn exit_loop(&mut self, is_break: bool) {
        let l = self.loops.last().unwrap();
        let (mark, temps, target) = (if is_break { l.break_mark } else { l.cont_mark }, l.temps_mark, l.depth);
        self.release_range(mark, temps);
        // A break/continue inside a `catch` block may leave temporaries on the stack; drop them.
        if self.depth != target {
            self.emit(&[0x48, 0x8D, 0xA5]);
            self.emit32(-(self.frame + 8 * target as i32));
        }
        let at = self.jmp();
        let l = self.loops.last_mut().unwrap();
        if is_break {
            l.breaks.push(at);
        } else {
            l.continues.push(at);
        }
    }

    fn open_loop(&mut self, breaks: Vec<usize>, break_mark: usize) {
        let l = Loop { breaks, continues: Vec::new(), depth: self.depth, break_mark, cont_mark: self.owned.len(), temps_mark: self.temps.len() };
        self.loops.push(l);
    }

    fn stmt(&mut self, s: &'a Stmt) {
        match &s.kind {
            SK::Let(_, _, e, slot) => {
                self.expr(e);
                self.store(*slot);
                if counted(&self.slot_types[*slot]).is_some() {
                    self.owned.push(*slot);
                }
            }
            SK::Assign(target, e) => match &target.kind {
                EK::Local(slot) => {
                    self.expr(e);
                    if counted(&self.slot_types[*slot]).is_some() {
                        self.load_rcx(*slot);
                        self.store(*slot);
                        self.release_rcx(true);
                    } else {
                        self.store(*slot);
                    }
                }
                EK::Global(i) => {
                    self.expr(e);
                    self.rip_data(&[0x48, 0x89, 0x05], self.global_off[*i]);
                }
                EK::Field(obj, _, idx) => {
                    let owned = self.eval_ref(obj);
                    self.push();
                    if owned {
                        self.hold_temp(0);
                    }
                    self.expr(e);
                    if owned {
                        self.temps.pop();
                    }
                    self.emit(&[0x48, 0x8B, 0x0C, 0x24]);
                    if counted(&target.ty).is_some() {
                        // Keep the old value, store the new one, then release the old.
                        self.emit(&[0x48, 0x8B, 0x91]);
                        self.emit32(8 * *idx as i32);
                        self.emit(&[0x48, 0x89, 0x81]);
                        self.emit32(8 * *idx as i32);
                        self.emit(&[0x48, 0x89, 0xD1]);
                        self.release_rcx(true);
                    } else {
                        self.emit(&[0x48, 0x89, 0x81]);
                        self.emit32(8 * *idx as i32);
                    }
                    self.pop_rcx();
                    if owned {
                        self.release_rcx(true);
                    }
                }
                EK::Index(obj, idx) => {
                    let owned = self.eval_ref(obj);
                    self.push();
                    if owned {
                        self.hold_temp(0);
                    }
                    self.expr(idx);
                    self.push();
                    self.expr(e);
                    if owned {
                        self.temps.pop();
                    }
                    self.pop_rcx();
                    self.emit(&[0x48, 0x8B, 0x14, 0x24]);
                    self.emit(&[0x48, 0x3B, 0x0A]);
                    let ok = self.jump(&[0x0F, 0x82]);
                    self.trap("index out of bounds", s.pos);
                    self.land(ok);
                    if is_bytes(&obj.ty) {
                        self.emit(&[0x88, 0x44, 0x0A, 0x10]);
                    } else if counted(&target.ty).is_some() {
                        self.emit(&[0x4C, 0x8B, 0x44, 0xCA, 0x10]);
                        self.emit(&[0x48, 0x89, 0x44, 0xCA, 0x10]);
                        self.emit(&[0x4C, 0x89, 0xC1]);
                        self.release_rcx(true);
                    } else {
                        self.emit(&[0x48, 0x89, 0x44, 0xCA, 0x10]);
                    }
                    self.pop_rcx();
                    if owned {
                        self.release_rcx(true);
                    }
                }
                _ => {}
            },
            SK::If(c, a, b) => {
                let to_else = self.cond_jump(c, false);
                self.block(a);
                if b.is_empty() {
                    for at in to_else {
                        self.land(at);
                    }
                } else {
                    let end = self.jmp();
                    for at in to_else {
                        self.land(at);
                    }
                    self.block(b);
                    self.land(end);
                }
            }
            SK::IfLet(_, slot, e, a, b) => {
                self.expr(e);
                self.test_rax();
                let to_else = self.jz();
                self.store(*slot);
                self.owned.push(*slot);
                self.block(a);
                self.load_rcx(*slot);
                self.release_rcx(true);
                self.owned.pop();
                let end = self.jmp();
                self.land(to_else);
                self.block(b);
                self.land(end);
            }
            SK::While(c, body) => {
                let top = self.code.len();
                let out = self.cond_jump(c, false);
                let mark = self.owned.len();
                self.open_loop(out, mark);
                self.block(body);
                let l = self.loops.pop().unwrap();
                for at in l.continues {
                    self.land(at);
                }
                self.jmp_back(top);
                for at in l.breaks {
                    self.land(at);
                }
            }
            SK::ForRange(_, slot, lo, hi, hislot, body) => {
                self.expr(lo);
                self.store(*slot);
                self.expr(hi);
                self.store(*hislot);
                let top = self.code.len();
                self.load(*slot);
                self.load_rcx(*hislot);
                self.emit(&[0x48, 0x39, 0xC8]);
                let out = self.jump(&[0x0F, 0x8D]);
                let mark = self.owned.len();
                self.open_loop(vec![out], mark);
                self.block(body);
                let l = self.loops.pop().unwrap();
                for at in l.continues {
                    self.land(at);
                }
                self.inc(*slot);
                self.jmp_back(top);
                for at in l.breaks {
                    self.land(at);
                }
            }
            SK::ForEach(_, _, e, slots, body) => {
                let [idx, var, coll] = *slots;
                // The loop holds its own reference to the collection.
                self.expr(e);
                self.store(coll);
                let coll_counted = counted(&e.ty).is_some();
                if coll_counted {
                    self.owned.push(coll);
                }
                self.const_rax(0);
                self.store(idx);
                let top = self.code.len();
                self.load(coll);
                self.load_rcx(idx);
                self.emit(&[0x48, 0x3B, 0x08]);
                let out = self.jump(&[0x0F, 0x83]);
                self.load_elem(is_bytes(&e.ty));
                let var_counted = counted(&self.slot_types[var]);
                if let Some(nullable) = var_counted {
                    self.retain_rax(nullable);
                }
                self.store(var);
                let mark = self.owned.len();
                if var_counted.is_some() {
                    self.owned.push(var);
                }
                self.open_loop(Vec::new(), mark);
                self.block(body);
                let l = self.loops.pop().unwrap();
                for at in l.continues {
                    self.land(at);
                }
                if var_counted.is_some() {
                    self.load_rcx(var);
                    self.release_rcx(true);
                    self.owned.pop();
                }
                self.inc(idx);
                self.jmp_back(top);
                self.land(out);
                for at in l.breaks {
                    self.land(at);
                }
                if coll_counted {
                    self.load_rcx(coll);
                    self.release_rcx(true);
                    self.owned.pop();
                }
            }
            SK::Return(e) => {
                // Returning a local that owns its value hands that reference to the caller,
                // instead of taking a new one and releasing the local's.
                let mut moved = None;
                if let Some(e) = e {
                    let owner = match &e.kind {
                        EK::Local(slot) if counted(&e.ty).is_some() => self.owned.iter().position(|s| s == slot),
                        _ => None,
                    };
                    match (owner, &e.kind) {
                        (Some(k), EK::Local(slot)) => {
                            self.load(*slot);
                            moved = Some((k, *slot));
                        }
                        _ => self.expr(e),
                    }
                }
                if let Some((k, _)) = moved {
                    self.owned.remove(k);
                }
                self.leave(false);
                if let Some((k, slot)) = moved {
                    self.owned.insert(k, slot);
                }
            }
            SK::Fail(e) => {
                self.expr(e);
                self.leave(true);
            }
            SK::Break => self.exit_loop(true),
            SK::Continue => self.exit_loop(false),
            // The checker lowers every assert to an `if`.
            SK::Assert(_) => {}
            SK::Expr(e) => {
                self.expr(e);
                if counted(&e.ty).is_some() {
                    self.emit(&[0x48, 0x89, 0xC1]);
                    self.release_rcx(true);
                }
            }
            SK::Match(e, arms, els, tmp) => {
                self.expr(e);
                self.store(*tmp);
                let subject_counted = counted(&e.ty).is_some();
                if subject_counted {
                    self.owned.push(*tmp);
                }
                let mut ends = Vec::new();
                for arm in arms {
                    self.load(*tmp);
                    self.emit(&[0x48, 0x8B, 0x00, 0x48, 0x3D]);
                    self.emit32(arm.tag as i32);
                    let next = self.jnz();
                    let mark = self.owned.len();
                    for (i, (name, slot)) in arm.binds.iter().enumerate() {
                        if name == "_" {
                            continue;
                        }
                        self.load(*tmp);
                        self.emit(&[0x48, 0x8B, 0x80]);
                        self.emit32(8 * (i as i32 + 1));
                        if let Some(nullable) = counted(&self.slot_types[*slot]) {
                            self.retain_rax(nullable);
                            self.owned.push(*slot);
                        }
                        self.store(*slot);
                    }
                    for st in &arm.body {
                        self.stmt(st);
                    }
                    let temps = self.temps.len();
                    self.release_range(mark, temps);
                    self.owned.truncate(mark);
                    ends.push(self.jmp());
                    self.land(next);
                }
                if let Some(b) = els {
                    self.block(b);
                }
                for at in ends {
                    self.land(at);
                }
                if subject_counted {
                    self.load_rcx(*tmp);
                    self.release_rcx(true);
                    self.owned.pop();
                }
            }
        }
    }

    /// rax = collection, rcx = index (already bounds checked) to rax = element.
    fn load_elem(&mut self, bytes: bool) {
        if bytes {
            self.emit(&[0x0F, 0xB6, 0x44, 0x08, 0x10]);
        } else {
            self.emit(&[0x48, 0x8B, 0x44, 0xC8, 0x10]);
        }
    }

    /// Calls a function. Counted arguments are lent to the callee: temporaries are kept in the
    /// call area and released when it returns. `slot_load` turns the result from the address of
    /// a map value into the value itself and writes the address just above the call area.
    fn call(&mut self, name: &str, args: &'a [Expr], slot_load: Option<Option<bool>>, callee: Option<&'a Expr>) {
        let idx = match (callee, self.index.get(name)) {
            (Some(_), _) => None,
            (None, Some(i)) => Some(*i),
            (None, None) => panic!("internal: unresolved function {}", name),
        };
        let n = args.len();
        let words = (n as i64).max(4);
        let inner: Vec<&'a Expr> = args
            .iter()
            .map(|a| match &a.kind {
                EK::DataPtr(x) => &**x,
                _ => a,
            })
            .collect();
        let is_ptr: Vec<bool> = args.iter().map(|a| matches!(a.kind, EK::DataPtr(_))).collect();
        let borrowed = |e: &Expr| match &e.kind {
            EK::Local(_) | EK::Str(_) | EK::None => true,
            EK::EnumLit(_, a) => a.is_empty(),
            _ => false,
        };
        let keep: Vec<bool> = inner.iter().map(|e| counted(&e.ty).is_some() && !borrowed(e)).collect();
        let any_keep = keep.iter().any(|k| *k);
        let extra = if any_keep { n as i64 + 2 } else { 0 };
        // One more word holds the function address of a call through a value.
        let fn_word = words + extra;
        let reserved = fn_word + callee.is_some() as i64;
        let total = reserved + ((self.depth + reserved) & 1);
        self.emit(&[0x48, 0x81, 0xEC]);
        self.emit32(total as i32 * 8);
        self.depth += total;
        let temps_mark = self.temps.len();
        if let Some(f) = callee {
            self.expr(f);
            self.emit(&[0x48, 0x89, 0x84, 0x24]);
            self.emit32(fn_word as i32 * 8);
        }
        // Constants and locals load straight into their register. Of the other arguments,
        // the last one computed stays in rax and moves to its register; earlier ones wait
        // in the stack area, which also serves as the callee's spill space.
        let direct: Vec<bool> = (0..n).map(|i| i < 4 && !is_ptr[i] && Self::simple(&args[i])).collect();
        let last = (0..n).rev().find(|i| !direct[*i]);
        for i in 0..n {
            if direct[i] {
                continue;
            }
            if is_ptr[i] || counted(&inner[i].ty).is_some() {
                self.eval_ref(inner[i]);
            } else {
                self.expr(&args[i]);
            }
            if keep[i] {
                self.emit(&[0x48, 0x89, 0x84, 0x24]);
                self.emit32((words as i32 + i as i32) * 8);
                self.hold_temp(words + i as i64);
            }
            if is_ptr[i] {
                self.emit(&[0x48, 0x83, 0xC0, 0x10]);
            }
            if Some(i) != last || i >= 4 {
                self.emit(&[0x48, 0x89, 0x84, 0x24]);
                self.emit32(i as i32 * 8);
            }
        }
        for i in 0..n.min(4) {
            let r = ARG_REGS[i];
            if direct[i] {
                self.simple_into(&args[i], r);
            } else if Some(i) == last {
                self.emit(&[0x48 | (r >> 3), 0x89, 0xC0 | (r & 7)]);
            } else {
                self.emit(&[0x48 | ((r >> 3) << 2), 0x8B, 0x84 | ((r & 7) << 3), 0x24]);
                self.emit32(i as i32 * 8);
            }
        }
        match idx {
            Some(idx) => {
                self.call_fn(idx);
                if self.prog.funcs[idx].ret == Type::I32 {
                    self.emit(&[0x48, 0x63, 0xC0]);
                }
            }
            None => {
                self.emit(&[0xFF, 0x94, 0x24]);
                self.emit32(fn_word as i32 * 8);
            }
        }
        if let Some(value) = slot_load {
            self.emit(&[0x48, 0x89, 0xC1, 0x31, 0xC0, 0x48, 0x85, 0xC9]);
            let miss = self.jz();
            self.emit(&[0x48, 0x8B, 0x01]);
            if let Some(nullable) = value {
                self.retain_rax(nullable);
            }
            self.land(miss);
            self.emit(&[0x48, 0x89, 0x8C, 0x24]);
            self.emit32(total as i32 * 8);
        }
        if any_keep {
            // Park the result (and a possible error) while the lent temporaries are released.
            let park = (words + n as i64) as i32 * 8;
            self.emit(&[0x48, 0x89, 0x84, 0x24]);
            self.emit32(park);
            self.emit(&[0x48, 0x89, 0x94, 0x24]);
            self.emit32(park + 8);
            for i in 0..n {
                if keep[i] {
                    self.emit(&[0x48, 0x8B, 0x8C, 0x24]);
                    self.emit32((words as i32 + i as i32) * 8);
                    self.release_rcx(true);
                }
            }
            self.emit(&[0x48, 0x8B, 0x84, 0x24]);
            self.emit32(park);
            self.emit(&[0x48, 0x8B, 0x94, 0x24]);
            self.emit32(park + 8);
        }
        self.temps.truncate(temps_mark);
        self.emit(&[0x48, 0x81, 0xC4]);
        self.emit32(total as i32 * 8);
        self.depth -= total;
    }

    fn intrinsic(&mut self, name: &str, args: &'a [Expr]) -> bool {
        match name {
            "__ld" => {
                self.expr(&args[0]);
                self.emit(&[0x48, 0x8B, 0x00]);
            }
            "__ldb" => {
                self.expr(&args[0]);
                self.emit(&[0x0F, 0xB6, 0x00]);
            }
            "__st" | "__stb" => {
                self.expr(&args[0]);
                self.push();
                self.expr(&args[1]);
                self.pop_rcx();
                if name == "__st" {
                    self.emit(&[0x48, 0x89, 0x01]);
                } else {
                    self.emit(&[0x88, 0x01]);
                }
            }
            // The raw address of an object, without taking a reference.
            "__addr" => {
                if self.eval_ref(&args[0]) {
                    self.push();
                    self.emit(&[0x48, 0x89, 0xC1]);
                    self.release_rcx(true);
                    self.pop_rax();
                }
            }
            // A typed view of the same object. Coming from a raw address, the view takes a reference.
            "__as_str" | "__as_bytes" => {
                self.expr(&args[0]);
                if counted(&args[0].ty).is_none() {
                    self.retain_rax(true);
                }
            }
            // Hands over a freshly allocated raw block as a typed object, with its first reference.
            "__take_str" | "__take_bytes" | "__as_float" => self.expr(&args[0]),
            "__inc" => {
                self.expr(&args[0]);
                self.retain_rax(true);
            }
            "__dec" => {
                self.expr(&args[0]);
                self.emit(&[0x48, 0x89, 0xC1]);
                self.release_rcx(true);
            }
            "__tid" => {
                self.expr(&args[0]);
                self.emit(&[0x48, 0x63, 0x40, 0xFC]);
            }
            "__settid" => {
                self.expr(&args[0]);
                self.push();
                self.expr(&args[1]);
                self.pop_rcx();
                self.emit(&[0x89, 0x41, 0xFC]);
            }
            "__fill" => {
                // rep stosb needs rdi/rcx/al; rdi is callee-saved, so park it in r8.
                self.expr(&args[0]);
                self.push();
                self.expr(&args[1]);
                self.push();
                self.expr(&args[2]);
                self.emit(&[0x59, 0x49, 0x89, 0xF8, 0x5F, 0xF3, 0xAA, 0x4C, 0x89, 0xC7]);
                self.depth -= 2;
            }
            // Calls a function address with two word arguments: __call2(f, a, b).
            "__call2" => {
                self.expr(&args[0]);
                self.push();
                self.expr(&args[1]);
                self.push();
                self.expr(&args[2]);
                self.emit(&[0x48, 0x89, 0xC2, 0x59, 0x41, 0x5A]);
                self.depth -= 2;
                let words = 4 + (self.depth & 1);
                self.emit(&[0x48, 0x81, 0xEC]);
                self.emit32(words as i32 * 8);
                self.emit(&[0x41, 0xFF, 0xD2]);
                self.emit(&[0x48, 0x81, 0xC4]);
                self.emit32(words as i32 * 8);
            }
            "__i2f" => {
                self.expr(&args[0]);
                self.emit(&[0xF2, 0x48, 0x0F, 0x2A, 0xC0, 0x66, 0x48, 0x0F, 0x7E, 0xC0]);
            }
            "__f2i" => {
                self.expr(&args[0]);
                self.emit(&[0x66, 0x48, 0x0F, 0x6E, 0xC0, 0xF2, 0x48, 0x0F, 0x2C, 0xC0]);
            }
            "__sqrt" => {
                self.expr(&args[0]);
                self.emit(&[0x66, 0x48, 0x0F, 0x6E, 0xC0, 0xF2, 0x0F, 0x51, 0xC0, 0x66, 0x48, 0x0F, 0x7E, 0xC0]);
            }
            "__copy" => {
                // rep movsb needs rdi/rsi/rcx; rsi and rdi are callee-saved, so park them in r8/r9.
                self.expr(&args[0]);
                self.push();
                self.expr(&args[1]);
                self.push();
                self.expr(&args[2]);
                self.emit(&[0x48, 0x89, 0xC1, 0x49, 0x89, 0xF0, 0x49, 0x89, 0xF9]);
                self.emit(&[0x5E, 0x5F]);
                self.depth -= 2;
                self.emit(&[0xF3, 0xA4, 0x4C, 0x89, 0xC6, 0x4C, 0x89, 0xCF]);
            }
            "__syscall" => {
                // Linux system call: number in rax, arguments in rdi, rsi, rdx, r10, r8, r9.
                // The kernel clobbers rcx and r11; rsi and rdi are callee-saved, so they are
                // kept on the stack around the call.
                for a in &args[..6] {
                    self.expr(a);
                    self.push();
                }
                self.expr(&args[6]);
                self.emit(&[0x49, 0x89, 0xC1, 0x41, 0x58, 0x41, 0x5A, 0x5A, 0x59, 0x41, 0x5B, 0x58]);
                self.depth -= 6;
                self.emit(&[0x56, 0x57, 0x48, 0x89, 0xCE, 0x4C, 0x89, 0xDF, 0x0F, 0x05, 0x5F, 0x5E]);
            }
            _ => return false,
        }
        true
    }

    /// Evaluates an expression into rax. A counted result is an owned reference.
    fn expr(&mut self, e: &'a Expr) {
        match &e.kind {
            EK::Int(v) => self.const_rax(*v),
            EK::Float(v) => self.const_rax(v.to_bits() as i64),
            EK::Bool(b) => self.const_rax(*b as i64),
            EK::None => self.const_rax(0),
            EK::Str(s) => {
                let off = self.literal(s);
                self.rip_data(&[0x48, 0x8D, 0x05], off);
            }
            EK::Local(slot) => {
                self.load(*slot);
                if let Some(nullable) = counted(&e.ty) {
                    self.retain_rax(nullable);
                }
            }
            EK::Global(i) => self.rip_data(&[0x48, 0x8B, 0x05], self.global_off[*i]),
            EK::Call(name, args) => {
                if !self.intrinsic(name, args) {
                    self.call(name, args, None, None);
                }
            }
            EK::FuncRef(name) => {
                let idx = self.index[name.as_str()];
                self.emit(&[0x48, 0x8D, 0x05]);
                self.calls.push((self.code.len(), idx));
                self.emit32(0);
            }
            EK::CallValue(f, args) => self.call("", args, None, Some(f)),
            EK::EnumLit(tag, args) => {
                if args.is_empty() {
                    let off = match self.tags.get(tag) {
                        Some(o) => *o,
                        None => {
                            let o = self.static_header();
                            self.data.extend_from_slice(&(*tag as u64).to_le_bytes());
                            self.tags.insert(*tag, o);
                            o
                        }
                    };
                    self.rip_data(&[0x48, 0x8D, 0x05], off);
                } else {
                    self.alloc_words(args.len() as i64 + 1);
                    if let Type::Struct(n) = &e.ty {
                        let tid = self.tids[n.as_str()];
                        self.set_tid(tid);
                    }
                    self.emit(&[0x48, 0xC7, 0x00]);
                    self.emit32(*tag as i32);
                    self.push();
                    self.hold_temp(0);
                    for (i, a) in args.iter().enumerate() {
                        self.expr(a);
                        self.emit(&[0x48, 0x8B, 0x0C, 0x24, 0x48, 0x89, 0x81]);
                        self.emit32(8 * (i as i32 + 1));
                    }
                    self.temps.pop();
                    self.pop_rax();
                }
            }
            EK::MapOr(slot, d) => {
                // Reserve a word that receives the address of the value, zero when the key is absent.
                self.push();
                match &slot.kind {
                    EK::Call(name, args) => self.call(name, args, Some(counted(&e.ty)), None),
                    _ => unreachable!(),
                }
                self.pop_rcx();
                self.emit(&[0x48, 0x85, 0xC9]);
                let found = self.jnz();
                self.expr(d);
                self.land(found);
            }
            EK::Field(obj, _, idx) => {
                let owned = self.eval_ref(obj);
                if owned {
                    self.push();
                }
                self.emit(&[0x48, 0x8B, 0x80]);
                self.emit32(8 * *idx as i32);
                if let Some(nullable) = counted(&e.ty) {
                    self.retain_rax(nullable);
                }
                if owned {
                    self.release_under();
                }
            }
            EK::Index(obj, idx) => {
                let owned = self.eval_ref(obj);
                if !owned && Self::simple(idx) {
                    self.simple_into_rcx(idx);
                } else {
                    self.push();
                    if owned {
                        self.hold_temp(0);
                    }
                    self.expr(idx);
                    self.emit(&[0x48, 0x89, 0xC1]);
                    if owned {
                        self.temps.pop();
                        self.emit(&[0x48, 0x8B, 0x04, 0x24]);
                    } else {
                        self.pop_rax();
                    }
                }
                self.emit(&[0x48, 0x3B, 0x08]);
                let ok = self.jump(&[0x0F, 0x82]);
                self.trap("index out of bounds", e.pos);
                self.land(ok);
                self.load_elem(is_bytes(&obj.ty));
                if let Some(nullable) = counted(&e.ty) {
                    self.retain_rax(nullable);
                }
                if owned {
                    self.release_under();
                }
            }
            EK::Len(x) => {
                let owned = self.eval_ref(x);
                if owned {
                    self.push();
                }
                self.emit(&[0x48, 0x8B, 0x00]);
                if owned {
                    self.release_under();
                }
            }
            EK::Cast(x) => self.expr(x),
            EK::DataPtr(x) => {
                self.expr(x);
                self.emit(&[0x48, 0x83, 0xC0, 0x10]);
            }
            EK::StructLit(name, fields) => {
                self.alloc_words(fields.len() as i64);
                let tid = self.tids[name.as_str()];
                self.set_tid(tid);
                self.push();
                self.hold_temp(0);
                for (_, idx, v) in fields {
                    self.expr(v);
                    self.emit(&[0x48, 0x8B, 0x0C, 0x24, 0x48, 0x89, 0x81]);
                    self.emit32(8 * *idx as i32);
                }
                self.temps.pop();
                self.pop_rax();
            }
            EK::ArrayLit(items) => {
                let bytes = is_bytes(&e.ty);
                let size = if bytes { items.len() + 1 } else { items.len() * 8 };
                self.alloc_words((16 + size as i64 + 7) / 8);
                if matches!(&e.ty, Type::Slice(t) if counted(t).is_some()) {
                    self.set_tid(TID_REF_LIST);
                }
                // Header: length and capacity.
                self.emit(&[0x48, 0xC7, 0x00]);
                self.emit32(items.len() as i32);
                self.emit(&[0x48, 0xC7, 0x40, 0x08]);
                self.emit32(items.len() as i32);
                self.push();
                self.hold_temp(0);
                for (i, v) in items.iter().enumerate() {
                    self.expr(v);
                    self.emit(&[0x48, 0x8B, 0x0C, 0x24]);
                    if bytes {
                        self.emit(&[0x88, 0x81]);
                        self.emit32(16 + i as i32);
                    } else {
                        self.emit(&[0x48, 0x89, 0x81]);
                        self.emit32(16 + 8 * i as i32);
                    }
                }
                self.temps.pop();
                self.pop_rax();
            }
            EK::Unary(op, x) => {
                self.expr(x);
                if *op == "-" && x.ty == Type::Float {
                    // Flip the sign bit.
                    self.emit(&[0x48, 0xB9, 0, 0, 0, 0, 0, 0, 0, 0x80, 0x48, 0x31, 0xC8]);
                } else if *op == "-" {
                    self.emit(&[0x48, 0xF7, 0xD8]);
                } else {
                    self.emit(&[0x48, 0x83, 0xF0, 0x01]);
                }
            }
            EK::Binary(op, l, r) => self.binary(op, l, r, e.pos),
            EK::Try(inner) => {
                self.expr(inner);
                self.emit(&[0x48, 0x85, 0xD2]);
                let ok = self.jz();
                // Pass the error up: move it to rax so that `leave` can carry it out in rdx.
                self.emit(&[0x48, 0x89, 0xD0]);
                self.leave(true);
                self.land(ok);
            }
            EK::Catch(inner, _, slot, body) => {
                self.expr(inner);
                self.emit(&[0x48, 0x85, 0xD2]);
                let ok = self.jz();
                self.store_rdx(*slot);
                let mark = self.owned.len();
                self.owned.push(*slot);
                let saved = self.depth;
                // The block may end with an expression whose value replaces the failed result.
                let value = match body.last() {
                    Some(Stmt { kind: SK::Expr(v), .. }) if e.ty != Type::Void && v.ty != Type::Void => Some(v),
                    _ => None,
                };
                let stmts = if value.is_some() { &body[..body.len() - 1] } else { &body[..] };
                for st in stmts {
                    self.stmt(st);
                }
                match value {
                    Some(v) => self.expr(v),
                    None => self.const_rax(0),
                }
                self.push();
                let temps = self.temps.len();
                self.release_range(mark, temps);
                self.pop_rax();
                self.owned.truncate(mark);
                self.depth = saved;
                self.land(ok);
            }
            EK::Or(inner, d, fallible) => {
                self.expr(inner);
                let ok = if *fallible {
                    self.emit(&[0x48, 0x85, 0xD2]);
                    let ok = self.jz();
                    // The error message is dropped in favor of the default.
                    self.emit(&[0x48, 0x89, 0xD1]);
                    self.release_rcx(true);
                    ok
                } else {
                    self.test_rax();
                    self.jnz()
                };
                self.expr(d);
                self.land(ok);
            }
            EK::Ident(_) | EK::Interp(_) | EK::Make(..) | EK::Range(..) | EK::MethodCall(..) => {
                panic!("internal: unlowered expression at line {}", e.pos.line)
            }
        }
    }

    /// rax = address of `words` zeroed words from the allocator, with one reference.
    fn alloc_words(&mut self, words: i64) {
        let idx = self.index["__alloc"];
        let total = 4 + (self.depth & 1);
        self.emit(&[0x48, 0x81, 0xEC]);
        self.emit32(total as i32 * 8);
        self.emit(&[0x48, 0xC7, 0xC1]);
        self.emit32(words as i32 * 8);
        self.call_fn(idx);
        self.emit(&[0x48, 0x81, 0xC4]);
        self.emit32(total as i32 * 8);
    }

    /// rax = 1 when the optional operand is `none`.
    fn is_none(&mut self, x: &'a Expr) {
        let owned = self.eval_ref(x);
        self.emit(&[0x48, 0x89, 0xC1, 0x48, 0x85, 0xC9, 0x0F, 0x94, 0xC0, 0x0F, 0xB6, 0xC0]);
        if owned {
            self.push();
            self.release_rcx(true);
            self.pop_rax();
        }
    }

    fn binary(&mut self, op: &str, l: &'a Expr, r: &'a Expr, pos: Pos) {
        if op == "&&" || op == "||" {
            self.expr(l);
            self.test_rax();
            let short = if op == "&&" { self.jz() } else { self.jnz() };
            self.expr(r);
            self.land(short);
            return;
        }
        if counted(&l.ty).is_some() || counted(&r.ty).is_some() {
            // The only comparison between references is an optional against `none`.
            self.is_none(if matches!(l.kind, EK::None) { r } else { l });
            if op == "!=" {
                self.emit(&[0x48, 0x83, 0xF0, 0x01]);
            }
            return;
        }
        if l.ty == Type::Float {
            // Floats travel as bit patterns in rax; compute in xmm0 (left) and xmm1 (right).
            self.expr(l);
            self.push();
            self.expr(r);
            self.emit(&[0x66, 0x48, 0x0F, 0x6E, 0xC8]);
            self.pop_rax();
            self.emit(&[0x66, 0x48, 0x0F, 0x6E, 0xC0]);
            let arith = match op {
                "+" => Some(0x58),
                "-" => Some(0x5C),
                "*" => Some(0x59),
                "/" => Some(0x5E),
                _ => None,
            };
            if let Some(code) = arith {
                self.emit(&[0xF2, 0x0F, code, 0xC1, 0x66, 0x48, 0x0F, 0x7E, 0xC0]);
                return;
            }
            // Comparisons are false when either side is NaN, except `!=`.
            match op {
                "<" => self.emit(&[0x66, 0x0F, 0x2E, 0xC8, 0x0F, 0x97, 0xC0]),
                "<=" => self.emit(&[0x66, 0x0F, 0x2E, 0xC8, 0x0F, 0x93, 0xC0]),
                ">" => self.emit(&[0x66, 0x0F, 0x2E, 0xC1, 0x0F, 0x97, 0xC0]),
                ">=" => self.emit(&[0x66, 0x0F, 0x2E, 0xC1, 0x0F, 0x93, 0xC0]),
                "==" => self.emit(&[0x66, 0x0F, 0x2E, 0xC1, 0x0F, 0x94, 0xC0, 0x0F, 0x9B, 0xC1, 0x20, 0xC8]),
                _ => self.emit(&[0x66, 0x0F, 0x2E, 0xC1, 0x0F, 0x95, 0xC0, 0x0F, 0x9A, 0xC1, 0x08, 0xC8]),
            }
            self.emit(&[0x0F, 0xB6, 0xC0]);
            return;
        }
        self.operands(l, r);
        match op {
            "+" => self.emit(&[0x48, 0x01, 0xC8]),
            "-" => self.emit(&[0x48, 0x29, 0xC8]),
            "*" => self.emit(&[0x48, 0x0F, 0xAF, 0xC1]),
            "&" => self.emit(&[0x48, 0x21, 0xC8]),
            "|" => self.emit(&[0x48, 0x09, 0xC8]),
            "^" => self.emit(&[0x48, 0x31, 0xC8]),
            "<<" => self.emit(&[0x48, 0xD3, 0xE0]),
            ">>" => self.emit(&[0x48, 0xD3, 0xF8]),
            "/" | "%" if matches!(r.kind, EK::Int(v) if v != 0 && v != -1) => {
                // A constant divisor needs no zero or overflow check.
                self.emit(&[0x48, 0x99, 0x48, 0xF7, 0xF9]);
                if op == "%" {
                    self.emit(&[0x48, 0x89, 0xD0]);
                }
            }
            "/" | "%" => {
                self.emit(&[0x48, 0x85, 0xC9]);
                let nonzero = self.jnz();
                self.trap("division by zero", pos);
                self.land(nonzero);
                // Dividing by -1 would overflow for the minimum int; define it as wrapping.
                self.emit(&[0x48, 0x83, 0xF9, 0xFF]);
                let normal = self.jnz();
                if op == "/" {
                    self.emit(&[0x48, 0xF7, 0xD8]);
                } else {
                    self.emit(&[0x31, 0xC0]);
                }
                let end = self.jmp();
                self.land(normal);
                self.emit(&[0x48, 0x99, 0x48, 0xF7, 0xF9]);
                if op == "%" {
                    self.emit(&[0x48, 0x89, 0xD0]);
                }
                self.land(end);
            }
            _ => {
                let cc = match op {
                    "==" => 0x94,
                    "!=" => 0x95,
                    "<" => 0x9C,
                    "<=" => 0x9E,
                    ">" => 0x9F,
                    _ => 0x9D,
                };
                self.emit(&[0x48, 0x39, 0xC8, 0x0F, cc, 0xC0, 0x0F, 0xB6, 0xC0]);
            }
        }
    }
}

/// Adds a weight to every slot for each use, multiplied by eight per enclosing loop.
fn uses_in_stmts(body: &[Stmt], w: u64, c: &mut [u64]) {
    let deeper = (w * 8).min(1 << 40);
    for s in body {
        match &s.kind {
            SK::Let(_, _, e, slot) => {
                c[*slot] += w;
                uses_in_expr(e, w, c);
            }
            SK::Fail(e) | SK::Assert(e) | SK::Expr(e) => uses_in_expr(e, w, c),
            SK::Assign(a, b) => {
                uses_in_expr(a, w, c);
                uses_in_expr(b, w, c);
            }
            SK::If(x, a, b) => {
                uses_in_expr(x, w, c);
                uses_in_stmts(a, w, c);
                uses_in_stmts(b, w, c);
            }
            SK::IfLet(_, slot, x, a, b) => {
                c[*slot] += w;
                uses_in_expr(x, w, c);
                uses_in_stmts(a, w, c);
                uses_in_stmts(b, w, c);
            }
            SK::While(x, b) => {
                uses_in_expr(x, deeper, c);
                uses_in_stmts(b, deeper, c);
            }
            SK::ForRange(_, slot, lo, hi, hislot, b) => {
                c[*slot] += 3 * deeper;
                c[*hislot] += deeper;
                uses_in_expr(lo, w, c);
                uses_in_expr(hi, w, c);
                uses_in_stmts(b, deeper, c);
            }
            SK::ForEach(_, _, e, slots, b) => {
                c[slots[0]] += 3 * deeper;
                c[slots[1]] += deeper;
                c[slots[2]] += deeper;
                uses_in_expr(e, w, c);
                uses_in_stmts(b, deeper, c);
            }
            SK::Return(e) => {
                if let Some(e) = e {
                    uses_in_expr(e, w, c);
                }
            }
            SK::Match(e, arms, els, tmp) => {
                c[*tmp] += w * (arms.len() as u64 + 1);
                uses_in_expr(e, w, c);
                for a in arms {
                    for (_, slot) in &a.binds {
                        c[*slot] += w;
                    }
                    uses_in_stmts(&a.body, w, c);
                }
                if let Some(b) = els {
                    uses_in_stmts(b, w, c);
                }
            }
            SK::Break | SK::Continue => {}
        }
    }
}

fn uses_in_expr(e: &Expr, w: u64, c: &mut [u64]) {
    match &e.kind {
        EK::Local(slot) => c[*slot] += w,
        EK::Call(_, xs) | EK::Interp(xs) | EK::ArrayLit(xs) | EK::EnumLit(_, xs) => {
            for x in xs {
                uses_in_expr(x, w, c);
            }
        }
        EK::CallValue(f, xs) => {
            uses_in_expr(f, w, c);
            for x in xs {
                uses_in_expr(x, w, c);
            }
        }
        EK::FuncRef(_) => {}
        EK::Make(_, x) | EK::Field(x, _, _) | EK::Unary(_, x) | EK::Try(x) | EK::Len(x) | EK::Cast(x) | EK::DataPtr(x) => uses_in_expr(x, w, c),
        EK::Index(a, b) | EK::Binary(_, a, b) | EK::Or(a, b, _) | EK::MapOr(a, b) => {
            uses_in_expr(a, w, c);
            uses_in_expr(b, w, c);
        }
        EK::Range(a, b, x) => {
            uses_in_expr(a, w, c);
            uses_in_expr(b, w, c);
            if let Some(x) = x {
                uses_in_expr(x, w, c);
            }
        }
        EK::StructLit(_, fields) => {
            for f in fields {
                uses_in_expr(&f.2, w, c);
            }
        }
        EK::Catch(x, _, slot, body) => {
            c[*slot] += w;
            uses_in_expr(x, w, c);
            uses_in_stmts(body, w, c);
        }
        EK::MethodCall(..) | EK::Int(_) | EK::Float(_) | EK::Str(_) | EK::Bool(_) | EK::None | EK::Ident(_) | EK::Global(_) => {}
    }
}

fn calls_in_stmts<'a>(body: &'a [Stmt], out: &mut Vec<&'a String>) {
    for s in body {
        match &s.kind {
            SK::Let(_, _, e, _) | SK::Fail(e) | SK::Assert(e) | SK::Expr(e) => calls_in_expr(e, out),
            SK::Assign(a, b) => {
                calls_in_expr(a, out);
                calls_in_expr(b, out);
            }
            SK::If(c, a, b) | SK::IfLet(_, _, c, a, b) => {
                calls_in_expr(c, out);
                calls_in_stmts(a, out);
                calls_in_stmts(b, out);
            }
            SK::While(c, b) | SK::ForEach(_, _, c, _, b) => {
                calls_in_expr(c, out);
                calls_in_stmts(b, out);
            }
            SK::ForRange(_, _, lo, hi, _, b) => {
                calls_in_expr(lo, out);
                calls_in_expr(hi, out);
                calls_in_stmts(b, out);
            }
            SK::Return(e) => {
                if let Some(e) = e {
                    calls_in_expr(e, out);
                }
            }
            SK::Match(e, arms, els, _) => {
                calls_in_expr(e, out);
                for a in arms {
                    calls_in_stmts(&a.body, out);
                }
                if let Some(b) = els {
                    calls_in_stmts(b, out);
                }
            }
            SK::Break | SK::Continue => {}
        }
    }
}

fn calls_in_expr<'a>(e: &'a Expr, out: &mut Vec<&'a String>) {
    match &e.kind {
        EK::Call(n, args) => {
            out.push(n);
            for a in args {
                calls_in_expr(a, out);
            }
        }
        // A function used as a value may be called from anywhere, so it stays in the program.
        EK::FuncRef(n) => out.push(n),
        EK::CallValue(f, args) => {
            calls_in_expr(f, out);
            for a in args {
                calls_in_expr(a, out);
            }
        }
        EK::Interp(xs) | EK::ArrayLit(xs) | EK::EnumLit(_, xs) => {
            for x in xs {
                calls_in_expr(x, out);
            }
        }
        EK::Make(_, x) | EK::Field(x, _, _) | EK::Unary(_, x) | EK::Try(x) | EK::Len(x) | EK::Cast(x) | EK::DataPtr(x) => calls_in_expr(x, out),
        EK::Index(a, b) | EK::Binary(_, a, b) | EK::Or(a, b, _) | EK::MapOr(a, b) => {
            calls_in_expr(a, out);
            calls_in_expr(b, out);
        }
        EK::Range(a, b, c) => {
            calls_in_expr(a, out);
            calls_in_expr(b, out);
            if let Some(c) = c {
                calls_in_expr(c, out);
            }
        }
        EK::StructLit(_, fields) => {
            for f in fields {
                calls_in_expr(&f.2, out);
            }
        }
        EK::Catch(x, _, _, body) => {
            calls_in_expr(x, out);
            calls_in_stmts(body, out);
        }
        EK::Int(_) | EK::Float(_) | EK::Str(_) | EK::Bool(_) | EK::None | EK::Ident(_) | EK::Local(_) | EK::Global(_) | EK::MethodCall(..) => {}
    }
}

fn is_bytes(t: &Type) -> bool {
    match t {
        Type::Str => true,
        Type::Slice(e) => **e == Type::Byte,
        _ => false,
    }
}
