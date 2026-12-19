# Self-hosting Paxel: the front end in Paxel

The directory `compiler/` holds the first part of a Paxel compiler written in Paxel: lexer, syntax tree, parser, printer and a formatter. It accepts exactly the language of the Rust compiler in `src/` (stage 0), reports the same syntax errors with the same text and positions, and prints any file back in one canonical form.

```
paxel test compiler/tests.pxl                 run the tests (from the repository root)
paxel run compiler/fmt.pxl file.pxl           print the formatted file, or the errors and exit code 1
```

## Files

| File | Lines | Contents |
|---|---|---|
| `compiler/lexer.pxl` | 439 | source text to tokens, `PxDiag` and its text form |
| `compiler/ast.pxl` | 221 | the syntax tree |
| `compiler/parser.pxl` | 1138 | tokens to tree, syntax errors, error recovery |
| `compiler/printer.pxl` | 474 | tree to canonical source |
| `compiler/fmt.pxl` | 27 | the formatter program |
| `compiler/tests.pxl` | 364 | tests |

All names share one namespace with the standard library and with each other, so functions start with `px_` (`pxt_` in the tests), types with `Px`, constants with `TK_` or `PX_`, and enum variants with a prefix per enum: `Ty` types, `Ex` expressions, `St` statements, `El` else branches, `It` items, `Pt` string parts.

## Lexer

`px_lex(src, file)` returns the tokens and at most one diagnostic. It follows `src/lexer.rs` byte for byte: the same keywords and symbols, longest symbol first, numbers with `0x` and `_`, character literals as integers, escapes, `${ }` interpolation lexed recursively with the right line and column, and the same messages.

The statement rule is the Rust one: at a line break, a `TK_NL` token is emitted when the last token can end a statement (a literal, a name, `return break continue none true false`, or `) ] } ? ! ++ --`) and the line break is not inside `( )` or `[ ]` of the current brace context. Each `{` opens a new context.

Differences from the Rust lexer, all for the formatter:

- Comments are `TK_COMMENT` tokens. A comment does not count as the last token for the statement rule, so the rule is unchanged. `own_line` tells whether the comment starts its line.
- Every token has `blank`: an empty line separates it from the previous token.
- Number and character literals keep their spelling in `text` beside the value. A string token keeps each literal piece exactly as written (escapes, including `\xNN`, not decoded); escapes are still checked.
- Every token has `end_line`, which differs from `line` for a string that spans lines, so the parser can tell which items of a list start a line.

## Syntax tree

`ast.pxl` defines enums and structs. The tree is the canonical program: foreign spellings are rewritten while parsing, so `let x = 1` and `x := 1` give equal trees. It also holds what only a formatter needs: literals as written, the parentheses that were written (`ExParen`), comments and blank lines (`lead` and `trail` on statements, items, arms, fields and variants; `open` and `tail` on blocks), whether a block was written on one line, and for each list, call, parameter list and struct literal a `PxItems` record: which items start a line, the comments above and after each item, and whether the closing bracket starts a line. A call written with method syntax has `method` set when it calls a function stored in a field. Function types are `TyFn`, and the comments inside `${ }` are kept with the expression.

Positions are not stored in the nodes. Each expression, statement, arm and item has an `id`, an index into the position table `PxIds` of the parse. Ids are given in post-order, when a node is finished. This keeps `==` usable for comparing trees: a file and its formatted text give equal trees even though every column changed, while the table still gives a later type checker the position of every node. When a rewrite drops a node the user wrote (the enum name in `Shape.Dot`, parentheses around a method receiver, the name expression on the left of `:=`), `px_drop` removes its id, so the ids match those of the canonical text.

No node refers to its parent and there are no cycles, so reference counting frees a whole parse. A test checks this with `live_objects()`.

## Parser

`px_parse(src, file)` returns a `PxParsed`: file name, tree, position table and diagnostics. It mirrors `src/parser.rs` function by function (`item`, `func`, `ty`, `block`, `stmt`, `if_stmt`, `match_stmt`, `for_stmt`, `expr`, `bin`, `unary`, `postfix`, `index`, `args`, `primary`), with the same precedence levels, the same `no_struct` rule for `if`, `while`, `for` and `match` headers, the same messages and fix hints, and the same recovery: after an error, skip to the next `fn struct enum const import extern test` in column 1, and stop after 10 errors. A diagnostic prints as `file:line:col E001 message | fix: hint`.

Errors are values. Paxel's `fail` carries only a string, so a parse function that fails first records the position, message and hint in the parser state (`px_fail`) and then fails with the message; `px_parse` turns the recorded fields into a `PxDiag`.

The parser works on tokens without comments. Moving to the next token moves the comments in front of it to a pending list. Before a statement, item, arm, field or variant, the pending comments become its `lead` lines (with `""` for a blank line). After it, a pending comment that does not start its line becomes its `trail`. Before a closing brace or the end of the file they become the `tail`.

## Canonical form

The printer writes the canonical form of a tree. Printing a tree and parsing the text gives an equal tree, and formatting twice gives the same text as formatting once. The repository's own files in `std/`, `examples/` and `tests/` (except `tests/habits.pxl`, which tests foreign forms) and the files of `compiler/` come out unchanged.

Layout:

1. Tabs indent, one per level. One statement per line. A semicolon only separates statements of a one-line block.
2. A block stays on one line, as `{ a; b }`, when it was written that way: its first statement on the line of `{`, no line break between its statements, no comments. Otherwise each statement goes on its own line. An empty block without comments is `{ }`.
3. `else` and `else if` go on the line of the closing brace: `} else {`, even when written on the next line.
4. Struct fields, enum variants and match arms go one per line. An empty struct or enum is `{ }`. Match arms keep their written order, `else` included.
5. Lists, call arguments, parameters and struct literal fields keep their line breaks: an item, or the closing bracket, starts a line when it did in the source, so tables with several items per line stay tables. When anything starts a line, items on new lines are indented one level deeper than the line of the opening bracket, every item but the last is followed by a comma, and the last one too when the closing bracket starts a line. Without line breaks the items are `a, b` on one line.
6. Spaces: around binary operators (also inside index and slice brackets: `s[i..i + 1]`), after commas, after the colon of a struct literal field, between a name and its type. None inside brackets, around `..`, after unary operators, or inside `${ }`. `- -x` keeps its space so it does not become `--`.
7. Blank lines: a run of blank lines becomes one; blank lines after `{`, at the start of the file and before `}` are removed.
8. Comments keep their text (trailing spaces removed). A trailing comment is separated by one space; comments are not aligned. A comment after `{` stays there. Comments between the items of a list, call, parameter list or struct literal stay with their item: above it, or after it on its line. A comment inside `${ }` stays inside the braces, after the expression. A comment in the middle of any other expression moves to the end of the enclosing item or statement, and a line break follows it.
9. Literals keep their spelling: `0xFF`, `1_000`, `1e9`, `'a'`, and string contents including escapes and line breaks.
10. Parentheses keep their place, except around a method receiver (`(a).len()` becomes `len(a)`) and around the name on the left of `:=`.

Spelling (forms the compiler accepts, rewritten while parsing):

| Written | Printed |
|---|---|
| `let x = v`, `let mut x = v`, `auto x = v`, `val x = v`, `var x = v`, `var x := v`, `const x = v` in a function | `x := v` |
| `let x: T = v`, `var x: T = v` | `var x T = v` |
| `fn f(a: int) -> int`, `-> !int`, field `name: T` | `fn f(a int) int`, `!int`, `name T` |
| function type `fn(int) -> int` | `fn(int) int` |
| `i64 u64 usize isize u32 i16 u16 long integer` | `int` |
| `f64 f32 double`, `u8 char`, `string String`, `boolean` | `float`, `byte`, `str`, `bool` |
| `for cond { }`, `for { }` | `while cond { }`, `while true { }` |
| `x++`, `x--` | `x += 1`, `x -= 1` |
| `a and b`, `not a` | `a && b`, `!a` |
| `nil`, `null` | `none` |
| `x.f(a)` | `f(x, a)` |
| `x.to_string()`, `.toString()`, `.to_str()`, `.string()` | `str(x)` |
| `x.length()`, `.size()`, `.count()` | `len(x)` |
| `xs.push_back(v)`, `xs.add(v)` | `append(xs, v)` |
| `m.contains_key(k)`, `m.has_key(k)` | `has(m, k)` |
| `s.includes(t)` | `contains(s, t)` |
| `Shape.Circle(1.0)`, `Shape.Dot` | `Circle(1.0)`, `Dot` |
| `V()` in an enum | `V` |

Since functions are values, `x.f(a)` can also call a function stored in field `f` of the struct in variable `x`, and only the checker knows which. The formatter settles each method call after reading the whole file: when `x` is a plain name and a struct of the file has a function-typed field `f`, the call stays `x.f(a)`; when `f` is a function of the file, a builtin or core function, or one of the foreign names below, or when `x` is not a plain name (the checker then never looks for a field), it becomes `f(x, a)`; otherwise it stays `x.f(a)`, since `x` may hold a struct with a function field declared in another file. The renames below apply to method syntax only, and not when the file defines a function of that name. A plain call such as `to_string(x)` is kept as written: whether it means `str` depends on the program. `Shape.` is dropped when `Shape` is an enum declared in the file, or when it is a capitalized, mixed-case name in front of a capitalized member; the checker decides this with types, which the formatter does not have.

The checker-level additions since (an int widening to float, byte list literals, fields left out of a struct literal, `sort(xs, before)`) change no rewrite: none of the rewrites above depends on them.

Kept as written because the meaning depends on types: `a or b` between booleans (it means `||`), `"n=" + n` (interpolation), `return f()` of a fallible call (`return f()?`), `xs.push(v)` (printed `push(xs, v)`; on a byte buffer `push` is the real function), and `append(xs, v)` as a statement, which the short specification itself uses.

## Tests

`compiler/tests.pxl` has 17 tests. They pass on both targets (`paxel test compiler/tests.pxl` and `paxel test --target linux compiler/tests.pxl`) with no leaked objects.

- every `.pxl` file under `std/`, `examples/`, `tests/` and `docs/` (found with `list_dir`) lexes and parses;
- for each of them, printing then parsing gives an equal tree (`==`) and the same number of nodes; formatting is idempotent; no comment is lost; canonical files come out unchanged (all but `tests/habits.pxl`, which tests foreign forms, `std/math.pxl`, which has two blank lines in a row, and the trial programs under `docs/`); the front end formats itself unchanged;
- foreign forms, the rename exception, function types and calls through fields, layout rules with comments inside lists and `${ }`, literal spelling, lexer details and node positions;
- 53 syntax errors, each compared with the exact output of the Rust compiler, including recovery over two items, and the limit of 10 errors;
- parsing and printing the prelude three times, and three failing parses, leave `live_objects()` unchanged;
- a timing of the prelude.

During development two checks were also run against the Rust compiler with throwaway scripts (not kept, since Paxel cannot start processes): 1500 random mutations of repository files (one to four bytes deleted, or a token inserted) gave the same syntax diagnostics from `paxel check` and from `compiler/fmt.pxl` in all 1500 cases; and for the 587 mutants that parsed, `paxel check` reported the same diagnostics (positions aside) before and after formatting, except 3 "did you mean" hints that differ between runs of the Rust checker itself (see below). After function types were added, the same check on 1200 new mutants (now also of `tests/functions.pxl`, `std/hash.pxl` and `std/regex.pxl`) gave 1200 identical syntax diagnostics, and all 473 mutants that parsed formatted idempotently with unchanged checker diagnostics. It found one bug, fixed since: a comment inside an argument's expression became that argument's trailing comment while the closing bracket stayed on the same line, which commented the bracket out.

## Measurements

On the development machine, averaged over 200 runs (`time_ms()` advances in steps of about 16 ms, so single runs read as 0):

| std/prelude.pxl, 23110 bytes, 1073 lines | Paxel front end | Rust stage 0 |
|---|---|---|
| lex | 1.1 ms (7658 tokens with comments) | 0.53 ms |
| lex and parse | 3.1 ms (4203 nodes) | 1.8 ms |
| print | 0.6 ms | |

The Rust numbers come from a small benchmark that includes the unmodified `src/lexer.rs` and `src/parser.rs`. The Paxel code is about 1.7 to 2 times as slow, which is better than the 3 to 10 times I expected from reference counting, bounds checks and a two-object-per-node tree; part of the gap closes because the Rust parser clones every token it consumes. Time grows linearly: the prelude repeated 20 times (470 KB) parses in 62 ms, and expressions nested 5000 parentheses deep parse and print correctly.

## Findings about the language

Ordered by how much they cost during this work.

1. **`append` to a list parameter is visible to the caller only while the list has spare capacity.** The statement `append(xs, v)` means `xs = append(xs, v)`. When `xs` is a parameter, the caller keeps its old list: it sees the new elements written in place up to the old capacity, and then nothing. No diagnostic.

   ```
   fn add(out []int, n int) {
   	for i in 0..n { append(out, i) }
   }
   test "t" {
   	xs := [0]
   	append(xs, 0)
   	add(xs, 1)
   	println(len(xs))    // 3
   	add(xs, 100)
   	println(len(xs))    // 4, not 103
   }
   ```

   Workaround: every growing list lives in a struct field (`PxtWalk`, the parser and printer state), since `append(s.items, v)` assigns the field.
2. **`fail` carries only a string.** A syntax error needs a position and a fix hint, so the parser stores them in its own state before each `fail` and rebuilds the diagnostic in the caller (`px_fail`, `err_line`, `err_col`, ...). Every fallible function must receive that state.
3. **Testing for one enum variant needs a full `match` with `else { }`.** There is no `if ItFn(f) := item.k { }`. Most of the 7 `else { }` arms and several helper functions exist only for this.
4. **Enum variant names are global and share the namespace with all imported files.** Every variant needs a prefix (`ExInt`, `StLet`, `ItFn`, ...), and the tests file sees every name of the four other files.
5. **A node cannot carry common data without a wrapper struct.** Expressions are `PxExpr { id, k PxEk }` so that every variant has an id; this doubles the allocations and adds `.k` to every match.
6. **`paxel check` needs `fn main()`.** `paxel check compiler/lexer.pxl` reports `E040 missing fn main()`, so a library file can only be checked through a test file or a program that imports it.
7. **The "did you mean" hint changes between runs.** `fn main() { sh() }` gives "did you mean `chr`?" or "did you mean `push`?" from one run of `paxel check` to the next: candidates at the same distance come from a hash map in random order.
8. **A failed `assert a == b` prints both values in full.** For two syntax trees that is over 20 KB on one line; a diff of the first difference would help.
9. **`time_ms()` has a resolution of about 16 ms** (`GetTickCount64`), too coarse to time anything under a few hundred milliseconds without loops.
10. **A variable declared from a byte stays a byte.** `v := s[i]` then `v = 300` is `E012 expected byte, got int`; it must be declared as `v := int(s[i])`.

What worked well: equality by content made the round-trip tests one line each, printing any value made debugging fast, the code compiled and ran correctly on the first attempt for the lexer, parser and printer, and memory was freed without any work.

## What remains for a self-hosted compiler

Front end:

- A comment in the middle of an expression that is not between list items (`a + // note` then `b` on the next line) moves to the end of the item or statement. Several comments inside one `${ }` end up after its expression.
- Whether `x.f(a)` calls a field of a struct declared in another file is only known to the checker; the formatter keeps method syntax in that case (see the canonical rules).
- The tree keeps start positions only; error messages that point at the end of a construct need end positions too.
- `describe` of a float literal reproduces Rust's value printing from the literal's digits, which is exact up to 15 significant digits.

Type checker (port of `src/check.rs`, about 1600 lines of Rust): scopes and slots, the type rules, struct and enum tables, the lowering of foreign forms that need types (`or` between booleans, `"n=" + n`, `return f()` of a fallible call, `push` on lists, `contains` on maps), builtin calls, the `E0xx` diagnostics with their hints, and the program's own versions of library names. It can use the node ids to report positions and keep its results (types, slots) in tables indexed by id, which keeps the tree free of mutable fields.

Code generator (port of `src/codegen.rs`, about 1700 lines): x86-64 machine code for every node, reference counting, the type table for freeing, and string data. It needs a byte buffer with little-endian writes of 8, 16, 32 and 64-bit values, which `[]byte` and `byte(x)` can express.

Executable writer (port of `src/pe.rs`, about 160 lines): PE headers, sections and the import table, written with `write_file(path, str(buf))`.

Driver (from `src/main.rs`): loading imports relative to the importing file, embedding `std/` (the self-hosted compiler can read the files next to it instead), generating the entry function for `run` and `test`, and starting the built program, which needs `CreateProcessA` through `extern`.

Then the bootstrap: stage 0 (Rust) builds the Paxel compiler (stage 1), stage 1 builds itself (stage 2), and stage 2 must build a byte-identical stage 3.
