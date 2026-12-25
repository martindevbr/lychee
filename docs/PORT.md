# How the compiler was ported from Rust

Lychee had two compilers up to version 0.14: one in Rust, in `src/`, and the one in `compiler/`, written after it function by function. They were compared on every program of the repository and on many random ones, byte by byte, and then the one in Rust was removed. This is the record of the work, as it was written then: "the Rust compiler" and `src/` are the tree of the tag `last-rust`, `lyc` is the compiler in Lychee, and `lychee` the one in Rust. What is true of the compiler today is in [SELFHOST.md](SELFHOST.md).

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

## The commands

`compare_cli.lych` (then a script in Python) runs every command with both compilers in a directory made anew with the same path, and compares output, errors, exit code and the files left behind:

| Commands | Compared | Runs |
|---|---|---|
| `version`, `spec`, `summary`, `new`, `check`, `build`, `run`, `test`, usage | output, errors, exit code, files | 89 |
| `--json`, with every fix that is an edit | the same | 17 |
| `add`, `get` and builds with packages from local git repositories | the same, `lychee.mod`, `lychee.lock` and the cache included | 40 |
| `mcp` | 50 messages, byte by byte, and the files that `fix` changed | 1 |
| `upgrade`, refusals and failures | output, errors, exit code | 10 |

`tests/mcp/test_mcp.py` and the install tests, where `upgrade` replaces the running file with one from a local server, pass with `lyc` on both systems. `fuzz_check.lych --lyc` compares the diagnostics of broken programs, plain and as JSON.

What is written differently from the Rust code:

- `mcp` compiles in a process of its own, this executable again. In Rust a crash of the compiler is caught inside the server; a Lychee program cannot catch its own, and so the server goes on either way.
- The quick fixes (`fixes.lych`) need the tokens of a file and not a whole analysis of the program, so `--json` costs one more reading of the files with errors. The language server uses the same `fx_quick`.
- The loader and the commands share one reading of packages (`pkg.lych`).

Not compared: packages of github.com without git, which needs the network.

## The language server

What is done differently from `src/lsp.rs`:

- The parse of every file is kept between two checks of a document, and used again while its text is the same: after an edit only the edited file is lexed and parsed.
- Bodies of library functions are not checked, except for generic functions, whose errors belong to the call. The Rust server does the same now.
- Notes are found by place through a table instead of a walk over all of them.
- A failure inside the server ends it, since a program in Lychee cannot catch its own; editors start it again. `src/lsp.rs` catches the panic and answers "internal error". `compare_lsp.lych` has not met one yet.

`compare_lsp.lych` sends the same messages to both servers and compares every answer as text: diagnostics, hover, definition, references, rename, completion, signature help, outline and quick fixes, on the files as they are and after random edits, half of them typing and half damage. It found an error in the Rust server: completion showed every constant as `const ?`, and offered nothing after `NAME.`. It also offered constants of the library whose names start with `__`. Both are fixed on both sides.

A check after an edit, from the change to its diagnostics (`compare_lsp.lych --time`, median of 20, on a machine busy with other work):

| Document | `lychee lsp` | `lyc lsp` |
|---|---|---|
| `compiler/check.lych`, 5,337 lines, with 14 more files | 118 ms | 119 ms |
| `examples/app.lych`, with std/web and std/db | 34 ms | 3 ms |
| `examples/hello.lych` | 10 ms | 1 ms |

## Tests of the compiler in Rust

Every test of `cargo test` has one in Lychee:

| In Rust | In Lychee |
|---|---|
| `every_std_function_checks`, `unread_bodies_are_the_same`, `std_globals_have_one_owner` | `check_tests.lych`: "every function of the library checks", "bodies that are read later are the same", "every global of the library has one owner" |
| `raw_memory_stays_in_known_files`, `a_block_has_room_for_whole_words` | `tests/std_rules.lych` |
| the passes: overflow checks, divisions, strength reduction, constants, copies, reference counts, inlining, addresses, dead results, loops, choices without a jump | `opt_tests.lych`, a test each |
| `rotation_of_32_bits_folds_like_the_machine`, `magic_numbers_divide_like_the_machine` | `ir_tests.lych`: "arithmetic on constants" |
| the register allocator, two tests | `opt_tests.lych`: "a value across a call ...", "values that live at the same time ..." |
| `manifest_and_lock_round_trip`, `which_imports_are_packages`, `packages_from_local_repositories`, `sums_and_versions` | `pkg_tests.lych` |
| `sha256_known_values`, `sha256_vectors` | `tests/hash.lych` |
| `utf16_columns`, `uris`, `call_context` | `lsp_tests.lych` |
| `json_round_trip` | `tests/json.lych` |
| `json_diagnostics_carry_edits` | `tests/recorded/cli.txt`, which `compare_cli.lych` checks, and `tests/mcp` |
| `every_template_has_its_files` | the CI step that makes, checks and tests a project of each template, and `compare_cli.lych` |

## The interpreter

The interpreter came last. Compared on Linux with the one in Rust, in the checking mode: every suite of `tests/` with `ir_tests` and `lsp_tests` gives the same output, to the letter, in 288 seconds instead of 397; the 55 programs of `memory_check.lych` and `constant_time.lych`, each with three settings of the optimizer, give the same report but for addresses. In plain mode the suites that need no network give the same output in nine tenths of the time.
