//! Name resolution and type checking. Also lowers sugar (interpolation, string
//! operators, builtins) into plain calls so the code generator stays small.

use crate::ast::*;
use crate::diag::{nearest, Diag, Pos};
use std::collections::HashMap;

#[derive(Clone)]
pub struct Sig {
    pub params: Vec<(String, Type)>,
    pub ret: Type,
    pub fallible: bool,
    pub ext: bool,
}

const BUILTINS: &[&str] = &["print", "println", "len", "append", "remove", "make", "str", "int", "byte", "float", "sqrt", "has", "delete", "keys", "sort"];
const INTRINSICS: &[&str] = &["__ld", "__st", "__ldb", "__stb", "__copy", "__addr", "__as_str", "__as_bytes", "__as_float", "__take_str", "__take_bytes", "__inc", "__dec", "__tid", "__settid", "__fill", "__call2", "__callf", "__syscall"];

pub struct Checker {
    pub diags: Vec<Diag>,
    sigs: HashMap<String, Sig>,
    structs: HashMap<String, Vec<(String, Type)>>,
    enums: HashMap<String, Vec<(String, Vec<Type>)>>,
    /// Variant name to (enum name, tag, payload types).
    variants: HashMap<String, (String, usize, Vec<Type>)>,
    consts: HashMap<String, Expr>,
    globals: HashMap<String, (usize, Type)>,
    files: Vec<String>,
    trusted: Vec<bool>,
    scopes: Vec<HashMap<String, (usize, Type)>>,
    nslots: usize,
    ret: Type,
    fallible: bool,
    loops: u32,
    is_test: bool,
    /// Set right before checking the operand of `?`, `catch` or `or`.
    fok: bool,
    /// Set when the expression is a whole statement, so its value is discarded.
    discard: bool,
    slot_types: Vec<Type>,
    assigned: Vec<usize>,
    /// Locals whose list is appended to or removed from in place. Like the assigned ones,
    /// they are left out of the cycle check.
    touched: Vec<usize>,
    slot_names: Vec<String>,
    /// (holder, held, where): the value in slot `held` was stored inside the value in slot `holder`.
    edges: Vec<(usize, usize, Pos)>,
    /// Type id of every struct and enum, as the code generator numbers them.
    tids: HashMap<String, usize>,
}

pub fn check(prog: &mut Program) -> Vec<Diag> {
    let mut c = Checker {
        diags: Vec::new(),
        sigs: HashMap::new(),
        structs: HashMap::new(),
        enums: HashMap::new(),
        variants: HashMap::new(),
        consts: HashMap::new(),
        globals: HashMap::new(),
        files: prog.files.clone(),
        trusted: prog.trusted.clone(),
        scopes: Vec::new(),
        nslots: 0,
        ret: Type::Void,
        fallible: false,
        loops: 0,
        is_test: false,
        fok: false,
        discard: false,
        slot_types: Vec::new(),
        assigned: Vec::new(),
        touched: Vec::new(),
        slot_names: Vec::new(),
        edges: Vec::new(),
        tids: HashMap::new(),
    };
    for (i, s) in prog.structs.iter().enumerate() {
        c.tids.insert(s.name.clone(), crate::lower::FIRST_USER_TID + i);
    }
    for (i, e) in prog.enums.iter().enumerate() {
        c.tids.insert(e.name.clone(), crate::lower::FIRST_USER_TID + prog.structs.len() + i);
    }
    for s in &prog.structs {
        if !s.name.as_bytes()[0].is_ascii_uppercase() {
            c.error(s.pos, "E014", format!("struct name '{}' must start with an uppercase letter", s.name), "capitalize the name");
        }
        if c.structs.insert(s.name.clone(), s.fields.clone()).is_some() {
            c.error(s.pos, "E015", format!("struct '{}' is defined twice", s.name), "remove or rename one definition");
        }
    }
    for e in &prog.enums {
        if !e.name.as_bytes()[0].is_ascii_uppercase() {
            c.error(e.pos, "E014", format!("enum name '{}' must start with an uppercase letter", e.name), "capitalize the name");
        }
        if c.structs.contains_key(&e.name) || c.enums.insert(e.name.clone(), e.variants.clone()).is_some() {
            c.error(e.pos, "E015", format!("type '{}' is defined twice", e.name), "remove or rename one definition");
        }
        for (i, (v, tys)) in e.variants.iter().enumerate() {
            if !v.as_bytes()[0].is_ascii_uppercase() {
                c.error(e.pos, "E014", format!("variant name '{}' must start with an uppercase letter", v), "capitalize the name");
            }
            if c.structs.contains_key(v) || c.variants.insert(v.clone(), (e.name.clone(), i, tys.clone())).is_some() {
                c.error(e.pos, "E015", format!("the name '{}' is already used by another variant or struct", v), "variant names are global; pick a distinct name");
            }
        }
    }
    for s in &prog.structs {
        for (_, t) in &s.fields {
            c.valid_type(t, s.pos, false);
        }
    }
    for e in &prog.enums {
        for (_, tys) in &e.variants {
            for t in tys {
                c.valid_type(t, e.pos, false);
            }
        }
    }
    for (i, (name, t)) in prog.globals.iter().enumerate() {
        c.globals.insert(name.clone(), (i, t.clone()));
    }
    for (name, e) in &prog.consts {
        let ty = match e.kind {
            EK::Int(_) => Type::Int,
            EK::Float(_) => Type::Float,
            EK::Str(_) => Type::Str,
            EK::Bool(_) => Type::Bool,
            _ => {
                c.error(e.pos, "E016", format!("const '{}' must be a literal number, string or bool", name), "compute other values inside a function");
                Type::Err
            }
        };
        let mut e = e.clone();
        e.ty = ty;
        c.consts.insert(name.clone(), e);
    }
    for f in &prog.funcs {
        let trusted = c.trusted[f.pos.file as usize];
        if !trusted && f.name.starts_with("__") && !f.is_test {
            c.error(f.pos, "E050", "names starting with '__' are reserved for the standard library", "rename the function");
        }
        if BUILTINS.contains(&f.name.as_str()) {
            c.error(f.pos, "E015", format!("'{}' is a builtin and cannot be redefined", f.name), "rename the function");
        }
        for (_, t) in &f.params {
            c.valid_type(t, f.pos, f.ext.is_some());
        }
        if f.ret != Type::Void {
            c.valid_type(&f.ret, f.pos, f.ext.is_some());
        }
        let sig = Sig { params: f.params.clone(), ret: f.ret.clone(), fallible: f.fallible, ext: f.ext.is_some() };
        if c.sigs.insert(f.name.clone(), sig).is_some() {
            c.error(f.pos, "E015", format!("function '{}' is defined twice", f.name.trim_end_matches('\'')), "remove or rename one definition");
        }
    }
    for f in prog.funcs.iter_mut() {
        if f.ext.is_some() {
            continue;
        }
        c.scopes = vec![HashMap::new()];
        c.nslots = 0;
        c.slot_types.clear();
        c.assigned.clear();
        c.touched.clear();
        c.slot_names.clear();
        c.edges.clear();
        c.ret = f.ret.clone();
        c.fallible = f.fallible;
        c.loops = 0;
        c.is_test = f.is_test;
        for (name, t) in &f.params {
            c.declare(name, t.clone(), f.pos);
        }
        c.block_noscope(&mut f.body);
        if f.ret != Type::Void && !diverges(&f.body) {
            c.error(
                f.pos,
                "E030",
                format!("function '{}' must return {} on every path", plain(&f.name), f.ret.show()),
                "end the function with `return value` or `fail \"message\"`",
            );
        }
        // Reference counting cannot free values that refer to each other. Report the cycles
        // that are certain: two locals that are never reassigned, each stored inside the other.
        let stable = |s: usize| !c.assigned.contains(&s) && !c.touched.contains(&s) && (c.slot_types[s].is_ref() || matches!(c.slot_types[s], Type::Opt(_)));
        let edges: Vec<(usize, usize, Pos)> = c.edges.iter().filter(|e| e.0 != e.1 && stable(e.0) && stable(e.1)).cloned().collect();
        let mut cycles = Vec::new();
        for (i, (holder, held, pos)) in edges.iter().enumerate() {
            let mut reached = vec![*held];
            let mut k = 0;
            while k < reached.len() {
                for (a, b, _) in &edges[..i] {
                    if *a == reached[k] && !reached.contains(b) {
                        reached.push(*b);
                    }
                }
                k += 1;
            }
            if reached.contains(holder) {
                cycles.push((c.slot_names[*holder].clone(), c.slot_names[*held].clone(), *pos));
            }
        }
        for (holder, held, pos) in cycles {
            c.error(
                pos,
                "E030",
                format!("this stores '{}' inside '{}', but '{}' is already stored inside '{}': values in a cycle are never freed", held, holder, holder, held),
                "keep one direction as an index or an id (for example a field `parent_id int`) instead of a reference",
            );
        }
        f.nslots = c.nslots;
        f.slot_types = c.slot_types.clone();
        f.assigned = c.assigned.clone();
    }
    c.diags
}

/// True when control never continues past the end of the block.
pub fn diverges(body: &[Stmt]) -> bool {
    match body.last().map(|s| &s.kind) {
        Some(SK::Return(_)) | Some(SK::Fail(_)) | Some(SK::Break) | Some(SK::Continue) => true,
        Some(SK::If(_, a, b)) | Some(SK::IfLet(_, _, _, a, b)) => !b.is_empty() && diverges(a) && diverges(b),
        Some(SK::Expr(e)) => matches!(&e.kind, EK::Call(n, _) if n == "exit" || n == "__trap" || n == "ExitProcess"),
        Some(SK::While(c, b)) => matches!(c.kind, EK::Bool(true)) && !has_break(b),
        // Without `else` the checker has already required every variant.
        Some(SK::Match(_, arms, els, _)) => arms.iter().all(|a| diverges(&a.body)) && els.as_ref().map_or(true, |b| diverges(b)),
        _ => false,
    }
}

fn has_break(body: &[Stmt]) -> bool {
    body.iter().any(|s| match &s.kind {
        SK::Break => true,
        SK::If(_, a, b) | SK::IfLet(_, _, _, a, b) => has_break(a) || has_break(b),
        SK::Match(_, arms, els, _) => arms.iter().any(|a| has_break(&a.body)) || els.as_ref().map_or(false, |b| has_break(b)),
        _ => false,
    })
}

fn has_call(e: &Expr) -> bool {
    match &e.kind {
        EK::Call(..) | EK::MethodCall(..) => true,
        EK::Field(o, ..) => has_call(o),
        EK::Index(o, i) => has_call(o) || has_call(i),
        _ => false,
    }
}

fn local_of(e: &Expr) -> Option<usize> {
    match e.kind {
        EK::Local(slot) => Some(slot),
        _ => None,
    }
}

/// The local at the root of a chain of field and element accesses.
fn base_local(e: &Expr) -> Option<usize> {
    match &e.kind {
        EK::Local(slot) => Some(*slot),
        EK::Field(o, ..) | EK::Index(o, _) => base_local(o),
        _ => None,
    }
}

/// The statement form of a call that changes a list and returns it: the same work without
/// the returned reference.
fn in_place(name: &str) -> Option<&'static str> {
    Some(match name {
        "__append8" => "__put8",
        "__appendr" => "__putr",
        "__append1" => "__put1",
        "__remove8" => "__del8",
        "__remover" => "__delr",
        "__remove1" => "__del1",
        "push" => "__pushs",
        _ => return None,
    })
}

/// True when both expressions name the same variable or the same field of the same variable.
fn same_place(a: &Expr, b: &Expr) -> bool {
    match (&a.kind, &b.kind) {
        (EK::Local(x), EK::Local(y)) => x == y,
        (EK::Field(o, _, i), EK::Field(p, _, j)) => i == j && same_place(o, p),
        _ => false,
    }
}

fn call(name: &str, args: Vec<Expr>, ty: Type, pos: Pos) -> Expr {
    Expr::typed(EK::Call(name.to_string(), args), pos, ty)
}

/// A value adapts to the type expected from it: an int becomes a float, and a list
/// of small int literals becomes a list of bytes.
fn lit_to_float(e: &mut Expr, to: &Type) {
    if *to == Type::Float {
        if let EK::Int(v) = e.kind {
            e.kind = EK::Float(v as f64);
            e.ty = Type::Float;
        } else if matches!(e.ty, Type::Int | Type::Byte) {
            // An int value widens to float where a float is expected.
            let pos = e.pos;
            let inner = std::mem::replace(e, int(0, pos));
            *e = Expr::typed(EK::Call("__i2f".into(), vec![inner]), pos, Type::Float);
        }
    }
    if matches!(to, Type::Slice(t) if **t == Type::Byte) {
        if let EK::ArrayLit(items) = &mut e.kind {
            if items.iter().all(|i| matches!(i.kind, EK::Int(v) if (0..=255).contains(&v))) {
                for i in items.iter_mut() {
                    i.ty = Type::Byte;
                }
                e.ty = to.clone();
            }
        }
    }
}

/// A function name as the program wrote it, without the `'` that marks a program's own
/// version of a library function.
fn plain(name: &str) -> &str {
    name.trim_end_matches('\'')
}

fn int(v: i64, pos: Pos) -> Expr {
    Expr::typed(EK::Int(v), pos, Type::Int)
}

impl Checker {
    fn error(&mut self, pos: Pos, code: &'static str, msg: impl Into<String>, fix: impl Into<String>) {
        let d = Diag::new(pos, code, msg, fix);
        // A node checked twice (the target of `x += v`, the list of a statement `append(xs, v)`)
        // would report the same error twice.
        if self.diags.len() < 20 && !self.diags.iter().any(|o| o.pos == d.pos && o.code == d.code && o.msg == d.msg) {
            self.diags.push(d);
        }
    }

    fn is_trusted(&self, pos: Pos) -> bool {
        self.trusted[pos.file as usize]
    }

    /// Source location as a string literal, passed to runtime checks.
    fn here(&self, pos: Pos) -> Expr {
        let s = format!("{}:{}", self.files[pos.file as usize], pos.line);
        Expr::typed(EK::Str(s.into_bytes()), pos, Type::Str)
    }

    fn valid_type(&mut self, t: &Type, pos: Pos, ext: bool) {
        match t {
            Type::Slice(e) => {
                if matches!(**e, Type::Bool) {
                    return;
                }
                self.valid_type(e, pos, false)
            }
            Type::Opt(e) => {
                if !e.is_ref() {
                    self.error(
                        pos,
                        "E014",
                        format!("optional of {} is not supported", e.show()),
                        "optionals work for str, slices and structs; for numbers use a sentinel value or a fallible function",
                    );
                } else {
                    self.valid_type(e, pos, false)
                }
            }
            Type::Fn(params, ret, _) => {
                for p in params {
                    self.valid_type(p, pos, false);
                }
                if **ret != Type::Void {
                    self.valid_type(ret, pos, false);
                }
            }
            Type::Map(k, v) => {
                if !matches!(**k, Type::Int | Type::Str) {
                    self.error(pos, "E014", format!("map keys must be int or str, not {}", k.show()), "use `map[str]V` or `map[int]V`");
                }
                self.valid_type(v, pos, false)
            }
            Type::Struct(n) => {
                if !self.structs.contains_key(n) && !self.enums.contains_key(n) {
                    let fix = match n.as_str() {
                        "i64" | "i32" | "u64" | "u32" | "usize" | "isize" | "long" | "i16" | "u16" | "number" | "Int" | "integer" => "use `int` (64-bit signed)".to_string(),
                        "u8" | "char" | "i8" => "use `byte`".to_string(),
                        "string" | "String" | "text" => "use `str`".to_string(),
                        "boolean" | "Bool" => "use `bool`".to_string(),
                        "void" | "unit" => "omit the return type".to_string(),
                        "f64" | "f32" | "double" | "Float" | "real" => "use `float` (64-bit)".to_string(),
                        "dict" | "Map" | "HashMap" | "object" | "table" => "use `map[str]V` or `map[int]V`".to_string(),
                        _ => match nearest(n, self.structs.keys()) {
                            Some(s) => format!("did you mean `{}`?", s),
                            None => format!("define `struct {} {{ ... }}`", n),
                        },
                    };
                    self.error(pos, "E014", format!("unknown type '{}'", n), fix);
                }
            }
            Type::Chan(e) => self.valid_type(e, pos, false),
            Type::Ptr | Type::I32 if !ext => {
                self.error(pos, "E014", format!("type '{}' is only valid in extern declarations", t.show()), "use `int`");
            }
            _ => {}
        }
    }

    fn declare(&mut self, name: &str, ty: Type, pos: Pos) -> usize {
        if self.scopes.last().unwrap().contains_key(name) {
            self.error(pos, "E017", format!("'{}' is already declared in this block", name), format!("use `{} = value` to assign", name));
        }
        if !self.is_trusted(pos) && name.starts_with("__") {
            self.error(pos, "E050", "names starting with '__' are reserved", "rename the variable");
        }
        let slot = self.nslots;
        self.nslots += 1;
        self.slot_types.push(ty.clone());
        self.slot_names.push(name.to_string());
        self.scopes.last_mut().unwrap().insert(name.to_string(), (slot, ty));
        slot
    }

    fn fresh(&mut self) -> usize {
        self.nslots += 1;
        self.slot_types.push(Type::Int);
        self.slot_names.push(String::new());
        self.nslots - 1
    }

    fn lookup(&self, name: &str) -> Option<(usize, Type)> {
        self.scopes.iter().rev().find_map(|s| s.get(name).cloned())
    }

    fn assignable(&self, from: &Expr, to: &Type) -> bool {
        let f = &from.ty;
        if f == to || *f == Type::Err || *to == Type::Err {
            return true;
        }
        // An unknown type was already reported; do not pile on.
        if matches!(to, Type::Struct(n) if !self.structs.contains_key(n) && !self.enums.contains_key(n)) {
            return true;
        }
        match (f, to) {
            (Type::Byte, Type::Int) => true,
            (Type::Int, Type::Byte) => matches!(from.kind, EK::Int(v) if (0..=255).contains(&v)),
            (Type::NoneT, Type::Opt(_)) => true,
            (Type::EmptyList, Type::Slice(_)) => true,
            (_, Type::Opt(t)) => f == &**t,
            (_, Type::Ptr) => matches!(f, Type::Int | Type::Byte) || f.is_ref(),
            _ => false,
        }
    }

    /// Reports a mismatch with the most likely repair.
    fn mismatch(&mut self, e: &Expr, want: &Type, what: &str) {
        let got = &e.ty;
        let fix = match (got, want) {
            (Type::Int, Type::Str) | (Type::Byte, Type::Str) | (Type::Bool, Type::Str) => "convert with `str(x)` or interpolate: \"${x}\"".to_string(),
            (Type::Str, Type::Int) => "convert with `parse_int(s)?`".to_string(),
            (Type::Int, Type::Byte) => "convert with `byte(x)`".to_string(),
            (Type::Int, Type::Float) | (Type::Byte, Type::Float) => "convert with `float(x)`, or write the literal with a decimal point: 2.0".to_string(),
            (Type::Float, Type::Int) => "convert with `int(x)` (drops the fraction)".to_string(),
            (Type::Float, Type::Str) => "convert with `str(x)` or interpolate: \"${x}\"".to_string(),
            (Type::Str, Type::Float) => "convert with `parse_float(s)?`".to_string(),
            (Type::Opt(t), w) if **t == *w => "unwrap the optional: `if v := x { ... }` or `x or default`".to_string(),
            (Type::NoneT, _) => format!("only optional types accept none; declare the type as ?{}", want.show()),
            (Type::Bool, Type::Int) => "convert with `int(x)`".to_string(),
            (Type::Int, Type::Bool) => "compare explicitly: `x != 0`".to_string(),
            (Type::Slice(b), Type::Str) if **b == Type::Byte => "convert with `str(x)`".to_string(),
            (Type::Str, Type::Slice(b)) if **b == Type::Byte => "convert with `bytes(x)`".to_string(),
            (Type::Void, _) => "the call returns nothing; do not use it as a value".to_string(),
            _ => String::new(),
        };
        self.error(e.pos, "E012", format!("{}: expected {}, got {}", what, want.show(), got.show()), fix);
    }

    fn want(&mut self, e: &Expr, t: &Type, what: &str) {
        if !self.assignable(e, t) {
            self.mismatch(e, t, what);
        }
    }

    /// Turns a checked `append`, `remove` or `push` whose result is not used into its
    /// statement form.
    fn act_in_place(&mut self, e: &mut Expr, pos: Pos) {
        let EK::Call(n, a) = &mut e.kind else { return };
        let Some(form) = in_place(n) else { return };
        if a.is_empty() {
            return;
        }
        // Remember which local ends up stored inside which, for the cycle check.
        if n.starts_with("__append") && a.len() == 2 {
            if let (Some(holder), Some(held)) = (base_local(&a[0]), local_of(&a[1])) {
                self.edges.push((holder, held, pos));
            }
        }
        if let EK::Local(slot) = a[0].kind {
            self.touched.push(slot);
        }
        *n = form.to_string();
        e.ty = Type::Void;
    }

    fn block(&mut self, body: &mut Vec<Stmt>) {
        self.scopes.push(HashMap::new());
        self.block_noscope(body);
        self.scopes.pop();
    }

    fn block_noscope(&mut self, body: &mut Vec<Stmt>) {
        for s in body.iter_mut() {
            self.stmt(s);
        }
    }

    fn cond(&mut self, e: &mut Expr) {
        self.expr(e);
        self.want(e, &Type::Bool, "condition");
    }

    fn stmt(&mut self, s: &mut Stmt) {
        let pos = s.pos;
        match &mut s.kind {
            SK::Let(name, annot, e, slot) => {
                self.expr(e);
                let ty = match annot {
                    Some(t) => {
                        let t = t.clone();
                        self.valid_type(&t, pos, false);
                        lit_to_float(e, &t);
                        self.want(e, &t, &format!("value of '{}'", name));
                        t
                    }
                    None => match &e.ty {
                        Type::NoneT => {
                            self.error(pos, "E018", format!("cannot infer the type of '{}' from none", name), format!("write `var {} ?Type = none`", name));
                            Type::Err
                        }
                        Type::EmptyList => {
                            self.error(pos, "E018", format!("cannot infer the element type of '{}' from []", name), format!("write `{} := make([]T, 0)` with the element type, or `var {} []T = []`", name, name));
                            Type::Err
                        }
                        Type::Void => {
                            self.error(pos, "E012", "the right side returns nothing", "call it as a statement, without `:=`");
                            Type::Err
                        }
                        t => t.clone(),
                    },
                };
                *slot = self.declare(name, ty, pos);
                let held: Vec<usize> = match &e.kind {
                    EK::StructLit(_, fields) => fields.iter().filter_map(|f| local_of(&f.2)).collect(),
                    EK::EnumLit(_, items) | EK::ArrayLit(items) => items.iter().filter_map(local_of).collect(),
                    _ => Vec::new(),
                };
                for b in held {
                    self.edges.push((*slot, b, pos));
                }
            }
            SK::Assign(target, e) => {
                if has_call(target) && matches!(&e.kind, EK::Binary(_, l, _) if has_call(l)) {
                    self.error(pos, "E019", "compound assignment target contains a call", "store the call result in a variable first");
                }
                self.expr(e);
                let is_const = matches!(&target.kind, EK::Ident(n) if self.lookup(n).is_none() && self.consts.contains_key(n));
                if is_const {
                    self.error(pos, "E019", "cannot assign to a const", "use a local variable");
                    return;
                }
                match &mut target.kind {
                    EK::Ident(_) | EK::Field(..) => {
                        self.expr(target);
                        // `xs = append(xs, v)` stores the list where it already is. Only the
                        // call remains, in its statement form, and `xs` is not assigned.
                        if let EK::Call(n, a) = &e.kind {
                            if in_place(n).is_some() && !a.is_empty() && same_place(target, &a[0]) {
                                let t = target.ty.clone();
                                self.want(e, &t, "assigned value");
                                let value = std::mem::replace(e, int(0, pos));
                                s.kind = SK::Expr(value);
                                let SK::Expr(e) = &mut s.kind else { unreachable!() };
                                self.act_in_place(e, pos);
                                return;
                            }
                        }
                        if let EK::Local(slot) = target.kind {
                            self.assigned.push(slot);
                        }
                    }
                    EK::Index(obj, idx) => {
                        let ot = self.expr(obj);
                        self.expr(idx);
                        match ot {
                            Type::Map(k, v) => {
                                self.want(idx, &k, "map key");
                                lit_to_float(e, &v);
                                self.want(e, &v, "assigned value");
                                if let (Some(a), Some(b)) = (base_local(obj), local_of(e)) {
                                    self.edges.push((a, b, pos));
                                }
                                let args = vec![(**obj).clone(), (**idx).clone(), e.clone()];
                                s.kind = SK::Expr(call("__map_set", args, Type::Void, pos));
                                return;
                            }
                            Type::Slice(t) => {
                                self.want(idx, &Type::Int, "index");
                                target.ty = *t;
                            }
                            Type::Str => {
                                self.error(pos, "E019", "str is immutable", "build text in a []byte with append/push, then convert with str(buf)");
                                target.ty = Type::Err;
                            }
                            Type::Err => target.ty = Type::Err,
                            t => {
                                self.error(pos, "E012", format!("cannot index {}", t.show()), "only str, lists and maps are indexable");
                                target.ty = Type::Err;
                            }
                        }
                    }
                    _ => {
                        self.error(pos, "E019", "cannot assign to this expression", "assign to a variable, a field or an element");
                        return;
                    }
                }
                let t = target.ty.clone();
                lit_to_float(e, &t);
                self.want(e, &t, "assigned value");
                // Remember which local ends up stored inside which, for the cycle check.
                let appended = match &e.kind {
                    EK::Call(n, a) if n.starts_with("__append") && a.len() == 2 => local_of(&a[1]),
                    _ => None,
                };
                let holder = match &target.kind {
                    EK::Field(o, ..) | EK::Index(o, _) => base_local(o),
                    EK::Local(slot) if appended.is_some() => Some(*slot),
                    _ => None,
                };
                if let (Some(a), Some(b)) = (holder, appended.or_else(|| local_of(e))) {
                    self.edges.push((a, b, pos));
                }
            }
            SK::If(c, a, b) => {
                self.cond(c);
                self.block(a);
                self.block(b);
            }
            SK::IfLet(name, slot, e, a, b) => {
                self.expr(e);
                let inner = match &e.ty {
                    Type::Opt(t) => (**t).clone(),
                    Type::Err => Type::Err,
                    t => {
                        let t = t.show();
                        self.error(pos, "E012", format!("`if {} := ...` needs an optional value, got {}", name, t), "use a plain `if condition { }`");
                        Type::Err
                    }
                };
                self.scopes.push(HashMap::new());
                *slot = self.declare(name, inner, pos);
                self.block_noscope(a);
                self.scopes.pop();
                self.block(b);
            }
            SK::While(c, body) => {
                self.cond(c);
                self.loops += 1;
                self.block(body);
                self.loops -= 1;
            }
            SK::ForRange(name, slot, lo, hi, hislot, body) => {
                self.expr(lo);
                self.want(lo, &Type::Int, "range start");
                self.expr(hi);
                self.want(hi, &Type::Int, "range end");
                self.scopes.push(HashMap::new());
                *slot = self.declare(name, Type::Int, pos);
                *hislot = self.fresh();
                self.loops += 1;
                self.block_noscope(body);
                self.loops -= 1;
                self.scopes.pop();
            }
            SK::ForEach(idx, var, e, slots, body) => {
                let orig = e.clone();
                self.expr(e);
                if let Type::Chan(_) = e.ty {
                    // `for v in c { body }` receives until the channel is closed and empty:
                    // `if true { ch := c; while true { v := recv(ch) catch e { break }; body } }`.
                    if idx.is_some() {
                        self.error(pos, "E012", "a channel has no index", "write `for v in channel { }`");
                    }
                    let hidden = Expr::new(EK::Ident("#ch".into()), pos);
                    let get = Expr::new(EK::Call("#recv".into(), vec![hidden]), pos);
                    let stop = vec![Stmt { kind: SK::Break, pos }];
                    let first = Stmt { kind: SK::Let(var.clone(), None, Expr::new(EK::Catch(Box::new(get), "#e".into(), 0, stop), pos), 0), pos };
                    let mut inner = vec![first];
                    inner.append(body);
                    let lp = Stmt { kind: SK::While(Expr::new(EK::Bool(true), pos), inner), pos };
                    let bind = Stmt { kind: SK::Let("#ch".into(), None, orig, 0), pos };
                    s.kind = SK::If(Expr::new(EK::Bool(true), pos), vec![bind, lp], Vec::new());
                    self.stmt(s);
                    return;
                }
                if let Type::Map(k, v) = e.ty.clone() {
                    // Iterate a snapshot of the keys; with two names the second is the value.
                    if idx.is_some() && !matches!(e.kind, EK::Local(_) | EK::Global(_) | EK::Field(..)) {
                        self.error(pos, "E019", "`for k, v in` needs the map in a variable", "store the map in a variable first, then iterate it");
                    }
                    let map = e.clone();
                    *e = call("__map_keys", vec![map.clone()], Type::Slice(k.clone()), pos);
                    self.scopes.push(HashMap::new());
                    slots[0] = self.fresh();
                    slots[2] = self.fresh();
                    self.slot_types[slots[2]] = e.ty.clone();
                    let mut first = None;
                    match idx.take() {
                        Some(key) => {
                            slots[1] = self.declare(&key, (*k).clone(), pos);
                            let vslot = self.declare(var, (*v).clone(), pos);
                            let here = self.here(pos);
                            let key_expr = Expr::typed(EK::Local(slots[1]), pos, (*k).clone());
                            let get = call("__map_get", vec![map, key_expr, here], (*v).clone(), pos);
                            first = Some(Stmt { kind: SK::Let(var.clone(), None, get, vslot), pos });
                        }
                        None => slots[1] = self.declare(var, (*k).clone(), pos),
                    }
                    self.loops += 1;
                    self.block_noscope(body);
                    self.loops -= 1;
                    self.scopes.pop();
                    if let Some(st) = first {
                        body.insert(0, st);
                    }
                    return;
                }
                let elem = match &e.ty {
                    Type::Str => Type::Byte,
                    Type::Slice(t) => (**t).clone(),
                    Type::Err => Type::Err,
                    t => {
                        let t = t.show();
                        self.error(pos, "E012", format!("cannot iterate over {}", t), "iterate a slice, a str, or a range `a..b`");
                        Type::Err
                    }
                };
                self.scopes.push(HashMap::new());
                slots[0] = match idx {
                    Some(n) => self.declare(n, Type::Int, pos),
                    None => self.fresh(),
                };
                slots[1] = self.declare(var, elem, pos);
                slots[2] = self.fresh();
                self.slot_types[slots[2]] = e.ty.clone();
                self.loops += 1;
                self.block_noscope(body);
                self.loops -= 1;
                self.scopes.pop();
            }
            SK::Return(e) => {
                let ret = self.ret.clone();
                match e {
                    Some(e) => {
                        // `return f()` with a fallible f passes the error up, like `return f()?`.
                        if self.fallible && matches!(&e.kind, EK::Call(n, _) if self.sigs.get(&self.resolve(n, pos)).map_or(false, |s| s.fallible)) {
                            let inner = std::mem::replace(e, int(0, pos));
                            *e = Expr::new(EK::Try(Box::new(inner)), pos);
                        }
                        self.expr(e);
                        if ret == Type::Void {
                            self.error(pos, "E012", "this function returns nothing", "declare a return type: `fn f() int`");
                        } else {
                            lit_to_float(e, &ret);
                            self.want(e, &ret, "return value");
                        }
                    }
                    None => {
                        if ret != Type::Void {
                            self.error(pos, "E012", format!("missing return value of type {}", ret.show()), "write `return value`");
                        }
                    }
                }
            }
            SK::Fail(e) => {
                self.expr(e);
                self.want(e, &Type::Str, "error message");
                if !self.fallible {
                    self.error(pos, "E021", "`fail` needs a fallible function", "mark the return type with '!': `fn f() !int`");
                }
            }
            SK::Break | SK::Continue => {
                if self.loops == 0 {
                    self.error(pos, "E019", "break/continue outside of a loop", "");
                }
            }
            SK::Assert(e) => {
                self.cond(e);
                // Lower to `if !cond { fail/trap }`, adding the compared values to the message.
                let cond = std::mem::replace(e, int(0, pos));
                let detail = self.assert_detail(&cond);
                let here = self.here(pos);
                let failure = if self.is_test {
                    let mut msg = Expr::typed(EK::Str(b"assert failed at ".to_vec()), pos, Type::Str);
                    msg = call("__concat", vec![msg, here], Type::Str, pos);
                    if let Some(d) = detail {
                        msg = call("__concat", vec![msg, d], Type::Str, pos);
                    }
                    SK::Fail(msg)
                } else {
                    let mut msg = Expr::typed(EK::Str(b"assert failed".to_vec()), pos, Type::Str);
                    if let Some(d) = detail {
                        msg = call("__concat", vec![msg, d], Type::Str, pos);
                    }
                    SK::Expr(call("__trap", vec![msg, here], Type::Void, pos))
                };
                let not = Expr::typed(EK::Unary("!", Box::new(cond)), pos, Type::Bool);
                s.kind = SK::If(not, vec![Stmt { kind: failure, pos }], Vec::new());
            }
            SK::Expr(e) => {
                self.discard = true;
                self.expr(e);
                // `append(xs, v)`, `remove(xs, i)` and `push(buf, s)` change the list itself,
                // so as statements they need no result: they become calls that return nothing.
                self.act_in_place(e, pos);
            }
            SK::Match(e, arms, els, tmp) => {
                let t = self.expr(e);
                let en = match &t {
                    Type::Struct(n) if self.enums.contains_key(n) => Some(n.clone()),
                    Type::Err => None,
                    other => {
                        let other = other.show();
                        self.error(pos, "E012", format!("match needs an enum value, got {}", other), "use `if / else if` for other types");
                        None
                    }
                };
                *tmp = self.fresh();
                self.slot_types[*tmp] = t.clone();
                let variants = en.as_ref().map(|n| self.enums[n].clone()).unwrap_or_default();
                let mut seen: Vec<String> = Vec::new();
                for arm in arms.iter_mut() {
                    self.scopes.push(HashMap::new());
                    let found = variants.iter().position(|v| v.0 == arm.variant);
                    let tys: Vec<Type> = found.map(|i| variants[i].1.clone()).unwrap_or_default();
                    match found {
                        Some(i) => {
                            arm.tag = i;
                            if seen.contains(&arm.variant) {
                                self.error(arm.pos, "E024", format!("variant '{}' appears twice in this match", arm.variant), "keep one arm");
                            }
                            seen.push(arm.variant.clone());
                            if arm.binds.len() != tys.len() {
                                let shape = if tys.is_empty() { format!("`{} {{ }}`", arm.variant) } else { format!("`{}({}) {{ }}`", arm.variant, (0..tys.len()).map(|k| format!("v{}", k + 1)).collect::<Vec<_>>().join(", ")) };
                                self.error(arm.pos, "E013", format!("variant '{}' carries {} value(s), this arm names {}", arm.variant, tys.len(), arm.binds.len()), format!("write {}; use _ to ignore a value", shape));
                            }
                        }
                        None => {
                            if let Some(n) = &en {
                                let list: Vec<&str> = variants.iter().map(|v| v.0.as_str()).collect();
                                self.error(arm.pos, "E022", format!("enum {} has no variant '{}'", n, arm.variant), format!("variants: {}", list.join(", ")));
                            }
                        }
                    }
                    for (k, (name, slot)) in arm.binds.iter_mut().enumerate() {
                        let ty = tys.get(k).cloned().unwrap_or(Type::Err);
                        *slot = if name == "_" { self.fresh() } else { self.declare(name, ty, arm.pos) };
                    }
                    self.block_noscope(&mut arm.body);
                    self.scopes.pop();
                }
                match els {
                    Some(b) => self.block(b),
                    None => {
                        let missing: Vec<&str> = variants.iter().filter(|v| !seen.contains(&v.0)).map(|v| v.0.as_str()).collect();
                        if en.is_some() && !missing.is_empty() {
                            self.error(pos, "E024", format!("match does not cover: {}", missing.join(", ")), "add an arm for each, or a final `else { }` arm");
                        }
                    }
                }
            }
        }
    }

    /// For `assert a == b` and friends: an expression producing ": <a> == <b>" from the operands.
    /// The operands are evaluated a second time, only when the assertion has already failed.
    fn assert_detail(&mut self, cond: &Expr) -> Option<Expr> {
        let pos = cond.pos;
        let (op, l, r): (&str, &Expr, &Expr) = match &cond.kind {
            EK::Call(n, a) if n == "__streq" || n == "__eq" => ("==", &a[0], &a[1]),
            EK::Unary("!", inner) => match &inner.kind {
                EK::Call(n, a) if n == "__streq" || n == "__eq" => ("!=", &a[0], &a[1]),
                _ => return None,
            },
            EK::Binary(op, l, r) if matches!(*op, "==" | "!=" | "<" | "<=" | ">" | ">=") => match (&l.kind, &r.kind) {
                (EK::Call(n, a), _) if n == "__strcmp" => (*op, &a[0], &a[1]),
                // Enums without values compare by tag; show the variants.
                (EK::Len(x), EK::Len(y)) if matches!(x.ty, Type::Struct(_)) => (*op, &**x, &**y),
                _ => (*op, &**l, &**r),
            },
            _ => return None,
        };
        let printable = |t: &Type| !matches!(t, Type::Void | Type::Err | Type::NoneT | Type::EmptyList | Type::Ptr | Type::I32 | Type::Fn(..));
        if !printable(&l.ty) || !printable(&r.ty) {
            return None;
        }
        let lit = |s: String| Expr::typed(EK::Str(s.into_bytes()), pos, Type::Str);
        let show = |c: &mut Checker, e: &Expr| {
            let quoted = e.ty == Type::Str;
            // Long values are cut so that one failed assertion stays readable.
            let full = c.to_str(e.clone());
            let s = call("__clip", vec![full], Type::Str, pos);
            if quoted {
                let open = call("__concat", vec![lit("\"".into()), s], Type::Str, pos);
                call("__concat", vec![open, lit("\"".into())], Type::Str, pos)
            } else {
                s
            }
        };
        let left = show(self, l);
        let right = show(self, r);
        let mut msg = call("__concat", vec![lit(": ".into()), left], Type::Str, pos);
        msg = call("__concat", vec![msg, lit(format!(" {} ", op))], Type::Str, pos);
        Some(call("__concat", vec![msg, right], Type::Str, pos))
    }

    fn expr(&mut self, e: &mut Expr) -> Type {
        let fok = std::mem::replace(&mut self.fok, false);
        let discard = std::mem::replace(&mut self.discard, false);
        let pos = e.pos;
        let kind = std::mem::replace(&mut e.kind, EK::None);
        let (k, t) = self.expr_kind(kind, pos, fok, &e.ty, discard);
        e.kind = k;
        e.ty = t.clone();
        t
    }

    fn is_fallible_call(&self, e: &Expr) -> bool {
        matches!(&e.kind, EK::Call(n, _) if self.sigs.get(n).map_or(false, |s| s.fallible)) || matches!(&e.kind, EK::CallValue(f, _) if matches!(f.ty, Type::Fn(_, _, true)))
    }

    /// Type descriptor read by `__show` in the prelude.
    fn desc(&self, t: &Type) -> String {
        match t {
            Type::Float => "f".into(),
            Type::Bool => "b".into(),
            Type::Byte => "y".into(),
            Type::Str => "s".into(),
            Type::Slice(e) => format!("[{}", self.desc(e)),
            Type::Map(k, v) => format!("{{{}{}", self.desc(k), self.desc(v)),
            Type::Opt(e) => format!("?{}", self.desc(e)),
            Type::Struct(n) => format!("@{};", n),
            Type::Chan(_) => "c".into(),
            _ => "i".into(),
        }
    }

    /// Layout of the structs and enums that a value of type `t` can contain, for the copies
    /// made by `spawn` and `send`: "Name=S<type id>;T,T," or "Name=E<type id>;T,T,|T,|", one per line.
    fn copy_defs(&self, t: &Type) -> String {
        let mut seen: Vec<String> = Vec::new();
        let mut work = vec![t.clone()];
        let mut out = String::from("\n");
        while let Some(t) = work.pop() {
            match t {
                Type::Slice(e) | Type::Opt(e) | Type::Chan(e) => work.push(*e),
                Type::Map(k, v) => {
                    work.push(*k);
                    work.push(*v);
                }
                Type::Struct(n) if !seen.contains(&n) => {
                    seen.push(n.clone());
                    let tid = self.tids.get(&n).copied().unwrap_or(0);
                    if let Some(fs) = self.structs.get(&n) {
                        out.push_str(&format!("{}=S{};", n, tid));
                        for (_, ft) in fs {
                            out.push_str(&self.desc(ft));
                            out.push(',');
                            work.push(ft.clone());
                        }
                    } else if let Some(vs) = self.enums.get(&n) {
                        out.push_str(&format!("{}=E{};", n, tid));
                        for (_, tys) in vs {
                            for vt in tys {
                                out.push_str(&self.desc(vt));
                                out.push(',');
                                work.push(vt.clone());
                            }
                            out.push('|');
                        }
                    }
                    out.push('\n');
                }
                _ => {}
            }
        }
        out
    }

    /// The descriptor and the layouts that `__pack` and `__unpack` need for type `t`.
    fn copy_args(&self, t: &Type, pos: Pos) -> [Expr; 2] {
        [Expr::typed(EK::Str(self.desc(t).into_bytes()), pos, Type::Str), Expr::typed(EK::Str(self.copy_defs(t).into_bytes()), pos, Type::Str)]
    }

    /// Layout of every struct and enum, one per line, for `__show`.
    fn defs(&self) -> String {
        let mut out = String::from("\n");
        let mut names: Vec<&String> = self.structs.keys().collect();
        names.sort();
        for n in names {
            out.push_str(&format!("{}=S", n));
            for (f, t) in &self.structs[n] {
                out.push_str(&format!("{}:{},", f, self.desc(t)));
            }
            out.push('\n');
        }
        let mut names: Vec<&String> = self.enums.keys().collect();
        names.sort();
        for n in names {
            out.push_str(&format!("{}=E", n));
            for (v, tys) in &self.enums[n] {
                let ds: Vec<String> = tys.iter().map(|t| self.desc(t)).collect();
                out.push_str(&format!("{}({})|", v, ds.join(",")));
            }
            out.push('\n');
        }
        out
    }

    /// Converts a checked expression to str, for print, str() and interpolation.
    fn to_str(&mut self, e: Expr) -> Expr {
        let pos = e.pos;
        match &e.ty {
            Type::Str | Type::Err => e,
            Type::Int | Type::Byte => call("__itoa", vec![e], Type::Str, pos),
            Type::Bool => call("__btoa", vec![e], Type::Str, pos),
            Type::Float => call("__ftoa", vec![e], Type::Str, pos),
            Type::Slice(t) if **t == Type::Byte => call("__bstr", vec![e], Type::Str, pos),
            Type::Slice(_) | Type::Map(..) | Type::Opt(_) | Type::Struct(_) | Type::Chan(_) => {
                // Any other value prints through a runtime walk guided by a type descriptor.
                let desc = self.desc(&e.ty);
                let defs = self.defs();
                let d = Expr::typed(EK::Str(desc.into_bytes()), pos, Type::Str);
                let all = Expr::typed(EK::Str(defs.into_bytes()), pos, Type::Str);
                call("__show", vec![e, d, int(0, pos), all], Type::Str, pos)
            }
            t => {
                let fix = match t {
                    Type::Opt(_) => "unwrap the optional first: `x or \"default\"`",
                    Type::Struct(n) if self.enums.contains_key(n) => "an enum has no text form; use `match` and build the text per variant",
                    Type::Struct(_) => "convert the fields you need: \"${p.name}\"",
                    _ => "only int, float, byte, bool, str and []byte convert to str",
                };
                let t = t.show();
                self.error(pos, "E012", format!("cannot convert {} to str", t), fix);
                Expr::typed(EK::Str(Vec::new()), pos, Type::Str)
            }
        }
    }

    fn expr_kind(&mut self, kind: EK, pos: Pos, fok: bool, old_ty: &Type, discard: bool) -> (EK, Type) {
        match kind {
            EK::Int(v) => (EK::Int(v), Type::Int),
            EK::Float(v) => (EK::Float(v), Type::Float),
            EK::Str(s) => (EK::Str(s), Type::Str),
            EK::Bool(b) => (EK::Bool(b), Type::Bool),
            EK::None => (EK::None, Type::NoneT),
            EK::Interp(parts) => {
                let mut acc: Option<Expr> = None;
                for mut p in parts {
                    self.expr(&mut p);
                    let s = self.to_str(p);
                    acc = Some(match acc {
                        None => s,
                        Some(a) => call("__concat", vec![a, s], Type::Str, pos),
                    });
                }
                (acc.unwrap().kind, Type::Str)
            }
            EK::Ident(name) => {
                if let Some((slot, ty)) = self.lookup(&name) {
                    return (EK::Local(slot), ty);
                }
                if let Some(c) = self.consts.get(&name) {
                    return (c.kind.clone(), c.ty.clone());
                }
                if let Some((i, ty)) = self.globals.get(&name) {
                    return (EK::Global(*i), ty.clone());
                }
                if let Some((en, tag, tys)) = self.variants.get(&name).cloned() {
                    if tys.is_empty() {
                        return (EK::EnumLit(tag, Vec::new()), Type::Struct(en));
                    }
                    let shape: Vec<String> = tys.iter().map(|t| t.show()).collect();
                    self.error(pos, "E013", format!("variant '{}' carries {} value(s)", name, tys.len()), format!("write `{}({})` with values of those types", name, shape.join(", ")));
                    return (EK::Int(0), Type::Err);
                }
                // A function named without a call is a value of its function type.
                let fname = self.resolve(&name, pos);
                if let Some(sig) = self.sigs.get(&fname).cloned() {
                    if !sig.ext && (!fname.starts_with("__") || self.is_trusted(pos)) {
                        let ret = if sig.ret == Type::I32 { Type::Int } else { sig.ret.clone() };
                        let params = sig.params.iter().map(|p| p.1.clone()).collect();
                        return (EK::FuncRef(fname), Type::Fn(params, Box::new(ret), sig.fallible));
                    }
                }
                let mut names: Vec<String> = self.scopes.iter().flat_map(|s| s.keys().cloned()).collect();
                names.extend(self.consts.keys().cloned());
                let fix = if name == "None" || name == "nullptr" || name == "undefined" {
                    "the empty optional is `none`".to_string()
                } else if self.sigs.contains_key(&name) {
                    format!("'{}' is a function; call it: `{}(...)`", name, name)
                } else {
                    match nearest(&name, names.iter()) {
                        Some(s) => format!("did you mean `{}`?", s),
                        None => format!("declare it first: `{} := value`", name),
                    }
                };
                self.error(pos, "E010", format!("unknown name '{}'", name), fix);
                (EK::Int(0), Type::Err)
            }
            EK::Call(name, args) => self.call(name, args, pos, fok),
            EK::MethodCall(recv, name, args) => {
                // `Enum.Variant(x)` is the variant; anything else is `name(recv, args...)`.
                if let EK::Ident(n) = &recv.kind {
                    if self.lookup(n).is_none() && self.enums.contains_key(n) {
                        return self.call(name, args, pos, fok);
                    }
                }
                // `obj.handler(x)` calls a function stored in a field.
                let field_fn = match &recv.kind {
                    EK::Ident(n) => match self.lookup(n) {
                        Some((_, Type::Struct(sn))) => self.structs.get(&sn).map_or(false, |fs| fs.iter().any(|f| f.0 == name && matches!(f.1, Type::Fn(..)))),
                        _ => false,
                    },
                    _ => false,
                };
                if field_fn {
                    let mut callee = Expr::new(EK::Field(recv, name, 0), pos);
                    self.expr(&mut callee);
                    let mut args = args;
                    for a in args.iter_mut() {
                        self.expr(a);
                    }
                    return self.call_value(callee, args, pos, fok);
                }
                let mut all = vec![*recv];
                all.extend(args);
                self.call(name, all, pos, fok)
            }
            EK::Make(t, mut n) => {
                self.valid_type(&t, pos, false);
                self.expr(&mut n);
                self.want(&n, &Type::Int, "length");
                if let Type::Chan(_) = &t {
                    return (EK::Call("__chan_new".into(), Vec::new()), t);
                }
                if let Type::Map(k, v) = &t {
                    let kind = if **k == Type::Str { 1 } else { 0 };
                    let valref = if v.is_ref() || matches!(**v, Type::Opt(_)) { 1 } else { 0 };
                    return (EK::Call("__map_new".into(), vec![int(kind, pos), int(valref, pos)]), t);
                }
                let elem = match &t {
                    Type::Slice(e) => (**e).clone(),
                    _ => {
                        self.error(pos, "E012", "make needs a list, map or channel type", "write `make([]int, n)`, `make(map[str]int)` or `make(chan int)`");
                        Type::Int
                    }
                };
                if elem.is_ref() && !matches!(n.kind, EK::Int(0)) {
                    self.error(
                        pos,
                        "E012",
                        format!("make([]{}, n) with n > 0 would create empty references", elem.show()),
                        format!("create it empty with `make([]{}, 0)` and fill it with append, or use `[]?{}`", elem.show(), elem.show()),
                    );
                }
                let here = self.here(pos);
                let tid = if elem.is_ref() || matches!(elem, Type::Opt(_)) { 1 } else { 0 };
                (EK::Call("__mk".into(), vec![*n, int(elem.elem_size(), pos), here, int(tid, pos)]), t)
            }
            EK::Field(mut obj, name, _) => {
                // `Enum.Variant` names the variant.
                if let EK::Ident(n) = &obj.kind {
                    if self.lookup(n).is_none() && self.enums.contains_key(n) {
                        return self.expr_kind(EK::Ident(name), pos, fok, old_ty, discard);
                    }
                }
                let t = self.expr(&mut obj);
                match &t {
                    Type::Struct(s) if self.enums.contains_key(s) => {
                        self.error(pos, "E022", format!("{} is an enum and has no fields", s), "read its values with `match value { Variant(x) { ... } else { } }`");
                        (EK::Field(obj, name, 0), Type::Err)
                    }
                    Type::Struct(s) => {
                        let fields = self.structs.get(s).cloned().unwrap_or_default();
                        match fields.iter().position(|f| f.0 == name) {
                            Some(i) => {
                                let ft = fields[i].1.clone();
                                (EK::Field(obj, name, i), ft)
                            }
                            None => {
                                let list: Vec<&str> = fields.iter().map(|f| f.0.as_str()).collect();
                                self.error(pos, "E022", format!("{} has no field '{}'", s, name), format!("fields: {}", list.join(", ")));
                                (EK::Field(obj, name, 0), Type::Err)
                            }
                        }
                    }
                    Type::Err => (EK::Field(obj, name, 0), Type::Err),
                    Type::Opt(_) => {
                        self.error(pos, "E012", format!("cannot read '.{}' of an optional", name), "unwrap it first: `if v := x { v.field }`");
                        (EK::Field(obj, name, 0), Type::Err)
                    }
                    t => {
                        let fix = if name == "len" || name == "length" || name == "size" { "use `len(x)`" } else { "only structs have fields" };
                        self.error(pos, "E022", format!("{} has no fields", t.show()), fix);
                        (EK::Field(obj, name, 0), Type::Err)
                    }
                }
            }
            EK::Index(mut obj, mut idx) => {
                let t = self.expr(&mut obj);
                self.expr(&mut idx);
                if let Type::Map(k, v) = &t {
                    self.want(&idx, k, "map key");
                    let here = self.here(pos);
                    return (EK::Call("__map_get".into(), vec![*obj, *idx, here]), (**v).clone());
                }
                self.want(&idx, &Type::Int, "index");
                let et = match &t {
                    Type::Str => Type::Byte,
                    Type::Slice(e) => (**e).clone(),
                    Type::Err => Type::Err,
                    t => {
                        self.error(pos, "E012", format!("cannot index {}", t.show()), "only str, lists and maps are indexable");
                        Type::Err
                    }
                };
                (EK::Index(obj, idx), et)
            }
            EK::Range(mut obj, mut lo, hi) => {
                let t = self.expr(&mut obj);
                self.expr(&mut lo);
                self.want(&lo, &Type::Int, "range start");
                let hi = match hi {
                    Some(mut h) => {
                        self.expr(&mut h);
                        self.want(&h, &Type::Int, "range end");
                        *h
                    }
                    None => int(i64::MAX, pos),
                };
                let here = self.here(pos);
                let f = match &t {
                    Type::Str => "__substr",
                    Type::Slice(e) if **e == Type::Byte => "__substr",
                    Type::Slice(e) if e.is_ref() || matches!(**e, Type::Opt(_)) => "__subslicer",
                    Type::Slice(_) => "__subslice",
                    Type::Err => "__substr",
                    t => {
                        self.error(pos, "E012", format!("cannot slice {}", t.show()), "only str and slices can be sliced");
                        "__substr"
                    }
                };
                (EK::Call(f.into(), vec![*obj, *lo, hi, here]), t)
            }
            EK::StructLit(name, mut fields) => {
                let Some(def) = self.structs.get(&name).cloned() else {
                    let fix = match nearest(&name, self.structs.keys()) {
                        Some(s) => format!("did you mean `{}`?", s),
                        None => format!("define `struct {} {{ ... }}`", name),
                    };
                    self.error(pos, "E014", format!("unknown struct '{}'", name), fix);
                    return (EK::Int(0), Type::Err);
                };
                for (fname, idx, e) in fields.iter_mut() {
                    self.expr(e);
                    match def.iter().position(|f| f.0 == *fname) {
                        Some(i) => {
                            *idx = i;
                            lit_to_float(e, &def[i].1);
                            self.want(e, &def[i].1, &format!("field '{}'", fname));
                        }
                        None => {
                            let list: Vec<&str> = def.iter().map(|f| f.0.as_str()).collect();
                            self.error(e.pos, "E022", format!("{} has no field '{}'", name, fname), format!("fields: {}", list.join(", ")));
                        }
                    }
                }
                // Fields left out take the zero or empty value of their type, when one exists.
                let mut missing: Vec<&str> = Vec::new();
                for (i, (fname, ft)) in def.iter().enumerate() {
                    if fields.iter().any(|f| f.0 == *fname) {
                        continue;
                    }
                    let zero = match ft {
                        Type::Int | Type::Byte => Some(EK::Int(0)),
                        Type::Float => Some(EK::Float(0.0)),
                        Type::Bool => Some(EK::Bool(false)),
                        Type::Str => Some(EK::Str(Vec::new())),
                        Type::Slice(_) => Some(EK::ArrayLit(Vec::new())),
                        Type::Opt(_) => Some(EK::None),
                        Type::Map(k, v) => {
                            let valref = if v.is_ref() || matches!(**v, Type::Opt(_)) { 1 } else { 0 };
                            Some(EK::Call("__map_new".into(), vec![int(if **k == Type::Str { 1 } else { 0 }, pos), int(valref, pos)]))
                        }
                        _ => None,
                    };
                    match zero {
                        Some(k) => fields.push((fname.clone(), i, Expr::typed(k, pos, ft.clone()))),
                        None => missing.push(fname),
                    }
                }
                if !missing.is_empty() {
                    self.error(pos, "E022", format!("{} literal needs a value for: {}", name, missing.join(", ")), "struct and enum fields have no default; numbers, text, lists, maps and optionals may be left out");
                }
                let mut seen: Vec<&str> = Vec::new();
                let mut dups = Vec::new();
                for f in &fields {
                    if seen.contains(&f.0.as_str()) {
                        dups.push(f.0.clone());
                    }
                    seen.push(&f.0);
                }
                for f in dups {
                    self.error(pos, "E022", format!("field '{}' is set twice", f), "keep one value");
                }
                (EK::StructLit(name.clone(), fields), Type::Struct(name))
            }
            EK::ArrayLit(mut items) => {
                if items.is_empty() {
                    return (EK::ArrayLit(items), Type::EmptyList);
                }
                let mut elem = Type::Err;
                for (i, e) in items.iter_mut().enumerate() {
                    self.expr(e);
                    if i == 0 {
                        elem = e.ty.clone();
                        if elem == Type::NoneT || elem == Type::Void {
                            self.error(e.pos, "E018", "cannot infer the element type", "start from `make([]?Type, 0)` and append");
                            elem = Type::Err;
                        }
                    } else {
                        let t = elem.clone();
                        lit_to_float(e, &t);
                        self.want(e, &t, "list element");
                    }
                }
                (EK::ArrayLit(items), Type::Slice(Box::new(elem)))
            }
            EK::Unary(op, mut e) => {
                self.expr(&mut e);
                if op == "-" && e.ty == Type::Float {
                    return (EK::Unary(op, e), Type::Float);
                }
                let t = if op == "-" { Type::Int } else { Type::Bool };
                self.want(&e, &t, if op == "-" { "operand of '-'" } else { "operand of '!'" });
                (EK::Unary(op, e), t)
            }
            EK::Binary(op, mut l, mut r) => {
                let lt = self.expr(&mut l);
                let rt = self.expr(&mut r);
                if lt == Type::Err || rt == Type::Err {
                    let t = if matches!(op, "==" | "!=" | "<" | "<=" | ">" | ">=" | "&&" | "||") { Type::Bool } else { Type::Err };
                    return (EK::Binary(op, l, r), t);
                }
                if lt == Type::Float {
                    lit_to_float(&mut r, &Type::Float);
                }
                if rt == Type::Float {
                    lit_to_float(&mut l, &Type::Float);
                }
                let (lt, rt) = (l.ty.clone(), r.ty.clone());
                if (lt == Type::Float || rt == Type::Float) && lt != Type::Str && rt != Type::Str {
                    let cmp = matches!(op, "==" | "!=" | "<" | "<=" | ">" | ">=");
                    let out = if cmp { Type::Bool } else { Type::Float };
                    if lt != rt {
                        self.error(pos, "E012", format!("cannot mix {} and {} in '{}'", lt.show(), rt.show(), op), "convert one side with `float(x)` or `int(x)`");
                    } else if !cmp && !matches!(op, "+" | "-" | "*" | "/") {
                        self.error(pos, "E012", format!("operator '{}' does not work on float", op), "floats support + - * / and comparisons");
                    }
                    return (EK::Binary(op, l, r), out);
                }
                if matches!(op, "==" | "!=") && lt == rt {
                    if let Type::Struct(n) = &lt {
                        if let Some(vs) = self.enums.get(n) {
                            if vs.iter().all(|v| v.1.is_empty()) {
                                // Variants without values compare by tag.
                                let (lp, rp) = (l.pos, r.pos);
                                let a = Expr::typed(EK::Len(l), lp, Type::Int);
                                let b = Expr::typed(EK::Len(r), rp, Type::Int);
                                return (EK::Binary(op, Box::new(a), Box::new(b)), Type::Bool);
                            }
                        }
                    }
                }
                match op {
                    "+" if lt == Type::Str && rt == Type::Str => (EK::Call("__concat".into(), vec![*l, *r]), Type::Str),
                    "+" if lt == Type::Str || rt == Type::Str => {
                        // Text plus any value joins their text forms.
                        let a = self.to_str(*l);
                        let b = self.to_str(*r);
                        (EK::Call("__concat".into(), vec![a, b]), Type::Str)
                    }
                    "+" | "-" | "*" | "/" | "%" | "&" | "|" | "^" | "<<" | ">>" => {
                        self.want(&l, &Type::Int, &format!("left operand of '{}'", op));
                        self.want(&r, &Type::Int, &format!("right operand of '{}'", op));
                        (EK::Binary(op, l, r), Type::Int)
                    }
                    "==" | "!=" => {
                        let ok_opt = (matches!(lt, Type::Opt(_)) && rt == Type::NoneT) || (matches!(rt, Type::Opt(_)) && lt == Type::NoneT);
                        if lt == Type::Str && rt == Type::Str {
                            let eq = call("__streq", vec![*l, *r], Type::Bool, pos);
                            if op == "==" {
                                (eq.kind, Type::Bool)
                            } else {
                                (EK::Unary("!", Box::new(eq)), Type::Bool)
                            }
                        } else if ok_opt || (lt.is_intlike() && rt.is_intlike()) || (lt == Type::Bool && rt == Type::Bool) {
                            (EK::Binary(op, l, r), Type::Bool)
                        } else if (lt == Type::EmptyList && matches!(rt, Type::Slice(_))) || (rt == Type::EmptyList && matches!(lt, Type::Slice(_))) {
                            let list = if lt == Type::EmptyList { r } else { l };
                            let n = Expr::typed(EK::Len(list), pos, Type::Int);
                            (EK::Binary(op, Box::new(n), Box::new(int(0, pos))), Type::Bool)
                        } else if lt == rt || matches!(&lt, Type::Opt(t) if **t == rt) || matches!(&rt, Type::Opt(t) if **t == lt) {
                            // Lists, maps, structs and enums compare by content.
                            let wide = if matches!(rt, Type::Opt(_)) { rt.clone() } else { lt.clone() };
                            let d = Expr::typed(EK::Str(self.desc(&wide).into_bytes()), pos, Type::Str);
                            let defs = Expr::typed(EK::Str(self.defs().into_bytes()), pos, Type::Str);
                            let eq = call("__eq", vec![*l, *r, d, int(0, pos), defs], Type::Bool, pos);
                            if op == "==" {
                                (eq.kind, Type::Bool)
                            } else {
                                (EK::Unary("!", Box::new(eq)), Type::Bool)
                            }
                        } else {
                            self.error(pos, "E012", format!("cannot compare {} with {}", lt.show(), rt.show()), "both sides must have the same type");
                            (EK::Binary(op, l, r), Type::Bool)
                        }
                    }
                    "<" | "<=" | ">" | ">=" if lt == Type::Str && rt == Type::Str => {
                        let cmp = call("__strcmp", vec![*l, *r], Type::Int, pos);
                        (EK::Binary(op, Box::new(cmp), Box::new(int(0, pos))), Type::Bool)
                    }
                    "<" | "<=" | ">" | ">=" => {
                        self.want(&l, &Type::Int, &format!("left operand of '{}'", op));
                        self.want(&r, &Type::Int, &format!("right operand of '{}'", op));
                        (EK::Binary(op, l, r), Type::Bool)
                    }
                    _ => {
                        self.want(&l, &Type::Bool, &format!("left operand of '{}'", op));
                        self.want(&r, &Type::Bool, &format!("right operand of '{}'", op));
                        (EK::Binary(op, l, r), Type::Bool)
                    }
                }
            }
            EK::Try(mut inner) => {
                self.fok = true;
                let t = self.expr(&mut inner);
                if matches!(t, Type::Opt(_)) {
                    self.error(pos, "E020", "'?' is for errors, and this value is an optional", "unwrap it with `if v := value { ... }` or `value or default`");
                } else if t != Type::Err && !self.is_fallible_call(&inner) {
                    self.error(pos, "E020", "'?' applies only to a call of a fallible function", "remove the '?'");
                } else if !self.fallible {
                    self.error(
                        pos,
                        "E021",
                        "'?' needs a fallible function around it",
                        "mark this function's return type with '!' (for example `fn main() !`), or handle the error with `or default` / `catch e { }`",
                    );
                }
                (EK::Try(inner), t)
            }
            EK::Catch(mut inner, name, _, mut body) => {
                self.fok = true;
                let t = self.expr(&mut inner);
                if t != Type::Err && !self.is_fallible_call(&inner) {
                    self.error(pos, "E020", "`catch` applies only to a call of a fallible function", "remove the catch block");
                }
                self.scopes.push(HashMap::new());
                let slot = self.declare(&name, Type::Str, pos);
                self.block_noscope(&mut body);
                self.scopes.pop();
                // The block may finish with an expression of the call's type, which becomes the value.
                if let Some(SK::Expr(v)) = body.last_mut().map(|s| &mut s.kind) {
                    lit_to_float(v, &t);
                }
                let yields = matches!(body.last().map(|s| &s.kind), Some(SK::Expr(v)) if v.ty != Type::Void && self.assignable(v, &t));
                if t != Type::Void && t != Type::Err && !discard && !yields && !diverges(&body) {
                    self.error(
                        pos,
                        "E023",
                        format!("this catch block must end with a value of type {}, or leave with return, fail, break, continue or exit(code)", t.show()),
                        "for a plain fallback write `call() or default`; to keep the error text, assign it to a variable declared before the call",
                    );
                }
                (EK::Catch(inner, name, slot, body), t)
            }
            EK::Or(mut inner, mut d, _) => {
                self.fok = true;
                let t = self.expr(&mut inner);
                self.expr(&mut d);
                if let EK::Call(n, args) = &inner.kind {
                    if n == "__map_get" {
                        lit_to_float(&mut d, &t);
                        self.want(&d, &t, "default value");
                        let slot = call("__map_slot", vec![args[0].clone(), args[1].clone()], Type::Int, pos);
                        return (EK::MapOr(Box::new(slot), d), t);
                    }
                }
                if self.is_fallible_call(&inner) {
                    if t == Type::Void {
                        self.error(pos, "E020", "`or` needs a call that returns a value", "use `catch e { }` to handle the error of a call that returns nothing");
                    } else {
                        lit_to_float(&mut d, &t);
                        self.want(&d, &t, "default value");
                    }
                    return (EK::Or(inner, d, true), t);
                }
                match t {
                    Type::Opt(u) => {
                        lit_to_float(&mut d, &u);
                        self.want(&d, &u, "default value");
                        (EK::Or(inner, d, false), *u)
                    }
                    Type::Err => (EK::Or(inner, d, false), Type::Err),
                    Type::Bool => {
                        // `a or b` between booleans is `a || b`.
                        self.want(&d, &Type::Bool, "right operand of 'or'");
                        (EK::Binary("||", inner, d), Type::Bool)
                    }
                    t => {
                        self.error(pos, "E020", format!("`or` needs an optional, a map lookup or a fallible call on its left, got {}", t.show()), "for booleans use `||`");
                        (EK::Or(inner, d, false), t)
                    }
                }
            }
            // Nodes produced by this pass are already typed.
            k => (k, old_ty.clone()),
        }
    }

    /// A call through a function value. The arguments are already checked.
    fn call_value(&mut self, callee: Expr, mut args: Vec<Expr>, pos: Pos, fok: bool) -> (EK, Type) {
        let Type::Fn(params, ret, fallible) = callee.ty.clone() else {
            return (EK::Int(0), Type::Err);
        };
        if fallible && !fok {
            self.error(pos, "E020", "the error of this call is not handled", "add `?` to pass it up, `or default` for a fallback value, or `catch e { ... }`");
        }
        if args.len() != params.len() {
            self.error(pos, "E013", format!("this function takes {} argument(s), got {}", params.len(), args.len()), format!("its type is {}", callee.ty.show()));
            return (EK::Int(0), Type::Err);
        }
        for (a, t) in args.iter_mut().zip(params.iter()) {
            lit_to_float(a, t);
            self.want(a, t, "argument");
        }
        (EK::CallValue(Box::new(callee), args), *ret)
    }

    /// The function a call refers to: a program's own version of a library name wins in its files.
    fn resolve(&self, name: &str, pos: Pos) -> String {
        if !self.is_trusted(pos) {
            let own = format!("{}'", name);
            if self.sigs.contains_key(&own) {
                return own;
            }
        }
        name.to_string()
    }

    fn arity(&mut self, name: &str, args: &[Expr], n: usize, usage: &str, pos: Pos) -> bool {
        if args.len() != n {
            self.error(pos, "E013", format!("{} takes {} argument(s), got {}", name, n, args.len()), format!("usage: {}", usage));
            return false;
        }
        true
    }

    /// `spawn(f, value)`, `send(c, value)`, `recv(c)` and `close(c)`. The values cross to
    /// another thread as copies, built by `__pack` and `__unpack` from a type descriptor.
    fn thread_builtin(&mut self, name: &str, args: &mut Vec<Expr>, pos: Pos, fok: bool) -> Option<(EK, Type)> {
        let bad = Some((EK::Int(0), Type::Err));
        match name {
            "spawn" => {
                if args.is_empty() || args.len() > 2 {
                    self.error(pos, "E013", format!("spawn takes a function and at most one value, got {} argument(s)", args.len()), "usage: spawn(f, value); put several values in a struct");
                    return bad;
                }
                let f = args.remove(0);
                let (ps, fallible) = match &f.ty {
                    Type::Fn(ps, r, fallible) => {
                        if **r != Type::Void {
                            self.error(
                                pos,
                                "E012",
                                format!("spawn needs a function that returns nothing, got {}", f.ty.show()),
                                "send the result back through a channel: pass a `chan T` to the function and call `send(c, result)`",
                            );
                            return bad;
                        }
                        (ps.clone(), *fallible)
                    }
                    Type::Err => return bad,
                    t => {
                        let t = t.show();
                        self.error(pos, "E012", format!("spawn needs a function, got {}", t), "pass a function by its name: `spawn(work, value)`");
                        return bad;
                    }
                };
                if ps.len() != args.len() || ps.len() > 1 {
                    let fix = if ps.len() > 1 { "give the function one parameter, a struct that holds the values" } else if ps.is_empty() { "write `spawn(f)` for a function without parameters" } else { "write `spawn(f, value)`" };
                    self.error(pos, "E013", format!("spawn passes {} value(s), but the function takes {}", args.len(), ps.len()), fix);
                    return bad;
                }
                let mut kind = if fallible { 2 } else { 0 };
                let (arg, d) = match args.pop() {
                    Some(mut a) => {
                        lit_to_float(&mut a, &ps[0]);
                        self.want(&a, &ps[0], "value passed to the thread");
                        kind |= 1;
                        if crate::lower::counted(&ps[0]).is_some() {
                            kind |= 4;
                        }
                        let d = self.copy_args(&ps[0], pos);
                        (a, d)
                    }
                    None => (int(0, pos), self.copy_args(&Type::Int, pos)),
                };
                let [d, defs] = d;
                Some((EK::Call("__spawn".into(), vec![f, arg, int(kind, pos), d, defs]), Type::Int))
            }
            // http_serve(port, handler, state) of std/http: each worker gets a copy of state.
            "http_serve" if self.sigs.contains_key("__http_serve_with") => {
                let mut state = args.pop().unwrap();
                let f = args.pop().unwrap();
                let port = args.pop().unwrap();
                self.want(&port, &Type::Int, "port");
                let req = Type::Struct("Request".into());
                let resp = Type::Struct("Response".into());
                let st = match &f.ty {
                    Type::Fn(ps, r, false) if ps.len() == 2 && ps[0] == req && **r == resp => ps[1].clone(),
                    Type::Err => return bad,
                    t => {
                        let t = t.show();
                        self.error(pos, "E012", format!("http_serve with a state needs a handler fn(Request, T) Response, got {}", t), "write `fn handle(req Request, state T) Response` and call `http_serve(port, handle, state)`");
                        return bad;
                    }
                };
                lit_to_float(&mut state, &st);
                self.want(&state, &st, "state passed to the workers");
                if !fok {
                    self.error(pos, "E020", "the error of 'http_serve' is not handled", "add `?` to pass it up, `or default` for a fallback value, or `catch e { ... }`: `http_serve(...)?`");
                }
                let [d, defs] = self.copy_args(&st, pos);
                Some((EK::Call("__http_serve_with".into(), vec![port, f, state, d, defs]), Type::Void))
            }
            "wait" => {
                if args.len() != 1 {
                    self.error(pos, "E013", format!("wait takes 1 argument(s), got {}", args.len()), "usage: wait(thread), with the number that spawn returned");
                    return bad;
                }
                let t = args.pop().unwrap();
                self.want(&t, &Type::Int, "thread");
                let here = self.here(pos);
                Some((EK::Call("__wait".into(), vec![t, here]), Type::Void))
            }
            "send" | "recv" | "#recv" | "close" => {
                let n = if name == "send" { 2 } else { 1 };
                let usage = match name {
                    "send" => "send(channel, value)",
                    "close" => "close(channel)",
                    _ => "recv(channel)",
                };
                if args.len() != n {
                    self.error(pos, "E013", format!("{} takes {} argument(s), got {}", name, n, args.len()), format!("usage: {}", usage));
                    return bad;
                }
                let c = args.remove(0);
                let t = match &c.ty {
                    Type::Chan(t) => (**t).clone(),
                    Type::Err => return bad,
                    t => {
                        let t = t.show();
                        self.error(pos, "E012", format!("{} needs a channel, got {}", name, t), "create one with `make(chan T)`");
                        return bad;
                    }
                };
                match name {
                    "send" => {
                        let mut v = args.pop().unwrap();
                        lit_to_float(&mut v, &t);
                        self.want(&v, &t, "value sent");
                        let [d, defs] = self.copy_args(&t, pos);
                        let here = self.here(pos);
                        Some((EK::Call("__chan_send".into(), vec![c, v, d, defs, here]), Type::Void))
                    }
                    "close" => Some((EK::Call("__chan_close".into(), vec![c]), Type::Void)),
                    _ => {
                        if !fok {
                            self.error(pos, "E020", "the error of 'recv' is not handled", "add `?` to pass it up, `or default` for a fallback value, or `catch e { ... }`: `recv(...)?`");
                        }
                        let [d, defs] = self.copy_args(&t, pos);
                        Some((EK::Call("__chan_recv".into(), vec![c, d, defs]), t))
                    }
                }
            }
            _ => None,
        }
    }

    fn call(&mut self, name: String, mut args: Vec<Expr>, pos: Pos, fok: bool) -> (EK, Type) {
        for a in args.iter_mut() {
            self.expr(a);
        }
        let bad = (EK::Int(0), Type::Err);
        // A local variable holding a function is called like a function.
        if let Some((slot, fty @ Type::Fn(..))) = self.lookup(&name) {
            let callee = Expr::typed(EK::Local(slot), pos, fty);
            return self.call_value(callee, args, pos, fok);
        }
        // Names carried over from other languages map onto the Lychee builtins.
        let first = args.first().map(|a| a.ty.clone());
        let known = self.sigs.contains_key(&name);
        let name = match (name.as_str(), &first) {
            ("push", Some(Type::Slice(t))) if args.len() == 2 && (**t != Type::Byte || args[1].ty != Type::Str) => "append".to_string(),
            ("add" | "push_back", Some(Type::Slice(_))) if args.len() == 2 && !known => "append".to_string(),
            ("length" | "size" | "count", Some(Type::Str | Type::Slice(_) | Type::Map(..))) if args.len() == 1 && !known => "len".to_string(),
            ("to_string" | "toString" | "to_str" | "string", Some(_)) if args.len() == 1 && !known => "str".to_string(),
            ("contains" | "includes" | "has", Some(Type::Str)) if args.len() == 2 && !known => "__contains_str".to_string(),
            ("contains" | "includes" | "contains_key" | "has_key", Some(Type::Map(..))) if args.len() == 2 && !known => "has".to_string(),
            ("contains" | "includes" | "has", Some(Type::Slice(_))) if args.len() == 2 && !known => "__contains_list".to_string(),
            _ => name,
        };
        if name == "__contains_str" {
            let sub = args.pop().unwrap();
            let s = args.pop().unwrap();
            self.want(&sub, &Type::Str, "text to look for");
            let found = call("find", vec![s, sub], Type::Int, pos);
            return (EK::Binary(">=", Box::new(found), Box::new(int(0, pos))), Type::Bool);
        }
        if name == "__contains_list" {
            let mut v = args.pop().unwrap();
            let xs = args.pop().unwrap();
            if let Type::Slice(t) = &xs.ty {
                let t = (**t).clone();
                lit_to_float(&mut v, &t);
                self.want(&v, &t, "value to look for");
            }
            let d = Expr::typed(EK::Str(self.desc(&xs.ty).into_bytes()), pos, Type::Str);
            let defs = Expr::typed(EK::Str(self.defs().into_bytes()), pos, Type::Str);
            return (EK::Call("__list_has".into(), vec![xs, v, d, defs]), Type::Bool);
        }
        // Threads and channels. A program may define functions with these names; its own win.
        if !known || name == "#recv" || (name == "http_serve" && args.len() == 3) {
            if let Some(r) = self.thread_builtin(&name, &mut args, pos, fok) {
                return r;
            }
        }
        match name.as_str() {
            "print" | "println" => {
                // Several values print separated by spaces; none prints an empty line.
                let mut acc = Expr::typed(EK::Str(Vec::new()), pos, Type::Str);
                for (i, a) in args.into_iter().enumerate() {
                    let s = self.to_str(a);
                    acc = if i == 0 {
                        s
                    } else {
                        let sp = Expr::typed(EK::Str(b" ".to_vec()), pos, Type::Str);
                        let left = call("__concat", vec![acc, sp], Type::Str, pos);
                        call("__concat", vec![left, s], Type::Str, pos)
                    };
                }
                let s = acc;
                let f = if name == "print" { "__print" } else { "__println" };
                return (EK::Call(f.into(), vec![s]), Type::Void);
            }
            "str" => {
                if !self.arity(&name, &args, 1, "str(value)", pos) {
                    return bad;
                }
                let s = self.to_str(args.pop().unwrap());
                return (s.kind, Type::Str);
            }
            "len" => {
                if !self.arity(&name, &args, 1, "len(str_or_slice)", pos) {
                    return bad;
                }
                let a = args.pop().unwrap();
                if !matches!(a.ty, Type::Str | Type::Slice(_) | Type::Map(..) | Type::Err) {
                    self.error(pos, "E012", format!("len needs a str, list or map, got {}", a.ty.show()), "");
                }
                return (EK::Len(Box::new(a)), Type::Int);
            }
            "append" => {
                if !self.arity(&name, &args, 2, "xs = append(xs, value)", pos) {
                    return bad;
                }
                let v = args.pop().unwrap();
                let xs = args.pop().unwrap();
                let t = xs.ty.clone();
                match &t {
                    Type::Slice(e) => {
                        let e = (**e).clone();
                        let mut v = v;
                        lit_to_float(&mut v, &e);
                        self.want(&v, &e, "appended value");
                        let f = if e == Type::Byte {
                            "__append1"
                        } else if e.is_ref() || matches!(e, Type::Opt(_)) {
                            "__appendr"
                        } else {
                            "__append8"
                        };
                        return (EK::Call(f.into(), vec![xs, v]), t);
                    }
                    Type::Err => return bad,
                    _ => {
                        let fix = if t == Type::Str { "strings are immutable; concatenate with \"${a}${b}\" or use a []byte with push" } else { "" };
                        self.error(pos, "E012", format!("append needs a slice, got {}", t.show()), fix);
                        return bad;
                    }
                }
            }
            "sort" => {
                if !self.arity(&name, &args, 2, "sort(list, less)", pos) {
                    return bad;
                }
                let f = args.pop().unwrap();
                let xs = args.pop().unwrap();
                let ok = match (&xs.ty, &f.ty) {
                    (Type::Slice(t), Type::Fn(ps, r, false)) => **t != Type::Byte && ps.len() == 2 && ps[0] == **t && ps[1] == **t && **r == Type::Bool,
                    _ => false,
                };
                if !ok && xs.ty != Type::Err && f.ty != Type::Err {
                    let elem = match &xs.ty {
                        Type::Slice(t) => t.show(),
                        _ => "T".to_string(),
                    };
                    self.error(
                        pos,
                        "E012",
                        format!("sort needs a list and a function fn({}, {}) bool, got {} and {}", elem, elem, xs.ty.show(), f.ty.show()),
                        format!("write `fn before(a {}, b {}) bool {{ return a.key < b.key }}` and call `sort(list, before)`; for plain lists use sort_ints or sort_strs", elem, elem),
                    );
                    return bad;
                }
                return (EK::Call("__sort_by".into(), vec![xs, f]), Type::Void);
            }
            "remove" => {
                if !self.arity(&name, &args, 2, "xs = remove(xs, index)", pos) {
                    return bad;
                }
                let i = args.pop().unwrap();
                let xs = args.pop().unwrap();
                self.want(&i, &Type::Int, "index");
                let t = xs.ty.clone();
                return match &t {
                    Type::Slice(e) => {
                        let f = if **e == Type::Byte {
                            "__remove1"
                        } else if e.is_ref() || matches!(**e, Type::Opt(_)) {
                            "__remover"
                        } else {
                            "__remove8"
                        };
                        let here = self.here(pos);
                        (EK::Call(f.into(), vec![xs, i, here]), t)
                    }
                    Type::Err => bad,
                    _ => {
                        let fix = if matches!(t, Type::Map(..)) { "for a map use `delete(m, key)`" } else { "" };
                        self.error(pos, "E012", format!("remove needs a list, got {}", t.show()), fix);
                        bad
                    }
                };
            }
            "int" => {
                if !self.arity(&name, &args, 1, "int(byte_or_bool)", pos) {
                    return bad;
                }
                let a = args.pop().unwrap();
                if a.ty == Type::Float {
                    return (EK::Call("__f2i".into(), vec![a]), Type::Int);
                }
                if !matches!(a.ty, Type::Int | Type::Byte | Type::Bool | Type::Err) {
                    let fix = if a.ty == Type::Str { "use `parse_int(s)?`" } else { "" };
                    self.error(pos, "E012", format!("int() cannot convert {}", a.ty.show()), fix);
                }
                return (EK::Cast(Box::new(a)), Type::Int);
            }
            "float" => {
                if !self.arity(&name, &args, 1, "float(int)", pos) {
                    return bad;
                }
                let a = args.pop().unwrap();
                return match a.ty {
                    Type::Float => (a.kind, Type::Float),
                    Type::Int | Type::Byte | Type::Err => (EK::Call("__i2f".into(), vec![a]), Type::Float),
                    _ => {
                        let fix = if a.ty == Type::Str { "use `parse_float(s)?`" } else { "" };
                        self.error(pos, "E012", format!("float() cannot convert {}", a.ty.show()), fix);
                        (EK::Float(0.0), Type::Float)
                    }
                };
            }
            "sqrt" => {
                if !self.arity(&name, &args, 1, "sqrt(float)", pos) {
                    return bad;
                }
                let mut a = args.pop().unwrap();
                lit_to_float(&mut a, &Type::Float);
                self.want(&a, &Type::Float, "argument of sqrt()");
                return (EK::Call("__sqrt".into(), vec![a]), Type::Float);
            }
            "has" | "delete" | "keys" => {
                let n = if name == "keys" { 1 } else { 2 };
                let usage = match name.as_str() {
                    "has" => "has(map, key)",
                    "delete" => "delete(map, key)",
                    _ => "keys(map)",
                };
                if !self.arity(&name, &args, n, usage, pos) {
                    return bad;
                }
                let key = if n == 2 { args.pop() } else { None };
                let m = args.pop().unwrap();
                let (k, _) = match &m.ty {
                    Type::Map(k, v) => ((**k).clone(), (**v).clone()),
                    Type::Err => return bad,
                    t => {
                        let fix = if matches!(t, Type::Slice(_)) && name == "delete" { "for a list use `xs = remove(xs, index)`" } else { "" };
                        self.error(pos, "E012", format!("{} needs a map, got {}", name, t.show()), fix);
                        return bad;
                    }
                };
                if let Some(key) = &key {
                    self.want(key, &k, "map key");
                }
                return match name.as_str() {
                    "has" => (EK::Call("__map_has".into(), vec![m, key.unwrap()]), Type::Bool),
                    "delete" => (EK::Call("__map_del".into(), vec![m, key.unwrap()]), Type::Void),
                    _ => (EK::Call("__map_keys".into(), vec![m]), Type::Slice(Box::new(k))),
                };
            }
            "byte" => {
                if !self.arity(&name, &args, 1, "byte(int)", pos) {
                    return bad;
                }
                let a = args.pop().unwrap();
                self.want(&a, &Type::Int, "argument of byte()");
                return (EK::Binary("&", Box::new(a), Box::new(int(255, pos))), Type::Byte);
            }
            _ => {}
        }
        if let Some((en, tag, tys)) = self.variants.get(&name).cloned() {
            if args.len() != tys.len() {
                let shape: Vec<String> = tys.iter().map(|t| t.show()).collect();
                let form = if tys.is_empty() { format!("`{}` without parentheses", name) } else { format!("`{}({})`", name, shape.join(", ")) };
                self.error(pos, "E013", format!("variant '{}' carries {} value(s), got {}", name, tys.len(), args.len()), format!("write {}", form));
                return bad;
            }
            for (a, t) in args.iter_mut().zip(tys.iter()) {
                lit_to_float(a, t);
                self.want(a, t, &format!("value of variant {}", name));
            }
            return (EK::EnumLit(tag, args), Type::Struct(en));
        }
        if INTRINSICS.contains(&name.as_str()) {
            if !self.is_trusted(pos) {
                self.error(pos, "E050", format!("'{}' is reserved for the standard library", name), "");
                return bad;
            }
            let t = match name.as_str() {
                "__ld" | "__ldb" | "__addr" | "__tid" | "__call2" | "__callf" | "__syscall" => Type::Int,
                "__as_float" => Type::Float,
                "__as_str" | "__take_str" => Type::Str,
                "__as_bytes" | "__take_bytes" => Type::Slice(Box::new(Type::Byte)),
                _ => Type::Void,
            };
            return (EK::Call(name, args), t);
        }
        let name = self.resolve(&name, pos);
        let Some(sig) = self.sigs.get(&name).cloned() else {
            let fix = match name.as_str() {
                "printf" | "puts" | "echo" | "console" | "log" => "use `println(value)` with interpolation: println(\"x=${x}\")".to_string(),
                "string" | "to_string" | "itoa" | "toString" | "String" => "use `str(x)`".to_string(),
                "atoi" | "parseInt" | "to_int" | "parse" => "use `parse_int(s)?`".to_string(),
                "add" | "insert" | "push_back" => "use `xs = append(xs, value)`".to_string(),
                "pop" | "erase" | "splice" => "use `xs = remove(xs, index)`".to_string(),
                "contains_key" | "has_key" | "exists" => "use `has(m, key)`".to_string(),
                "pow" | "floor" | "ceil" | "round" => "not in the core library yet; write the loop or use int(x) to drop the fraction".to_string(),
                "sorted" | "sort_by" => "use `sort(xs, less)` with a function fn(T, T) bool, or `sort_ints(xs)` / `sort_strs(xs)`".to_string(),
                "length" | "size" | "count" => "use `len(x)`".to_string(),
                "index_of" | "indexOf" => "use `find(s, sub)`, which returns -1 when absent".to_string(),
                "get" => "read a map with `m[key] or default`".to_string(),
                "panic" | "abort" | "die" => "use `fail \"message\"` in a fallible function, or `exit(1)`".to_string(),
                _ => {
                    let hint = if self.lookup(&name).is_some() { Some(format!("'{}' is a variable, not a function", name)) } else { None };
                    hint.or_else(|| {
                        let cands: Vec<String> = self.sigs.keys().filter(|k| !k.starts_with("__")).map(|k| plain(k).to_string()).collect();
                        nearest(&name, cands.iter()).map(|s| format!("did you mean `{}`?", s))
                    })
                        .unwrap_or_else(|| "define it with `fn`, or import the module that has it (see `lychee spec`)".to_string())
                }
            };
            self.error(pos, "E011", format!("unknown function '{}'", name), fix);
            return bad;
        };
        if !self.is_trusted(pos) && name.starts_with("__") {
            self.error(pos, "E050", format!("'{}' is reserved for the standard library", name), "");
        }
        let ret = if sig.ret == Type::I32 { Type::Int } else { sig.ret.clone() };
        if sig.fallible && !fok {
            self.error(
                pos,
                "E020",
                format!("the error of '{}' is not handled", plain(&name)),
                format!("add `?` to pass it up, `or default` for a fallback value, or `catch e {{ ... }}`: `{}(...)?`", plain(&name)),
            );
        }
        if args.len() != sig.params.len() {
            let ps: Vec<String> = sig.params.iter().map(|p| format!("{} {}", p.0, p.1.show())).collect();
            self.error(pos, "E013", format!("{} takes {} argument(s), got {}", plain(&name), sig.params.len(), args.len()), format!("signature: fn {}({})", plain(&name), ps.join(", ")));
            return (EK::Call(name, args), ret);
        }
        let mut out = Vec::new();
        for (mut a, (pname, pt)) in args.into_iter().zip(sig.params.iter()) {
            lit_to_float(&mut a, pt);
            self.want(&a, pt, &format!("argument '{}' of {}", pname, plain(&name)));
            if *pt == Type::Ptr && matches!(a.ty, Type::Str | Type::Slice(_)) {
                let p = a.pos;
                out.push(Expr::typed(EK::DataPtr(Box::new(a)), p, Type::Int));
            } else {
                out.push(a);
            }
        }
        (EK::Call(name, out), ret)
    }
}
