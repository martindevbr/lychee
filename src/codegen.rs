//! Checked tree to x86-64 machine code (Windows calling convention).
//!
//! Every value is one 64-bit word. Expressions leave their result in rax and
//! use the machine stack for temporaries. Fallible functions return the error
//! string in rdx (zero means success).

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
    /// Words currently pushed on the stack inside the function body.
    depth: i64,
    nparams: usize,
    fallible: bool,
    is_test: bool,
    ret_ok: Vec<usize>,
    ret: Vec<usize>,
    /// (break patches, continue patches, stack depth at loop entry) per enclosing loop.
    loops: Vec<(Vec<usize>, Vec<usize>, i64)>,
    frame: i32,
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
        depth: 0,
        nparams: 0,
        fallible: false,
        is_test: false,
        ret_ok: Vec::new(),
        ret: Vec::new(),
        loops: Vec::new(),
        frame: 0,
    };
    for (i, f) in prog.funcs.iter().enumerate() {
        g.index.insert(&f.name, i);
    }
    // Keep only what the program can reach from its entry point.
    let mut live = vec![false; prog.funcs.len()];
    let mut work: Vec<usize> = ["__entry", "__trap", "__alloc"].iter().filter_map(|n| g.index.get(n).copied()).collect();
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
    // Process entry: align the stack and enter the generated `__entry`, which never returns.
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
    fn pop_rdx(&mut self) {
        self.emit(&[0x5A]);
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
    fn load(&mut self, slot: usize) {
        self.emit(&[0x48, 0x8B, 0x85]);
        self.emit32(self.disp(slot));
    }
    fn store(&mut self, slot: usize) {
        self.emit(&[0x48, 0x89, 0x85]);
        self.emit32(self.disp(slot));
    }
    fn load_rcx(&mut self, slot: usize) {
        self.emit(&[0x48, 0x8B, 0x8D]);
        self.emit32(self.disp(slot));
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

    /// Stores a string literal as [len][cap][bytes][0] and returns its data offset.
    fn literal(&mut self, s: &[u8]) -> usize {
        if let Some(o) = self.strs.get(s) {
            return *o;
        }
        while self.data.len() % 8 != 0 {
            self.data.push(0);
        }
        let off = self.data.len();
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

    /// Stops the program with a message. Used for bounds, division and assert failures.
    fn trap(&mut self, msg: &str, pos: Pos) {
        let words = 4 + (self.depth & 1);
        self.emit(&[0x48, 0x81, 0xEC]);
        self.emit32(words as i32 * 8);
        let m = self.literal(msg.as_bytes());
        let w = self.literal(&self.where_str(pos));
        self.rip_data(&[0x48, 0x8D, 0x0D], m);
        self.rip_data(&[0x48, 0x8D, 0x15], w);
        let f = self.index["__trap"];
        self.call_fn(f);
    }

    fn func(&mut self, f: &'a Func) {
        self.nparams = f.params.len();
        self.fallible = f.fallible;
        self.is_test = f.is_test;
        self.depth = 0;
        self.ret_ok.clear();
        self.ret.clear();
        let locals = f.nslots - self.nparams;
        let frame = ((locals * 8 + 15) / 16 * 16) as i32;
        self.frame = frame;
        self.emit(&[0x55, 0x48, 0x89, 0xE5]);
        if frame > 0 {
            self.emit(&[0x48, 0x81, 0xEC]);
            self.emit32(frame);
        }
        // Spill register arguments into the home slots reserved by the caller.
        let homes: [&[u8]; 4] = [&[0x48, 0x89, 0x4D, 0x10], &[0x48, 0x89, 0x55, 0x18], &[0x4C, 0x89, 0x45, 0x20], &[0x4C, 0x89, 0x4D, 0x28]];
        for h in homes.iter().take(self.nparams.min(4)) {
            self.emit(h);
        }
        self.block(&f.body);
        for at in std::mem::take(&mut self.ret_ok) {
            self.land(at);
        }
        if f.fallible {
            self.emit(&[0x31, 0xD2]);
        }
        for at in std::mem::take(&mut self.ret) {
            self.land(at);
        }
        self.emit(&[0x48, 0x89, 0xEC, 0x5D, 0xC3]);
    }

    fn block(&mut self, body: &'a [Stmt]) {
        for s in body {
            self.stmt(s);
        }
    }

    fn stmt(&mut self, s: &'a Stmt) {
        match &s.kind {
            SK::Let(_, _, e, slot) => {
                self.expr(e);
                self.store(*slot);
            }
            SK::Assign(target, e) => match &target.kind {
                EK::Local(slot) => {
                    self.expr(e);
                    self.store(*slot);
                }
                EK::Global(i) => {
                    self.expr(e);
                    self.rip_data(&[0x48, 0x89, 0x05], self.global_off[*i]);
                }
                EK::Field(obj, _, idx) => {
                    self.expr(obj);
                    self.push();
                    self.expr(e);
                    self.pop_rcx();
                    self.emit(&[0x48, 0x89, 0x81]);
                    self.emit32(8 * *idx as i32);
                }
                EK::Index(obj, idx) => {
                    self.expr(obj);
                    self.push();
                    self.expr(idx);
                    self.push();
                    self.expr(e);
                    self.pop_rcx();
                    self.pop_rdx();
                    self.emit(&[0x48, 0x3B, 0x0A]);
                    let ok = self.jump(&[0x0F, 0x82]);
                    self.trap("index out of bounds", s.pos);
                    self.land(ok);
                    if is_bytes(&obj.ty) {
                        self.emit(&[0x88, 0x44, 0x0A, 0x10]);
                    } else {
                        self.emit(&[0x48, 0x89, 0x44, 0xCA, 0x10]);
                    }
                }
                _ => {}
            },
            SK::If(c, a, b) => {
                self.expr(c);
                self.test_rax();
                let to_else = self.jz();
                self.block(a);
                if b.is_empty() {
                    self.land(to_else);
                } else {
                    let end = self.jmp();
                    self.land(to_else);
                    self.block(b);
                    self.land(end);
                }
            }
            SK::IfLet(_, slot, e, a, b) => {
                self.expr(e);
                self.test_rax();
                let to_else = self.jz();
                self.store(*slot);
                self.block(a);
                let end = self.jmp();
                self.land(to_else);
                self.block(b);
                self.land(end);
            }
            SK::While(c, body) => {
                let top = self.code.len();
                self.expr(c);
                self.test_rax();
                let out = self.jz();
                self.loops.push((vec![out], Vec::new(), self.depth));
                self.block(body);
                let (breaks, continues, _) = self.loops.pop().unwrap();
                for at in continues {
                    self.land(at);
                }
                self.jmp_back(top);
                for at in breaks {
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
                self.loops.push((vec![out], Vec::new(), self.depth));
                self.block(body);
                let (breaks, continues, _) = self.loops.pop().unwrap();
                for at in continues {
                    self.land(at);
                }
                self.emit(&[0x48, 0xFF, 0x85]);
                self.emit32(self.disp(*slot));
                self.jmp_back(top);
                for at in breaks {
                    self.land(at);
                }
            }
            SK::ForEach(_, _, e, slots, body) => {
                let [idx, var, coll] = *slots;
                self.expr(e);
                self.store(coll);
                self.const_rax(0);
                self.store(idx);
                let top = self.code.len();
                self.load(coll);
                self.load_rcx(idx);
                self.emit(&[0x48, 0x3B, 0x08]);
                let out = self.jump(&[0x0F, 0x83]);
                self.load_elem(is_bytes(&e.ty));
                self.store(var);
                self.loops.push((vec![out], Vec::new(), self.depth));
                self.block(body);
                let (breaks, continues, _) = self.loops.pop().unwrap();
                for at in continues {
                    self.land(at);
                }
                self.emit(&[0x48, 0xFF, 0x85]);
                self.emit32(self.disp(idx));
                self.jmp_back(top);
                for at in breaks {
                    self.land(at);
                }
            }
            SK::Return(e) => {
                if let Some(e) = e {
                    self.expr(e);
                }
                let at = self.jmp();
                if self.fallible {
                    self.ret_ok.push(at);
                } else {
                    self.ret.push(at);
                }
            }
            SK::Fail(e) => {
                self.expr(e);
                self.emit(&[0x48, 0x89, 0xC2]);
                let at = self.jmp();
                self.ret.push(at);
            }
            SK::Break => {
                self.unwind_to_loop();
                let at = self.jmp();
                self.loops.last_mut().unwrap().0.push(at);
            }
            SK::Continue => {
                self.unwind_to_loop();
                let at = self.jmp();
                self.loops.last_mut().unwrap().1.push(at);
            }
            SK::Assert(c) => {
                self.expr(c);
                self.test_rax();
                let ok = self.jnz();
                if self.is_test {
                    let mut msg = b"assert failed at ".to_vec();
                    msg.extend(self.where_str(s.pos));
                    let m = self.literal(&msg);
                    self.rip_data(&[0x48, 0x8D, 0x15], m);
                    let at = self.jmp();
                    self.ret.push(at);
                } else {
                    self.trap("assert failed", s.pos);
                }
                self.land(ok);
            }
            SK::Expr(e) => self.expr(e),
            SK::Match(e, arms, els, tmp) => {
                self.expr(e);
                self.store(*tmp);
                let mut ends = Vec::new();
                for arm in arms {
                    self.load(*tmp);
                    self.emit(&[0x48, 0x8B, 0x00, 0x48, 0x3D]);
                    self.emit32(arm.tag as i32);
                    let next = self.jnz();
                    for (i, (_, slot)) in arm.binds.iter().enumerate() {
                        self.load(*tmp);
                        self.emit(&[0x48, 0x8B, 0x80]);
                        self.emit32(8 * (i as i32 + 1));
                        self.store(*slot);
                    }
                    self.block(&arm.body);
                    ends.push(self.jmp());
                    self.land(next);
                }
                if let Some(b) = els {
                    self.block(b);
                }
                for at in ends {
                    self.land(at);
                }
            }
        }
    }

    /// A break/continue inside a `catch` block may leave temporaries on the stack; drop them.
    fn unwind_to_loop(&mut self) {
        let target = self.loops.last().unwrap().2;
        if self.depth != target {
            self.emit(&[0x48, 0x8D, 0xA5]);
            self.emit32(-(self.frame + 8 * target as i32));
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

    fn call(&mut self, name: &str, args: &'a [Expr]) {
        let idx = match self.index.get(name) {
            Some(i) => *i,
            None => panic!("internal: unresolved function {}", name),
        };
        let n = args.len() as i64;
        let words = n.max(4);
        let total = words + ((self.depth + words) & 1);
        self.emit(&[0x48, 0x81, 0xEC]);
        self.emit32(total as i32 * 8);
        self.depth += total;
        for (i, a) in args.iter().enumerate() {
            self.expr(a);
            self.emit(&[0x48, 0x89, 0x84, 0x24]);
            self.emit32(i as i32 * 8);
        }
        let regs: [&[u8]; 4] = [&[0x48, 0x8B, 0x0C, 0x24], &[0x48, 0x8B, 0x54, 0x24, 0x08], &[0x4C, 0x8B, 0x44, 0x24, 0x10], &[0x4C, 0x8B, 0x4C, 0x24, 0x18]];
        for r in regs.iter().take(args.len().min(4)) {
            self.emit(r);
        }
        self.call_fn(idx);
        self.emit(&[0x48, 0x81, 0xC4]);
        self.emit32(total as i32 * 8);
        self.depth -= total;
        if self.prog.funcs[idx].ret == Type::I32 {
            self.emit(&[0x48, 0x63, 0xC0]);
        }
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
            "__addr" | "__as_str" | "__as_bytes" | "__as_float" => self.expr(&args[0]),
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
            _ => return false,
        }
        true
    }

    fn expr(&mut self, e: &'a Expr) {
        match &e.kind {
            EK::Int(v) => self.const_rax(*v),
            EK::Float(v) => self.const_rax(v.to_bits() as i64),
            EK::EnumLit(tag, args) => {
                if args.is_empty() {
                    let off = match self.tags.get(tag) {
                        Some(o) => *o,
                        None => {
                            while self.data.len() % 8 != 0 {
                                self.data.push(0);
                            }
                            let o = self.data.len();
                            self.data.extend_from_slice(&(*tag as u64).to_le_bytes());
                            self.tags.insert(*tag, o);
                            o
                        }
                    };
                    self.rip_data(&[0x48, 0x8D, 0x05], off);
                } else {
                    self.alloc_words(args.len() as i64 + 1);
                    self.emit(&[0x48, 0xC7, 0x00]);
                    self.emit32(*tag as i32);
                    self.push();
                    for (i, a) in args.iter().enumerate() {
                        self.expr(a);
                        self.emit(&[0x48, 0x8B, 0x0C, 0x24, 0x48, 0x89, 0x81]);
                        self.emit32(8 * (i as i32 + 1));
                    }
                    self.pop_rax();
                }
            }
            EK::MapOr(slot, d) => {
                self.expr(slot);
                self.test_rax();
                let miss = self.jz();
                self.emit(&[0x48, 0x8B, 0x00]);
                let end = self.jmp();
                self.land(miss);
                self.expr(d);
                self.land(end);
            }
            EK::Bool(b) => self.const_rax(*b as i64),
            EK::None => self.const_rax(0),
            EK::Str(s) => {
                let off = self.literal(s);
                self.rip_data(&[0x48, 0x8D, 0x05], off);
            }
            EK::Local(slot) => self.load(*slot),
            EK::Global(i) => self.rip_data(&[0x48, 0x8B, 0x05], self.global_off[*i]),
            EK::Call(name, args) => {
                if !self.intrinsic(name, args) {
                    self.call(name, args);
                }
            }
            EK::Field(obj, _, idx) => {
                self.expr(obj);
                self.emit(&[0x48, 0x8B, 0x80]);
                self.emit32(8 * *idx as i32);
            }
            EK::Index(obj, idx) => {
                self.expr(obj);
                self.push();
                self.expr(idx);
                self.emit(&[0x48, 0x89, 0xC1]);
                self.pop_rax();
                self.emit(&[0x48, 0x3B, 0x08]);
                let ok = self.jump(&[0x0F, 0x82]);
                self.trap("index out of bounds", e.pos);
                self.land(ok);
                self.load_elem(is_bytes(&obj.ty));
            }
            EK::Len(x) => {
                self.expr(x);
                self.emit(&[0x48, 0x8B, 0x00]);
            }
            EK::Cast(x) => self.expr(x),
            EK::DataPtr(x) => {
                self.expr(x);
                self.emit(&[0x48, 0x83, 0xC0, 0x10]);
            }
            EK::StructLit(_, fields) => {
                self.alloc_words(fields.len() as i64);
                self.push();
                for (_, idx, v) in fields {
                    self.expr(v);
                    self.emit(&[0x48, 0x8B, 0x0C, 0x24, 0x48, 0x89, 0x81]);
                    self.emit32(8 * *idx as i32);
                }
                self.pop_rax();
            }
            EK::ArrayLit(items) => {
                let bytes = is_bytes(&e.ty);
                let size = if bytes { items.len() + 1 } else { items.len() * 8 };
                self.alloc_words((16 + size as i64 + 7) / 8);
                // Header: length and capacity.
                self.emit(&[0x48, 0xC7, 0x00]);
                self.emit32(items.len() as i32);
                self.emit(&[0x48, 0xC7, 0x40, 0x08]);
                self.emit32(items.len() as i32);
                self.push();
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
                let at = self.jmp();
                self.ret.push(at);
                self.land(ok);
            }
            EK::Catch(inner, _, slot, body) => {
                self.expr(inner);
                self.emit(&[0x48, 0x85, 0xD2]);
                let ok = self.jz();
                self.emit(&[0x48, 0x89, 0x95]);
                self.emit32(self.disp(*slot));
                let saved = self.depth;
                self.block(body);
                self.depth = saved;
                self.land(ok);
            }
            EK::Or(inner, d, fallible) => {
                self.expr(inner);
                let ok = if *fallible {
                    self.emit(&[0x48, 0x85, 0xD2]);
                    self.jz()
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

    /// rax = address of `words` zeroed words from the allocator.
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

    fn binary(&mut self, op: &str, l: &'a Expr, r: &'a Expr, pos: Pos) {
        if op == "&&" || op == "||" {
            self.expr(l);
            self.test_rax();
            let short = if op == "&&" { self.jz() } else { self.jnz() };
            self.expr(r);
            self.land(short);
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
        self.expr(l);
        self.push();
        self.expr(r);
        self.emit(&[0x48, 0x89, 0xC1]);
        self.pop_rax();
        match op {
            "+" => self.emit(&[0x48, 0x01, 0xC8]),
            "-" => self.emit(&[0x48, 0x29, 0xC8]),
            "*" => self.emit(&[0x48, 0x0F, 0xAF, 0xC1]),
            "&" => self.emit(&[0x48, 0x21, 0xC8]),
            "|" => self.emit(&[0x48, 0x09, 0xC8]),
            "^" => self.emit(&[0x48, 0x31, 0xC8]),
            "<<" => self.emit(&[0x48, 0xD3, 0xE0]),
            ">>" => self.emit(&[0x48, 0xD3, 0xF8]),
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
