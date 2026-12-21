//! Register allocation by linear scan over live intervals.
//!
//! Each virtual register gets one interval, from its first definition to its last
//! use, widened over every block where it is live. An interval gets one home for
//! its whole life: a machine register or a stack slot. Values that are live across
//! a call can only use callee-saved registers; the others prefer caller-saved ones.

use crate::ir::{BinOp, Callee, Func, Inst, UnOp, Val, V};

pub const RAX: u8 = 0;
pub const RCX: u8 = 1;
pub const RDX: u8 = 2;
pub const RBX: u8 = 3;
pub const RSP: u8 = 4;
pub const RBP: u8 = 5;
pub const RSI: u8 = 6;
pub const RDI: u8 = 7;
pub const R8: u8 = 8;
pub const R9: u8 = 9;
pub const R10: u8 = 10;
pub const R11: u8 = 11;

/// Argument registers of calls: the first four words, as in the Windows x64 convention.
pub const ARG_REGS: [u8; 4] = [RCX, RDX, R8, R9];

const fn bits(rs: &[u8]) -> u16 {
    let mut m = 0;
    let mut i = 0;
    while i < rs.len() {
        m |= 1 << rs[i];
        i += 1;
    }
    m
}

/// Registers a call may change. r10 and r11 are never allocated: the emitter uses them as scratch.
pub const CALLER_SAVED: u16 = bits(&[RAX, RCX, RDX, R8, R9, R10, R11]);
/// Registers a function must restore before returning, in the order they are pushed.
pub const CALLEE_ORDER: [u8; 8] = [RBX, RSI, RDI, RBP, 12, 13, 14, 15];
pub const CALLEE_SAVED: u16 = bits(&CALLEE_ORDER);
const CALLER_ORDER: [u8; 5] = [RAX, RCX, RDX, R8, R9];
const CALLER_ALLOC: u16 = bits(&CALLER_ORDER);
const ALLOCATABLE: u16 = CALLER_ALLOC | CALLEE_SAVED;

#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Loc {
    /// The register is never read or written.
    None,
    Reg(u8),
    /// Index of an 8-byte slot in the frame.
    Stack(u32),
    /// A float register. Only for values that take part in float arithmetic and are not live
    /// across a call, since calls may change all of them.
    Xmm(u8),
}

#[derive(Clone, Copy, Debug)]
pub struct Interval {
    pub v: V,
    pub start: u32,
    pub end: u32,
}

pub struct Alloc {
    pub loc: Vec<Loc>,
    /// Number of stack slots used by spilled values.
    pub nslots: u32,
    /// Every machine register the function writes: homes of values and fixed registers of instructions.
    pub used: u16,
    /// Intervals in order of start.
    pub intervals: Vec<Interval>,
}

/// Position of the instruction with the given index in layout order. Its operands are read
/// at this position and its results are written at the next one.
pub fn pos_of(index: usize) -> u32 {
    2 * index as u32 + 2
}

/// Machine registers that an instruction overwrites besides its results. A value that is live
/// across the instruction cannot stay in one of them.
pub fn clobbers(i: &Inst) -> u16 {
    match i {
        Inst::Call { .. } => CALLER_SAVED,
        Inst::Bin(BinOp::Div | BinOp::Rem | BinOp::MulH, ..) => bits(&[RAX, RDX]),
        Inst::Bin(BinOp::Shl | BinOp::Sar | BinOp::Shr | BinOp::Rol32, _, _, Val::V(_)) => bits(&[RCX]),
        Inst::Copy(..) => bits(&[RDI, RSI, RCX]),
        Inst::Fill(..) => bits(&[RDI, RCX, RAX]),
        Inst::Syscall(..) => bits(&[RAX, RCX, RDX, RSI, RDI, R8, R9, R10, R11]),
        _ => 0,
    }
}

/// Float registers for values. xmm0 and xmm1 are scratch registers of the emitter.
const XMMS: u16 = !0b11;

/// Values worth a float register: results and operands of float operations, and copies.
fn floats(f: &Func) -> Vec<bool> {
    let mut fl = vec![false; f.nv as usize];
    let mut copies = Vec::new();
    for i in f.blocks.iter().flat_map(|b| &b.insts) {
        let mut mark = |v: &Val| {
            if let Val::V(x) = v {
                fl[*x as usize] = true;
            }
        };
        match i {
            Inst::Bin(BinOp::FAdd | BinOp::FSub | BinOp::FMul | BinOp::FDiv, d, a, b) => {
                mark(&Val::V(*d));
                mark(a);
                mark(b);
            }
            Inst::Bin(BinOp::FSet(_), _, a, b) => {
                mark(a);
                mark(b);
            }
            Inst::Un(UnOp::I2F, d, _) => mark(&Val::V(*d)),
            Inst::Un(UnOp::F2I, _, a) => mark(a),
            Inst::Un(UnOp::Sqrt | UnOp::FNeg, d, a) => {
                mark(&Val::V(*d));
                mark(a);
            }
            Inst::Mov(d, Val::V(s)) => copies.push((*d as usize, *s as usize)),
            _ => {}
        }
    }
    for _ in 0..2 {
        for (d, s) in &copies {
            let either = fl[*d] || fl[*s];
            fl[*d] = either;
            fl[*s] = either;
        }
    }
    fl
}

struct Bits {
    words: usize,
    data: Vec<u64>,
}

impl Bits {
    fn new(rows: usize, n: usize) -> Bits {
        let words = (n + 63) / 64;
        Bits { words, data: vec![0; rows * words] }
    }
    fn set(&mut self, row: usize, v: V) {
        self.data[row * self.words + v as usize / 64] |= 1 << (v % 64);
    }
    fn has(&self, row: usize, v: V) -> bool {
        self.data[row * self.words + v as usize / 64] >> (v % 64) & 1 != 0
    }
    fn row(&self, row: usize) -> &[u64] {
        &self.data[row * self.words..(row + 1) * self.words]
    }
    fn each(&self, row: usize, f: &mut dyn FnMut(V)) {
        for (w, word) in self.row(row).iter().enumerate() {
            let mut x = *word;
            while x != 0 {
                f((w * 64) as V + x.trailing_zeros());
                x &= x - 1;
            }
        }
    }
}

pub fn allocate(f: &Func) -> Alloc {
    let nv = f.nv as usize;
    let nb = f.blocks.len();

    // Liveness per block: registers read before any write in the block, and registers written.
    let mut uses = Bits::new(nb, nv);
    let mut defs = Bits::new(nb, nv);
    for (b, blk) in f.blocks.iter().enumerate() {
        for inst in &blk.insts {
            inst.uses(&mut |v| {
                if !defs.has(b, v) {
                    uses.set(b, v)
                }
            });
            let (d, e) = inst.defs();
            for d in [d, e].into_iter().flatten() {
                defs.set(b, d);
            }
        }
    }
    let mut live_in = Bits::new(nb, nv);
    let mut live_out = Bits::new(nb, nv);
    let words = live_in.words;
    let mut changed = true;
    while changed {
        changed = false;
        for b in (0..nb).rev() {
            let mut out = vec![0u64; words];
            if let Some(last) = f.blocks[b].insts.last() {
                last.succs(&mut |s| {
                    for (o, i) in out.iter_mut().zip(live_in.row(s)) {
                        *o |= *i;
                    }
                });
            }
            for w in 0..words {
                let i = uses.data[b * words + w] | (out[w] & !defs.data[b * words + w]);
                if i != live_in.data[b * words + w] {
                    live_in.data[b * words + w] = i;
                    changed = true;
                }
                live_out.data[b * words + w] = out[w];
            }
        }
    }

    // Intervals, spill weights, places where fixed registers are overwritten, and hints.
    let mut start = vec![u32::MAX; nv];
    let mut end = vec![0u32; nv];
    let mut weight = vec![0u64; nv];
    let mut hint_reg: Vec<Option<u8>> = vec![None; nv];
    let mut hint_v: Vec<Option<V>> = vec![None; nv];
    let mut points: Vec<(u32, u16)> = Vec::new();
    let mut used: u16 = 0;
    let mut index = 0;
    for (b, blk) in f.blocks.iter().enumerate() {
        let first = pos_of(index);
        let w = 1u64 << (3 * blk.depth.min(8));
        live_in.each(b, &mut |v| {
            start[v as usize] = start[v as usize].min(first);
            end[v as usize] = end[v as usize].max(first);
        });
        for inst in &blk.insts {
            let p = pos_of(index);
            index += 1;
            inst.uses(&mut |v| {
                start[v as usize] = start[v as usize].min(p);
                end[v as usize] = end[v as usize].max(p);
                weight[v as usize] += w;
            });
            let (d, e) = inst.defs();
            for d in [d, e].into_iter().flatten() {
                start[d as usize] = start[d as usize].min(p + 1);
                end[d as usize] = end[d as usize].max(p + 1);
                weight[d as usize] += w;
            }
            let c = clobbers(inst);
            if c != 0 {
                points.push((p, c));
                used |= c;
            }
            match inst {
                Inst::Mov(d, Val::V(s)) => {
                    hint_v[*d as usize] = Some(*s);
                    hint_v[*s as usize].get_or_insert(*d);
                }
                Inst::Bin(_, d, Val::V(a), _) | Inst::Un(_, d, Val::V(a)) => {
                    hint_v[*d as usize].get_or_insert(*a);
                }
                Inst::Call { dst, err, args, f: callee, .. } => {
                    for (k, a) in args.iter().take(4).enumerate() {
                        if let Val::V(a) = a {
                            hint_reg[*a as usize].get_or_insert(ARG_REGS[k]);
                        }
                    }
                    if let Callee::Value(Val::V(c)) = callee {
                        hint_reg[*c as usize].get_or_insert(RAX);
                    }
                    if let Some(d) = dst {
                        hint_reg[*d as usize].get_or_insert(RAX);
                    }
                    if let Some(e) = err {
                        hint_reg[*e as usize].get_or_insert(RDX);
                    }
                }
                Inst::Ret(v, e) => {
                    if let Some(Val::V(v)) = v {
                        hint_reg[*v as usize].get_or_insert(RAX);
                    }
                    if let Some(Val::V(e)) = e {
                        hint_reg[*e as usize].get_or_insert(RDX);
                    }
                }
                _ => {}
            }
        }
        let last = pos_of(index - 1) + 1;
        live_out.each(b, &mut |v| {
            start[v as usize] = start[v as usize].min(last);
            end[v as usize] = end[v as usize].max(last);
        });
    }
    // Parameters are written on entry, before the first instruction.
    for (k, p) in f.params.iter().enumerate() {
        if start[*p as usize] != u32::MAX {
            start[*p as usize] = 1;
            if k < 4 {
                hint_reg[*p as usize] = Some(ARG_REGS[k]);
            }
        }
    }

    let mut intervals: Vec<Interval> = (0..nv).filter(|v| start[*v] != u32::MAX).map(|v| Interval { v: v as V, start: start[v], end: end[v] }).collect();
    intervals.sort_by_key(|i| (i.start, i.end));

    // Registers each interval must avoid: those overwritten at a point it is live across.
    let mut avoid = vec![0u16; nv];
    for iv in &intervals {
        if iv.end < iv.start + 2 {
            continue;
        }
        let from = points.partition_point(|p| p.0 < iv.start);
        let mut m = 0;
        for p in &points[from..] {
            if p.0 + 2 > iv.end {
                break;
            }
            m |= p.1;
            if m & ALLOCATABLE == ALLOCATABLE {
                break;
            }
        }
        avoid[iv.v as usize] = m;
    }

    let mut loc = vec![Loc::None; nv];
    let fl = floats(f);
    let mut free_x = XMMS;
    let mut active_x: Vec<(u32, u8)> = Vec::new();
    let mut active: Vec<Interval> = Vec::new();
    let mut reg_of = vec![0u8; nv];
    let mut free = ALLOCATABLE;
    // End of the last interval placed in each stack slot.
    let mut slots: Vec<u32> = Vec::new();
    let take_slot = |slots: &mut Vec<u32>, iv: &Interval| -> u32 {
        for (k, e) in slots.iter_mut().enumerate() {
            if *e < iv.start {
                *e = iv.end;
                return k as u32;
            }
        }
        slots.push(iv.end);
        slots.len() as u32 - 1
    };
    for iv in &intervals {
        let v = iv.v as usize;
        active.retain(|a| {
            if a.end < iv.start {
                free |= 1 << reg_of[a.v as usize];
                false
            } else {
                true
            }
        });
        // Only calls and system calls change r10: a value live across one stays out.
        if fl[v] && avoid[v] >> R10 & 1 == 0 {
            active_x.retain(|(end, x)| {
                if *end < iv.start {
                    free_x |= 1 << x;
                }
                *end >= iv.start
            });
            if free_x != 0 {
                let near = hint_v[v].and_then(|u| match loc[u as usize] {
                    Loc::Xmm(x) if free_x >> x & 1 != 0 => Some(x),
                    _ => None,
                });
                let x = near.unwrap_or(free_x.trailing_zeros() as u8);
                loc[v] = Loc::Xmm(x);
                free_x &= !(1 << x);
                active_x.push((iv.end, x));
                continue;
            }
        }
        let allowed = free & !avoid[v];
        let mut pick = None;
        if allowed != 0 {
            if let Some(h) = hint_reg[v] {
                if allowed >> h & 1 != 0 {
                    pick = Some(h);
                }
            }
            if pick.is_none() {
                if let Some(u) = hint_v[v] {
                    if let Loc::Reg(r) = loc[u as usize] {
                        if allowed >> r & 1 != 0 {
                            pick = Some(r);
                        }
                    }
                }
            }
            if pick.is_none() {
                // Caller-saved first, then callee-saved registers the function already saves.
                pick = CALLER_ORDER.iter().copied().find(|r| allowed >> r & 1 != 0);
            }
            if pick.is_none() {
                pick = CALLEE_ORDER.iter().copied().find(|r| (allowed & used) >> r & 1 != 0);
            }
            if pick.is_none() {
                pick = CALLEE_ORDER.iter().copied().find(|r| allowed >> r & 1 != 0);
            }
        }
        match pick {
            Some(r) => {
                loc[v] = Loc::Reg(r);
                reg_of[v] = r;
                free &= !(1 << r);
                used |= 1 << r;
                active.push(*iv);
            }
            None => {
                // No register is free: the cheapest of the candidates goes to the stack.
                let permitted = ALLOCATABLE & !avoid[v];
                let victim = active.iter().enumerate().filter(|(_, a)| permitted >> reg_of[a.v as usize] & 1 != 0).min_by_key(|(_, a)| weight[a.v as usize]);
                match victim {
                    Some((k, a)) if weight[a.v as usize] < weight[v] => {
                        let a = *a;
                        let r = reg_of[a.v as usize];
                        loc[a.v as usize] = Loc::Stack(take_slot(&mut slots, &a));
                        loc[v] = Loc::Reg(r);
                        reg_of[v] = r;
                        active[k] = *iv;
                    }
                    _ => loc[v] = Loc::Stack(take_slot(&mut slots, iv)),
                }
            }
        }
    }
    Alloc { loc, nslots: slots.len() as u32, used, intervals }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::ir::{Block, Cc};

    fn func(params: Vec<V>, nv: u32, blocks: Vec<Vec<Inst>>) -> Func {
        Func { name: "t".into(), params, nv, blocks: blocks.into_iter().map(|insts| Block { insts, depth: 0, cold: false }).collect() }
    }

    #[test]
    fn value_across_a_call_gets_a_callee_saved_register() {
        // v1 = call f(v0); v2 = add v0, v1; ret v2
        let f = func(
            vec![0],
            3,
            vec![vec![
                Inst::Call { dst: Some(1), err: None, f: Callee::Func(0), args: vec![Val::V(0)], at: 0 },
                Inst::Bin(BinOp::Add, 2, Val::V(0), Val::V(1)),
                Inst::Ret(Some(Val::V(2)), None),
            ]],
        );
        let a = allocate(&f);
        let Loc::Reg(r0) = a.loc[0] else { panic!("spilled") };
        assert!(CALLEE_SAVED >> r0 & 1 != 0);
        assert_eq!(a.loc[1], Loc::Reg(RAX));
        assert_eq!(a.loc[2], Loc::Reg(RAX));
    }

    #[test]
    fn overlapping_values_never_share_a_home() {
        // Thirty values defined in a row and all used at the end, inside a loop.
        let n = 30;
        let mut insts: Vec<Inst> = (0..n).map(|k| Inst::Mov(k, Val::I(k as i64))).collect();
        for k in 0..n {
            insts.push(Inst::StoreG(0, Val::V(k)));
        }
        insts.push(Inst::Br(Cc::Eq, Val::V(0), Val::I(0), 0, 1));
        let f = func(vec![], n, vec![insts, vec![Inst::Ret(None, None)]]);
        let a = allocate(&f);
        for x in 0..n as usize {
            assert!(a.loc[x] != Loc::None);
            for y in 0..x {
                assert!(a.loc[x] != a.loc[y], "v{} and v{} share {:?}", x, y, a.loc[x]);
            }
        }
        assert!(a.nslots > 0);
    }
}
