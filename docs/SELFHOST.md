# The compiler in Lychee

The directory `compiler/` holds the compiler, written in Lychee, from the source text to the executable file. A release of it builds the next one. [HOW-IT-WORKS.md](HOW-IT-WORKS.md) shows the stages, [ARCHITECTURE.md](ARCHITECTURE.md) says which file to open for what, and [BACKEND.md](BACKEND.md) describes the way from the typed tree to machine code.

It was ported from a compiler in Rust, which built the releases up to 0.14. [PORT.md](PORT.md) is the record of that: what was compared, what was found in both, and what the port showed about the language.

```
lychee run tools/build.lych                      the compiler, to target/release/lychee
lychee test compiler/tests.lych                  tests of the front end (from the repository root)
lychee test compiler/check_tests.lych            of the checker; also ir_tests, opt_tests, pkg_tests,
                                                 lsp_tests, wasm_tests, rv_tests, layers_tests
lychee fmt compiler std tests                    puts the files in the canonical form below
lychee run tests/tools/fmt_check.lych            that `fmt` changes no program: spoils the layout of the
                                                 repository, formats it, and compares the executables
lychee dump|ir|opt|homes|code file.lych          print the typed tree, the lowered form, the optimized
                                                 form, that with the homes of registers, or with the code
python tests/tools/bootstrap.py --suite          the compiler builds itself, and then runs every test
lychee run tests/tools/compare_cli.lych          the commands answer as recorded; compare_lsp.lych for
                                                 the language server, fuzz_check.lych for broken programs
```

`ir` to `code` take `--test`, for the program that runs the file's tests. The standard library, the specification and the templates are inside the executable, so it works alone in any directory; `LYCHEE_STD` names a directory to read the library from instead.

## Building

`lychee run tools/build.lych` finds a lychee (`--seed`, `$LYCHEE_SEED`, the PATH, `target/release`), builds the first stage with it (`compiler/stage1.lych`), the compiler with that, and the compiler again with the result until two in a row are the same file, and puts that one at `target/release/lychee`, for `--target` windows, linux or both. The first compiler decides nothing about the last one, except that it has to understand the first stage. With `--download` it takes the release pinned in `tools/seed.json` and checks its SHA-256; without it nothing is downloaded.

What `compiler/stage1.lych` imports, directly or not, may use only what the release pinned in `tools/seed.json` has, of the language and of the library. Every other file of `compiler/` may use whatever the tree has, because the first stage carries the library of the tree and builds the rest. After a release, its version and the two sums of its `SHA256SUMS` go into `tools/seed.json`.

`release.yml` builds both executables in one job this way. Then each runs on its own system and writes both files again, which must be the same byte by byte. CI builds both on Windows and on Linux and compares them too.

The last commit with the compiler in Rust has the tag `last-rust`. From there a compiler can be built from nothing but a Rust toolchain, and then every version after it, one release at a time.

## The bootstrap

`tests/tools/bootstrap.py` builds lyc1 from `compiler/lyc.lych` with `target/release/lychee`, lyc2 with lyc1 and lyc3 with lyc2. The three are the same file, on Windows and on Linux, and lyc2 on either system writes the same compiler for the other. With `--suite` it then runs every test file of `tests/` and `compiler/` with lyc2 on both systems, and checks the other programs of the repository.

## Comparing with another version

`compare_ir.py`, `compare_cli.lych`, `compare_lsp.lych`, `fuzz_check.lych` and `bootstrap.py` take `--lyc PATH`, the compiler to test, and `--other PATH`, any other lychee. With the last release as the other one they show what changed since: which functions compile to other code, which messages and answers differ.

`--other recorded` compares with files instead, and `--record` writes them:

| File | What is in it |
|---|---|
| `tests/recorded/cli.txt` | 197 runs of the commands: exit code, output, the files written; packages, and a conversation with `mcp` |
| `tests/recorded/lsp.txt` | sessions with the language server, 1,137 answers, half-typed documents among them |
| `tests/recorded/broken.txt` | 448 broken programs that together give nearly every message, with their diagnostics |
| `tests/ir/*.ir`, `*.opt` | lowered and optimized functions, for `ir_tests.lych` (`compare_ir.py --record`) |
| `compiler/check_cases.lych` | erroneous programs, for `check_tests.lych` |

They are the same on Windows and Linux: paths, commits, sizes, the version and the words of the system are left out, and so is the text of the library and of the specification, which has other tests. They were checked with the compiler in Rust before it went. `upgrade` is not in them, because its failures are worded by curl, tar and PowerShell; `tests/install` tests it.

After a change of a message or an answer: `--record`, then read the diff.

## Names

The directories of `compiler/` are packages; [ARCHITECTURE.md](ARCHITECTURE.md#how-the-compiler-is-layered) lists them, and [PACKAGES.md](PACKAGES.md#the-compilers-own-files) says how the names lost their prefixes. The variants of enums keep one per enum: `Ty` types, `Ex` expressions, `St` statements, `El` else branches, `It` items, `Pt` string parts, `U` and `Us` the checker's input tree, `Te` and `Ts` the typed tree.

## Canonical form

`lychee fmt` prints this form with two exceptions, because it has no types and must not change a program: `x.f(a)` and `Shape.Dot` stay as they were written, and a struct or enum on one line stays on it. `syntax.px_print`, which the tests use, rewrites both.

The printer writes the canonical form of a tree. Printing a tree and parsing the text gives an equal tree, and formatting twice gives the same text as formatting once. The repository's own files in `std/`, `examples/` and `tests/` (except `tests/habits.lych`, which tests foreign forms) and the files of `compiler/` come out unchanged.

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
| `A, B { }` in a `match` | `A \| B { }` |

Since functions are values, `x.f(a)` can also call a function stored in field `f` of the struct in variable `x`, and only the checker knows which. The formatter settles each method call after reading the whole file: when `x` is a plain name and a struct of the file has a function-typed field `f`, the call stays `x.f(a)`; when `f` is a function of the file, a builtin or core function, or one of the foreign names below, or when `x` is not a plain name (the checker then never looks for a field), it becomes `f(x, a)`; otherwise it stays `x.f(a)`, since `x` may hold a struct with a function field declared in another file. The renames below apply to method syntax only, and not when the file defines a function of that name. A plain call such as `to_string(x)` is kept as written: whether it means `str` depends on the program. `Shape.` is dropped when `Shape` is an enum declared in the file, or when it is a capitalized, mixed-case name in front of a capitalized member; the checker decides this with types, which the formatter does not have.

The checker-level additions since (an int widening to float, byte list literals, fields left out of a struct literal, `sort(xs, before)`) change no rewrite: none of the rewrites above depends on them.

Kept as written because the meaning depends on types: `a or b` between booleans (it means `||`), `"n=" + n` (interpolation), `return f()` of a fallible call (`return f()?`), `xs.push(v)` (printed `push(xs, v)`; on a byte buffer `push` is the real function), and `append(xs, v)` as a statement, which the short specification itself uses.

## Files inside the compiler

The compiler carries `std/`, `SPEC.md`, `docs/REFERENCE.md`, `templates/` and `VERSION`. For that the language has one call more: `embed("path")`, the contents of a file as a `str` literal, read when the program is compiled and found relative to the source file ([REFERENCE.md](REFERENCE.md)). The other way was a script that writes these files as one Lychee source: over 1 MB of quoted text in the repository, which goes stale with every edit of the library unless something checks it. With `embed` the files stay as they are, the change is about 20 lines in the checker and none after them (the lowering sees a text like any other), and programs with a page, an image or a schema beside the source gain the same.

It gives a `str` because `bytes(...)` turns that into a list, and it takes only a plain text, so that what a program carries can be read off its source. It is not reserved: a program's own function named `embed` wins.

## The library as data

Reading and checking the library took more than half of a small build. So `compiler/load/library.dat`, an empty file in the repository, gets its contents when the compiler compiles itself (`load/prepare.lych`), and programs are loaded from them (`load/prepared.lych`):

- **What each file defines**: its functions with their types and places, and the text of the rest, such as structs and constants.
- **The checked bodies** of the functions whose check leaves nothing behind but types and instances of generic functions, about nine in ten (`check/ready.lych`, `check/ready_write.lych`). With each one stand the types and the instances that its check asks for, in order: reading a body asks for them again, so every number in the program is the same as after a check. The others, with function literals, threads or generic structs in them, and all generic functions, are read from their text, which the data has too.

One set of bodies is for Windows, one for Linux (ARM64 takes it as well) and one for WebAssembly; equal bodies are there once. The source of the library is kept in a shorter form (`load/squeeze.lych`), so the compiler grows by 8 %.

The source is read instead for a chip, with `LYCHEE_STD` and `LYCHEE_CHECK=all`, for a file that a mode changes (`load.changed`), and in the modes for profiles, recordings and C libraries. The language server uses the data too, and unpacks the source of a file only when a query asks for its text. `compiler/prepared_tests.lych` compares both ways, function by function, for the whole library.

**The data is never stale.** It comes from the parser and the checker of the compiler that runs, and is right only for a compiler with the same ones. It carries a fingerprint of `compiler/` `syntax`, `check`, `tree`, `load` and `paths`, and a compiler whose own differs from that of the sources it compiles puts only the fingerprint there. After a change there `tools/build.lych --quick` therefore gives a compiler that works and takes longer to start; the whole build, or `--quick` a second time, gives the data back. Making it takes a second in each build of the compiler.

## Loops that were compared already

Each loop that gets a form for vectors is run against the form as written (`proof`), which was a third of the time of a larger build. Most of these loops are in the library, and after the passes a function of the library is mostly the same to the instruction in every program. So `compiler/opt/known.dat`, empty in the repository too, gets the names of the comparisons that found nothing wrong when the compiler was built (`compiler/proved`): those of its own loops and those of the whole library, about 210, 16 bytes each.

- **A name is the start of the SHA-256 of all that a comparison reads** (`proof/form.lych`): both forms of the function and the loops, as bytes. A comparison works on what it reads back from these bytes and on nothing else, so the same name means the same answer. Numbers that only mean something in one program (places, messages, functions, static data) are counted anew in the order in which they come.
- **A loop without a name there is compared as before**: those of the program, and functions of the library that came out otherwise, for example because something else was copied into them.
- **A fingerprint of `proof` and `ir`** guards the table like that of the library above: after a change there the compiler gets an empty one, says so, and has it again after the next build. `known_from.dat` holds the fingerprint once more, and a table that does not begin with the same one counts as empty when a compiler starts to use it.
- `LYCHEE_OPT=+proof` compares every loop and does not look at the table.

A build of the compiler compiles the library once more for this, about half a second.

## The language server

Two hooks in the compiler serve `lychee lsp`, and both cost a normal build one test of a flag:

- **Going on after errors.** The parser notes a broken statement and continues at the next one of the same block (`recover`, `syntax.skip_stmt`), the lexer blanks out a line that does not lex (`syntax.fx_lex`), and the loader collects errors instead of stopping and takes the text of open documents (`load.Ide`).
- **Recording.** With `c.recording` the checker notes every declaration and every expression of the program, with how it was written, its type and what it refers to (`check/record.lych`). Functions stay as written: a generic function has the notes of its first instance, and a function literal those of its place.

| File | What it does |
|---|---|
| `server/lsp` | messages, documents, and the answers put together |
| `server/lsp_check` | one check of a document, which errors to show, and the tables for the queries |
| `server/lsp_names` | what the name at a place refers to |
| `server/lsp_refs` | definition, references, the places to rename |
| `server/lsp_show` | hover, labels of functions, diagnostics, outline |
| `server/lsp_complete` | completion and signature help |
| `server/lsp_text` | positions in UTF-16 units, addresses of files |
| `check/record` | what a check records |
| `server/json` | JSON for `lsp` and `mcp` |

The parse of every file is kept between two checks of a document and used again while its text is the same: after an edit only the edited file is lexed and parsed. Bodies of library functions are not checked, except for generic functions, whose errors belong to the call. A failure inside the server ends it, since a program in Lychee cannot catch its own; editors start it again.

## The interpreter

`LYCHEE_INTERP=1 lychee run` interprets the optimized form instead of making machine code, and `LYCHEE_INTERP=check` also checks every access to memory; [PLAYGROUND.md](PLAYGROUND.md) says what both are for.

| File | What it does |
|---|---|
| `interp/interp` | the memory at the start, the threads and their turns |
| `interp/code` | a function as a list of words: numbers of operations, registers, constants, places to jump to |
| `interp/run` | the loop that runs them |
| `interp/call` | calls, what the interpreter answers itself, runtime errors, traces |
| `interp/state` | threads, frames, memory |
| `interp/shadow`, `interp/check` | what each byte may be used for; the allocator of the checking mode and its reports |
| `interp/secret` | follows secrets |
| `interp/files`, `interp/host` | the system: files in memory, or the real one on Linux |
| `std/host` | words in a list of bytes, and system calls; hidden, and the only part that uses raw memory |

Registers of all frames of a thread stand in one list, operations with a constant on the right have a form of their own, and the look at the map takes eight bytes at once when they are plain memory. The number of a block stands in the unusable bytes in front of it, so finding a block is one look. What is known of it, for the reports, takes 24 bytes in one table, and each call stack that made or freed blocks is kept once: a suite can have four million blocks. The memory, its map and that table are lists that grow in place (`host_bytes`): addresses for all that they may become are set aside at the start. A list that grows by moving leaves copies behind that take as much as itself. Freed blocks of 64 KB and more give their pages back after they have waited.
