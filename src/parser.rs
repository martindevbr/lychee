//! Tokens to syntax tree. Mistakes carried over from other languages get a targeted fix hint.

use crate::ast::*;
use crate::diag::{Diag, Pos};
use crate::lexer::{Part, Tok, Token};

type R<T> = Result<T, Diag>;

pub struct Parser {
    t: Vec<Token>,
    i: usize,
    /// True while parsing an `if`/`while`/`for` header, where `Name {` starts the block.
    no_struct: bool,
    /// Language server only: a broken statement is noted here and skipped, so the rest of
    /// its function still parses.
    skipped: Option<Vec<Diag>>,
}

/// Parses a file. After a syntax error, parsing resumes at the next top-level item,
/// so one run reports one error per broken item instead of only the first.
pub fn parse(tokens: Vec<Token>) -> Result<Unit, Vec<Diag>> {
    let (u, diags) = parse_items(tokens, false);
    if diags.is_empty() {
        Ok(u)
    } else {
        Err(diags)
    }
}

/// For the language server: keeps every item and statement that parsed, beside the errors.
pub fn parse_partial(tokens: Vec<Token>) -> (Unit, Vec<Diag>) {
    parse_items(tokens, true)
}

/// The body of a function whose text was left unread by `lexer::lex_outline`.
pub fn parse_body(src: &str, pos: Pos) -> Result<Vec<Stmt>, Diag> {
    let tokens = crate::lexer::lex(src.as_bytes(), pos.file, pos.line, pos.col)?;
    Parser { t: tokens, i: 0, no_struct: false, skipped: None }.block()
}

/// Most brackets open at once, and most operators in one expression or `else` in one chain.
/// The parser and the checker call themselves for each: more would end their stack.
const DEPTH: usize = 200;
const CHAIN: usize = 1000;

/// The first place where the program is nested too deeply, or an expression too long.
fn too_deep(toks: &[Token], outside: usize) -> Option<Diag> {
    let deep = |pos| Diag::new(pos, "E001", format!("nested more than {} levels deep", DEPTH), "move the inner part into a function or a variable");
    let long = |pos, what| Diag::new(pos, "E001", format!("more than {} {}", CHAIN, what), "split it with variables, a list or a function");
    let mut elses = vec![0usize; DEPTH + 2];
    let mut depth = outside;
    let mut run = 0;
    for (k, t) in toks.iter().enumerate() {
        match &t.tok {
            Tok::Sym(s) => {
                match *s {
                    "(" | "[" | "{" => {
                        depth += 1;
                        if depth > DEPTH {
                            return Some(deep(t.pos));
                        }
                        elses[depth] = 0;
                    }
                    ")" | "]" | "}" => depth = depth.saturating_sub(1).max(outside),
                    _ => {}
                }
                match *s {
                    "," | ";" | "{" | "}" | "=" | ":=" => run = 0,
                    ")" | "]" | ":" => {}
                    _ => run += 1,
                }
            }
            Tok::Kw("or") | Tok::Kw("catch") => run += 1,
            Tok::Kw("else") => {
                elses[depth] += 1;
                if elses[depth] > CHAIN {
                    return Some(long(t.pos, "`else` in one chain"));
                }
            }
            Tok::Newline => {
                run = 0;
                if !matches!(toks.get(k + 1).map(|n| &n.tok), Some(Tok::Newline | Tok::Kw("else"))) {
                    elses[depth] = 0;
                }
            }
            Tok::Str(parts) => {
                if parts.len() > 2 * CHAIN {
                    return Some(long(t.pos, "values in one text"));
                }
                for p in parts {
                    if let Part::Code(inner) = p {
                        if depth >= DEPTH {
                            return Some(deep(t.pos));
                        }
                        if let Some(d) = too_deep(inner, depth + 1) {
                            return Some(d);
                        }
                    }
                }
            }
            _ => {}
        }
        if run > CHAIN {
            return Some(long(t.pos, "operators in one expression"));
        }
    }
    None
}

fn parse_items(tokens: Vec<Token>, recover: bool) -> (Unit, Vec<Diag>) {
    if let Some(d) = too_deep(&tokens, 0) {
        return (Unit::default(), vec![d]);
    }
    let mut p = Parser { t: tokens, i: 0, no_struct: false, skipped: if recover { Some(Vec::new()) } else { None } };
    let mut u = Unit::default();
    let mut diags = Vec::new();
    loop {
        p.skip_nl();
        if p.peek() == &Tok::Eof {
            break;
        }
        if let Err(d) = p.item(&mut u) {
            diags.push(d);
            if diags.len() >= 10 {
                break;
            }
            p.no_struct = false;
            loop {
                p.next();
                let at_item = matches!(p.peek(), Tok::Kw(k) if matches!(*k, "fn" | "struct" | "enum" | "const" | "import" | "extern" | "test"));
                if p.peek() == &Tok::Eof || (at_item && p.pos().col == 1) {
                    break;
                }
            }
        }
    }
    if let Some(skipped) = p.skipped.take() {
        diags.extend(skipped);
        diags.sort_by_key(|d| (d.pos.line, d.pos.col));
    }
    (u, diags)
}

impl Parser {
    fn peek(&self) -> &Tok {
        &self.t[self.i].tok
    }
    fn peek_at(&self, k: usize) -> &Tok {
        &self.t[(self.i + k).min(self.t.len() - 1)].tok
    }
    fn pos(&self) -> Pos {
        self.t[self.i].pos
    }
    fn next(&mut self) -> Token {
        let t = self.t[self.i].clone();
        if self.i < self.t.len() - 1 {
            self.i += 1;
        }
        t
    }
    fn is_sym(&self, s: &str) -> bool {
        matches!(self.peek(), Tok::Sym(x) if *x == s)
    }
    fn is_kw(&self, s: &str) -> bool {
        matches!(self.peek(), Tok::Kw(x) if *x == s)
    }
    fn is_ident(&self, s: &str) -> bool {
        matches!(self.peek(), Tok::Ident(x) if x == s)
    }
    fn eat_sym(&mut self, s: &str) -> bool {
        let ok = self.is_sym(s);
        if ok {
            self.next();
        }
        ok
    }
    fn eat_kw(&mut self, s: &str) -> bool {
        let ok = self.is_kw(s);
        if ok {
            self.next();
        }
        ok
    }
    fn skip_nl(&mut self) {
        while self.peek() == &Tok::Newline || self.is_sym(";") {
            self.next();
        }
    }
    fn describe(&self) -> String {
        match self.peek() {
            Tok::Int(v) => format!("number {}", v),
            Tok::Float(_) => "a float".to_string(),
            Tok::Str(_) => "string".into(),
            Tok::Ident(s) => format!("'{}'", s),
            Tok::Kw(s) => format!("keyword '{}'", s),
            Tok::Sym(s) => format!("'{}'", s),
            Tok::Newline => "end of line".into(),
            Tok::Eof => "end of file".into(),
        }
    }
    fn err<T>(&self, msg: impl Into<String>, fix: impl Into<String>) -> R<T> {
        Err(Diag::new(self.pos(), "E001", msg, fix))
    }
    fn expect_sym(&mut self, s: &str) -> R<()> {
        if self.eat_sym(s) {
            return Ok(());
        }
        self.err(format!("expected '{}', found {}", s, self.describe()), "")
    }
    fn ident(&mut self) -> R<String> {
        if let Tok::Ident(s) = self.peek() {
            let s = s.clone();
            self.next();
            return Ok(s);
        }
        self.err(format!("expected a name, found {}", self.describe()), "")
    }

    /// After `map`, at `[`: true when a map type and `{` follow.
    fn typed_map_ahead(&mut self) -> bool {
        let save = self.i;
        let ok = self.eat_sym("[") && self.ty().is_ok() && self.eat_sym("]") && self.ty().is_ok() && self.is_sym("{");
        self.i = save;
        ok
    }

    /// The pairs of a map literal, after its `{`.
    fn map_pairs(&mut self) -> R<(Vec<Expr>, Vec<Expr>)> {
        let (mut ks, mut vs) = (Vec::new(), Vec::new());
        loop {
            while self.peek() == &Tok::Newline || self.is_sym(",") {
                self.next();
            }
            if self.is_sym("}") {
                if ks.is_empty() {
                    return self.err("an empty map needs its types", "write `make(map[str]int)`");
                }
                self.next();
                return Ok((ks, vs));
            }
            ks.push(self.expr()?);
            if !self.eat_sym(":") {
                return self.err("a map literal is written `{key: value}`", "text keys have quotes: `{\"a\": 1}`; a struct needs its name: `Name{field: value}`");
            }
            vs.push(self.expr()?);
        }
    }

    fn item(&mut self, u: &mut Unit) -> R<()> {
        let pos = self.pos();
        if self.eat_kw("fn") {
            let f = self.func(pos, None)?;
            u.funcs.push(f);
        } else if self.eat_kw("extern") {
            let dll = self.plain_string("a DLL name, like extern \"kernel32.dll\" fn Sleep(ms int)")?;
            // Optional second string: the exported symbol, when the local name differs.
            let sym = if matches!(self.peek(), Tok::Str(_)) { Some(self.plain_string("a symbol name")?) } else { None };
            if !self.eat_kw("fn") {
                return self.err("expected 'fn' after the DLL name", "extern \"kernel32.dll\" fn Sleep(ms int)");
            }
            let mut f = self.func(pos, Some(dll))?;
            if let Some(s) = sym {
                f.sym = s;
            }
            u.funcs.push(f);
        } else if self.eat_kw("struct") {
            let name = self.ident()?;
            let tparams = self.tparams()?;
            self.expect_sym("{")?;
            let mut fields = Vec::new();
            loop {
                while self.peek() == &Tok::Newline || self.is_sym(",") || self.is_sym(";") {
                    self.next();
                }
                if self.eat_sym("}") {
                    break;
                }
                let f = self.ident()?;
                self.eat_sym(":");
                fields.push((f, self.ty()?));
            }
            u.structs.push(StructDef { name, tparams, fields, pos });
        } else if self.eat_kw("enum") {
            let name = self.ident()?;
            let tparams = self.tparams()?;
            self.expect_sym("{")?;
            let mut variants = Vec::new();
            loop {
                while self.peek() == &Tok::Newline || self.is_sym(",") || self.is_sym(";") {
                    self.next();
                }
                if self.eat_sym("}") {
                    break;
                }
                let v = self.ident()?;
                let mut payload = Vec::new();
                if self.eat_sym("(") {
                    while !self.is_sym(")") {
                        if matches!(self.peek(), Tok::Ident(_)) && matches!(self.peek_at(1), Tok::Sym(":")) {
                            return self.err("variant values have no names", format!("write `{}(int, str)` with types only", v));
                        }
                        payload.push(self.ty()?);
                        if !self.eat_sym(",") {
                            break;
                        }
                    }
                    self.expect_sym(")")?;
                } else if self.is_sym("{") {
                    return self.err("variant values go in parentheses", format!("write `{}(int, str)`", v));
                }
                variants.push((v, payload));
            }
            u.enums.push(EnumDef { name, tparams, variants, pos });
        } else if self.eat_kw("import") {
            let path = self.plain_string("a path, like import \"std/http\"")?;
            let alias = if self.is_ident("as") {
                self.next();
                Some(self.ident()?)
            } else {
                None
            };
            u.imports.push(Import { path, pos, alias });
        } else if self.eat_kw("const") {
            let name = self.ident()?;
            self.expect_sym("=")?;
            let e = self.expr()?;
            u.consts.push((name, e));
        } else if self.eat_kw("global") {
            let name = self.ident()?;
            let t = self.ty()?;
            u.globals.push((name, t));
        } else if self.eat_kw("test") {
            let name = self.plain_string("a test name, like test \"adds\" { assert 1 + 1 == 2 }")?;
            let body = self.block()?;
            u.funcs.push(Func {
                name: String::new(),
                tparams: Vec::new(),
                params: vec![],
                ret: Type::Void,
                fallible: true,
                body,
                pos,
                is_test: true,
                test_name: name,
                ext: None,
                sym: String::new(),
                unread: None,
                nslots: 0,
                slot_types: Vec::new(),
                assigned: Vec::new(),
            });
        } else {
            let fix = match self.peek() {
                Tok::Ident(s) if s == "func" || s == "def" || s == "function" || s == "proc" => "functions start with `fn`: fn name(a int) int { ... }",
                Tok::Ident(s) if s == "pub" || s == "export" || s == "public" || s == "static" => "there are no visibility modifiers; remove this word",
                Tok::Ident(s) if s == "use" || s == "include" || s == "from" || s == "package" || s == "mod" => "use `import \"path\"`",
                Tok::Ident(s) if s == "let" || s == "var" => "no global variables; use `const name = value` or pass values as parameters",
                Tok::Ident(s) if s == "class" || s == "type" || s == "interface" || s == "impl" || s == "trait" || s == "union" => "data is `struct Name { field type }` or `enum Name { A, B(int) }`; behavior is plain functions",
                _ => "top level allows: fn, struct, enum, const, import, extern, test",
            };
            return self.err(format!("unexpected {} at top level", self.describe()), fix);
        }
        Ok(())
    }

    fn plain_string(&mut self, what: &str) -> R<String> {
        if let Tok::Str(parts) = self.peek() {
            if let [Part::Lit(b)] = parts.as_slice() {
                let s = String::from_utf8_lossy(b).to_string();
                self.next();
                return Ok(s);
            }
        }
        self.err(format!("expected {}", what), "")
    }

    /// Type parameters after a function, struct or enum name: `[T, U]`. `<T, U>` is accepted
    /// too, and a constraint after a name (`T any`, `T: Ord`) is skipped.
    fn tparams(&mut self) -> R<Vec<String>> {
        let close = if self.eat_sym("[") {
            "]"
        } else if self.eat_sym("<") {
            ">"
        } else {
            return Ok(Vec::new());
        };
        let mut out = Vec::new();
        loop {
            out.push(self.ident()?);
            while !self.is_sym(",") && !self.is_sym(close) && !matches!(self.peek(), Tok::Eof | Tok::Newline | Tok::Sym("{") | Tok::Sym("(")) {
                self.next();
            }
            if !self.eat_sym(",") {
                break;
            }
        }
        self.expect_sym(close)?;
        Ok(out)
    }

    /// Parses a function after `fn`: `name(a int, b str) !int { ... }`.
    fn func(&mut self, pos: Pos, ext: Option<String>) -> R<Func> {
        let name = self.ident()?;
        let tparams = self.tparams()?;
        self.expect_sym("(")?;
        let mut params = Vec::new();
        while !self.is_sym(")") {
            // `a int` is the Lychee form; `a: int` is accepted too.
            let p = self.ident()?;
            self.eat_sym(":");
            params.push((p, self.ty()?));
            if !self.eat_sym(",") {
                break;
            }
        }
        self.expect_sym(")")?;
        self.eat_sym("->");
        let fallible = self.eat_sym("!");
        let ret = if self.is_sym("{") || self.peek() == &Tok::Newline || self.peek() == &Tok::Eof {
            Type::Void
        } else {
            self.ty()?
        };
        let body = if ext.is_some() { Vec::new() } else { self.block()? };
        let sym = name.clone();
        Ok(Func { name, tparams, params, ret, fallible, body, pos, is_test: false, test_name: String::new(), ext, sym, unread: None, nslots: 0, slot_types: Vec::new(), assigned: Vec::new() })
    }

    fn ty(&mut self) -> R<Type> {
        if self.eat_kw("fn") {
            // A function type: fn(int, str) bool, fn(str) !int, fn(int).
            self.expect_sym("(")?;
            let mut params = Vec::new();
            while !self.is_sym(")") {
                if matches!(self.peek(), Tok::Ident(_)) && matches!(self.peek_at(1), Tok::Ident(_) | Tok::Sym(":")) {
                    return self.err("a function type lists types only", "write `fn(int, str) bool`, without parameter names");
                }
                params.push(self.ty()?);
                if !self.eat_sym(",") {
                    break;
                }
            }
            self.expect_sym(")")?;
            self.eat_sym("->");
            let fallible = self.eat_sym("!");
            let ret = if matches!(self.peek(), Tok::Ident(_) | Tok::Sym("[") | Tok::Sym("?") | Tok::Kw("fn")) { self.ty()? } else { Type::Void };
            return Ok(Type::Fn(params, Box::new(ret), fallible));
        }
        if self.eat_sym("[") {
            self.expect_sym("]")?;
            return Ok(Type::Slice(Box::new(self.ty()?)));
        }
        if self.eat_sym("?") {
            return Ok(Type::Opt(Box::new(self.ty()?)));
        }
        if self.is_sym("&") || self.is_sym("*") {
            return self.err("no pointer or borrow types", "struct, slice and str values are already references; write the plain type");
        }
        if self.is_sym("!") {
            return self.err("'!' is only allowed on a function return type", "write `fn f() !int`");
        }
        if !matches!(self.peek(), Tok::Ident(_)) {
            let fix = if self.is_sym("(") { "a function returns one value: return a struct or a list" } else { "types: int byte bool str []T ?T StructName" };
            return self.err(format!("expected a type, found {}", self.describe()), fix);
        }
        let mut n = self.ident()?;
        // `csv.Row`: a type of a file imported with `import "..." as csv`.
        if self.is_sym(".") && matches!(self.peek_at(1), Tok::Ident(_)) {
            self.next();
            n = format!("{}.{}", n, self.ident()?);
        }
        if n == "chan" && matches!(self.peek(), Tok::Ident(_) | Tok::Sym("[") | Tok::Sym("?") | Tok::Kw("fn")) {
            return Ok(Type::Chan(Box::new(self.ty()?)));
        }
        if n == "map" && self.eat_sym("[") {
            let k = self.ty()?;
            self.expect_sym("]")?;
            return Ok(Type::Map(Box::new(k), Box::new(self.ty()?)));
        }
        // A generic type with its arguments: `Pair[int, str]`; `Pair<int, str>` is accepted too.
        if self.is_sym("[") || self.is_sym("<") {
            let close = if self.is_sym("[") { "]" } else { ">" };
            self.next();
            let mut args = Vec::new();
            loop {
                args.push(self.ty()?);
                if !self.eat_sym(",") {
                    break;
                }
            }
            // `Box<Pair<int>>` ends with one `>>` token.
            if close == ">" && self.is_sym(">>") {
                self.t[self.i].tok = Tok::Sym(">");
            } else {
                self.expect_sym(close)?;
            }
            return Ok(Type::Gen(n, args));
        }
        Ok(match n.as_str() {
            "int" => Type::Int,
            "float" | "f64" | "f32" | "double" => Type::Float,
            "i64" | "u64" | "usize" | "isize" | "u32" | "i16" | "u16" | "long" | "integer" => Type::Int,
            "u8" | "char" => Type::Byte,
            "string" | "String" => Type::Str,
            "boolean" => Type::Bool,
            "byte" => Type::Byte,
            "bool" => Type::Bool,
            "str" => Type::Str,
            "ptr" => Type::Ptr,
            "i32" => Type::I32,
            _ => Type::Struct(n),
        })
    }

    fn block(&mut self) -> R<Vec<Stmt>> {
        if !self.is_sym("{") {
            return self.err(format!("expected '{{', found {}", self.describe()), "blocks always use braces");
        }
        self.next();
        let saved = std::mem::replace(&mut self.no_struct, false);
        let mut out = Vec::new();
        loop {
            self.skip_nl();
            if self.eat_sym("}") {
                break;
            }
            if self.peek() == &Tok::Eof {
                return self.err("missing '}'", "");
            }
            if self.skipped.is_some() && self.at_item() {
                // With recovery on, an item at the start of a line ends every block still open.
                let pos = self.pos();
                let skipped = self.skipped.as_mut().unwrap();
                if !skipped.iter().any(|d| d.pos == pos) {
                    skipped.push(Diag::new(pos, "E001", "missing '}'", "close the block that is still open above this line"));
                }
                self.no_struct = saved;
                return Ok(out);
            }
            let d = match self.stmt() {
                Ok(s) => {
                    out.push(s);
                    if self.peek() == &Tok::Newline || self.is_sym(";") || self.is_sym("}") {
                        continue;
                    }
                    let fix = if self.is_sym(",") { "one assignment per line; exchange two values through a third, or two elements with `swap(xs, i, j)`" } else { "put each statement on its own line" };
                    Diag::new(self.pos(), "E001", format!("unexpected {} after statement", self.describe()), fix)
                }
                Err(d) => d,
            };
            self.skip_stmt(d)?;
        }
        self.no_struct = saved;
        Ok(out)
    }

    /// A top-level keyword at the start of a line.
    fn at_item(&self) -> bool {
        matches!(self.peek(), Tok::Kw(k) if matches!(*k, "fn" | "struct" | "enum" | "const" | "import" | "extern" | "test")) && self.pos().col == 1
    }

    /// After a broken statement: without recovery this is the error; with it, the error is
    /// noted and parsing goes on at the next statement of the same block.
    fn skip_stmt(&mut self, d: Diag) -> R<()> {
        if self.skipped.is_none() || self.peek() == &Tok::Eof {
            return Err(d);
        }
        self.skipped.as_mut().unwrap().push(d);
        self.no_struct = false;
        let mut depth = 0;
        loop {
            if self.at_item() {
                return Ok(());
            }
            match self.peek() {
                Tok::Eof => return Ok(()),
                Tok::Sym("{") => depth += 1,
                Tok::Sym("}") if depth == 0 => return Ok(()),
                Tok::Sym("}") => depth -= 1,
                Tok::Newline if depth == 0 => {
                    self.next();
                    return Ok(());
                }
                _ => {}
            }
            self.next();
        }
    }

    fn cond(&mut self) -> R<Expr> {
        let saved = std::mem::replace(&mut self.no_struct, true);
        let e = self.expr();
        self.no_struct = saved;
        e
    }

    fn stmt(&mut self) -> R<Stmt> {
        let pos = self.pos();
        let kind = if self.eat_kw("if") {
            self.if_stmt()?
        } else if self.eat_kw("while") {
            // `while x := maybe { }` is `while true { if x := maybe { } else { break } }`.
            if matches!(self.peek(), Tok::Ident(_)) && matches!(self.peek_at(1), Tok::Sym(":=")) {
                let n = self.ident()?;
                self.next();
                let c = self.cond()?;
                let body = self.block()?;
                let stop = vec![Stmt { kind: SK::Break, pos }];
                let get = Stmt { kind: SK::IfLet(n, 0, c, body, stop), pos };
                return Ok(Stmt { kind: SK::While(Expr::new(EK::Bool(true), pos), vec![get]), pos });
            }
            let c = self.cond()?;
            SK::While(c, self.block()?)
        } else if self.eat_kw("for") {
            self.for_stmt()?
        } else if self.eat_kw("match") {
            self.match_stmt()?
        } else if self.eat_kw("return") {
            if self.peek() == &Tok::Newline || self.is_sym("}") || self.is_sym(";") {
                SK::Return(None)
            } else {
                SK::Return(Some(self.expr()?))
            }
        } else if self.eat_kw("fail") {
            SK::Fail(self.expr()?)
        } else if self.eat_kw("break") {
            SK::Break
        } else if self.eat_kw("continue") {
            SK::Continue
        } else if self.eat_kw("assert") {
            SK::Assert(self.expr()?)
        } else if self.eat_kw("var") {
            let name = self.ident()?;
            if self.eat_sym("=") || self.eat_sym(":=") {
                SK::Let(name, None, self.expr()?, 0)
            } else {
                self.eat_sym(":");
                let t = self.ty()?;
                self.expect_sym("=")?;
                SK::Let(name, Some(t), self.expr()?, 0)
            }
        } else if self.eat_kw("const") {
            let name = self.ident()?;
            self.expect_sym("=")?;
            SK::Let(name, None, self.expr()?, 0)
        } else {
            // `let x = 1`, `let mut x: int = 1` are accepted as declarations.
            if (self.is_ident("let") || self.is_ident("auto") || self.is_ident("val")) && matches!(self.peek_at(1), Tok::Ident(_)) {
                self.next();
                if self.is_ident("mut") && matches!(self.peek_at(1), Tok::Ident(_)) {
                    self.next();
                }
                let name = self.ident()?;
                let annot = if self.eat_sym(":") { Some(self.ty()?) } else { None };
                if !self.eat_sym("=") {
                    self.expect_sym(":=")?;
                }
                let value = self.expr()?;
                return Ok(Stmt { kind: SK::Let(name, annot, value, 0), pos });
            }
            if self.is_ident("elif") || self.is_ident("elsif") {
                return self.err("unknown keyword", "write `else if`");
            }
            if self.is_ident("switch") && !matches!(self.peek_at(1), Tok::Sym("=") | Tok::Sym(":=") | Tok::Sym("(")) {
                return self.err("there is no switch", "use `match value { Variant { } else { } }` for enums, or `if / else if` for other types");
            }
            if self.is_kw("else") {
                return self.err("`else` without a matching `if`", "put `else` on the same line as the closing '}' of the if block");
            }
            if self.is_sym("{") {
                return self.err("expected a statement, found '{'", "a block belongs to an `if`, a loop, a function or a `match` arm");
            }
            let e = self.expr()?;
            if self.eat_sym(":=") {
                let name = match e.kind {
                    EK::Ident(n) => n,
                    _ => return Err(Diag::new(pos, "E001", "left side of `:=` must be a new variable name", "use `=` to assign to a field or element")),
                };
                SK::Let(name, None, self.expr()?, 0)
            } else if self.eat_sym("=") {
                SK::Assign(e, self.expr()?)
            } else if let Some(op) = ["+=", "-=", "*=", "/=", "%="].iter().find(|s| self.is_sym(s)) {
                self.next();
                let op: &'static str = match *op {
                    "+=" => "+",
                    "-=" => "-",
                    "*=" => "*",
                    "%=" => "%",
                    _ => "/",
                };
                let rhs = self.expr()?;
                let value = Expr::new(EK::Binary(op, Box::new(e.clone()), Box::new(rhs)), pos);
                SK::Assign(e, value)
            } else if self.is_sym("++") || self.is_sym("--") {
                let op: &'static str = if self.is_sym("++") { "+" } else { "-" };
                self.next();
                let one = Expr::new(EK::Int(1), pos);
                let value = Expr::new(EK::Binary(op, Box::new(e.clone()), Box::new(one)), pos);
                SK::Assign(e, value)
            } else if self.is_sym(":") {
                return self.err("unexpected ':'", "typed declaration is `var name <type> = value`; untyped is `name := value`");
            } else {
                SK::Expr(e)
            }
        };
        Ok(Stmt { kind, pos })
    }

    fn if_stmt(&mut self) -> R<SK> {
        let bind = if matches!(self.peek(), Tok::Ident(_)) && matches!(self.peek_at(1), Tok::Sym(":=")) {
            let n = self.ident()?;
            self.next();
            Some(n)
        } else {
            None
        };
        let c = self.cond()?;
        let then = self.block()?;
        // `else` may sit on the line after the closing brace.
        let save = self.i;
        while self.peek() == &Tok::Newline {
            self.next();
        }
        let els = if self.eat_kw("else") {
            if self.is_kw("if") {
                let pos = self.pos();
                self.next();
                vec![Stmt { kind: self.if_stmt()?, pos }]
            } else {
                self.block()?
            }
        } else {
            self.i = save;
            Vec::new()
        };
        Ok(match bind {
            Some(n) => SK::IfLet(n, 0, c, then, els),
            None => SK::If(c, then, els),
        })
    }

    fn match_stmt(&mut self) -> R<SK> {
        let subject = self.cond()?;
        self.expect_sym("{")?;
        let mut arms = Vec::new();
        let mut els = None;
        loop {
            while self.peek() == &Tok::Newline || self.is_sym(",") || self.is_sym(";") {
                self.next();
            }
            if self.eat_sym("}") {
                break;
            }
            let pos = self.pos();
            if self.eat_kw("else") {
                if els.is_some() {
                    return Err(Diag::new(pos, "E001", "a match has only one `else` arm", "merge the two `else` blocks into one"));
                }
                els = Some(self.block()?);
                continue;
            }
            if self.is_ident("case") || self.is_ident("_") {
                return self.err("arms are written `Variant(x) { ... }`", "remove `case`; the catch-all arm is `else { ... }`");
            }
            let mut variant = self.ident()?;
            // `csv.Add(x)`: the variant of an enum of a file imported with `as`.
            if self.eat_sym(".") {
                variant = self.ident()?;
            }
            let mut binds = Vec::new();
            if self.eat_sym("(") {
                while !self.is_sym(")") {
                    binds.push((self.ident()?, 0));
                    if !self.eat_sym(",") {
                        break;
                    }
                }
                self.expect_sym(")")?;
            }
            if self.is_sym("=") || self.is_sym("->") || self.is_sym("=>") || self.is_sym(":") {
                return self.err("no arrow or colon after the pattern", format!("write `{} {{ ... }}`", variant));
            }
            let body = self.block()?;
            arms.push(Arm { variant, tag: 0, binds, body, pos });
        }
        Ok(SK::Match(subject, arms, els, 0))
    }

    fn for_stmt(&mut self) -> R<SK> {
        if self.is_sym("(") {
            return self.err("C-style for loops do not exist", "write `for i in 0..n { }` or `while cond { }`");
        }
        // `for { }` and `for cond { }` are accepted as `while` loops.
        if self.is_sym("{") {
            let pos = self.pos();
            return Ok(SK::While(Expr::new(EK::Bool(true), pos), self.block()?));
        }
        if !(matches!(self.peek(), Tok::Ident(_)) && (matches!(self.peek_at(1), Tok::Kw("in") | Tok::Sym(",")) || (matches!(self.peek_at(1), Tok::Sym(":=")) && matches!(self.peek_at(2), Tok::Ident(w) if w == "range")))) {
            let c = self.cond()?;
            return Ok(SK::While(c, self.block()?));
        }
        let first = self.ident()?;
        let second = if self.eat_sym(",") { Some(self.ident()?) } else { None };
        // Go's `for i, x := range xs` is accepted. With one name Go gives the index, so that
        // form is an error with the two readings to choose from.
        let range = self.is_sym(":=") && matches!(self.peek_at(1), Tok::Ident(w) if w == "range");
        if range && second.is_some() {
            self.next();
            self.next();
        } else if !self.eat_kw("in") {
            return self.err("`for` iterates with 'in'; it does not take a condition", "a loop with a condition is `while cond { }`; iteration is `for x in items { }`, `for i, x in items { }` or `for i in 0..n { }`");
        }
        let saved = std::mem::replace(&mut self.no_struct, true);
        let a = self.bin(0);
        let r = (|| {
            let a = a?;
            if self.eat_sym("..") {
                let b = self.bin(0)?;
                if second.is_some() {
                    return self.err("a range loop has a single variable", "write `for i in 0..n { }`");
                }
                if self.is_ident("step") || self.is_ident("by") {
                    return self.err("a range goes up by one, without a step", "use `while i < n { ... i += 2 }`, or compute the value: `for k in 0..5 { i := k * 2 }`");
                }
                Ok((a, Some(b)))
            } else {
                Ok((a, None))
            }
        })();
        self.no_struct = saved;
        let (a, b) = r?;
        let body = self.block()?;
        Ok(match b {
            Some(b) => SK::ForRange(first, 0, a, b, 0, body),
            None => match second {
                Some(x) => SK::ForEach(Some(first), x, a, [0; 3], body),
                None => SK::ForEach(None, first, a, [0; 3], body),
            },
        })
    }

    pub fn expr(&mut self) -> R<Expr> {
        let mut e = self.bin(0)?;
        loop {
            let pos = self.pos();
            if self.eat_kw("or") {
                let d = self.bin(0)?;
                e = Expr::new(EK::Or(Box::new(e), Box::new(d), false), pos);
            } else if self.eat_kw("catch") {
                let name = self.ident()?;
                let body = self.block()?;
                e = Expr::new(EK::Catch(Box::new(e), name, 0, body), pos);
            } else {
                return Ok(e);
            }
        }
    }

    fn bin(&mut self, level: usize) -> R<Expr> {
        const LEVELS: &[&[&str]] = &[
            &["||"],
            &["&&"],
            &["==", "!=", "<", "<=", ">", ">="],
            &["+", "-", "|", "^"],
            &["*", "/", "%", "<<", ">>", "&"],
        ];
        if level == LEVELS.len() {
            return self.unary();
        }
        let mut l = self.bin(level + 1)?;
        loop {
            let pos = self.pos();
            let op = match self.peek() {
                Tok::Sym(s) => LEVELS[level].iter().find(|o| *o == s).copied(),
                Tok::Ident(s) if s == "and" && level == 1 => Some("&&"),
                _ => None,
            };
            let Some(op) = op else { return Ok(l) };
            self.next();
            let r = self.bin(level + 1)?;
            l = Expr::new(EK::Binary(op, Box::new(l), Box::new(r)), pos);
        }
    }

    fn unary(&mut self) -> R<Expr> {
        let pos = self.pos();
        if self.eat_sym("-") {
            let e = self.unary()?;
            if let EK::Int(v) = e.kind {
                return Ok(Expr::new(EK::Int(v.wrapping_neg()), pos));
            }
            if let EK::Float(v) = e.kind {
                return Ok(Expr::new(EK::Float(-v), pos));
            }
            return Ok(Expr::new(EK::Unary("-", Box::new(e)), pos));
        }
        let word_not = self.is_ident("not")
            && matches!(self.peek_at(1), Tok::Ident(_) | Tok::Int(_) | Tok::Str(_) | Tok::Kw("true") | Tok::Kw("false") | Tok::Sym("(") | Tok::Sym("!"));
        if word_not || self.is_sym("!") {
            self.next();
            let e = self.unary()?;
            return Ok(Expr::new(EK::Unary("!", Box::new(e)), pos));
        }
        if self.is_sym("&") || self.is_sym("*") {
            return self.err("no address-of or dereference operators", "struct, slice and str values are already references; use the value directly");
        }
        self.postfix()
    }

    fn postfix(&mut self) -> R<Expr> {
        let mut e = self.primary()?;
        loop {
            let pos = self.pos();
            if self.eat_sym(".") {
                let name = self.ident()?;
                // `csv.decode[Row](t)`: a generic function of a file imported with `as`, given
                // its type arguments; `x.f[T](a)` means `f[T](x, a)`.
                if let EK::Ident(recv) = &e.kind {
                    if self.is_sym("[") && self.generic_call_ahead() {
                        let full = format!("{}.{}", recv, name);
                        self.next();
                        let mut targs = Vec::new();
                        loop {
                            targs.push(self.ty()?);
                            if !self.eat_sym(",") {
                                break;
                            }
                        }
                        self.expect_sym("]")?;
                        self.expect_sym("(")?;
                        e = Expr::new(EK::GenCall(full, targs, self.args()?), pos);
                        continue;
                    }
                }
                if self.eat_sym("(") {
                    // `x.f(a)` means `f(x, a)`.
                    let args = self.args()?;
                    e = Expr::new(EK::MethodCall(Box::new(e), name, args), pos);
                    continue;
                }
                // `csv.Row{...}` and `csv.Pair[int]{...}`: a struct of a file imported with `as`.
                if let EK::Ident(alias) = &e.kind {
                    if !self.no_struct && type_like(&name) {
                        let full = format!("{}.{}", alias, name);
                        if self.is_sym("{") {
                            self.next();
                            let fields = self.struct_fields(&full)?;
                            e = Expr::new(EK::StructLit(full, fields), e.pos);
                            continue;
                        }
                        if self.is_sym("[") && self.generic_literal_ahead() {
                            self.next();
                            let mut args = Vec::new();
                            loop {
                                args.push(self.ty()?);
                                if !self.eat_sym(",") {
                                    break;
                                }
                            }
                            self.expect_sym("]")?;
                            self.next();
                            let fields = self.struct_fields(&full)?;
                            e = Expr::new(EK::GenLit(Type::Gen(full, args), fields), e.pos);
                            continue;
                        }
                    }
                }
                e = Expr::new(EK::Field(Box::new(e), name, 0), pos);
            } else if self.is_sym("[") {
                self.next();
                let saved = std::mem::replace(&mut self.no_struct, false);
                let r = self.index(e, pos);
                self.no_struct = saved;
                e = r?;
            } else if self.eat_sym("?") {
                e = Expr::new(EK::Try(Box::new(e)), pos);
            } else if self.is_sym("(") && matches!(e.kind, EK::Index(..) | EK::Call(..) | EK::MethodCall(..) | EK::GenCall(..) | EK::Ident(_) | EK::Field(..)) {
                // `fs[0](x)`, `f(x)(y)`: a call of the value on the left, a method call without
                // a name. A name followed by `(` never gets here, unless it is in parentheses.
                self.next();
                e = Expr::new(EK::MethodCall(Box::new(e), String::new(), self.args()?), pos);
            } else {
                return Ok(e);
            }
        }
    }

    fn index(&mut self, obj: Expr, pos: Pos) -> R<Expr> {
        // A whole expression, so that `m[parse_int(k) or 0]` is an index like any other.
        let lo = if self.is_sym("..") { Expr::new(EK::Int(0), pos) } else { self.expr()? };
        let e = if self.eat_sym("..") {
            let hi = if self.is_sym("]") { None } else { Some(Box::new(self.expr()?)) };
            Expr::new(EK::Range(Box::new(obj), Box::new(lo), hi), pos)
        } else if self.is_sym(":") {
            return self.err("slices use '..'", "write `s[a..b]`");
        } else {
            Expr::new(EK::Index(Box::new(obj), Box::new(lo)), pos)
        };
        self.expect_sym("]")?;
        Ok(e)
    }

    fn args(&mut self) -> R<Vec<Expr>> {
        let saved = std::mem::replace(&mut self.no_struct, false);
        let r = (|| {
            let mut args = Vec::new();
            while !self.is_sym(")") {
                args.push(self.expr()?);
                if !self.eat_sym(",") {
                    break;
                }
            }
            self.expect_sym(")")?;
            Ok(args)
        })();
        self.no_struct = saved;
        r
    }

    fn primary(&mut self) -> R<Expr> {
        let pos = self.pos();
        let t = self.next();
        let kind = match t.tok {
            Tok::Int(v) => EK::Int(v),
            Tok::Float(v) => EK::Float(v),
            Tok::Kw("true") => EK::Bool(true),
            Tok::Kw("false") => EK::Bool(false),
            Tok::Kw("none") => EK::None,
            Tok::Str(parts) => {
                if let [Part::Lit(b)] = parts.as_slice() {
                    EK::Str(b.clone())
                } else {
                    let mut out = Vec::new();
                    for p in parts {
                        match p {
                            Part::Lit(b) => out.push(Expr::new(EK::Str(b), pos)),
                            Part::Code(tokens) => {
                                let mut sub = Parser { t: tokens, i: 0, no_struct: false, skipped: None };
                                let e = sub.expr()?;
                                if !matches!(sub.peek(), Tok::Newline | Tok::Eof) {
                                    return sub.err("unexpected text inside ${ }", "put a single expression inside ${ }");
                                }
                                out.push(e);
                            }
                        }
                    }
                    EK::Interp(out)
                }
            }
            Tok::Sym("(") if self.arrow_after_paren() => {
                let params = self.lambda_params(")")?;
                self.expect_sym("=>")?;
                return self.lambda_body(params, pos);
            }
            Tok::Sym("|") => {
                let params = self.lambda_params("|")?;
                return self.lambda_body(params, pos);
            }
            Tok::Sym("||") => return self.lambda_body(Vec::new(), pos),
            Tok::Kw("fn") if self.is_sym("(") => return self.fn_literal(pos),
            Tok::Sym("(") => {
                let saved = std::mem::replace(&mut self.no_struct, false);
                let e = self.expr();
                self.no_struct = saved;
                let e = e?;
                self.expect_sym(")")?;
                return Ok(e);
            }
            Tok::Sym("[") => {
                let saved = std::mem::replace(&mut self.no_struct, false);
                let r = (|| {
                    let mut items = Vec::new();
                    while !self.is_sym("]") {
                        items.push(self.expr()?);
                        if !self.eat_sym(",") {
                            break;
                        }
                    }
                    self.expect_sym("]")?;
                    Ok(items)
                })();
                self.no_struct = saved;
                EK::ArrayLit(r?)
            }
            // `{"a": 1}`, a map: `__map_of(["a"], [1])`.
            Tok::Sym("{") if !self.no_struct => {
                let (ks, vs) = self.map_pairs()?;
                EK::Call("__map_of".into(), vec![Expr::new(EK::ArrayLit(ks), pos), Expr::new(EK::ArrayLit(vs), pos)])
            }
            // Go's `map[str]int{"a": 1}` is accepted.
            Tok::Ident(name) if name == "map" && !self.no_struct && self.typed_map_ahead() => {
                self.next();
                let k = self.ty()?;
                self.expect_sym("]")?;
                let v = self.ty()?;
                self.next();
                if self.is_sym("}") {
                    self.next();
                    return Ok(Expr::new(EK::Make(Type::Map(Box::new(k), Box::new(v)), Box::new(Expr::new(EK::Int(0), pos))), pos));
                }
                let (ks, vs) = self.map_pairs()?;
                EK::GenCall("__map_of".into(), vec![k, v], vec![Expr::new(EK::ArrayLit(ks), pos), Expr::new(EK::ArrayLit(vs), pos)])
            }
            Tok::Ident(name) if self.is_sym("=>") => {
                self.next();
                return self.lambda_body(vec![(name, None)], pos);
            }
            Tok::Ident(name) if self.is_sym("[") && self.generic_call_ahead() => {
                self.next();
                let mut targs = Vec::new();
                loop {
                    targs.push(self.ty()?);
                    if !self.eat_sym(",") {
                        break;
                    }
                }
                self.expect_sym("]")?;
                self.expect_sym("(")?;
                EK::GenCall(name, targs, self.args()?)
            }
            Tok::Ident(name) if self.is_sym("[") && !self.no_struct && type_like(&name) && self.generic_literal_ahead() => {
                self.next();
                let mut args = Vec::new();
                loop {
                    args.push(self.ty()?);
                    if !self.eat_sym(",") {
                        break;
                    }
                }
                self.expect_sym("]")?;
                self.next();
                let fields = self.struct_fields(&name)?;
                EK::GenLit(Type::Gen(name, args), fields)
            }
            Tok::Ident(name) => {
                if name == "make" && self.is_sym("(") {
                    self.next();
                    let t = self.ty()?;
                    let n = if self.eat_sym(",") { self.expr()? } else { Expr::new(EK::Int(0), pos) };
                    if self.eat_sym(",") {
                        // make([]T, n, value): n elements, each the value.
                        let v = self.expr()?;
                        self.expect_sym(")")?;
                        let Type::Slice(e) = t else { return self.err("only a list is made with a value", "write `make([]int, n, 0)`") };
                        return Ok(Expr::new(EK::GenCall("__filled".into(), vec![*e], vec![n, v]), pos));
                    }
                    self.expect_sym(")")?;
                    EK::Make(t, Box::new(n))
                } else if self.eat_sym("(") {
                    EK::Call(name, self.args()?)
                } else if self.is_sym("{") && !self.no_struct && type_like(&name) {
                    self.next();
                    let fields = self.struct_fields(&name)?;
                    EK::StructLit(name, fields)
                } else if name == "null" || name == "nil" {
                    EK::None
                } else {
                    EK::Ident(name)
                }
            }
            _ => {
                self.i = self.i.saturating_sub(1);
                if self.t[self.i].pos != pos {
                    self.i += 1;
                }
                let fix = if matches!(t.tok, Tok::Kw("if") | Tok::Kw("match")) { "`if` and `match` are statements: declare the variable first, then assign it inside each branch" } else { "" };
                return Err(Diag::new(pos, "E001", format!("expected an expression, found {}", describe_tok(&t.tok)), fix));
            }
        };
        Ok(Expr::new(kind, pos))
    }
}

impl Parser {
    /// The fields of a struct literal, after its `{`.
    fn struct_fields(&mut self, name: &str) -> R<Vec<(String, usize, Expr)>> {
        let mut fields = Vec::new();
        loop {
            while self.peek() == &Tok::Newline || self.is_sym(",") {
                self.next();
            }
            if self.eat_sym("}") {
                break;
            }
            let f = self.ident()?;
            if !self.eat_sym(":") {
                return self.err("struct fields are written `name: value`", format!("write `{}{{{}: value}}`", name, f));
            }
            fields.push((f, 0, self.expr()?));
        }
        Ok(fields)
    }

    /// After a name, at `[`: true when brackets of types are followed by `{`, as in `Pair[int, str]{`.
    fn generic_literal_ahead(&mut self) -> bool {
        let save = self.i;
        self.next();
        let mut ok = true;
        loop {
            if self.ty().is_err() {
                ok = false;
                break;
            }
            if !self.eat_sym(",") {
                break;
            }
        }
        ok = ok && self.eat_sym("]") && self.is_sym("{");
        self.i = save;
        ok
    }

    /// After a name, at `[`: true when brackets of types are followed by `(`, as in
    /// `json_decode[User](text)`. A lowercase name other than a builtin type starts an index,
    /// so `fs[i](x)` still calls the function at index `i`.
    fn generic_call_ahead(&mut self) -> bool {
        if let Tok::Ident(n) = self.peek_at(1) {
            // `m.User` is a type of a file imported as m.
            let alias_type = matches!(self.peek_at(2), Tok::Sym(".")) && matches!(self.peek_at(3), Tok::Ident(t) if type_like(t));
            if n.as_bytes()[0].is_ascii_lowercase() && !matches!(n.as_str(), "int" | "float" | "byte" | "bool" | "str" | "map" | "chan") && !alias_type {
                return false;
            }
        }
        let save = self.i;
        self.next();
        let mut ok = true;
        loop {
            if self.ty().is_err() {
                ok = false;
                break;
            }
            if !self.eat_sym(",") {
                break;
            }
        }
        ok = ok && self.eat_sym("]") && self.is_sym("(");
        self.i = save;
        ok
    }

    /// After `(`: true when the matching `)` is followed by `=>`, which makes the parentheses
    /// the parameters of a function literal.
    fn arrow_after_paren(&self) -> bool {
        let mut depth = 1;
        let mut j = self.i;
        while j < self.t.len() {
            match &self.t[j].tok {
                Tok::Sym("(") => depth += 1,
                Tok::Sym(")") => {
                    depth -= 1;
                    if depth == 0 {
                        return matches!(self.t.get(j + 1).map(|t| &t.tok), Some(Tok::Sym("=>")));
                    }
                }
                Tok::Eof => return false,
                _ => {}
            }
            j += 1;
        }
        false
    }

    /// Parameters of a function literal up to `close`: `a`, `a int` or `a: int`, separated by commas.
    fn lambda_params(&mut self, close: &str) -> R<Vec<(String, Option<Type>)>> {
        let mut params = Vec::new();
        while !self.is_sym(close) {
            let name = self.ident()?;
            self.eat_sym(":");
            let t = if self.is_sym(",") || self.is_sym(close) { None } else { Some(self.ty()?) };
            params.push((name, t));
            if !self.eat_sym(",") {
                break;
            }
        }
        self.expect_sym(close)?;
        Ok(params)
    }

    /// The body of an arrow function literal: a block, or one expression.
    fn lambda_body(&mut self, params: Vec<(String, Option<Type>)>, pos: Pos) -> R<Expr> {
        let (body, expr_body) = if self.is_sym("{") {
            (self.block()?, false)
        } else {
            let at = self.pos();
            let e = self.expr()?;
            (vec![Stmt { kind: SK::Expr(e), pos: at }], true)
        };
        let lam = Lambda { params, ret: None, fallible: false, full: false, expr_body, body };
        Ok(Expr::new(EK::Lambda(Box::new(lam)), pos))
    }

    /// `fn(a int, b str) bool { ... }` after `fn`: a function literal with every type written.
    fn fn_literal(&mut self, pos: Pos) -> R<Expr> {
        self.expect_sym("(")?;
        let mut params = Vec::new();
        while !self.is_sym(")") {
            let name = self.ident()?;
            self.eat_sym(":");
            if self.is_sym(",") || self.is_sym(")") {
                return self.err(format!("parameter '{}' needs a type", name), format!("write `fn({} int) int {{ ... }}`, or the short form `{} => ...` where the type is known", name, name));
            }
            params.push((name, Some(self.ty()?)));
            if !self.eat_sym(",") {
                break;
            }
        }
        self.expect_sym(")")?;
        self.eat_sym("->");
        let fallible = self.eat_sym("!");
        let ret = if self.is_sym("{") { Type::Void } else { self.ty()? };
        let body = self.block()?;
        let lam = Lambda { params, ret: Some(ret), fallible, full: true, expr_body: false, body };
        Ok(Expr::new(EK::Lambda(Box::new(lam)), pos))
    }
}

fn describe_tok(t: &Tok) -> String {

    match t {
        Tok::Int(v) => format!("number {}", v),
        Tok::Float(_) => "a float".to_string(),
        Tok::Str(_) => "string".into(),
        Tok::Ident(s) => format!("'{}'", s),
        Tok::Kw(s) => format!("keyword '{}'", s),
        Tok::Sym(s) => format!("'{}'", s),
        Tok::Newline => "end of line".into(),
        Tok::Eof => "end of file".into(),
    }
}
