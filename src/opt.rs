//! Optimization passes over the IR. Each one is a function from a `Func` to a
//! changed `Func` and can be switched off on its own (see `Opts::from_env`).

use crate::ir::{BinOp, Block, Callee, Cc, Func, Inst, Mem, Sz, UnOp, Val, V};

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
    /// Removal of overflow and bounds checks that the values make unnecessary.
    pub ranges: bool,
    /// Reuse of values already computed or loaded, and moving them out of loops.
    pub reuse: bool,
    /// A second copy of inner loops, without the checks that one look before the loop settles.
    pub guards: bool,
    /// Smaller, larger and counted values without a jump.
    pub select: bool,
}

impl Opts {
    pub fn all() -> Opts {
        Opts { consts: true, copies: true, dce: true, rc: true, inline: true, strength: true, addr: true, peep: true, early: true, ranges: true, reuse: true, guards: true, select: true }
    }

    /// `LYCHEE_OPT=0` turns every pass off. Otherwise it is a comma separated list of
    /// passes to turn off: consts, copies, dce, rc, inline, strength, addr, peep, early, ranges, reuse, guards, select. `borrow` is read by `lower`.
    pub fn from_env() -> Opts {
        let mut o = Opts::all();
        let Ok(v) = std::env::var("LYCHEE_OPT") else { return o };
        for name in v.split(',') {
            match name.trim() {
                "0" | "none" => o = Opts { consts: false, copies: false, dce: false, rc: false, inline: false, strength: false, addr: false, peep: false, early: false, ranges: false, reuse: false, guards: false, select: false },
                "consts" => o.consts = false,
                "copies" => o.copies = false,
                "dce" => o.dce = false,
                "rc" => o.rc = false,
                "inline" => o.inline = false,
                "strength" => o.strength = false,
                "addr" => o.addr = false,
                "peep" => o.peep = false,
                "early" => o.early = false,
                "ranges" => o.ranges = false,
                "reuse" => o.reuse = false,
                "guards" => o.guards = false,
                "select" => o.select = false,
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

/// The program ends when `main` returns, so what `main` releases last goes back to the system
/// at once with the rest of the memory. Drops the releases right before its returns, unless
/// something besides `entry` can call it. Objects have no finalizers, so nothing is skipped
/// but the work of freeing them one by one.
pub fn exit_releases(funcs: &mut [Option<Func>], entry: usize, main: usize) {
    let mut from_entry = false;
    for (i, f) in funcs.iter().enumerate() {
        let Some(f) = f else { continue };
        for inst in f.blocks.iter().flat_map(|b| &b.insts) {
            if matches!(inst, Inst::Call { f: Callee::Func(c), .. } | Inst::FnAddr(_, c) if *c == main) {
                if i != entry {
                    return;
                }
                from_entry = true;
            }
        }
    }
    let Some(f) = funcs[main].as_mut().filter(|_| from_entry) else { return };
    for b in &mut f.blocks {
        if matches!(b.insts.last(), Some(Inst::Ret(..))) {
            let end = b.insts.len() - 1;
            let keep = b.insts[..end].iter().rposition(|i| !matches!(i, Inst::Release(..))).map_or(0, |i| i + 1);
            b.insts.drain(keep..end);
        }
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
    if o.reuse {
        if reuse(f) {
            propagate(f, o.consts, o.copies);
            dce(f);
        }
        if hoist(f) && reuse(f) {
            propagate(f, o.consts, o.copies);
            dce(f);
        }
    }
    if o.ranges && ranges(f) && o.consts {
        propagate(f, o.consts, o.copies);
    }
    if o.guards && guards(f) {
        propagate(f, o.consts, o.copies);
        dce(f);
        if o.reuse && reuse(f) {
            propagate(f, o.consts, o.copies);
        }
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
    // After `forward`, which leaves one instruction of `n += 1`.
    if o.select {
        select(f);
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
        BinOp::Min => x.min(y),
        BinOp::Max => x.max(y),
        BinOp::Rol32 => (x as u32).rotate_left((y & 31) as u32) as i64,
        BinOp::Div if y != 0 => x.wrapping_div(y),
        BinOp::Rem if y != 0 => x.wrapping_rem(y),
        BinOp::MulH => ((x as i128 * y as i128) >> 64) as i64,
        BinOp::Set(cc) => cc.eval(x, y) as i64,
        // A checked operation on constants that overflows stays, and stops the program.
        BinOp::AddO(_) => x.checked_add(y)?,
        BinOp::SubO(_) => x.checked_sub(y)?,
        BinOp::MulO(_) => x.checked_mul(y)?,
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
                    BinOp::Add | BinOp::Mul | BinOp::And | BinOp::Or | BinOp::Xor | BinOp::AddO(_) | BinOp::MulO(_) => {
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
                    (BinOp::AddO(_) | BinOp::SubO(_), 0) | (BinOp::MulO(_), 1) => {
                        *i = Inst::Mov(*d, *a);
                        res = Fold::Changed;
                    }
                    (BinOp::MulO(_), 0) => {
                        *i = Inst::Mov(*d, Val::I(0));
                        res = Fold::Changed;
                    }
                    (BinOp::SubO(p), c) if c != i64::MIN => {
                        *op = BinOp::AddO(p);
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
///   instruction in between can run other code, write raw memory or release anything. A
///   store to an element or a field writes no count.
pub fn rc(f: &mut Func) -> bool {
    let ndef = def_counts(f);
    let buf = buffers(f);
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
                Inst::Store(..) if changes(inst, &buf) != ALL => {}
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

// ---- values already at hand ----

/// Registers that hold the element address of a list, and nothing else.
fn buffers(f: &Func) -> Vec<bool> {
    let ndef = def_counts(f);
    let mut buf = vec![false; f.nv as usize];
    for i in f.blocks.iter().flat_map(|b| &b.insts) {
        if let Inst::Load(d, _, Sz::Buf) = i {
            buf[*d as usize] = ndef[*d as usize] == 1;
        }
    }
    buf
}

/// True for the address of an element: it exists only where a check of the index passed.
fn element(m: &Mem, buf: &[bool]) -> bool {
    matches!(m.base, Val::V(b) if buf[b as usize])
}

/// What memory holds, by the size of the loads that read it: lengths and element addresses,
/// references, plain fields of structs, and everything else.
const LISTS: u8 = 1;
const REFS: u8 = 2;
const FIELDS: u8 = 4;
const REST: u8 = 8;
const ALL: u8 = 15;

fn class(sz: Sz) -> u8 {
    match sz {
        Sz::Len | Sz::Buf => LISTS,
        Sz::Ref => REFS,
        Sz::Obj => FIELDS,
        _ => REST,
    }
}

/// The classes of memory that the instruction may change. A store through an element address
/// writes an element, and the size of any other one says what it writes; raw memory may be
/// anything. Counts are of the last class. What a release frees is not reachable any more.
fn changes(i: &Inst, buf: &[bool]) -> u8 {
    match i {
        Inst::Store(_, _, sz @ (Sz::Obj | Sz::Ref)) => class(*sz) | REST,
        Inst::Store(m, ..) if element(m, buf) => REST,
        Inst::Store(..) | Inst::Call { .. } | Inst::Copy(..) | Inst::Fill(..) | Inst::Syscall(..) => ALL,
        Inst::Retain(..) | Inst::Release(..) => REST,
        _ => 0,
    }
}

/// Inside a block and the blocks only it leads to: a value computed or loaded before, with
/// nothing in between that could change it, is taken from the register that has it, and a
/// test that already passed is not made again. Calls forget everything, so that no value is
/// kept across one for this alone.
pub fn reuse(f: &mut Func) -> bool {
    #[derive(Clone)]
    enum Known {
        /// The instruction, writing register 0, and the operand with its result.
        Value(Inst, Val),
        /// This condition did not stop the program.
        Passed(Cc, Val, Val),
    }
    const MOST: usize = 48;
    let n = f.blocks.len();
    let buf = buffers(f);
    let mut npred = vec![0u32; n];
    let mut pred = vec![usize::MAX; n];
    for (b, blk) in f.blocks.iter().enumerate() {
        blk.insts.last().unwrap().succs(&mut |t| {
            npred[t] += 1;
            pred[t] = b;
        });
    }
    let mut after: Vec<Option<Vec<Known>>> = vec![None; n];
    let mut changed = false;
    // Blocks with one way in come after the block before them, whatever the layout.
    let mut order: Vec<usize> = (0..n).filter(|b| *b == 0 || npred[*b] != 1).collect();
    let mut next = 0;
    while next < order.len() {
        let b = order[next];
        next += 1;
        f.blocks[b].insts.last().unwrap().succs(&mut |t| {
            if t != 0 && npred[t] == 1 {
                order.push(t)
            }
        });
        let mut known: Vec<Known> = if b != 0 && npred[b] == 1 { after[pred[b]].clone().unwrap_or_default() } else { Vec::new() };
        let mut out = Vec::with_capacity(f.blocks[b].insts.len());
        for mut inst in std::mem::take(&mut f.blocks[b].insts) {
            let shared = match &inst {
                Inst::Load(..) | Inst::Un(..) => true,
                Inst::Bin(op, ..) => !matches!(op, BinOp::Set(_) | BinOp::FSet(_)),
                _ => false,
            };
            let mut found = None;
            let mut key = None;
            if shared {
                let mut k = inst.clone();
                *k.def_mut().unwrap() = 0;
                // The same checked operation on another line gives the same value here.
                if let Inst::Bin(op, ..) = &mut k {
                    match op {
                        BinOp::AddO(at) | BinOp::SubO(at) | BinOp::MulO(at) => *at = 0,
                        _ => {}
                    }
                }
                found = known.iter().find_map(|e| match e {
                    Known::Value(i, v) if *i == k => Some(*v),
                    _ => None,
                });
                key = Some(k);
            }
            if let Inst::TrapIf(cc, x, y, ..) = inst {
                if known.iter().any(|e| matches!(e, Known::Passed(c, a, b) if (*c, *a, *b) == (cc, x, y))) {
                    changed = true;
                    continue;
                }
                known.push(Known::Passed(cc, x, y));
            }
            if let Some(v) = found {
                inst = Inst::Mov(inst.defs().0.unwrap(), v);
                changed = true;
            }
            // What this instruction makes stale.
            if matches!(inst, Inst::Call { .. } | Inst::Syscall(..)) {
                known.clear();
            } else {
                let stale = changes(&inst, &buf);
                if stale != 0 {
                    known.retain(|e| !matches!(e, Known::Value(Inst::Load(_, _, sz), _) if class(*sz) & stale != 0));
                }
            }
            let (d, e) = inst.defs();
            for d in [d, e].into_iter().flatten() {
                known.retain(|e| match e {
                    Known::Value(i, v) => {
                        let mut reads = *v == Val::V(d);
                        i.uses(&mut |u| reads |= u == d);
                        !reads
                    }
                    Known::Passed(_, a, b) => *a != Val::V(d) && *b != Val::V(d),
                });
            }
            if let (None, Some(k), Some(d)) = (found, key, d) {
                let mut own = false;
                k.uses(&mut |u| own |= u == d);
                if !own {
                    known.push(Known::Value(k, Val::V(d)));
                }
            }
            if known.len() > MOST {
                known.remove(0);
            }
            out.push(inst);
        }
        f.blocks[b].insts = out;
        after[b] = Some(known);
    }
    changed
}

struct Loops {
    preds: Vec<Vec<usize>>,
    idom: Vec<usize>,
    /// The first block of each loop, the blocks that go back to it, and which are inside:
    /// those from which it can be reached again. Inner loops come before outer ones.
    all: Vec<(usize, Vec<usize>, Vec<bool>)>,
}

fn dominates(idom: &[usize], a: usize, mut b: usize) -> bool {
    while a != b {
        if idom[b] == b {
            return false;
        }
        b = idom[b];
    }
    true
}

fn loops(f: &Func) -> Option<Loops> {
    let n = f.blocks.len();
    let mut preds = vec![Vec::new(); n];
    for (b, blk) in f.blocks.iter().enumerate() {
        blk.insts.last().unwrap().succs(&mut |t| preds[t].push(b));
    }
    if !preds.iter().enumerate().any(|(b, ps)| ps.iter().any(|p| *p >= b)) {
        return None;
    }
    let idom = dominators(f, &preds);
    let mut all: Vec<(usize, Vec<usize>, Vec<bool>)> = Vec::new();
    for h in 0..n {
        let latches: Vec<usize> = preds[h].iter().copied().filter(|p| dominates(&idom, h, *p)).collect();
        if latches.is_empty() {
            continue;
        }
        let mut inside = vec![false; n];
        inside[h] = true;
        let mut work = latches.clone();
        while let Some(b) = work.pop() {
            if !std::mem::replace(&mut inside[b], true) {
                work.extend(preds[b].iter().copied());
            }
        }
        all.push((h, latches, inside));
    }
    all.sort_by_key(|l| l.2.iter().filter(|x| **x).count());
    Some(Loops { preds, idom, all })
}

/// Moves out of a loop what gives the same result in every turn: lengths, element addresses
/// and fields the loop does not change, and multiplications and float operations on values
/// from outside. Inner loops go first, so that a value can leave several loops.
///
/// A load may run once although the loop makes no turn, so it must be one that every turn
/// makes before the loop can end elsewhere: its list then exists before the loop too.
/// Checked operations stay, since they can stop the program.
pub fn hoist(f: &mut Func) -> bool {
    let Some(l) = loops(f) else { return false };
    let dom = |a, b| dominates(&l.idom, a, b);
    let (n, preds) = (f.blocks.len(), &l.preds);
    let ndef = def_counts(f);
    let buf = buffers(f);
    let mut changed = false;
    for (h, latches, inside) in &l.all {
        let outer: Vec<usize> = preds[*h].iter().copied().filter(|p| !inside[*p]).collect();
        let [before] = outer[..] else { continue };
        if !matches!(f.blocks[before].insts.last(), Some(Inst::Jmp(_))) {
            continue;
        }
        let body: Vec<usize> = (0..n).filter(|b| inside[*b]).collect();
        let mut written = vec![false; f.nv as usize];
        let mut stale = 0;
        let mut leaves = Vec::new();
        for &b in &body {
            for i in &f.blocks[b].insts {
                let (d, e) = i.defs();
                for d in [d, e].into_iter().flatten() {
                    written[d as usize] = true;
                }
                stale |= changes(i, &buf);
            }
            let last = f.blocks[b].insts.last().unwrap();
            let mut out = matches!(last, Inst::Ret(..));
            last.succs(&mut |t| out |= !inside[t]);
            if out && b != *h {
                leaves.push(b);
            }
        }
        let mut moved = Vec::new();
        loop {
            let from = moved.len();
            for &b in &body {
                let always = latches.iter().all(|l| dom(b, *l)) && leaves.iter().all(|l| dom(b, *l));
                let mut k = 0;
                while k < f.blocks[b].insts.len() {
                    let i = &f.blocks[b].insts[k];
                    let fits = match i {
                        Inst::Load(_, m, sz @ (Sz::Len | Sz::Buf | Sz::Ref | Sz::Obj)) => always && m.idx == Val::I(0) && !element(m, &buf) && class(*sz) & stale == 0,
                        Inst::Bin(op, ..) => matches!(op, BinOp::Mul | BinOp::MulH | BinOp::FAdd | BinOp::FSub | BinOp::FMul | BinOp::FDiv),
                        Inst::Un(op, ..) => matches!(op, UnOp::I2F | UnOp::Sqrt),
                        _ => false,
                    };
                    let mut fixed = fits;
                    if fits {
                        i.uses(&mut |v| fixed &= !written[v as usize]);
                    }
                    match i.defs().0 {
                        Some(d) if fixed && ndef[d as usize] == 1 => {
                            written[d as usize] = false;
                            moved.push(f.blocks[b].insts.remove(k));
                        }
                        _ => k += 1,
                    }
                }
            }
            if moved.len() == from {
                break;
            }
        }
        if !moved.is_empty() {
            changed = true;
            let at = f.blocks[before].insts.len() - 1;
            f.blocks[before].insts.splice(at..at, moved);
        }
    }
    changed
}

// ---- values chosen without a jump ----

/// `if x < low { low = x }` and `min(a, b)` become one instruction, and so does the count of
/// `if x > limit { n += 1 }`: the condition is 0 or 1, and that is added. A processor guesses
/// each jump, and a wrong guess costs as much as twenty additions.
pub fn select(f: &mut Func) -> bool {
    let mut npred = vec![0u32; f.blocks.len()];
    for b in &f.blocks {
        b.insts.last().unwrap().succs(&mut |t| npred[t] += 1);
    }
    let mut changed = false;
    for b in 0..f.blocks.len() {
        let Some(&Inst::Br(cc, x, y, yes, no)) = f.blocks[b].insts.last() else { continue };
        if !matches!(cc, Cc::Lt | Cc::Le | Cc::Gt | Cc::Ge | Cc::Eq | Cc::Ne | Cc::Ult | Cc::Ule | Cc::Ugt | Cc::Uge) || yes == no {
            continue;
        }
        let order = match cc {
            Cc::Lt | Cc::Le => Some((BinOp::Min, BinOp::Max)),
            Cc::Gt | Cc::Ge => Some((BinOp::Max, BinOp::Min)),
            _ => None,
        };
        // A block that only this test leads to, with one instruction and a jump.
        let arm = |t: usize| match f.blocks[t].insts[..] {
            [ref i, Inst::Jmp(to)] if npred[t] == 1 && t != b => Some((i.clone(), to)),
            _ => None,
        };
        let (a, z) = (arm(yes), arm(no));
        let made = match (&a, &z) {
            // if x < y { d = x } else { d = y }
            (Some((Inst::Mov(d, p), to)), Some((Inst::Mov(e, q), end))) if d == e && to == end => match order {
                Some((op, _)) if (*p, *q) == (x, y) => Some((vec![Inst::Bin(op, *d, x, y)], *to)),
                Some((_, op)) if (*p, *q) == (y, x) => Some((vec![Inst::Bin(op, *d, x, y)], *to)),
                _ => None,
            },
            _ => None,
        };
        let made = made.or_else(|| {
            for (arm, other, cc, first) in [(&a, no, cc, true), (&z, yes, cc.negate(), false)] {
                let Some((i, to)) = arm else { continue };
                if *to != other {
                    continue;
                }
                match i {
                    // if x < d { d = x }
                    Inst::Mov(d, v) if *v == x && y == Val::V(*d) || *v == y && x == Val::V(*d) => {
                        let Some((low, high)) = order else { continue };
                        let op = if (*v == x) == first { low } else { high };
                        return Some((vec![Inst::Bin(op, *d, x, y)], other));
                    }
                    Inst::Bin(op @ (BinOp::Add | BinOp::AddO(_)), d, Val::V(s), Val::I(c)) if d == s && c.abs() == 1 && f.blocks[b].depth > 0 => {
                        let t = f.nv;
                        let op = match op {
                            BinOp::AddO(at) if *c < 0 => BinOp::SubO(*at),
                            BinOp::Add if *c < 0 => BinOp::Sub,
                            op => *op,
                        };
                        return Some((vec![Inst::Bin(BinOp::Set(cc), t, x, y), Inst::Bin(op, *d, Val::V(*d), Val::V(t))], other));
                    }
                    _ => {}
                }
            }
            None
        });
        if let Some((insts, to)) = made {
            f.nv += 1;
            f.blocks[b].insts.pop();
            f.blocks[b].insts.extend(insts);
            f.blocks[b].insts.push(Inst::Jmp(to));
            npred[to] -= 1;
            changed = true;
        }
    }
    changed
}

// ---- one look before a loop in place of a check in every turn ----

/// Largest number of instructions of a loop that gets a second copy.
const GUARD_LIMIT: usize = 96;
/// Values below this multiply and add without overflow, in the forms that `guards` knows.
const SMALL: i64 = i32::MAX as i64;

/// The value `a * k + b + c` in a loop that counts k up: `a` is a constant above 0 or a
/// register from outside, `b` a register from outside.
#[derive(Clone, Copy, PartialEq)]
struct Form {
    a: Option<Val>,
    b: Option<V>,
    c: i64,
}

fn small(c: i64) -> bool {
    (0..=SMALL).contains(&c)
}

fn add_forms(x: Form, y: Form, minus: bool) -> Option<Form> {
    if minus && (y.a.is_some() || y.b.is_some()) || x.a.is_some() && y.a.is_some() || x.b.is_some() && y.b.is_some() {
        return None;
    }
    let c = if minus { x.c - y.c } else { x.c + y.c };
    Some(Form { a: x.a.or(y.a), b: x.b.or(y.b), c }).filter(|_| small(c.abs()))
}

fn mul_forms(x: Form, y: Form) -> Option<Form> {
    // Only k itself times something.
    let k = Form { a: Some(Val::I(1)), b: None, c: 0 };
    let by = if x == k { y } else if y == k { x } else { return None };
    match by {
        Form { a: None, b: Some(v), c: 0 } => Some(Form { a: Some(Val::V(v)), b: None, c: 0 }),
        Form { a: None, b: None, c } if c > 0 && small(c) => Some(Form { a: Some(Val::I(c)), b: None, c: 0 }),
        _ => None,
    }
}

/// What runs before the loop, in order: instructions, and conditions without which the
/// original loop runs.
enum Step {
    Do(Inst),
    Need(Cc, Val, Val),
}

struct Guard {
    /// Operations of the loop on values from outside, not moved yet: where they are.
    waiting: Vec<(V, usize, usize)>,
    steps: Vec<Step>,
    /// Registers that must hold a value from 0 to `SMALL`, and how many the steps test already.
    smalls: Vec<V>,
    tested: usize,
    /// Instructions that leave the copy of the loop.
    gone: Vec<(usize, usize)>,
    nv: u32,
}

impl Guard {
    fn new_reg(&mut self) -> V {
        self.nv += 1;
        self.nv - 1
    }

    /// Asks for a small value that exists before the loop.
    fn small(&mut self, f: &Func, v: Val) -> bool {
        match v {
            Val::I(c) => small(c),
            Val::V(v) => {
                self.outside(f, v);
                if !self.smalls.contains(&v) {
                    self.smalls.push(v);
                }
                true
            }
        }
    }

    /// Moves the operation that gives v, if it is in the loop, before the loop. Where it is a
    /// checked one its operands must be small, so that it cannot overflow.
    fn outside(&mut self, f: &Func, v: V) {
        let Some(p) = self.waiting.iter().position(|w| w.0 == v) else { return };
        let (_, b, k) = self.waiting.remove(p);
        let Inst::Bin(op, d, x, y) = f.blocks[b].insts[k] else { unreachable!() };
        for v in [x, y] {
            if op.checked().is_some() {
                self.small(f, v);
            } else if let Val::V(v) = v {
                self.outside(f, v);
            }
        }
        self.steps.push(Step::Do(Inst::Bin(op.checked().map_or(op, |p| p.0), d, x, y)));
        self.gone.push((b, k));
    }

    /// The tests of small values that are still missing, as one.
    fn test_smalls(&mut self) {
        let mut all: Option<Val> = None;
        for v in self.smalls[self.tested..].to_vec() {
            all = Some(match all {
                None => Val::V(v),
                Some(x) => self.calc(BinOp::Or, x, Val::V(v)),
            });
        }
        if let Some(x) = all {
            self.need(Cc::Ule, x, Val::I(SMALL));
        }
        self.tested = self.smalls.len();
    }

    fn need(&mut self, cc: Cc, a: Val, b: Val) {
        if !self.steps.iter().any(|s| matches!(s, Step::Need(c, x, y) if (*c, *x, *y) == (cc, a, b))) {
            self.steps.push(Step::Need(cc, a, b));
        }
    }

    /// `x op y` before the loop.
    fn calc(&mut self, op: BinOp, x: Val, y: Val) -> Val {
        if let (Val::I(a), Val::I(b)) = (x, y) {
            if let Some(c) = eval_bin(op, a, b) {
                return Val::I(c);
            }
        }
        match (op, y) {
            (BinOp::Add, Val::I(0)) | (BinOp::Mul, Val::I(1)) => return x,
            _ => {}
        }
        let d = self.new_reg();
        self.steps.push(Step::Do(Inst::Bin(op, d, x, y)));
        Val::V(d)
    }

    /// The value of the form at k.
    fn at(&mut self, form: Form, k: Val) -> Val {
        let mut x = Val::I(0);
        if let Some(a) = form.a {
            x = self.calc(BinOp::Mul, k, a);
        }
        if let Some(b) = form.b {
            x = if form.a.is_none() { Val::V(b) } else { self.calc(BinOp::Add, x, Val::V(b)) };
        }
        self.calc(BinOp::Add, x, Val::I(form.c))
    }
}

/// Gives inner loops that count up a second copy without the checks that one look before the
/// loop settles: `if n <= len(xs)` before `for i in 0..n { xs[i] }`. When the look fails the
/// loop runs as it was written, so it still stops at the same turn, with the same message and
/// after the same effects.
///
/// The copy also has less to do in a turn: rows of a list of lists that the loop does not
/// change are read once, and `k * n` is a running sum. Only checks that every turn makes are
/// looked at, so a look fails only where the program is about to stop, or for numbers above
/// 2^31.
pub fn guards(f: &mut Func) -> bool {
    let useful = |b: &Block| b.depth > 0 && b.insts.iter().any(|i| matches!(i, Inst::TrapIf(..))) && !b.insts.iter().any(|i| matches!(i, Inst::Call { .. }));
    if !f.blocks.iter().any(useful) {
        return false;
    }
    let Some(l) = loops(f) else { return false };
    let n = f.blocks.len();
    let mut after: Vec<Vec<usize>> = vec![Vec::new(); n];
    let mut changed = false;
    let ndef = def_counts(f);
    let buf = buffers(f);
    for (at, (h, latches, inside)) in l.all.iter().enumerate() {
        // Innermost: no loop before this one lies inside it.
        if l.all[..at].iter().any(|o| inside[o.0]) || f.blocks[*h].depth == 0 {
            continue;
        }
        changed |= guard(f, &l, (*h, latches, inside), &ndef, &buf, &mut after);
    }
    if changed {
        let order: Vec<usize> = (0..n).flat_map(|b| std::iter::once(b).chain(after[b].iter().copied())).collect();
        reorder(f, &order);
    }
    changed
}

fn guard(f: &mut Func, l: &Loops, (h, latches, inside): (usize, &[usize], &[bool]), ndef: &[u32], buf: &[bool], after: &mut [Vec<usize>]) -> bool {
    let &[latch] = latches else { return false };
    let mut outer = l.preds[h].iter().copied().filter(|p| !inside[*p]);
    let (Some(before), None) = (outer.next(), outer.next()) else { return false };
    let body: Vec<usize> = (0..inside.len()).filter(|b| inside[*b]).collect();
    if latch == h || !matches!(f.blocks[before].insts.last(), Some(Inst::Jmp(_))) || body.iter().map(|b| f.blocks[*b].insts.len()).sum::<usize>() > GUARD_LIMIT {
        return false;
    }
    let mut written = vec![0u32; ndef.len()];
    let mut stale = 0;
    let mut leaves = Vec::new();
    for &b in &body {
        for i in &f.blocks[b].insts {
            if let Some(d) = i.defs().0 {
                written[d as usize] += 1;
            }
            stale |= changes(i, buf);
        }
        let last = f.blocks[b].insts.last().unwrap();
        let mut out = matches!(last, Inst::Ret(..));
        last.succs(&mut |t| out |= !inside[t]);
        if out && b != h {
            leaves.push(b);
        }
    }
    // A call or raw memory may change every list; there is little to win around one.
    if stale & LISTS != 0 {
        return false;
    }
    let fixed = |v: Val| !matches!(v, Val::V(v) if written[v as usize] != 0);
    // The test: k < bound, on the way in and after every turn.
    let Some(&Inst::Br(cc, Val::V(k), bound, yes, no)) = f.blocks[h].insts.last() else { return false };
    let is_len = |v: Val| matches!(v, Val::V(v) if ndef[v as usize] == 1 && f.blocks.iter().any(|b| b.insts.iter().any(|i| matches!(i, Inst::Load(d, _, Sz::Len) if *d == v))));
    if !inside[yes] || inside[no] || !fixed(bound) || written[k as usize] != 1 || !(matches!(cc, Cc::Lt | Cc::Le) || cc == Cc::Ult && is_len(bound)) {
        return false;
    }
    // k grows at the end of a turn.
    let Some(grows) = f.blocks[latch].insts.iter().position(|i| i.defs().0 == Some(k)) else { return false };
    let mut grow = &f.blocks[latch].insts[grows];
    if let Inst::Mov(_, Val::V(t)) = grow {
        // `k + 1` computed before, for an index: k has one write, so it is the same k.
        let made = |i: &&Inst| i.defs().0 == Some(*t);
        let Some(i) = body.iter().filter(|_| ndef[*t as usize] == 1).find_map(|b| f.blocks[*b].insts.iter().find(made)) else { return false };
        grow = i;
    }
    let &Inst::Bin(BinOp::Add | BinOp::AddO(_), _, Val::V(from), step) = grow else { return false };
    if from != k || !fixed(step) || matches!(step, Val::I(c) if c <= 0 || !small(c)) {
        return false;
    }
    // The first k, when it is a constant.
    let first = match f.blocks[before].insts.iter().rev().find(|i| i.defs().0 == Some(k)) {
        Some(Inst::Mov(_, v @ Val::I(_))) => *v,
        _ => Val::V(k),
    };
    if let (Val::I(a), Val::I(b), Val::I(s)) = (first, bound, step) {
        if (b as i128 - a as i128) < 8 * s as i128 {
            return false;
        }
    }
    let always: Vec<bool> = (0..inside.len()).map(|b| b != h && inside[b] && dominates(&l.idom, b, latch) && leaves.iter().all(|x| dominates(&l.idom, b, *x))).collect();

    // They are read in the order of the program: each one leads to the next.
    let through: Vec<usize> = body.iter().copied().filter(|b| always[*b]).collect();
    if through.windows(2).any(|w| !dominates(&l.idom, w[0], w[1])) {
        return false;
    }

    let mut g = Guard { waiting: Vec::new(), steps: vec![Step::Need(cc, first, bound)], smalls: Vec::new(), tested: 0, gone: Vec::new(), nv: f.nv };
    // The flag tells that no operation on the way to the value is a checked one.
    let mut forms: Vec<(V, Form, bool)> = Vec::new();
    let mut hoisted: Vec<V> = Vec::new();
    let mut done: Vec<(Form, V)> = Vec::new();
    // Checked values whose check stays in the loop.
    let mut kept: Vec<Val> = Vec::new();
    let mut won = 0;
    for &b in body.iter().filter(|b| **b != h) {
        let end = if b == latch { grows } else { f.blocks[b].insts.len() };
        for i in 0..end {
            let form_of = |v: Val, forms: &[(V, Form, bool)], hoisted: &[V]| match v {
                Val::I(c) if small(c.saturating_abs()) => Some(Form { a: None, b: None, c }),
                Val::I(_) => None,
                Val::V(v) if v == k => Some(Form { a: Some(Val::I(1)), b: None, c: 0 }),
                Val::V(x) if written[x as usize] == 0 || hoisted.contains(&x) => Some(Form { a: None, b: Some(x), c: 0 }),
                Val::V(x) => forms.iter().find(|e| e.0 == x).map(|e| e.1),
            };
            let is_plain = |v: Val, forms: &[(V, Form, bool)]| !matches!(v, Val::V(x) if forms.iter().any(|e| e.0 == x && !e.2));
            // With a constant index the length comes first.
            let inst = match f.blocks[b].insts[i] {
                Inst::TrapIf(Cc::Ule, len, c @ Val::I(_), m, at) => Inst::TrapIf(Cc::Uge, c, len, m, at),
                ref i => i.clone(),
            };
            match inst {
                Inst::Mov(d, x) if ndef[d as usize] == 1 => {
                    if let Some(form) = form_of(x, &forms, &hoisted) {
                        let plain = is_plain(x, &forms);
                        forms.push((d, form, plain));
                    }
                }
                Inst::Bin(op, d, x, y) if ndef[d as usize] == 1 => {
                    let (Some(p), Some(q)) = (form_of(x, &forms, &hoisted), form_of(y, &forms, &hoisted)) else { continue };
                    let plain = op.checked().is_none() && is_plain(x, &forms) && is_plain(y, &forms);
                    let op = op.checked().map_or(op, |p| p.0);
                    if !matches!(op, BinOp::Add | BinOp::Sub | BinOp::Mul) {
                        continue;
                    }
                    let whole = |v: Val, q: Form| matches!(v, Val::I(c) if small(c)) || matches!(v, Val::V(v) if q == Form { a: None, b: Some(v), c: 0 });
                    let form = match op {
                        BinOp::Mul => mul_forms(p, q),
                        _ => add_forms(p, q, op == BinOp::Sub),
                    };
                    if let Some(form) = form {
                        forms.push((d, form, plain));
                    } else if whole(x, p) && whole(y, q) {
                        g.waiting.push((d, b, i));
                        forms.push((d, Form { a: None, b: Some(d), c: 0 }, true));
                    }
                }
                Inst::TrapIf(Cc::Uge, x, len, ..) => {
                    let len = match len {
                        Val::V(v) if always[b] && (written[v as usize] == 0 || hoisted.contains(&v)) => v,
                        Val::V(v) if !always[b] => {
                            if let Some(form) = form_of(x, &forms, &hoisted) {
                                if done.contains(&(form, v)) {
                                    g.gone.push((b, i));
                                    continue;
                                }
                            }
                            kept.push(x);
                            continue;
                        }
                        _ => {
                            kept.push(x);
                            continue;
                        }
                    };
                    let Some(form) = form_of(x, &forms, &hoisted).filter(|form| form.a.is_none() || !matches!(first, Val::I(c) if c < 0)) else {
                        kept.push(x);
                        continue;
                    };
                    g.gone.push((b, i));
                    won += 1;
                    if done.contains(&(form, len)) {
                        continue;
                    }
                    done.push((form, len));
                    let just_k = Form { a: Some(Val::I(1)), b: None, c: 0 };
                    if form == just_k {
                        // From the first k, which is not negative, to the bound.
                        if first == Val::V(k) {
                            g.need(Cc::Ge, first, Val::I(0));
                        }
                        if bound != Val::V(len) || cc == Cc::Le {
                            g.need(if cc == Cc::Le { Cc::Lt } else { Cc::Le }, bound, Val::V(len));
                        }
                        if let Val::V(_) = step {
                            g.small(f, step);
                        }
                        continue;
                    }
                    if let Some(b) = form.b {
                        g.small(f, Val::V(b));
                    }
                    if let Some(a) = form.a {
                        let ok = g.small(f, a) && g.small(f, first) && g.small(f, bound) && g.small(f, step);
                        if !ok {
                            g.gone.pop();
                            done.pop();
                            kept.push(x);
                            won -= 1;
                            continue;
                        }
                        if form.c < 0 {
                            let low = g.at(form, first);
                            g.need(Cc::Ge, low, Val::I(0));
                        }
                        let last = if cc == Cc::Le { bound } else { g.calc(BinOp::Add, bound, Val::I(-1)) };
                        let high = g.at(form, last);
                        g.need(Cc::Ult, high, Val::V(len));
                    } else {
                        let x = g.at(form, Val::I(0));
                        g.need(Cc::Ult, x, Val::V(len));
                    }
                }
                // A load from outside the loop, once what makes it right is settled.
                Inst::Load(d, m, sz) if ndef[d as usize] == 1 && class(sz) & (stale | REST) == 0 && always[b] => {
                    let from = |v: Val, hoisted: &[V]| match v {
                        Val::I(_) => true,
                        Val::V(v) => written[v as usize] == 0 || hoisted.contains(&v),
                    };
                    if !from(m.base, &hoisted) {
                        continue;
                    }
                    let row = element(&m, buf) || m.idx != Val::I(0);
                    let mut m = m;
                    if row {
                        // The check of the index is one of the conditions above, or was not
                        // needed. Without a check that stays in the loop, that cannot be for
                        // something that only holds inside.
                        let Some(mut form) = form_of(m.idx, &forms, &hoisted).filter(|form| form.a.is_none()) else { continue };
                        // A constant index is a part of the offset.
                        if m.disp % 8 != 0 || m.idx != Val::I(0) && m.scale != 8 {
                            continue;
                        }
                        form.c += m.disp as i64 / 8;
                        let looked = done.iter().any(|d| d.0 == form && same_list(f, d.1, m.base, ndef));
                        if !looked && !kept.is_empty() {
                            continue;
                        }
                        if let Some(b) = form.b {
                            if looked || !is_plain(m.idx, &forms) {
                                g.small(f, Val::V(b));
                            } else {
                                g.outside(f, b);
                            }
                        }
                        m = Mem { base: m.base, idx: g.at(form, Val::I(0)), scale: 8, disp: 0 };
                    }
                    g.test_smalls();
                    g.steps.push(Step::Do(Inst::Load(d, m, sz)));
                    g.gone.push((b, i));
                    hoisted.push(d);
                    won += row as usize;
                }
                _ => {}
            }
        }
    }
    if won == 0 {
        return false;
    }
    // k and what the forms are made of are small, so that no operation on them overflows.
    let known = |g: &Guard, v: Val| match v {
        Val::I(c) => small(c),
        Val::V(v) => g.smalls.contains(&v),
    };
    let counted = known(&g, bound) && known(&g, step) && (first == Val::V(k) && known(&g, first) || matches!(first, Val::I(c) if small(c)));
    let fits = |g: &Guard, form: &Form| form.a.map_or(true, |a| counted && known(g, a)) && form.b.map_or(true, |b| known(g, Val::V(b)));

    // The copy: registers that only this loop uses get new names in it.
    let mut name: Vec<V> = (0..f.nv).collect();
    let mut outside = vec![false; f.nv as usize];
    for (b, blk) in f.blocks.iter().enumerate() {
        if !inside.get(b).map_or(false, |x| *x) {
            blk.insts.iter().for_each(|i| i.uses(&mut |v| outside[v as usize] = true));
        }
    }
    for &b in &body {
        for i in &f.blocks[b].insts {
            if let Some(d) = i.defs().0 {
                if ndef[d as usize] == 1 && !outside[d as usize] {
                    name[d as usize] = g.new_reg();
                }
            }
        }
    }
    let mut to = vec![usize::MAX; f.blocks.len()];
    for (i, b) in body.iter().enumerate() {
        to[*b] = f.blocks.len() + i;
    }
    let mut sums: Vec<(V, V)> = Vec::new();
    let mut copy = Vec::new();
    for &b in &body {
        let old = &f.blocks[b];
        let mut insts = Vec::with_capacity(old.insts.len());
        for (i, inst) in old.insts.iter().enumerate() {
            if g.gone.contains(&(b, i)) {
                continue;
            }
            let mut inst = inst.clone();
            let mut last = None;
            if let Inst::Bin(op, d, x, _) = &mut inst {
                let form = forms.iter().find(|e| e.0 == *d).map(|e| e.1);
                let sum = b == latch && i == grows;
                if op.checked().is_some() && (sum && counted || form.map_or(false, |form| fits(&g, &form) && !g.waiting.iter().any(|w| w.0 == *d))) {
                    *op = op.checked().unwrap().0;
                }
                if let (BinOp::Mul, Some(Form { a: Some(Val::V(a)), b: None, c: 0 })) = (*op, form) {
                    let s = match sums.iter().find(|s| s.0 == a) {
                        Some(s) => s.1,
                        None => {
                            let s = g.new_reg();
                            sums.push((a, s));
                            s
                        }
                    };
                    last = Some(Inst::Mov(*d, Val::V(s)));
                } else if sum {
                    debug_assert!(*x == Val::V(k));
                }
            }
            let mut inst = last.unwrap_or(inst);
            inst.regs_mut(&mut |v| {
                if (*v as usize) < name.len() {
                    *v = name[*v as usize]
                }
            });
            inst.succs_mut(&mut |t| {
                if inside[*t] {
                    *t = to[*t]
                }
            });
            insts.push(inst);
        }
        copy.push(Block { insts, depth: old.depth, cold: old.cold });
    }
    g.test_smalls();
    let at = copy.len() - 1 - body.iter().rev().position(|b| *b == latch).unwrap();
    for (a, s) in sums {
        g.steps.push(Step::Do(Inst::Bin(BinOp::Mul, s, first, Val::V(a))));
        let by = g.calc(BinOp::Mul, Val::V(a), step);
        let end = copy[at].insts.len() - 1;
        copy[at].insts.insert(end, Inst::Bin(BinOp::Add, s, Val::V(s), by));
    }
    let start = f.blocks.len();
    f.blocks.extend(copy);
    // The steps, a block for each condition.
    let looks = f.blocks.len();
    let depth = f.blocks[before].depth;
    let mut cur = Vec::new();
    for s in g.steps {
        match s {
            Step::Do(mut i) => {
                i.regs_mut(&mut |v| {
                    if (*v as usize) < name.len() {
                        *v = name[*v as usize]
                    }
                });
                cur.push(i);
            }
            Step::Need(cc, a, b) => {
                let new = |v: Val| match v {
                    Val::V(v) if (v as usize) < name.len() => Val::V(name[v as usize]),
                    v => v,
                };
                let next = f.blocks.len() + 1;
                cur.push(Inst::Br(cc, new(a), new(b), next, h));
                f.blocks.push(Block { insts: std::mem::take(&mut cur), depth, cold: false });
            }
        }
    }
    cur.push(Inst::Jmp(if f.blocks[h].insts.len() == 1 { to[yes] } else { to[h] }));
    f.blocks.push(Block { insts: cur, depth, cold: false });
    let end = f.blocks.len();
    *f.blocks[before].insts.last_mut().unwrap() = Inst::Jmp(looks);
    f.nv = g.nv;
    // The original loop, behind the copy. Its depth tells that it has one, and lets the copy
    // have the registers.
    for &b in &body {
        f.blocks[b].depth = 0;
    }
    after[before].extend((looks..end).chain(start..looks));
    true
}

/// True when these registers are the length and the element address of the same list.
fn same_list(f: &Func, len: V, buf: Val, ndef: &[u32]) -> bool {
    let from = |v: V, want: Sz| {
        let mut loads = f.blocks.iter().flat_map(|b| &b.insts).filter_map(|i| match i {
            Inst::Load(d, m, sz) if *d == v && *sz == want && ndef[v as usize] == 1 => Some(m.base),
            _ => None,
        });
        loads.next()
    };
    let Val::V(buf) = buf else { return false };
    let list = from(len, Sz::Len);
    list.is_some() && list == from(buf, Sz::Buf)
}

/// Puts the blocks in this order.
fn reorder(f: &mut Func, order: &[usize]) {
    let mut map = vec![usize::MAX; f.blocks.len()];
    for (new, old) in order.iter().enumerate() {
        map[*old] = new;
    }
    f.blocks = order.iter().map(|b| std::mem::take(&mut f.blocks[*b])).collect();
    for blk in &mut f.blocks {
        blk.insts.last_mut().unwrap().succs_mut(&mut |t| *t = map[*t]);
    }
}

// ---- overflow and bounds checks that the values prove unnecessary ----

/// The values a register may hold, both ends included.
#[derive(Clone, Copy, PartialEq, Debug)]
pub struct Rng {
    pub lo: i64,
    pub hi: i64,
}

const FULL: Rng = Rng { lo: i64::MIN, hi: i64::MAX };

impl Rng {
    fn of(lo: i128, hi: i128) -> Option<Rng> {
        if lo >= i64::MIN as i128 && hi <= i64::MAX as i128 {
            Some(Rng { lo: lo as i64, hi: hi as i64 })
        } else {
            None
        }
    }
    fn union(self, o: Rng) -> Rng {
        Rng { lo: self.lo.min(o.lo), hi: self.hi.max(o.hi) }
    }
    fn meet(self, o: Rng) -> Rng {
        // An empty meet means the code cannot run: any answer is right.
        let lo = self.lo.max(o.lo);
        Rng { lo, hi: self.hi.min(o.hi).max(lo) }
    }
}

fn signed(cc: Cc) -> bool {
    !matches!(cc, Cc::Ult | Cc::Ule | Cc::Ugt | Cc::Uge)
}

/// What a signed comparison gives when the ranges of its sides settle it.
fn settled(cc: Cc, a: Rng, b: Rng) -> Option<bool> {
    let pick = |yes: bool, no: bool| if yes { Some(true) } else if no { Some(false) } else { None };
    match cc {
        Cc::Eq => pick(a.lo == a.hi && b.lo == b.hi && a.lo == b.lo, a.hi < b.lo || b.hi < a.lo),
        Cc::Lt => pick(a.hi < b.lo, a.lo >= b.hi),
        Cc::Le => pick(a.hi <= b.lo, a.lo > b.hi),
        Cc::Ne | Cc::Ge | Cc::Gt => settled(cc.negate(), a, b).map(|v| !v),
        _ => None,
    }
}

/// Exact bounds of `a op b` for + - *, which may not fit in 64 bits.
fn arith_bounds(op: BinOp, a: Rng, b: Rng) -> (i128, i128) {
    let (al, ah, bl, bh) = (a.lo as i128, a.hi as i128, b.lo as i128, b.hi as i128);
    match op {
        BinOp::Add => (al + bl, ah + bh),
        BinOp::Sub => (al - bh, ah - bl),
        _ => {
            let p = [al * bl, al * bh, ah * bl, ah * bh];
            (*p.iter().min().unwrap(), *p.iter().max().unwrap())
        }
    }
}

struct Ranges<'f> {
    f: &'f Func,
    preds: Vec<Vec<usize>>,
    idom: Vec<usize>,
    /// Where each register is written: (block, index); parameters at (0, -1).
    defs: Vec<Vec<(usize, i64)>>,
    /// Range of each register from its writes alone, valid everywhere.
    base: Vec<Option<Rng>>,
    busy: Vec<bool>,
    /// Work left for the path searches, so that huge functions stay fast to compile.
    budget: usize,
    /// Nesting of `at` and `base_of`, kept small for the compiler's own stack.
    depth: u32,
}

impl<'f> Ranges<'f> {
    fn val(&mut self, v: Val) -> Rng {
        match v {
            Val::I(c) => Rng { lo: c, hi: c },
            Val::V(x) => self.base_of(x),
        }
    }

    fn base_of(&mut self, x: V) -> Rng {
        if let Some(r) = self.base[x as usize] {
            return r;
        }
        if self.busy[x as usize] {
            return FULL;
        }
        self.busy[x as usize] = true;
        let defs = self.defs[x as usize].clone();
        // A register that only grows from its other writes by checked additions of a
        // constant (a loop counter) keeps the lowest of them as lower bound, and the
        // reverse for one that only shrinks.
        let mut up = false;
        let mut down = false;
        let mut r: Option<Rng> = None;
        for (b, k) in defs {
            if k < 0 {
                r = Some(FULL);
                break;
            }
            let f = self.f;
            let inst = &f.blocks[b].insts[k as usize];
            let k = k as usize;
            if let Inst::Bin(BinOp::AddO(_), _, Val::V(s), Val::I(c)) = inst {
                if *s == x {
                    if *c >= 0 {
                        up = true;
                    } else {
                        down = true;
                    }
                    continue;
                }
            }
            let one = self.eval(inst, b, k);
            r = Some(r.map_or(one, |r| r.union(one)));
        }
        let mut r = r.unwrap_or(FULL);
        if up && down {
            r = FULL;
        } else if up {
            r.hi = i64::MAX;
        } else if down {
            r.lo = i64::MIN;
        }
        self.busy[x as usize] = false;
        self.base[x as usize] = Some(r);
        r
    }

    /// Range of the result of instruction `k` of block `b` from the ranges of its operands
    /// there.
    fn eval(&mut self, inst: &Inst, b: usize, k: usize) -> Rng {
        match inst {
            Inst::Mov(_, v) => self.at(*v, b, k),
            Inst::Load(_, _, Sz::B1) => Rng { lo: 0, hi: 255 },
            Inst::Load(_, _, Sz::Len) => Rng { lo: 0, hi: 1 << 48 },
            Inst::Load(_, _, Sz::D4) | Inst::Un(UnOp::Sext32, ..) => Rng { lo: i32::MIN as i64, hi: i32::MAX as i64 },
            Inst::Un(UnOp::Not, _, a) => {
                let a = self.at(*a, b, k);
                if a.lo >= 0 && a.hi <= 1 {
                    Rng { lo: 0, hi: 1 }
                } else {
                    FULL
                }
            }
            Inst::Un(UnOp::Neg, _, a) => {
                let a = self.at(*a, b, k);
                if a.lo > i64::MIN {
                    Rng { lo: -a.hi, hi: -a.lo }
                } else {
                    FULL
                }
            }
            Inst::Bin(op, _, x, y) => {
                let (ra, rb) = (self.at(*x, b, k), self.at(*y, b, k));
                let konst = if rb.lo == rb.hi { Some(rb.lo) } else { None };
                match *op {
                    BinOp::Add | BinOp::Sub | BinOp::Mul => {
                        let (lo, hi) = arith_bounds(*op, ra, rb);
                        Rng::of(lo, hi).unwrap_or(FULL)
                    }
                    // A checked result that would not fit stops the program.
                    BinOp::AddO(_) | BinOp::SubO(_) | BinOp::MulO(_) => {
                        let (lo, hi) = arith_bounds(op.checked().unwrap().0, ra, rb);
                        Rng { lo: lo.max(i64::MIN as i128) as i64, hi: hi.min(i64::MAX as i128) as i64 }
                    }
                    BinOp::And => {
                        if ra.lo >= 0 && rb.lo >= 0 {
                            Rng { lo: 0, hi: ra.hi.min(rb.hi) }
                        } else if ra.lo >= 0 {
                            Rng { lo: 0, hi: ra.hi }
                        } else if rb.lo >= 0 {
                            Rng { lo: 0, hi: rb.hi }
                        } else {
                            FULL
                        }
                    }
                    BinOp::Or | BinOp::Xor if ra.lo >= 0 && rb.lo >= 0 => {
                        let m = ra.hi.max(rb.hi) as u64;
                        let top = if m == 0 { 0 } else { u64::MAX >> m.leading_zeros() };
                        Rng { lo: 0, hi: top as i64 }
                    }
                    BinOp::Shr => match konst {
                        Some(k) if (1..=63).contains(&k) => {
                            if ra.lo >= 0 {
                                Rng { lo: ra.lo >> k, hi: ra.hi >> k }
                            } else {
                                Rng { lo: 0, hi: (u64::MAX >> k) as i64 }
                            }
                        }
                        _ => FULL,
                    },
                    BinOp::Sar => match konst {
                        Some(k) if (0..=63).contains(&k) => Rng { lo: ra.lo >> k, hi: ra.hi >> k },
                        _ => FULL,
                    },
                    BinOp::Shl => match konst {
                        Some(k) if (0..=62).contains(&k) => Rng::of((ra.lo as i128) << k, (ra.hi as i128) << k).unwrap_or(FULL),
                        _ => FULL,
                    },
                    BinOp::Div => match konst {
                        Some(c) if c > 0 => Rng { lo: ra.lo / c, hi: ra.hi / c },
                        _ => FULL,
                    },
                    BinOp::Rem => match konst {
                        Some(c) if c != 0 && c != i64::MIN => {
                            let m = c.abs() - 1;
                            if ra.lo >= 0 {
                                Rng { lo: 0, hi: m.min(ra.hi) }
                            } else if ra.hi <= 0 {
                                Rng { lo: -m, hi: 0 }
                            } else {
                                Rng { lo: -m, hi: m }
                            }
                        }
                        _ => FULL,
                    },
                    BinOp::Set(_) | BinOp::FSet(_) => Rng { lo: 0, hi: 1 },
                    BinOp::Min => Rng { lo: ra.lo.min(rb.lo), hi: ra.hi.min(rb.hi) },
                    BinOp::Max => Rng { lo: ra.lo.max(rb.lo), hi: ra.hi.max(rb.hi) },
                    BinOp::Rol32 => Rng { lo: 0, hi: u32::MAX as i64 },
                    _ => FULL,
                }
            }
            _ => FULL,
        }
    }

    fn writes(&self, x: V, b: usize) -> bool {
        self.defs[x as usize].iter().any(|d| d.0 == b && d.1 >= 0)
    }

    /// True when no write of `x` lies on a path from the entry of `t` to instruction `k` of
    /// block `b` that does not enter `t` again: the value tested on the edge into `t` is
    /// then still the value read there.
    fn unchanged(&mut self, x: V, t: usize, b: usize, k: usize) -> bool {
        if self.defs[x as usize].iter().any(|d| d.0 == b && d.1 >= 0 && (d.1 as usize) < k) {
            return false;
        }
        if t == b {
            return true;
        }
        let mut seen = vec![false; self.f.blocks.len()];
        let mut work: Vec<usize> = self.preds[b].clone();
        while let Some(q) = work.pop() {
            if std::mem::replace(&mut seen[q], true) {
                continue;
            }
            if self.budget == 0 {
                return false;
            }
            self.budget -= 1;
            if self.writes(x, q) {
                return false;
            }
            if q == t {
                continue;
            }
            if q == 0 {
                return false;
            }
            work.extend(self.preds[q].iter().copied());
        }
        true
    }

    /// Range of `v` where instruction `k` of block `b` reads it: what its writes allow,
    /// narrowed by the tests on the way there.
    fn at(&mut self, v: Val, b: usize, k: usize) -> Rng {
        let Val::V(x) = v else { return self.val(v) };
        if self.depth > 48 {
            return FULL;
        }
        self.depth += 1;
        let r = self.at_inner(x, b, k);
        self.depth -= 1;
        r
    }

    fn at_inner(&mut self, x: V, b: usize, k: usize) -> Rng {
        let mut r = self.base_of(x);
        let mut t = b;
        for _ in 0..32 {
            if self.preds[t].len() == 1 {
                let p = self.preds[t][0];
                if let Some(Inst::Br(cc, a, c, yes, no)) = self.f.blocks[p].insts.last() {
                    let (cc, a, c, yes, no) = (*cc, *a, *c, *yes, *no);
                    let fact = if yes == no {
                        None
                    } else {
                        let cc = if yes == t { cc } else { cc.negate() };
                        if a == Val::V(x) {
                            Some((cc, c))
                        } else if c == Val::V(x) {
                            Some((cc.swap(), a))
                        } else {
                            None
                        }
                    };
                    if let Some((cc, other)) = fact {
                        if self.unchanged(x, t, b, k) {
                            let o = self.val(other);
                            let narrow = match cc {
                                Cc::Lt if o.hi > i64::MIN => Rng { lo: i64::MIN, hi: o.hi - 1 },
                                Cc::Le => Rng { lo: i64::MIN, hi: o.hi },
                                Cc::Gt if o.lo < i64::MAX => Rng { lo: o.lo + 1, hi: i64::MAX },
                                Cc::Ge => Rng { lo: o.lo, hi: i64::MAX },
                                Cc::Eq => o,
                                Cc::Ult if o.lo >= 0 && o.hi > 0 => Rng { lo: 0, hi: o.hi - 1 },
                                Cc::Ule if o.lo >= 0 => Rng { lo: 0, hi: o.hi },
                                _ => FULL,
                            };
                            r = r.meet(narrow);
                        }
                    }
                }
            }
            if t == 0 || self.idom[t] == t {
                break;
            }
            t = self.idom[t];
        }
        r
    }
}

impl<'f> Ranges<'f> {
    fn dominates(&self, a: usize, mut b: usize) -> bool {
        loop {
            if a == b {
                return true;
            }
            if self.idom[b] == b {
                return false;
            }
            b = self.idom[b];
        }
    }

    /// True when `x + off < len` for the value `x` has at instruction `k` of block `b`. The
    /// register `len` is written once, and that write comes before every place looked at, so
    /// it means the same value in all of them.
    fn below(&mut self, x: Val, off: i64, len: V, b: usize, k: usize, fuel: u32) -> bool {
        if off.abs() > 1 << 32 || self.budget == 0 || fuel == 0 {
            return false;
        }
        self.budget -= 1;
        let (lb, lk) = self.defs[len as usize][0];
        if !(if lb == b { lk < k as i64 } else { self.dominates(lb, b) }) {
            return false;
        }
        if x == Val::V(len) {
            return off < 0;
        }
        let (r, l) = (self.at(x, b, k), self.at(Val::V(len), b, k));
        if r.hi as i128 + (off as i128) < l.lo as i128 {
            return true;
        }
        let Val::V(v) = x else { return false };
        // Through the one place that computes it.
        if let [(db, dk)] = self.defs[v as usize][..] {
            if dk >= 0 {
                let f = self.f;
                let dk = dk as usize;
                match &f.blocks[db].insts[dk] {
                    Inst::Mov(_, s) => {
                        if self.below(*s, off, len, db, dk, fuel - 1) {
                            return true;
                        }
                    }
                    Inst::Bin(op, _, s, c) => {
                        let plain = op.checked().map_or(*op, |p| p.0);
                        let (rs, rc) = (self.at(*s, db, dk), self.at(*c, db, dk));
                        let next = match plain {
                            BinOp::Add if rc.lo == rc.hi => off.checked_add(rc.lo),
                            BinOp::Add if rs.lo == rs.hi => None,
                            BinOp::Sub if rc.lo == rc.hi => off.checked_sub(rc.lo),
                            // Taking away something that is not negative.
                            BinOp::Sub if rc.lo >= 0 => Some(off),
                            BinOp::Sar | BinOp::Shr | BinOp::Div if rs.lo >= 0 && rc.lo == rc.hi && (1..63).contains(&rc.lo) => Some(off),
                            _ => None,
                        };
                        // A plain operation must not wrap around.
                        let exact = op.checked().is_some() || !matches!(plain, BinOp::Add | BinOp::Sub) || {
                            let (lo, hi) = arith_bounds(plain, rs, rc);
                            Rng::of(lo, hi).is_some()
                        };
                        if let Some(o) = next.filter(|_| exact) {
                            if self.below(*s, o, len, db, dk, fuel - 1) {
                                return true;
                            }
                        }
                    }
                    _ => {}
                }
            }
        }
        // Through the tests on the way here.
        let mut t = b;
        for _ in 0..32 {
            let end = if t == b { k } else { self.f.blocks[t].insts.len() };
            for j in (0..end).rev() {
                let Inst::TrapIf(Cc::Uge, a, c, ..) = self.f.blocks[t].insts[j] else { continue };
                if a != x || c == x {
                    continue;
                }
                let kept = if t == b {
                    !self.defs[v as usize].iter().any(|d| d.0 == b && d.1 > j as i64 && d.1 < k as i64)
                } else {
                    !self.writes(v, t) && self.unchanged(v, t, b, k)
                };
                if kept && self.at(c, t, j).lo >= 0 && self.below(c, off - 1, len, t, j, fuel - 1) {
                    return true;
                }
            }
            if self.preds[t].len() == 1 {
                let p = self.preds[t][0];
                let last = self.f.blocks[p].insts.len() - 1;
                if let Inst::Br(cc, a, c, yes, no) = self.f.blocks[p].insts[last] {
                    let cc = if yes == t { cc } else { cc.negate() };
                    let fact = if yes == no {
                        None
                    } else if a == x {
                        Some((cc, c))
                    } else if c == x {
                        Some((cc.swap(), a))
                    } else {
                        None
                    };
                    if let Some((cc, other)) = fact {
                        let next = match cc {
                            Cc::Lt => Some(off - 1),
                            Cc::Le | Cc::Eq => Some(off),
                            Cc::Ult if self.at(other, p, last).lo >= 0 => Some(off - 1),
                            Cc::Ule if self.at(other, p, last).lo >= 0 => Some(off),
                            _ => None,
                        };
                        if let Some(o) = next {
                            if self.unchanged(v, t, b, k) && self.below(other, o, len, p, last, fuel - 1) {
                                return true;
                            }
                        }
                    }
                }
            }
            if t == 0 || self.idom[t] == t {
                break;
            }
            t = self.idom[t];
        }
        false
    }
}

/// Immediate dominator of each reachable block (Cooper, Harvey and Kennedy). The entry is its
/// own, and so is a block that cannot be reached.
fn dominators(f: &Func, preds: &[Vec<usize>]) -> Vec<usize> {
    let n = f.blocks.len();
    let mut order = Vec::with_capacity(n);
    let mut seen = vec![false; n];
    let mut stack = vec![(0usize, 0usize)];
    seen[0] = true;
    while let Some((b, i)) = stack.pop() {
        let mut succs = Vec::new();
        f.blocks[b].insts.last().unwrap().succs(&mut |t| succs.push(t));
        if i < succs.len() {
            stack.push((b, i + 1));
            let t = succs[i];
            if !seen[t] {
                seen[t] = true;
                stack.push((t, 0));
            }
        } else {
            order.push(b);
        }
    }
    order.reverse();
    let mut rpo = vec![usize::MAX; n];
    for (i, b) in order.iter().enumerate() {
        rpo[*b] = i;
    }
    let mut idom = vec![usize::MAX; n];
    idom[0] = 0;
    let mut changed = true;
    while changed {
        changed = false;
        for &b in order.iter().skip(1) {
            let mut new = usize::MAX;
            for &p in &preds[b] {
                if idom[p] == usize::MAX {
                    continue;
                }
                if new == usize::MAX {
                    new = p;
                    continue;
                }
                let (mut x, mut y) = (p, new);
                while x != y {
                    while rpo[x] > rpo[y] {
                        x = idom[x];
                    }
                    while rpo[y] > rpo[x] {
                        y = idom[y];
                    }
                }
                new = x;
            }
            if new != usize::MAX && idom[b] != new {
                idom[b] = new;
                changed = true;
            }
        }
    }
    for (b, d) in idom.iter_mut().enumerate() {
        if *d == usize::MAX {
            *d = b;
        }
    }
    idom
}

/// A division or remainder by a power of two, at least 2: what the range pass can turn into
/// a shift or a mask when the left side is never negative.
fn pow2_div(i: &Inst) -> bool {
    matches!(i, Inst::Bin(BinOp::Div | BinOp::Rem, _, _, Val::I(c)) if *c >= 2 && c & (c - 1) == 0)
}

/// Turns checked `+ - *` into plain ones where the operands cannot make the result overflow:
/// constants, values that come from bytes, masks, shifts and remainders, loop counters, and
/// values bounded by the test of the loop or `if` they sit under, such as `i + 1` below
/// `while i < n`. A value that is never negative is also divided by a power of two with one
/// shift, and its remainder taken with one mask, instead of the five instructions that round
/// a negative value toward zero. The tests of a divisor for 0 and for -1 go away when its range
/// has neither.
pub fn ranges(f: &mut Func) -> bool {
    if !f.blocks.iter().any(|b| b.insts.iter().any(|i| pow2_div(i) || matches!(i, Inst::TrapIf(..)) || matches!(i, Inst::Bin(op, ..) if op.checked().is_some()))) {
        return false;
    }
    let n = f.blocks.len();
    let mut preds = vec![Vec::new(); n];
    for (b, blk) in f.blocks.iter().enumerate() {
        blk.insts.last().unwrap().succs(&mut |t| preds[t].push(b));
    }
    let idom = dominators(f, &preds);
    let mut defs = vec![Vec::new(); f.nv as usize];
    for p in &f.params {
        defs[*p as usize].push((0, -1));
    }
    for (b, blk) in f.blocks.iter().enumerate() {
        for (k, inst) in blk.insts.iter().enumerate() {
            let (d, e) = inst.defs();
            for d in [d, e].into_iter().flatten() {
                defs[d as usize].push((b, k as i64));
            }
        }
    }
    let nv = f.nv as usize;
    let mut plain = Vec::new();
    let mut shifts = Vec::new();
    let mut inside = Vec::new();
    let mut jumps = Vec::new();
    {
        let mut rs = Ranges { f, preds, idom, defs, base: vec![None; nv], busy: vec![false; nv], budget: 200_000, depth: 0 };
        for b in 0..n {
            for k in 0..rs.f.blocks[b].insts.len() {
                if let Inst::TrapIf(Cc::Uge, a, Val::V(len), ..) = rs.f.blocks[b].insts[k] {
                    if rs.defs[len as usize].len() == 1 && rs.at(a, b, k).lo >= 0 && rs.below(a, 0, len, b, k, 8) {
                        inside.push((b, k));
                    }
                    continue;
                }
                if let Inst::TrapIf(cc, a, c @ Val::I(_), ..) = rs.f.blocks[b].insts[k] {
                    if !signed(cc) {
                        continue;
                    }
                    let r = rs.at(a, b, k);
                    let c = rs.val(c);
                    if settled(cc, r, c) == Some(false) {
                        inside.push((b, k));
                    }
                    continue;
                }
                if let Inst::Br(cc, a, c @ Val::I(_), yes, no) = rs.f.blocks[b].insts[k] {
                    if !signed(cc) {
                        continue;
                    }
                    let r = rs.at(a, b, k);
                    let c = rs.val(c);
                    if let Some(v) = settled(cc, r, c) {
                        jumps.push((b, k, if v { yes } else { no }));
                    }
                    continue;
                }
                let Inst::Bin(op, _, a, c) = rs.f.blocks[b].insts[k] else { continue };
                if pow2_div(&rs.f.blocks[b].insts[k]) {
                    if rs.at(a, b, k).lo >= 0 {
                        shifts.push((b, k));
                    }
                    continue;
                }
                let Some((p, _)) = op.checked() else { continue };
                let (ra, rc) = (rs.at(a, b, k), rs.at(c, b, k));
                let (lo, hi) = arith_bounds(p, ra, rc);
                if Rng::of(lo, hi).is_some() {
                    plain.push((b, k, p));
                }
            }
        }
    }
    for (b, k, p) in &plain {
        if let Inst::Bin(op, ..) = &mut f.blocks[*b].insts[*k] {
            *op = *p;
        }
    }
    for (b, k) in &shifts {
        if let Inst::Bin(op, _, _, c) = &mut f.blocks[*b].insts[*k] {
            let Val::I(d) = *c else { continue };
            if *op == BinOp::Div {
                *op = BinOp::Shr;
                *c = Val::I(d.trailing_zeros() as i64);
            } else {
                *op = BinOp::And;
                *c = Val::I(d - 1);
            }
        }
    }
    for (b, k, to) in &jumps {
        f.blocks[*b].insts[*k] = Inst::Jmp(*to);
    }
    for (b, k) in inside.iter().rev() {
        f.blocks[*b].insts.remove(*k);
    }
    if !jumps.is_empty() {
        cleanup(f);
    }
    !plain.is_empty() || !shifts.is_empty() || !inside.is_empty() || !jumps.is_empty()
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
            let Inst::Call { dst, err, f: Callee::Func(c), args, .. } = inst else { unreachable!() };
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
    fn overflow_checks_go_where_the_values_fit() {
        // i = 0; while i < n { i = i + 1; x = b * 3; y = n + 1 }, with b a byte and n a parameter.
        let mut f = func(
            vec![0],
            5,
            vec![
                vec![Inst::Mov(1, Val::I(0)), Inst::Jmp(2)],
                vec![
                    Inst::Bin(BinOp::AddO(0), 1, Val::V(1), Val::I(1)),
                    Inst::Load(2, Mem::at(Val::V(0), 0), Sz::B1),
                    Inst::Bin(BinOp::MulO(0), 3, Val::V(2), Val::I(3)),
                    Inst::Bin(BinOp::AddO(0), 4, Val::V(0), Val::I(1)),
                    Inst::Jmp(2),
                ],
                vec![Inst::Br(Cc::Lt, Val::V(1), Val::V(0), 1, 3)],
                vec![Inst::Ret(None, None)],
            ],
        );
        assert!(ranges(&mut f));
        let ops: Vec<BinOp> = f.blocks[1].insts.iter().filter_map(|i| if let Inst::Bin(op, ..) = i { Some(*op) } else { None }).collect();
        assert_eq!(ops, vec![BinOp::Add, BinOp::Mul, BinOp::AddO(0)]);
        // A second write of i inside the loop, after the test, keeps the check.
        let mut g = func(
            vec![0],
            2,
            vec![
                vec![Inst::Mov(1, Val::I(0)), Inst::Jmp(2)],
                vec![Inst::Mov(1, Val::V(0)), Inst::Bin(BinOp::AddO(0), 1, Val::V(1), Val::I(1)), Inst::Jmp(2)],
                vec![Inst::Br(Cc::Lt, Val::V(1), Val::V(0), 1, 3)],
                vec![Inst::Ret(None, None)],
            ],
        );
        assert!(!ranges(&mut g));
        assert_eq!(eval_bin(BinOp::AddO(0), i64::MAX, 1), None);
        assert_eq!(eval_bin(BinOp::MulO(0), 1 << 31, 1 << 31), Some(1 << 62));
    }

    #[test]
    fn a_value_that_is_never_negative_divides_by_a_shift() {
        // b is a byte, n a parameter: b / 8, b % 8 and n % 8; then n % 8 under `if n >= 0`.
        let mut f = func(
            vec![0],
            6,
            vec![
                vec![
                    Inst::Load(1, Mem::at(Val::V(0), 0), Sz::B1),
                    Inst::Bin(BinOp::Div, 2, Val::V(1), Val::I(8)),
                    Inst::Bin(BinOp::Rem, 3, Val::V(1), Val::I(8)),
                    Inst::Bin(BinOp::Rem, 4, Val::V(0), Val::I(8)),
                    Inst::Br(Cc::Ge, Val::V(0), Val::I(0), 1, 2),
                ],
                vec![Inst::Bin(BinOp::Rem, 5, Val::V(0), Val::I(8)), Inst::Bin(BinOp::Div, 5, Val::V(0), Val::I(6)), Inst::Jmp(2)],
                vec![Inst::Ret(None, None)],
            ],
        );
        assert!(ranges(&mut f));
        let ops = |f: &Func, b: usize| -> Vec<(BinOp, Val)> { f.blocks[b].insts.iter().filter_map(|i| if let Inst::Bin(op, _, _, c) = i { Some((*op, *c)) } else { None }).collect() };
        assert_eq!(ops(&f, 0), vec![(BinOp::Shr, Val::I(3)), (BinOp::And, Val::I(7)), (BinOp::Rem, Val::I(8))]);
        assert_eq!(ops(&f, 1), vec![(BinOp::And, Val::I(7)), (BinOp::Div, Val::I(6))]);
    }

    /// for i in 0..n { [between]; if i >= len(xs) stop; t = t + xs[i] }, with xs and n parameters.
    fn sum_loop(between: Option<Inst>) -> Func {
        let xs = Val::V(0);
        let mut body = vec![Inst::TrapIf(Cc::Uge, Val::V(4), Val::V(2), 0, 0), Inst::Load(5, Mem { base: Val::V(3), idx: Val::V(4), scale: 8, disp: 0 }, Sz::Q8)];
        body.extend(between);
        body.extend([Inst::Bin(BinOp::AddO(1), 6, Val::V(6), Val::V(5)), Inst::Bin(BinOp::Add, 4, Val::V(4), Val::I(1)), Inst::Jmp(2)]);
        let mut f = func(
            vec![0, 1],
            7,
            vec![
                vec![Inst::Load(2, Mem::at(xs, 0), Sz::Len), Inst::Load(3, Mem::at(xs, 16), Sz::Buf), Inst::Mov(4, Val::I(0)), Inst::Mov(6, Val::I(0)), Inst::Jmp(2)],
                body,
                vec![Inst::Br(Cc::Lt, Val::V(4), Val::V(1), 1, 3)],
                vec![Inst::Ret(Some(Val::V(6)), None)],
            ],
        );
        f.blocks[1].depth = 1;
        f.blocks[2].depth = 1;
        f
    }

    #[test]
    fn one_look_before_a_loop_replaces_its_checks() {
        let checks = |f: &Func| -> Vec<(u32, bool)> {
            let looped = |b: &&Block| b.insts.iter().any(|i| matches!(i, Inst::Load(_, _, Sz::Q8)));
            f.blocks.iter().filter(looped).map(|b| (b.depth, b.insts.iter().any(|i| matches!(i, Inst::TrapIf(..))))).collect()
        };
        let mut f = sum_loop(None);
        assert!(guards(&mut f));
        // The copy has no check, and the original behind it is as it was.
        assert_eq!(checks(&f), vec![(1, false), (0, true)]);
        assert!(f.blocks.iter().any(|b| matches!(b.insts.last(), Some(Inst::Br(Cc::Le, Val::V(1), Val::V(2), _, _)))));
        // The sum may still overflow.
        assert_eq!(f.blocks.iter().flat_map(|b| &b.insts).filter(|i| matches!(i, Inst::Bin(BinOp::AddO(1), ..))).count(), 2);
        assert!(!guards(&mut f));
        // A call or a store to raw memory may change the length.
        assert!(!guards(&mut sum_loop(Some(Inst::Call { dst: None, err: None, f: Callee::Func(0), args: vec![], at: 0 }))));
        assert!(!guards(&mut sum_loop(Some(Inst::Store(Mem::at(Val::V(0), 0), Val::I(0), Sz::Q8)))));
        // So does a second write of the counter.
        assert!(!guards(&mut sum_loop(Some(Inst::Bin(BinOp::AddO(0), 4, Val::V(4), Val::I(1))))));
    }

    #[test]
    fn values_are_chosen_without_a_jump() {
        // if v0 cc v1 { arm }; ret v1
        let one = |cc: Cc, arm: Vec<Inst>| {
            let mut f = func(vec![0, 1], 3, vec![vec![Inst::Br(cc, Val::V(0), Val::V(1), 1, 2)], arm, vec![Inst::Ret(Some(Val::V(1)), None)]]);
            f.blocks[0].depth = 1;
            select(&mut f);
            f.blocks[0].insts.clone()
        };
        let set = |d: V, v: Val| vec![Inst::Mov(d, v), Inst::Jmp(2)];
        let made = |op: BinOp, d: V| vec![Inst::Bin(op, d, Val::V(0), Val::V(1)), Inst::Jmp(2)];
        assert_eq!(one(Cc::Lt, set(1, Val::V(0))), made(BinOp::Min, 1));
        assert_eq!(one(Cc::Ge, set(1, Val::V(0))), made(BinOp::Max, 1));
        assert_eq!(one(Cc::Lt, set(0, Val::V(1))), made(BinOp::Max, 0));
        // The other way: if v0 cc v1 { } else { arm }
        let other = |cc: Cc, arm: Vec<Inst>| {
            let mut f = func(vec![0, 1], 3, vec![vec![Inst::Br(cc, Val::V(0), Val::V(1), 2, 1)], arm, vec![Inst::Ret(Some(Val::V(1)), None)]]);
            f.blocks[0].depth = 1;
            select(&mut f);
            f.blocks[0].insts.clone()
        };
        assert_eq!(other(Cc::Lt, set(1, Val::V(0))), made(BinOp::Max, 1));
        assert_eq!(other(Cc::Lt, set(0, Val::V(1))), made(BinOp::Min, 0));
        let less = other(Cc::Ult, vec![Inst::Bin(BinOp::AddO(7), 1, Val::V(1), Val::I(-1)), Inst::Jmp(2)]);
        assert_eq!(less[..2], [Inst::Bin(BinOp::Set(Cc::Uge), 3, Val::V(0), Val::V(1)), Inst::Bin(BinOp::SubO(7), 1, Val::V(1), Val::V(3))]);
        // Not an order of signed values, not one of the two, and more than one instruction.
        assert_eq!(one(Cc::Ult, set(1, Val::V(0))).len(), 1);
        assert_eq!(one(Cc::Lt, set(1, Val::V(2))).len(), 1);
        assert_eq!(one(Cc::Lt, vec![Inst::Mov(1, Val::V(0)), Inst::Mov(2, Val::V(0)), Inst::Jmp(2)]).len(), 1);
        // if v0 == v1 { v1 += 1 }: the sum keeps its check.
        let count = one(Cc::Eq, vec![Inst::Bin(BinOp::AddO(7), 1, Val::V(1), Val::I(1)), Inst::Jmp(2)]);
        assert_eq!(count[..2], [Inst::Bin(BinOp::Set(Cc::Eq), 3, Val::V(0), Val::V(1)), Inst::Bin(BinOp::AddO(7), 1, Val::V(1), Val::V(3))]);
        assert_eq!(eval_bin(BinOp::Min, i64::MIN, 1), Some(i64::MIN));
        assert_eq!(eval_bin(BinOp::Max, i64::MIN, 1), Some(1));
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
        let call = Inst::Call { dst: None, err: None, f: Callee::Func(0), args: vec![], at: 0 };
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
        let caller = func(vec![0], 2, vec![vec![Inst::Call { dst: Some(1), err: None, f: Callee::Func(0), args: vec![Val::V(0), Val::I(3)], at: 0 }, Inst::Ret(Some(Val::V(1)), None)]]);
        let mut funcs = vec![Some(callee), Some(caller)];
        run(&mut funcs, &Opts::all());
        let f = funcs[1].as_ref().unwrap();
        assert!(!f.blocks.iter().any(|b| b.insts.iter().any(|i| matches!(i, Inst::Call { .. }))));
        // What is left of the test is the smaller value.
        assert_eq!(f.blocks[0].insts[0], Inst::Bin(BinOp::Min, 1, Val::V(0), Val::I(3)));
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
