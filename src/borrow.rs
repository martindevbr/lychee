//! Which references need no count of their own.
//!
//! A local that owns its value holds a reference: one count up when it receives the value, one
//! down at the end of its block. Two things make that unnecessary.
//!
//! **Borrowing.** A value read from a field, an element, another local or the payload of an
//! enum is alive as long as what it was read from, and what that was read from, up to a
//! parameter or a local that keeps its value: the root. When nothing the function can reach
//! writes one of the fields on the way or takes an element out of a list, a local that only
//! ever receives such values holds no reference at all (`Plan::free`). The root must live at
//! least as long as the local.
//!
//! **Moving.** The last use of a local that owns its value hands the reference on instead of
//! taking another one and dropping its own (`Plan::moves`).
//!
//! `LYCHEE_OPT=borrow` turns both off. tests/tools/fuzz_refs.py compares the two.

use crate::ast::*;
use crate::diag::Pos;
use crate::lower::{alone_slots, counted, walk_expr, walk_stmts, Node};
use std::collections::{HashMap, HashSet};

/// The fields of the program that some assignment writes, numbered. The others only have the
/// value of the literal that made the struct.
pub type FieldIds = HashMap<(String, usize), usize>;

pub fn field_ids(prog: &Program) -> FieldIds {
    let mut ids = FieldIds::new();
    for f in &prog.funcs {
        walk_stmts(&f.body, &mut |n| {
            if let Node::S(Stmt { kind: SK::Assign(t, _), .. }) = n {
                if let (Some(key), true) = (field_key(t), counted(&t.ty).is_some()) {
                    let next = ids.len();
                    ids.entry(key).or_insert(next);
                }
            }
        });
    }
    ids
}

pub fn field_key(e: &Expr) -> Option<(String, usize)> {
    match &e.kind {
        EK::Field(o, _, i) => match &o.ty {
            Type::Struct(n) => Some((n.clone(), *i)),
            _ => None,
        },
        _ => None,
    }
}

#[derive(Default)]
pub struct Plan {
    /// Per slot: the local never holds a reference.
    pub free: Vec<bool>,
    /// Uses of a local, by slot and place, that take its reference over.
    pub moves: HashSet<(usize, u32, u32)>,
}

/// Where a local gets a value from.
enum Def<'a> {
    /// An expression.
    From(&'a Expr),
    /// An element of the list in a slot.
    Element(usize),
    /// A part of the enum value in a slot.
    Payload(usize),
    /// The caller, which keeps the value during the call.
    Caller,
    /// A reference that the local has to drop.
    Own,
}

/// One use of a local as an expression.
#[derive(Clone, Copy)]
struct Use {
    stmt: usize,
    times: usize,
    /// Evaluated exactly once when the statement runs, in the block that declares the local.
    sure: bool,
    pos: Pos,
}

struct Scan<'a> {
    defs: Vec<Vec<Def<'a>>>,
    written: Vec<bool>,
    /// The part of the function in which the local exists, as a range of `time`.
    scope: Vec<(usize, usize)>,
    time: usize,
    /// The blocks around the current place, each with the number of its current statement.
    path: Vec<usize>,
    stmts: usize,
    /// Greater than 0 where evaluation may be skipped or repeated.
    maybe: usize,
    /// Depth in `path` of the block that declares a `:=` local.
    home: Vec<Option<usize>>,
    last: Vec<Option<Use>>,
    /// Uses inside the `return` or `fail` being scanned.
    leaving: Option<HashMap<usize, Use>>,
    seen: HashMap<(usize, u32, u32), usize>,
    moves: Vec<(usize, Pos)>,
}

impl<'a> Scan<'a> {
    fn block(&mut self, body: &'a [Stmt]) {
        let start = self.time;
        self.time += 1;
        self.path.push(0);
        let mut declared = Vec::new();
        for s in body {
            self.stmts += 1;
            *self.path.last_mut().unwrap() = self.stmts;
            if let SK::Let(_, _, _, slot) = &s.kind {
                declared.push(*slot);
                self.home[*slot] = Some(self.path.len() - 1);
            }
            self.stmt(s);
        }
        self.path.pop();
        self.time += 1;
        for d in declared {
            self.scope[d] = (start, self.time);
        }
    }

    /// A block with locals of its own that come from outside it, such as a loop variable.
    fn block_with(&mut self, body: &'a [Stmt], slots: &[usize]) {
        let start = self.time;
        self.block(body);
        for s in slots {
            self.scope[*s] = (start, self.time);
        }
    }

    fn maybe(&mut self, e: &'a Expr) {
        self.maybe += 1;
        self.expr(e);
        self.maybe -= 1;
    }

    fn stmt(&mut self, s: &'a Stmt) {
        match &s.kind {
            SK::Let(_, _, e, slot) => {
                self.defs[*slot].push(Def::From(e));
                self.expr(e);
            }
            SK::Assign(t, e) => {
                if let EK::Local(slot) = &t.kind {
                    self.written[*slot] = true;
                    self.defs[*slot].push(Def::From(e));
                }
                self.expr(t);
                self.expr(e);
            }
            SK::If(c, a, b) => {
                self.expr(c);
                self.block(a);
                self.block(b);
            }
            SK::IfLet(_, slot, e, a, b) => {
                self.defs[*slot].push(Def::From(e));
                self.expr(e);
                self.block_with(a, &[*slot]);
                self.block(b);
            }
            SK::While(c, b) => {
                self.maybe(c);
                self.block(b);
            }
            SK::ForRange(_, _, lo, hi, _, b) => {
                self.expr(lo);
                self.expr(hi);
                self.block(b);
            }
            SK::ForEach(_, _, e, slots, b) => {
                self.defs[slots[2]].push(Def::From(e));
                self.defs[slots[1]].push(Def::Element(slots[2]));
                self.expr(e);
                self.block_with(b, &[slots[1], slots[2]]);
            }
            SK::Return(Some(e)) | SK::Fail(e) => {
                // Control leaves here, so a use is the last one even inside a branch or a loop.
                let maybe = std::mem::replace(&mut self.maybe, 0);
                // The block of a `catch` inside can hold another way out.
                let outer = std::mem::replace(&mut self.leaving, Some(HashMap::new()));
                self.expr(e);
                self.maybe = maybe;
                for (slot, u) in std::mem::replace(&mut self.leaving, outer).unwrap() {
                    if u.times == 1 && u.sure {
                        self.moves.push((slot, u.pos));
                    }
                }
            }
            SK::Assert(e) | SK::Expr(e) => self.expr(e),
            SK::Match(e, arms, els, tmp) => {
                self.defs[*tmp].push(Def::From(e));
                self.expr(e);
                let start = self.time;
                for a in arms {
                    let binds: Vec<usize> = a.binds.iter().filter(|b| b.0 != "_").map(|b| b.1).collect();
                    for b in &binds {
                        self.defs[*b].push(Def::Payload(*tmp));
                    }
                    self.block_with(&a.body, &binds);
                }
                if let Some(b) = els {
                    self.block(b);
                }
                self.time += 1;
                self.scope[*tmp] = (start, self.time);
            }
            SK::Return(None) | SK::Break | SK::Continue => {}
        }
    }

    fn used(&mut self, slot: usize, pos: Pos) {
        *self.seen.entry((slot, pos.line, pos.col)).or_insert(0) += 1;
        if let Some(l) = &mut self.leaving {
            let sure = self.maybe == 0;
            let u = l.entry(slot).or_insert(Use { stmt: 0, times: 0, sure, pos });
            u.times += 1;
        }
        let Some(home) = self.home[slot] else { return };
        let stmt = self.path[home];
        let sure = self.maybe == 0 && home + 1 == self.path.len();
        match &mut self.last[slot] {
            Some(u) if u.stmt == stmt => u.times += 1,
            u => *u = Some(Use { stmt, times: 1, sure, pos }),
        }
    }

    fn expr(&mut self, e: &'a Expr) {
        match &e.kind {
            EK::Local(s) => self.used(*s, e.pos),
            EK::Binary(op, a, b) if matches!(*op, "&&" | "||") => {
                self.expr(a);
                self.maybe(b);
            }
            EK::Or(a, b, _) | EK::MapOr(a, b) => {
                self.expr(a);
                self.maybe(b);
            }
            EK::Catch(x, _, slot, body) => {
                self.expr(x);
                self.defs[*slot].push(Def::Own);
                self.maybe += 1;
                self.block_with(body, &[*slot]);
                self.maybe -= 1;
            }
            EK::Call(_, xs) | EK::ArrayLit(xs) | EK::EnumLit(_, xs) | EK::Closure(_, _, xs) => {
                for x in xs {
                    self.expr(x);
                }
            }
            EK::CallValue(x, args) => {
                self.expr(x);
                for a in args {
                    self.expr(a);
                }
            }
            EK::Field(x, _, _) | EK::Unary(_, x) | EK::Try(x) | EK::Len(x) | EK::Cast(x) | EK::DataPtr(x) => self.expr(x),
            EK::Index(a, b) | EK::Binary(_, a, b) => {
                self.expr(a);
                self.expr(b);
            }
            EK::StructLit(_, fields) => {
                for f in fields {
                    self.expr(&f.2);
                }
            }
            _ => {}
        }
    }
}

/// What the function can do to the values its locals are read from.
pub struct Reach<'a> {
    pub drops: bool,
    /// Per numbered field: written.
    pub sets: Vec<bool>,
    pub ids: &'a FieldIds,
}

impl Reach<'_> {
    pub fn keeps_field(&self, e: &Expr) -> bool {
        match field_key(e) {
            Some(k) => self.ids.get(&k).map_or(true, |i| !self.sets[*i]),
            None => false,
        }
    }
}

struct Solve<'a, 'b> {
    scan: &'b Scan<'a>,
    reach: &'b Reach<'b>,
    params: usize,
    free: Vec<bool>,
    /// Per free slot: the locals that keep its values alive.
    roots: Vec<Vec<usize>>,
}

impl<'a, 'b> Solve<'a, 'b> {
    /// Adds the roots of the value of a slot to `out`; false when nothing keeps it.
    fn slot(&self, s: usize, out: &mut Vec<usize>) -> bool {
        if self.free[s] {
            out.extend(self.roots[s].iter().copied());
            return true;
        }
        if self.scan.written[s] {
            return false;
        }
        if s >= self.params {
            out.push(s);
        }
        true
    }

    fn expr(&self, e: &Expr, out: &mut Vec<usize>) -> bool {
        match &e.kind {
            EK::None | EK::Str(_) | EK::FuncRef(_) => true,
            EK::EnumLit(_, a) => a.is_empty(),
            EK::Local(s) => self.slot(*s, out),
            EK::Field(o, _, _) => self.reach.keeps_field(e) && self.expr(o, out),
            EK::Index(o, _) => !self.reach.drops && self.expr(o, out),
            _ => false,
        }
    }

    fn def(&self, d: &Def, out: &mut Vec<usize>) -> bool {
        match d {
            Def::From(e) => self.expr(e, out),
            Def::Element(s) => !self.reach.drops && self.slot(*s, out),
            Def::Payload(s) => self.slot(*s, out),
            Def::Caller => true,
            Def::Own => false,
        }
    }

    fn run(&mut self) {
        loop {
            // The roots of the slots taken as free, then the slots whose values have none, or
            // one that ends before they do.
            loop {
                let mut changed = false;
                for s in 0..self.free.len() {
                    if !self.free[s] {
                        continue;
                    }
                    let mut out = self.roots[s].clone();
                    for d in &self.scan.defs[s] {
                        self.def(d, &mut out);
                    }
                    out.sort_unstable();
                    out.dedup();
                    if out != self.roots[s] {
                        self.roots[s] = out;
                        changed = true;
                    }
                }
                if !changed {
                    break;
                }
            }
            let mut out = Vec::new();
            let bad: Vec<usize> = (0..self.free.len())
                .filter(|&s| {
                    let (lo, hi) = self.scan.scope[s];
                    self.free[s] && !(self.scan.defs[s].iter().all(|d| self.def(d, &mut out)) && self.roots[s].iter().all(|r| self.scan.scope[*r].0 <= lo && hi <= self.scan.scope[*r].1))
                })
                .collect();
            if bad.is_empty() {
                return;
            }
            for s in bad {
                self.free[s] = false;
            }
            for r in &mut self.roots {
                r.clear();
            }
        }
    }
}

/// Lists that only a local can reach and whose elements no other local receives by reading:
/// what leaves them matters to nobody.
pub fn hidden_lists(f: &Func) -> Vec<bool> {
    let mut hidden = alone_slots(f);
    walk_stmts(&f.body, &mut |n| match n {
        Node::S(Stmt { kind: SK::ForEach(_, _, Expr { kind: EK::Local(s), .. }, _, _), .. }) => hidden[*s] = false,
        Node::E(Expr { kind: EK::Index(o, _), ty, .. }) if counted(ty).is_some() => {
            if let EK::Local(s) = o.kind {
                hidden[s] = false;
            }
        }
        _ => {}
    });
    hidden
}

pub fn plan(f: &Func, reach: &Reach) -> Plan {
    let n = f.nslots.max(f.params.len());
    let mut scan = Scan {
        defs: (0..n).map(|_| Vec::new()).collect(),
        written: vec![false; n],
        scope: vec![(0, usize::MAX); n],
        time: 1,
        path: Vec::new(),
        stmts: 0,
        maybe: 0,
        home: vec![None; n],
        last: vec![None; n],
        leaving: None,
        seen: HashMap::new(),
        moves: Vec::new(),
    };
    for d in scan.defs.iter_mut().take(f.params.len()) {
        d.push(Def::Caller);
    }
    scan.block(&f.body);
    let is_ref = |s: usize| f.slot_types.get(s).map_or(false, |t| counted(t).is_some());
    // An unassigned parameter is borrowed already.
    let free = (0..n).map(|s| is_ref(s) && !scan.defs[s].is_empty() && (s >= f.params.len() || scan.written[s])).collect();
    let mut solve = Solve { scan: &scan, reach, params: f.params.len(), free, roots: vec![Vec::new(); n] };
    solve.run();
    let mut root = vec![false; n];
    for r in solve.roots.iter().flatten() {
        root[*r] = true;
    }
    let free = solve.free;
    let mut moves = HashSet::new();
    let ends = scan.last.iter().enumerate().filter_map(|(s, u)| u.filter(|u| u.times == 1 && u.sure).map(|u| (s, u.pos)));
    for (s, pos) in scan.moves.iter().copied().chain(ends) {
        let key = (s, pos.line, pos.col);
        // The place names the use only when no other use shares it.
        if is_ref(s) && !free[s] && !root[s] && scan.seen[&key] == 1 {
            moves.insert(key);
        }
    }
    Plan { free, moves }
}

/// True when evaluating `e` can assign to a local: only the block of a `catch` can.
pub fn has_catch(e: &Expr) -> bool {
    let mut found = false;
    walk_expr(e, &mut |n| found |= matches!(n, Node::E(Expr { kind: EK::Catch(..), .. })));
    found
}
