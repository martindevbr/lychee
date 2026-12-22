//! Checked tree to IR.
//!
//! Every value is one 64-bit word. Fallible functions return an error string
//! beside the result (zero means success).
//!
//! Memory: every heap object carries a reference count. An expression of a
//! counted type yields an owned reference; whoever receives it stores it or
//! releases it. Parameters are borrowed from the caller. Locals own what they
//! hold and release it when their block ends or when control leaves early.
//! All of this is written out here as explicit `Retain` and `Release`
//! instructions, so that later passes can see and remove them.

use crate::ast::*;
use crate::borrow::{self, FieldIds, Plan, Reach};
use crate::diag::Pos;
use crate::ir::{self, BinOp, Callee, Cc, FCc, Inst, Mem, Sz, UnOp, Val, V};
use std::collections::HashMap;

/// Type ids with a fixed meaning for the runtime's `__free`.
pub const TID_REF_LIST: u32 = 1;
pub const FIRST_USER_TID: usize = 4;

/// Some(nullable) when values of this type are reference counted.
pub fn counted(t: &Type) -> Option<bool> {
    match t {
        Type::Opt(_) | Type::NoneT => Some(true),
        Type::EmptyList => Some(false),
        t if t.is_ref() => Some(false),
        _ => None,
    }
}

fn is_bytes(t: &Type) -> bool {
    match t {
        Type::Str => true,
        Type::Slice(e) => **e == Type::Byte,
        _ => false,
    }
}

pub enum StaticObj {
    /// A string literal: [len][cap][address of the bytes][bytes][0].
    Str(Vec<u8>),
    /// The shared object of an enum variant without payload.
    Tag(usize),
    /// A named function used as a value: one word, the address of its code.
    Func(usize),
}

/// Static objects referenced by the IR. They get a place in the data section
/// only when the emitter meets an instruction that uses them.
#[derive(Default)]
pub struct Statics {
    pub items: Vec<StaticObj>,
    strs: HashMap<Vec<u8>, usize>,
    tags: HashMap<usize, usize>,
    funcs: HashMap<usize, usize>,
    /// Text of a source position, by file and line.
    places: HashMap<(u16, u32), usize>,
    /// The packed position (`pack`) of each of those texts.
    pub place_pos: HashMap<usize, u32>,
}

/// A source position in one word for the stack trace table: the file in the upper 12 bits,
/// the line in the lower 20.
pub fn pack(pos: Pos) -> u32 {
    (pos.file as u32 & 0xFFF) << 20 | pos.line.min(0xFFFFF)
}

impl Statics {
    pub fn str(&mut self, s: &[u8]) -> usize {
        if let Some(i) = self.strs.get(s) {
            return *i;
        }
        self.items.push(StaticObj::Str(s.to_vec()));
        self.strs.insert(s.to_vec(), self.items.len() - 1);
        self.items.len() - 1
    }
    pub fn func(&mut self, f: usize) -> usize {
        if let Some(i) = self.funcs.get(&f) {
            return *i;
        }
        self.items.push(StaticObj::Func(f));
        self.funcs.insert(f, self.items.len() - 1);
        self.items.len() - 1
    }
    pub fn tag(&mut self, t: usize) -> usize {
        if let Some(i) = self.tags.get(&t) {
            return *i;
        }
        self.items.push(StaticObj::Tag(t));
        self.tags.insert(t, self.items.len() - 1);
        self.items.len() - 1
    }
}

pub struct Cx<'a> {
    pub prog: &'a Program,
    /// Function name to index in `prog.funcs`.
    pub index: HashMap<&'a str, usize>,
    /// Type id stored in the header of each struct and enum object.
    pub tids: HashMap<&'a str, u32>,
    pub statics: Statics,
    /// Per function: true when calling it may change the length or the buffer of a list
    /// that existed before the call (see `resizers`).
    pub resizes: Vec<bool>,
    /// Per function: may make a list give up an element (`droppers`).
    pub drops: Vec<bool>,
    /// The fields that some assignment writes, and per function the ones that a call to it may
    /// write, as bits.
    pub fields: FieldIds,
    pub sets: Vec<Vec<u64>>,
    /// Integer `+ - *` stop the program on overflow (`LYCHEE_OVF=0` turns the checks off, to
    /// measure what they cost).
    pub ovf: bool,
}

/// The size class of a block with `n` bytes of payload, and the size of a class: `__class`
/// and `__class_size` of the prelude.
pub fn block_class(n: i64) -> i64 {
    if n <= 56 {
        return ((n + 23) >> 4).max(2);
    }
    let mut c = 5;
    while block_size(c) < n + 8 {
        c += 1;
    }
    c
}

pub fn block_size(class: i64) -> i64 {
    if class <= 4 { class << 4 } else { 64 << (class - 4) }
}

/// The header of a new object: one reference, the type id, the class.
fn block_head(class: i64, tid: u32) -> i64 {
    1 | (tid as i64) << 32 | class << 56
}

/// Offsets inside a list or string object: the length, the capacity, the address of the
/// elements, and the place where the elements start when they still sit inside the object.
pub const LIST_LEN: i32 = 0;
pub const LIST_CAP: i32 = 8;
pub const LIST_BUF: i32 = 16;
pub const LIST_INLINE: i32 = 24;

struct Loop {
    brk: usize,
    cont: usize,
    /// Owned slots above these marks are released by `break` and `continue`.
    break_mark: usize,
    cont_mark: usize,
    temps_mark: usize,
}

struct Lower<'a, 'c> {
    cx: &'c mut Cx<'a>,
    f: ir::Func,
    /// Block that receives instructions.
    cur: usize,
    /// True after a terminator: the next instruction opens an unreachable block.
    dead: bool,
    /// Blocks in the order they were placed.
    order: Vec<usize>,
    depth: u32,
    slot_types: &'a [Type],
    fallible: bool,
    void: bool,
    /// Slots that currently own a counted reference, innermost last.
    owned: Vec<usize>,
    /// Owned temporaries that are still waiting to be consumed.
    temps: Vec<V>,
    loops: Vec<Loop>,
    /// The value that the only map read in the expression being lowered gives (`map_update`).
    given: Option<Val>,
    /// Error register of the fallible call lowered last.
    last_err: Option<V>,
    /// Slots whose lists nothing but the local itself can reach (see `alone_slots`).
    alone: Vec<bool>,
    /// The locals that hold no reference and the uses that hand one on.
    plan: Plan,
    /// Integer `+ - *` stop on overflow. Off in the internal functions of the standard
    /// library (`__` names), whose arithmetic is on addresses and sizes of objects that exist.
    ovf: bool,
    /// Packed position of the statement or call being lowered, given to calls.
    at: u32,
    /// The program's own `main`: a failed `?` or `fail` stops the program from here, with
    /// the line, instead of returning the error.
    main: bool,
}

/// Lowers one function. Slot `n` of the checked tree becomes register `n`.
pub fn lower<'a>(cx: &mut Cx<'a>, f: &'a Func) -> ir::Func {
    let cx_trusted = cx.prog.trusted[f.pos.file as usize];
    let ovf = cx.ovf && !(cx.prog.trusted[f.pos.file as usize] && (f.name.starts_with("__") || std::env::var("LYCHEE_OVF").map_or(false, |v| v == "user")));
    let plan = if borrowing() {
        let hidden = borrow::hidden_lists(f);
        let mut fx = Effects::default();
        effects(&mut fx, cx, From::Body(&f.body), &|s| hidden[s]);
        borrow::plan(f, &reach(cx, &fx))
    } else {
        Plan::default()
    };
    let mut l = Lower {
        cx,
        f: ir::Func { name: f.name.clone(), params: (0..f.params.len() as V).collect(), blocks: Vec::new(), nv: f.nslots as V },
        cur: 0,
        dead: false,
        order: Vec::new(),
        depth: 0,
        slot_types: &f.slot_types,
        fallible: f.fallible,
        void: f.ret == Type::Void,
        owned: Vec::new(),
        temps: Vec::new(),
        loops: Vec::new(),
        last_err: None,
        given: None,
        alone: alone_slots(f),
        plan,
        ovf,
        at: pack(f.pos),
        main: f.name == "main" && f.fallible && !cx_trusted,
    };
    let entry = l.new_block();
    l.order.push(entry);
    // Parameters are borrowed. One that the body assigns to becomes an owned local.
    for slot in 0..f.params.len() {
        if f.assigned.contains(&slot) && counted(&f.params[slot].1).is_some() && !l.free(slot) {
            l.emit(Inst::Retain(Val::V(slot as V), true));
            l.owned.push(slot);
        }
    }
    for s in &f.body {
        l.stmt(s);
    }
    l.release_range(0, 0);
    let ok = if f.fallible { Some(Val::I(0)) } else { None };
    l.term(Inst::Ret(None, ok));
    l.finish()
}

impl<'a, 'c> Lower<'a, 'c> {
    fn new_block(&mut self) -> usize {
        self.f.blocks.push(ir::Block { insts: Vec::new(), depth: self.depth, cold: false });
        self.f.blocks.len() - 1
    }

    /// Continues in block `b`, falling into it from the current one.
    fn place(&mut self, b: usize) {
        if !self.dead {
            self.f.blocks[self.cur].insts.push(Inst::Jmp(b));
        }
        self.order.push(b);
        self.cur = b;
        self.dead = false;
    }

    fn emit(&mut self, i: Inst) {
        if self.dead {
            let b = self.new_block();
            self.order.push(b);
            self.cur = b;
            self.dead = false;
        }
        self.f.blocks[self.cur].insts.push(i);
    }

    fn term(&mut self, i: Inst) {
        self.emit(i);
        self.dead = true;
    }

    fn jmp(&mut self, b: usize) {
        self.term(Inst::Jmp(b));
    }

    fn br(&mut self, cc: Cc, a: Val, b: Val, t: usize, e: usize) {
        self.term(Inst::Br(cc, a, b, t, e));
    }

    /// Puts the blocks in placement order, cold ones last, and renumbers the jumps.
    fn finish(mut self) -> ir::Func {
        if !self.dead {
            self.f.blocks[self.cur].insts.push(Inst::Ret(None, None));
        }
        let mut order: Vec<usize> = self.order.iter().copied().filter(|b| !self.f.blocks[*b].cold).collect();
        order.extend(self.order.iter().copied().filter(|b| self.f.blocks[*b].cold));
        let mut map = vec![0usize; self.f.blocks.len()];
        for (new, old) in order.iter().enumerate() {
            map[*old] = new;
        }
        let mut blocks: Vec<ir::Block> = order.iter().map(|b| std::mem::take(&mut self.f.blocks[*b])).collect();
        for b in &mut blocks {
            if let Some(last) = b.insts.last_mut() {
                last.succs_mut(&mut |t| *t = map[*t]);
            }
        }
        self.f.blocks = blocks;
        self.f
    }

    fn tmp(&mut self) -> V {
        self.f.nv += 1;
        self.f.nv - 1
    }

    fn mov(&mut self, d: V, s: Val) {
        self.emit(Inst::Mov(d, s));
    }

    fn bin(&mut self, op: BinOp, a: Val, b: Val) -> Val {
        let d = self.tmp();
        self.emit(Inst::Bin(op, d, a, b));
        Val::V(d)
    }

    fn un(&mut self, op: UnOp, a: Val) -> Val {
        let d = self.tmp();
        self.emit(Inst::Un(op, d, a));
        Val::V(d)
    }

    fn load(&mut self, base: Val, disp: i32, sz: Sz) -> Val {
        let d = self.tmp();
        self.emit(Inst::Load(d, Mem::at(base, disp), sz));
        Val::V(d)
    }

    fn store(&mut self, base: Val, disp: i32, v: Val, sz: Sz) {
        self.emit(Inst::Store(Mem::at(base, disp), v, sz));
    }

    // ---- reference counts ----

    fn retain(&mut self, v: Val, nullable: bool) {
        self.emit(Inst::Retain(v, nullable));
    }

    /// Drops a reference. Releases always tolerate zero, as stored words may be empty.
    fn release(&mut self, v: Val) {
        self.emit(Inst::Release(v, true));
    }

    /// Registers an owned temporary so that an early exit releases it. Returns the mark to restore.
    fn hold(&mut self, v: Val) -> usize {
        let mark = self.temps.len();
        if let Val::V(x) = v {
            self.temps.push(x);
        }
        mark
    }

    /// Releases pending temporaries and owned slots above the given marks. State is not changed,
    /// because the code after an early exit still needs them on the normal path.
    fn release_range(&mut self, owned_from: usize, temps_from: usize) {
        for k in (temps_from..self.temps.len()).rev() {
            let t = self.temps[k];
            self.release(Val::V(t));
        }
        for k in (owned_from..self.owned.len()).rev() {
            let slot = self.owned[k];
            self.release(Val::V(slot as V));
        }
    }

    /// Evaluates a counted expression. The flag is true when the result is an owned reference
    /// that the caller must release, false when it is borrowed from a local or is a static object.
    fn eval_ref(&mut self, e: &'a Expr) -> (Val, bool) {
        match &e.kind {
            EK::Local(slot) => (Val::V(*slot as V), false),
            EK::Str(_) | EK::Layouts(_) | EK::None => (self.expr(e), false),
            EK::EnumLit(_, args) if args.is_empty() => (self.expr(e), false),
            _ => {
                let v = self.expr(e);
                (v, counted(&e.ty).is_some())
            }
        }
    }

    fn where_id(&mut self, pos: Pos) -> usize {
        if let Some(i) = self.cx.statics.places.get(&(pos.file, pos.line)) {
            return *i;
        }
        let s = format!("{}:{}", self.cx.prog.files[pos.file as usize], pos.line);
        let id = self.cx.statics.str(s.as_bytes());
        self.cx.statics.places.insert((pos.file, pos.line), id);
        self.cx.statics.place_pos.insert(id, pack(pos));
        id
    }

    /// Stops the program with a message when the condition holds.
    fn trap_if(&mut self, cc: Cc, a: Val, b: Val, msg: &str, pos: Pos) {
        let m = self.cx.statics.str(msg.as_bytes());
        let w = self.where_id(pos);
        self.emit(Inst::TrapIf(cc, a, b, m, w));
    }

    /// `+ - *` on int: checked unless the checks are turned off.
    fn arith(&mut self, op: BinOp, a: Val, b: Val, pos: Pos) -> Val {
        if !self.ovf {
            return self.bin(op, a, b);
        }
        let w = self.where_id(pos);
        let op = match op {
            BinOp::Add => BinOp::AddO(w),
            BinOp::Sub => BinOp::SubO(w),
            _ => BinOp::MulO(w),
        };
        self.bin(op, a, b)
    }

    /// In `main`: prints the error with the place and the calls that led there, and exits.
    fn main_failed(&mut self, err: Val) {
        if let Some(&i) = self.cx.index.get("__main_failed") {
            self.emit(Inst::Call { dst: None, err: None, f: Callee::Func(i), args: vec![err], at: self.at });
        }
    }

    /// Leaves the function with a value, or with an error when the flag is set.
    fn leave(&mut self, v: Option<Val>, error: bool) {
        self.release_range(0, 0);
        if error {
            self.term(Inst::Ret(None, v));
        } else {
            let ok = if self.fallible { Some(Val::I(0)) } else { None };
            let v = if self.void { None } else { v };
            self.term(Inst::Ret(v, ok));
        }
    }

    fn exit_loop(&mut self, is_break: bool) {
        let l = self.loops.last().unwrap();
        let (mark, temps, target) = (if is_break { l.break_mark } else { l.cont_mark }, l.temps_mark, if is_break { l.brk } else { l.cont });
        self.release_range(mark, temps);
        self.jmp(target);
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

    /// Jumps to `t` when `c` is true and to `e` when it is false.
    fn cond(&mut self, c: &'a Expr, t: usize, e: usize) {
        match &c.kind {
            EK::Bool(b) => self.jmp(if *b { t } else { e }),
            EK::Unary("!", x) => self.cond(x, e, t),
            EK::Binary(op, l, r) if *op == "&&" || *op == "||" => {
                let mid = self.new_block();
                if *op == "&&" {
                    self.cond(l, mid, e);
                } else {
                    self.cond(l, t, mid);
                }
                self.place(mid);
                self.cond(r, t, e);
            }
            EK::Binary(op, l, r) if matches!(*op, "==" | "!=" | "<" | "<=" | ">" | ">=") && l.ty != Type::Float && counted(&l.ty).is_none() && counted(&r.ty).is_none() => {
                let a = self.expr(l);
                let b = self.expr(r);
                self.br(int_cc(op), a, b, t, e);
            }
            _ => {
                let v = self.expr(c);
                self.br(Cc::Ne, v, Val::I(0), t, e);
            }
        }
    }

    fn stmt(&mut self, s: &'a Stmt) {
        self.at = pack(s.pos);
        match &s.kind {
            SK::Let(_, _, e, slot) => {
                if self.free(*slot) {
                    let v = self.lend(e);
                    self.mov(*slot as V, v);
                    return;
                }
                let v = self.expr(e);
                self.mov(*slot as V, v);
                if counted(&self.slot_types[*slot]).is_some() {
                    self.owned.push(*slot);
                }
            }
            SK::Assign(target, e) => match &target.kind {
                EK::Local(slot) if self.free(*slot) => {
                    let v = self.lend(e);
                    self.mov(*slot as V, v);
                }
                EK::Local(slot) => {
                    let v = self.expr(e);
                    if counted(&self.slot_types[*slot]).is_some() {
                        // Keep the old value, store the new one, then release the old.
                        let old = self.tmp();
                        self.mov(old, Val::V(*slot as V));
                        self.mov(*slot as V, v);
                        self.release(Val::V(old));
                    } else {
                        self.mov(*slot as V, v);
                    }
                }
                EK::Global(i) => {
                    let v = self.expr(e);
                    if counted(&target.ty).is_some() {
                        // A global of a counted type owns its reference, as a local does.
                        let old = self.tmp();
                        self.emit(Inst::LoadG(old, *i));
                        self.emit(Inst::StoreG(*i, v));
                        self.release(Val::V(old));
                    } else {
                        self.emit(Inst::StoreG(*i, v));
                    }
                }
                EK::Field(obj, _, idx) => {
                    let (o, owned) = self.eval_ref(obj);
                    let mark = self.temps.len();
                    if owned {
                        self.hold(o);
                    }
                    let v = self.expr(e);
                    self.temps.truncate(mark);
                    let disp = 8 * *idx as i32;
                    if counted(&target.ty).is_some() {
                        let old = self.load(o, disp, Sz::Ref);
                        self.store(o, disp, v, Sz::Ref);
                        self.release(old);
                    } else {
                        self.store(o, disp, v, Sz::Obj);
                    }
                    if owned {
                        self.release(o);
                    }
                }
                EK::Index(obj, idx) => {
                    let (o, owned) = self.eval_ref(obj);
                    let mark = self.temps.len();
                    if owned {
                        self.hold(o);
                    }
                    let i = self.expr(idx);
                    let v = self.expr(e);
                    self.temps.truncate(mark);
                    let len = self.load(o, LIST_LEN, Sz::Len);
                    self.trap_if(Cc::Uge, i, len, "index out of bounds", s.pos);
                    let buf = self.load(o, LIST_BUF, Sz::Buf);
                    if is_bytes(&obj.ty) {
                        self.emit(Inst::Store(Mem { base: buf, idx: i, scale: 1, disp: 0 }, v, Sz::B1));
                    } else {
                        let m = Mem { base: buf, idx: i, scale: 8, disp: 0 };
                        if counted(&target.ty).is_some() {
                            let old = self.tmp();
                            self.emit(Inst::Load(old, m, Sz::Ref));
                            self.emit(Inst::Store(m, v, Sz::Ref));
                            self.release(Val::V(old));
                        } else {
                            self.emit(Inst::Store(m, v, Sz::Q8));
                        }
                    }
                    if owned {
                        self.release(o);
                    }
                }
                _ => {}
            },
            SK::If(c, a, b) => {
                let then = self.new_block();
                let end = self.new_block();
                if b.is_empty() {
                    self.cond(c, then, end);
                    self.place(then);
                    self.block(a);
                } else {
                    let els = self.new_block();
                    self.cond(c, then, els);
                    self.place(then);
                    self.block(a);
                    self.jmp(end);
                    self.place(els);
                    self.block(b);
                }
                self.place(end);
            }
            SK::IfLet(_, slot, e, a, b) => {
                let lent = self.free(*slot) || self.keeps(e, From::Body(a), Some(*slot));
                let v = if lent { self.lend(e) } else { self.expr(e) };
                let then = self.new_block();
                let els = self.new_block();
                let end = self.new_block();
                self.br(Cc::Ne, v, Val::I(0), then, els);
                self.place(then);
                self.mov(*slot as V, v);
                if !lent {
                    self.owned.push(*slot);
                }
                self.block(a);
                if !lent {
                    self.release(Val::V(*slot as V));
                    self.owned.pop();
                }
                self.jmp(end);
                self.place(els);
                self.block(b);
                self.place(end);
            }
            SK::While(c, body) => {
                // Laid out with the test at the bottom: one taken branch per iteration.
                let exit = self.new_block();
                self.depth += 1;
                let top = self.new_block();
                let test = self.new_block();
                self.jmp(test);
                let mark = self.owned.len();
                self.loops.push(Loop { brk: exit, cont: test, break_mark: mark, cont_mark: mark, temps_mark: self.temps.len() });
                self.place(top);
                self.block(body);
                self.loops.pop();
                self.place(test);
                self.cond(c, top, exit);
                self.depth -= 1;
                self.place(exit);
            }
            SK::ForRange(_, slot, lo, hi, hislot, body) => {
                let v = self.expr(lo);
                self.mov(*slot as V, v);
                let v = self.expr(hi);
                self.mov(*hislot as V, v);
                let exit = self.new_block();
                self.depth += 1;
                let top = self.new_block();
                let next = self.new_block();
                let test = self.new_block();
                self.jmp(test);
                let mark = self.owned.len();
                self.loops.push(Loop { brk: exit, cont: next, break_mark: mark, cont_mark: mark, temps_mark: self.temps.len() });
                self.place(top);
                self.block(body);
                self.loops.pop();
                self.place(next);
                // Checked, so that the optimizer knows the variable only grows; the loop test
                // proves the check away (`opt::ranges`).
                let inc = if self.ovf { BinOp::AddO(self.where_id(s.pos)) } else { BinOp::Add };
                self.emit(Inst::Bin(inc, *slot as V, Val::V(*slot as V), Val::I(1)));
                self.place(test);
                self.br(Cc::Lt, Val::V(*slot as V), Val::V(*hislot as V), top, exit);
                self.depth -= 1;
                self.place(exit);
            }
            SK::ForEach(_, _, e, slots, body) => {
                let [idx, var, coll] = *slots;
                // The loop holds its own reference to the collection, unless the place it comes
                // from does that.
                let lent = self.free(coll) || self.keeps(e, From::Body(body), None);
                let v = if lent { self.lend(e) } else { self.expr(e) };
                self.mov(coll as V, v);
                let coll_counted = !lent && counted(&e.ty).is_some();
                if coll_counted {
                    self.owned.push(coll);
                }
                self.mov(idx as V, Val::I(0));
                // The loop visits the positions the list had when it started: elements that
                // the body appends are not visited, and the loop stops early when the body
                // made the list shorter than the position it has reached.
                let count = self.load(Val::V(coll as V), LIST_LEN, Sz::Len);
                // When nothing the body can reach changes the length or the buffer of a list,
                // both stay in registers for the whole loop.
                let fixed = e.ty == Type::Str || private(e) || !self.body_resizes(e, body);
                let buf = self.tmp();
                if fixed {
                    self.emit(Inst::Load(buf, Mem::at(Val::V(coll as V), LIST_BUF), Sz::Buf));
                }
                let exit = self.new_block();
                self.depth += 1;
                let top = self.new_block();
                let next = self.new_block();
                let test = self.new_block();
                self.jmp(test);
                self.place(top);
                if !fixed {
                    self.emit(Inst::Load(buf, Mem::at(Val::V(coll as V), LIST_BUF), Sz::Buf));
                }
                let elem = self.tmp();
                let bytes = is_bytes(&e.ty);
                let m = Mem { base: Val::V(buf), idx: Val::V(idx as V), scale: if bytes { 1 } else { 8 }, disp: 0 };
                self.emit(Inst::Load(elem, m, if bytes { Sz::B1 } else if counted(&self.slot_types[var]).is_some() { Sz::Ref } else { Sz::Q8 }));
                let var_counted = counted(&self.slot_types[var]).filter(|_| !self.free(var) && !self.body_keeps(var, e, body));
                if let Some(nullable) = var_counted {
                    self.retain(Val::V(elem), nullable);
                }
                self.mov(var as V, Val::V(elem));
                let mark = self.owned.len();
                if var_counted.is_some() {
                    self.owned.push(var);
                }
                self.loops.push(Loop { brk: exit, cont: next, break_mark: mark, cont_mark: self.owned.len(), temps_mark: self.temps.len() });
                self.block(body);
                self.loops.pop();
                self.place(next);
                if var_counted.is_some() {
                    self.release(Val::V(var as V));
                    self.owned.pop();
                }
                self.emit(Inst::Bin(BinOp::Add, idx as V, Val::V(idx as V), Val::I(1)));
                self.place(test);
                if fixed {
                    self.br(Cc::Ult, Val::V(idx as V), count, top, exit);
                } else {
                    // The body may have removed elements: the position must still exist.
                    let more = self.new_block();
                    self.br(Cc::Ult, Val::V(idx as V), count, more, exit);
                    self.place(more);
                    let len = self.load(Val::V(coll as V), LIST_LEN, Sz::Len);
                    self.br(Cc::Ult, Val::V(idx as V), len, top, exit);
                }
                self.depth -= 1;
                self.place(exit);
                if coll_counted {
                    self.release(Val::V(coll as V));
                    self.owned.pop();
                }
            }
            SK::Return(e) => {
                // Returning a local that owns its value hands that reference to the caller,
                // instead of taking a new one and releasing the local's.
                let held = self.owned.clone();
                let mut moved = None;
                let mut value = None;
                if let Some(e) = e {
                    let owner = match &e.kind {
                        EK::Local(slot) if counted(&e.ty).is_some() => self.owned.iter().position(|s| s == slot),
                        _ => None,
                    };
                    match (owner, &e.kind) {
                        (Some(k), EK::Local(slot)) => {
                            value = Some(Val::V(*slot as V));
                            moved = Some(k);
                        }
                        _ => value = Some(self.expr(e)),
                    }
                }
                if let Some(k) = moved {
                    self.owned.remove(k);
                }
                self.leave(value, false);
                // The code after the way out still owns what the value took over.
                self.owned = held;
            }
            SK::Fail(e) => {
                let held = self.owned.clone();
                let v = self.expr(e);
                if self.main {
                    self.at = pack(s.pos);
                    self.main_failed(v);
                }
                self.leave(Some(v), true);
                self.owned = held;
            }
            SK::Break => self.exit_loop(true),
            SK::Continue => self.exit_loop(false),
            // The checker lowers every assert to an `if`.
            SK::Assert(_) => {}
            SK::Expr(e) => {
                if self.map_update(e) {
                    return;
                }
                let v = self.expr(e);
                if counted(&e.ty).is_some() {
                    self.release(v);
                }
            }
            SK::Match(e, arms, els, tmp) => {
                let lent = self.free(*tmp) || self.keeps(e, From::Arms(arms, els), None);
                let v = if lent { self.lend(e) } else { self.expr(e) };
                self.mov(*tmp as V, v);
                let subject_counted = !lent && counted(&e.ty).is_some();
                if subject_counted {
                    self.owned.push(*tmp);
                }
                let end = self.new_block();
                for arm in arms {
                    let tag = self.load(Val::V(*tmp as V), 0, Sz::Q8);
                    let hit = self.new_block();
                    let next = self.new_block();
                    self.br(Cc::Eq, tag, Val::I(arm.tag as i64), hit, next);
                    self.place(hit);
                    let mark = self.owned.len();
                    for (i, (name, slot)) in arm.binds.iter().enumerate() {
                        if name == "_" {
                            continue;
                        }
                        let x = self.load(Val::V(*tmp as V), 8 * (i as i32 + 1), Sz::Q8);
                        if let Some(nullable) = counted(&self.slot_types[*slot]).filter(|_| !self.free(*slot)) {
                            self.retain(x, nullable);
                            self.owned.push(*slot);
                        }
                        self.mov(*slot as V, x);
                    }
                    for st in &arm.body {
                        self.stmt(st);
                    }
                    let temps = self.temps.len();
                    self.release_range(mark, temps);
                    self.owned.truncate(mark);
                    self.jmp(end);
                    self.place(next);
                }
                if let Some(b) = els {
                    self.block(b);
                }
                self.place(end);
                if subject_counted {
                    self.release(Val::V(*tmp as V));
                    self.owned.pop();
                }
            }
        }
    }

    /// `m[k] = (m[k] or 0) + 1` and `m[k] += x`: finds the key once. When it is there, the new
    /// value goes to the address where the old one was read; else the statement runs as
    /// written. True when `e` was such a statement, and has been lowered.
    fn map_update(&mut self, e: &'a Expr) -> bool {
        let EK::Call(name, args) = &e.kind else { return false };
        if name != "__map_set" || counted(&args[2].ty).is_some() {
            return false;
        }
        let (EK::Local(m), EK::Local(k)) = (&args[0].kind, &args[1].kind) else { return false };
        if reads_place(&args[2], *m, *k) != Some(1) {
            return false;
        }
        self.at = pack(e.pos);
        let idx = self.cx.index["__map_slot"];
        let p = self.tmp();
        self.emit(Inst::Call { dst: Some(p), err: None, f: Callee::Func(idx), args: vec![Val::V(*m as V), Val::V(*k as V)], at: self.at });
        let hit = self.new_block();
        let miss = self.new_block();
        let end = self.new_block();
        self.br(Cc::Ne, Val::V(p), Val::I(0), hit, miss);
        self.place(hit);
        let old = self.load(Val::V(p), 0, Sz::Q8);
        self.given = Some(old);
        let v = self.expr(&args[2]);
        self.given = None;
        self.store(Val::V(p), 0, v, Sz::Q8);
        self.jmp(end);
        self.place(miss);
        self.expr(e);
        self.place(end);
        true
    }

    /// True when a call with these arguments lends at least one owned temporary.
    fn lends(args: &[Expr]) -> bool {
        args.iter().any(|a| {
            let e = match &a.kind {
                EK::DataPtr(x) => &**x,
                _ => a,
            };
            counted(&e.ty).is_some() && !borrowed(e)
        })
    }

    /// Calls a function. Counted arguments are lent to the callee: temporaries stay alive during
    /// the call and are released when it returns. With `slot_load`, the result is the address of
    /// a map value: the value is read (zero when the key is absent) before the arguments are
    /// released, and the address comes back as the second result.
    fn call(&mut self, name: &str, args: &'a [Expr], slot_load: Option<Option<bool>>, callee: Option<&'a Expr>) -> (Val, Val) {
        let idx = match (callee, self.cx.index.get(name)) {
            (Some(_), _) => None,
            (None, Some(i)) => Some(*i),
            (None, None) => panic!("internal: unresolved function {}", name),
        };
        let at = self.at;
        let temps_mark = self.temps.len();
        let mut vals = Vec::with_capacity(args.len() + 1);
        let mut kept = Vec::new();
        // A function value is an object whose first word is the address of the code. It is
        // passed as a last, hidden argument: a function literal finds its captured values in
        // it, and any other function ignores it.
        let mut env = None;
        let target = match callee {
            Some(f) => {
                let (fv, owned) = self.eval_ref(f);
                if owned {
                    if let Val::V(x) = fv {
                        self.temps.push(x);
                        kept.push(fv);
                    }
                }
                env = Some(fv);
                Callee::Value(self.load(fv, 0, Sz::Q8))
            }
            None => Callee::Func(idx.unwrap()),
        };
        // The system (and the machine code of __clone) starts a thread at the address of the
        // code, not at a function object.
        let native = idx.map_or(false, |i| self.cx.prog.funcs[i].ext.is_some() || name == "__clone");
        // A new object, or the last use of a local, goes into the list with its reference.
        let gives = name == "__putr" && borrowing() && (!borrowed(&args[1]) || self.moves(&args[1]).is_some());
        for (k, a) in args.iter().enumerate() {
            if gives && k == 1 {
                let v = self.expr(a);
                vals.push(v);
                continue;
            }
            if counted(&a.ty).is_some() && !borrowed(a) && self.keeps(a, From::Call(idx, args), None) {
                let v = self.lend(a);
                vals.push(v);
                continue;
            }
            if let (true, EK::FuncRef(n)) = (native, &a.kind) {
                let d = self.tmp();
                self.emit(Inst::FnAddr(d, self.cx.index[n.as_str()]));
                vals.push(Val::V(d));
                continue;
            }
            let (inner, is_ptr) = match &a.kind {
                EK::DataPtr(x) => (&**x, true),
                _ => (a, false),
            };
            let mut v = if is_ptr || counted(&inner.ty).is_some() { self.eval_ref(inner).0 } else { self.expr(a) };
            if counted(&inner.ty).is_some() && !borrowed(inner) {
                if let Val::V(x) = v {
                    self.temps.push(x);
                    kept.push(v);
                }
            }
            if is_ptr {
                v = self.load(v, LIST_BUF, Sz::Q8);
            }
            vals.push(v);
        }
        if let Some(fv) = env {
            vals.push(fv);
        }
        let (ret, fallible) = match (idx, callee) {
            (Some(i), _) => (self.cx.prog.funcs[i].ret.clone(), self.cx.prog.funcs[i].fallible),
            (None, Some(f)) => match &f.ty {
                Type::Fn(_, r, fl) => ((**r).clone(), *fl),
                _ => (Type::Int, false),
            },
            _ => unreachable!(),
        };
        let dst = if ret != Type::Void { Some(self.tmp()) } else { None };
        let err = if fallible { Some(self.tmp()) } else { None };
        let target = if gives { Callee::Func(self.cx.index["__putm"]) } else { target };
        self.emit(Inst::Call { dst, err, f: target, args: vals, at });
        let mut res = dst.map(Val::V).unwrap_or(Val::I(0));
        if ret == Type::I32 {
            res = self.un(UnOp::Sext32, res);
        }
        let addr = res;
        if let Some(value) = slot_load {
            let r = self.tmp();
            self.mov(r, Val::I(0));
            let hit = self.new_block();
            let join = self.new_block();
            self.br(Cc::Ne, addr, Val::I(0), hit, join);
            self.place(hit);
            let x = self.load(addr, 0, Sz::Q8);
            if let Some(nullable) = value {
                self.retain(x, nullable);
            }
            self.mov(r, x);
            self.place(join);
            res = Val::V(r);
        }
        for v in kept {
            self.release(v);
        }
        self.temps.truncate(temps_mark);
        self.last_err = err;
        (res, addr)
    }

    fn intrinsic(&mut self, name: &str, args: &'a [Expr], pos: Pos) -> Option<Val> {
        let v = match name {
            "__ld" => {
                let a = self.expr(&args[0]);
                self.load(a, 0, Sz::Q8)
            }
            "__ldb" => {
                let a = self.expr(&args[0]);
                self.load(a, 0, Sz::B1)
            }
            "__st" | "__stb" => {
                let a = self.expr(&args[0]);
                let v = self.expr(&args[1]);
                self.store(a, 0, v, if name == "__st" { Sz::Q8 } else { Sz::B1 });
                Val::I(0)
            }
            // The raw address of an object, without taking a reference.
            "__addr" => {
                let (v, owned) = self.eval_ref(&args[0]);
                if owned {
                    self.release(v);
                }
                v
            }
            // A typed view of the same object. Coming from a raw address, the view takes a reference.
            "__as_str" | "__as_bytes" => {
                let v = self.expr(&args[0]);
                if counted(&args[0].ty).is_none() {
                    let t = self.tmp();
                    self.mov(t, v);
                    self.retain(Val::V(t), true);
                    Val::V(t)
                } else {
                    v
                }
            }
            // Hands over a freshly allocated raw block as a typed object, with its first reference.
            "__take_str" | "__take_bytes" | "__as_float" | "__float_bits" => self.expr(&args[0]),
            "__inc" => {
                let v = self.expr(&args[0]);
                self.retain(v, true);
                v
            }
            "__dec" => {
                let v = self.expr(&args[0]);
                self.release(v);
                Val::I(0)
            }
            "__tid" => {
                let a = self.expr(&args[0]);
                let v = self.load(a, -4, Sz::D4);
                self.bin(BinOp::And, v, Val::I(0xFF_FFFF))
            }
            "__settid" => {
                let a = self.expr(&args[0]);
                let v = self.expr(&args[1]);
                // Only the ids below 4, of lists and maps, are given to an object that exists.
                self.store(a, -4, v, Sz::B1);
                Val::I(0)
            }
            "__fill" | "__copy" => {
                let a = self.expr(&args[0]);
                let b = self.expr(&args[1]);
                let c = self.expr(&args[2]);
                self.emit(if name == "__fill" { Inst::Fill(a, b, c) } else { Inst::Copy(a, b, c) });
                Val::I(0)
            }
            // Calls a fallible function value with one word argument: __callf(f, a) returns the
            // error, 0 when there is none.
            "__callf" => {
                let f = self.expr(&args[0]);
                let a = self.expr(&args[1]);
                let code = self.load(f, 0, Sz::Q8);
                let e = self.tmp();
                self.emit(Inst::Call { dst: None, err: Some(e), f: Callee::Value(code), args: vec![a, f], at: self.at });
                Val::V(e)
            }
            // Calls a function value with two word arguments: __call2(f, a, b).
            "__call2" => {
                let f = self.expr(&args[0]);
                let a = self.expr(&args[1]);
                let b = self.expr(&args[2]);
                let code = self.load(f, 0, Sz::Q8);
                let d = self.tmp();
                self.emit(Inst::Call { dst: Some(d), err: None, f: Callee::Value(code), args: vec![a, b, f], at: self.at });
                Val::V(d)
            }
            // 1 when the elements of a list are words, 0 for bytes; known at compile time.
            "__wide" => Val::I(!is_bytes(&args[0].ty) as i64),
            // 1 when the argument is a list of int; known at compile time.
            "__ints" => Val::I(matches!(&args[0].ty, Type::Slice(t) if **t == Type::Int) as i64),
            // Arithmetic that wraps around instead of stopping on overflow.
            "__wadd" | "__wsub" | "__wmul" => {
                let a = self.expr(&args[0]);
                let b = self.expr(&args[1]);
                let op = match name {
                    "__wadd" => BinOp::Add,
                    "__wsub" => BinOp::Sub,
                    _ => BinOp::Mul,
                };
                self.bin(op, a, b)
            }
            "__i2f" | "__f2i" | "__sqrt" => {
                let a = self.expr(&args[0]);
                let r = self.un(
                    match name {
                        "__i2f" => UnOp::I2F,
                        "__f2i" => UnOp::F2I,
                        _ => UnOp::Sqrt,
                    },
                    a,
                );
                // The machine answers the smallest int for NaN and for floats out of range,
                // and for -2^63 itself, the one float that really converts to it.
                if name == "__f2i" && self.ovf {
                    let rare = self.new_block();
                    let end = self.new_block();
                    self.br(Cc::Eq, r, Val::I(i64::MIN), rare, end);
                    self.place(rare);
                    self.trap_if(Cc::Ne, a, Val::I(0xC3E0_0000_0000_0000u64 as i64), "integer overflow", pos);
                    self.jmp(end);
                    self.place(end);
                }
                r
            }
            // Rotation of the low 32 bits: __rotl32(x, n).
            "__rotl32" => {
                let a = self.expr(&args[0]);
                let b = self.expr(&args[1]);
                self.bin(BinOp::Rol32, a, b)
            }
            "__syscall" => {
                let mut vals = [Val::I(0); 7];
                for (i, a) in args[..7].iter().enumerate() {
                    vals[i] = self.expr(a);
                }
                let d = self.tmp();
                self.emit(Inst::Syscall(d, Box::new(vals)));
                Val::V(d)
            }
            _ => return None,
        };
        Some(v)
    }

    /// Allocates `words` zeroed words with one reference and a type id.
    fn alloc_words(&mut self, words: i64, tid: u32) -> Val {
        let class = block_class(words * 8);
        let (name, args) = match class {
            2 => ("__new32", vec![Val::I(block_head(class, tid))]),
            3 => ("__new48", vec![Val::I(block_head(class, tid))]),
            _ => ("__alloc_as", vec![Val::I(words * 8), Val::I(tid as i64)]),
        };
        let idx = self.cx.index[name];
        let d = self.tmp();
        self.emit(Inst::Call { dst: Some(d), err: None, f: Callee::Func(idx), args, at: self.at });
        Val::V(d)
    }

    fn free(&self, slot: usize) -> bool {
        self.plan.free.get(slot).copied().unwrap_or(false)
    }

    /// The place in `owned` of the local that `e` uses for the last time.
    fn moves(&self, e: &Expr) -> Option<usize> {
        match e.kind {
            EK::Local(s) if self.plan.moves.contains(&(s, e.pos.line, e.pos.col)) => self.owned.iter().position(|o| *o == s),
            _ => None,
        }
    }

    /// Evaluates an expression that something else keeps alive, without taking a reference:
    /// what `borrow::plan` or `keeps` allows.
    fn lend(&mut self, e: &'a Expr) -> Val {
        match &e.kind {
            EK::Local(slot) => {
                let t = self.tmp();
                self.mov(t, Val::V(*slot as V));
                Val::V(t)
            }
            EK::Field(obj, _, idx) => {
                let o = self.lend(obj);
                self.load(o, 8 * *idx as i32, if counted(&e.ty).is_some() { Sz::Ref } else { Sz::Obj })
            }
            EK::Index(obj, idx) => {
                let o = self.lend(obj);
                self.element(o, obj, idx, e.pos)
            }
            _ => self.expr(e),
        }
    }

    /// The element of a list, without a reference.
    fn element(&mut self, o: Val, obj: &'a Expr, idx: &'a Expr, pos: Pos) -> Val {
        let i = self.expr(idx);
        let len = self.load(o, LIST_LEN, Sz::Len);
        self.trap_if(Cc::Uge, i, len, "index out of bounds", pos);
        let bytes = is_bytes(&obj.ty);
        let buf = self.load(o, LIST_BUF, Sz::Buf);
        let x = self.tmp();
        let m = Mem { base: buf, idx: i, scale: if bytes { 1 } else { 8 }, disp: 0 };
        let elem = if let Type::Slice(t) = &obj.ty { counted(t).is_some() } else { false };
        self.emit(Inst::Load(x, m, if bytes { Sz::B1 } else if elem { Sz::Ref } else { Sz::Q8 }));
        Val::V(x)
    }

    /// Evaluates an expression. A counted result is an owned reference.
    fn expr(&mut self, e: &'a Expr) -> Val {
        match &e.kind {
            EK::Int(v) => Val::I(*v),
            EK::Float(v) => Val::I(v.to_bits() as i64),
            EK::Bool(b) => Val::I(*b as i64),
            EK::None => Val::I(0),
            EK::Str(s) => {
                let id = self.cx.statics.str(s);
                let d = self.tmp();
                self.emit(Inst::Static(d, id));
                Val::V(d)
            }
            EK::Layouts(s) => {
                let mut lines = Vec::new();
                for line in s.split(|&b| b == b'\n') {
                    let mut l = line.to_vec();
                    if let Some(eq) = line.iter().position(|&b| b == b'=') {
                        let name = std::str::from_utf8(&line[..eq]).unwrap_or("");
                        let tid = self.cx.tids.get(name).copied().unwrap_or(0);
                        l.splice(eq + 2..eq + 2, tid.to_string().into_bytes());
                    }
                    lines.push(l);
                }
                let out = lines.join(&b'\n');
                let id = self.cx.statics.str(&out);
                let d = self.tmp();
                self.emit(Inst::Static(d, id));
                Val::V(d)
            }
            EK::Local(slot) => match counted(&e.ty) {
                Some(_) if self.moves(e).is_some() => {
                    let k = self.moves(e).unwrap();
                    self.owned.remove(k);
                    let t = self.tmp();
                    self.mov(t, Val::V(*slot as V));
                    Val::V(t)
                }
                Some(nullable) => {
                    // A copy, so that the reference taken here stays tied to this value even
                    // when the local is assigned again before the copy is consumed.
                    let t = self.tmp();
                    self.mov(t, Val::V(*slot as V));
                    self.retain(Val::V(t), nullable);
                    Val::V(t)
                }
                None => Val::V(*slot as V),
            },
            EK::Global(i) => {
                let d = self.tmp();
                self.emit(Inst::LoadG(d, *i));
                // Reading a counted global gives an owned reference; it may still be empty.
                if counted(&e.ty).is_some() {
                    self.retain(Val::V(d), true);
                }
                Val::V(d)
            }
            EK::Call(name, args) => {
                if let (Some(v), "__map_get") = (self.given, name.as_str()) {
                    return v;
                }
                self.at = pack(e.pos);
                match self.intrinsic(name, args, e.pos) {
                    Some(v) => v,
                    None => self.call(name, args, None, None).0,
                }
            }
            EK::FuncRef(name) => {
                let idx = self.cx.index[name.as_str()];
                let id = self.cx.statics.func(idx);
                let d = self.tmp();
                self.emit(Inst::Static(d, id));
                Val::V(d)
            }
            EK::Closure(name, env, vals) => {
                // The environment: the address of the code, then the captured values.
                let p = self.alloc_words(vals.len() as i64 + 1, self.cx.tids[env.as_str()]);
                let idx = self.cx.index[name.as_str()];
                let code = self.tmp();
                self.emit(Inst::FnAddr(code, idx));
                self.store(p, 0, Val::V(code), Sz::Q8);
                let mark = self.hold(p);
                for (i, v) in vals.iter().enumerate() {
                    let v = self.expr(v);
                    self.store(p, 8 * (i as i32 + 1), v, Sz::Q8);
                }
                self.temps.truncate(mark);
                p
            }
            EK::CallValue(f, args) => {
                self.at = pack(e.pos);
                self.call("", args, None, Some(f)).0
            }
            EK::EnumLit(tag, args) => {
                if args.is_empty() {
                    let id = self.cx.statics.tag(*tag);
                    let d = self.tmp();
                    self.emit(Inst::Static(d, id));
                    Val::V(d)
                } else {
                    let tid = match &e.ty {
                        Type::Struct(n) => self.cx.tids[n.as_str()],
                        _ => 0,
                    };
                    let p = self.alloc_words(args.len() as i64 + 1, tid);
                    self.store(p, 0, Val::I(*tag as i64), Sz::Q8);
                    let mark = self.hold(p);
                    for (i, a) in args.iter().enumerate() {
                        let v = self.expr(a);
                        self.store(p, 8 * (i as i32 + 1), v, Sz::Q8);
                    }
                    self.temps.truncate(mark);
                    p
                }
            }
            EK::MapOr(slot, d) => {
                if let Some(v) = self.given {
                    return v;
                }
                let EK::Call(name, args) = &slot.kind else { unreachable!() };
                self.at = pack(e.pos);
                let value = counted(&e.ty);
                if Self::lends(args) {
                    // The value is read before the lent arguments are released, because one
                    // of them may be the only reference to the map.
                    let (r, addr) = self.call(name, args, Some(value), None);
                    let Val::V(r) = r else { unreachable!() };
                    let miss = self.new_block();
                    let end = self.new_block();
                    self.br(Cc::Ne, addr, Val::I(0), end, miss);
                    self.place(miss);
                    let v = self.expr(d);
                    self.mov(r, v);
                    self.place(end);
                    Val::V(r)
                } else {
                    let (addr, _) = self.call(name, args, None, None);
                    let r = self.tmp();
                    let hit = self.new_block();
                    let miss = self.new_block();
                    let end = self.new_block();
                    self.br(Cc::Ne, addr, Val::I(0), hit, miss);
                    self.place(hit);
                    let x = self.load(addr, 0, Sz::Q8);
                    if let Some(nullable) = value {
                        self.retain(x, nullable);
                    }
                    self.mov(r, x);
                    self.jmp(end);
                    self.place(miss);
                    let v = self.expr(d);
                    self.mov(r, v);
                    self.place(end);
                    Val::V(r)
                }
            }
            EK::Field(obj, _, idx) => {
                let (o, owned) = self.eval_ref(obj);
                let x = self.load(o, 8 * *idx as i32, if counted(&e.ty).is_some() { Sz::Ref } else { Sz::Obj });
                if let Some(nullable) = counted(&e.ty) {
                    self.retain(x, nullable);
                }
                if owned {
                    self.release(o);
                }
                x
            }
            EK::Index(obj, idx) => {
                let (o, owned) = self.eval_ref(obj);
                let mark = self.temps.len();
                if owned {
                    self.hold(o);
                }
                let x = self.element(o, obj, idx, e.pos);
                self.temps.truncate(mark);
                if let Some(nullable) = counted(&e.ty) {
                    self.retain(x, nullable);
                }
                if owned {
                    self.release(o);
                }
                x
            }
            EK::Len(x) => {
                let (o, owned) = self.eval_ref(x);
                let n = self.load(o, 0, Sz::Len);
                if owned {
                    self.release(o);
                }
                n
            }
            EK::Cast(x) => self.expr(x),
            EK::DataPtr(x) => {
                let v = self.expr(x);
                self.load(v, LIST_BUF, Sz::Q8)
            }
            EK::StructLit(name, fields) => {
                let p = self.alloc_words(fields.len() as i64, self.cx.tids[name.as_str()]);
                let mark = self.hold(p);
                for (_, idx, v) in fields {
                    let v = self.expr(v);
                    self.store(p, 8 * *idx as i32, v, Sz::Q8);
                }
                self.temps.truncate(mark);
                p
            }
            EK::ArrayLit(items) => {
                let bytes = is_bytes(&e.ty);
                let size = if bytes { items.len() + 1 } else { items.len() * 8 };
                let words = (LIST_INLINE as i64 + size as i64 + 7) / 8;
                let refs = matches!(&e.ty, Type::Slice(t) if counted(t).is_some());
                let p = self.alloc_words(words, if refs { TID_REF_LIST } else { 0 });
                // The length, the capacity (whatever the block has room for, as in `__mk` of
                // the prelude) and the address of the elements, which start inside the object.
                self.store(p, LIST_LEN, Val::I(items.len() as i64), Sz::Q8);
                let room = block_size(block_class(words * 8)) - 8 - LIST_INLINE as i64;
                self.store(p, LIST_CAP, Val::I(if bytes { room - 1 } else { room >> 3 }), Sz::Q8);
                let first = self.bin(BinOp::Add, p, Val::I(LIST_INLINE as i64));
                self.store(p, LIST_BUF, first, Sz::Q8);
                let mark = self.hold(p);
                for (i, v) in items.iter().enumerate() {
                    let v = self.expr(v);
                    if bytes {
                        self.store(p, LIST_INLINE + i as i32, v, Sz::B1);
                    } else {
                        self.store(p, LIST_INLINE + 8 * i as i32, v, Sz::Q8);
                    }
                }
                self.temps.truncate(mark);
                p
            }
            EK::Unary(op, x) => {
                let v = self.expr(x);
                if *op == "-" && x.ty == Type::Float {
                    self.un(UnOp::FNeg, v)
                } else if *op == "-" && self.ovf {
                    // The negation of the smallest int does not fit.
                    self.arith(BinOp::Sub, Val::I(0), v, e.pos)
                } else if *op == "-" {
                    self.un(UnOp::Neg, v)
                } else {
                    self.un(UnOp::Not, v)
                }
            }
            EK::Binary(op, l, r) => self.binary(op, l, r, e.pos),
            EK::Try(inner) => {
                let v = self.expr(inner);
                let err = self.last_err.take().expect("internal: `?` on a call that cannot fail");
                let ok = self.new_block();
                let bad = self.new_block();
                self.f.blocks[bad].cold = true;
                self.br(Cc::Eq, Val::V(err), Val::I(0), ok, bad);
                // Pass the error up.
                self.place(bad);
                if self.main {
                    self.at = pack(e.pos);
                    self.main_failed(Val::V(err));
                }
                self.leave(Some(Val::V(err)), true);
                self.place(ok);
                v
            }
            EK::Catch(inner, _, slot, body) => {
                let v = self.expr(inner);
                let err = self.last_err.take().expect("internal: `catch` on a call that cannot fail");
                let r = self.tmp();
                self.mov(r, v);
                let ok = self.new_block();
                let handler = self.new_block();
                self.br(Cc::Eq, Val::V(err), Val::I(0), ok, handler);
                self.place(handler);
                self.mov(*slot as V, Val::V(err));
                let mark = self.owned.len();
                self.owned.push(*slot);
                // The block may end with an expression whose value replaces the failed result.
                let value = match body.last() {
                    Some(Stmt { kind: SK::Expr(v), .. }) if e.ty != Type::Void && v.ty != Type::Void => Some(v),
                    _ => None,
                };
                let stmts = if value.is_some() { &body[..body.len() - 1] } else { &body[..] };
                for st in stmts {
                    self.stmt(st);
                }
                let x = match value {
                    Some(v) => self.expr(v),
                    None => Val::I(0),
                };
                let temps = self.temps.len();
                self.release_range(mark, temps);
                self.owned.truncate(mark);
                self.mov(r, x);
                self.place(ok);
                Val::V(r)
            }
            EK::Or(inner, d, fallible) => {
                let v = self.expr(inner);
                let r = self.tmp();
                self.mov(r, v);
                let ok = self.new_block();
                let other = self.new_block();
                if *fallible {
                    let err = self.last_err.take().expect("internal: `or` on a call that cannot fail");
                    self.br(Cc::Eq, Val::V(err), Val::I(0), ok, other);
                    self.place(other);
                    // The error message is dropped in favor of the default.
                    self.release(Val::V(err));
                } else {
                    self.br(Cc::Ne, Val::V(r), Val::I(0), ok, other);
                    self.place(other);
                }
                let dv = self.expr(d);
                self.mov(r, dv);
                self.place(ok);
                Val::V(r)
            }
            EK::Ident(_) | EK::Interp(_) | EK::Make(..) | EK::Range(..) | EK::MethodCall(..) | EK::Lambda(_) | EK::GenLit(..) | EK::GenCall(..) => {
                panic!("internal: unlowered expression at line {}", e.pos.line)
            }
        }
    }

    fn binary(&mut self, op: &str, l: &'a Expr, r: &'a Expr, pos: Pos) -> Val {
        if op == "&&" || op == "||" {
            let lv = self.expr(l);
            let res = self.tmp();
            self.mov(res, lv);
            let rest = self.new_block();
            let end = self.new_block();
            self.br(if op == "&&" { Cc::Eq } else { Cc::Ne }, Val::V(res), Val::I(0), end, rest);
            self.place(rest);
            let rv = self.expr(r);
            self.mov(res, rv);
            self.place(end);
            return Val::V(res);
        }
        if counted(&l.ty).is_some() || counted(&r.ty).is_some() {
            // The only comparison between references is an optional against `none`.
            let x = if matches!(l.kind, EK::None) { r } else { l };
            let (o, owned) = self.eval_ref(x);
            let res = self.bin(BinOp::Set(if op == "!=" { Cc::Ne } else { Cc::Eq }), o, Val::I(0));
            if owned {
                self.release(o);
            }
            return res;
        }
        let a = self.expr(l);
        let b = self.expr(r);
        if l.ty == Type::Float {
            // Floats travel as bit patterns in ordinary registers.
            let fop = match op {
                "+" => BinOp::FAdd,
                "-" => BinOp::FSub,
                "*" => BinOp::FMul,
                "/" => BinOp::FDiv,
                "<" => BinOp::FSet(FCc::Lt),
                "<=" => BinOp::FSet(FCc::Le),
                ">" => BinOp::FSet(FCc::Gt),
                ">=" => BinOp::FSet(FCc::Ge),
                "==" => BinOp::FSet(FCc::Eq),
                _ => BinOp::FSet(FCc::Ne),
            };
            return self.bin(fop, a, b);
        }
        match op {
            "+" => self.arith(BinOp::Add, a, b, pos),
            "-" => self.arith(BinOp::Sub, a, b, pos),
            "*" => self.arith(BinOp::Mul, a, b, pos),
            "&" => self.bin(BinOp::And, a, b),
            "|" => self.bin(BinOp::Or, a, b),
            "^" => self.bin(BinOp::Xor, a, b),
            "<<" | ">>" => {
                // The machine would take the count modulo 64.
                if self.ovf && !matches!(b, Val::I(0..=63)) {
                    self.trap_if(Cc::Uge, b, Val::I(64), "shift count out of range", pos);
                }
                self.bin(if op == "<<" { BinOp::Shl } else { BinOp::Sar }, a, b)
            }
            "/" | "%" => {
                let div = if op == "/" { BinOp::Div } else { BinOp::Rem };
                // A constant divisor needs no zero or overflow check.
                if matches!(r.kind, EK::Int(v) if v != 0 && v != -1) {
                    return self.bin(div, a, b);
                }
                self.trap_if(Cc::Eq, b, Val::I(0), "division by zero", pos);
                // The machine faults on the smallest int divided by -1. Negating says the same:
                // an overflow for that one value, checked like any other negation.
                let res = self.tmp();
                let normal = self.new_block();
                let minus = self.new_block();
                let end = self.new_block();
                self.f.blocks[minus].cold = true;
                self.br(Cc::Eq, b, Val::I(-1), minus, normal);
                self.place(minus);
                if op == "/" && self.ovf {
                    let n = self.arith(BinOp::Sub, Val::I(0), a, pos);
                    self.mov(res, n);
                } else if op == "/" {
                    self.emit(Inst::Un(UnOp::Neg, res, a));
                } else {
                    self.mov(res, Val::I(0));
                }
                self.jmp(end);
                self.place(normal);
                self.emit(Inst::Bin(div, res, a, b));
                self.place(end);
                Val::V(res)
            }
            _ => self.bin(BinOp::Set(int_cc(op)), a, b),
        }
    }
}

fn int_cc(op: &str) -> Cc {
    match op {
        "==" => Cc::Eq,
        "!=" => Cc::Ne,
        "<" => Cc::Lt,
        "<=" => Cc::Le,
        ">" => Cc::Gt,
        _ => Cc::Ge,
    }
}

/// How often `e` reads the place `m[k]` of a map, for two locals; `None` when it does anything
/// that is not arithmetic on locals, constants and that place.
fn reads_place(e: &Expr, m: usize, k: usize) -> Option<usize> {
    let place = |xs: &[Expr]| matches!((&xs[0].kind, &xs[1].kind), (EK::Local(a), EK::Local(b)) if *a == m && *b == k);
    match &e.kind {
        EK::Int(_) | EK::Float(_) | EK::Bool(_) | EK::Local(_) => Some(0),
        EK::Unary(_, x) => reads_place(x, m, k),
        EK::Binary(_, a, b) => Some(reads_place(a, m, k)? + reads_place(b, m, k)?),
        EK::Call(n, xs) if n == "__i2f" => reads_place(&xs[0], m, k),
        EK::Call(n, xs) if n == "__map_get" && place(xs) => Some(1),
        EK::MapOr(slot, d) => match &slot.kind {
            EK::Call(_, xs) if place(xs) && reads_place(d, m, k)? == 0 => Some(1),
            _ => None,
        },
        _ => None,
    }
}

/// Expressions whose value is not an owned reference: locals and static objects.
fn borrowed(e: &Expr) -> bool {
    match &e.kind {
        EK::Local(_) | EK::Str(_) | EK::Layouts(_) | EK::None => true,
        EK::EnumLit(_, a) => a.is_empty(),
        _ => false,
    }
}

/// The functions that every program needs, whatever it calls.
pub const ROOTS: [&str; 9] = ["__entry", "__trap", "__alloc_as", "__new32", "__new48", "__free", "__setgb", "__ovf_note", "__main_failed"];

/// Gives the name of every function that a body names: calls, and functions used as a value,
/// which may be called from anywhere.
pub fn called(body: &[Stmt], f: &mut dyn FnMut(&str)) {
    walk_stmts(body, &mut |n| {
        if let Node::E(Expr { kind: EK::Call(name, _) | EK::FuncRef(name) | EK::Closure(name, _, _), .. }) = n {
            f(name);
            // Lowering calls the second where the list takes the reference over.
            if name == "__putr" {
                f("__putm");
            }
        }
    });
}

/// Marks the functions the program can reach from its entry point.
pub fn reachable(prog: &Program, index: &HashMap<&str, usize>) -> Vec<bool> {
    let mut live = vec![false; prog.funcs.len()];
    let mut work: Vec<usize> = ROOTS.iter().filter_map(|n| index.get(n).copied()).collect();
    while let Some(i) = work.pop() {
        if std::mem::replace(&mut live[i], true) {
            continue;
        }
        called(&prog.funcs[i].body, &mut |name| work.extend(index.get(name).copied()));
    }
    live
}

/// The functions of the prelude that change the length or the buffer of the list they
/// receive as first argument. Nothing else writes those two words of an existing list.
fn mutator(name: &str) -> bool {
    matches!(
        name,
        "__put8" | "__putr" | "__putm" | "__put1" | "__del8" | "__delr" | "__del1" | "__append8" | "__appendr" | "__append1" | "__remove8" | "__remover" | "__remove1" | "__grow" | "__grow8" | "__grow1" | "__pushs" | "push"
    )
}

/// Expressions that yield a list nobody else holds yet.
fn private(e: &Expr) -> bool {
    match &e.kind {
        EK::ArrayLit(_) => true,
        EK::Call(n, _) => matches!(n.as_str(), "__mk" | "__map_keys" | "__subslice" | "__subslicer" | "__substr" | "__bstr"),
        _ => false,
    }
}

/// What a piece of code does that matters for the lists it did not create itself.
#[derive(Default)]
struct Effects {
    /// Calls a mutator on a list that may be known elsewhere.
    direct: bool,
    /// Takes an element out of a list that may be known elsewhere, or puts another in its
    /// place: the list gives up its reference to the element.
    drops: bool,
    /// Calls through a function value.
    unknown: bool,
    /// The numbered fields it writes.
    sets: Vec<usize>,
    /// Functions called by name.
    calls: Vec<usize>,
}

/// A piece of code whose effects matter to a reference that is only borrowed.
#[derive(Clone, Copy)]
enum From<'a> {
    Body(&'a [Stmt]),
    Arms(&'a [Arm], &'a Option<Vec<Stmt>>),
    /// The arguments of a call and the function called, if it is known.
    Call(Option<usize>, &'a [Expr]),
    Expr(&'a Expr),
}

impl<'a> From<'a> {
    fn walk(self, f: &mut dyn FnMut(Node<'a>)) {
        match self {
            From::Body(b) => walk_stmts(b, f),
            From::Arms(arms, els) => {
                for a in arms {
                    walk_stmts(&a.body, f);
                }
                if let Some(b) = els {
                    walk_stmts(b, f);
                }
            }
            From::Call(_, args) => {
                for a in args {
                    walk_expr(a, f);
                }
            }
            From::Expr(e) => walk_expr(e, f),
        }
    }
}

/// Adds the effects of a piece of code. `own` says which locals only ever hold lists that this
/// activation of the function created: a mutator applied to one of them cannot touch a list
/// that a loop of another function is walking.
fn effects(fx: &mut Effects, cx: &Cx, code: From, own: &dyn Fn(usize) -> bool) {
    if let From::Call(f, _) = code {
        match f {
            Some(i) => fx.calls.push(i),
            None => fx.unknown = true,
        }
    }
    code.walk(&mut |n| match n {
        Node::E(Expr { kind: EK::Call(name, args), .. }) => {
            if mutator(name) {
                if !matches!(args.first().map(|a| &a.kind), Some(EK::Local(s)) if own(*s)) {
                    fx.direct = true;
                    fx.drops |= matches!(name.as_str(), "__delr" | "__remover");
                }
            } else if matches!(name.as_str(), "__call2" | "__callf" | "__guard") {
                fx.unknown = true;
            } else if let Some(i) = cx.index.get(name.as_str()) {
                fx.calls.push(*i);
            }
        }
        Node::E(Expr { kind: EK::CallValue(..), .. }) => fx.unknown = true,
        Node::S(Stmt { kind: SK::Assign(target, _), .. }) if counted(&target.ty).is_some() => match &target.kind {
            EK::Index(list, _) => fx.drops |= !matches!(&list.kind, EK::Local(s) if own(*s)),
            EK::Field(..) => fx.sets.extend(borrow::field_key(target).and_then(|k| cx.fields.get(&k)).copied()),
            _ => {}
        },
        _ => {}
    });
}

/// The effects with those of the functions called.
fn reach<'c>(cx: &'c Cx, fx: &Effects) -> Reach<'c> {
    let mut sets = vec![fx.unknown; cx.fields.len()];
    for s in &fx.sets {
        sets[*s] = true;
    }
    for c in &fx.calls {
        for (k, w) in cx.sets[*c].iter().enumerate() {
            let mut w = *w;
            while w != 0 {
                sets[k * 64 + w.trailing_zeros() as usize] = true;
                w &= w - 1;
            }
        }
    }
    Reach { drops: fx.drops || fx.unknown || fx.calls.iter().any(|c| cx.drops[*c]), sets, ids: &cx.fields }
}

/// Fills `resizes`, `drops` and `sets`, what a call to each function may do to values that
/// existed before the call. A function that only appends to lists it created itself does not
/// change the length or the buffer of an existing one: `split`, `join` and most functions that
/// build a result are of that kind.
pub fn summarize(cx: &mut Cx) {
    let n = cx.prog.funcs.len();
    cx.fields = borrow::field_ids(cx.prog);
    let words = (cx.fields.len() + 63) / 64;
    let mut calls: Vec<Vec<usize>> = Vec::with_capacity(n);
    for f in &cx.prog.funcs {
        let mut fx = Effects::default();
        if mutator(&f.name) {
            fx.direct = true;
            fx.drops = matches!(f.name.as_str(), "__delr" | "__remover");
        } else {
            let own = own_slots(f);
            effects(&mut fx, cx, From::Body(&f.body), &|s| own[s]);
        }
        cx.resizes.push(fx.unknown || fx.direct);
        cx.drops.push(fx.unknown || fx.drops);
        let mut sets = vec![if fx.unknown { u64::MAX } else { 0 }; words];
        if let (true, Some(w)) = (cx.fields.len() % 64 != 0, sets.last_mut()) {
            *w &= (1 << (cx.fields.len() % 64)) - 1;
        }
        for s in fx.sets {
            sets[s / 64] |= 1 << (s % 64);
        }
        cx.sets.push(sets);
        calls.push(fx.calls);
    }
    loop {
        let mut changed = false;
        for i in 0..n {
            for &c in &calls[i] {
                if cx.resizes[c] && !cx.resizes[i] {
                    cx.resizes[i] = true;
                    changed = true;
                }
                if cx.drops[c] && !cx.drops[i] {
                    cx.drops[i] = true;
                    changed = true;
                }
                for k in 0..words {
                    let w = cx.sets[i][k] | cx.sets[c][k];
                    if w != cx.sets[i][k] {
                        cx.sets[i][k] = w;
                        changed = true;
                    }
                }
            }
        }
        if !changed {
            return;
        }
    }
}

/// Per slot: true when the local owns its lists, that is, when every value it receives is a
/// new list, or the list it already holds coming back from a mutator. Parameters never do.
fn own_slots(f: &Func) -> Vec<bool> {
    // 1: owns so far, 2: does not.
    let mut state = vec![0u8; f.nslots.max(f.params.len())];
    for s in state.iter_mut().take(f.params.len()) {
        *s = 2;
    }
    walk_stmts(&f.body, &mut |node| {
        let (slot, e) = match node {
            Node::S(Stmt { kind: SK::Let(_, _, e, slot), .. }) => (*slot, e),
            Node::S(Stmt { kind: SK::Assign(Expr { kind: EK::Local(slot), .. }, e), .. }) => (*slot, e),
            _ => return,
        };
        let fresh = match &e.kind {
            EK::ArrayLit(_) => true,
            EK::Call(name, _) if name == "__mk" => true,
            EK::Call(name, args) if mutator(name) => matches!(args.first().map(|a| &a.kind), Some(EK::Local(s)) if *s == slot),
            _ => false,
        };
        state[slot] = if fresh && state[slot] != 2 { 1 } else { 2 };
    });
    state.iter().map(|s| *s == 1).collect()
}

/// Functions of the prelude that read a list and keep no reference to it.
fn only_reads(name: &str) -> bool {
    matches!(name, "__bstr" | "join" | "__show" | "__eq" | "__list_has" | "__subslice" | "__subslicer" | "__substr")
}

/// Per slot: true when the local owns its lists and no other variable, field, element or
/// function ever receives them while the function runs. Such a list can only be reached
/// through its local, so it is never the list that a loop over something else walks.
/// The local may be indexed, measured, walked by a `for`, changed by `append`, `remove` or
/// `push` as statements, given to a function that only reads it, and used in any way inside
/// a `return`, after which this activation changes nothing any more.
pub fn alone_slots(f: &Func) -> Vec<bool> {
    let mut alone = own_slots(f);
    let mut allowed: std::collections::HashSet<*const Expr> = std::collections::HashSet::new();
    walk_stmts(&f.body, &mut |node| match node {
        Node::S(Stmt { kind: SK::Assign(target, _), .. }) => {
            allowed.insert(target as *const Expr);
        }
        Node::S(Stmt { kind: SK::ForEach(_, _, coll, _, _), .. }) => {
            allowed.insert(coll as *const Expr);
        }
        Node::S(Stmt { kind: SK::Return(Some(e)), .. }) => walk_expr(e, &mut |n| {
            if let Node::E(x) = n {
                allowed.insert(x as *const Expr);
            }
        }),
        Node::E(Expr { kind: EK::Index(x, _) | EK::Len(x), .. }) => {
            allowed.insert(&**x as *const Expr);
        }
        Node::E(Expr { kind: EK::Call(name, args), .. }) => {
            // The statement forms return nothing. `ys := append(xs, v)` hands the list on.
            if matches!(name.as_str(), "__put8" | "__putr" | "__put1" | "__del8" | "__delr" | "__del1" | "__pushs") {
                allowed.extend(args.first().map(|a| a as *const Expr));
            } else if only_reads(name) {
                allowed.extend(args.iter().map(|a| a as *const Expr));
            }
        }
        Node::E(e) => {
            if let EK::Local(s) = e.kind {
                if !allowed.contains(&(e as *const Expr)) {
                    alone[s] = false;
                }
            }
        }
        _ => {}
    });
    alone
}

impl<'a, 'c> Lower<'a, 'c> {
    /// True when running the body of a loop over `coll` may change the length or the buffer
    /// of the list it walks. A mutator in the body counts unless its list is one that only
    /// a local of this function can reach, and that local is not the one being walked.
    fn body_resizes(&self, coll: &Expr, body: &[Stmt]) -> bool {
        let walked = match coll.kind {
            EK::Local(s) => Some(s),
            _ => None,
        };
        let mut fx = Effects::default();
        effects(&mut fx, self.cx, From::Body(body), &|s| self.alone[s] && walked != Some(s));
        fx.direct || fx.unknown || fx.calls.iter().any(|c| self.cx.resizes[*c])
    }

    /// True when the variable of a loop can use the reference that the list has: the loop
    /// keeps the list, and nothing the body can reach takes an element out of a list or
    /// assigns to the variable.
    fn body_keeps(&self, var: usize, coll: &Expr, body: &[Stmt]) -> bool {
        let walked = match coll.kind {
            EK::Local(s) => Some(s),
            _ => None,
        };
        let mut fx = Effects::default();
        effects(&mut fx, self.cx, From::Body(body), &|s| self.alone[s] && walked != Some(s));
        borrowing() && !fx.drops && !fx.unknown && !fx.calls.iter().any(|c| self.cx.drops[*c]) && !assigns(body, var)
    }

    /// True when the value of `e` stays alive while `code` runs, without a reference of its
    /// own: it is read through fields and elements from a local, and nothing `code` can reach
    /// assigns to that local or changes one of the places on the way. `var` is the local that
    /// will receive the value; one that is assigned to needs its own reference.
    fn keeps(&self, e: &Expr, code: From, var: Option<usize>) -> bool {
        let mut root = e;
        while let EK::Field(o, _, _) | EK::Index(o, _) = &root.kind {
            root = o;
        }
        let EK::Local(r) = root.kind else { return false };
        if !borrowing() || counted(&e.ty).is_none() || borrow::has_catch(e) {
            return false;
        }
        let mut quiet = true;
        code.walk(&mut |n| {
            quiet &= match n {
                Node::S(Stmt { kind: SK::Assign(Expr { kind: EK::Local(s), .. }, _), .. }) => (*s != r || self.free(r)) && Some(*s) != var,
                // The block of a `catch` among the arguments could assign to it.
                Node::E(Expr { kind: EK::Catch(..), .. }) => !matches!(code, From::Call(..)),
                _ => true,
            }
        });
        if !quiet {
            return false;
        }
        let mut fx = Effects::default();
        effects(&mut fx, self.cx, code, &|s| self.alone[s] && s != r);
        effects(&mut fx, self.cx, From::Expr(e), &|_| false);
        let reach = reach(self.cx, &fx);
        let mut at = e;
        loop {
            at = match &at.kind {
                EK::Field(o, _, _) if reach.keeps_field(at) => o,
                EK::Index(o, _) if !reach.drops => o,
                EK::Local(_) => return true,
                _ => return false,
            };
        }
    }
}

/// `LYCHEE_OPT=borrow` makes every local take its own reference, to compare with.
fn borrowing() -> bool {
    static ON: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *ON.get_or_init(|| !std::env::var("LYCHEE_OPT").map_or(false, |v| v.split(',').any(|p| matches!(p.trim(), "borrow" | "0" | "none"))))
}

/// True when the body assigns to the local.
fn assigns(body: &[Stmt], slot: usize) -> bool {
    let mut found = false;
    walk_stmts(body, &mut |n| found |= matches!(n, Node::S(Stmt { kind: SK::Assign(Expr { kind: EK::Local(s), .. }, _), .. }) if *s == slot));
    found
}

pub enum Node<'a> {
    S(&'a Stmt),
    E(&'a Expr),
}

/// Calls `f` on every statement and every expression of a body, outer ones first.
pub fn walk_stmts<'a>(body: &'a [Stmt], f: &mut dyn FnMut(Node<'a>)) {
    for s in body {
        f(Node::S(s));
        match &s.kind {
            SK::Let(_, _, e, _) | SK::Fail(e) | SK::Assert(e) | SK::Expr(e) => walk_expr(e, f),
            SK::Assign(a, b) => {
                walk_expr(a, f);
                walk_expr(b, f);
            }
            SK::If(c, a, b) | SK::IfLet(_, _, c, a, b) => {
                walk_expr(c, f);
                walk_stmts(a, f);
                walk_stmts(b, f);
            }
            SK::While(c, b) | SK::ForEach(_, _, c, _, b) => {
                walk_expr(c, f);
                walk_stmts(b, f);
            }
            SK::ForRange(_, _, lo, hi, _, b) => {
                walk_expr(lo, f);
                walk_expr(hi, f);
                walk_stmts(b, f);
            }
            SK::Return(e) => {
                if let Some(e) = e {
                    walk_expr(e, f);
                }
            }
            SK::Match(e, arms, els, _) => {
                walk_expr(e, f);
                for a in arms {
                    walk_stmts(&a.body, f);
                }
                if let Some(b) = els {
                    walk_stmts(b, f);
                }
            }
            SK::Break | SK::Continue => {}
        }
    }
}

pub fn walk_expr<'a>(e: &'a Expr, f: &mut dyn FnMut(Node<'a>)) {
    f(Node::E(e));
    match &e.kind {
        EK::Call(_, xs) | EK::GenCall(_, _, xs) | EK::Interp(xs) | EK::ArrayLit(xs) | EK::EnumLit(_, xs) | EK::Closure(_, _, xs) => {
            for x in xs {
                walk_expr(x, f);
            }
        }
        EK::CallValue(x, args) | EK::MethodCall(x, _, args) => {
            walk_expr(x, f);
            for a in args {
                walk_expr(a, f);
            }
        }
        EK::Make(_, x) | EK::Field(x, _, _) | EK::Unary(_, x) | EK::Try(x) | EK::Len(x) | EK::Cast(x) | EK::DataPtr(x) => walk_expr(x, f),
        EK::Index(a, b) | EK::Binary(_, a, b) | EK::Or(a, b, _) | EK::MapOr(a, b) => {
            walk_expr(a, f);
            walk_expr(b, f);
        }
        EK::Range(a, b, c) => {
            walk_expr(a, f);
            walk_expr(b, f);
            if let Some(c) = c {
                walk_expr(c, f);
            }
        }
        EK::StructLit(_, fields) | EK::GenLit(_, fields) => {
            for field in fields {
                walk_expr(&field.2, f);
            }
        }
        EK::Lambda(_) => {}
        EK::Catch(x, _, _, body) => {
            walk_expr(x, f);
            walk_stmts(body, f);
        }
        EK::Int(_) | EK::Float(_) | EK::Str(_) | EK::Layouts(_) | EK::Bool(_) | EK::None | EK::Ident(_) | EK::Local(_) | EK::Global(_) | EK::FuncRef(_) => {}
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// `__tail` and `__piece` of the prelude read whole words of 8 bytes, and the checking mode
    /// of the interpreter lets them, because no block ends inside one.
    #[test]
    fn a_block_has_room_for_whole_words() {
        for n in (0..5000).chain([65_528, 65_529, 1 << 20, (1 << 30) + 7]) {
            let room = block_size(block_class(n)) - 8;
            assert!(room % 8 == 0 && room >= (n + 7) / 8 * 8, "{} bytes in a block with room for {}", n, room);
        }
        // The prelude has its own copy of the two functions.
        let prelude = include_str!("../std/prelude.lych");
        assert!(prelude.contains("if n <= 56 { return max((n + 23) >> 4, 2) }"));
        assert!(prelude.contains("if c <= 4 { return c << 4 }\n\treturn 64 << (c - 4)"));
    }
}
