# Self-hosting Lychee: the compiler in Lychee

The directory `compiler/` holds a Lychee compiler written in Lychee, from the source text to the executable file: lexer, syntax tree, parser, printer, a formatter, the loader, the type checker, the lowering to the intermediate form, the optimizer, the register allocator, the emitter of machine code and the writers of Windows and Linux executables. It builds programs, and itself. It also builds WebAssembly, which the Rust compiler does not. It accepts exactly the language of the Rust compiler in `src/` (stage 0), reports the same syntax and type errors with the same text and positions, prints any file back in one canonical form, produces the same typed program, and writes the same executable files, byte by byte. It has the commands of `lychee` as well, all but the language server; see [What remains](#what-remains).

```
lychee test compiler/tests.lych                 front end tests (from the repository root)
lychee test compiler/check_tests.lych           checker tests
lychee test compiler/ir_tests.lych              back end tests
lychee test compiler/opt_tests.lych             one pass at a time, and the register allocator
lychee test compiler/pkg_tests.lych             packages, from git repositories made on the spot
lychee test compiler/lsp_tests.lych             language server tests
lychee run compiler/fmt.lych file.lych           print the formatted file, or the errors and exit code 1
lychee build compiler/lyc.lych -o lyc.exe        build the compiler; then, as with lychee:
lyc build file.lych -o out                       compile to an executable
lyc run file.lych args                           compile and run
lyc test file.lych                               compile and run the test blocks
lyc check file.lych                              print ok, or the diagnostics and exit code 1
lyc dump|ir|opt|homes|code file.lych             print the typed tree, the lowered form, the optimized
                                                 form, that with the homes of registers, or with the code
python tests/tools/compare_ir.py                 compare forms and files with the Rust compiler
lyc summary|new|add|get|mcp|upgrade|spec|version  as the commands of lychee
python tests/tools/compare_cli.py                compare those commands with the Rust compiler
lyc lsp                                          the language server
python tests/tools/compare_lsp.py                compare its answers with those of the Rust one
python tests/tools/bootstrap.py --suite          lyc builds itself, and then runs the test suite
```

`lyc` takes `--target windows|linux|wasm|esp32c3` right after the command, and for `ir` to `code` `--test`, for the program that runs the file's tests. It runs on both systems and builds for both from either. `LYCHEE_OPT`, `LYCHEE_OVF` and `LYCHEE_TIME` work as in the Rust compiler. The standard library, the specification and the templates are inside the executable, so it works alone in any directory; `LYCHEE_STD` names a directory to read the library from instead. Like `lychee check`, it writes diagnostics to standard error and `ok` to standard output.

## Files

| File | Lines | Contents |
|---|---|---|
| `compiler/lexer.lych` | 450 | source text to tokens, `PxDiag` and its text form |
| `compiler/ast.lych` | 262 | the syntax tree |
| `compiler/parser.lych` | 1498 | tokens to tree, syntax errors, error recovery |
| `compiler/printer.lych` | 539 | tree to canonical source |
| `compiler/fmt.lych` | 27 | the formatter program |
| `compiler/tests.lych` | 392 | front end tests |
| `compiler/tast.lych` | 524 | type table, typed tree, its text form |
| `compiler/check.lych` | 5245 | conversion to the Rust tree shape, name resolution, type checking, sugar to plain calls |
| `compiler/load.lych` | 541 | loader: prelude, system layer, imports, entry function |
| `compiler/ir.lych` | 345 | the intermediate form: instructions, what they read and write, text form |
| `compiler/borrow.lych` | 433 | which references need no count of their own |
| `compiler/lower.lych` | 2264 | typed tree to intermediate form |
| `compiler/opt.lych` | 2260 | the passes over the intermediate form |
| `compiler/regalloc.lych` | 488 | liveness, intervals, linear scan |
| `compiler/back.lych` | 121 | the order of the back end, and which functions are kept |
| `compiler/x64.lych` | 2154 | machine code: encoding, emitter, type table, stack trace table |
| `compiler/crypto_code.lych` | 339 | machine code of the crypto primitives, written by `src/stubs/gen.py` |
| `compiler/pe.lych` | 231 | Windows executables |
| `compiler/elf.lych` | 98 | Linux executables |
| `compiler/target.lych` | 125 | what each system has: its layer, what it lacks |
| `compiler/wasm.lych`, `wasm_*.lych` | 2,130 | WebAssembly modules ([BACKEND.md](BACKEND.md#webassembly)), which the Rust compiler does not make |
| `compiler/wasm_tests.lych` | 226 | tests of those, which need node |
| `compiler/lyc_wasm.lych` | 48 | writes a module with its loader and runs it in node |
| `compiler/rv.lych`, `rv_*.lych` | 3,680 | RISC-V code for the ESP32-C3 and its simulator ([BACKEND.md](BACKEND.md#risc-v-for-chips)), which the Rust compiler does not have |
| `compiler/lyc_chip.lych` | 60 | writes the image or ELF file, or runs it in the simulator |
| `compiler/playground.lych` | 75 | the compiler of the playground, itself built as WebAssembly |
| `compiler/std_files.lych` | 34 | the standard library inside the compiler |
| `compiler/paths.lych` | 156 | paths, directories, the encoding of text |
| `compiler/pkg.lych` | 595 | packages: lychee.mod, lychee.lock, the cache, `add` and `get` |
| `compiler/fixes.lych` | 259 | fixes as edits, `--json` diagnostics |
| `compiler/summary.lych` | 231 | `summary` |
| `compiler/new.lych` | 79 | `new` |
| `compiler/mcp.lych` | 384 | `mcp` |
| `compiler/check_record.lych` | 254 | what a check records for the language server |
| `compiler/json.lych` | 59 | JSON for `mcp` and `lsp` |
| `compiler/lsp.lych` | 384 | the language server: messages and documents |
| `compiler/lsp_check.lych` | 222 | one check of a document |
| `compiler/lsp_names.lych` | 488 | what a name refers to |
| `compiler/lsp_refs.lych` | 170 | definition, references |
| `compiler/lsp_show.lych` | 383 | hover, labels, outline |
| `compiler/lsp_complete.lych` | 492 | completion, signature help |
| `compiler/lsp_text.lych` | 163 | positions, addresses of files |
| `compiler/lsp_tests.lych` | 95 | language server tests |
| `compiler/upgrade.lych` | 185 | `upgrade` |
| `compiler/lyc.lych` | 459 | the command line |
| `compiler/check_tests.lych` | 176 | checker tests |
| `compiler/ir_tests.lych` | 296 | back end tests, with the cases in `tests/ir/` |
| `compiler/check_cases.lych` | 689 | erroneous programs and the Rust compiler's output for them |

All names share one namespace with the standard library and with each other, so functions start with `px_` (`pxt_`, `ckt_` and `irt_` in the tests, `cv_` `ck_` `tt_` `te_` `ts_` `ld_` `lyc_` in the checker files, `ir_`, `bw_`, `lw_`, `op_`, `ra_`, `bk_`, `xm_`, `xe_`, `pe_` and `el_` in the back end, `pk_`, `fx_`, `sm_`, `nw_`, `mc_` and `up_` in the commands), types with `Px`, `Ir`, `Lw`, `Op`, `Ra`, `Bk`, `Xm` or `Pe`, constants with `TK_`, `PX_`, `TY_`, `TYK_`, `LD_`, `IR_`, `CC_`, `IB_`, `IU_`, `IS_`, `LW_`, `LI_`, `LF_`, `LS_`, `OP_`, `RA_`, `XM_`, `XF_`, `XS_`, `XT_`, `XC_`, `PE_` or `EL_`, and enum variants with a prefix per enum: `Ty` types, `Ex` expressions, `St` statements, `El` else branches, `It` items, `Pt` string parts, `U` and `Us` the checker's input tree, `Te` and `Ts` the typed tree.

## Lexer

`px_lex(src, file)` returns the tokens and at most one diagnostic. It follows `src/lexer.rs` byte for byte: the same keywords and symbols, longest symbol first, numbers with `0x` and `_`, character literals as integers, escapes, `${ }` interpolation lexed recursively with the right line and column, and the same messages.

The statement rule is the Rust one: at a line break, a `TK_NL` token is emitted when the last token can end a statement (a literal, a name, `return break continue none true false`, or `) ] } ? ! ++ --`) and the line break is not inside `( )` or `[ ]` of the current brace context. Each `{` opens a new context.

Differences from the Rust lexer, all for the formatter:

- Comments are `TK_COMMENT` tokens. A comment does not count as the last token for the statement rule, so the rule is unchanged. `own_line` tells whether the comment starts its line.
- Every token has `blank`: an empty line separates it from the previous token.
- Number and character literals keep their spelling in `text` beside the value. A string token keeps each literal piece exactly as written (escapes, including `\xNN`, not decoded); escapes are still checked.
- Every token has `end_line`, which differs from `line` for a string that spans lines, so the parser can tell which items of a list start a line.

## Syntax tree

`ast.lych` defines enums and structs. The tree is the canonical program: foreign spellings are rewritten while parsing, so `let x = 1` and `x := 1` give equal trees. It also holds what only a formatter needs: literals as written, the parentheses that were written (`ExParen`), comments and blank lines (`lead` and `trail` on statements, items, arms, fields and variants; `open` and `tail` on blocks), whether a block was written on one line, and for each list, call, parameter list and struct literal a `PxItems` record: which items start a line, the comments above and after each item, and whether the closing bracket starts a line. A call written with method syntax has `method` set when it calls a function stored in a field. Function types are `TyFn`, and the comments inside `${ }` are kept with the expression.

Positions are not stored in the nodes. Each expression, statement, arm and item has an `id`, an index into the position table `PxIds` of the parse. Ids are given in post-order, when a node is finished. This keeps `==` usable for comparing trees: a file and its formatted text give equal trees even though every column changed, while the table still gives a later type checker the position of every node. When a rewrite drops a node the user wrote (the enum name in `Shape.Dot`, parentheses around a method receiver, the name expression on the left of `:=`), `px_drop` removes its id, so the ids match those of the canonical text.

No node refers to its parent and there are no cycles, so reference counting frees a whole parse. A test checks this with `live_objects()`.

## Parser

`px_parse(src, file)` returns a `PxParsed`: file name, tree, position table and diagnostics. It mirrors `src/parser.rs` function by function (`item`, `func`, `ty`, `block`, `stmt`, `if_stmt`, `match_stmt`, `for_stmt`, `expr`, `bin`, `unary`, `postfix`, `index`, `args`, `primary`), with the same precedence levels, the same `no_struct` rule for `if`, `while`, `for` and `match` headers, the same messages and fix hints, and the same recovery: after an error, skip to the next `fn struct enum const import extern test` in column 1, and stop after 10 errors. A diagnostic prints as `file:line:col E001 message | fix: hint`.

Errors are values. Lychee's `fail` carries only a string, so a parse function that fails first records the position, message and hint in the parser state (`px_fail`) and then fails with the message; `px_parse` turns the recorded fields into a `PxDiag`.

The parser works on tokens without comments. Moving to the next token moves the comments in front of it to a pending list. Before a statement, item, arm, field or variant, the pending comments become its `lead` lines (with `""` for a blank line). After it, a pending comment that does not start its line becomes its `trail`. Before a closing brace or the end of the file they become the `tail`.

## Canonical form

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

Since functions are values, `x.f(a)` can also call a function stored in field `f` of the struct in variable `x`, and only the checker knows which. The formatter settles each method call after reading the whole file: when `x` is a plain name and a struct of the file has a function-typed field `f`, the call stays `x.f(a)`; when `f` is a function of the file, a builtin or core function, or one of the foreign names below, or when `x` is not a plain name (the checker then never looks for a field), it becomes `f(x, a)`; otherwise it stays `x.f(a)`, since `x` may hold a struct with a function field declared in another file. The renames below apply to method syntax only, and not when the file defines a function of that name. A plain call such as `to_string(x)` is kept as written: whether it means `str` depends on the program. `Shape.` is dropped when `Shape` is an enum declared in the file, or when it is a capitalized, mixed-case name in front of a capitalized member; the checker decides this with types, which the formatter does not have.

The checker-level additions since (an int widening to float, byte list literals, fields left out of a struct literal, `sort(xs, before)`) change no rewrite: none of the rewrites above depends on them.

Kept as written because the meaning depends on types: `a or b` between booleans (it means `||`), `"n=" + n` (interpolation), `return f()` of a fallible call (`return f()?`), `xs.push(v)` (printed `push(xs, v)`; on a byte buffer `push` is the real function), and `append(xs, v)` as a statement, which the short specification itself uses.

## Tests

`compiler/tests.lych` has 17 tests. They pass on both targets (`lychee test compiler/tests.lych` and `lychee test --target linux compiler/tests.lych`) with no leaked objects.

- every `.lych` file under `std/`, `examples/`, `tests/` and `docs/` (found with `list_dir`) lexes and parses;
- for each of them, printing then parsing gives an equal tree (`==`) and the same number of nodes; formatting is idempotent; no comment is lost; canonical files come out unchanged (all but `tests/habits.lych`, which tests foreign forms, `std/math.lych`, which has two blank lines in a row, and the trial programs under `docs/`); the front end formats itself unchanged;
- foreign forms, the rename exception, function types and calls through fields, layout rules with comments inside lists and `${ }`, literal spelling, lexer details and node positions;
- 66 syntax errors, each compared with the exact output of the Rust compiler, including recovery over two items, and the limit of 10 errors;
- parsing and printing the prelude three times, and three failing parses, leave `live_objects()` unchanged;
- a timing of the prelude.

During development two checks were also run against the Rust compiler with throwaway scripts (not kept, since Lychee cannot start processes): 1500 random mutations of repository files (one to four bytes deleted, or a token inserted) gave the same syntax diagnostics from `lychee check` and from `compiler/fmt.lych` in all 1500 cases; and for the 587 mutants that parsed, `lychee check` reported the same diagnostics (positions aside) before and after formatting, except 3 "did you mean" hints that differ between runs of the Rust checker itself (see below). After function types were added, the same check on 1200 new mutants (now also of `tests/functions.lych`, `std/hash.lych` and `std/regex.lych`) gave 1200 identical syntax diagnostics, and all 473 mutants that parsed formatted idempotently with unchanged checker diagnostics. It found one bug, fixed since: a comment inside an argument's expression became that argument's trailing comment while the closing bracket stayed on the same line, which commented the bracket out.

## Type checker

`px_load(path, mode, std_dir)` (load.lych) builds the program as `src/main.rs` does, and `px_check(prog)` (check.lych) checks it as `src/check.rs` does. The checker is a function-by-function port: the same passes in the same order, the same messages, fix hints and positions, the same limit of 20 diagnostics (and the same exception to it), the same lowering.

### Loader

The files of a program are, in order: `std/prelude`, `std/os_windows` (or `std/os_linux`), the main file, each import when first met, and `<entry>`. An import is loaded before the rest of the importing file, so its functions come first. Standard modules come from inside the compiler (`px_std_source`), or from `std_dir` when it is not empty; any other import is joined to the importing file's directory with a backslash, as Rust's `Path::join` does on Windows, which shows in the message of an import that cannot be read. Files are told apart by a lexical key (lower case, `.` and `..` resolved) where Rust uses `canonicalize`. The standard files and the entry are trusted: they may use globals and the `__` intrinsics, and their function names become library names. A program's own function with a library name is renamed with a trailing `'`, so that its files call its version and the library keeps the original. Test blocks become `__test_0`, `__test_1`, and so on. The entry function is generated as Lychee source for check, build and test modes, with the same E040 errors.

### From the parser's tree to the checker's

The tree of parser.lych is the canonical program, but the checker needs the program as the Rust parser builds it, because some rewrites depend on types. So each function body is first converted (the `cv_` functions) to a small untyped tree, `PxU` and `PxUS`, in the shape of `src/ast.rs` before checking:

- parentheses are not nodes, and a minus before a number literal is folded into it;
- `x += v` and `x++` become `x = x + v` with the binary node at the statement's position, so that, as in Rust, the target is checked twice;
- `if v := opt` becomes an `IfLet`, `else if` a nested statement, and of several `else` arms of a `match` only the last is kept;
- method syntax is restored from the parser notes. The parser now records, by node id, every call written as `x.name(a)` with the name as written, every `E.name(a)` whose enum name it dropped, and every `E.Dot` it read as `Dot`, with the position of the dropped name (`PxNote` in ast.lych, `notes` in `PxParsed`). The tree and the formatter are unchanged.

String escapes are decoded here. Float literals stay decimal text (`TeFloat(str)`) so that the code generator can convert them exactly, which `parse_float` does not.

### Types and the typed tree

Types are interned in a table (`PxTypes`): every type is an int, the eleven base types have fixed ids (`TY_INT` to `TY_ERR`), and lists, optionals, maps, function types and named types are added on first use under a text key. Comparing types is comparing ints, which keeps `==` on enums (a runtime walk) out of the hot paths.

The typed tree (`PxTE`, `PxTS`, `PxTFunc`, `PxTProg` in tast.lych) holds what `src/check.rs` leaves for `src/lower.rs`: every expression with its type and position (packed as `line << 24 | col`; a function knows its file), locals as slots, globals as indexes, fields and variants with their index, and only lowered forms: `__concat` (and `__concat3`, `__concat4`), `__streq`, `__strcmp`, `__eq` and `__show` with type descriptors and the definitions string, `__map_new`, `__map_get`, `__map_set`, `__map_slot` for `m[k] or d`, `__map_keys` for map loops, `__append1/8/r`, `__remove1/8/r` and their statement forms `__put1/8/r`, `__del1/8/r`, `__pushs`, the layouts that `spawn` and `send` copy by (`TeLayouts`), `__substr`, `__subslice(r)`, `__mk`, `__i2f`, `__f2i`, `__list_has`, `__sort_by`, `__trap`, assertions as `if !cond { fail ... }` with the compared values, `return f()` of a fallible call as `return f()?`, method calls as calls or as calls through a field, foreign names mapped to builtins, struct literals with their default fields, enum literals as tag and payload, enums without payload compared by tag, function values, and `DataPtr` for `ptr` parameters of `extern` functions. Each function carries its slot count, slot types and assigned slots. `px_dump_func` prints a function in a stable text form, one statement per line, each expression as `(head children):type`.

Checker state holds no parent pointers: scopes are a list of maps from name to slot, the cycle check keeps its edges in three int lists, and struct and enum definitions are lists reached through maps by name.

### What is verified and how

`compiler/check_tests.lych` has 8 tests; they pass with no leaked objects.

- Every `.lych` file under `examples/`, `tests/`, `docs/` and `compiler/` (63 files, found with `list_dir`) checks clean, as with `lychee check`.
- The 14 files of `std/`, checked as user files, give exactly the diagnostics of `lychee check` (they use `__` names and globals, which only trusted files may).
- 253 erroneous programs give exactly the output of `lychee check`, recorded once in `check_cases.lych`. They cover every diagnostic code of `src/check.rs` and of the loader (E002 E010 E011 E012 E013 E014 E015 E016 E017 E018 E019 E020 E021 E022 E023 E024 E030 E040 E050), every fix hint, the limit of 20 diagnostics, the foreign forms whose meaning depends on types, and the fixes listed below.
- The typed tree of a small program is compared with its expected text.
- Checking `compiler/parser.lych` with its imports twice, and a failing check, leave `live_objects()` unchanged.

During development a throwaway script also compared `lyc check` with `lychee check` on mutants of repository files (lines deleted, duplicated or swapped; tokens deleted, duplicated, swapped, or replaced by other names, literals, keywords and foreign forms; one to three mutations each). Two runs gave 18,944 mutants; of the 5,004 that parsed, 1,251 of the second run had type errors, and all 5,004 gave the same output from both checkers. The 13,940 mutants with syntax errors also gave the same diagnostics. No difference was left to fix. After the fixes above, a third run on both fixed checkers gave 9,472 mutants; all 2,508 that parsed (1,546 with type errors) and all 6,964 with syntax errors gave the same output.

Checking `compiler/parser.lych` with the prelude, the system layer and its imports (about 3,700 lines), averaged over 20 runs of each executable: `lychee check` takes 60 ms and `lyc check` (built by stage 0) 71 ms, of which about 40 ms is starting the process (`lychee version` takes 41 ms). The checking itself is then about 20 ms in Rust and 30 ms in Lychee, 1.5 times as slow. Inside one process, the checker tests time 44 ms per check of the same file.

### Checker findings, fixed in both checkers

The port first reproduced these behaviors of `src/check.rs`; they are now fixed in `src/check.rs`, `src/parser.rs` and the Lychee port alike, with a case each in `check_cases.lych` and the runtime behavior in `tests/checks.lych`:

1. `assert f == g` on function values reported `E012 cannot convert fn(int) int to str` twice. Function values compare but have no text form, so the assertion message now leaves out their values.
2. The target of a compound assignment, and the list of a statement-form `append`, `remove` or `push`, are checked twice, so `q += 1` gave the same E010 two times. A diagnostic with the same position, code and message as an earlier one is now dropped.
3. Messages showed the internal `'` of a program's own version of a library function (`function 'trim'' must return ...`, `the error of 'parse_int'' is not handled`, signatures, argument names, "did you mean" hints). The `'` is now removed wherever a function name is printed.
4. An int did not widen to float in `append(floats, 1)`, in the default of `g() or 1` with `g() !float`, in `contains(floats, 1)`, or as the value that ends a `catch` block of a float call. These now use the same rule as assignments, arguments, returns, list and struct literals, variant payloads and `m[k] or 1`.
5. A `match` with two `else` arms kept only the last and never checked the first. The parser now rejects the second: `E001 a match has only one `else` arm | fix: merge the two `else` blocks into one`.
6. The "field is set twice" error was not counted against the limit of 20 diagnostics; it now is.
7. Left as it is: the text of `cannot read file` comes from the operating system, in its language; the loader writes the English text.

### Differences that remain

- Two import paths that name the same file through a link, or in a way the lexical key does not catch, are told apart by Rust's `canonicalize` and not by the loader.

### Function literals and generics

Both were added to the Rust compiler and to this front end at the same time. The tree gains `ExLambda(PxLambda)`, `TyGen` for `Pair[int, str]`, type parameters on functions, structs and enums, and explicit type arguments on struct literals; the printer writes `|x|` and `(x) =>` as `x => ...`. The checker follows `src/check.rs` function by function: a frame per function literal with its captures (`PxFrame`, `ck_resolve_in`), the expected type of the next expression (`c.expect`), arguments that wait for it (`ck_deferrable`), generic definitions kept as patterns over the type table, where a type parameter is a named type that `ck_subst_with` replaces and `TYK_GEN` and `TYK_VAR` stand for `Name[A, B]` before instantiation and for a parameter not inferred yet, and instances checked after the plain functions in the order of their first call. The typed tree gains `TeClosure`, and the lifted literals, the instances and the environment structs are appended to the program.

66 checker cases and 13 syntax errors with the new syntax were added, all recorded from `lychee check`. A throwaway differential script ran the same 66 programs through `lyc check` before they were recorded; they agreed after two fixes, one of an old difference that only showed now (a statement `push(s, v)` that calls a program's own `push` was read as a list change).

## Lowering

`lw_new(prog)` (lower.lych) collects what is known about the whole program, `lw_func(cx, i)` lowers one function, and `lw_program(cx)` all that the program reaches. It is a port of `src/lower.rs` as of commit 5e98a59, function by function and in the same order, so a later change there has one place here: `lower::stmt` is `lw_stmt`, `lower::call` is `lw_call`, `alone_slots` is `lw_alone_slots`, and so on. The long arms of the Rust `match` for `for`, `return`, `match`, assignments, lists, `catch` and `m[k] or d` are functions of their own.

### The form

`ir.lych` holds the instructions of `src/ir.rs` in another shape, chosen for the passes that will change them in place:

- An instruction is one `IrInst` struct of ints: `op`, `sub`, the register written `d`, the operands `a`, `b`, `c`, two more numbers `x`, `y`, and `args` for calls. The comment at each `IR_` constant says what its fields mean. An enum with a payload per instruction would read more like the Rust code, but payloads cannot be assigned, so each pass would have to build new objects.
- An operand is one int. A constant stands for itself, and register `n` is `(0x7FF5A5A5 << 32) + n`, a range of NaN bit patterns that no computation gives. As an enum every operand would be an allocation. A program can write such a number as an int literal; `lw_const` then adds it up from two others. That is the one case where the output differs from the Rust compiler's on purpose. Every pass that computes a constant asks `ir_is_reg` about it in the same way and leaves the operation as it is when it looks like a register.
- The fields an instruction does not use are 0, so every register in `a`, `b`, `c` or `args` is read, whatever the instruction.
- Conditions, operations and sizes are `CC_`, `IB_`, `IU_` and `IS_` constants.

### Differences in how, not in what

- `LwCx.index` gives the index of a function or, below -1, the number of an intrinsic, and `LwCx.flags` has a bit for each list of names in the Rust code (`mutator`, `only_reads`, `private`, ...). A call looks its name up once instead of comparing it with up to 30 texts.
- Whether a type is counted and whether it is a text or byte list are tables by type id.
- Functions return one value, so `lw_eval_ref` leaves its flag in `l.fresh` and `lw_call` the address in `l.addr`.
- `alone_slots` in Rust collects the addresses of the expressions that may mention a local. Lychee has no identity of objects, so `lw_alone_slots` counts: every mention of a local adds 1, every allowed one takes 1 back, and a local is alone when its sum is 0. A `return` takes back all that is inside it.
- `lw_walk` is one generic walk over the tree; the functions given to it are compiled into a copy of the walk each, so it costs no calls through values.

### What is verified and how

See [What is verified in the back end](#what-is-verified-in-the-back-end).

The comparison found where the checker had fallen behind `src/check.rs`, which no diagnostic shows. All of it is fixed:

- `append`, `remove` and `push` as statements were still assignments of the returned list, not the statement forms, and the lists they change were not left out of the cycle check;
- the layouts given to `spawn`, `send`, `recv` and `http_serve` were plain texts, so the type ids would have been missing;
- the generated entry function did not call `__os_guard`;
- `println` of several values and assertion messages were joined with `__concat3` and `__concat4`, where the Rust checker joins two at a time. The longer joins would be the better code; both checkers should change together.

1,200 mutants of repository files gave the same diagnostics from both checkers after these changes.

## Optimizer and register allocator

`opt.lych` ports `src/opt.rs` as of commit 5e98a59 and `regalloc.lych` ports `src/regalloc.rs` as of 18dc063: the same passes in the same order, with the same orders inside them wherever they decide the result (the order of blocks and of definitions, the first match in a list, the limits on work). `back.lych` is the part of `generate` in `src/x64.rs` around them: which functions have machine code of their own, `exit_releases`, and which functions are still reached after inlining. `op_propagate` is `opt::propagate`, `op_less` is `Ranges::below`, `op_at` is `Ranges::at`, and so on; [BACKEND.md](BACKEND.md) describes what each pass does.

What is written differently:

- Passes change the `IrInst` objects in place. `op_inline` is the only one that copies instructions, since a callee keeps its own body.
- `reuse` keeps what it knows as a list of the instructions themselves: an instruction whose register still holds its result is its own key.
- Copies of registers inside a block (`op_propagate`) are found by register number instead of by a search through a list.
- Rust computes the exact bounds of `+ - *` in 128 bits. `op_bounds` keeps the low 64 bits of each bound and whether it lies below, inside or above the 64-bit range, which is all that is asked.
- A register's writes are numbers in one list, `block << 32 | index + 1`, with the start of each register's part in another.
- The range search has a budget and a depth limit, and what it has found stays known, so its answers depend on the order of the questions. `op_result`, `op_narrowed` and `op_less` ask in exactly the order of the Rust code.
- A home is an int: a machine register, `RA_XMM + n` or `RA_STACK + n`.

## Machine code and files

`x64.lych` ports `src/x64.rs`, `pe.lych` ports `src/pe.rs` and `elf.lych` ports `src/elf.rs`, all as of 5e62773. `xm_generate` gives the code, the data and the places to fill in, which `pe_build` or `el_build` turn into the bytes of the file. The names again follow the Rust code: `Asm::rm` is `xm_rm`, `Emit::cmp` is `xe_cmp`, `Emit::early_return` is `xe_early_return`.

What is written differently:

- An opcode is an int, `0x0FAF` for two bytes. A memory operand in registers and the place of an operand are fields of the emitter (`e.base`, `e.idx`, `e.scale`, `e.disp`; `e.kind`, `e.val`), valid until the next one is asked for.
- What both passes over a function need (counts of reads and writes, jumps into each block, loop heads) is computed once, in `xm_info`.
- The primitives that are machine code are written in hexadecimal. Those of std/crypto come from `src/stubs/gen.py`, which writes `src/stubs/crypto.rs` and `compiler/crypto_code.lych` from the same bytes.
- `lyc run` and `lyc test` start the program with `run` and its `RunOptions`.

## The bootstrap

`tests/tools/bootstrap.py` builds lyc1 from `compiler/lyc.lych` with `lychee`, lyc2 with lyc1 and lyc3 with lyc2. The three are the same file, on Windows and on Linux, and lyc2 on either system writes the same compiler for the other. With `--suite` it then runs every test file of `tests/` and `compiler/` with lyc2 on both systems (41 files; 444 tests pass on each, with no leaked objects) and checks 91 other programs, which give the output and exit code of `lychee check`. CI runs the bootstrap on both systems.

## What is verified in the back end

`LYCHEE_IR='*' LYCHEE_IR_ONLY=lowered lychee build file.lych` prints the lowered form in the Rust compiler and stops; `optimized` prints the optimized form, and `homes` that and the homes. `tests/tools/compare_ir.py` compares `lyc ir` and `lyc homes` with them, byte by byte, for every file of `docs/bench`, `examples`, `tests`, `tests/ir` and `compiler`, as a program and as a test program. Since machine code was added it also compares the files that `lyc build` and `lychee build` write, and for test programs the files that `test` would run (`LYCHEE_EXE=file` makes both write that program instead of running it). Everything is identical (a function counts once lowered and, when it is kept, once optimized):

| Programs | Functions compared |
|---|---|
| the files above, for Windows | 22,909 |
| the same for Linux (`--target linux`) | 23,617 |
| the same with each pass off, all passes off, and three combinations (`--opt each`), for Windows | 352,008 |
| the same for Linux, optimized form and homes | 151,695 |
| 1,500 random programs of `fuzz_loops`, `fuzz_floats`, `fuzz_refs` and `difftest` (`--fuzz 250`) | 304,118 |
| 150 more with every setting of `--opt each`, optimized form and homes | 194,179 |

| Executable files | Files compared |
|---|---|
| 79 programs and test programs of the folders above, for Windows and for Linux | 158 |
| the same with the 16 settings of `--opt each`, for both | 2,528 |
| the same with `LYCHEE_OVF=0` and `LYCHEE_OVF=log`, for Windows | 158 |
| random programs: 360 for Windows, 240 for Linux, 72 with every setting | 1,752 |

So are the programs under `docs/problems`, `docs/tokens`, `docs/trials`, `site` and `templates`, all files with `LYCHEE_OVF=0` and `LYCHEE_OVF=log`, and generated programs whose `main` has up to 3,000 statements, where the range search runs out of its budget.

`compiler/ir_tests.lych` needs no Python: it compares the functions of `tests/ir/*.lych` with `tests/ir/*.ir` (lowered) and `*.opt` (optimized, with homes), recorded from the Rust compiler by `compare_ir.py --record`. Static objects are numbered there by their first use in the function, because their real numbers change with every edit of the prelude. Record again when the Rust back end changes, or a function of the prelude that is inlined in these cases. The other tests cover the helpers of `ir.lych`, arithmetic on constants, the numbers for division by multiplication, constants that look like registers, and that the whole back end leaves no objects behind.

### Time

`LYCHEE_TIME=1` prints the time of each step in both compilers. Median of 25 runs, fastest in brackets, in ms:

| | Lowering, Rust | Lychee | Optimizer, Rust | Lychee | Registers, Rust | Lychee |
|---|---|---|---|---|---|---|
| `compiler/lyc.lych` | 24.5 (22.1) | 19 (17) | 35.3 (33.2) | 37 (36) | 7.3 (6.8) | 11 (10) |
| `examples/app.lych` | 10.7 (8.8) | 8 (6) | 11.6 (10.8) | 12 (11) | 2.3 (2.2) | 3 (2) |
| `examples/hello.lych` | 1.3 (1.2) | 1 (1) | 0.9 (0.9) | 1 (0) | 0.2 (0.2) | 0 (0) |
| one function of 3,000 statements | 9.7 (9.1) | 11 (9) | 64.5 (63.1) | 91 (88) | 40.9 (39.9) | 32 (31) |

Lychee's clock counts whole milliseconds. The Lychee code keeps up because it looks names up once, walks each loop body once in the lowering where `src/lower.rs` walks it twice, clones no types, and allocates nothing for operands.

Whole commands from start to end on an idle machine (Windows, `bootstrap.py --time`): median of 15 runs in ms, fastest in brackets, and the most memory held at once:

| | lychee (Rust) | | lyc | |
|---|---|---|---|---|
| `version`, which is starting the process | 6.9 (6.3) | 4 MB | 5.1 (4.6) | 3 MB |
| `build examples/hello.lych` | 15.6 (14.6) | 7 MB | 13.6 (13.2) | 7 MB |
| `build examples/app.lych` | 80.8 (77.4) | 22 MB | 81.8 (78.9) | 23 MB |
| `build compiler/lyc.lych`, 28,000 lines with the library | 385.6 (376.5) | 74 MB | 353.4 (343.6) | 86 MB |
| `check compiler/lyc.lych` | 210.8 (207.3) | 52 MB | 159.3 (152.8) | 60 MB |
| size of the compiler | 4.36 MB | | 2.55 MB | |

As an everyday compiler `lyc` is as fast as the Rust build, a little faster where checking dominates, with a sixth more memory on the largest program. `run` and `test` take 50 ms and more on Windows in both, which is the system looking at the new executable.

## Measurements of the front end

On the development machine, averaged over 200 runs (`time_ms()` advances in steps of about 16 ms, so single runs read as 0):

| std/prelude.lych, 23110 bytes, 1073 lines | Lychee front end | Rust stage 0 |
|---|---|---|
| lex | 1.1 ms (7658 tokens with comments) | 0.53 ms |
| lex and parse | 3.1 ms (4203 nodes) | 1.8 ms |
| print | 0.6 ms | |

The Rust numbers come from a small benchmark that includes the unmodified `src/lexer.rs` and `src/parser.rs`. The Lychee code is about 1.7 to 2 times as slow, which is better than the 3 to 10 times I expected from reference counting, bounds checks and a two-object-per-node tree; part of the gap closes because the Rust parser clones every token it consumes. Time grows linearly: the prelude repeated 20 times (470 KB) parses in 62 ms, and expressions nested 5000 parentheses deep parse and print correctly.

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
6. **`lychee check` needed `fn main()`.** Fixed since: a file without `main` now checks.
7. **The "did you mean" hint changed between runs.** Fixed since: candidates at the same distance are now ordered by name.
8. **A failed `assert a == b` prints both values in full.** For two syntax trees that is over 20 KB on one line; a diff of the first difference would help.
9. **`time_ms()` has a resolution of about 16 ms** (`GetTickCount64`), too coarse to time anything under a few hundred milliseconds without loops.
10. **A variable declared from a byte stays a byte.** `v := s[i]` then `v = 300` is `E012 expected byte, got int`; it must be declared as `v := int(s[i])`.

The checker port added these, also by cost:

11. **The canonical tree had dropped what the checker needs.** Method syntax, `Shape.Circle(x)`, parentheses and `x += v` mean different things to the Rust checker depending on types, but the parser had already rewritten them for the formatter. The parser now records notes by node id, and a conversion pass rebuilds the Rust tree shape before checking: about 300 lines that exist only for this.
12. **`?int` is not allowed.** Every lookup that may fail returns -1 (`ck_lookup`, `te_local`, `te_base_local`), and the reader must remember which ints are sentinels.
13. **`==` on enums is a runtime walk over type descriptors.** Comparing types structurally in the checker's hot paths would have been slow, so types are interned as ints in a table, which every type operation must receive.
14. **Messages that contain `${x}` must escape it as `\${x}`.** Several Rust fix hints show interpolation; a missed backslash compiles and interpolates silently, or fails to lex when the braces hold quotes.
15. **A program could not write to standard error through the library.** `lyc` called Windows functions for it. Fixed since: `print_err(text)` in std/fs.

The lowering added these:

16. **Enum payloads cannot be assigned, and every payload is an allocation.** Instructions and operands are flat ints for that reason, and the reader has to look up what `x` and `y` mean.
17. **One result per function.** Two results that belong together become fields of the state (`l.fresh`, `l.addr`) that must be read before the next call.
18. **Objects have no identity.** "Is this the same expression?" cannot be asked; it needs an id in the node or another method, as in `lw_alone_slots`.
19. **There are no groups of constants.** The 109 constants of `ir.lych` and `lower.lych` are one line each with numbers written by hand, and nothing reports a number used twice.
20. **The bits of a float are only in `std/math`,** which brings 1,000 lines into every compile for `float_bits`.
21. **An element cannot be called:** with `fs []fn(int) int`, `fs[1](4)` is `E001 expected ')', found '('`. It needs `h := fs[1]` first.
22. **`or` groups to the left:** `f() or g() or 4` with fallible `f` and `g` reports that the error of `g` is not handled and that the left side is an int. It needs `f() or (g() or 4)`; the fix hint does not say so.

The optimizer and the register allocator added these:

23. **The smallest int cannot be written in decimal:** `const M = -9223372036854775808` is `E001 integer literal does not fit in 64 bits`. `0x8000000000000000` works, and nothing says so.
24. **`n[f(x)] += 1` is an error** (E019) also when `f` only computes. It needs a variable for the index.
25. **No unsigned arithmetic:** unsigned comparison, division and shift, and the high half of a product, are functions of ten lines each (`op_below`, `op_udiv`, `op_shr`, `op_mulh`). The machine has an instruction for each of them.
26. **`make([][]T, n)` is an error** for lists of lists. The message gives the way out, `[]?[]T`, which costs an `if v := xs[i]` at each use.

The emitter and the driver added these:

27. **A constant cannot name another:** `const XM_S0 = RA_R10` is E016.
28. **A program is started only through the shell** (`start`, `run`). `lyc run` has to quote arguments for `cmd.exe` and for `sh`, and there is no way to set an environment variable for the program or to set the permission bits of a file but a shell command. Fixed since: `run` takes a list and `RunOptions`, and there is `chmod` in std/fs.
29. **A program cannot ask which system it runs on.** `lyc` looks for a drive letter in `exe_path()`. Fixed since: `os_name()`.
30. **Errors of the system are lost:** `write_file` fails with `cannot create x`, without the reason that the Rust compiler prints. Fixed since: `last_error()` in std/fs.

What worked well: equality by content made the round-trip tests one line each, printing any value made debugging fast, the code compiled and ran correctly on the first attempt for the lexer, parser and printer, and memory was freed without any work. The checker, a line-by-line port, type-checked on its first `lychee check` and matched the Rust output on all repository files and all 182 erroneous programs on its first test run.

## Files inside the compiler

The compiler carries `std/`, `SPEC.md`, `docs/REFERENCE.md`, `templates/` and `Cargo.toml` (for the version). For that the language has one call more, in both compilers: `embed("path")`, the contents of a file as a `str` literal, read when the program is compiled and found relative to the source file ([REFERENCE.md](REFERENCE.md)). The other way was a script that writes these files as one Lychee source: over 1 MB of quoted text in the repository, which goes stale with every edit of the library unless something checks it. With `embed` the files stay as they are, the change is about 20 lines in each checker and none after them (the lowering sees a text like any other), and programs with a page, an image or a schema beside the source gain the same.

It gives a `str` because `bytes(...)` turns that into a list, and it takes only a plain text, so that what a program carries can be read off its source. It is not reserved: a program's own function named `embed` wins.

## The commands

`compare_cli.py` runs every command with both compilers in a directory made anew with the same path, and compares output, errors, exit code and the files left behind:

| Commands | Compared | Runs |
|---|---|---|
| `version`, `spec`, `summary`, `new`, `check`, `build`, `run`, `test`, usage | output, errors, exit code, files | 89 |
| `--json`, with every fix that is an edit | the same | 17 |
| `add`, `get` and builds with packages from local git repositories | the same, `lychee.mod`, `lychee.lock` and the cache included | 40 |
| `mcp` | 50 messages, byte by byte, and the files that `fix` changed | 1 |
| `upgrade`, refusals and failures | output, errors, exit code | 10 |

`tests/mcp/test_mcp.py` and the install tests, where `upgrade` replaces the running file with one from a local server, pass with `lyc` on both systems. `fuzz_check.py --lyc` compares the diagnostics of broken programs, plain and as JSON.

What is written differently from the Rust code:

- `mcp` compiles in a process of its own, this executable again. In Rust a crash of the compiler is caught inside the server; a Lychee program cannot catch its own, and so the server goes on either way.
- The quick fixes (`fixes.lych`) need the tokens of a file and not a whole analysis of the program, so `--json` costs one more reading of the files with errors. The language server uses the same `fx_quick`.
- The loader and the commands share one reading of packages (`pkg.lych`).

Not compared: packages of github.com without git, which needs the network.

## The language server

`lyc lsp` answers as `lychee lsp` does. Two hooks in the compiler serve it, and both cost a normal build one test of a flag:

- **Going on after errors.** The parser notes a broken statement and continues at the next one of the same block (`recover`, `px_skip_stmt`), the lexer blanks out a line that does not lex (`fx_lex`), and the loader collects errors instead of stopping and takes the text of open documents (`LdIde`).
- **Recording.** With `c.recording` the checker notes every declaration and every expression of the program, with how it was written, its type and what it refers to (`check_record.lych`). Functions stay as written: a generic function has the notes of its first instance, and a function literal those of its place.

| File | What it does |
|---|---|
| `lsp` | messages, documents, and the answers put together |
| `lsp_check` | one check of a document, which errors to show, and the tables for the queries |
| `lsp_names` | what the name at a place refers to |
| `lsp_refs` | definition, references, the places to rename |
| `lsp_show` | hover, labels of functions, diagnostics, outline |
| `lsp_complete` | completion and signature help |
| `lsp_text` | positions in UTF-16 units, addresses of files |
| `check_record` | what a check records |
| `json` | JSON for `lsp` and `mcp` |

What is done differently from `src/lsp.rs`:

- The parse of every file is kept between two checks of a document, and used again while its text is the same: after an edit only the edited file is lexed and parsed.
- Bodies of library functions are not checked, except for generic functions, whose errors belong to the call. The Rust server does the same now.
- Notes are found by place through a table instead of a walk over all of them.
- A failure inside the server ends it, since a program in Lychee cannot catch its own; editors start it again. `src/lsp.rs` catches the panic and answers "internal error". `compare_lsp.py` has not met one yet.

`compare_lsp.py` sends the same messages to both servers and compares every answer as text: diagnostics, hover, definition, references, rename, completion, signature help, outline and quick fixes, on the files as they are and after random edits, half of them typing and half damage. It found an error in the Rust server: completion showed every constant as `const ?`, and offered nothing after `NAME.`. It also offered constants of the library whose names start with `__`. Both are fixed on both sides.

A check after an edit, from the change to its diagnostics (`compare_lsp.py --time`, median of 20, on a machine busy with other work):

| Document | `lychee lsp` | `lyc lsp` |
|---|---|---|
| `compiler/check.lych`, 5,337 lines, with 14 more files | 118 ms | 119 ms |
| `examples/app.lych`, with std/web and std/db | 34 ms | 3 ms |
| `examples/hello.lych` | 10 ms | 1 ms |

## What remains

The compiler and its commands are complete. `src/` has only the interpreter beyond them, which the playground runs. This is what in the repository still needs Rust, `cargo` or a file of `src/`:

| What | Why | What takes its place |
|---|---|---|
| `release.yml` | builds both released executables with `cargo` (static C runtime, musl) | `lyc` builds both, from either system |
| `ci.yml` | builds `target/release/lychee` in both jobs; `cargo test` | a seed: a released `lychee` that builds `compiler/lyc.lych` |
| `pages.yml`, `site/build.py` | `src/interp.rs`, built for `wasm32-wasip1`, runs the playground programs with threads; the others are compiled by `lyc` in the page | threads in the WebAssembly target, or no such programs in the playground |
| CI steps with `LYCHEE_INTERP=1`, `tests/tools/fuzz_floats.py` | the interpreter is the second opinion on native code | `LYCHEE_OPT=0` against the full optimizer, as `fuzz_loops.py` does; recorded results for floats |
| `compare_ir.py`, `compare_cli.py`, `compare_lsp.py`, `bootstrap.py`, `fuzz_check.py --lyc` | the Rust compiler is the other side of the comparison unless told otherwise | nothing: `--other` takes any lychee, or `recorded` |
| `record_std_checks.py`, `add_check_case.py` | record what `target/release/lychee` says | nothing: `lyc` there gives the same |
| the other tools of `tests/tools/`, `docs/bench/compare.py`, `docs/bench/linalg.py`, `docs/problems/run.py`, `docs/trials/sessions/run.py`, the tests of `tests/lsp`, `tests/mcp`, `tests/install` and `editors/vscode` | only the path `target/release/lychee` as the default | nothing: `tools/build.py` puts `lyc` there |
| `src/stubs/gen.py` | uses `rustc` as an assembler, only when the machine code of the primitives changes, and writes `src/stubs/crypto.rs` too | another assembler (`gcc`, `clang`) or bytes written by `compiler/x64.lych`; move it to `tools/` |
| `Cargo.toml` | holds the version: read by `compiler/paths.lych`, `site/build.py` and `release.yml` | a file `VERSION` |
| `tools/restructure.py` | edits the lists in `src/main.rs` | it is needed once, before `src/` goes |
| `INSTALL.md`, `LINUX.md`, `PLAYGROUND.md`, `BACKEND.md`, `ARCHITECTURE.md`, `HOW-IT-WORKS.md`, `README.md`, `AGENTS.md`, `editors/README.md`, the page of `site/build.py` that lists the files of `src/`, and comments that say "a port of src/x.rs" | text | rewritten to name `compiler/` |

`docs/charts`, `docs/tokens`, `install.sh` and `install.ps1` need none of it. The programs in Rust under `docs/bench` are the other side of measurements and stay.

Every test of `cargo test` has a counterpart in Lychee: `every_std_function_checks`, `unread_bodies_are_the_same` and `std_globals_have_one_owner` in `check_tests.lych`, packages and the versions of `upgrade` in `pkg_tests.lych`, the passes and the register allocator in `opt_tests.lych`, constants and divisions in `ir_tests.lych`, positions, addresses and calls around a cursor in `lsp_tests.lych`, JSON in `tests/json.lych`, SHA-256 in `tests/hash.lych`, the edits of `--json` in `tests/mcp`, the templates in the CI step that builds them.

### Comparing without the Rust compiler

`compare_ir.py`, `compare_cli.py`, `compare_lsp.py`, `fuzz_check.py` and `bootstrap.py` take `--lyc PATH`, the compiler to test, and `--other PATH`, any other lychee. With the last release as the other one they show what changed since: which functions compile to other code, which messages and answers differ.

`--other recorded` compares with files instead, and `--record` writes them:

| File | What is in it |
|---|---|
| `tests/recorded/cli.txt` | 197 runs of the commands: exit code, output, the files written; packages, and a conversation with `mcp` |
| `tests/recorded/lsp.txt` | sessions with the language server, 1,137 answers, half-typed documents among them |
| `tests/recorded/broken.txt` | 448 broken programs that together give nearly every message, with their diagnostics |
| `tests/ir/*.ir`, `*.opt` | lowered and optimized functions, for `ir_tests.lych` (`compare_ir.py --record`) |
| `compiler/check_cases.lych` | erroneous programs, for `check_tests.lych` |

They are the same on Windows and Linux: paths, commits, sizes, the version and the words of the system are left out, and so is the text of the library and of the specification, which has other tests. Recorded with `lyc`, they were checked with the Rust compiler. `upgrade` is not in them, because its failures are worded by curl, tar and PowerShell; `tests/install` tests it.

After a change of a message or an answer: `--record`, then read the diff.

### Building without Rust

`python tools/build.py` finds a lychee (`--seed`, `$LYCHEE_SEED`, the PATH, `target/release`), builds the compiler with it, builds it again with the result until two in a row are the same file, and puts that one at `target/release/lychee`, for `--target` windows, linux or both. `cargo build --release` puts the Rust one back. It downloads nothing unless `--download` is given, which takes the release pinned in `tools/seed.json` and checks its SHA-256; none is pinned yet, and that way was only tried with a server on the same machine.

### The order

Each step leaves the repository whole, and `src/` stays until the last one.

1. **Done: the tests of `cargo test` in Lychee.** Splitting the long files (`tools/restructure.py`) is left, and better done while the Rust compiler can still confirm it.
2. **Done: what the comparisons know is recorded** in `tests/recorded/`, and any two versions can be compared; see below.
3. **Done: `tools/build.py`** builds the compiler from a seed, and CI runs it beside the Rust build. 0.13.0 cannot be a seed, since it has neither `embed` nor `run` with a list: the first one is the next release.
4. **A release made with `lyc`**, still with `src/` in the tree: `release.yml` builds both executables in one job, and the bootstrap proves that they are those that the Rust compiler would have built. This release is the first seed. From here on the compiler may use only what the pinned seed understands; a new feature of the language waits for the next release before `compiler/` uses it.
5. **CI from the seed**: the build script in both jobs, without `cargo`, the `LYCHEE_INTERP` steps replaced; the version moves to `VERSION`; `gen.py` moves to `tools/` with another assembler.
6. **The playground**: only its programs with threads still use `src/interp.rs`; decide between threads in the WebAssembly target and leaving them out.
7. **Delete `src/`, `Cargo.toml`, `Cargo.lock` and `.cargo/`**, and rewrite the documents. The commit before it gets a tag: it can always build a compiler from nothing but Rust.

What is lost with it: a build from source without a compiler that somebody else built (step 7's tag keeps that way open, one version at a time), and the second implementation that has found errors in both.

Smaller differences:

- A comment in the middle of an expression that is not between list items (`a + // note` then `b` on the next line) moves to the end of the item or statement. Several comments inside one `${ }` end up after its expression.
- Whether `x.f(a)` calls a field of a struct declared in another file is only known to the checker; the formatter keeps method syntax in that case (see the canonical rules).
- `describe` of a float literal reproduces Rust's value printing from the literal's digits, which is exact up to 15 significant digits.
