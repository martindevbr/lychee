//! Intermediate representation between the checked tree and machine code.
//!
//! A function is a list of basic blocks in layout order. Values live in virtual
//! registers, which may be assigned more than once (the form is not SSA). Every
//! reference count operation is an explicit `Retain` or `Release` instruction.

use std::fmt::Write;

/// A virtual register.
pub type V = u32;

/// An operand: a virtual register or a constant word.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Val {
    V(V),
    I(i64),
}

/// Integer conditions, signed and unsigned.
#[derive(Clone, Copy, PartialEq, Eq, Debug, Hash)]
pub enum Cc {
    Eq,
    Ne,
    Lt,
    Le,
    Gt,
    Ge,
    Ult,
    Ule,
    Ugt,
    Uge,
}

impl Cc {
    pub fn negate(self) -> Cc {
        match self {
            Cc::Eq => Cc::Ne,
            Cc::Ne => Cc::Eq,
            Cc::Lt => Cc::Ge,
            Cc::Ge => Cc::Lt,
            Cc::Le => Cc::Gt,
            Cc::Gt => Cc::Le,
            Cc::Ult => Cc::Uge,
            Cc::Uge => Cc::Ult,
            Cc::Ule => Cc::Ugt,
            Cc::Ugt => Cc::Ule,
        }
    }

    /// The condition on (b, a) that equals this one on (a, b).
    pub fn swap(self) -> Cc {
        match self {
            Cc::Eq => Cc::Eq,
            Cc::Ne => Cc::Ne,
            Cc::Lt => Cc::Gt,
            Cc::Gt => Cc::Lt,
            Cc::Le => Cc::Ge,
            Cc::Ge => Cc::Le,
            Cc::Ult => Cc::Ugt,
            Cc::Ugt => Cc::Ult,
            Cc::Ule => Cc::Uge,
            Cc::Uge => Cc::Ule,
        }
    }

    pub fn eval(self, a: i64, b: i64) -> bool {
        match self {
            Cc::Eq => a == b,
            Cc::Ne => a != b,
            Cc::Lt => a < b,
            Cc::Le => a <= b,
            Cc::Gt => a > b,
            Cc::Ge => a >= b,
            Cc::Ult => (a as u64) < b as u64,
            Cc::Ule => a as u64 <= b as u64,
            Cc::Ugt => a as u64 > b as u64,
            Cc::Uge => a as u64 >= b as u64,
        }
    }
}

/// Float conditions. All are false when an operand is NaN, except `Ne`.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum FCc {
    Eq,
    Ne,
    Lt,
    Le,
    Gt,
    Ge,
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum BinOp {
    Add,
    Sub,
    Mul,
    And,
    Or,
    Xor,
    Shl,
    /// Arithmetic shift right.
    Sar,
    /// Logical shift right.
    Shr,
    /// Signed division without checks: the divisor is never 0 or -1 here.
    Div,
    Rem,
    /// High 64 bits of the signed 128-bit product.
    MulH,
    /// `Add`, `Sub` and `Mul` that stop the program with "integer overflow" when the signed
    /// result does not fit, with the place (a static string) given.
    AddO(usize),
    SubO(usize),
    MulO(usize),
    /// Rotation left of the low 32 bits; the result is zero-extended.
    Rol32,
    /// The smaller and the larger of two signed values.
    Min,
    Max,
    /// 1 when the condition holds, else 0.
    Set(Cc),
    FAdd,
    FSub,
    FMul,
    FDiv,
    FSet(FCc),
}

impl BinOp {
    /// For an operation that traps on overflow: the plain operation and the place.
    pub fn checked(self) -> Option<(BinOp, usize)> {
        match self {
            BinOp::AddO(p) => Some((BinOp::Add, p)),
            BinOp::SubO(p) => Some((BinOp::Sub, p)),
            BinOp::MulO(p) => Some((BinOp::Mul, p)),
            _ => None,
        }
    }
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum UnOp {
    Neg,
    /// Boolean not: flips bit 0.
    Not,
    FNeg,
    I2F,
    F2I,
    Sqrt,
    /// Sign extension of the low 32 bits.
    Sext32,
}

/// Width of a memory access.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Sz {
    /// One byte, zero extended on load.
    B1,
    /// Four bytes, sign extended on load.
    D4,
    Q8,
    /// Eight bytes that hold a length, or the tag of an enum: from 0 to 2^48.
    Len,
    /// Load only: the address of the elements of a list or of the bytes of a text. A store
    /// through it writes an element, so it leaves every length and element address alone.
    Buf,
    /// A field of a struct that holds no reference. A store leaves them alone too, and no
    /// store of an element changes a field.
    Obj,
    /// A reference in a field or an element: the row of a list of lists, the list in a
    /// struct. Only another store of this kind changes one.
    Ref,
}

/// A memory operand: `base + idx * scale + disp`.
#[derive(Clone, Copy, PartialEq, Debug)]
pub struct Mem {
    pub base: Val,
    pub idx: Val,
    pub scale: u8,
    pub disp: i32,
}

impl Mem {
    pub fn at(base: Val, disp: i32) -> Mem {
        Mem { base, idx: Val::I(0), scale: 1, disp }
    }
}

#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Callee {
    /// Index in `Program::funcs`: a Lychee function or a DLL import.
    Func(usize),
    /// A function address held in a value.
    Value(Val),
}

#[derive(Clone, PartialEq, Debug)]
pub enum Inst {
    Mov(V, Val),
    Bin(BinOp, V, Val, Val),
    Un(UnOp, V, Val),
    Load(V, Mem, Sz),
    Store(Mem, Val, Sz),
    LoadG(V, usize),
    StoreG(usize, Val),
    /// Address of a static object (string literal or enum constant), by index in the static table.
    Static(V, usize),
    FnAddr(V, usize),
    /// Adds a reference. With the flag set, a zero value is skipped.
    Retain(Val, bool),
    /// Drops a reference and frees the object when it was the last one.
    Release(Val, bool),
    /// `at` is the place of the call in the source (`lower::pack`), for stack traces.
    Call { dst: Option<V>, err: Option<V>, f: Callee, args: Vec<Val>, at: u32 },
    /// Stops the program with a message when the condition holds: (cond, a, b, message, location).
    TrapIf(Cc, Val, Val, usize, usize),
    /// Copies bytes: destination, source, count.
    Copy(Val, Val, Val),
    /// Fills bytes: destination, count, byte value.
    Fill(Val, Val, Val),
    /// Linux system call: number and six arguments.
    Syscall(V, Box<[Val; 7]>),
    Jmp(usize),
    Br(Cc, Val, Val, usize, usize),
    /// Returns the value and, for fallible functions, the error (zero for success).
    Ret(Option<Val>, Option<Val>),
}

impl Inst {
    /// Calls `f` on every operand that is read.
    pub fn vals_mut(&mut self, f: &mut dyn FnMut(&mut Val)) {
        match self {
            Inst::Mov(_, a) | Inst::Un(_, _, a) | Inst::StoreG(_, a) | Inst::Retain(a, _) | Inst::Release(a, _) => f(a),
            Inst::Bin(_, _, a, b) | Inst::TrapIf(_, a, b, _, _) | Inst::Br(_, a, b, _, _) => {
                f(a);
                f(b);
            }
            Inst::Load(_, m, _) => {
                f(&mut m.base);
                f(&mut m.idx);
            }
            Inst::Store(m, v, _) => {
                f(&mut m.base);
                f(&mut m.idx);
                f(v);
            }
            Inst::Call { f: callee, args, .. } => {
                if let Callee::Value(v) = callee {
                    f(v);
                }
                for a in args {
                    f(a);
                }
            }
            Inst::Copy(a, b, c) | Inst::Fill(a, b, c) => {
                f(a);
                f(b);
                f(c);
            }
            Inst::Syscall(_, args) => {
                for a in args.iter_mut() {
                    f(a);
                }
            }
            Inst::Ret(a, b) => {
                if let Some(a) = a {
                    f(a);
                }
                if let Some(b) = b {
                    f(b);
                }
            }
            Inst::LoadG(..) | Inst::Static(..) | Inst::FnAddr(..) | Inst::Jmp(_) => {}
        }
    }

    /// Calls `f` on every virtual register that is read.
    pub fn uses(&self, f: &mut dyn FnMut(V)) {
        let mut g = |v: &Val| {
            if let Val::V(x) = v {
                f(*x)
            }
        };
        match self {
            Inst::Mov(_, a) | Inst::Un(_, _, a) | Inst::StoreG(_, a) | Inst::Retain(a, _) | Inst::Release(a, _) => g(a),
            Inst::Bin(_, _, a, b) | Inst::TrapIf(_, a, b, _, _) | Inst::Br(_, a, b, _, _) => {
                g(a);
                g(b);
            }
            Inst::Load(_, m, _) => {
                g(&m.base);
                g(&m.idx);
            }
            Inst::Store(m, v, _) => {
                g(&m.base);
                g(&m.idx);
                g(v);
            }
            Inst::Call { f: callee, args, .. } => {
                if let Callee::Value(v) = callee {
                    g(v);
                }
                for a in args {
                    g(a);
                }
            }
            Inst::Copy(a, b, c) | Inst::Fill(a, b, c) => {
                g(a);
                g(b);
                g(c);
            }
            Inst::Syscall(_, args) => {
                for a in args.iter() {
                    g(a);
                }
            }
            Inst::Ret(a, b) => {
                if let Some(a) = a {
                    g(a);
                }
                if let Some(b) = b {
                    g(b);
                }
            }
            Inst::LoadG(..) | Inst::Static(..) | Inst::FnAddr(..) | Inst::Jmp(_) => {}
        }
    }

    /// Calls `f` on every register the instruction mentions, read or written.
    pub fn regs_mut(&mut self, f: &mut dyn FnMut(&mut V)) {
        self.vals_mut(&mut |v| {
            if let Val::V(x) = v {
                f(x)
            }
        });
        match self {
            Inst::Mov(d, _) | Inst::Bin(_, d, _, _) | Inst::Un(_, d, _) | Inst::Load(d, _, _) | Inst::LoadG(d, _) | Inst::Static(d, _) | Inst::FnAddr(d, _) | Inst::Syscall(d, _) => f(d),
            Inst::Call { dst, err, .. } => {
                if let Some(d) = dst {
                    f(d)
                }
                if let Some(e) = err {
                    f(e)
                }
            }
            _ => {}
        }
    }

    /// The registers this instruction writes: the result, and the error of a fallible call.
    pub fn defs(&self) -> (Option<V>, Option<V>) {
        match self {
            Inst::Mov(d, _) | Inst::Bin(_, d, _, _) | Inst::Un(_, d, _) | Inst::Load(d, _, _) | Inst::LoadG(d, _) | Inst::Static(d, _) | Inst::FnAddr(d, _) | Inst::Syscall(d, _) => (Some(*d), None),
            Inst::Call { dst, err, .. } => (*dst, *err),
            _ => (None, None),
        }
    }

    /// Mutable access to the single result register of instructions that have exactly one.
    pub fn def_mut(&mut self) -> Option<&mut V> {
        match self {
            Inst::Mov(d, _) | Inst::Bin(_, d, _, _) | Inst::Un(_, d, _) | Inst::Load(d, _, _) | Inst::LoadG(d, _) | Inst::Static(d, _) | Inst::FnAddr(d, _) | Inst::Syscall(d, _) => Some(d),
            Inst::Call { dst, .. } => dst.as_mut(),
            _ => None,
        }
    }

    /// True when the instruction can be removed once its result is unused.
    pub fn pure(&self) -> bool {
        matches!(self, Inst::Mov(..) | Inst::Un(..) | Inst::Load(..) | Inst::LoadG(..) | Inst::Static(..) | Inst::FnAddr(..)) || matches!(self, Inst::Bin(op, ..) if op.checked().is_none())
    }

    pub fn succs(&self, f: &mut dyn FnMut(usize)) {
        match self {
            Inst::Jmp(t) => f(*t),
            Inst::Br(_, _, _, t, e) => {
                f(*t);
                f(*e);
            }
            _ => {}
        }
    }

    pub fn succs_mut(&mut self, f: &mut dyn FnMut(&mut usize)) {
        match self {
            Inst::Jmp(t) => f(t),
            Inst::Br(_, _, _, t, e) => {
                f(t);
                f(e);
            }
            _ => {}
        }
    }
}

#[derive(Clone, Debug, Default)]
pub struct Block {
    /// The last instruction is the terminator.
    pub insts: Vec<Inst>,
    /// Loop nesting depth, used to weigh spill decisions.
    pub depth: u32,
    /// Rarely executed: placed after the other blocks.
    pub cold: bool,
}

#[derive(Clone, Debug, Default)]
pub struct Func {
    pub name: String,
    /// Registers that hold the parameters on entry.
    pub params: Vec<V>,
    /// Blocks in layout order; block 0 is the entry.
    pub blocks: Vec<Block>,
    /// Number of virtual registers.
    pub nv: u32,
}

fn val(v: &Val) -> String {
    match v {
        Val::V(x) => format!("v{}", x),
        Val::I(c) => format!("{}", c),
    }
}

fn mem(m: &Mem) -> String {
    let mut s = format!("[{}", val(&m.base));
    if m.idx != Val::I(0) {
        let _ = write!(s, " + {}*{}", val(&m.idx), m.scale);
    }
    if m.disp != 0 {
        let _ = write!(s, " {} {}", if m.disp < 0 { "-" } else { "+" }, m.disp.unsigned_abs());
    }
    s.push(']');
    s
}

/// Text form of a function, for debugging. `name_of` gives the name of a function index.
pub fn dump(f: &Func, name_of: &dyn Fn(usize) -> String) -> String {
    let mut s = String::new();
    let ps: Vec<String> = f.params.iter().map(|p| format!("v{}", p)).collect();
    let _ = writeln!(s, "fn {}({}) {{", f.name, ps.join(", "));
    for (i, b) in f.blocks.iter().enumerate() {
        let _ = writeln!(s, "b{}:{}{}", i, if b.depth > 0 { format!("  ; depth {}", b.depth) } else { String::new() }, if b.cold { "  ; cold" } else { "" });
        for inst in &b.insts {
            let line = match inst {
                Inst::Mov(d, a) => format!("v{} = {}", d, val(a)),
                Inst::Bin(op, d, a, b) => format!("v{} = {:?} {}, {}", d, op, val(a), val(b)).to_lowercase(),
                Inst::Un(op, d, a) => format!("v{} = {:?} {}", d, op, val(a)).to_lowercase(),
                Inst::Load(d, m, sz) => format!("v{} = load{} {}", d, size(*sz), mem(m)),
                Inst::Store(m, v, sz) => format!("store{} {}, {}", size(*sz), mem(m), val(v)),
                Inst::LoadG(d, g) => format!("v{} = global {}", d, g),
                Inst::StoreG(g, v) => format!("global {} = {}", g, val(v)),
                Inst::Static(d, id) => format!("v{} = static {}", d, id),
                Inst::FnAddr(d, i) => format!("v{} = fn {}", d, name_of(*i)),
                Inst::Retain(v, n) => format!("retain{} {}", if *n { "?" } else { "" }, val(v)),
                Inst::Release(v, n) => format!("release{} {}", if *n { "?" } else { "" }, val(v)),
                Inst::Call { dst, err, f, args, .. } => {
                    let mut l = String::new();
                    if let Some(d) = dst {
                        let _ = write!(l, "v{}", d);
                    }
                    if let Some(e) = err {
                        let _ = write!(l, "{}err v{}", if dst.is_some() { ", " } else { "" }, e);
                    }
                    if !l.is_empty() {
                        l.push_str(" = ");
                    }
                    let target = match f {
                        Callee::Func(i) => name_of(*i),
                        Callee::Value(v) => format!("({})", val(v)),
                    };
                    let a: Vec<String> = args.iter().map(val).collect();
                    let _ = write!(l, "call {}({})", target, a.join(", "));
                    l
                }
                Inst::TrapIf(cc, a, b, m, w) => format!("trap if {} {:?} {} (static {}, {})", val(a), cc, val(b), m, w),
                Inst::Copy(a, b, c) => format!("copy {}, {}, {}", val(a), val(b), val(c)),
                Inst::Fill(a, b, c) => format!("fill {}, {}, {}", val(a), val(b), val(c)),
                Inst::Syscall(d, args) => {
                    let a: Vec<String> = args.iter().map(val).collect();
                    format!("v{} = syscall {}", d, a.join(", "))
                }
                Inst::Jmp(t) => format!("jmp b{}", t),
                Inst::Br(cc, a, b, t, e) => format!("if {} {:?} {} then b{} else b{}", val(a), cc, val(b), t, e),
                Inst::Ret(a, e) => {
                    let mut l = String::from("ret");
                    if let Some(a) = a {
                        let _ = write!(l, " {}", val(a));
                    }
                    if let Some(e) = e {
                        let _ = write!(l, " err {}", val(e));
                    }
                    l
                }
            };
            let _ = writeln!(s, "    {}", line);
        }
    }
    s.push_str("}\n");
    s
}

fn size(sz: Sz) -> &'static str {
    match sz {
        Sz::Buf => " buf",
        Sz::Obj => " field",
        Sz::Ref => " ref",
        Sz::B1 => "8",
        Sz::D4 => "32",
        Sz::Q8 => "",
        Sz::Len => " len",
    }
}
