//! Syntax tree. The checker fills in types, slots and field indexes in place.

use crate::diag::Pos;
use std::collections::HashMap;

#[derive(Clone, Debug, PartialEq)]
pub enum Type {
    Int,
    Float,
    Byte,
    Bool,
    Str,
    Void,
    /// Raw address, only valid in `extern` parameters.
    Ptr,
    /// 32-bit signed result, only valid as an `extern` return type.
    I32,
    /// Type of the `none` literal before it meets an optional.
    NoneT,
    /// Type of the empty list literal `[]` before it meets a list type.
    EmptyList,
    /// Poison type that silences follow-up errors.
    Err,
    Slice(Box<Type>),
    Opt(Box<Type>),
    Map(Box<Type>, Box<Type>),
    /// A function value: parameter types, result type, whether it can fail.
    Fn(Vec<Type>, Box<Type>, bool),
    /// A struct or an enum, by name. An instance of a generic one is named with its
    /// type arguments: `Pair[int, str]`.
    Struct(String),
    /// `Name[A, B]` as written, before the checker turns it into the name of its instance.
    Gen(String, Vec<Type>),
    /// A type parameter that a call has not determined yet, inside an expected type.
    Var(String),
    /// A channel between threads, carrying copies of values of the element type.
    Chan(Box<Type>),
}

/// A struct or enum name: an uppercase letter first, after the `_` of a private name.
pub fn type_like(name: &str) -> bool {
    name.trim_start_matches('_').as_bytes().first().map_or(false, |c| c.is_ascii_uppercase())
}

impl Type {
    pub fn show(&self) -> String {
        match self {
            Type::Int => "int".into(),
            Type::Float => "float".into(),
            Type::Byte => "byte".into(),
            Type::Bool => "bool".into(),
            Type::Str => "str".into(),
            Type::Void => "nothing".into(),
            Type::Ptr => "ptr".into(),
            Type::I32 => "i32".into(),
            Type::NoneT => "none".into(),
            Type::EmptyList => "[]".into(),
            Type::Err => "?".into(),
            Type::Slice(t) => format!("[]{}", t.show()),
            Type::Opt(t) => format!("?{}", t.show()),
            Type::Map(k, v) => format!("map[{}]{}", k.show(), v.show()),
            Type::Fn(ps, r, fallible) => {
                let ps: Vec<String> = ps.iter().map(|p| p.show()).collect();
                let mut s = format!("fn({})", ps.join(", "));
                if *fallible {
                    s.push_str(" !");
                }
                if **r != Type::Void {
                    s.push_str(if *fallible { "" } else { " " });
                    s.push_str(&r.show());
                }
                s
            }
            Type::Struct(n) => n.clone(),
            Type::Gen(n, args) => {
                let a: Vec<String> = args.iter().map(|t| t.show()).collect();
                format!("{}[{}]", n, a.join(", "))
            }
            Type::Var(n) => n.clone(),
            Type::Chan(t) => format!("chan {}", t.show()),
        }
    }

    /// Values stored as a pointer to heap data.
    pub fn is_ref(&self) -> bool {
        matches!(self, Type::Str | Type::Slice(_) | Type::Struct(_) | Type::Map(..) | Type::Fn(..) | Type::Chan(_))
    }

    /// True when the type mentions a parameter that is not determined yet.
    pub fn has_var(&self) -> bool {
        match self {
            Type::Var(_) => true,
            Type::Slice(t) | Type::Opt(t) | Type::Chan(t) => t.has_var(),
            Type::Map(k, v) => k.has_var() || v.has_var(),
            Type::Fn(ps, r, _) => r.has_var() || ps.iter().any(|p| p.has_var()),
            Type::Gen(_, a) => a.iter().any(|t| t.has_var()),
            _ => false,
        }
    }

    /// True when the type contains the poison type of an earlier error.
    pub fn has_err(&self) -> bool {
        match self {
            Type::Err => true,
            Type::Slice(t) | Type::Opt(t) | Type::Chan(t) => t.has_err(),
            Type::Map(k, v) => k.has_err() || v.has_err(),
            Type::Fn(ps, r, _) => r.has_err() || ps.iter().any(|p| p.has_err()),
            Type::Gen(_, a) => a.iter().any(|t| t.has_err()),
            _ => false,
        }
    }

    pub fn is_intlike(&self) -> bool {
        matches!(self, Type::Int | Type::Byte | Type::Err)
    }

    /// Element size in bytes when stored in a slice.
    pub fn elem_size(&self) -> i64 {
        if *self == Type::Byte { 1 } else { 8 }
    }
}

#[derive(Clone, Debug)]
pub struct Expr {
    pub kind: EK,
    pub pos: Pos,
    pub ty: Type,
}

impl Expr {
    pub fn new(kind: EK, pos: Pos) -> Expr {
        Expr { kind, pos, ty: Type::Err }
    }
    pub fn typed(kind: EK, pos: Pos, ty: Type) -> Expr {
        Expr { kind, pos, ty }
    }
}

#[derive(Clone, Debug)]
pub enum EK {
    Int(i64),
    Float(f64),
    Str(Vec<u8>),
    /// Layouts of structs and enums for the copies between threads, a static string. Each
    /// line starts with `Name=S` or `Name=E`; the code generator puts the type id after it.
    Layouts(Vec<u8>),
    Bool(bool),
    None,
    /// String with `${expr}` parts, lowered to concatenation by the checker.
    Interp(Vec<Expr>),
    Ident(String),
    Local(usize),
    Global(usize),
    Call(String, Vec<Expr>),
    /// A named function used as a value: a static object that holds its address.
    FuncRef(String),
    /// A function literal, before checking.
    Lambda(Box<Lambda>),
    /// A function literal that captures values: the lifted function, the struct of its
    /// environment, and the captured values, read where the literal stands.
    Closure(String, String, Vec<Expr>),
    /// `Name[A, B]{...}`: a literal of a generic struct with its type arguments.
    GenLit(Type, Vec<(String, usize, Expr)>),
    /// `name[A, B](args)`: a call with explicit type arguments, lowered by the checker to `Call`.
    GenCall(String, Vec<Type>, Vec<Expr>),
    /// A call through a function value.
    CallValue(Box<Expr>, Vec<Expr>),
    /// `recv.name(args)`, lowered by the checker to `name(recv, args)`.
    MethodCall(Box<Expr>, String, Vec<Expr>),
    Make(Type, Box<Expr>),
    Field(Box<Expr>, String, usize),
    Index(Box<Expr>, Box<Expr>),
    Range(Box<Expr>, Box<Expr>, Option<Box<Expr>>),
    StructLit(String, Vec<(String, usize, Expr)>),
    ArrayLit(Vec<Expr>),
    Unary(&'static str, Box<Expr>),
    Binary(&'static str, Box<Expr>, Box<Expr>),
    /// `call()?`
    Try(Box<Expr>),
    /// `call() catch name { body }` with the slot of `name`.
    Catch(Box<Expr>, String, usize, Vec<Stmt>),
    /// `value or default`; the flag is true when `value` is a fallible call.
    Or(Box<Expr>, Box<Expr>, bool),
    /// Enum value: variant tag and payload.
    EnumLit(usize, Vec<Expr>),
    /// `m[k] or default`: a call yielding the value address (or 0), and the default.
    MapOr(Box<Expr>, Box<Expr>),
    Len(Box<Expr>),
    Cast(Box<Expr>),
    /// Address of the first element of a str or slice, for `extern` calls.
    DataPtr(Box<Expr>),
}

/// A function literal: `x => x * 2`, `(a, b) => { ... }`, `fn(x int) int { ... }`.
#[derive(Clone, Debug)]
pub struct Lambda {
    /// Parameters, with their type when it is written.
    pub params: Vec<(String, Option<Type>)>,
    /// Declared result type of the `fn(...) T { }` form; `None` to take it from the
    /// expected type or from the body.
    pub ret: Option<Type>,
    pub fallible: bool,
    /// Written as `fn(...) { }`, with every type given.
    pub full: bool,
    /// The arrow form with an expression instead of a block: the body is one `Expr` statement.
    pub expr_body: bool,
    pub body: Vec<Stmt>,
}

#[derive(Clone, Debug)]
pub struct Stmt {
    pub kind: SK,
    pub pos: Pos,
}

#[derive(Clone, Debug)]
pub enum SK {
    Let(String, Option<Type>, Expr, usize),
    Assign(Expr, Expr),
    If(Expr, Vec<Stmt>, Vec<Stmt>),
    IfLet(String, usize, Expr, Vec<Stmt>, Vec<Stmt>),
    While(Expr, Vec<Stmt>),
    /// name, slot, lo, hi, slot of the cached upper bound, body
    ForRange(String, usize, Expr, Expr, usize, Vec<Stmt>),
    /// optional index name, element name, collection, slots [index, element, collection], body
    ForEach(Option<String>, String, Expr, [usize; 3], Vec<Stmt>),
    Return(Option<Expr>),
    Fail(Expr),
    Break,
    Continue,
    Assert(Expr),
    Expr(Expr),
    /// subject, arms, else body, slot holding the subject
    Match(Expr, Vec<Arm>, Option<Vec<Stmt>>, usize),
}

#[derive(Clone, Debug)]
pub struct Arm {
    pub variant: String,
    pub tag: usize,
    /// Names bound to the payload, with their slots. `_` ignores a value.
    pub binds: Vec<(String, usize)>,
    pub body: Vec<Stmt>,
    pub pos: Pos,
}

#[derive(Clone, Debug)]
pub struct Func {
    pub name: String,
    /// Type parameters of a generic function: `fn map[T, U](...)`.
    pub tparams: Vec<String>,
    pub params: Vec<(String, Type)>,
    pub ret: Type,
    pub fallible: bool,
    pub body: Vec<Stmt>,
    /// The text of the body, from its `{`, while nobody needed it: a function of the library
    /// is parsed when the program reaches it.
    pub unread: Option<(&'static str, Pos)>,
    pub pos: Pos,
    pub is_test: bool,
    pub test_name: String,
    /// DLL name for `extern` functions.
    pub ext: Option<String>,
    /// Exported symbol name inside the DLL, when it differs from `name`.
    pub sym: String,
    pub nslots: usize,
    /// Type of every slot, for reference counting.
    pub slot_types: Vec<Type>,
    /// Parameter slots that the body assigns to.
    pub assigned: Vec<usize>,
}

#[derive(Clone, Debug)]
pub struct StructDef {
    pub name: String,
    pub tparams: Vec<String>,
    pub fields: Vec<(String, Type)>,
    pub pos: Pos,
}

#[derive(Clone, Debug)]
pub struct EnumDef {
    pub name: String,
    pub tparams: Vec<String>,
    pub variants: Vec<(String, Vec<Type>)>,
    pub pos: Pos,
}

#[derive(Default)]
pub struct Unit {
    pub enums: Vec<EnumDef>,
    pub funcs: Vec<Func>,
    pub structs: Vec<StructDef>,
    pub consts: Vec<(String, Expr)>,
    pub globals: Vec<(String, Type)>,
    pub imports: Vec<Import>,
}

/// `import "path"` or `import "path" as alias`.
#[derive(Clone, Debug)]
pub struct Import {
    pub path: String,
    pub pos: Pos,
    pub alias: Option<String>,
}

/// The names one user file sees. Standard files have none: they share one namespace.
#[derive(Clone, Debug, Default)]
pub struct FileScope {
    /// Name as written, to the internal names it may mean; more than one makes it ambiguous here.
    pub names: std::sync::Arc<HashMap<String, Vec<String>>>,
    /// `import "x" as a`: alias to the file index of x.
    pub aliases: HashMap<String, u16>,
    /// The imports of the file: file index, path as written, alias.
    pub links: Vec<(u16, String, Option<String>)>,
}

#[derive(Default)]
pub struct Program {
    pub enums: Vec<EnumDef>,
    pub funcs: Vec<Func>,
    pub structs: Vec<StructDef>,
    pub consts: Vec<(String, Expr)>,
    pub globals: Vec<(String, Type)>,
    pub files: Vec<String>,
    /// Per file: true for the embedded standard library, which may use `__` intrinsics.
    pub trusted: Vec<bool>,
    /// Per file: the names a user file sees; `None` for standard files.
    pub scopes: Vec<Option<FileScope>>,
    /// Per file: its public names and those of the files it imports without `as`.
    pub exports: Vec<std::sync::Arc<HashMap<String, Vec<String>>>>,
    /// Every definition of a user file, by the name as written: file index and internal name.
    pub homes: HashMap<String, Vec<(u16, String)>>,
}
