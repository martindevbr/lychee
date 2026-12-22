//! Source text to tokens. Newlines end statements, so no semicolons are needed.

use crate::diag::{Diag, Pos};

#[derive(Clone, Debug, PartialEq)]
pub enum Tok {
    Int(i64),
    Float(f64),
    Str(Vec<Part>),
    Ident(String),
    Kw(&'static str),
    Sym(&'static str),
    Newline,
    Eof,
}

#[derive(Clone, Debug, PartialEq)]
pub enum Part {
    Lit(Vec<u8>),
    Code(Vec<Token>),
}

#[derive(Clone, Debug, PartialEq)]
pub struct Token {
    pub tok: Tok,
    pub pos: Pos,
}

const KWS: &[&str] = &[
    "fn", "struct", "enum", "match", "extern", "import", "const", "global", "test", "if", "else", "while", "for", "in",
    "return", "fail", "break", "continue", "assert", "var", "true", "false", "none", "catch", "or",
];

// Longest symbols first so that `:=` wins over `:`.
const SYMS: &[&str] = &[
    "++", "--", ":=", "==", "!=", "<=", ">=", "&&", "||", "<<", ">>", "+=", "-=", "*=", "/=", "%=", "..", "->", "=>", "+", "-", "*",
    "/", "%", "<", ">", "=", "!", "&", "|", "^", "(", ")", "[", "]", "{", "}", ",", ".", ":", ";", "?",
];

struct Lexer<'a> {
    s: &'a [u8],
    i: usize,
    line: u32,
    col: u32,
    file: u16,
    // Code written by the checker may name a definition by its internal name, `User@2`.
    internal: bool,
}

impl<'a> Lexer<'a> {
    fn pos(&self) -> Pos {
        Pos { file: self.file, line: self.line, col: self.col }
    }
    fn peek(&self, k: usize) -> u8 {
        *self.s.get(self.i + k).unwrap_or(&0)
    }
    fn bump(&mut self) -> u8 {
        let c = self.s[self.i];
        self.i += 1;
        if c == b'\n' {
            self.line += 1;
            self.col = 1;
        } else {
            self.col += 1;
        }
        c
    }
    fn done(&self) -> bool {
        self.i >= self.s.len()
    }
}

fn ends_stmt(t: Option<&Token>) -> bool {
    match t.map(|t| &t.tok) {
        Some(Tok::Int(_)) | Some(Tok::Float(_)) | Some(Tok::Str(_)) | Some(Tok::Ident(_)) => true,
        Some(Tok::Kw(k)) => matches!(*k, "return" | "break" | "continue" | "none" | "true" | "false"),
        Some(Tok::Sym(s)) => matches!(*s, ")" | "]" | "}" | "?" | "!" | "++" | "--"),
        _ => false,
    }
}

fn is_ident_start(c: u8) -> bool {
    c.is_ascii_alphabetic() || c == b'_'
}

pub fn lex(src: &[u8], file: u16, line: u32, col: u32) -> Result<Vec<Token>, Diag> {
    lex_with(src, file, line, col, false, None)
}

/// The text of a function body left unread: the line of its `fn`, the place of its `{` and
/// its range in the file.
pub struct Unread {
    pub fn_line: u32,
    pub pos: Pos,
    pub range: std::ops::Range<usize>,
}

/// Lexes a file of the library and leaves the bodies of its functions unread: their tokens are
/// `{` and `}` only. The library is written in the canonical form, where the body of a
/// function that starts with `fn` in column 1 ends at the first line that starts with `}`.
pub fn lex_outline(src: &str, file: u16) -> Result<(Vec<Token>, Vec<Unread>), Diag> {
    let mut unread = Vec::new();
    let tokens = lex_with(src.as_bytes(), file, 1, 1, false, Some(&mut unread))?;
    Ok((tokens, unread))
}

/// Lexes code written by the checker, whose names may be internal names such as `User@2`.
pub fn lex_internal(src: &[u8], file: u16) -> Result<Vec<Token>, Diag> {
    lex_with(src, file, 1, 1, true, None)
}

fn lex_with(src: &[u8], file: u16, line: u32, col: u32, internal: bool, mut outline: Option<&mut Vec<Unread>>) -> Result<Vec<Token>, Diag> {
    let mut lx = Lexer { s: src, i: 0, line, col, file, internal };
    let mut out: Vec<Token> = Vec::new();
    // Newlines inside ( ) and [ ] do not end a statement. Braces open a fresh context.
    let mut depth: Vec<i32> = vec![0];
    while !lx.done() {
        let c = lx.peek(0);
        if c == b' ' || c == b'\t' || c == b'\r' {
            lx.bump();
            continue;
        }
        if c == b'/' && lx.peek(1) == b'/' {
            while !lx.done() && lx.peek(0) != b'\n' {
                lx.bump();
            }
            continue;
        }
        let pos = lx.pos();
        if c == b'\n' {
            lx.bump();
            if *depth.last().unwrap() == 0 && ends_stmt(out.last()) {
                out.push(Token { tok: Tok::Newline, pos });
            }
            continue;
        }
        if c.is_ascii_digit() {
            out.push(Token { tok: number(&mut lx, pos)?, pos });
            continue;
        }
        if is_ident_start(c) {
            let start = lx.i;
            while !lx.done() && (is_ident_start(lx.peek(0)) || lx.peek(0).is_ascii_digit() || (lx.internal && lx.peek(0) == b'@' && lx.peek(1).is_ascii_digit())) {
                lx.bump();
            }
            let word = std::str::from_utf8(&src[start..lx.i]).unwrap();
            let tok = match KWS.iter().find(|k| **k == word) {
                Some(k) => Tok::Kw(k),
                None => Tok::Ident(word.to_string()),
            };
            out.push(Token { tok, pos });
            continue;
        }
        if c == b'"' {
            lx.bump();
            out.push(Token { tok: Tok::Str(string(&mut lx, pos)?), pos });
            continue;
        }
        if c == b'\'' {
            lx.bump();
            let bad = || Diag::new(pos, "E001", "malformed character literal", "write one byte between single quotes: 'a', '\\n', '\\\\' for a backslash, '\\'' for a quote");
            if lx.i + 1 >= src.len() {
                return Err(bad());
            }
            let mut v = lx.bump();
            if v == b'\\' {
                v = escape(lx.bump(), pos)?;
            }
            if lx.done() || lx.bump() != b'\'' {
                return Err(bad());
            }
            out.push(Token { tok: Tok::Int(v as i64), pos });
            continue;
        }
        let rest = &src[lx.i..];
        match SYMS.iter().find(|s| rest.starts_with(s.as_bytes())) {
            Some(s) => {
                for _ in 0..s.len() {
                    lx.bump();
                }
                match *s {
                    "(" | "[" => *depth.last_mut().unwrap() += 1,
                    ")" | "]" => *depth.last_mut().unwrap() -= 1,
                    "{" => depth.push(0),
                    "}" => {
                        if depth.len() > 1 {
                            depth.pop();
                        }
                    }
                    _ => {}
                }
                out.push(Token { tok: Tok::Sym(s), pos });
                if let (Some(unread), "{", b'\n') = (&mut outline, *s, lx.peek(0)) {
                    let open = lx.i - 1;
                    if src[open + 1 - pos.col as usize..].starts_with(b"fn ") {
                        while !lx.done() && !(lx.bump() == b'\n' && lx.peek(0) == b'}') {}
                        unread.push(Unread { fn_line: pos.line, pos, range: open..(lx.i + 1).min(src.len()) });
                    }
                }
            }
            None => {
                let fix = if c == b'~' { "bitwise not is `x ^ -1`" } else { "" };
                return Err(Diag::new(pos, "E001", format!("unexpected character '{}'", c as char), fix));
            }
        }
    }
    let pos = lx.pos();
    if ends_stmt(out.last()) {
        out.push(Token { tok: Tok::Newline, pos });
    }
    out.push(Token { tok: Tok::Eof, pos });
    Ok(out)
}

fn number(lx: &mut Lexer, pos: Pos) -> Result<Tok, Diag> {
    let start = lx.i;
    let mut v: i64 = 0;
    let mut over = false;
    let overflow = || Diag::new(pos, "E001", "integer literal does not fit in 64 bits", "the largest int is 9223372036854775807; write the smallest as 0x8000000000000000");
    if lx.peek(0) == b'0' && (lx.peek(1) == b'x' || lx.peek(1) == b'X') {
        lx.bump();
        lx.bump();
        let mut u: u64 = 0;
        let mut n = 0;
        while !lx.done() && (lx.peek(0).is_ascii_hexdigit() || lx.peek(0) == b'_') {
            let c = lx.bump();
            if c == b'_' {
                continue;
            }
            n += 1;
            if n > 16 {
                return Err(overflow());
            }
            u = u * 16 + (c as char).to_digit(16).unwrap() as u64;
        }
        return Ok(Tok::Int(u as i64));
    }
    while !lx.done() && (lx.peek(0).is_ascii_digit() || lx.peek(0) == b'_') {
        let c = lx.bump();
        if c == b'_' {
            continue;
        }
        v = v.checked_mul(10).and_then(|v| v.checked_add((c - b'0') as i64)).unwrap_or_else(|| {
            over = true;
            i64::MAX
        });
    }
    // A fraction needs a digit after the dot, so that `0..n` stays a range.
    let fraction = lx.peek(0) == b'.' && lx.peek(1).is_ascii_digit();
    let exponent = |lx: &Lexer, k: usize| {
        (lx.peek(k) == b'e' || lx.peek(k) == b'E')
            && (lx.peek(k + 1).is_ascii_digit() || ((lx.peek(k + 1) == b'-' || lx.peek(k + 1) == b'+') && lx.peek(k + 2).is_ascii_digit()))
    };
    if fraction || exponent(lx, 0) {
        if fraction {
            lx.bump();
            while !lx.done() && lx.peek(0).is_ascii_digit() {
                lx.bump();
            }
        }
        if exponent(lx, 0) {
            lx.bump();
            lx.bump();
            while !lx.done() && lx.peek(0).is_ascii_digit() {
                lx.bump();
            }
        }
        let text: String = lx.s[start..lx.i].iter().filter(|c| **c != b'_').map(|c| *c as char).collect();
        let v = text.parse::<f64>().map_err(|_| Diag::new(pos, "E001", "malformed number", ""))?;
        if v.is_infinite() {
            return Err(Diag::new(pos, "E001", "float literal is too large", "the largest float is about 1.8e308; `parse_float(\"inf\")` gives infinity"));
        }
        return Ok(Tok::Float(v));
    }
    if over {
        return Err(overflow());
    }
    Ok(Tok::Int(v))
}

fn escape(c: u8, pos: Pos) -> Result<u8, Diag> {
    Ok(match c {
        b'n' => b'\n',
        b't' => b'\t',
        b'r' => b'\r',
        b'0' => 0,
        b'\\' | b'"' | b'\'' | b'$' => c,
        _ => {
            return Err(Diag::new(
                pos,
                "E001",
                format!("unknown escape '\\{}'", c as char),
                "valid escapes: \\n \\t \\r \\0 \\\\ \\\" \\' \\$",
            ))
        }
    })
}

/// Reads a string body after the opening quote. `${expr}` becomes a code part.
fn string(lx: &mut Lexer, start: Pos) -> Result<Vec<Part>, Diag> {
    let open = || Diag::new(start, "E001", "unterminated string", "close the string with \"");
    let mut parts: Vec<Part> = Vec::new();
    let mut lit: Vec<u8> = Vec::new();
    loop {
        if lx.done() {
            return Err(open());
        }
        let c = lx.bump();
        if c == b'"' {
            break;
        }
        if c == b'\\' {
            if lx.done() {
                return Err(open());
            }
            let e = lx.bump();
            if e == b'x' {
                // \xNN: one byte given as two hex digits.
                let hex = |c: u8| (c as char).to_digit(16);
                match (hex(lx.peek(0)), hex(lx.peek(1))) {
                    (Some(hi), Some(lo)) => {
                        lx.bump();
                        lx.bump();
                        lit.push((hi * 16 + lo) as u8);
                    }
                    _ => return Err(Diag::new(start, "E001", "\\x needs two hex digits", "write a byte as \\x41")),
                }
                continue;
            }
            lit.push(escape(e, start)?);
            continue;
        }
        if c == b'$' && lx.peek(0) == b'{' {
            lx.bump();
            let (line, col) = (lx.line, lx.col);
            let from = lx.i;
            let mut depth = 1;
            while depth > 0 {
                if lx.done() {
                    return Err(open());
                }
                match lx.bump() {
                    b'{' => depth += 1,
                    b'}' => depth -= 1,
                    b'"' => {
                        // Skip a nested string literal inside the expression.
                        loop {
                            if lx.done() {
                                return Err(open());
                            }
                            match lx.bump() {
                                b'\\' if !lx.done() => {
                                    lx.bump();
                                }
                                b'"' => break,
                                // `"unclosed ${"`: the quote meant to close the text opened
                                // another, and every quote after it would be misread.
                                b'\n' => return Err(Diag::new(Pos { file: lx.file, line, col: col - 2 }, "E001", "this `${` has no `}`", "for the characters themselves write `\\${`")),
                                _ => {}
                            }
                        }
                    }
                    _ => {}
                }
            }
            let code = &lx.s[from..lx.i - 1];
            if !lit.is_empty() {
                parts.push(Part::Lit(std::mem::take(&mut lit)));
            }
            parts.push(Part::Code(lex(code, lx.file, line, col)?));
            continue;
        }
        lit.push(c);
    }
    if !lit.is_empty() || parts.is_empty() {
        parts.push(Part::Lit(lit));
    }
    Ok(parts)
}
