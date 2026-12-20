//! Optimization passes over the IR. Each one is a function from a `Func` to a
//! changed `Func` and can be switched off on its own (see `Opts::from_env`).

use crate::ir::{BinOp, Block, Callee, Cc, Func, Inst, Mem, UnOp, Val, V};

#[derive(Clone, Copy, Debug)]
pub struct Opts {
    /// Constant folding and propagation.
    pub consts: bool,
    /// Copy propagation.
    pub copies: bool,
    /// Dead code elimination.
    pub dce: bool,
    /// Removal of redundant retain/release pairs.
    pub rc: bool,
    /// Inlining of small functions.
    pub inline: bool,
    /// Multiplication and division by constants.
    pub strength: bool,
    /// Folding of address arithmetic into memory operands.
    pub addr: bool,
    /// Small local rewrites: results written straight to their destination, compare and branch.
    pub peep: bool,
    /// Return ahead of the prologue on a leading test (done by the emitter).
    pub early: bool,
}

impl Opts {
    pub fn all() -> Opts {
        Opts { consts: true, copies: true, dce: true, rc: true, inline: true, strength: true, addr: true, peep: true, early: true }
    }

    /// `LYCHEE_OPT=0` turns every pass off. Otherwise it is a comma separated list of
    /// passes to turn off: consts, copies, dce, rc, inline, strength, addr, peep, early.
    pub fn from_env() -> Opts {
        let mut o = Opts::all();
        let Ok(v) = std::env::var("LYCHEE_OPT") else { return o };
        for name in v.split(',') {
            match name.trim() {
                "0" | "none" => o = Opts { consts: false, copies: false, dce: false, rc: false, inline: false, strength: false, addr: false, peep: false, early: false },
                "consts" => o.consts = false,
                "copies" => o.copies = false,
                "dce" => o.dce = false,
                "rc" => o.rc = false,
                "inline" => o.inline = false,
                "strength" => o.strength = false,
                "addr" => o.addr = false,
                "peep" => o.peep = false,
                "early" => o.early = false,
                _ => {}
            }
        }
        o
    }
}

/// Largest weighted size of a function that is copied into its callers.
const INLINE_LIMIT: usize = 16;
/// The same for a function that calls itself and is expanded once into itself.
const RECURSIVE_LIMIT: usize = 24;

/// Optimizes every function, callees before callers, so that a call can be replaced by the
/// finished body of a small callee.
pub fn run(funcs: &mut [Option<Func>], o: &Opts) {
    let n = funcs.len();
    let mut inlinable = vec![false; n];
    for i in postorder(funcs) {
        let mut f = funcs[i].take().unwrap();
        optimize(&mut f, o, funcs, &inlinable);
        let (cost, recursive) = inline_cost(&f, i);
        if o.inline && recursive && cost <= RECURSIVE_LIMIT {
            // A small function that calls itself receives one copy of its own body at each of
            // those calls: one level of the recursion then runs without a call.
            funcs[i] = Some(f.clone());
            inlinable[i] = true;
            inline(&mut f, funcs, &inlinable);
            inlinable[i] = false;
            simplify(&mut f, o);
        }
        inlinable[i] = o.inline && !recursive && cost <= INLINE_LIMIT;
        funcs[i] = Some(f);
    }
}

pub fn optimize(f: &mut Func, o: &Opts, funcs: &[Option<Func>], inlinable: &[bool]) {
    cleanup(f);
    if o.inline {
        inline(f, funcs, inlinable);
    }
    simplify(f, o);
}

/// Every pass except inlining, in order.
fn simplify(f: &mut Func, o: &Opts) {
    cleanup(f);
    for _ in 0..4 {
        let mut changed = propagate(f, o.consts, o.copies);
        if o.dce {
            changed |= dce(f);
        }
        if !changed {
            break;
        }
        cleanup(f);
    }
    if o.strength {
        strength(f);
    }
    if o.addr {
        addr(f);
    }
    if o.rc {
        rc(f);
    }
    if o.peep {
        forward(f);
        fuse(f);
    }
    if o.dce {
        dce(f);
    }
    cleanup(f);
}

/// Functions in an order where every callee comes before its callers, except inside cycles.
fn postorder(funcs: &[Option<Func>]) -> Vec<usize> {
    let n = funcs.len();
    let callees = |i: usize| -> Vec<usize> {
        let mut out = Vec::new();
        if let Some(f) = &funcs[i] {
            for b in &f.blocks {
                for inst in &b.insts {
                    if let Inst::Call { f: Callee::Func(c), .. } = inst {
                        if funcs[*c].is_some() {
                            out.push(*c);
                        }
                    }
                }
            }
        }
        out
    };
    let mut state = vec![0u8; n];
    let mut order = Vec::new();
    for root in 0..n {
        if funcs[root].is_none() || state[root] != 0 {
            continue;
        }
        let mut stack = vec![(root, callees(root), 0usize)];
        state[root] = 1;
        while let Some((i, cs, k)) = stack.last_mut() {
            if *k < cs.len() {
                let c = cs[*k];
                *k += 1;
                if state[c] == 0 {
                    state[c] = 1;
                    let next = callees(c);
                    stack.push((c, next, 0));
                }
            } else {
                order.push(*i);
                stack.pop();
            }
        }
    }
    order
}

/// Size of a function as seen by a caller that would receive a copy. Calls and the cold
/// paths of releases and traps weigh more, since they are what a call site saves.
/// The flag tells whether the function calls itself.
fn inline_cost(f: &Func, me: usize) -> (usize, bool) {
    let mut cost = 0;
    let mut recursive = false;
    for b in &f.blocks {
        for i in &b.insts {
            recursive |= matches!(i, Inst::Call { f: Callee::Func(c), .. } if *c == me);
            cost += match i {
                Inst::Jmp(_) => 0,
                Inst::Call { .. } => 5,
                Inst::Release(..) | Inst::Syscall(..) => 4,
                Inst::TrapIf(..) | Inst::Copy(..) | Inst::Fill(..) => 3,
                _ => 1,
            };
        }
    }
    (cost, recursive)
}

// ---- control flow cleanup ----

/// Skips over empty blocks, drops unreachable ones, joins a block to its only predecessor,
/// and moves cold blocks to the end.
pub fn cleanup(f: &mut Func) {
    loop {
        let n = f.blocks.len();
        let mut changed = false;
        let mut fwd: Vec<usize> = (0..n).collect();
        for (b, blk) in f.blocks.iter().enumerate() {
            if let [Inst::Jmp(t)] = blk.insts[..] {
                if t != b {
                    fwd[b] = t;
                }
            }
        }
        let resolve = |mut b: usize| {
            let mut k = 0;
            while fwd[b] != b && k < n {
                b = fwd[b];
                k += 1;
            }
            b
        };
        for blk in &mut f.blocks {
            let last = blk.insts.last_mut().unwrap();
            last.succs_mut(&mut |t| {
                let r = resolve(*t);
                if r != *t {
                    *t = r;
                    changed = true;
                }
            });
            let simpler = match last {
                Inst::Br(cc, Val::I(a), Val::I(b), t, e) => Some(Inst::Jmp(if cc.eval(*a, *b) { *t } else { *e })),
                Inst::Br(_, _, _, t, e) if t == e => Some(Inst::Jmp(*t)),
                _ => None,
            };
            if let Some(s) = simpler {
                *last = s;
                changed = true;
            }
        }
        // Reachable blocks and the number of jumps into each.
        let mut preds = vec![0u32; n];
        let mut seen = vec![false; n];
        let mut work = vec![0usize];
        seen[0] = true;
        while let Some(b) = work.pop() {
            f.blocks[b].insts.last().unwrap().succs(&mut |t| {
                preds[t] += 1;
                if !seen[t] {
                    seen[t] = true;
                    work.push(t);
                }
            });
        }
        // Join a block that ends in a jump with a target nobody else reaches.
        for b in 0..n {
            if !seen[b] {
                continue;
            }
            loop {
                let Some(Inst::Jmp(t)) = f.blocks[b].insts.last() else { break };
                let t = *t;
                if t == b || t == 0 || preds[t] != 1 {
                    break;
                }
                let tail = std::mem::take(&mut f.blocks[t].insts);
                f.blocks[b].insts.pop();
                f.blocks[b].insts.extend(tail);
                seen[t] = false;
                changed = true;
            }
        }
        if seen.iter().any(|s| !s) || f.blocks.iter().zip(&seen).any(|(b, s)| *s && b.cold) {
            let mut order: Vec<usize> = (0..n).filter(|b| seen[*b] && !f.blocks[*b].cold).collect();
            order.extend((0..n).filter(|b| seen[*b] && f.blocks[*b].cold));
            if order.len() != n || order.iter().enumerate().any(|(k, b)| k != *b) {
                let mut map = vec![usize::MAX; n];
                for (new, old) in order.iter().enumerate() {
                    map[*old] = new;
                }
                let mut blocks: Vec<Block> = order.iter().map(|b| std::mem::take(&mut f.blocks[*b])).collect();
                for blk in &mut blocks {
                    blk.insts.last_mut().unwrap().succs_mut(&mut |t| *t = map[*t]);
                }
                f.blocks = blocks;
            }
        }
        if !changed {
            break;
        }
    }
}

// ---- constant and copy propagation, constant folding ----

fn eval_bin(op: BinOp, x: i64, y: i64) -> Option<i64> {
    Some(match op {
        BinOp::Add => x.wrapping_add(y),
        BinOp::Sub => x.wrapping_sub(y),
        BinOp::Mul => x.wrapping_mul(y),
        BinOp::And => x & y,
        BinOp::Or => x | y,
        BinOp::Xor => x ^ y,
        BinOp::Shl => x.wrapping_shl((y & 63) as u32),
        BinOp::Sar => x.wrapping_shr((y & 63) as u32),
        BinOp::Shr => ((x as u64) >> (y & 63)) as i64,
        BinOp::Rol32 => (x as u32).rotate_left((y & 31) as u32) as i64,
        BinOp::Div if y != 0 => x.wrapping_div(y),
        BinOp::Rem if y != 0 => x.wrapping_rem(y),
        BinOp::MulH => ((x as i128 * y as i128) >> 64) as i64,
        BinOp::Set(cc) => cc.eval(x, y) as i64,
        _ => return None,
    })
}

#[derive(PartialEq)]
enum Fold {
    Same,
    Changed,
    /// The instruction does nothing and can be deleted.
    Remove,
}

/// Simplifies one instruction whose operands are final.
fn fold(i: &mut Inst) -> Fold {
    let mut res = Fold::Same;
    match i {
        Inst::Bin(op, d, a, b) => {
            if let (Val::I(_), Val::V(_)) = (*a, *b) {
                // Constants go to the right, where the machine takes immediates.
                match op {
                    BinOp::Add | BinOp::Mul | BinOp::And | BinOp::Or | BinOp::Xor => {
                        std::mem::swap(a, b);
                        res = Fold::Changed;
                    }
                    BinOp::Set(cc) => {
                        *cc = cc.swap();
                        std::mem::swap(a, b);
                        res = Fold::Changed;
                    }
                    _ => {}
                }
            }
            if let (Val::I(x), Val::I(y)) = (*a, *b) {
                if let Some(r) = eval_bin(*op, x, y) {
                    *i = Inst::Mov(*d, Val::I(r));
                    res = Fold::Changed;
                }
            } else if let Val::I(c) = *b {
                match (*op, c) {
                    (BinOp::Add | BinOp::Sub | BinOp::Or | BinOp::Xor | BinOp::Shl | BinOp::Sar | BinOp::Shr, 0) | (BinOp::Mul | BinOp::Div, 1) | (BinOp::And, -1) => {
                        *i = Inst::Mov(*d, *a);
                        res = Fold::Changed;
                    }
                    (BinOp::Mul | BinOp::And, 0) | (BinOp::Rem, 1) => {
                        *i = Inst::Mov(*d, Val::I(0));
                        res = Fold::Changed;
                    }
                    (BinOp::Sub, c) if c != i64::MIN => {
                        *op = BinOp::Add;
                        *b = Val::I(-c);
                        res = Fold::Changed;
                    }
                    _ => {}
                }
            }
        }
        Inst::Un(op, d, Val::I(x)) => {
            let v = match op {
                UnOp::Neg => Some(x.wrapping_neg()),
                UnOp::Not => Some(*x ^ 1),
                UnOp::Sext32 => Some(*x as i32 as i64),
                _ => None,
            };
            if let Some(v) = v {
                *i = Inst::Mov(*d, Val::I(v));
                res = Fold::Changed;
            }
        }
        Inst::Br(cc, a, b, t, e) => {
            if let (Val::I(_), Val::V(_)) = (*a, *b) {
                *cc = cc.swap();
                std::mem::swap(a, b);
                res = Fold::Changed;
            }
            if let (Val::I(x), Val::I(y)) = (*a, *b) {
                *i = Inst::Jmp(if cc.eval(x, y) { *t } else { *e });
                res = Fold::Changed;
            }
        }
        Inst::TrapIf(cc, a, b, _, _) => {
            if let (Val::I(_), Val::V(_)) = (*a, *b) {
                *cc = cc.swap();
                std::mem::swap(a, b);
                res = Fold::Changed;
            }
            if matches!((*a, *b), (Val::I(x), Val::I(y)) if !cc.eval(x, y)) {
                res = Fold::Remove;
            }
        }
        Inst::Retain(Val::I(0), true) | Inst::Release(Val::I(0), true) => res = Fold::Remove,
        Inst::Mov(d, Val::V(s)) if d == s => res = Fold::Remove,
        Inst::Load(_, m, _) | Inst::Store(m, _, _) => {
            if let (Val::I(c), true) = (m.idx, m.idx != Val::I(0) || m.scale != 1) {
                if let Some(disp) = c.checked_mul(m.scale as i64).and_then(|x| x.checked_add(m.disp as i64)).and_then(|x| i32::try_from(x).ok()) {
                    *m = Mem::at(m.base, disp);
                    res = Fold::Changed;
                }
            }
        }
        _ => {}
    }
    res
}

fn def_counts(f: &Func) -> Vec<u32> {
    let mut n = vec![0u32; f.nv as usize];
    for p in &f.params {
        n[*p as usize] += 1;
    }
    for b in &f.blocks {
        for i in &b.insts {
            let (d, e) = i.defs();
            for d in [d, e].into_iter().flatten() {
                n[d as usize] += 1;
            }
        }
    }
    n
}

fn use_counts(f: &Func) -> Vec<u32> {
    let mut n = vec![0u32; f.nv as usize];
    for b in &f.blocks {
        for i in &b.insts {
            i.uses(&mut |v| n[v as usize] += 1);
        }
    }
    n
}

/// Replaces registers by the constant or the register they are a copy of, then folds what
/// became constant. A register written exactly once is known everywhere it is read, because
/// the lowering never reads a register before the write that defines it. A register written
/// several times is followed only inside one block, until it or its source is written again.
pub fn propagate(f: &mut Func, consts: bool, copies: bool) -> bool {
    if !consts && !copies {
        return false;
    }
    let ndef = def_counts(f);
    let mut fact: Vec<Option<Val>> = vec![None; f.nv as usize];
    for b in &f.blocks {
        for i in &b.insts {
            if let Inst::Mov(d, s) = i {
                if ndef[*d as usize] != 1 {
                    continue;
                }
                match s {
                    Val::I(_) if consts => fact[*d as usize] = Some(*s),
                    Val::V(u) if copies && ndef[*u as usize] == 1 && u != d => fact[*d as usize] = Some(*s),
                    _ => {}
                }
            }
        }
    }
    let mut changed = false;
    let mut local: Vec<(V, Val)> = Vec::new();
    for b in &mut f.blocks {
        local.clear();
        let mut k = 0;
        while k < b.insts.len() {
            let inst = &mut b.insts[k];
            inst.vals_mut(&mut |v| {
                let mut steps = 0;
                while let Val::V(x) = *v {
                    let next = fact[x as usize].or_else(|| local.iter().find(|l| l.0 == x).map(|l| l.1));
                    match next {
                        Some(n) if steps < 64 => {
                            *v = n;
                            changed = true;
                            steps += 1;
                        }
                        _ => break,
                    }
                }
            });
            if consts {
                match fold(inst) {
                    Fold::Same => {}
                    Fold::Changed => changed = true,
                    Fold::Remove => {
                        b.insts.remove(k);
                        changed = true;
                        continue;
                    }
                }
            }
            let inst = &b.insts[k];
            let (d, e) = inst.defs();
            for d in [d, e].into_iter().flatten() {
                local.retain(|l| l.0 != d && l.1 != Val::V(d));
            }
            if let Inst::Mov(d, s) = inst {
                let keep = match s {
                    Val::I(_) => consts,
                    Val::V(u) => copies && u != d,
                };
                if keep && fact[*d as usize].is_none() {
                    local.push((*d, *s));
                }
            }
            k += 1;
        }
    }
    changed
}

// ---- dead code elimination ----

/// Removes instructions without effects whose result is never read.
pub fn dce(f: &mut Func) -> bool {
    let mut uses = use_counts(f);
    let mut changed = false;
    let mut dead: Vec<bool> = Vec::new();
    loop {
        let mut again = false;
        for b in f.blocks.iter_mut().rev() {
            dead.clear();
            dead.resize(b.insts.len(), false);
            let mut any = false;
            for k in (0..b.insts.len()).rev() {
                let inst = &mut b.insts[k];
                if inst.pure() {
                    if let (Some(d), _) = inst.defs() {
                        if uses[d as usize] == 0 {
                            inst.uses(&mut |v| uses[v as usize] -= 1);
                            dead[k] = true;
                            any = true;
                        }
                    }
                } else if let Inst::Call { dst, .. } = inst {
                    if dst.map_or(false, |d| uses[d as usize] == 0) {
                        *dst = None;
                    }
                }
            }
            if any {
                let mut k = 0;
                b.insts.retain(|_| {
                    k += 1;
                    !dead[k - 1]
                });
                again = true;
            }
        }
        if !again {
            break;
        }
        changed = true;
    }
    changed
}

// ---- reference counts ----

/// Removes count operations that cannot matter:
/// - on a static object, which is never freed;
/// - a retain followed in the same block by a release of the same register, when no
///   instruction in between can run other code, write memory or release anything.
pub fn rc(f: &mut Func) -> bool {
    let ndef = def_counts(f);
    let mut is_static = vec![false; f.nv as usize];
    for b in &f.blocks {
        for i in &b.insts {
            if let Inst::Static(d, _) = i {
                is_static[*d as usize] = ndef[*d as usize] == 1;
            }
        }
    }
    let mut changed = false;
    let mut dead: Vec<bool> = Vec::new();
    let mut open: Vec<(usize, V)> = Vec::new();
    for b in &mut f.blocks {
        if !b.insts.iter().any(|i| matches!(i, Inst::Retain(..) | Inst::Release(..))) {
            continue;
        }
        dead.clear();
        dead.resize(b.insts.len(), false);
        open.clear();
        for (k, inst) in b.insts.iter().enumerate() {
            match inst {
                Inst::Retain(Val::V(v), _) => {
                    if is_static[*v as usize] {
                        dead[k] = true;
                    } else {
                        open.push((k, *v));
                    }
                }
                Inst::Release(Val::V(v), _) => {
                    if is_static[*v as usize] {
                        dead[k] = true;
                    } else if let Some(p) = open.iter().rposition(|o| o.1 == *v) {
                        dead[open[p].0] = true;
                        dead[k] = true;
                        open.remove(p);
                    } else {
                        open.clear();
                    }
                }
                Inst::Release(..) | Inst::Call { .. } | Inst::Store(..) | Inst::StoreG(..) | Inst::Copy(..) | Inst::Fill(..) | Inst::Syscall(..) => open.clear(),
                _ => {}
            }
            let (d, e) = inst.defs();
            for d in [d, e].into_iter().flatten() {
                open.retain(|o| o.1 != d);
            }
        }
        if dead.iter().any(|d| *d) {
            let mut k = 0;
            b.insts.retain(|_| {
                k += 1;
                !dead[k - 1]
            });
            changed = true;
        }
    }
    changed
}

// ---- strength reduction ----

/// Multiplier and shift that replace a signed division by `d` (at least 2): the quotient
/// is the high half of `n * m`, plus `n` when `m` is negative, shifted right by `s`, plus 1
/// when that is negative. From Hacker's Delight, chapter 10.
pub fn magic(d: i64) -> (i64, u32) {
    let two63: u64 = 1 << 63;
    let ad = d.unsigned_abs();
    let t = two63 + ((d as u64) >> 63);
    let anc = t - 1 - t % ad;
    let mut p = 63;
    let mut q1 = two63 / anc;
    let mut r1 = two63 - q1 * anc;
    let mut q2 = two63 / ad;
    let mut r2 = two63 - q2 * ad;
    loop {
        p += 1;
        q1 = q1.wrapping_mul(2);
        r1 = r1.wrapping_mul(2);
        if r1 >= anc {
            q1 = q1.wrapping_add(1);
            r1 -= anc;
        }
        q2 = q2.wrapping_mul(2);
        r2 = r2.wrapping_mul(2);
        if r2 >= ad {
            q2 = q2.wrapping_add(1);
            r2 -= ad;
        }
        let delta = ad - r2;
        if !(q1 < delta || (q1 == delta && r1 == 0)) {
            break;
        }
    }
    let m = q2.wrapping_add(1) as i64;
    (if d < 0 { m.wrapping_neg() } else { m }, p - 64)
}

/// Rewrites multiplication by a power of two as a shift, and division and remainder by a
/// constant as shifts, or as a multiplication by a precomputed reciprocal.
pub fn strength(f: &mut Func) -> bool {
    let mut changed = false;
    let mut nv = f.nv;
    for b in &mut f.blocks {
        if !b.insts.iter().any(|i| matches!(i, Inst::Bin(BinOp::Mul | BinOp::Div | BinOp::Rem, _, _, Val::I(c)) if *c >= 2)) {
            continue;
        }
        let mut out = Vec::with_capacity(b.insts.len() + 8);
        for inst in std::mem::take(&mut b.insts) {
            match inst {
                Inst::Bin(BinOp::Mul, d, a, Val::I(c)) if c >= 2 && c & (c - 1) == 0 => {
                    out.push(Inst::Bin(BinOp::Shl, d, a, Val::I(c.trailing_zeros() as i64)));
                    changed = true;
                }
                Inst::Bin(op @ (BinOp::Div | BinOp::Rem), d, a, Val::I(c)) if c >= 2 => {
                    let mut t = || {
                        nv += 1;
                        nv - 1
                    };
                    let quot = if op == BinOp::Div { d } else { t() };
                    if c & (c - 1) == 0 {
                        // Round toward zero: add c - 1 to negative values before shifting.
                        let k = c.trailing_zeros() as i64;
                        let (sign, bias, sum) = (t(), t(), t());
                        out.push(Inst::Bin(BinOp::Sar, sign, a, Val::I(63)));
                        out.push(Inst::Bin(BinOp::Shr, bias, Val::V(sign), Val::I(64 - k)));
                        out.push(Inst::Bin(BinOp::Add, sum, a, Val::V(bias)));
                        if op == BinOp::Div {
                            out.push(Inst::Bin(BinOp::Sar, d, Val::V(sum), Val::I(k)));
                        } else {
                            let floor = t();
                            out.push(Inst::Bin(BinOp::And, floor, Val::V(sum), Val::I(-c)));
                            out.push(Inst::Bin(BinOp::Sub, d, a, Val::V(floor)));
                        }
                    } else {
                        let (m, s) = magic(c);
                        let mut q = t();
                        out.push(Inst::Bin(BinOp::MulH, q, a, Val::I(m)));
                        if m < 0 {
                            let q2 = t();
                            out.push(Inst::Bin(BinOp::Add, q2, Val::V(q), a));
                            q = q2;
                        }
                        if s > 0 {
                            let q2 = t();
                            out.push(Inst::Bin(BinOp::Sar, q2, Val::V(q), Val::I(s as i64)));
                            q = q2;
                        }
                        let sign = t();
                        out.push(Inst::Bin(BinOp::Shr, sign, Val::V(q), Val::I(63)));
                        out.push(Inst::Bin(BinOp::Add, quot, Val::V(q), Val::V(sign)));
                        if op == BinOp::Rem {
                            let back = t();
                            out.push(Inst::Bin(BinOp::Mul, back, Val::V(quot), Val::I(c)));
                            out.push(Inst::Bin(BinOp::Sub, d, a, Val::V(back)));
                        }
                    }
                    changed = true;
                }
                other => out.push(other),
            }
        }
        b.insts = out;
    }
    f.nv = nv;
    changed
}

// ---- address folding ----

/// Moves additions and scalings that only compute an address into the memory operand of the
/// load or store that uses it: `t = p + 16; x = load [t]` becomes `x = load [p + 16]`.
pub fn addr(f: &mut Func) -> bool {
    let nv = f.nv as usize;
    // Version of each register: bumped at every write, so that a remembered sum is used only
    // while its operands still hold the values it was computed from.
    let mut ver = vec![0u32; nv];
    let mut known: Vec<Option<(usize, BinOp, Val, Val, u32, u32)>> = vec![None; nv];
    let mut changed = false;
    let version = |ver: &[u32], v: Val| match v {
        Val::V(x) => ver[x as usize],
        Val::I(_) => 0,
    };
    for (bi, b) in f.blocks.iter_mut().enumerate() {
        for inst in &mut b.insts {
            if let Inst::Load(_, m, _) | Inst::Store(m, _, _) = inst {
                let lookup = |v: Val| -> Option<(BinOp, Val, Val)> {
                    let Val::V(x) = v else { return None };
                    let (blk, op, a, b, va, vb) = known[x as usize]?;
                    if blk == bi && version(&ver, a) == va && version(&ver, b) == vb {
                        Some((op, a, b))
                    } else {
                        None
                    }
                };
                for _ in 0..8 {
                    let fits = |x: i64| i32::try_from(x).ok();
                    if let Some((BinOp::Add, x, Val::I(c))) = lookup(m.base) {
                        if let Some(disp) = fits(m.disp as i64 + c) {
                            m.base = x;
                            m.disp = disp;
                            changed = true;
                            continue;
                        }
                    }
                    if m.idx == Val::I(0) {
                        if let Some((BinOp::Add, x, y @ Val::V(_))) = lookup(m.base) {
                            m.base = x;
                            m.idx = y;
                            m.scale = 1;
                            changed = true;
                            continue;
                        }
                    }
                    match lookup(m.idx) {
                        Some((BinOp::Shl, z, Val::I(k))) if (0..=3).contains(&k) && (m.scale as i64) << k <= 8 => {
                            m.idx = z;
                            m.scale <<= k;
                            changed = true;
                            continue;
                        }
                        Some((BinOp::Mul, z, Val::I(k))) if matches!(k * m.scale as i64, 1 | 2 | 4 | 8) => {
                            m.idx = z;
                            m.scale = (k * m.scale as i64) as u8;
                            changed = true;
                            continue;
                        }
                        Some((BinOp::Add, z, Val::I(c))) => {
                            if let Some(disp) = c.checked_mul(m.scale as i64).and_then(|x| fits(x + m.disp as i64)) {
                                m.idx = z;
                                m.disp = disp;
                                changed = true;
                                continue;
                            }
                        }
                        _ => {}
                    }
                    break;
                }
            }
            let (d, e) = inst.defs();
            for d in [d, e].into_iter().flatten() {
                ver[d as usize] += 1;
                known[d as usize] = None;
            }
            if let Inst::Bin(op @ (BinOp::Add | BinOp::Shl | BinOp::Mul), d, a, b2) = inst {
                if *a != Val::V(*d) && *b2 != Val::V(*d) {
                    known[*d as usize] = Some((bi, *op, *a, *b2, version(&ver, *a), version(&ver, *b2)));
                }
            }
        }
    }
    changed
}

// ---- local rewrites ----

/// `t = op ...; x = t` becomes `x = op ...` when `t` has no other use and `x` is not
/// touched in between. This turns `total = total + x` into one instruction on `total`.
pub fn forward(f: &mut Func) -> bool {
    let ndef = def_counts(f);
    let nuse = use_counts(f);
    let mut changed = false;
    let mut dead: Vec<bool> = Vec::new();
    for b in &mut f.blocks {
        dead.clear();
        dead.resize(b.insts.len(), false);
        for i in 0..b.insts.len() {
            let Inst::Mov(x, Val::V(t)) = b.insts[i] else { continue };
            if x == t || ndef[t as usize] != 1 || nuse[t as usize] != 1 {
                continue;
            }
            let mut found = None;
            for j in (i.saturating_sub(12)..i).rev() {
                if dead[j] {
                    continue;
                }
                let inst = &b.insts[j];
                let (d, e) = inst.defs();
                if d == Some(t) {
                    if e != Some(x) {
                        found = Some(j);
                    }
                    break;
                }
                let mut touches = d == Some(x) || e == Some(x) || e == Some(t);
                inst.uses(&mut |v| touches |= v == x);
                if touches {
                    break;
                }
            }
            if let Some(j) = found {
                if let Some(d) = b.insts[j].def_mut() {
                    *d = x;
                    dead[i] = true;
                    changed = true;
                }
            }
        }
        if dead.iter().any(|d| *d) {
            let mut k = 0;
            b.insts.retain(|_| {
                k += 1;
                !dead[k - 1]
            });
        }
    }
    changed
}

/// A comparison whose only use is the branch right after it becomes a compare-and-branch.
pub fn fuse(f: &mut Func) -> bool {
    let nuse = use_counts(f);
    let mut changed = false;
    for b in &mut f.blocks {
        let n = b.insts.len();
        if n < 2 {
            continue;
        }
        let (Inst::Bin(BinOp::Set(cc), v, a, c), Inst::Br(test @ (Cc::Ne | Cc::Eq), Val::V(w), Val::I(0), t, e)) = (&b.insts[n - 2], &b.insts[n - 1]) else { continue };
        if v != w || nuse[*v as usize] != 1 {
            continue;
        }
        let cc = if *test == Cc::Ne { *cc } else { cc.negate() };
        let br = Inst::Br(cc, *a, *c, *t, *e);
        b.insts.truncate(n - 2);
        b.insts.push(br);
        changed = true;
    }
    changed
}

// ---- inlining ----

/// Replaces calls to small finished functions by a copy of their body. The callee's registers
/// are renumbered above the caller's, its parameters become copies of the arguments, and each
/// of its returns becomes a copy into the call's results and a jump to the code after the call.
pub fn inline(f: &mut Func, funcs: &[Option<Func>], inlinable: &[bool]) -> bool {
    let wanted = |i: &Inst| matches!(i, Inst::Call { f: Callee::Func(c), .. } if inlinable[*c] && funcs[*c].is_some());
    if !f.blocks.iter().any(|b| b.insts.iter().any(wanted)) {
        return false;
    }
    let old = std::mem::take(&mut f.blocks);
    let mut out: Vec<Block> = Vec::with_capacity(old.len() + 8);
    let mut first = vec![0usize; old.len()];
    // New blocks whose terminator still names blocks of the old numbering.
    let mut tails = Vec::with_capacity(old.len());
    for (bi, b) in old.into_iter().enumerate() {
        first[bi] = out.len();
        let (depth, cold) = (b.depth, b.cold);
        let mut cur = Block { insts: Vec::with_capacity(b.insts.len()), depth, cold };
        for inst in b.insts {
            if !wanted(&inst) {
                cur.insts.push(inst);
                continue;
            }
            let Inst::Call { dst, err, f: Callee::Func(c), args } = inst else { unreachable!() };
            let callee = funcs[c].as_ref().unwrap();
            let base = f.nv;
            f.nv += callee.nv;
            for (p, a) in callee.params.iter().zip(args) {
                cur.insts.push(Inst::Mov(p + base, a));
            }
            let entry = out.len() + 1;
            let after = entry + callee.blocks.len();
            cur.insts.push(Inst::Jmp(entry));
            out.push(cur);
            for cb in &callee.blocks {
                let mut nb = Block { insts: Vec::with_capacity(cb.insts.len() + 1), depth: cb.depth + depth, cold: cb.cold || cold };
                for ci in &cb.insts {
                    let mut ci = ci.clone();
                    ci.regs_mut(&mut |v| *v += base);
                    match ci {
                        Inst::Ret(v, e) => {
                            if let Some(d) = dst {
                                nb.insts.push(Inst::Mov(d, v.unwrap_or(Val::I(0))));
                            }
                            if let Some(d) = err {
                                nb.insts.push(Inst::Mov(d, e.unwrap_or(Val::I(0))));
                            }
                            nb.insts.push(Inst::Jmp(after));
                        }
                        mut other => {
                            other.succs_mut(&mut |t| *t += entry);
                            nb.insts.push(other);
                        }
                    }
                }
                out.push(nb);
            }
            cur = Block { insts: Vec::new(), depth, cold };
        }
        tails.push(out.len());
        out.push(cur);
    }
    for k in tails {
        out[k].insts.last_mut().unwrap().succs_mut(&mut |t| *t = first[*t]);
    }
    f.blocks = out;
    true
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::ir::Sz;

    fn func(params: Vec<V>, nv: u32, blocks: Vec<Vec<Inst>>) -> Func {
        Func { name: "t".into(), params, nv, blocks: blocks.into_iter().map(|insts| Block { insts, depth: 0, cold: false }).collect() }
    }

    #[test]
    fn rotation_of_32_bits_folds_like_the_machine() {
        // rol on a 32-bit register ignores the upper half and clears it.
        assert_eq!(eval_bin(BinOp::Rol32, 0x1_8000_0001, 1), Some(3));
        assert_eq!(eval_bin(BinOp::Rol32, 0x1234_5678, 8), Some(0x3456_7812));
        assert_eq!(eval_bin(BinOp::Rol32, -1, 7), Some(0xFFFF_FFFF));
        assert_eq!(eval_bin(BinOp::Rol32, 0x8765_4321, 32), Some(0x8765_4321));
    }

    #[test]
    fn magic_numbers_divide_like_the_machine() {
        let divisors = [2i64, 3, 5, 7, 10, 11, 12, 25, 100, 125, 625, 1000, 1024, 3600, 86400, 1_000_000, 1_000_000_007, i64::MAX, i64::MAX / 3];
        let mut x: i64 = 0x1234_5678_9ABC_DEF1u64 as i64;
        let mut samples = vec![0, 1, -1, 2, -2, 999, 1000, 1001, -999, -1000, -1001, i64::MAX, i64::MIN, i64::MIN + 1, i64::MAX - 1];
        for _ in 0..2000 {
            x ^= x << 13;
            x ^= ((x as u64) >> 7) as i64;
            x ^= x << 17;
            samples.push(x);
            samples.push(x >> 40);
            samples.push(x >> 20);
        }
        for d in divisors {
            let (m, s) = magic(d);
            for &n in &samples {
                let mut q = ((n as i128 * m as i128) >> 64) as i64;
                if m < 0 {
                    q = q.wrapping_add(n);
                }
                q >>= s;
                q += ((q as u64) >> 63) as i64;
                assert_eq!(q, n.wrapping_div(d), "{} / {}", n, d);
            }
        }
    }

    #[test]
    fn strength_reduction_keeps_results() {
        // Interpret the rewritten straight-line code and compare with plain division.
        for c in [2i64, 4, 7, 8, 10, 1000, 4096] {
            for op in [BinOp::Div, BinOp::Rem] {
                let mut f = func(vec![0], 2, vec![vec![Inst::Bin(op, 1, Val::V(0), Val::I(c)), Inst::Ret(Some(Val::V(1)), None)]]);
                assert!(strength(&mut f));
                for n in [0i64, 1, -1, 7, -7, 8, -8, 999, -999, 123456789, -123456789, i64::MAX, i64::MIN] {
                    let mut r = vec![0i64; f.nv as usize];
                    r[0] = n;
                    let get = |r: &[i64], v: Val| match v {
                        Val::V(x) => r[x as usize],
                        Val::I(c) => c,
                    };
                    for inst in &f.blocks[0].insts {
                        if let Inst::Bin(o, d, a, b) = inst {
                            r[*d as usize] = eval_bin(*o, get(&r, *a), get(&r, *b)).unwrap();
                        }
                    }
                    let want = if op == BinOp::Div { n.wrapping_div(c) } else { n.wrapping_rem(c) };
                    assert_eq!(r[1], want, "{} {:?} {}", n, op, c);
                }
            }
        }
    }

    #[test]
    fn constants_fold_and_branches_resolve() {
        // v0 = 6; v1 = v0 * 7; if v1 == 42 then b1 else b2
        let mut f = func(
            vec![],
            2,
            vec![
                vec![Inst::Mov(0, Val::I(6)), Inst::Bin(BinOp::Mul, 1, Val::V(0), Val::I(7)), Inst::Br(Cc::Eq, Val::V(1), Val::I(42), 1, 2)],
                vec![Inst::Ret(Some(Val::V(1)), None)],
                vec![Inst::Ret(Some(Val::I(0)), None)],
            ],
        );
        let o = Opts::all();
        optimize(&mut f, &o, &[], &[]);
        assert_eq!(f.blocks.len(), 1);
        assert_eq!(f.blocks[0].insts, vec![Inst::Ret(Some(Val::I(42)), None)]);
    }

    #[test]
    fn copies_of_a_rewritten_register_stop_at_the_write() {
        // v1 = v0; v0 = 5; ret v1  must keep reading the old value.
        let mut f = func(vec![0], 2, vec![vec![Inst::Mov(1, Val::V(0)), Inst::Mov(0, Val::I(5)), Inst::Ret(Some(Val::V(1)), None)]]);
        propagate(&mut f, true, true);
        assert_eq!(f.blocks[0].insts[2], Inst::Ret(Some(Val::V(1)), None));
    }

    #[test]
    fn retain_release_pairs() {
        let m = Mem::at(Val::V(0), 8);
        // A load between the two is harmless.
        let mut f = func(vec![0], 2, vec![vec![Inst::Retain(Val::V(0), false), Inst::Load(1, m, Sz::Q8), Inst::Release(Val::V(0), true), Inst::Ret(Some(Val::V(1)), None)]]);
        assert!(rc(&mut f));
        assert_eq!(f.blocks[0].insts.len(), 2);
        // A call between the two keeps both.
        let call = Inst::Call { dst: None, err: None, f: Callee::Func(0), args: vec![] };
        let mut f = func(vec![0], 2, vec![vec![Inst::Retain(Val::V(0), false), call.clone(), Inst::Release(Val::V(0), true), Inst::Ret(None, None)]]);
        assert!(!rc(&mut f));
        // So does a store, and a release of something else.
        let mut f = func(vec![0, 1], 2, vec![vec![Inst::Retain(Val::V(0), false), Inst::Store(m, Val::I(0), Sz::Q8), Inst::Release(Val::V(0), true), Inst::Ret(None, None)]]);
        assert!(!rc(&mut f));
        let mut f = func(vec![0, 1], 2, vec![vec![Inst::Retain(Val::V(0), false), Inst::Release(Val::V(1), true), Inst::Release(Val::V(0), true), Inst::Ret(None, None)]]);
        assert!(!rc(&mut f));
        // Counts on a static object go away.
        let mut f = func(vec![], 1, vec![vec![Inst::Static(0, 0), Inst::Retain(Val::V(0), false), call, Inst::Release(Val::V(0), true), Inst::Ret(None, None)]]);
        assert!(rc(&mut f));
        assert_eq!(f.blocks[0].insts.len(), 3);
    }

    #[test]
    fn small_functions_are_inlined() {
        // callee(a, b): if a < b ret a else ret b
        let callee = func(vec![0, 1], 2, vec![vec![Inst::Br(Cc::Lt, Val::V(0), Val::V(1), 1, 2)], vec![Inst::Ret(Some(Val::V(0)), None)], vec![Inst::Ret(Some(Val::V(1)), None)]]);
        let caller = func(vec![0], 2, vec![vec![Inst::Call { dst: Some(1), err: None, f: Callee::Func(0), args: vec![Val::V(0), Val::I(3)] }, Inst::Ret(Some(Val::V(1)), None)]]);
        let mut funcs = vec![Some(callee), Some(caller)];
        run(&mut funcs, &Opts::all());
        let f = funcs[1].as_ref().unwrap();
        assert!(!f.blocks.iter().any(|b| b.insts.iter().any(|i| matches!(i, Inst::Call { .. }))));
        assert!(f.blocks.iter().any(|b| matches!(b.insts.last(), Some(Inst::Br(Cc::Lt, Val::V(0), Val::I(3), _, _)))));
    }

    #[test]
    fn address_arithmetic_moves_into_the_operand() {
        // v2 = v0 + 16; v3 = v1 << 3; v4 = v2 + v3; v5 = load [v4]
        let mut f = func(
            vec![0, 1],
            6,
            vec![vec![
                Inst::Bin(BinOp::Add, 2, Val::V(0), Val::I(16)),
                Inst::Bin(BinOp::Shl, 3, Val::V(1), Val::I(3)),
                Inst::Bin(BinOp::Add, 4, Val::V(2), Val::V(3)),
                Inst::Load(5, Mem::at(Val::V(4), 0), Sz::Q8),
                Inst::Ret(Some(Val::V(5)), None),
            ]],
        );
        addr(&mut f);
        dce(&mut f);
        assert_eq!(f.blocks[0].insts[0], Inst::Load(5, Mem { base: Val::V(0), idx: Val::V(1), scale: 8, disp: 16 }, Sz::Q8));
    }

    #[test]
    fn dead_results_are_removed() {
        let mut f = func(vec![0], 3, vec![vec![Inst::Bin(BinOp::Add, 1, Val::V(0), Val::I(1)), Inst::Bin(BinOp::Add, 2, Val::V(1), Val::I(1)), Inst::Ret(Some(Val::V(0)), None)]]);
        assert!(dce(&mut f));
        assert_eq!(f.blocks[0].insts.len(), 1);
    }
}
