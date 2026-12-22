//! Name resolution and type checking. Also lowers sugar (interpolation, string
//! operators, builtins) into plain calls so the code generator stays small.

use crate::ast::*;
use crate::diag::{nearest, Diag, Pos};
use crate::scope::{alias_for, is_private, shown, written as written_name};
use std::collections::{HashMap, HashSet};

#[derive(Clone)]
pub struct Sig {
    pub params: Vec<(String, Type)>,
    pub ret: Type,
    pub fallible: bool,
    pub ext: bool,
    /// Type parameters of a generic function; its parameter and result types mention them.
    pub tparams: Vec<String>,
}

/// The state of a function being checked. A function literal is checked in a frame of its
/// own while the frames of the functions around it wait in `Checker::outer`.
#[derive(Default)]
struct Frame {
    scopes: Vec<HashMap<String, (usize, Type)>>,
    nslots: usize,
    ret: Type,
    fallible: bool,
    loops: u32,
    is_test: bool,
    slot_types: Vec<Type>,
    assigned: Vec<usize>,
    touched: Vec<usize>,
    slot_names: Vec<String>,
    edges: Vec<(usize, usize, Pos)>,
    tenv: HashMap<String, Type>,
    known: HashMap<usize, String>,
    env: Option<(usize, String)>,
    captures: Vec<(String, Type, Expr)>,
    captured: Vec<usize>,
    infer_ret: bool,
    self_name: Option<String>,
}

impl Default for Type {
    fn default() -> Type {
        Type::Void
    }
}

/// An instance of a generic function, waiting to be checked.
struct Pending {
    func: Func,
    tenv: HashMap<String, Type>,
    known: HashMap<usize, String>,
    depth: usize,
    /// The result type as the generic function writes it, for messages.
    ret_text: String,
    /// Where a program first called a generic function of the standard library.
    site: Option<Pos>,
}

const BUILTINS: &[&str] = &["print", "println", "eprintln", "len", "append", "remove", "make", "str", "int", "byte", "float", "sqrt", "has", "delete", "keys", "sort"];
const INTRINSICS: &[&str] = &["__ld", "__st", "__ldb", "__stb", "__copy", "__addr", "__as_str", "__as_bytes", "__as_float", "__float_bits", "__take_str", "__take_bytes", "__inc", "__dec", "__tid", "__settid", "__fill", "__call2", "__callf", "__syscall", "__wide", "__ints", "__rotl32", "__wadd", "__wsub", "__wmul"];

pub struct Checker {
    pub diags: Vec<Diag>,
    /// Functions such as `fn usage() { eprintln("usage: ..."); exit(2) }`: a call never returns.
    nevers: HashSet<String>,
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
    /// Type arguments of the instance being checked, by parameter name.
    tenv: HashMap<String, Type>,
    /// Parameters of an instance that are bound to a known function: calls through them are direct.
    known: HashMap<usize, String>,
    /// For a function literal: the slot of its environment and the name of its struct.
    env: Option<(usize, String)>,
    /// What the function literal captures: name, type, and the value where it is created.
    captures: Vec<(String, Type, Expr)>,
    /// Slots of this function that a function literal has captured.
    captured: Vec<usize>,
    /// The result type of an arrow literal is taken from its first `return`.
    infer_ret: bool,
    /// The variable that a function literal is being bound to, for a better hint when it calls itself.
    self_name: Option<String>,
    /// Frames of the functions around the function literal being checked, outermost first.
    outer: Vec<Frame>,
    /// Name given to the variable whose value is the function literal checked next.
    binding: Option<String>,
    /// Expected type of the expression checked next, read by function literals, generic calls
    /// and the variants of generic enums.
    expect: Option<Type>,
    /// Generic functions, structs and enums as written.
    gfuncs: HashMap<String, Func>,
    gstructs: HashMap<String, StructDef>,
    genums: HashMap<String, EnumDef>,
    /// Instance name to its generic name and type arguments.
    inst_of: HashMap<String, (String, Vec<Type>)>,
    pending: Vec<Pending>,
    /// How many instances lie between the function being checked and a plain function.
    depth: usize,
    /// Functions, structs and enums created while checking: lifted literals, instances, environments.
    new_funcs: Vec<Func>,
    new_structs: Vec<StructDef>,
    new_enums: Vec<EnumDef>,
    /// Lifted literals whose last parameter is their environment.
    env_fns: HashSet<String>,
    nlambda: usize,
    /// While an instance of a standard library function is checked for a program: the place
    /// of the program's call and the function's name. Errors in the library point there.
    redirect: Option<(Pos, String)>,
    /// Per file: the names a user file sees, see scope.rs.
    file_scopes: Vec<Option<FileScope>>,
    exports: Vec<std::sync::Arc<HashMap<String, Vec<String>>>>,
    homes: HashMap<String, Vec<(u16, String)>>,
    /// Names defined by the standard library.
    std_names: HashSet<String>,
    /// File of each struct and enum, by internal name.
    type_files: HashMap<String, u16>,
    /// Set right before a name that was resolved already, through an import alias.
    qualified: bool,
    /// Set by a call written `x.f(...)`: a name this file does not see is looked for among
    /// the public functions of the file that defines the type of x.
    via_method: bool,
    /// Filled only for the language server.
    rec: Option<Record>,
    /// Index in `Program::funcs` of the function being checked. A recorded check keeps the
    /// functions as written; a function literal gets a number past their end.
    func: usize,
    /// The next number for a function literal in a recorded check.
    next_func: usize,
    /// `func` of each frame in `outer`.
    outer_funcs: Vec<usize>,
    /// Generic functions whose first instance was recorded already.
    recorded: HashSet<String>,
    /// Set while checking an instance or literal that the language server does not see.
    quiet: bool,
    /// Types already found convertible to JSON.
    json_ok: HashSet<String>,
    /// Files of generated code, `<json>`, past the end of `Program::files`.
    gen_files: usize,
}

/// What the language server learns from a check: every local declaration and every
/// checked expression. Normal compiles do not record anything.
#[derive(Default)]
pub struct Record {
    pub decls: Vec<Decl>,
    pub notes: Vec<Note>,
}

/// A local variable or parameter. `pos` is where its statement starts.
pub struct Decl {
    pub func: usize,
    pub slot: usize,
    pub name: String,
    pub ty: Type,
    pub pos: Pos,
}

/// One checked expression: how it was written, its type and what its name refers to.
pub struct Note {
    pub pos: Pos,
    pub func: usize,
    pub written: Written,
    pub ty: Type,
    pub target: Target,
}

pub enum Written {
    Expr,
    Name(String),
    Call(String),
    /// `.name`; the position is that of the dot.
    Field(String),
    Method(String),
    Struct(String),
}

pub enum Target {
    None,
    /// A slot of the function the note belongs to.
    Local(usize),
    Func(String),
    /// Struct name and field index.
    Field(String, usize),
    Variant(String),
}

fn written(k: &EK) -> Written {
    match k {
        EK::Ident(n) => Written::Name(n.clone()),
        EK::Call(n, _) | EK::GenCall(n, _, _) => Written::Call(n.clone()),
        EK::Field(_, n, _) => Written::Field(n.clone()),
        EK::MethodCall(_, n, _) => Written::Method(n.clone()),
        EK::StructLit(n, _) => Written::Struct(n.clone()),
        _ => Written::Expr,
    }
}

pub fn check(prog: &mut Program) -> Vec<Diag> {
    run(prog, None).0
}

/// Like `check`, and also records declarations and expression types for the language server.
pub fn check_recorded(prog: &mut Program) -> (Vec<Diag>, Record) {
    let (diags, rec) = run(prog, Some(Record::default()));
    (diags, rec.unwrap_or_default())
}

fn run(prog: &mut Program, rec: Option<Record>) -> (Vec<Diag>, Option<Record>) {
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
        rec,
        func: 0,
        next_func: prog.funcs.len(),
        outer_funcs: Vec::new(),
        recorded: HashSet::new(),
        quiet: false,
        tenv: HashMap::new(),
        known: HashMap::new(),
        env: None,
        captures: Vec::new(),
        captured: Vec::new(),
        infer_ret: false,
        self_name: None,
        outer: Vec::new(),
        binding: None,
        expect: None,
        gfuncs: HashMap::new(),
        gstructs: HashMap::new(),
        genums: HashMap::new(),
        inst_of: HashMap::new(),
        pending: Vec::new(),
        depth: 0,
        new_funcs: Vec::new(),
        new_structs: Vec::new(),
        new_enums: Vec::new(),
        env_fns: HashSet::new(),
        nlambda: 0,
        redirect: None,
        json_ok: HashSet::new(),
        gen_files: 0,
        file_scopes: prog.scopes.clone(),
        exports: prog.exports.clone(),
        homes: prog.homes.clone(),
        std_names: HashSet::new(),
        type_files: HashMap::new(),
        qualified: false,
        via_method: false,
        nevers: HashSet::new(),
    };
    // Names of the standard library, and the file of every type.
    for f in &prog.funcs {
        if prog.trusted[f.pos.file as usize] {
            c.std_names.insert(f.name.clone());
        }
    }
    for s in &prog.structs {
        c.type_files.insert(s.name.clone(), s.pos.file);
        if prog.trusted[s.pos.file as usize] {
            c.std_names.insert(s.name.clone());
        }
    }
    for e in &prog.enums {
        c.type_files.insert(e.name.clone(), e.pos.file);
        if prog.trusted[e.pos.file as usize] {
            c.std_names.insert(e.name.clone());
            c.std_names.extend(e.variants.iter().map(|v| v.0.clone()));
        }
    }
    for (n, e) in &prog.consts {
        if prog.trusted[e.pos.file as usize] {
            c.std_names.insert(n.clone());
        }
    }
    // Types as written in the definitions of user files become internal names.
    for s in prog.structs.iter_mut() {
        for k in 0..s.fields.len() {
            s.fields[k].1 = c.tr_type_with(&s.fields[k].1, s.pos, &s.tparams);
        }
    }
    for e in prog.enums.iter_mut() {
        for v in 0..e.variants.len() {
            for k in 0..e.variants[v].1.len() {
                e.variants[v].1[k] = c.tr_type_with(&e.variants[v].1[k], e.pos, &e.tparams);
            }
        }
    }
    for f in prog.funcs.iter_mut() {
        for k in 0..f.params.len() {
            f.params[k].1 = c.tr_type_with(&f.params[k].1, f.pos, &f.tparams);
        }
        f.ret = c.tr_type_with(&f.ret, f.pos, &f.tparams);
    }
    for s in &prog.structs {
        if !type_like(&s.name) {
            c.error(s.pos, "E014", format!("struct name '{}' must start with an uppercase letter", s.name), "capitalize the name");
        }
        let twice = if s.tparams.is_empty() {
            c.gstructs.contains_key(&s.name) || c.structs.insert(s.name.clone(), s.fields.clone()).is_some()
        } else {
            c.structs.contains_key(&s.name) || c.gstructs.insert(s.name.clone(), s.clone()).is_some()
        };
        if twice {
            c.error(s.pos, "E015", format!("struct '{}' is defined twice", s.name), "remove or rename one definition");
        }
    }
    for e in &prog.enums {
        if !type_like(&e.name) {
            c.error(e.pos, "E014", format!("enum name '{}' must start with an uppercase letter", e.name), "capitalize the name");
        }
        let dup = c.structs.contains_key(&e.name)
            || c.gstructs.contains_key(&e.name)
            || if e.tparams.is_empty() { c.genums.contains_key(&e.name) || c.enums.insert(e.name.clone(), e.variants.clone()).is_some() } else { c.enums.contains_key(&e.name) || c.genums.insert(e.name.clone(), e.clone()).is_some() };
        if dup {
            c.error(e.pos, "E015", format!("type '{}' is defined twice", e.name), "remove or rename one definition");
        }
        for (i, (v, tys)) in e.variants.iter().enumerate() {
            if !v.as_bytes()[0].is_ascii_uppercase() {
                c.error(e.pos, "E014", format!("variant name '{}' must start with an uppercase letter", v), "capitalize the name");
            }
            if c.structs.contains_key(v) || c.gstructs.contains_key(v) || c.variants.insert(v.clone(), (e.name.clone(), i, tys.clone())).is_some() {
                c.error(e.pos, "E015", format!("the name '{}' is already used by another variant or struct", v), "variant names are global; pick a distinct name");
            }
        }
    }
    // Field types are resolved where they are written: a generic type with arguments becomes
    // the name of its instance. The fields of a generic definition are checked with its type
    // parameters standing for any type.
    for s in prog.structs.iter_mut() {
        let poison = poison_env(&s.name, &s.tparams);
        for k in 0..s.fields.len() {
            let t = c.subst_with(&s.fields[k].1, &poison, s.pos);
            c.valid_type(&t, s.pos, false);
            if s.tparams.is_empty() {
                s.fields[k].1 = t;
            }
        }
        if s.tparams.is_empty() {
            c.structs.insert(s.name.clone(), s.fields.clone());
        }
    }
    for e in prog.enums.iter_mut() {
        let poison = poison_env(&e.name, &e.tparams);
        for v in 0..e.variants.len() {
            for k in 0..e.variants[v].1.len() {
                let t = c.subst_with(&e.variants[v].1[k], &poison, e.pos);
                c.valid_type(&t, e.pos, false);
                if e.tparams.is_empty() {
                    e.variants[v].1[k] = t;
                }
            }
        }
        if e.tparams.is_empty() && !c.structs.contains_key(&e.name) {
            c.enums.insert(e.name.clone(), e.variants.clone());
            for (i, (v, tys)) in e.variants.iter().enumerate() {
                if let Some(x) = c.variants.get_mut(v) {
                    if x.0 == e.name {
                        *x = (e.name.clone(), i, tys.clone());
                    }
                }
            }
        }
    }
    for (i, (name, t)) in prog.globals.iter().enumerate() {
        c.globals.insert(name.clone(), (i, t.clone()));
    }
    for (name, e) in prog.consts.iter_mut() {
        let ty = match e.kind {
            EK::Int(_) => Type::Int,
            EK::Float(_) => Type::Float,
            EK::Str(_) => Type::Str,
            EK::Bool(_) => Type::Bool,
            _ => {
                c.error(e.pos, "E016", format!("const '{}' must be a literal number, string or bool", name), "compute other values inside a function; for a list write `fn names() []str { return [\"a\", \"b\"] }`");
                Type::Err
            }
        };
        e.ty = ty;
        c.consts.insert(name.clone(), e.clone());
    }
    for f in prog.funcs.iter_mut() {
        let trusted = c.trusted[f.pos.file as usize];
        if !trusted && f.name.starts_with("__") && !f.is_test {
            c.error(f.pos, "E050", "names starting with '__' are reserved for the standard library", "rename the function");
        }
        if BUILTINS.contains(&plain(&f.name)) {
            c.error(f.pos, "E015", format!("'{}' is a builtin and cannot be redefined", f.name), "rename the function");
        }
        // The signature of a generic function keeps its type parameters; any other one is resolved.
        let poison = poison_env("", &f.tparams);
        for k in 0..f.params.len() {
            let t = c.subst_with(&f.params[k].1, &poison, f.pos);
            c.valid_type(&t, f.pos, f.ext.is_some());
            if f.tparams.is_empty() {
                f.params[k].1 = t;
            }
        }
        if f.ret != Type::Void {
            let t = c.subst_with(&f.ret, &poison, f.pos);
            c.valid_type(&t, f.pos, f.ext.is_some());
            if f.tparams.is_empty() {
                f.ret = t;
            }
        }
        let sig = Sig { params: f.params.clone(), ret: f.ret.clone(), fallible: f.fallible, ext: f.ext.is_some(), tparams: f.tparams.clone() };
        if c.sigs.insert(f.name.clone(), sig).is_some() {
            c.error(f.pos, "E015", format!("function '{}' is defined twice", plain(&f.name)), "remove or rename one definition");
        }
        if !f.tparams.is_empty() {
            c.gfuncs.insert(f.name.clone(), f.clone());
        }
    }
    c.find_nevers(&prog.funcs);
    // The language server sees the functions as written: generic ones keep their place and
    // the notes of their first instance, and lifted literals are numbered past the end.
    let recording = c.rec.is_some();
    let gindex: HashMap<String, usize> = prog.funcs.iter().enumerate().filter(|(_, f)| !f.tparams.is_empty()).map(|(i, f)| (f.name.clone(), i)).collect();
    // The functions of the program are all checked; of the library, the ones that the program
    // reaches, each when a checked body first names it.
    let all = check_everything();
    let index: HashMap<String, usize> = prog.funcs.iter().enumerate().map(|(i, f)| (f.name.clone(), i)).collect();
    let mut reach = Reach { index, wanted: vec![false; prog.funcs.len()], todo: Vec::new() };
    for (i, f) in prog.funcs.iter().enumerate() {
        if all || !c.trusted[f.pos.file as usize] {
            reach.want(i);
        }
    }
    for name in crate::lower::ROOTS {
        reach.name(name);
    }
    // Instances of generic functions come in the order they were first called.
    let (mut t, mut k, mut lifted) = (0, 0, 0);
    loop {
        if t < reach.todo.len() {
            let fi = reach.todo[t];
            t += 1;
            let f = &mut prog.funcs[fi];
            if f.ext.is_some() || !f.tparams.is_empty() {
                continue;
            }
            // The language server reports on the program. The library is not checked again at
            // every edit, except for its generic functions, whose errors are those of a call.
            if recording && !all && c.trusted[f.pos.file as usize] {
                continue;
            }
            let ret_text = f.ret.show();
            c.redirect = None;
            c.func = fi;
            c.quiet = false;
            c.check_func(f, HashMap::new(), HashMap::new(), 0, ret_text);
            reach.body(&f.body);
            continue;
        }
        if lifted < c.new_funcs.len() {
            reach.body(&c.new_funcs[lifted].body);
            lifted += 1;
            continue;
        }
        if k == c.pending.len() {
            break;
        }
        let p = std::mem::replace(&mut c.pending[k], Pending { func: empty_func(), tenv: HashMap::new(), known: HashMap::new(), depth: 0, ret_text: String::new(), site: None });
        let mut f = p.func;
        c.redirect = p.site.map(|s| (s, plain(&f.name).to_string()));
        if recording {
            let g = f.name.split('[').next().unwrap_or("").to_string();
            // Generated functions (JSON conversions) have no place in the source.
            c.quiet = !c.recorded.insert(g.clone()) || !gindex.contains_key(&g);
            c.func = gindex.get(&g).copied().unwrap_or(usize::MAX);
        }
        c.check_func(&mut f, p.tenv, p.known, p.depth, p.ret_text);
        reach.body(&f.body);
        if !recording {
            prog.funcs.push(f);
        }
        k += 1;
    }
    if recording {
        return (c.diags, c.rec);
    }
    // Only instances of generic definitions are compiled, and only what was checked.
    let mut i = 0;
    prog.funcs.retain(|f| {
        i += 1;
        f.tparams.is_empty() && (f.ext.is_some() || i > reach.wanted.len() || reach.wanted[i - 1])
    });
    prog.structs.retain(|s| s.tparams.is_empty());
    prog.enums.retain(|e| e.tparams.is_empty());
    prog.funcs.append(&mut c.new_funcs);
    for _ in 0..c.gen_files {
        prog.files.push("<json>".to_string());
        prog.trusted.push(true);
    }
    prog.structs.append(&mut c.new_structs);
    prog.enums.append(&mut c.new_enums);
    (c.diags, c.rec)
}

/// LYCHEE_CHECK=all checks every function of the library, for those who work on it.
pub fn check_everything() -> bool {
    std::env::var("LYCHEE_CHECK").map_or(false, |v| v == "all")
}

/// The functions of the program that a checked body names, in the order they were met.
struct Reach {
    index: HashMap<String, usize>,
    wanted: Vec<bool>,
    todo: Vec<usize>,
}

impl Reach {
    fn want(&mut self, i: usize) {
        if !std::mem::replace(&mut self.wanted[i], true) {
            self.todo.push(i);
        }
    }

    fn name(&mut self, name: &str) {
        if let Some(&i) = self.index.get(name) {
            self.want(i);
        }
    }

    fn body(&mut self, body: &[Stmt]) {
        crate::lower::called(body, &mut |name| self.name(name));
    }
}

/// Finds a variable for a function literal in frame `k` or the frames around it. A local of an
/// enclosing function is captured: every literal between it and frame `k` gets it in its
/// environment, and the expression reads it from there.
fn resolve_in(frames: &mut [Frame], k: usize, name: &str, pos: Pos) -> Option<(EK, Type)> {
    if let Some((slot, ty)) = frames[k].scopes.iter().rev().find_map(|s| s.get(name).cloned()) {
        return Some((EK::Local(slot), ty));
    }
    let (env, env_name) = frames[k].env.clone()?;
    let at = |i: usize| {
        let obj = Expr::typed(EK::Local(env), pos, Type::Struct(env_name.clone()));
        EK::Field(Box::new(obj), name.to_string(), i)
    };
    if let Some(i) = frames[k].captures.iter().position(|c| c.0 == name) {
        return Some((at(i + 1), frames[k].captures[i].1.clone()));
    }
    if k == 0 {
        return None;
    }
    let (kind, ty) = resolve_in(frames, k - 1, name, pos)?;
    if let EK::Local(s) = kind {
        frames[k - 1].captured.push(s);
    }
    frames[k].captures.push((name.to_string(), ty.clone(), Expr::typed(kind, pos, ty.clone())));
    Some((at(frames[k].captures.len()), ty))
}

/// The locals whose values end up inside the value of this expression when it is stored.
fn held_locals(e: &Expr) -> Vec<usize> {
    match &e.kind {
        EK::Local(s) => vec![*s],
        EK::Closure(_, _, vals) => vals.iter().filter_map(local_of).collect(),
        _ => Vec::new(),
    }
}

/// Binds every type parameter of a generic definition to the poison type, so that its types
/// can be checked once for the names they use. The definition's own name stands for itself.
fn poison_env(name: &str, tparams: &[String]) -> HashMap<String, Type> {
    let mut env: HashMap<String, Type> = tparams.iter().map(|t| (t.clone(), Type::Err)).collect();
    if !tparams.is_empty() && !name.is_empty() {
        env.insert(name.to_string(), Type::Err);
    }
    env
}

fn empty_func() -> Func {
    Func {
        name: String::new(),
        tparams: Vec::new(),
        params: Vec::new(),
        ret: Type::Void,
        fallible: false,
        body: Vec::new(),
        pos: Pos::default(),
        is_test: false,
        test_name: String::new(),
        ext: None,
        sym: String::new(),
        unread: None,
        nslots: 0,
        slot_types: Vec::new(),
        assigned: Vec::new(),
    }
}

/// True when the body assigns to the variable `name` (as written, before checking).
fn assigns(body: &[Stmt], name: &str) -> bool {
    body.iter().any(|s| match &s.kind {
        SK::Assign(Expr { kind: EK::Ident(n), .. }, _) => n == name,
        SK::If(_, a, b) | SK::IfLet(_, _, _, a, b) => assigns(a, name) || assigns(b, name),
        SK::While(_, b) | SK::ForRange(_, _, _, _, _, b) | SK::ForEach(_, _, _, _, b) => assigns(b, name),
        SK::Match(_, arms, els, _) => arms.iter().any(|a| assigns(&a.body, name)) || els.as_ref().map_or(false, |b| assigns(b, name)),
        _ => false,
    })
}

/// True when control never continues past the end of the block. `nevers` holds the program's own
/// functions that always end in `exit`.
fn diverges(body: &[Stmt], nevers: &HashSet<String>) -> bool {
    match body.last().map(|s| &s.kind) {
        Some(SK::Return(_)) | Some(SK::Fail(_)) | Some(SK::Break) | Some(SK::Continue) => true,
        Some(SK::If(_, a, b)) | Some(SK::IfLet(_, _, _, a, b)) => !b.is_empty() && diverges(a, nevers) && diverges(b, nevers),
        Some(SK::Expr(e)) => matches!(&e.kind, EK::Call(n, _) if n == "exit" || n == "__trap" || n == "ExitProcess" || nevers.contains(n)),
        Some(SK::While(c, b)) => matches!(c.kind, EK::Bool(true)) && !has_break(b),
        // Without `else` the checker has already required every variant.
        Some(SK::Match(_, arms, els, _)) => arms.iter().all(|a| diverges(&a.body, nevers)) && els.as_ref().map_or(true, |b| diverges(b, nevers)),
        _ => false,
    }
}

fn has_return(body: &[Stmt]) -> bool {
    body.iter().any(|s| match &s.kind {
        SK::Return(_) => true,
        SK::If(_, a, b) | SK::IfLet(_, _, _, a, b) => has_return(a) || has_return(b),
        SK::While(_, b) | SK::ForRange(_, _, _, _, _, b) | SK::ForEach(_, _, _, _, b) => has_return(b),
        SK::Match(_, arms, els, _) => arms.iter().any(|a| has_return(&a.body)) || els.as_ref().map_or(false, |b| has_return(b)),
        _ => false,
    })
}

fn has_break(body: &[Stmt]) -> bool {
    body.iter().any(|s| match &s.kind {
        SK::Break => true,
        SK::If(_, a, b) | SK::IfLet(_, _, _, a, b) => has_break(a) || has_break(b),
        SK::Match(_, arms, els, _) => arms.iter().any(|a| has_break(&a.body)) || els.as_ref().map_or(false, |b| has_break(b)),
        _ => false,
    })
}

/// `a` followed by `b` as one text. A chain of joins becomes one call of up to four parts,
/// which allocates once: "${a} ${b}" is `__concat3(a, " ", b)`.
fn concat(a: Expr, b: Expr, pos: Pos) -> Expr {
    match a.kind {
        EK::Call(n, mut args) if (n == "__concat" || n == "__concat3") && args.len() < 4 => {
            args.push(b);
            let name = if args.len() == 3 { "__concat3" } else { "__concat4" };
            call(name, args, Type::Str, pos)
        }
        kind => call("__concat", vec![Expr { kind, pos: a.pos, ty: a.ty }, b], Type::Str, pos),
    }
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

/// `t` with float in the place of int, for a number or a list of numbers at any depth.
fn as_floats(t: &Type) -> Type {
    match t {
        Type::Int | Type::Byte => Type::Float,
        Type::Slice(e) => Type::Slice(Box::new(as_floats(e))),
        _ => t.clone(),
    }
}

/// Whether `lit_to_float` can give `e` the type `to`, a float or a list of floats.
fn fits_floats(e: &Expr, to: &Type) -> bool {
    match (to, &e.kind) {
        _ if e.ty == *to => true,
        (Type::Float, _) => matches!(e.ty, Type::Int | Type::Byte),
        (Type::Slice(t), EK::ArrayLit(items)) => items.iter().all(|i| fits_floats(i, t)),
        _ => false,
    }
}

/// A list of floats, or of lists of floats.
fn is_float_list(t: &Type) -> bool {
    matches!(t, Type::Slice(e) if **e == Type::Float || is_float_list(e))
}

/// A value adapts to the type expected from it: an int becomes a float, also inside a list
/// literal, and a list of small int literals becomes a list of bytes.
fn lit_to_float(e: &mut Expr, to: &Type) {
    if let Type::Opt(t) = to {
        // `[]` where a ?[]T is expected.
        if e.ty == Type::EmptyList && matches!(**t, Type::Slice(_)) {
            e.ty = (**t).clone();
            return;
        }
        if let Some(name) = box_of(t) {
            // A number or bool goes into a box where its optional is expected.
            lit_to_float(e, t);
            let fits = e.ty == **t || (e.ty == Type::Byte && **t == Type::Int) || (**t == Type::Byte && matches!(e.kind, EK::Int(v) if (0..=255).contains(&v)));
            if fits {
                let pos = e.pos;
                let v = std::mem::replace(e, int(0, pos));
                *e = Expr::typed(EK::StructLit(name.into(), vec![("v".into(), 0, v)]), pos, to.clone());
            }
            return;
        }
        if matches!(**t, Type::Slice(_)) {
            return lit_to_float(e, t);
        }
    }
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
    if let (Type::Slice(t), true) = (to, is_float_list(to)) {
        if let EK::ArrayLit(items) = &mut e.kind {
            for i in items.iter_mut() {
                lit_to_float(i, t);
            }
            if items.iter().all(|i| i.ty == **t || i.ty == Type::EmptyList) {
                e.ty = to.clone();
            }
        }
    }
    // `[[]]` where a [][]int is expected: the empty lists inside have the type of the others.
    if let (Type::Slice(t), EK::ArrayLit(items)) = (to, &mut e.kind) {
        if matches!(**t, Type::Slice(_)) && e.ty != *to {
            for i in items.iter_mut() {
                lit_to_float(i, t);
            }
            if items.iter().all(|i| i.ty == **t || i.ty == Type::EmptyList) {
                e.ty = to.clone();
            }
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

/// The expression that was read as a type in `fs[i](x)`: a name, `a.b` or `xs[i]`.
fn index_written(t: &Type, pos: Pos) -> Option<Expr> {
    let name = |n: &str| {
        let mut parts = n.split('.');
        let first = Expr::new(EK::Ident(parts.next().unwrap_or("").to_string()), pos);
        parts.fold(first, |e, f| Expr::new(EK::Field(Box::new(e), f.to_string(), 0), pos))
    };
    match t {
        Type::Struct(n) => Some(name(n)),
        Type::Gen(n, args) if args.len() == 1 => Some(Expr::new(EK::Index(Box::new(name(n)), Box::new(index_written(&args[0], pos)?)), pos)),
        _ => None,
    }
}

/// The struct of the prelude that holds the value of an optional number or bool. An optional
/// is a reference or 0, and these values are not references: `?int` is a reference to an
/// `__Int`. Only the checker knows; to the code generator it is a struct like any other.
fn box_of(t: &Type) -> Option<&'static str> {
    match t {
        Type::Int => Some("__Int"),
        Type::Float => Some("__Float"),
        Type::Byte => Some("__Byte"),
        Type::Bool => Some("__Bool"),
        _ => None,
    }
}

/// What the reference inside an optional of `t` points to.
fn held(t: &Type) -> Type {
    box_of(t).map_or_else(|| t.clone(), |n| Type::Struct(n.into()))
}

/// What a name means in a file.
enum Seen {
    Name(String),
    /// Imported from several files.
    Many(Vec<String>),
    /// Private to this file.
    Private(u16),
    /// Defined in a file that this one does not see.
    Hidden,
}

/// Path of file `to` relative to the directory of file `from`, both as shown in messages.
fn rel_path(from: &str, to: &str) -> String {
    let a: Vec<&str> = from.split('/').collect();
    let b: Vec<&str> = to.split('/').collect();
    let dir = &a[..a.len() - 1];
    let mut k = 0;
    while k < dir.len() && k + 1 < b.len() && dir[k] == b[k] {
        k += 1;
    }
    if k == 0 && (to.starts_with('/') || to.contains(':')) {
        return to.to_string();
    }
    let mut out: Vec<&str> = vec![".."; dir.len() - k];
    out.extend(&b[k..]);
    out.join("/")
}

/// A function name as the program wrote it, without the `'` that marks a program's own
/// version of a library function and without the type arguments of an instance.
fn plain(name: &str) -> &str {
    written_name(name.split('[').next().unwrap_or(name))
}

/// An instance's name without its type arguments: the generic function as written.
fn generic_name(name: &str) -> String {
    name.split('[').next().unwrap_or(name).to_string()
}

/// True when type `t` mentions the type parameter `n`.
fn mentions(t: &Type, n: &str) -> bool {
    match t {
        Type::Struct(s) | Type::Var(s) => s == n,
        Type::Slice(e) | Type::Opt(e) | Type::Chan(e) => mentions(e, n),
        Type::Map(k, v) => mentions(k, n) || mentions(v, n),
        Type::Fn(ps, r, _) => mentions(r, n) || ps.iter().any(|p| mentions(p, n)),
        Type::Gen(_, a) => a.iter().any(|x| mentions(x, n)),
        _ => false,
    }
}

/// The parts of `a && b && c` in the order they are evaluated.
fn split_and(e: Expr, out: &mut Vec<Expr>) {
    match e.kind {
        EK::Binary("&&", l, r) => {
            split_and(*l, out);
            split_and(*r, out);
        }
        _ => out.push(e),
    }
}

fn int(v: i64, pos: Pos) -> Expr {
    Expr::typed(EK::Int(v), pos, Type::Int)
}

impl Checker {
    /// Collects the functions without a result whose last statement is a call of `exit`, or of
    /// another such function, and that hold no `return`.
    fn find_nevers(&mut self, funcs: &[Func]) {
        loop {
            let mut found = Vec::new();
            for f in funcs {
                if f.ret != Type::Void || f.fallible || f.ext.is_some() || !f.tparams.is_empty() || self.nevers.contains(&f.name) || has_return(&f.body) {
                    continue;
                }
                if let Some(Expr { kind: EK::Call(n, _), pos, .. }) = f.body.last().and_then(|s| if let SK::Expr(e) = &s.kind { Some(e) } else { None }) {
                    let to = self.resolve(n, *pos);
                    if to == "exit" || self.nevers.contains(&to) {
                        found.push(f.name.clone());
                    }
                }
            }
            if found.is_empty() {
                return;
            }
            self.nevers.extend(found);
        }
    }

    /// Checks the body of a function: a plain one, or an instance of a generic one with its
    /// type arguments and the parameters that are bound to a known function.
    fn check_func(&mut self, f: &mut Func, tenv: HashMap<String, Type>, known: HashMap<usize, String>, depth: usize, ret_text: String) {
        self.restore_frame(Frame { scopes: vec![HashMap::new()], ret: f.ret.clone(), fallible: f.fallible, is_test: f.is_test, tenv, known, ..Default::default() });
        self.outer.clear();
        self.depth = depth;
        for (name, t) in &f.params {
            self.declare(name, t.clone(), f.pos);
        }
        self.read_body(f);
        self.block_noscope(&mut f.body);
        if f.ret != Type::Void && !diverges(&f.body, &self.nevers) {
            self.error(f.pos, "E030", format!("function '{}' must return {} on every path", plain(&f.name), ret_text), "end the function with `return value` or `fail \"message\"`");
        }
        self.report_cycles();
        f.nslots = self.nslots;
        f.slot_types = self.slot_types.clone();
        f.assigned = self.assigned.clone();
    }

    /// Parses the body of a function of the library that was left unread.
    fn read_body(&mut self, f: &mut Func) {
        if let Some((src, pos)) = f.unread.take() {
            match crate::parser::parse_body(src, pos) {
                Ok(body) => f.body = body,
                Err(d) => self.diags.push(d),
            }
        }
    }

    /// A generic function, with its body.
    fn generic(&mut self, name: &str) -> Func {
        let mut g = self.gfuncs[name].clone();
        if g.unread.is_some() {
            self.read_body(&mut g);
            self.gfuncs.insert(name.to_string(), g.clone());
        }
        g
    }

    /// Reference counting cannot free values that refer to each other. Reports the cycles that
    /// are certain: two locals that are never reassigned, each stored inside the other.
    fn report_cycles(&mut self) {
        let stable = |c: &Checker, s: usize| !c.assigned.contains(&s) && !c.touched.contains(&s) && (c.slot_types[s].is_ref() || matches!(c.slot_types[s], Type::Opt(_)));
        let edges: Vec<(usize, usize, Pos)> = self.edges.iter().filter(|e| e.0 != e.1 && stable(self, e.0) && stable(self, e.1)).cloned().collect();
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
                cycles.push((self.slot_names[*holder].clone(), self.slot_names[*held].clone(), *pos));
            }
        }
        for (holder, held, pos) in cycles {
            self.error(
                pos,
                "E030",
                format!("this stores '{}' inside '{}', but '{}' is already stored inside '{}': values in a cycle are never freed", held, holder, holder, held),
                "keep one direction as an index or an id (for example a field `parent_id int`) instead of a reference",
            );
        }
    }

    /// Records that `value` is stored inside the value of local `holder`, for the cycle check.
    /// A function literal stored inside a value it captures is a cycle at once.
    fn store_edges(&mut self, holder: Option<usize>, value: &Expr, pos: Pos) {
        let Some(a) = holder else { return };
        let held = held_locals(value);
        if matches!(value.kind, EK::Closure(..)) && held.contains(&a) {
            let n = self.slot_names[a].clone();
            self.error(
                pos,
                "E030",
                format!("this stores a function literal that captures '{}' inside '{}': values in a cycle are never freed", n, n),
                format!("pass '{}' to the function as an argument instead of capturing it", n),
            );
        }
        for b in held {
            self.edges.push((a, b, pos));
        }
    }

    fn save_frame(&mut self) -> Frame {
        Frame {
            scopes: std::mem::take(&mut self.scopes),
            nslots: self.nslots,
            ret: std::mem::take(&mut self.ret),
            fallible: self.fallible,
            loops: self.loops,
            is_test: self.is_test,
            slot_types: std::mem::take(&mut self.slot_types),
            assigned: std::mem::take(&mut self.assigned),
            touched: std::mem::take(&mut self.touched),
            slot_names: std::mem::take(&mut self.slot_names),
            edges: std::mem::take(&mut self.edges),
            tenv: std::mem::take(&mut self.tenv),
            known: std::mem::take(&mut self.known),
            env: self.env.take(),
            captures: std::mem::take(&mut self.captures),
            captured: std::mem::take(&mut self.captured),
            infer_ret: self.infer_ret,
            self_name: self.self_name.take(),
        }
    }

    fn restore_frame(&mut self, f: Frame) {
        self.scopes = f.scopes;
        self.nslots = f.nslots;
        self.ret = f.ret;
        self.fallible = f.fallible;
        self.loops = f.loops;
        self.is_test = f.is_test;
        self.slot_types = f.slot_types;
        self.assigned = f.assigned;
        self.touched = f.touched;
        self.slot_names = f.slot_names;
        self.edges = f.edges;
        self.tenv = f.tenv;
        self.known = f.known;
        self.env = f.env;
        self.captures = f.captures;
        self.captured = f.captured;
        self.infer_ret = f.infer_ret;
        self.self_name = f.self_name;
    }

    /// The type of a variable visible here: a local, or a local of an enclosing function that a
    /// function literal would capture. Asking captures nothing.
    fn var_type(&self, name: &str) -> Option<Type> {
        if let Some((_, t)) = self.lookup(name) {
            return Some(t);
        }
        if self.env.is_none() {
            return None;
        }
        if let Some(c) = self.captures.iter().find(|c| c.0 == name) {
            return Some(c.1.clone());
        }
        for f in self.outer.iter().rev() {
            if let Some(t) = f.scopes.iter().rev().find_map(|s| s.get(name).map(|x| x.1.clone())) {
                return Some(t);
            }
            if f.env.is_none() {
                return None;
            }
            if let Some(c) = f.captures.iter().find(|c| c.0 == name) {
                return Some(c.1.clone());
            }
        }
        None
    }

    /// A variable as an expression: a local, or a value captured by the function literal.
    fn lookup_var(&mut self, name: &str, pos: Pos) -> Option<(EK, Type)> {
        if let Some((slot, t)) = self.lookup(name) {
            return Some((EK::Local(slot), t));
        }
        if self.env.is_none() || self.var_type(name).is_none() {
            return None;
        }
        let cur = self.save_frame();
        self.outer.push(cur);
        let k = self.outer.len() - 1;
        let r = resolve_in(&mut self.outer, k, name, pos);
        let cur = self.outer.pop().unwrap();
        self.restore_frame(cur);
        r
    }

    /// The names of every variable visible here, for "did you mean" hints.
    fn visible_names(&self) -> Vec<String> {
        let mut names: Vec<String> = self.scopes.iter().flat_map(|s| s.keys().cloned()).collect();
        if self.env.is_some() {
            for f in self.outer.iter().rev() {
                names.extend(f.scopes.iter().flat_map(|s| s.keys().cloned()));
                if f.env.is_none() {
                    break;
                }
            }
        }
        names
    }

    /// True when `name` is the variable that the function literal being checked is bound to.
    fn is_self_name(&self, name: &str) -> bool {
        self.self_name.as_deref() == Some(name) || (self.env.is_some() && self.outer.iter().any(|f| f.self_name.as_deref() == Some(name)))
    }

    /// A type as written in the function being checked: type parameters replaced by the
    /// arguments of the instance, generic types turned into their instances.
    fn subst(&mut self, t: &Type, pos: Pos) -> Type {
        let tenv = std::mem::take(&mut self.tenv);
        let r = self.subst_with(t, &tenv, pos);
        self.tenv = tenv;
        r
    }

    fn subst_with(&mut self, t: &Type, env: &HashMap<String, Type>, pos: Pos) -> Type {
        match t {
            Type::Struct(n) => {
                if let Some(x) = env.get(n) {
                    return x.clone();
                }
                let tps = self.gstructs.get(n).map(|s| s.tparams.clone()).or_else(|| self.genums.get(n).map(|e| e.tparams.clone()));
                if let Some(tps) = tps {
                    self.error(pos, "E014", format!("'{}' needs type arguments", n), format!("write them: `{}[{}]`", n, tps.join(", ")));
                    return Type::Err;
                }
                t.clone()
            }
            Type::Slice(e) => Type::Slice(Box::new(self.subst_with(e, env, pos))),
            Type::Opt(e) => Type::Opt(Box::new(self.subst_with(e, env, pos))),
            Type::Chan(e) => Type::Chan(Box::new(self.subst_with(e, env, pos))),
            Type::Map(k, v) => {
                let k = self.subst_with(k, env, pos);
                Type::Map(Box::new(k), Box::new(self.subst_with(v, env, pos)))
            }
            Type::Fn(ps, r, f) => {
                let ps = ps.iter().map(|p| self.subst_with(p, env, pos)).collect();
                Type::Fn(ps, Box::new(self.subst_with(r, env, pos)), *f)
            }
            Type::Gen(n, args) => {
                let args: Vec<Type> = args.iter().map(|a| self.subst_with(a, env, pos)).collect();
                self.instantiate(n, args, pos)
            }
            _ => t.clone(),
        }
    }

    /// The instance of a generic struct or enum for these type arguments, made on first use.
    fn instantiate(&mut self, n: &str, args: Vec<Type>, pos: Pos) -> Type {
        let (tparams, is_struct, dpos) = match (self.gstructs.get(n), self.genums.get(n)) {
            (Some(s), _) => (s.tparams.clone(), true, s.pos),
            (None, Some(e)) => (e.tparams.clone(), false, e.pos),
            _ => {
                if self.structs.contains_key(n) || self.enums.contains_key(n) {
                    self.error(pos, "E014", format!("'{}' takes no type arguments", n), format!("write `{}`", n));
                }
                return Type::Struct(n.to_string());
            }
        };
        if args.len() != tparams.len() {
            self.error(pos, "E014", format!("'{}' takes {} type argument(s), got {}", n, tparams.len(), args.len()), format!("write `{}[{}]`", n, tparams.join(", ")));
            return Type::Err;
        }
        if args.iter().any(|a| a.has_err() || a.has_var()) {
            return Type::Err;
        }
        let shown: Vec<String> = args.iter().map(|a| a.show()).collect();
        let inst = format!("{}[{}]", n, shown.join(", "));
        if self.structs.contains_key(&inst) || self.enums.contains_key(&inst) {
            return Type::Struct(inst);
        }
        if inst.len() > 300 {
            self.error(pos, "E014", format!("the type '{}' grows without end", n), "a generic type must not contain itself with larger and larger type arguments");
            return Type::Err;
        }
        let mut env: HashMap<String, Type> = tparams.iter().cloned().zip(args.iter().cloned()).collect();
        env.insert(n.to_string(), Type::Struct(inst.clone()));
        self.inst_of.insert(inst.clone(), (n.to_string(), args));
        if is_struct {
            self.structs.insert(inst.clone(), Vec::new());
            let def = self.gstructs[n].clone();
            let fields: Vec<(String, Type)> = def.fields.iter().map(|(f, t)| (f.clone(), self.subst_with(t, &env, dpos))).collect();
            for (_, t) in &fields {
                self.valid_inst(t, pos);
            }
            self.structs.insert(inst.clone(), fields.clone());
            self.new_structs.push(StructDef { name: inst.clone(), tparams: Vec::new(), fields, pos: dpos });
        } else {
            self.enums.insert(inst.clone(), Vec::new());
            let def = self.genums[n].clone();
            let mut variants = Vec::new();
            for (v, tys) in &def.variants {
                let tys: Vec<Type> = tys.iter().map(|t| self.subst_with(t, &env, dpos)).collect();
                variants.push((v.clone(), tys));
            }
            for (_, tys) in &variants {
                for t in tys {
                    self.valid_inst(t, pos);
                }
            }
            self.enums.insert(inst.clone(), variants.clone());
            self.new_enums.push(EnumDef { name: inst.clone(), tparams: Vec::new(), variants, pos: dpos });
        }
        Type::Struct(inst)
    }

    /// The rules a type argument can break: an optional of a value that is not a reference,
    /// a map key that is not int or str.
    fn valid_inst(&mut self, t: &Type, pos: Pos) {
        match t {
            Type::Opt(e) => {
                if !e.is_ref() && **e != Type::Err && box_of(e).is_none() {
                    self.error(
                        pos,
                        "E014",
                        format!("optional of {} is not supported", e.show()),
                        "optionals work for numbers, bool, str, lists, maps, structs and enums",
                    );
                } else {
                    self.valid_inst(e, pos);
                }
            }
            Type::Slice(e) => self.valid_inst(e, pos),
            Type::Map(k, v) => {
                if !matches!(**k, Type::Int | Type::Str | Type::Err) {
                    self.error(pos, "E014", format!("map keys must be int or str, not {}", k.show()), "use `map[str]V` or `map[int]V`");
                }
                self.valid_inst(v, pos);
            }
            Type::Fn(ps, r, _) => {
                for p in ps {
                    self.valid_inst(p, pos);
                }
                self.valid_inst(r, pos);
            }
            _ => {}
        }
    }

    /// Binds type parameters by matching a type as written against the type of a value.
    fn unify(&self, pat: &Type, act: &Type, tps: &[String], b: &mut HashMap<String, Type>) {
        match (pat, act) {
            (Type::Struct(n), a) if tps.contains(n) => {
                if !b.contains_key(n) && !matches!(a, Type::NoneT | Type::EmptyList | Type::Void) && !a.has_var() && !a.has_err() {
                    b.insert(n.clone(), a.clone());
                }
            }
            (Type::Slice(p), Type::Slice(a)) | (Type::Opt(p), Type::Opt(a)) | (Type::Chan(p), Type::Chan(a)) => self.unify(p, a, tps, b),
            (Type::Opt(p), a) => self.unify(p, a, tps, b),
            (Type::Map(pk, pv), Type::Map(ak, av)) => {
                self.unify(pk, ak, tps, b);
                self.unify(pv, av, tps, b);
            }
            (Type::Fn(pp, pr, _), Type::Fn(ap, ar, _)) if pp.len() == ap.len() => {
                for (p, a) in pp.iter().zip(ap) {
                    self.unify(p, a, tps, b);
                }
                self.unify(pr, ar, tps, b);
            }
            (Type::Gen(n, pargs), Type::Struct(inst)) => {
                if let Some((g, aargs)) = self.inst_of.get(inst) {
                    if g == n && pargs.len() == aargs.len() {
                        for (p, a) in pargs.iter().zip(aargs) {
                            self.unify(p, a, tps, b);
                        }
                    }
                }
            }
            _ => {}
        }
    }

    /// `max(1, x)` with a float x: a type parameter that was bound to int by one value and to
    /// float by another is float, when the ints can become floats. `more` holds types that
    /// come from the place where the result goes.
    fn widen(&self, pats: &[&Type], args: &[&Expr], more: &HashMap<String, Type>, tps: &[String], b: &mut HashMap<String, Type>) {
        fn with(pat: &Type, n: &str, wide: &Type) -> Option<Type> {
            match pat {
                Type::Struct(m) if m == n => Some(wide.clone()),
                Type::Slice(p) => with(p, n, wide).map(|t| Type::Slice(Box::new(t))),
                _ => None,
            }
        }
        for n in tps {
            let Some(wide) = b.get(n).map(as_floats) else { continue };
            let mut seen = more.get(n) == Some(&wide);
            let mut fits = true;
            for (pat, a) in pats.iter().zip(args) {
                let mut own = HashMap::new();
                self.unify(pat, &a.ty, tps, &mut own);
                let Some(t) = own.get(n) else { continue };
                if *t == wide {
                    seen = true;
                } else {
                    fits = fits && with(pat, n, &wide).map_or(false, |to| fits_floats(a, &to));
                }
            }
            if seen && fits {
                b.insert(n.clone(), wide);
            }
        }
    }

    /// A type as written with the parameters bound so far; the others become `Var`.
    fn subst_partial(&mut self, t: &Type, b: &HashMap<String, Type>, tps: &[String], pos: Pos) -> Type {
        match t {
            Type::Struct(n) if tps.contains(n) => b.get(n).cloned().unwrap_or(Type::Var(n.clone())),
            Type::Slice(e) => Type::Slice(Box::new(self.subst_partial(e, b, tps, pos))),
            Type::Opt(e) => Type::Opt(Box::new(self.subst_partial(e, b, tps, pos))),
            Type::Chan(e) => Type::Chan(Box::new(self.subst_partial(e, b, tps, pos))),
            Type::Map(k, v) => {
                let k = self.subst_partial(k, b, tps, pos);
                Type::Map(Box::new(k), Box::new(self.subst_partial(v, b, tps, pos)))
            }
            Type::Fn(ps, r, f) => {
                let ps = ps.iter().map(|p| self.subst_partial(p, b, tps, pos)).collect();
                Type::Fn(ps, Box::new(self.subst_partial(r, b, tps, pos)), *f)
            }
            Type::Gen(n, args) => {
                let args: Vec<Type> = args.iter().map(|a| self.subst_partial(a, b, tps, pos)).collect();
                if args.iter().any(|a| a.has_var()) {
                    Type::Gen(n.clone(), args)
                } else {
                    self.instantiate(n, args, pos)
                }
            }
            _ => t.clone(),
        }
    }

    /// The instance name of generic `en` that an expected type asks for, if any.
    fn expected_inst(&self, expect: &Option<Type>, en: &str) -> Option<String> {
        let t = match expect {
            Some(Type::Opt(t)) => &**t,
            Some(t) => t,
            None => return None,
        };
        match t {
            Type::Struct(n) if self.inst_of.get(n).map_or(false, |x| x.0 == en) => Some(n.clone()),
            _ => None,
        }
    }

    /// Expressions that take their type from where they are used: function literals, the
    /// variants without values of generic enums, and lists of them. In a call they are
    /// checked after the other arguments, with the parameter type as the expected type.
    fn deferrable(&self, e: &Expr) -> bool {
        match &e.kind {
            EK::Lambda(_) => true,
            EK::Ident(n) => self.var_type(n).is_none() && self.variants.get(&self.resolve(n, e.pos)).map_or(false, |v| v.2.is_empty() && self.genums.contains_key(&v.0)),
            EK::ArrayLit(items) => items.iter().any(|i| self.deferrable(i)),
            EK::Try(x) | EK::Catch(x, _, _, _) => self.deferrable(x),
            // A generic function whose result has a type parameter that no parameter has.
            EK::Call(n, _) => self.var_type(n).is_none() && self.gfuncs.get(&self.resolve(n, e.pos)).map_or(false, |g| g.tparams.iter().any(|t| !g.params.iter().any(|p| mentions(&p.1, t)))),
            _ => false,
        }
    }

    /// The signature of a named function that cannot fail, when `e` names one and one that may
    /// fail is wanted, with the same parameters and result: `lift` makes that one of it.
    fn lifts(&self, e: &Expr, want: Option<&Type>) -> bool {
        let (EK::Ident(n), Some(Type::Fn(ps, r, true))) = (&e.kind, want) else { return false };
        if self.var_type(n).is_some() {
            return false;
        }
        self.sigs.get(&self.resolve(n, e.pos)).map_or(false, |s| !s.ext && !s.fallible && s.tparams.is_empty() && s.params.len() == ps.len() && (s.ret == **r || r.has_var()))
    }

    /// The function `fname`, which cannot fail, as a value of the type that may: a function
    /// with the same parameters that calls it.
    fn lift(&mut self, fname: &str, sig: &Sig, pos: Pos) -> (EK, Type) {
        let name = format!("__may_{}", fname);
        let ptys: Vec<Type> = sig.params.iter().map(|p| p.1.clone()).collect();
        if !self.sigs.contains_key(&name) {
            let args = ptys.iter().enumerate().map(|(i, t)| Expr::typed(EK::Local(i), pos, t.clone())).collect();
            let call = Expr::typed(EK::Call(fname.to_string(), args), pos, sig.ret.clone());
            let kind = if sig.ret == Type::Void { SK::Expr(call) } else { SK::Return(Some(call)) };
            self.sigs.insert(name.clone(), Sig { fallible: true, ..sig.clone() });
            self.new_funcs.push(Func {
                name: name.clone(),
                tparams: Vec::new(),
                params: sig.params.clone(),
                ret: sig.ret.clone(),
                fallible: true,
                body: vec![Stmt { kind, pos }],
                pos,
                is_test: false,
                test_name: String::new(),
                ext: None,
                unread: None,
                sym: name.clone(),
                nslots: ptys.len(),
                slot_types: ptys.clone(),
                assigned: Vec::new(),
            });
        }
        (EK::FuncRef(name), Type::Fn(ptys, Box::new(sig.ret.clone()), true))
    }

    /// The type that the call of `name` expects for argument `i`, when the callee is not generic.
    fn expect_arg(&self, name: &str, args: &[Expr], i: usize, pos: Pos) -> Option<Type> {
        if let Some(Type::Fn(ps, _, _)) = self.var_type(name) {
            return ps.get(i).cloned();
        }
        match (name, args.first().map(|a| &a.ty)) {
            ("append" | "push", Some(Type::Slice(t))) if i == 1 => return Some((**t).clone()),
            ("sort", Some(Type::Slice(t))) if i == 1 => return Some(Type::Fn(vec![(**t).clone(), (**t).clone()], Box::new(Type::Bool), false)),
            _ => {}
        }
        if let Some((_, _, tys)) = self.variants.get(name) {
            return tys.get(i).cloned();
        }
        // http_serve(port, handler, state): the handler takes the state too.
        if name == "http_serve" && args.len() == 3 && i == 1 && self.sigs.contains_key("__http_serve_with") {
            return Some(Type::Fn(vec![Type::Struct("Request".into()), args[2].ty.clone()], Box::new(Type::Struct("Response".into())), true));
        }
        self.sigs.get(&self.resolve(name, pos)).and_then(|s| s.params.get(i).map(|p| p.1.clone()))
    }

    /// The function an argument certainly refers to: a named function, a function literal, or
    /// a parameter of this instance that is bound to one.
    fn known_fn(&self, e: &Expr) -> Option<String> {
        match &e.kind {
            EK::FuncRef(n) | EK::Closure(n, _, _) => Some(n.clone()),
            EK::Local(s) => self.known.get(s).cloned(),
            _ => None,
        }
    }

    /// A call through a parameter bound to a known function becomes a direct call.
    fn direct(&self, k: EK, t: Type) -> (EK, Type) {
        if let EK::CallValue(f, args) = &k {
            if let EK::Local(s) = f.kind {
                if let Some(target) = self.known.get(&s) {
                    let mut args = args.clone();
                    if self.env_fns.contains(target) {
                        args.push((**f).clone());
                    }
                    return (EK::Call(target.clone(), args), t);
                }
            }
        }
        (k, t)
    }

    /// Checks a function literal. Its body becomes a function of its own; what it reads from the
    /// functions around it is captured by value into an environment object that is created
    /// where the literal stands. A literal that captures nothing is a plain function.
    fn lambda(&mut self, lam: Lambda, pos: Pos, expect: Option<Type>) -> (EK, Type) {
        let Lambda { params, ret, fallible, full, expr_body, mut body } = lam;
        let want = match &expect {
            Some(Type::Fn(ps, r, f)) => Some((ps.clone(), (**r).clone(), *f)),
            _ => None,
        };
        let untyped = params.iter().any(|p| p.1.is_none());
        let mut arity_ok = true;
        if let Some((ps, _, _)) = &want {
            if ps.len() != params.len() && untyped {
                arity_ok = false;
                let shape = match ps.len() {
                    1 => "x => ...".to_string(),
                    n => format!("({}) => ...", (0..n).map(|k| ((b'a' + k as u8) as char).to_string()).collect::<Vec<_>>().join(", ")),
                };
                let shown = expect.as_ref().unwrap().show();
                self.error(pos, "E013", format!("this function literal takes {} parameter(s), but {} is expected", params.len(), shown), format!("write `{}`", shape));
            }
        }
        let mut ptys = Vec::new();
        for (i, (name, t)) in params.iter().enumerate() {
            let ty = match t {
                Some(t) => {
                    let t = self.subst_written(t, pos);
                    self.valid_type(&t, pos, false);
                    t
                }
                None => match &want {
                    Some((ps, _, _)) if arity_ok && !ps[i].has_var() => ps[i].clone(),
                    Some(_) if !arity_ok => Type::Err,
                    _ => {
                        self.error(pos, "E018", format!("cannot infer the type of parameter '{}'", name), format!("write its type: `({} int) => ...`", name));
                        Type::Err
                    }
                },
            };
            ptys.push(ty);
        }
        let (ret, fallible, infer) = if full {
            let r = self.subst_written(ret.as_ref().unwrap(), pos);
            if r != Type::Void {
                self.valid_type(&r, pos, false);
            }
            (r, fallible, false)
        } else {
            match &want {
                Some((_, r, f)) if !r.has_var() => (r.clone(), *f, false),
                Some((_, _, f)) => (Type::Err, *f, true),
                None => (Type::Err, false, true),
            }
        };
        let self_name = self.binding.take();
        let tenv = self.tenv.clone();
        let outer_func = self.func;
        self.outer_funcs.push(outer_func);
        self.func = self.next_func;
        self.next_func += 1;
        let saved = self.save_frame();
        self.outer.push(saved);
        self.restore_frame(Frame { scopes: vec![HashMap::new()], ret: ret.clone(), fallible, tenv, infer_ret: infer, self_name, ..Default::default() });
        for (k, (name, _)) in params.iter().enumerate() {
            self.declare(name, ptys[k].clone(), pos);
        }
        let id = self.nlambda;
        self.nlambda += 1;
        let lifted = format!("__lambda{}", id);
        let env_name = format!("__env{}", id);
        let env_slot = self.fresh();
        self.slot_types[env_slot] = Type::Struct(env_name.clone());
        self.env = Some((env_slot, env_name.clone()));
        if expr_body {
            let mut st = body.pop().unwrap();
            let SK::Expr(e) = std::mem::replace(&mut st.kind, SK::Break) else { unreachable!() };
            st.kind = if !infer && ret == Type::Void { SK::Expr(e) } else { SK::Return(Some(e)) };
            self.stmt(&mut st);
            body.push(st);
        } else {
            self.block_noscope(&mut body);
        }
        let ret = if self.infer_ret { Type::Void } else { self.ret.clone() };
        if ret != Type::Void && ret != Type::Err && !diverges(&body, &self.nevers) {
            self.error(pos, "E030", format!("this function literal must return {} on every path", ret.show()), "end it with `return value`");
        }
        self.report_cycles();
        let fr = self.save_frame();
        let cur = self.outer.pop().unwrap();
        self.restore_frame(cur);
        self.outer_funcs.pop();
        self.func = outer_func;
        let has_env = !fr.captures.is_empty();
        let sig_params: Vec<(String, Type)> = params.iter().map(|p| p.0.clone()).zip(ptys.iter().cloned()).collect();
        let mut fparams = sig_params.clone();
        if has_env {
            fparams.push(("__env".to_string(), Type::Struct(env_name.clone())));
        }
        self.sigs.insert(lifted.clone(), Sig { params: sig_params, ret: ret.clone(), fallible, ext: false, tparams: Vec::new() });
        self.new_funcs.push(Func {
            name: lifted.clone(),
            tparams: Vec::new(),
            params: fparams,
            ret: ret.clone(),
            fallible,
            body,
            pos,
            is_test: false,
            test_name: String::new(),
            ext: None,
            sym: lifted.clone(),
            unread: None,
            nslots: fr.nslots,
            slot_types: fr.slot_types,
            assigned: fr.assigned,
        });
        // A literal whose parameters could not be typed was reported already.
        let fty = if ptys.contains(&Type::Err) { Type::Err } else { Type::Fn(ptys, Box::new(ret), fallible) };
        if !has_env {
            return (EK::FuncRef(lifted), fty);
        }
        self.env_fns.insert(lifted.clone());
        let mut fields = vec![("__code".to_string(), Type::Int)];
        let mut values = Vec::new();
        for (name, t, v) in fr.captures {
            fields.push((name, t));
            values.push(v);
        }
        self.new_structs.push(StructDef { name: env_name.clone(), tparams: Vec::new(), fields, pos });
        (EK::Closure(lifted, env_name, values), fty)
    }

    /// A call of a generic function: its type arguments come from the arguments, then from
    /// the expected type; function literals and other deferred arguments are checked last,
    /// with what is known by then.
    #[allow(clippy::too_many_arguments)]
    fn generic_call(&mut self, gname: &str, mut args: Vec<Expr>, deferred: Vec<bool>, pos: Pos, fok: bool, expect: Option<Type>, targs: Vec<Type>) -> (EK, Type) {
        let g = self.generic(gname);
        let name = plain(gname).to_string();
        let bad = (EK::Int(0), Type::Err);
        if g.fallible && !fok {
            self.error(pos, "E020", format!("the error of '{}' is not handled", name), format!("add `?` to pass it up, `or default` for a fallback value, or `catch e {{ ... }}`: `{}(...)?`", name));
        }
        if args.len() != g.params.len() {
            let ps: Vec<String> = g.params.iter().map(|p| format!("{} {}", p.0, p.1.show())).collect();
            self.error(pos, "E013", format!("{} takes {} argument(s), got {}", name, g.params.len(), args.len()), format!("signature: fn {}[{}]({})", name, g.tparams.join(", "), ps.join(", ")));
            return bad;
        }
        let tps = g.tparams.clone();
        let given = !targs.is_empty();
        let mut b: HashMap<String, Type> = tps.iter().cloned().zip(targs).collect();
        for (i, a) in args.iter().enumerate() {
            if !deferred[i] {
                self.unify(&g.params[i].1, &a.ty, &tps, &mut b);
            }
        }
        if !given {
            let (pats, vals): (Vec<&Type>, Vec<&Expr>) = (0..args.len()).filter(|i| !deferred[*i]).map(|i| (&g.params[i].1, &args[i])).unzip();
            self.widen(&pats, &vals, &HashMap::new(), &tps, &mut b);
        }
        if let Some(x) = &expect {
            self.unify(&g.ret, x, &tps, &mut b);
        }
        for i in 0..args.len() {
            if deferred[i] {
                self.expect = Some(self.subst_partial(&g.params[i].1, &b, &tps, pos));
                let before = self.diags.len();
                self.expr(&mut args[i]);
                // `fold(prices, 0, (acc, x) => acc + x)`: the 0 made the total an int.
                if let Some(v) = args.iter().enumerate().find_map(|(k, a)| if let (false, EK::Int(v), Type::Struct(n)) = (deferred[k], &a.kind, &g.params[k].1) { if tps.contains(n) { Some(*v) } else { None } } else { None }) {
                    for d in self.diags.iter_mut().skip(before) {
                        if d.msg == "return value: expected int, got float" {
                            d.fix = format!("start from `{}.0` instead of `{}`", v, v);
                        }
                    }
                }
                let t = args[i].ty.clone();
                self.unify(&g.params[i].1, &t, &tps, &mut b);
            }
        }
        let missing: Vec<String> = tps.iter().filter(|t| !b.contains_key(*t)).cloned().collect();
        if !missing.is_empty() {
            if args.iter().any(|a| a.ty.has_err()) {
                return bad;
            }
            let r = self.subst_partial(&g.ret, &b, &tps, pos);
            self.error(pos, "E018", format!("cannot infer {} for '{}'", missing.join(", "), name), format!("write the types: `{}[{}](...)`, or declare the result with its type: `var x {} = {}(...)`", name, tps.join(", "), r.show(), name));
            return bad;
        }
        let ptys: Vec<Type> = g.params.iter().map(|p| self.subst_with(&p.1, &b, pos)).collect();
        let ret = self.subst_with(&g.ret, &b, pos);
        for t in ptys.iter().chain(std::iter::once(&ret)) {
            self.valid_inst(t, pos);
        }
        let mut out = Vec::new();
        for (k, mut a) in args.into_iter().enumerate() {
            lit_to_float(&mut a, &ptys[k]);
            self.want(&a, &ptys[k], &format!("argument '{}' of {}", g.params[k].0, name));
            out.push(a);
        }
        let known: Vec<Option<String>> = out.iter().enumerate().map(|(k, a)| if matches!(ptys[k], Type::Fn(..)) && !assigns(&g.body, &g.params[k].0) { self.known_fn(a) } else { None }).collect();
        let inst = self.instance(gname, &g, b, &ptys, &ret, known, pos);
        (EK::Call(inst, out), ret)
    }

    /// A map literal: a call of `__map_of` with the list of keys and the list of values. The
    /// types are those written, or those of the map that is expected here, or come from the pairs.
    fn map_lit(&mut self, mut types: Vec<Type>, mut args: Vec<Expr>, pos: Pos, expect: Option<Type>) -> (EK, Type) {
        if types.is_empty() {
            let want = match expect {
                Some(Type::Opt(t)) => Some(*t),
                t => t,
            };
            if let Some(Type::Map(k, v)) = want {
                types = vec![*k, *v];
            }
        }
        for (i, a) in args.iter_mut().enumerate() {
            self.expect = types.get(i).map(|t| Type::Slice(Box::new(t.clone())));
            self.expr(a);
            if let Some(t) = types.get(i) {
                lit_to_float(a, &Type::Slice(Box::new(t.clone())));
            }
        }
        if args.iter().any(|a| a.ty.has_err()) {
            return (EK::Int(0), Type::Err);
        }
        if types.is_empty() {
            let of = |a: &Expr| if let Type::Slice(t) = &a.ty { (**t).clone() } else { Type::Err };
            let (k, v) = (of(&args[0]), of(&args[1]));
            if !matches!(k, Type::Int | Type::Str) {
                self.error(args[0].pos, "E014", format!("map keys must be int or str, not {}", k.show()), "use `map[str]V` or `map[int]V`");
                return (EK::Int(0), Type::Err);
            }
            if v == Type::EmptyList || v == Type::NoneT {
                self.error(pos, "E018", "nothing tells the type of the values of this map", format!("write it: `map[{}][]int{{...}}`", k.show()));
                return (EK::Int(0), Type::Err);
            }
        } else {
            let before = self.diags.len();
            for (i, what) in ["map keys", "map values"].iter().enumerate() {
                self.want(&args[i], &Type::Slice(Box::new(types[i].clone())), what);
            }
            if self.diags.len() > before {
                return (EK::Int(0), Type::Err);
            }
        }
        self.generic_call("__map_of", args, vec![false, false], pos, false, None, types)
    }

    /// A generic function used as a value where a function type is expected.
    fn generic_ref(&mut self, gname: &str, pos: Pos, expect: Option<Type>) -> (EK, Type) {
        let g = self.generic(gname);
        let tps = g.tparams.clone();
        let mut b = HashMap::new();
        if let Some(x) = &expect {
            let pat = Type::Fn(g.params.iter().map(|p| p.1.clone()).collect(), Box::new(g.ret.clone()), g.fallible);
            self.unify(&pat, x, &tps, &mut b);
        }
        if tps.iter().any(|t| !b.contains_key(t)) {
            let n = plain(gname);
            self.error(pos, "E018", format!("cannot infer the types of '{}' used as a value", n), format!("use it where its function type is known, or wrap it: `x => {}(x)`", n));
            return (EK::Int(0), Type::Err);
        }
        let ptys: Vec<Type> = g.params.iter().map(|p| self.subst_with(&p.1, &b, pos)).collect();
        let ret = self.subst_with(&g.ret, &b, pos);
        let n = ptys.len();
        let inst = self.instance(gname, &g, b, &ptys, &ret, vec![None; n], pos);
        (EK::FuncRef(inst), Type::Fn(ptys, Box::new(ret), g.fallible))
    }

    /// The instance of generic function `gname` for these type arguments and known function
    /// arguments, queued for checking on first use.
    fn instance(&mut self, gname: &str, g: &Func, tenv: HashMap<String, Type>, ptys: &[Type], ret: &Type, known: Vec<Option<String>>, pos: Pos) -> String {
        let targs: Vec<String> = g.tparams.iter().map(|t| tenv[t].show()).collect();
        let mut name = format!("{}[{}]", gname, targs.join(", "));
        if known.iter().any(|k| k.is_some()) {
            let ks: Vec<&str> = known.iter().map(|k| k.as_deref().unwrap_or("_")).collect();
            name.push_str(&format!("({})", ks.join(", ")));
        }
        if self.sigs.contains_key(&name) {
            return name;
        }
        if self.depth >= 50 {
            self.error(pos, "E018", format!("too many nested instances of '{}'", plain(gname)), "a generic function must not call itself with larger and larger types");
            return name;
        }
        let mut f = g.clone();
        f.name = name.clone();
        f.tparams.clear();
        for (k, p) in f.params.iter_mut().enumerate() {
            p.1 = ptys[k].clone();
        }
        f.ret = ret.clone();
        self.sigs.insert(name.clone(), Sig { params: f.params.clone(), ret: ret.clone(), fallible: f.fallible, ext: false, tparams: Vec::new() });
        let known: HashMap<usize, String> = known.into_iter().enumerate().filter_map(|(k, x)| x.map(|x| (k, x))).collect();
        let site = match &self.redirect {
            Some((s, _)) => Some(*s),
            None if !self.is_trusted(pos) => Some(pos),
            None => None,
        };
        self.pending.push(Pending { func: f, tenv, known, depth: self.depth + 1, ret_text: g.ret.show(), site });
        name
    }

    /// A variant with values of a generic enum: its type arguments come from the values and
    /// the expected type.
    #[allow(clippy::too_many_arguments)]
    fn generic_variant(&mut self, vname: &str, en: &str, tag: usize, tys: Vec<Type>, mut args: Vec<Expr>, deferred: Vec<bool>, pos: Pos, expect: Option<Type>) -> (EK, Type) {
        let bad = (EK::Int(0), Type::Err);
        if args.len() != tys.len() {
            let shape: Vec<String> = tys.iter().map(|t| t.show()).collect();
            let form = if tys.is_empty() { format!("`{}` without parentheses", vname) } else { format!("`{}({})`", vname, shape.join(", ")) };
            self.error(pos, "E013", format!("variant '{}' carries {} value(s), got {}", vname, tys.len(), args.len()), format!("write {}", form));
            return bad;
        }
        let tps = self.genums[en].tparams.clone();
        let mut b = HashMap::new();
        let mut more = HashMap::new();
        for (i, a) in args.iter().enumerate() {
            if !deferred[i] {
                self.unify(&tys[i], &a.ty, &tps, &mut b);
            }
        }
        if let Some(inst) = self.expected_inst(&expect, en) {
            let pat = Type::Gen(en.to_string(), tps.iter().map(|t| Type::Struct(t.clone())).collect());
            self.unify(&pat, &Type::Struct(inst.clone()), &tps, &mut b);
            self.unify(&pat, &Type::Struct(inst), &tps, &mut more);
        }
        let (pats, vals): (Vec<&Type>, Vec<&Expr>) = (0..args.len()).filter(|i| !deferred[*i]).map(|i| (&tys[i], &args[i])).unzip();
        self.widen(&pats, &vals, &more, &tps, &mut b);
        for i in 0..args.len() {
            if deferred[i] {
                self.expect = Some(self.subst_partial(&tys[i], &b, &tps, pos));
                self.expr(&mut args[i]);
                let t = args[i].ty.clone();
                self.unify(&tys[i], &t, &tps, &mut b);
            }
        }
        let missing: Vec<String> = tps.iter().filter(|t| !b.contains_key(*t)).cloned().collect();
        if !missing.is_empty() {
            if args.iter().any(|a| a.ty.has_err()) {
                return bad;
            }
            self.error(pos, "E018", format!("cannot infer {} for '{}'", missing.join(", "), vname), format!("give the value its type: `var x {}[{}] = {}(...)`", en, tps.join(", "), vname));
            return bad;
        }
        let targs: Vec<Type> = tps.iter().map(|t| b[t].clone()).collect();
        let Type::Struct(inst) = self.instantiate(en, targs, pos) else { return bad };
        let ptys = self.enums[&inst][tag].1.clone();
        for (a, t) in args.iter_mut().zip(ptys.iter()) {
            lit_to_float(a, t);
            self.want(a, t, &format!("value of variant {}", vname));
        }
        (EK::EnumLit(tag, args), Type::Struct(inst))
    }

    /// A literal of a generic struct: the type arguments come from the field values and the
    /// expected type.
    fn generic_struct_lit(&mut self, name: String, mut fields: Vec<(String, usize, Expr)>, pos: Pos, expect: Option<Type>) -> (EK, Type) {
        let def = self.gstructs[&name].clone();
        let tps = def.tparams.clone();
        let pat_of = |f: &str| def.fields.iter().find(|x| x.0 == f).map(|x| x.1.clone());
        let deferred: Vec<bool> = fields.iter().map(|f| self.deferrable(&f.2)).collect();
        for (k, f) in fields.iter_mut().enumerate() {
            if !deferred[k] {
                self.expr(&mut f.2);
            }
        }
        let mut b = HashMap::new();
        let mut more = HashMap::new();
        for (k, f) in fields.iter().enumerate() {
            if let (false, Some(p)) = (deferred[k], pat_of(&f.0)) {
                self.unify(&p, &f.2.ty, &tps, &mut b);
            }
        }
        if let Some(inst) = self.expected_inst(&expect, &name) {
            let pat = Type::Gen(name.clone(), tps.iter().map(|t| Type::Struct(t.clone())).collect());
            self.unify(&pat, &Type::Struct(inst.clone()), &tps, &mut b);
            self.unify(&pat, &Type::Struct(inst), &tps, &mut more);
        }
        let known: Vec<(Type, &Expr)> = fields.iter().enumerate().filter(|(k, _)| !deferred[*k]).filter_map(|(_, f)| pat_of(&f.0).map(|p| (p, &f.2))).collect();
        let (pats, vals): (Vec<&Type>, Vec<&Expr>) = known.iter().map(|(p, e)| (p, *e)).unzip();
        self.widen(&pats, &vals, &more, &tps, &mut b);
        for k in 0..fields.len() {
            if deferred[k] {
                self.expect = match pat_of(&fields[k].0) {
                    Some(p) => Some(self.subst_partial(&p, &b, &tps, pos)),
                    None => None,
                };
                self.expr(&mut fields[k].2);
                if let Some(p) = pat_of(&fields[k].0) {
                    let t = fields[k].2.ty.clone();
                    self.unify(&p, &t, &tps, &mut b);
                }
            }
        }
        let missing: Vec<String> = tps.iter().filter(|t| !b.contains_key(*t)).cloned().collect();
        if !missing.is_empty() {
            if fields.iter().any(|f| f.2.ty.has_err()) {
                return (EK::Int(0), Type::Err);
            }
            self.error(pos, "E018", format!("cannot infer {} for '{}'", missing.join(", "), name), format!("write them: `{}[{}]{{...}}`", name, tps.join(", ")));
            return (EK::Int(0), Type::Err);
        }
        let targs: Vec<Type> = tps.iter().map(|t| b[t].clone()).collect();
        match self.instantiate(&name, targs, pos) {
            Type::Struct(inst) => self.struct_lit(inst, fields, pos, true),
            _ => (EK::Int(0), Type::Err),
        }
    }

    fn error(&mut self, pos: Pos, code: &'static str, msg: impl Into<String>, fix: impl Into<String>) {
        // Internal names of clashing definitions are shown as written.
        let mut d = Diag::new(pos, code, shown(&msg.into()), shown(&fix.into()));
        if let Some((site, name)) = &self.redirect {
            if self.trusted[pos.file as usize] {
                d.pos = *site;
                d.msg = format!("{} in '{}'", d.msg, name);
            }
        }
        // A node checked twice (the target of `x += v`, the list of a statement `append(xs, v)`)
        // would report the same error twice.
        if self.diags.len() < 20 && !self.diags.iter().any(|o| o.pos == d.pos && o.code == d.code && o.msg == d.msg) {
            self.diags.push(d);
        }
    }

    /// What a name written in `file` means there, without reporting anything.
    fn seen(&self, name: &str, file: u16) -> Seen {
        let Some(Some(sc)) = self.file_scopes.get(file as usize) else {
            return Seen::Name(name.to_string());
        };
        if let Some(v) = sc.names.get(name) {
            return if v.len() == 1 { Seen::Name(v[0].clone()) } else { Seen::Many(v.clone()) };
        }
        let Some(defs) = self.homes.get(name) else {
            return Seen::Name(name.to_string());
        };
        if self.std_names.contains(name) {
            return Seen::Name(name.to_string());
        }
        if is_private(name) {
            return Seen::Private(defs[0].0);
        }
        Seen::Hidden
    }

    /// The internal name of a name written at `pos`. `Err(true)` when an error was reported,
    /// `Err(false)` when the name belongs to a file that this one does not see.
    fn scoped(&mut self, name: &str, pos: Pos) -> Result<String, bool> {
        match self.seen(name, pos.file) {
            Seen::Name(n) => Ok(n),
            Seen::Many(v) => {
                self.ambiguous(name, &v, pos);
                Err(true)
            }
            Seen::Private(f) => {
                self.private_error(name, f, pos);
                Err(true)
            }
            Seen::Hidden => Err(false),
        }
    }

    /// The internal name of a function as a call writes it, `f` or `csv.f`; for hints.
    fn callee(&self, name: &str, pos: Pos) -> String {
        if let Some((a, m)) = name.split_once('.') {
            if let (None, Some(g)) = (self.var_type(a), self.alias_file(a, pos)) {
                if let Some(v) = self.exports.get(g as usize).and_then(|x| x.get(m)) {
                    if v.len() == 1 {
                        return v[0].clone();
                    }
                }
            }
            return self.resolve(m, pos);
        }
        self.resolve(name, pos)
    }

    /// The internal name of a name written at `pos`, or the name itself; for hints.
    fn resolve(&self, name: &str, pos: Pos) -> String {
        match self.seen(name, pos.file) {
            Seen::Name(n) => n,
            _ => name.to_string(),
        }
    }

    /// How file `from` names file `f` in messages: the import path it wrote, or the file name.
    fn file_label(&self, from: u16, f: u16) -> String {
        if let Some(Some(sc)) = self.file_scopes.get(from as usize) {
            if let Some(l) = sc.links.iter().find(|l| l.0 == f) {
                return l.1.clone();
            }
        }
        self.files[f as usize].clone()
    }

    fn ambiguous(&mut self, name: &str, cands: &[String], pos: Pos) {
        let links = self.file_scopes[pos.file as usize].as_ref().map(|s| s.links.clone()).unwrap_or_default();
        let mut paths: Vec<String> = Vec::new();
        for c in cands {
            let via = links.iter().find(|l| l.2.is_none() && self.exports.get(l.0 as usize).and_then(|m| m.get(name)).map_or(false, |v| v.contains(c)));
            let p = match via {
                Some(l) => l.1.clone(),
                None => self.homes.get(name).and_then(|d| d.iter().find(|x| &x.1 == c)).map(|x| self.files[x.0 as usize].clone()).unwrap_or_default(),
            };
            if !paths.contains(&p) {
                paths.push(p);
            }
        }
        let last = paths.last().cloned().unwrap_or_default();
        let a = alias_for(&last);
        let quoted: Vec<String> = paths.iter().map(|p| format!("\"{}\"", p)).collect();
        self.error(
            pos,
            "E015",
            format!("'{}' is defined in {}", name, quoted.join(" and ")),
            format!("import one of them with a name: `import \"{}\" as {}`, then write `{}.{}`", last, a, a, name),
        );
    }

    fn private_error(&mut self, name: &str, f: u16, pos: Pos) {
        let label = self.file_label(pos.file, f);
        self.error(
            pos,
            "E052",
            format!("'{}' is private to \"{}\"", name, label),
            format!("names starting with `_` are seen only in their own file; use a public name of \"{}\", or rename it there without `_`", label),
        );
    }

    /// The fix for a name defined in a file that the file at `pos` does not see.
    fn hidden_fix(&self, name: &str, pos: Pos) -> String {
        let Some(defs) = self.homes.get(name) else {
            return String::new();
        };
        if let Some(Some(sc)) = self.file_scopes.get(pos.file as usize) {
            for (g, path, alias) in &sc.links {
                if let Some(a) = alias {
                    if self.exports.get(*g as usize).map_or(false, |m| m.contains_key(name)) {
                        return format!("write `{}.{}`: \"{}\" is imported as {}", a, name, path, a);
                    }
                }
            }
        }
        let f = defs[0].0;
        format!("'{}' is defined in \"{}\"; import that file", name, rel_path(&self.files[pos.file as usize], &self.files[f as usize]))
    }

    /// `a.name` with `a` an alias of the file at `pos`: the file it names.
    fn alias_file(&self, a: &str, pos: Pos) -> Option<u16> {
        self.file_scopes.get(pos.file as usize)?.as_ref()?.aliases.get(a).copied()
    }

    /// The internal name of `a.name`, where alias `a` names file `g`; `None` after an error.
    fn member(&mut self, a: &str, g: u16, name: &str, pos: Pos) -> Option<String> {
        let found = self.exports.get(g as usize).and_then(|m| m.get(name)).cloned().unwrap_or_default();
        if found.len() == 1 {
            return Some(found[0].clone());
        }
        let label = self.file_label(pos.file, g);
        if found.len() > 1 {
            self.error(pos, "E015", format!("'{}.{}' is defined twice in the files of \"{}\"", a, name, label), "rename one of them");
            return None;
        }
        if self.homes.get(name).map_or(false, |d| d.iter().any(|x| x.0 == g)) && is_private(name) {
            self.private_error(name, g, pos);
            return None;
        }
        let cands: Vec<String> = self.exports.get(g as usize).map(|m| m.keys().cloned().collect()).unwrap_or_default();
        let fix = match nearest(name, cands.iter()) {
            Some(s) => format!("did you mean `{}.{}`?", a, s),
            None => format!("`lychee summary {}` lists its public names", label),
        };
        self.error(pos, "E010", format!("\"{}\" has no public name '{}'", label, name), fix);
        None
    }

    /// The internal name of a struct or enum as written at `pos` (`Row` or `csv.Row`); `None` after an error.
    fn type_name(&mut self, n: &str, pos: Pos, what: &str) -> Option<String> {
        if let Some((a, m)) = n.split_once('.') {
            let Some(g) = self.alias_file(a, pos) else {
                let fix = format!("import the file as {}: `import \"...\" as {}`", a, a);
                self.error(pos, "E014", format!("unknown {} '{}'", what, n), fix);
                return None;
            };
            return self.member(a, g, m, pos);
        }
        match self.scoped(n, pos) {
            Ok(x) => Some(x),
            Err(true) => None,
            Err(false) => {
                let fix = self.hidden_fix(n, pos);
                self.error(pos, "E014", format!("unknown {} '{}'", what, n), fix);
                None
            }
        }
    }

    /// A type as written at `pos` with its struct and enum names made internal. Names in
    /// `tps` are type parameters.
    fn tr_type_with(&mut self, t: &Type, pos: Pos, tps: &[String]) -> Type {
        if self.trusted.get(pos.file as usize).copied().unwrap_or(true) {
            return t.clone();
        }
        match t {
            Type::Struct(n) if !tps.contains(n) => match self.type_name(n, pos, "type") {
                Some(x) => Type::Struct(x),
                None => Type::Err,
            },
            Type::Gen(n, args) => {
                let args = args.iter().map(|a| self.tr_type_with(a, pos, tps)).collect();
                match self.type_name(n, pos, "type") {
                    Some(x) => Type::Gen(x, args),
                    None => Type::Err,
                }
            }
            Type::Slice(e) => Type::Slice(Box::new(self.tr_type_with(e, pos, tps))),
            Type::Opt(e) => Type::Opt(Box::new(self.tr_type_with(e, pos, tps))),
            Type::Chan(e) => Type::Chan(Box::new(self.tr_type_with(e, pos, tps))),
            Type::Map(k, v) => {
                let k = self.tr_type_with(k, pos, tps);
                Type::Map(Box::new(k), Box::new(self.tr_type_with(v, pos, tps)))
            }
            Type::Fn(ps, r, f) => {
                let ps = ps.iter().map(|p| self.tr_type_with(p, pos, tps)).collect();
                Type::Fn(ps, Box::new(self.tr_type_with(r, pos, tps)), *f)
            }
            _ => t.clone(),
        }
    }

    /// A type written in a function body: internal names, then type arguments of the instance.
    fn subst_written(&mut self, t: &Type, pos: Pos) -> Type {
        let tps: Vec<String> = self.tenv.keys().cloned().collect();
        let t = self.tr_type_with(t, pos, &tps);
        self.subst(&t, pos)
    }

    /// A name that the file of a call `x.f(...)` does not see: a public function of the file
    /// that defines the type of x.
    fn method_home(&self, name: &str, recv: &Type) -> Option<String> {
        let Type::Struct(n) = recv else { return None };
        let f = self.type_files.get(n).or_else(|| self.inst_of.get(n).and_then(|g| self.type_files.get(&g.0)))?;
        let v = self.exports.get(*f as usize)?.get(name)?;
        if v.len() == 1 { Some(v[0].clone()) } else { None }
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
                if **e == Type::Err {
                    return;
                }
                if box_of(e).is_some() {
                    return;
                }
                if !e.is_ref() {
                    self.error(
                        pos,
                        "E014",
                        format!("optional of {} is not supported", e.show()),
                        "optionals work for numbers, bool, str, lists, maps, structs and enums",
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
                if !matches!(**k, Type::Int | Type::Str | Type::Err) {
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
        if let (Some(r), false, false) = (&mut self.rec, self.quiet, name.is_empty()) {
            r.decls.push(Decl { func: self.func, slot, name: name.to_string(), ty: ty.clone(), pos });
        }
        self.scopes.last_mut().unwrap().insert(name.to_string(), (slot, ty));
        slot
    }

    /// Records a checked expression for the language server.
    fn note(&mut self, written: Written, e: &Expr) {
        let name = match &written {
            Written::Name(n) | Written::Call(n) | Written::Field(n) | Written::Method(n) => n.as_str(),
            _ => "",
        };
        let field = |c: &Checker, o: &Expr, i: usize, want: &str| match &o.ty {
            Type::Struct(s) if c.structs.get(s).map_or(false, |fs| fs.get(i).map_or(false, |f| want.is_empty() || f.0 == want)) => Target::Field(c.inst_of.get(s).map_or(s.clone(), |g| g.0.clone()), i),
            _ => Target::None,
        };
        let mut func = self.func;
        let target = match &e.kind {
            EK::Local(s) if !name.is_empty() => Target::Local(*s),
            EK::Field(o, f, i) if f == name && matches!(&written, Written::Name(_)) && matches!(&o.ty, Type::Struct(n) if n.starts_with("__env")) => match self.capture_origin(*i) {
                Some((fi, s)) => {
                    func = fi;
                    Target::Local(s)
                }
                None => Target::None,
            },
            EK::FuncRef(f) => Target::Func(generic_name(f)),
            EK::Call(f, _) if !name.is_empty() && plain(f) == name && self.sigs.contains_key(f) => Target::Func(generic_name(f)),
            EK::CallValue(callee, _) => match &callee.kind {
                EK::Local(s) => Target::Local(*s),
                EK::Field(o, _, i) => field(self, o, *i, ""),
                _ => Target::None,
            },
            EK::Field(o, f, i) if f == name => field(self, o, *i, name),
            EK::EnumLit(tag, _) => match &e.ty {
                Type::Struct(en) => match self.enums.get(en).and_then(|vs| vs.get(*tag)) {
                    Some(v) if written_name(&v.0) == name => Target::Variant(v.0.clone()),
                    _ => Target::None,
                },
                _ => Target::None,
            },
            _ => Target::None,
        };
        if let (Some(r), false) = (&mut self.rec, self.quiet) {
            r.notes.push(Note { pos: e.pos, func, written, ty: e.ty.clone(), target });
        }
    }

    /// The local that field `i` of the current literal's environment was captured from: the
    /// function it belongs to and its slot.
    fn capture_origin(&self, i: usize) -> Option<(usize, usize)> {
        let mut v = &self.captures.get(i.checked_sub(1)?)?.2;
        let mut k = self.outer.len();
        while k > 0 {
            k -= 1;
            match &v.kind {
                EK::Local(s) => return Some((*self.outer_funcs.get(k)?, *s)),
                EK::Field(_, _, j) => v = &self.outer[k].captures.get(j.checked_sub(1)?)?.2,
                _ => return None,
            }
        }
        None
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
            // A number or bool must be in its box by now (`lit_to_float`).
            (_, Type::Opt(t)) => f == &**t && box_of(t).is_none(),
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
            (Type::Slice(a), Type::Slice(b)) if **a == Type::Int && **b == Type::Float => "convert with `map(xs, x => float(x))`".to_string(),
            (Type::Slice(a), Type::Slice(b)) if **a == Type::Float && **b == Type::Int => "convert with `map(xs, x => int(x))` (drops the fractions), or make the other list a `[]float`".to_string(),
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
        let holder = if n.starts_with("__append") && a.len() == 2 { base_local(&a[0]) } else { None };
        let value = if holder.is_some() { Some(a[1].clone()) } else { None };
        if let EK::Local(slot) = a[0].kind {
            self.touched.push(slot);
        }
        *n = form.to_string();
        e.ty = Type::Void;
        if let Some(v) = value {
            self.store_edges(holder, &v, pos);
        }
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
                // The declared type is resolved first: the value may take its type from it.
                let annot = annot.as_ref().map(|t| self.subst_written(t, pos));
                self.expect = annot.clone();
                if matches!(e.kind, EK::Lambda(_)) {
                    self.binding = Some(name.clone());
                }
                self.expr(e);
                self.binding = None;
                let ty = match annot {
                    Some(t) => {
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
                    EK::StructLit(_, fields) => fields.iter().flat_map(|f| held_locals(&f.2)).collect(),
                    EK::EnumLit(_, items) | EK::ArrayLit(items) => items.iter().flat_map(held_locals).collect(),
                    EK::Closure(_, _, vals) => vals.iter().filter_map(local_of).collect(),
                    _ => Vec::new(),
                };
                for b in held {
                    self.edges.push((*slot, b, pos));
                }
            }
            SK::Assign(target, e) => {
                // `xs[f()] += 1` arrives as `xs[f()] = xs[f()] + 1` with the target copied, position included.
                if has_call(target) && matches!(&e.kind, EK::Binary(_, l, _) if has_call(l) && l.pos == target.pos) {
                    self.error(pos, "E019", "compound assignment target contains a call", "store the call result in a variable first");
                }
                // A function literal or a variant of a generic enum takes its type from the
                // target, which is then checked first.
                let mut late = self.deferrable(e);
                if !late {
                    self.expr(e);
                }
                let name = match &target.kind {
                    EK::Ident(n) => Some(n.clone()),
                    _ => None,
                };
                let is_const = matches!(&target.kind, EK::Ident(n) if self.var_type(n).is_none() && self.consts.contains_key(n));
                if is_const {
                    if late {
                        self.expr(e);
                    }
                    self.error(pos, "E019", "cannot assign to a const", "use a local variable");
                    return;
                }
                let tname = match &target.kind {
                    EK::Ident(n) => Some(n.clone()),
                    _ => None,
                };
                match &mut target.kind {
                    EK::Ident(_) | EK::Field(..) => {
                        self.expr(target);
                        if late {
                            self.expect = Some(target.ty.clone());
                            self.expr(e);
                            late = false;
                        }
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
                        // A function literal keeps the values it captured: they cannot change.
                        if let Some(n) = &tname {
                            if self.lookup(n).is_none() && self.var_type(n).is_some() {
                                self.error(
                                    pos,
                                    "E019",
                                    format!("cannot assign to '{}' inside a function literal: the literal has a copy of it, taken when it was created", n),
                                    "keep the value in a struct field or a list, which the literal shares, or return the new value",
                                );
                            }
                        }
                        if let EK::Local(slot) = target.kind {
                            if self.captured.contains(&slot) {
                                let n = self.slot_names[slot].clone();
                                self.error(
                                    pos,
                                    "E019",
                                    format!("cannot assign to '{}' after a function literal captured it: the literal keeps the value it had", n),
                                    "assign it before the literal, or keep the value in a struct field or a list, which the literal shares",
                                );
                            }
                            self.assigned.push(slot);
                        }
                    }
                    EK::Index(obj, idx) => {
                        let ot = self.expr(obj);
                        self.expr(idx);
                        if late {
                            self.expect = match &ot {
                                Type::Map(_, v) => Some((**v).clone()),
                                Type::Slice(t) => Some((**t).clone()),
                                _ => None,
                            };
                            self.expr(e);
                            late = false;
                        }
                        match ot {
                            Type::Map(k, v) => {
                                self.want(idx, &k, "map key");
                                lit_to_float(e, &v);
                                self.want(e, &v, "assigned value");
                                let holder = base_local(obj);
                                let value = e.clone();
                                self.store_edges(holder, &value, pos);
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
                        if late {
                            self.expr(e);
                        }
                        self.error(pos, "E019", "cannot assign to this expression", "assign to a variable, a field or an element");
                        return;
                    }
                }
                if late {
                    self.expr(e);
                }
                let t = target.ty.clone();
                lit_to_float(e, &t);
                match &name {
                    Some(n) if t == Type::Int && e.ty == Type::Float => {
                        self.error(e.pos, "E012", "assigned value: expected int, got float", format!("declare `{}` as a float, as in `{} := 0.0`, or convert with `int(x)` (drops the fraction)", n, n));
                    }
                    _ => self.want(e, &t, "assigned value"),
                }
                // Remember which local ends up stored inside which, for the cycle check.
                let appended = match &e.kind {
                    EK::Call(n, a) if n.starts_with("__append") && a.len() == 2 => Some(a[1].clone()),
                    _ => None,
                };
                let holder = match &target.kind {
                    EK::Field(o, ..) | EK::Index(o, _) => base_local(o),
                    EK::Local(slot) if appended.is_some() => Some(*slot),
                    _ => None,
                };
                let value = appended.unwrap_or_else(|| e.clone());
                self.store_edges(holder, &value, pos);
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
                if let Some(boxed) = box_of(&inner) {
                    // The test gives the box; the name is the value in it.
                    let held = Type::Struct(boxed.into());
                    *slot = self.declare("", held.clone(), pos);
                    let v = self.declare(name, inner.clone(), pos);
                    self.block_noscope(a);
                    let get = EK::Field(Box::new(Expr::typed(EK::Local(*slot), pos, held)), "v".into(), 0);
                    a.insert(0, Stmt { kind: SK::Let(name.clone(), None, Expr::typed(get, pos, inner), v), pos });
                } else {
                    *slot = self.declare(name, inner, pos);
                    self.block_noscope(a);
                }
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
                        // `for k, v in f() { }`: `if true { m := f(); for k, v in m { } }`.
                        let bind = Stmt { kind: SK::Let("#map".into(), None, orig, 0), pos };
                        let lp = SK::ForEach(idx.take(), var.clone(), Expr::new(EK::Ident("#map".into()), pos), *slots, std::mem::take(body));
                        s.kind = SK::If(Expr::new(EK::Bool(true), pos), vec![bind, Stmt { kind: lp, pos }], Vec::new());
                        self.stmt(s);
                        return;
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
                        if self.fallible && matches!(&e.kind, EK::Call(n, _) | EK::GenCall(n, _, _) if self.sigs.get(&self.callee(n, pos)).map_or(false, |s| s.fallible)) {
                            let inner = std::mem::replace(e, int(0, pos));
                            *e = Expr::new(EK::Try(Box::new(inner)), pos);
                        }
                        if !self.infer_ret && ret != Type::Void {
                            self.expect = Some(ret.clone());
                        }
                        self.expr(e);
                        if self.infer_ret {
                            // An arrow literal returns the type of its first returned value.
                            self.infer_ret = false;
                            match e.ty.clone() {
                                Type::Void => {
                                    // The body is a call that returns nothing.
                                    self.ret = Type::Void;
                                    let v = std::mem::replace(e, int(0, pos));
                                    s.kind = SK::Expr(v);
                                    if let SK::Expr(v) = &mut s.kind {
                                        self.act_in_place(v, pos);
                                    }
                                }
                                Type::NoneT | Type::EmptyList => {
                                    self.error(pos, "E018", "cannot infer the result type of this function literal", "write the literal with its types: `fn(x int) ?T { ... }`");
                                    self.ret = Type::Err;
                                }
                                t => self.ret = t,
                            }
                            return;
                        }
                        if ret == Type::Void {
                            self.error(pos, "E012", "this function returns nothing", "declare a return type: `fn f() int`");
                        } else {
                            lit_to_float(e, &ret);
                            self.want(e, &ret, "return value");
                        }
                    }
                    None => {
                        if self.infer_ret {
                            self.infer_ret = false;
                            self.ret = Type::Void;
                        } else if ret != Type::Void {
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
                // `a && b` is `assert a` and then `assert b`, each saying which part failed.
                let cond = std::mem::replace(e, int(0, pos));
                let mut parts = Vec::new();
                split_and(cond, &mut parts);
                let total = parts.len();
                let mut chain: Vec<Stmt> = Vec::new();
                for (i, part) in parts.into_iter().enumerate().rev() {
                    let mut detail = self.assert_detail(&part);
                    if detail.is_none() && total > 1 {
                        detail = Some(Expr::typed(EK::Str(format!(": part {} of {}", i + 1, total).into_bytes()), pos, Type::Str));
                    }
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
                    let not = Expr::typed(EK::Unary("!", Box::new(part)), pos, Type::Bool);
                    chain = vec![Stmt { kind: SK::If(not, vec![Stmt { kind: failure, pos }], chain), pos }];
                }
                s.kind = chain.pop().unwrap().kind;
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
                    let found = variants.iter().position(|v| written_name(&v.0) == arm.variant);
                    let tys: Vec<Type> = found.map(|i| variants[i].1.clone()).unwrap_or_default();
                    match found {
                        Some(i) => {
                            arm.tag = i;
                            // The language server finds the variant of an arm by its note.
                            if let (Some(r), false) = (&mut self.rec, self.quiet) {
                                let target = Target::Variant(variants[i].0.clone());
                                r.notes.push(Note { pos: arm.pos, func: self.func, written: Written::Name(arm.variant.clone()), ty: t.clone(), target });
                            }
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
                        let missing: Vec<&str> = variants.iter().filter(|v| !seen.iter().any(|s| s == written_name(&v.0))).map(|v| v.0.as_str()).collect();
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
    /// The module whose functions start like this name, when the program does not import it.
    fn missing_module(&self, name: &str) -> Option<&'static str> {
        const OF: [(&str, &str, &str); 4] = [("db_", "db_open", "std/db"), ("web_", "web_setup", "std/web"), ("ws_", "ws_accept", "std/ws"), ("http_", "http_serve", "std/http")];
        OF.iter().find(|m| name.starts_with(m.0) && !self.sigs.contains_key(m.1)).map(|m| m.2)
    }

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
                // contains(text, part) is find(text, part) >= 0; the position says nothing.
                (EK::Call(n, a), EK::Int(0)) if n == "find" && *op == ">=" => ("contains", &a[0], &a[1]),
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
        if op != "contains" && l.ty == Type::Str && r.ty == Type::Str {
            // Texts that print alike but differ are shown with escapes, decided at run time.
            return Some(call("__astr", vec![l.clone(), r.clone(), lit(op.to_string())], Type::Str, pos));
        }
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
        let expect = self.expect.take();
        let pos = e.pos;
        let kind = std::mem::replace(&mut e.kind, EK::None);
        let written = if self.rec.is_some() && !self.is_trusted(pos) { Some(written(&kind)) } else { None };
        let (k, t) = self.expr_kind(kind, pos, fok, &e.ty, discard, expect);
        e.kind = k;
        e.ty = t.clone();
        if let Some(w) = written {
            self.note(w, e);
        }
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
            Type::Opt(e) => format!("?{}", self.desc(&held(e))),
            Type::Struct(n) => format!("@{};", n),
            Type::Chan(_) => "c".into(),
            Type::Fn(..) => "F".into(),
            _ => "i".into(),
        }
    }

    /// Layout of the structs and enums that a value of type `t` can contain, for the copies
    /// made by `spawn` and `send`: "Name=S<type id>;T,T," or "Name=E<type id>;T,T,|T,|", one per line.
    /// The code generator fills in the type ids, which are known only after the check.
    fn copy_defs(&self, t: &Type) -> String {
        let mut seen: Vec<String> = Vec::new();
        let mut work = vec![t.clone()];
        let mut out = String::from("\n");
        while let Some(t) = work.pop() {
            match t {
                Type::Opt(e) => work.push(held(&e)),
                Type::Slice(e) | Type::Chan(e) => work.push(*e),
                Type::Map(k, v) => {
                    work.push(*k);
                    work.push(*v);
                }
                Type::Struct(n) if !seen.contains(&n) => {
                    seen.push(n.clone());
                    if let Some(fs) = self.structs.get(&n) {
                        out.push_str(&format!("{}=S;", n));
                        for (_, ft) in fs {
                            out.push_str(&self.desc(ft));
                            out.push(',');
                            work.push(ft.clone());
                        }
                    } else if let Some(vs) = self.enums.get(&n) {
                        out.push_str(&format!("{}=E;", n));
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
        [Expr::typed(EK::Str(self.desc(t).into_bytes()), pos, Type::Str), Expr::typed(EK::Layouts(self.copy_defs(t).into_bytes()), pos, Type::Str)]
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

    fn expr_kind(&mut self, kind: EK, pos: Pos, fok: bool, old_ty: &Type, discard: bool, expect: Option<Type>) -> (EK, Type) {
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
                        Some(a) => concat(a, s, pos),
                    });
                }
                (acc.unwrap().kind, Type::Str)
            }
            EK::Ident(name) => {
                let qualified = std::mem::take(&mut self.qualified);
                if !qualified {
                    if let Some(r) = self.lookup_var(&name, pos) {
                        return r;
                    }
                }
                let iname = if qualified {
                    name.clone()
                } else {
                    match self.scoped(&name, pos) {
                        Ok(n) => n,
                        Err(true) => return (EK::Int(0), Type::Err),
                        Err(false) => {
                            let fix = self.hidden_fix(&name, pos);
                            self.error(pos, "E010", format!("unknown name '{}'", name), fix);
                            return (EK::Int(0), Type::Err);
                        }
                    }
                };
                if let Some(c) = self.consts.get(&iname) {
                    return (c.kind.clone(), c.ty.clone());
                }
                if let Some((i, ty)) = self.globals.get(&name) {
                    return (EK::Global(*i), ty.clone());
                }
                if let Some((en, tag, tys)) = self.variants.get(&iname).cloned() {
                    if tys.is_empty() && self.genums.contains_key(&en) {
                        // A variant without values of a generic enum takes its type arguments from where it is used.
                        if let Some(inst) = self.expected_inst(&expect, &en) {
                            return (EK::EnumLit(tag, Vec::new()), Type::Struct(inst));
                        }
                        let tps = self.genums[&en].tparams.join(", ");
                        self.error(pos, "E018", format!("cannot infer the type of '{}'", name), format!("give it a type: `var x {}[{}] = {}`", en, tps, name));
                        return (EK::Int(0), Type::Err);
                    }
                    if tys.is_empty() {
                        return (EK::EnumLit(tag, Vec::new()), Type::Struct(en));
                    }
                    let shape: Vec<String> = tys.iter().map(|t| t.show()).collect();
                    self.error(pos, "E013", format!("variant '{}' carries {} value(s)", name, tys.len()), format!("write `{}({})` with values of those types", name, shape.join(", ")));
                    return (EK::Int(0), Type::Err);
                }
                // A function named without a call is a value of its function type.
                let fname = iname.clone();
                if let Some(sig) = self.sigs.get(&fname).cloned() {
                    if !sig.ext && (!fname.starts_with("__") || self.is_trusted(pos)) && !sig.tparams.is_empty() {
                        return self.generic_ref(&fname, pos, expect);
                    }
                    if !sig.ext && (!fname.starts_with("__") || self.is_trusted(pos)) {
                        if self.lifts(&Expr::new(EK::Ident(name.clone()), pos), expect.as_ref()) {
                            return self.lift(&fname, &sig, pos);
                        }
                        let ret = if sig.ret == Type::I32 { Type::Int } else { sig.ret.clone() };
                        let params = sig.params.iter().map(|p| p.1.clone()).collect();
                        return (EK::FuncRef(fname), Type::Fn(params, Box::new(ret), sig.fallible));
                    }
                }
                let mut names = self.visible_names();
                names.extend(self.consts.keys().cloned());
                let fix = if self.is_self_name(&name) {
                    format!("a function literal cannot call itself; write a named function `fn {}(...)` instead", name)
                } else if name == "None" || name == "nullptr" || name == "undefined" {
                    "the empty optional is `none`".to_string()
                } else if self.sigs.contains_key(&iname) {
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
            // `error_of(f(x))` is the message of the error of f(x), or none:
            // `(fn() !?str { f(x)?; return none })() catch e { e }`.
            EK::Call(name, mut args) if name == "error_of" && self.var_type(&name).is_none() && self.resolve(&name, pos) == name && !self.sigs.contains_key(&name) => {
                if args.len() != 1 || !matches!(args[0].kind, EK::Call(..) | EK::GenCall(..) | EK::MethodCall(..)) {
                    self.error(pos, "E013", "error_of takes one call of a fallible function", "write `error_of(f(x))`: the message of its error, or none");
                    return (EK::Int(0), Type::Err);
                }
                let tries = Stmt { kind: SK::Expr(Expr::new(EK::Try(Box::new(args.pop().unwrap())), pos)), pos };
                let none = Stmt { kind: SK::Return(Some(Expr::new(EK::None, pos))), pos };
                let lam = Lambda { params: Vec::new(), ret: Some(Type::Opt(Box::new(Type::Str))), fallible: true, full: true, expr_body: false, body: vec![tries, none] };
                let run = Expr::new(EK::MethodCall(Box::new(Expr::new(EK::Lambda(Box::new(lam)), pos)), String::new(), Vec::new()), pos);
                let message = Stmt { kind: SK::Expr(Expr::new(EK::Ident("#e".into()), pos)), pos };
                let mut e = Expr::new(EK::Catch(Box::new(run), "#e".into(), 0, vec![message]), pos);
                let t = self.expr(&mut e);
                (e.kind, t)
            }
            EK::Call(name, args) if name == "__map_of" && !self.is_trusted(pos) => self.map_lit(Vec::new(), args, pos, expect),
            EK::GenCall(name, targs, args) if name == "__map_of" && !self.is_trusted(pos) => {
                let targs = targs.iter().map(|t| self.subst_written(t, pos)).collect();
                self.map_lit(targs, args, pos, expect)
            }
            EK::Call(name, args) => self.call(name, args, pos, fok, expect),
            EK::GenCall(name, targs, args) => self.gen_call(name, targs, args, pos, fok, expect),
            EK::Lambda(lam) => self.lambda(*lam, pos, expect),
            EK::GenLit(t, fields) => match self.subst_written(&t, pos) {
                Type::Struct(n) if self.structs.contains_key(&n) || !self.enums.contains_key(&n) => self.struct_lit(n, fields, pos, false),
                Type::Struct(n) => {
                    self.error(pos, "E014", format!("'{}' is an enum, not a struct", n), "write one of its variants");
                    (EK::Int(0), Type::Err)
                }
                _ => (EK::Int(0), Type::Err),
            },
            EK::MethodCall(mut callee, name, mut args) if name.is_empty() => {
                // `fs[0](x)`, `f(x)(y)`: a call of the function that the value is.
                let t = self.expr(&mut callee);
                let ps = match &t {
                    Type::Fn(ps, _, _) => ps.clone(),
                    Type::Err => Vec::new(),
                    t => {
                        let t = t.show();
                        self.error(pos, "E012", format!("cannot call a value of type {}", t), "only functions can be called");
                        Vec::new()
                    }
                };
                for (i, a) in args.iter_mut().enumerate() {
                    if self.deferrable(a) {
                        self.expect = ps.get(i).cloned();
                    }
                    self.expr(a);
                }
                self.call_value(*callee, args, pos, fok)
            }
            EK::MethodCall(recv, name, args) => {
                // `csv.parse(x)` calls a function of the file imported as csv; `Enum.Variant(x)`
                // is the variant; anything else is `name(recv, args...)`.
                if let EK::Ident(n) = &recv.kind {
                    if self.var_type(n).is_none() {
                        if let Some(g) = self.alias_file(n, pos) {
                            let Some(iname) = self.member(n, g, &name, pos) else {
                                return (EK::Int(0), Type::Err);
                            };
                            self.qualified = true;
                            return self.call(iname, args, pos, fok, expect);
                        }
                        let en = self.resolve(n, pos);
                        if self.enums.contains_key(&en) || self.genums.contains_key(&en) {
                            return self.call(name, args, pos, fok, expect);
                        }
                    }
                }
                // `obj.handler(x)` calls a function stored in a field.
                let field_fn = match &recv.kind {
                    EK::Ident(n) => match self.var_type(n) {
                        Some(Type::Struct(sn)) => self.structs.get(&sn).map_or(false, |fs| fs.iter().any(|f| f.0 == name && matches!(f.1, Type::Fn(..)))),
                        _ => false,
                    },
                    _ => false,
                };
                if field_fn {
                    let mut callee = Expr::new(EK::Field(recv, name, 0), pos);
                    self.expr(&mut callee);
                    let ps = match &callee.ty {
                        Type::Fn(ps, _, _) => ps.clone(),
                        _ => Vec::new(),
                    };
                    let mut args = args;
                    for (i, a) in args.iter_mut().enumerate() {
                        if self.deferrable(a) {
                            self.expect = ps.get(i).cloned();
                        }
                        self.expr(a);
                    }
                    return self.call_value(callee, args, pos, fok);
                }
                let mut all = vec![*recv];
                all.extend(args);
                self.via_method = true;
                self.call(name, all, pos, fok, expect)
            }
            EK::Make(t, mut n) => {
                let t = self.subst_written(&t, pos);
                self.valid_type(&t, pos, false);
                self.expr(&mut n);
                self.want(&n, &Type::Int, "length");
                if let Type::Chan(_) = &t {
                    return (EK::Call("__chan_new".into(), vec![*n]), t);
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
                // `csv.LIMIT` names a name of the file imported as csv; `Enum.Variant` names the variant.
                if let EK::Ident(n) = &obj.kind {
                    if self.var_type(n).is_none() {
                        if let Some(g) = self.alias_file(n, pos) {
                            let Some(iname) = self.member(n, g, &name, pos) else {
                                return (EK::Int(0), Type::Err);
                            };
                            self.qualified = true;
                            return self.expr_kind(EK::Ident(iname), pos, fok, old_ty, discard, expect);
                        }
                        let en = self.resolve(n, pos);
                        if self.enums.contains_key(&en) || self.genums.contains_key(&en) {
                            return self.expr_kind(EK::Ident(name), pos, fok, old_ty, discard, expect);
                        }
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
            EK::StructLit(name, fields) => {
                let Some(name) = self.type_name(&name, pos, "struct") else {
                    return (EK::Int(0), Type::Err);
                };
                if self.gstructs.contains_key(&name) {
                    return self.generic_struct_lit(name, fields, pos, expect);
                }
                self.struct_lit(name, fields, pos, false)
            }
            EK::ArrayLit(mut items) => {
                if items.is_empty() {
                    return (EK::ArrayLit(items), Type::EmptyList);
                }
                let mut want_elem = match &expect {
                    Some(Type::Opt(o)) if matches!(**o, Type::Slice(_)) => match &**o {
                        Type::Slice(t) => Some((**t).clone()),
                        _ => None,
                    },
                    Some(Type::Slice(t)) => Some((**t).clone()),
                    _ => None,
                };
                // A list that starts with a function literal takes its element type from the
                // first element that has a type of its own.
                let mut first = None;
                if want_elem.is_none() && self.deferrable(&items[0]) {
                    if let Some(j) = items.iter().position(|i| !self.deferrable(i)) {
                        self.expr(&mut items[j]);
                        want_elem = Some(items[j].ty.clone());
                        first = Some(j);
                    }
                }
                let mut elem = Type::Err;
                for i in 0..items.len() {
                    let (before, rest) = items.split_at_mut(i);
                    let e = &mut rest[0];
                    self.expect = if i == 0 { want_elem.clone() } else { want_elem.clone().or_else(|| if as_floats(&elem) == elem { Some(elem.clone()) } else { None }) };
                    if first != Some(i) {
                        self.expr(e);
                    }
                    self.expect = None;
                    if let (0, Some(t @ Type::Opt(_))) = (i, &want_elem) {
                        // A list of optionals may start with a plain value or with none.
                        elem = t.clone();
                        lit_to_float(e, t);
                        self.want(e, &elem, "list element");
                    } else if i == 0 {
                        // Where a list of floats is expected, `[1, 2.5]` is one.
                        if want_elem == Some(Type::Float) {
                            lit_to_float(e, &Type::Float);
                        }
                        elem = e.ty.clone();
                        if elem == Type::NoneT || elem == Type::Void {
                            self.error(e.pos, "E018", "cannot infer the element type", "start from `make([]?Type, 0)` and append");
                            elem = Type::Err;
                        }
                    } else {
                        if elem == Type::EmptyList && matches!(e.ty, Type::Slice(_)) {
                            // `[[], [1]]`: the first item that is not empty has the type.
                            elem = e.ty.clone();
                        } else if e.ty != elem && e.ty == as_floats(&elem) && want_elem.as_ref() != Some(&elem) && before.iter().all(|b| b.ty == Type::EmptyList || fits_floats(b, &e.ty)) {
                            // One float makes floats of the ints before it: `[1, 2.5]`.
                            for b in before.iter_mut() {
                                lit_to_float(b, &e.ty);
                            }
                            elem = e.ty.clone();
                        }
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
                let optionals = matches!(&lt, Type::Slice(t) if matches!(**t, Type::Opt(_))) && matches!(r.kind, EK::ArrayLit(_));
                if optionals || self.deferrable(&r) {
                    self.expect = Some(lt.clone());
                }
                let rt = self.expr(&mut r);
                self.binary(op, l, r, lt, rt, pos)
            }
            EK::Try(mut inner) => {
                self.fok = true;
                self.expect = expect;
                let t = self.expr(&mut inner);
                if matches!(t, Type::Opt(_)) && !self.is_fallible_call(&inner) {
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
                self.expect = expect;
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
                if t != Type::Void && t != Type::Err && !discard && !yields && !diverges(&body, &self.nevers) {
                    self.error(
                        pos,
                        "E023",
                        format!("this catch block must end with a value of type {}, or leave with return, fail, break, continue or exit(code)", t.show()),
                        "for a plain fallback write `call() or default`; to test the message, `assert error_of(call()) == \"...\"`",
                    );
                }
                (EK::Catch(inner, name, slot, body), t)
            }
            EK::Or(mut inner, mut d, _) => {
                self.fok = true;
                self.expect = expect;
                let t = self.expr(&mut inner);
                if self.deferrable(&d) {
                    self.expect = Some(match &t {
                        Type::Opt(u) => (**u).clone(),
                        t => t.clone(),
                    });
                }
                self.expr(&mut d);
                self.or_tail(inner, d, t, pos)
            }
            // Nodes produced by this pass are already typed.
            k => (k, old_ty.clone()),
        }
    }

    /// A struct literal of a known struct. With `checked`, the field values are already checked.
    fn struct_lit(&mut self, name: String, mut fields: Vec<(String, usize, Expr)>, pos: Pos, checked: bool) -> (EK, Type) {
        {
            {
                let Some(def) = self.structs.get(&name).cloned() else {
                    let fix = match nearest(&name, self.structs.keys()) {
                        Some(s) => format!("did you mean `{}`?", s),
                        None => format!("define `struct {} {{ ... }}`", name),
                    };
                    self.error(pos, "E014", format!("unknown struct '{}'", name), fix);
                    return (EK::Int(0), Type::Err);
                };
                for (fname, idx, e) in fields.iter_mut() {
                    if !checked {
                        self.expect = def.iter().find(|f| f.0 == *fname).map(|f| f.1.clone());
                        self.expr(e);
                    }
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
        }
    }

    fn binary(&mut self, op: &'static str, mut l: Box<Expr>, mut r: Box<Expr>, lt: Type, rt: Type, pos: Pos) -> (EK, Type) {
        if lt == Type::Err || rt == Type::Err {
            let t = if matches!(op, "==" | "!=" | "<" | "<=" | ">" | ">=" | "&&" | "||") { Type::Bool } else { Type::Err };
            return (EK::Binary(op, l, r), t);
        }
        let optional = matches!(lt, Type::Opt(_)) || matches!(rt, Type::Opt(_));
        if lt == Type::Float && !optional {
            lit_to_float(&mut r, &Type::Float);
        }
        if rt == Type::Float && !optional {
            lit_to_float(&mut l, &Type::Float);
        }
        let (lt, rt) = (l.ty.clone(), r.ty.clone());
        if (lt == Type::Float || rt == Type::Float) && lt != Type::Str && rt != Type::Str && !(optional && matches!(op, "==" | "!=")) {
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
            "+" if lt == Type::Str && rt == Type::Str => (concat(*l, *r, pos).kind, Type::Str),
            "+" if lt == Type::Str || rt == Type::Str => {
                // Text plus any value joins their text forms.
                let a = self.to_str(*l);
                let b = self.to_str(*r);
                (concat(a, b, pos).kind, Type::Str)
            }
            "+" | "-" | "*" | "/" | "%" | "&" | "|" | "^" | "<<" | ">>" => {
                self.want(&l, &Type::Int, &format!("left operand of '{}'", op));
                self.want(&r, &Type::Int, &format!("right operand of '{}'", op));
                (EK::Binary(op, l, r), Type::Int)
            }
            "==" | "!=" => {
                // `x == 5` with an optional x compares two boxes.
                let (mut lt, mut rt) = (lt, rt);
                if matches!(&lt, Type::Opt(t) if box_of(t).is_some()) && !matches!(rt, Type::Opt(_)) {
                    lit_to_float(&mut r, &lt);
                    rt = r.ty.clone();
                } else if matches!(&rt, Type::Opt(t) if box_of(t).is_some()) && !matches!(lt, Type::Opt(_)) {
                    lit_to_float(&mut l, &rt);
                    lt = l.ty.clone();
                } else if is_float_list(&lt) {
                    lit_to_float(&mut r, &lt);
                    rt = r.ty.clone();
                } else if is_float_list(&rt) {
                    lit_to_float(&mut l, &rt);
                    lt = l.ty.clone();
                }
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

    /// `value or default`, with both sides checked.
    fn or_tail(&mut self, inner: Box<Expr>, mut d: Box<Expr>, t: Type, pos: Pos) -> (EK, Type) {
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
                if box_of(&u).is_some() {
                    // The default goes into a box too, and the value is read from either.
                    let t = Type::Opt(u.clone());
                    lit_to_float(&mut d, &t);
                    let either = Expr::typed(EK::Or(inner, d, false), pos, held(&u));
                    return (EK::Field(Box::new(either), "v".into(), 0), *u);
                }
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


    fn arity(&mut self, name: &str, args: &[Expr], n: usize, usage: &str, pos: Pos) -> bool {
        if args.len() != n {
            self.error(pos, "E013", format!("{} takes {} argument(s), got {}", name, n, args.len()), format!("usage: {}", usage));
            return false;
        }
        true
    }

    /// `spawn(f, value)`, `send(c, value)`, `recv(c)`, `select(a, b)` and `close(c)`. The values cross to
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
                // The captured values live in this thread's heap.
                if matches!(f.kind, EK::Closure(..)) {
                    self.error(pos, "E012", "spawn needs a function that captures nothing, and this function literal captures values", "pass them as the argument instead: `spawn(f, value)`, with a struct for several values");
                    return bad;
                }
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
                        // spawn starts a thread; another program is started with start.
                        let fix = if *t == Type::Str { "spawn starts a thread; start another program with `start(cmd)?`" } else { "pass a function by its name: `spawn(work, value)`" };
                        let t = t.show();
                        self.error(pos, "E012", format!("spawn needs a function, got {}", t), fix);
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
                    Type::Fn(ps, r, true) if ps.len() == 2 && ps[0] == req && **r == resp => ps[1].clone(),
                    Type::Err => return bad,
                    t => {
                        let t = t.show();
                        self.error(pos, "E012", format!("http_serve with a state needs a handler fn(Request, T) !Response, got {}", t), "write `fn handle(req Request, state T) !Response` and call `http_serve(port, handle, state)`");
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
            // select(a, b, ms): the position of the first channel with something to receive.
            "select" => {
                let usage = "usage: select(a, b) waits until channel a (0) or b (1) has a message or is closed; select(a, b, ms) gives -1 after ms milliseconds";
                let ms = if args.len() > 1 && args.last().is_some_and(|a| a.ty == Type::Int) { args.pop().unwrap() } else { int(1 << 62, pos) };
                if args.is_empty() {
                    self.error(pos, "E013", "select needs a channel", usage);
                    return bad;
                }
                let mut set = int(0, pos);
                for c in args.drain(..) {
                    match &c.ty {
                        Type::Chan(_) => {}
                        Type::Err => return bad,
                        t => {
                            let t = t.show();
                            self.error(pos, "E012", format!("select needs channels, got {}", t), usage);
                            return bad;
                        }
                    }
                    set = Expr::typed(EK::Call("__sel_add".into(), vec![set, c]), pos, Type::Int);
                }
                Some((EK::Call("__sel_wait".into(), vec![set, ms]), Type::Int))
            }
            "send" | "recv" | "#recv" | "close" => {
                let n = if name == "send" { 2 } else { 1 };
                let usage = match name {
                    "send" => "send(channel, value)",
                    "close" => "close(channel)",
                    _ => "recv(channel), or recv(channel, ms) to wait for ms milliseconds at most",
                };
                if args.len() != n && !(name == "recv" && args.len() == 2) {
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
                        let ms = args.pop();
                        if let Some(ms) = &ms {
                            self.want(ms, &Type::Int, "milliseconds to wait");
                        }
                        let [d, defs] = self.copy_args(&t, pos);
                        match ms {
                            Some(ms) => Some((EK::Call("__chan_recv_ms".into(), vec![c, ms, d, defs]), t)),
                            None => Some((EK::Call("__chan_recv".into(), vec![c, d, defs]), t)),
                        }
                    }
                }
            }
            _ => None,
        }
    }

    fn call(&mut self, name: String, mut args: Vec<Expr>, pos: Pos, fok: bool, expect: Option<Type>) -> (EK, Type) {
        let qualified = std::mem::take(&mut self.qualified);
        let via_method = std::mem::take(&mut self.via_method);
        // Function literals and the variants of generic enums take their type from the
        // parameter, so they are checked after the other arguments.
        let deferred: Vec<bool> = (0..args.len())
            .map(|i| {
                let want = self.expect_arg(&name, &args, i, pos);
                self.deferrable(&args[i]) || self.lifts(&args[i], want.as_ref())
            })
            .collect();
        for (a, d) in args.iter_mut().zip(&deferred) {
            if !*d {
                self.expr(a);
            }
        }
        let bad = (EK::Int(0), Type::Err);
        // A variable holding a function is called like a function.
        if let (false, Some(fty @ Type::Fn(..))) = (qualified, self.var_type(&name)) {
            let (kind, _) = self.lookup_var(&name, pos).unwrap();
            if let Type::Fn(ps, _, _) = &fty {
                for (i, a) in args.iter_mut().enumerate() {
                    if deferred[i] {
                        self.expect = ps.get(i).cloned();
                        self.expr(a);
                    }
                }
            }
            let callee = Expr::typed(kind, pos, fty);
            let (k, t) = self.call_value(callee, args, pos, fok);
            return self.direct(k, t);
        }
        // The name as this file sees it.
        let name = if qualified {
            name
        } else {
            match self.scoped(&name, pos) {
                Ok(n) => n,
                Err(true) => return bad,
                Err(false) => match args.first().and_then(|a| if via_method { self.method_home(&name, &a.ty) } else { None }) {
                    Some(n) => n,
                    None => {
                        let fix = self.hidden_fix(&name, pos);
                        self.error(pos, "E011", format!("unknown function '{}'", name), fix);
                        return bad;
                    }
                },
            }
        };
        // Generic functions and the variants of generic enums infer their type arguments.
        if self.gfuncs.contains_key(&name) {
            return self.generic_call(&name, args, deferred, pos, fok, expect, Vec::new());
        }
        if let Some((en, tag, tys)) = self.variants.get(&name).cloned() {
            if self.genums.contains_key(&en) {
                return self.generic_variant(&name, &en, tag, tys, args, deferred, pos, expect);
            }
        }
        for i in 0..args.len() {
            if deferred[i] {
                self.expect = self.expect_arg(&name, &args, i, pos);
                self.expr(&mut args[i]);
            }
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
        // `run` has forms for a list (a program and its arguments, for no shell) and for options,
        // functions of their own in the prelude. Messages keep the name that was written.
        let shown = plain(&name).to_string();
        let list = matches!(&first, Some(Type::Slice(t)) if **t == Type::Str);
        let form = match (name.as_str(), list, args.len()) {
            ("run", true, 1) => "__run_list",
            ("run", true, 2) => "__run_list_with",
            ("run", false, 2) => "__run_with",
            ("run_input", true, 2) => "__run_input_list",
            ("start", true, 1) => "__start_list",
            _ => "",
        };
        let name = if form == "" { name } else { form.to_string() };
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
        // A database row from a struct of plain fields, or from a map[str]str as it is.
        if name == "__db_row" && args.len() == 1 && self.is_trusted(pos) {
            let t = args[0].ty.clone();
            if t.has_err() || !self.db_flat(&t, pos) {
                return bad;
            }
            let a = args.pop().unwrap();
            if matches!(&t, Type::Map(..)) {
                return (a.kind, t);
            }
            let f = self.db_generic("__db_row_of", &t, pos);
            return (EK::Call(f, vec![a]), Type::Map(Box::new(Type::Str), Box::new(Type::Str)));
        }
        if name == "__json_enc" && args.len() == 2 && self.is_trusted(pos) {
            let t = args[1].ty.clone();
            if t.has_err() || !self.json_check(&t, pos) {
                return bad;
            }
            let f = self.json_fn(&t, false, pos);
            return (EK::Call(f, args), Type::Void);
        }
        // Threads and channels. A program may define functions with these names; its own win.
        if !known || name == "#recv" || (name == "http_serve" && args.len() == 3) {
            if let Some(r) = self.thread_builtin(&name, &mut args, pos, fok) {
                return r;
            }
        }
        // A program's own function of this name wins here too.
        if !known && name == "embed" {
            if !self.arity(&name, &args, 1, "embed(\"file\")", pos) {
                return bad;
            }
            let EK::Str(path) = &args[0].kind else {
                self.error(pos, "E012", "embed needs the path as plain text in quotes", "the file is read when the program is compiled: write `embed(\"file.txt\")`");
                return bad;
            };
            let path = String::from_utf8_lossy(path).to_string();
            // Relative to the source file, as an import is.
            let from = std::path::Path::new(&self.files[pos.file as usize]);
            return match std::fs::read(from.parent().unwrap_or(std::path::Path::new("")).join(&path)) {
                Ok(data) => (EK::Str(data), Type::Str),
                Err(_) => {
                    self.error(pos, "E002", format!("cannot read '{}'", path), "embed paths are relative to the source file");
                    bad
                }
            };
        }
        match name.as_str() {
            "print" | "println" | "eprintln" => {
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
                let f = match name.as_str() {
                    "print" => "__print",
                    "println" => "__println",
                    _ => "__eprintln",
                };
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
                // A merge sort compiled for this element type and this function.
                if let (Some(g), Type::Slice(elem), false) = (self.gfuncs.contains_key("__msort").then(|| self.generic("__msort")), &xs.ty, f.ty.has_err() || xs.ty.has_err()) {
                    let tenv: HashMap<String, Type> = [(g.tparams[0].clone(), (**elem).clone())].into_iter().collect();
                    let ptys = vec![xs.ty.clone(), f.ty.clone()];
                    let known = vec![None, self.known_fn(&f)];
                    let inst = self.instance("__msort", &g, tenv, &ptys, &Type::Void, known, pos);
                    return (EK::Call(inst, vec![xs, f]), Type::Void);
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
                "__ld" | "__ldb" | "__addr" | "__tid" | "__call2" | "__callf" | "__syscall" | "__wide" | "__ints" | "__rotl32" | "__wadd" | "__wsub" | "__wmul" | "__float_bits" => Type::Int,
                "__as_float" => Type::Float,
                "__as_str" | "__take_str" => Type::Str,
                "__as_bytes" | "__take_bytes" => Type::Slice(Box::new(Type::Byte)),
                _ => Type::Void,
            };
            return (EK::Call(name, args), t);
        }
        let Some(sig) = self.sigs.get(&name).cloned() else {
            let fix = match name.as_str() {
                "printf" | "puts" | "echo" | "console" | "log" => "use `println(value)` with interpolation: println(\"x=${x}\")".to_string(),
                "string" | "to_string" | "itoa" | "toString" | "String" => "use `str(x)`".to_string(),
                "atoi" | "parseInt" | "to_int" | "parse" => "use `parse_int(s)?`".to_string(),
                "add" | "insert" | "push_back" => "use `xs = append(xs, value)`".to_string(),
                "pop" | "erase" | "splice" => "use `xs = remove(xs, index)`".to_string(),
                "contains_key" | "has_key" | "exists" => "use `has(m, key)`".to_string(),
                "pow" | "exp" | "ln" | "log2" | "log10" | "sin" | "cos" | "tan" | "asin" | "acos" | "atan" | "atan2" | "hypot" | "cbrt" | "gcd" | "lcm" | "ipow" | "isqrt" | "pow_mod" | "is_prime" | "choose" | "clamp" => "add `import \"std/math\"`".to_string(),
                "heap_push" | "heap_pop" | "heappush" | "heappop" => "add `import \"std/heap\"`: h := Heap[int, str]{}, heap_push(h, key, item), heap_pop(h)".to_string(),
                "solve" | "matmul" | "matvec" | "transpose" | "det" | "inv" | "inverse" | "lstsq" | "cholesky" | "eigh" | "svd" | "zeros" | "eye" => "add `import \"std/linalg\"`: a := mat([[2, 1], [1, 3]]), solve(a, b)?, matmul(a, b), inv(a)?".to_string(),
                "brentq" | "newton" | "fsolve" | "roots" | "quad" | "solve_ivp" | "odeint" | "minimize" | "minimize_scalar" => "add `import \"std/solve\"`, which has brentq newton fsolve roots quad solve_ivp minimize minimize_scalar".to_string(),
                "sorted" | "sort_by" => "use `sort(xs, less)` with a function fn(T, T) bool, or `sort_ints(xs)` / `sort_strs(xs)`".to_string(),
                "length" | "size" | "count" => "use `len(x)`".to_string(),
                "index_of" | "indexOf" => "use `find(s, sub)`, which returns -1 when absent".to_string(),
                "get" => "read a map with `m[key] or default`".to_string(),
                "exec" | "system" | "popen" | "subprocess" => "use `run([\"git\", \"log\", name])?`: r.code r.out r.err".to_string(),
                "panic" | "abort" | "die" => "use `fail \"message\"` in a fallible function, or `exit(1)`".to_string(),
                "read_file" | "write_file" | "append_file" | "file_exists" | "delete_file" | "move_file" | "list_dir" | "make_dir" | "delete_dir" | "print_err" if !self.sigs.contains_key("read_file") => "add `import \"std/fs\"`".to_string(),
                "json_encode" | "json_decode" | "json_parse" | "json_text" | "json_get" | "json_quote" | "form_decode" if !self.sigs.contains_key("json_quote") => "add `import \"std/json\"`".to_string(),
                _ if self.missing_module(&name).is_some() => format!("add `import \"{}\"`", self.missing_module(&name).unwrap()),
                _ if self.is_self_name(&name) => format!("a function literal cannot call itself; write a named function `fn {}(...)` instead", name),
                _ => {
                    let hint = if self.var_type(&name).is_some() { Some(format!("'{}' is a variable, not a function", name)) } else { None };
                    hint.or_else(|| {
                        let cands: Vec<String> = self.sigs.keys().filter(|k| !k.starts_with("__") && !k.contains('[')).map(|k| plain(k).to_string()).collect();
                        nearest(&name, cands.iter()).map(|s| format!("did you mean `{}`?", s))
                    })
                        .unwrap_or_else(|| "define it with `fn`, or import the module that has it (see `lychee spec`)".to_string())
                }
            };
            self.error(pos, "E011", format!("unknown function '{}'", name), fix);
            return bad;
        };
        if !self.is_trusted(pos) && form == "" && name.starts_with("__") {
            self.error(pos, "E050", format!("'{}' is reserved for the standard library", name), "");
        }
        let ret = if sig.ret == Type::I32 { Type::Int } else { sig.ret.clone() };
        if sig.fallible && !fok {
            self.error(
                pos,
                "E020",
                format!("the error of '{}' is not handled", shown),
                format!("add `?` to pass it up, `or default` for a fallback value, or `catch e {{ ... }}`: `{}(...)?`", shown),
            );
        }
        if args.len() != sig.params.len() {
            let ps: Vec<String> = sig.params.iter().map(|p| format!("{} {}", p.0, p.1.show())).collect();
            self.error(pos, "E013", format!("{} takes {} argument(s), got {}", shown, sig.params.len(), args.len()), format!("signature: fn {}({})", shown, ps.join(", ")));
            return (EK::Call(name, args), ret);
        }
        let mut out = Vec::new();
        for (mut a, (pname, pt)) in args.into_iter().zip(sig.params.iter()) {
            lit_to_float(&mut a, pt);
            self.want(&a, pt, &format!("argument '{}' of {}", pname, shown));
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

// ---- calls with type arguments, and the JSON conversions written for each type ----

impl Checker {
    /// `name[A, B](args)`: a generic function with its type arguments written, or the JSON
    /// decoder of a type inside std/json.
    fn gen_call(&mut self, name: String, targs: Vec<Type>, mut args: Vec<Expr>, pos: Pos, fok: bool, expect: Option<Type>) -> (EK, Type) {
        let bad = (EK::Int(0), Type::Err);
        // `fs[i](x)` looks like a call with a type argument, but fs is a variable.
        if let [t] = &targs[..] {
            if self.var_type(&name).is_some() {
                if let Some(i) = index_written(t, pos) {
                    let callee = Expr::new(EK::Index(Box::new(Expr::new(EK::Ident(name), pos)), Box::new(i)), pos);
                    let mut e = Expr::new(EK::MethodCall(Box::new(callee), String::new(), args), pos);
                    self.fok = fok;
                    self.expect = expect;
                    let t = self.expr(&mut e);
                    return (e.kind, t);
                }
            }
        }
        let targs: Vec<Type> = targs.iter().map(|t| self.subst_written(t, pos)).collect();
        // `csv.decode[T](x)` names a function of the file imported as csv; `v.f[T](x)` on a
        // variable is `f[T](v, x)`.
        let mut name = name;
        let mut member: Option<String> = None;
        if let Some((a, m)) = name.clone().split_once('.') {
            match self.alias_file(a, pos) {
                Some(g) if self.var_type(a).is_none() => {
                    let Some(iname) = self.member(a, g, m, pos) else {
                        for x in args.iter_mut() {
                            self.expr(x);
                        }
                        return bad;
                    };
                    member = Some(iname);
                }
                _ => {
                    args.insert(0, Expr::new(EK::Ident(a.to_string()), pos));
                    name = m.to_string();
                }
            }
        }
        // In the standard library the type arguments come from an instance, checked already.
        if !self.is_trusted(pos) {
            for t in &targs {
                self.valid_type(t, pos, false);
            }
        }
        if name == "__json_dec" && targs.len() == 1 && self.is_trusted(pos) {
            for a in args.iter_mut() {
                self.expr(a);
            }
            let t = targs[0].clone();
            if t.has_err() || !self.json_check(&t, pos) {
                return bad;
            }
            let f = self.json_fn(&t, true, pos);
            return (EK::Call(f, args), t);
        }
        if name == "__db_struct" && targs.len() == 1 && self.is_trusted(pos) {
            for a in args.iter_mut() {
                self.expr(a);
            }
            let t = targs[0].clone();
            if let Type::Map(..) = t {
                self.error(pos, "E012", format!("rows read as {} need no conversion", t.show()), "use db_select or db_row, which give map[str]str rows");
                return bad;
            }
            if t.has_err() || !self.db_flat(&t, pos) {
                return bad;
            }
            let f = self.db_generic("__db_from_row", &t, pos);
            return (EK::Call(f, args), t);
        }
        let rname = member.clone().unwrap_or_else(|| self.resolve(&name, pos));
        if (member.is_none() && self.var_type(&name).is_some()) || !self.gfuncs.contains_key(&rname) {
            if member.is_none() && self.var_type(&name).is_none() && !self.sigs.contains_key(&rname) && !BUILTINS.contains(&name.as_str()) {
                // An unknown, private or ambiguous function: its own error says more.
                return self.call(name, args, pos, fok, expect);
            }
            for a in args.iter_mut() {
                self.expr(a);
            }
            self.error(pos, "E013", format!("'{}' takes no type arguments", name), format!("remove the brackets: `{}(...)`", name));
            return bad;
        }
        let tps = self.gfuncs[&rname].tparams.clone();
        if targs.len() != tps.len() {
            for a in args.iter_mut() {
                self.expr(a);
            }
            self.error(pos, "E013", format!("{} takes {} type argument(s), got {}", name, tps.len(), targs.len()), format!("write `{}[{}](...)`", name, tps.join(", ")));
            return bad;
        }
        if targs.iter().any(|t| t.has_err()) {
            for a in args.iter_mut() {
                self.expr(a);
            }
            return bad;
        }
        let deferred: Vec<bool> = args.iter().map(|a| self.deferrable(a)).collect();
        for (a, d) in args.iter_mut().zip(&deferred) {
            if !*d {
                self.expr(a);
            }
        }
        self.generic_call(&rname, args, deferred, pos, fok, expect, targs)
    }

    /// Reports a type that cannot be a database row: rows are map[str]str, or structs whose
    /// fields are int, float, bool, byte or str, or optionals of these.
    fn db_flat(&mut self, t: &Type, pos: Pos) -> bool {
        let simple = |t: &Type| matches!(t, Type::Int | Type::Float | Type::Bool | Type::Byte | Type::Str | Type::Err);
        let plain = |t: &Type| simple(t) || matches!(t, Type::Opt(e) if simple(e));
        let fix = "store a list or a nested value as text in a str field, for example with json_encode";
        match t {
            Type::Map(k, v) if **k == Type::Str && **v == Type::Str => true,
            Type::Struct(n) if self.structs.contains_key(n) => {
                let fs = self.structs[n].clone();
                for (f, ft) in &fs {
                    if !plain(ft) {
                        self.error(pos, "E012", format!("database rows hold int, float, bool, byte and str fields, and their optionals: field '{}' of {} is {}", f, n, ft.show()), fix);
                        return false;
                    }
                }
                true
            }
            _ => {
                self.error(pos, "E012", format!("a database row is a struct or a map[str]str, not {}", t.show()), "pass a struct, or a map[str]str such as db_fields([\"name\", value])");
                false
            }
        }
    }

    fn db_generic(&mut self, gname: &str, t: &Type, pos: Pos) -> String {
        let g = self.generic(gname);
        let tenv: HashMap<String, Type> = [(g.tparams[0].clone(), t.clone())].into_iter().collect();
        let row = Type::Map(Box::new(Type::Str), Box::new(Type::Str));
        let (ptys, ret) = if gname == "__db_row_of" { (vec![t.clone()], row) } else { (vec![row], t.clone()) };
        self.instance(gname, &g, tenv, &ptys, &ret, vec![None], pos)
    }

    /// Reports a type that JSON cannot hold, once per type. True when `t` converts.
    fn json_check(&mut self, t: &Type, pos: Pos) -> bool {
        let key = t.show();
        if self.json_ok.contains(&key) {
            return true;
        }
        let mut seen = Vec::new();
        match self.json_bad(t, &mut seen) {
            None => {
                self.json_ok.insert(key);
                true
            }
            Some((what, _)) if what.is_empty() => false,
            Some((what, inside)) => {
                let msg = if inside { format!("cannot convert {} to JSON: {}", key, what) } else { format!("cannot convert {} to JSON", key) };
                self.error(pos, "E012", msg, "JSON holds int, float, bool, byte, str, lists, maps with str or int keys, optionals, structs and enums; leave the other values out of the type");
                false
            }
        }
    }

    /// The part of `t` that JSON cannot hold: a description, and whether it names a field or variant.
    fn json_bad(&self, t: &Type, seen: &mut Vec<String>) -> Option<(String, bool)> {
        match t {
            Type::Int | Type::Float | Type::Bool | Type::Byte | Type::Str | Type::Err => None,
            Type::Slice(e) | Type::Opt(e) => self.json_bad(e, seen),
            Type::Map(_, v) => self.json_bad(v, seen),
            Type::Struct(n) => {
                if seen.contains(n) {
                    return None;
                }
                seen.push(n.clone());
                if let Some(fs) = self.structs.get(n) {
                    // Its reader has one `else if` for each field (`parser::CHAIN`).
                    if fs.len() > 900 {
                        return Some((format!("{} has more than 900 fields", n), true));
                    }
                    for (f, ft) in fs {
                        if let Some((what, inside)) = self.json_bad(ft, seen) {
                            return Some(if inside { (what, true) } else { (format!("field '{}' of {} is {}", f, n, ft.show()), true) });
                        }
                    }
                } else if let Some(vs) = self.enums.get(n) {
                    for (v, tys) in vs {
                        for vt in tys {
                            if let Some((what, inside)) = self.json_bad(vt, seen) {
                                return Some(if inside { (what, true) } else { (format!("variant '{}' of {} holds {}", v, n, vt.show()), true) });
                            }
                        }
                    }
                }
                if !self.structs.contains_key(n) && !self.enums.contains_key(n) {
                    // An unknown type, reported where it is written: nothing to add.
                    return Some((String::new(), true));
                }
                None
            }
            _ => Some((t.show(), false)),
        }
    }

    /// The function that writes (`dec` false) or reads (`dec` true) a value of type `t` as JSON:
    /// a function of std/json for the basic types, an instance of one of its generic functions
    /// for lists, maps and optionals, and a function written here for each struct and enum.
    fn json_fn(&mut self, t: &Type, dec: bool, pos: Pos) -> String {
        let basic = |n: &str| format!("__json_{}_{}", if dec { "dec" } else { "put" }, n);
        match t {
            Type::Int => basic("int"),
            Type::Float => basic("float"),
            Type::Bool => basic("bool"),
            Type::Byte => basic("byte"),
            Type::Str => basic("str"),
            Type::Struct(n) if n == "Json" && self.enums.contains_key(n) => (if dec { "__json_value" } else { "__json_put_json" }).to_string(),
            Type::Slice(e) => self.json_generic("list", e, t, dec, pos),
            Type::Map(k, v) => self.json_generic(if **k == Type::Int { "imap" } else { "map" }, v, t, dec, pos),
            Type::Opt(e) => self.json_generic("opt", e, t, dec, pos),
            Type::Struct(n) if self.structs.contains_key(n) || self.enums.contains_key(n) => self.json_gen(n, dec),
            // An unknown type, reported already.
            _ => basic("int"),
        }
    }

    fn json_generic(&mut self, kind: &str, arg: &Type, whole: &Type, dec: bool, pos: Pos) -> String {
        let gname = format!("__json_{}_{}", if dec { "dec" } else { "enc" }, kind);
        let g = self.generic(&gname);
        let tenv: HashMap<String, Type> = [(g.tparams[0].clone(), arg.clone())].into_iter().collect();
        let (ptys, ret) = if dec { (vec![Type::Struct("JsonReader".into())], whole.clone()) } else { (vec![Type::Slice(Box::new(Type::Byte)), whole.clone()], Type::Void) };
        let n = ptys.len();
        self.instance(&gname, &g, tenv, &ptys, &ret, vec![None; n], pos)
    }

    /// Writes the JSON function of struct or enum `n` as source text, parses it as a file of
    /// its own and queues it for checking like an instance.
    fn json_gen(&mut self, n: &str, dec: bool) -> String {
        let name = format!("__json_{}[{}]", if dec { "dec" } else { "enc" }, n);
        if self.sigs.contains_key(&name) {
            return name;
        }
        let ty = Type::Struct(n.to_string());
        let (params, ret) = if dec {
            (vec![("r".to_string(), Type::Struct("JsonReader".into()))], ty.clone())
        } else {
            (vec![("buf".to_string(), Type::Slice(Box::new(Type::Byte))), ("v".to_string(), ty.clone())], Type::Void)
        };
        self.sigs.insert(name.clone(), Sig { params: params.clone(), ret: ret.clone(), fallible: dec, ext: false, tparams: Vec::new() });
        let src = match self.structs.get(n) {
            Some(fs) => json_struct_src(n, fs, dec),
            None => json_enum_src(n, &self.enums[n], dec),
        };
        let file = self.files.len() as u16;
        self.files.push("<json>".to_string());
        self.trusted.push(true);
        self.gen_files += 1;
        let tokens = crate::lexer::lex_internal(src.as_bytes(), file).unwrap_or_else(|_| panic!("internal: generated JSON code does not lex:\n{}", src));
        let unit = match crate::parser::parse(tokens) {
            Ok(u) => u,
            // A field with an unknown type, reported already: its name can be anything.
            Err(_) if !self.diags.is_empty() => return name,
            Err(_) => panic!("internal: generated JSON code does not parse:\n{}", src),
        };
        let mut f = unit.funcs.into_iter().next().unwrap();
        f.name = name.clone();
        f.params = params;
        f.ret = ret;
        let site = self.redirect.as_ref().map(|r| r.0);
        self.pending.push(Pending { func: f, tenv: HashMap::new(), known: HashMap::new(), depth: self.depth + 1, ret_text: ty.show(), site });
        name
    }
}

/// A local holding the value of a field until the struct is built: zero, empty or none.
/// Structs and enums have no such value, so they wait in an optional.
fn json_zero(name: &str, t: &Type) -> String {
    let v = match t {
        Type::Int => "0",
        Type::Float => "0.0",
        Type::Bool => "false",
        Type::Byte => "byte(0)",
        Type::Str => "\"\"",
        Type::Slice(_) => "[]",
        Type::Map(..) => return format!("\t{} := make({})\n", name, t.show()),
        Type::Opt(_) => "none",
        _ => return format!("\tvar {} ?{} = none\n", name, t.show()),
    };
    format!("\tvar {} {} = {}\n", name, t.show(), v)
}

/// Fields read into an optional local: structs and enums.
fn json_held(t: &Type) -> bool {
    matches!(t, Type::Struct(_))
}

/// Source of `__json_enc[S]` or `__json_dec[S]` for struct S. Decoding reads the fields into
/// locals in any order, skips unknown keys, and builds the struct at the end.
fn json_struct_src(n: &str, fs: &[(String, Type)], dec: bool) -> String {
    let mut s = String::new();
    if !dec {
        s.push_str(&format!("fn __gen(buf []byte, v {}) {{\n", n));
        if fs.is_empty() {
            s.push_str("\tpush(buf, \"{}\")\n");
        }
        for (i, (f, _)) in fs.iter().enumerate() {
            let sep = if i == 0 { "{" } else { "," };
            s.push_str(&format!("\tpush(buf, \"{}\\\"{}\\\":\")\n\t__json_enc(buf, v.{})\n", sep, f, f));
        }
        if !fs.is_empty() {
            s.push_str("\tappend(buf, '}')\n");
        }
        s.push_str("}\n");
        return s;
    }
    s.push_str(&format!("fn __gen(r JsonReader) !{} {{\n", n));
    for (i, (_, t)) in fs.iter().enumerate() {
        s.push_str(&json_zero(&format!("f{}", i), t));
        if !json_held(t) && !matches!(t, Type::Opt(_)) {
            s.push_str(&format!("\ts{} := false\n", i));
        }
    }
    s.push_str("\t__json_open(r, '{', \"an object\")?\n\tif !__json_empty(r, '}') {\n\t\twhile true {\n\t\t\t__json_key(r)?\n");
    for (i, (f, t)) in fs.iter().enumerate() {
        let kw = if i == 0 { "\t\t\tif" } else { " else if" };
        s.push_str(&format!("{} __json_key_is(r, \"{}\") {{\n\t\t\t\tf{} = __json_dec[{}](r) catch e {{ fail __json_at(\".{}\", e) }}\n", kw, f, i, t.show(), f));
        if !json_held(t) && !matches!(t, Type::Opt(_)) {
            s.push_str(&format!("\t\t\t\ts{} = true\n", i));
        }
        s.push_str("\t\t\t}");
    }
    if fs.is_empty() {
        s.push_str("\t\t\t__json_skip(r)?\n");
    } else {
        s.push_str(" else {\n\t\t\t\t__json_skip(r)?\n\t\t\t}\n");
    }
    s.push_str("\t\t\tif !__json_next(r, '}')? { break }\n\t\t}\n\t}\n");
    for (i, (f, t)) in fs.iter().enumerate() {
        if json_held(t) {
            s.push_str(&format!("\tif f{} == none {{ fail __json_missing(\".{}\") }}\n", i, f));
        } else if !matches!(t, Type::Opt(_)) {
            s.push_str(&format!("\tif !s{} && !r.loose {{ fail __json_missing(\".{}\") }}\n", i, f));
        }
    }
    let mut open = 0;
    for (i, (_, t)) in fs.iter().enumerate() {
        if json_held(t) {
            s.push_str(&format!("\tif u{} := f{} {{\n", i, i));
            open += 1;
        }
    }
    let vals: Vec<String> = fs.iter().enumerate().map(|(i, (f, t))| if json_held(t) { format!("{}: u{}", f, i) } else { format!("{}: f{}", f, i) }).collect();
    s.push_str(&format!("\treturn {}{{{}}}\n", n, vals.join(", ")));
    for _ in 0..open {
        s.push_str("\t}\n");
    }
    if open > 0 {
        s.push_str("\tfail \"missing\"\n");
    }
    s.push_str("}\n");
    s
}

/// Source of `__json_enc[E]` or `__json_dec[E]` for enum E: a variant without values is
/// "Name", one with a value {"Name": value}, one with several {"Name": [a, b]}.
fn json_enum_src(n: &str, vs: &[(String, Vec<Type>)], dec: bool) -> String {
    let mut s = String::new();
    if !dec {
        s.push_str(&format!("fn __gen(buf []byte, v {}) {{\n\tmatch v {{\n", n));
        for (v, tys) in vs {
            if tys.is_empty() {
                s.push_str(&format!("\t\t{} {{ push(buf, \"\\\"{}\\\"\") }}\n", v, v));
                continue;
            }
            let binds: Vec<String> = (0..tys.len()).map(|k| format!("a{}", k)).collect();
            s.push_str(&format!("\t\t{}({}) {{\n", v, binds.join(", ")));
            let open = if tys.len() == 1 { "" } else { "[" };
            s.push_str(&format!("\t\t\tpush(buf, \"{{\\\"{}\\\":{}\")\n", v, open));
            for k in 0..tys.len() {
                if k > 0 {
                    s.push_str("\t\t\tappend(buf, ',')\n");
                }
                s.push_str(&format!("\t\t\t__json_enc(buf, a{})\n", k));
            }
            let close = if tys.len() == 1 { "}" } else { "]}" };
            s.push_str(&format!("\t\t\tpush(buf, \"{}\")\n\t\t}}\n", close));
        }
        s.push_str("\t}\n}\n");
        return s;
    }
    let names: Vec<&str> = vs.iter().map(|v| v.0.as_str()).collect();
    let names = names.join(", ");
    s.push_str(&format!("fn __gen(r JsonReader) !{} {{\n\tif __json_peek(r) == '\"' {{\n\t\t__json_tag(r)?\n", n));
    for (v, tys) in vs {
        if tys.is_empty() {
            s.push_str(&format!("\t\tif __json_key_is(r, \"{}\") {{ return {} }}\n", v, v));
        }
    }
    s.push_str(&format!("\t\tfail __json_bad_tag(r, \"{}\")\n\t}}\n", names));
    s.push_str("\t__json_open(r, '{', \"a string or an object\")?\n\t__json_key(r)?\n");
    for (v, tys) in vs {
        s.push_str(&format!("\tif __json_key_is(r, \"{}\") {{\n", v));
        if tys.is_empty() {
            s.push_str(&format!("\t\t__json_skip(r)?\n\t\t__json_close(r, '}}')?\n\t\treturn {}\n\t}}\n", v));
            continue;
        }
        if tys.len() == 1 {
            s.push_str(&format!("\t\ta0 := __json_dec[{}](r) catch e {{ fail __json_at(\".{}\", e) }}\n", tys[0].show(), v));
        } else {
            s.push_str(&format!("\t\t__json_open(r, '[', \"a list\") catch e {{ fail __json_at(\".{}\", e) }}\n", v));
            for (k, t) in tys.iter().enumerate() {
                if k > 0 {
                    s.push_str(&format!("\t\t__json_comma(r) catch e {{ fail __json_at(\".{}\", e) }}\n", v));
                }
                s.push_str(&format!("\t\ta{} := __json_dec[{}](r) catch e {{ fail __json_at(\".{}[{}]\", e) }}\n", k, t.show(), v, k));
            }
            s.push_str(&format!("\t\t__json_close(r, ']') catch e {{ fail __json_at(\".{}\", e) }}\n", v));
        }
        let binds: Vec<String> = (0..tys.len()).map(|k| format!("a{}", k)).collect();
        s.push_str(&format!("\t\t__json_close(r, '}}')?\n\t\treturn {}({})\n\t}}\n", v, binds.join(", ")));
    }
    s.push_str(&format!("\tfail __json_bad_tag(r, \"{}\")\n}}\n", names));
    s
}
