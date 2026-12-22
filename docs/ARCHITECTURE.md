# Map of the repository

Which file to open for what. Read this page and then only the files it names: every file of code is made to be read alone.

## Directories

| Directory | What is in it |
|---|---|
| `compiler/` | the compiler written in Lychee; it builds itself and will replace the one in `src/` |
| `src/` | the compiler in Rust, the one released until now. It will be deleted: it is not being reorganized |
| `std/` | the standard library, in Lychee. Both compilers carry it inside |
| `tests/` | one test file per subject, run with `lychee test`; `tests/tools/` compares the two compilers and fuzzes them; `tests/lsp`, `tests/mcp`, `tests/install` test those commands |
| `docs/` | one document per subject; `docs/bench`, `docs/tokens`, `docs/problems` and `docs/trials` hold the programs that the measurements ran |
| `site/`, `editors/`, `templates/`, `examples/` | the website, the editor extensions, the projects of `lychee new`, example programs |
| `SPEC.md`, `docs/REFERENCE.md` | what `lychee spec` and `lychee spec full` print: both are part of the compiler |

## What to open for a change

| Change | Files |
|---|---|
| a library function | its file in `std/` (table below), the test of the module in `tests/`, its page in `docs/modules/`, one line in `SPEC.md` when models need it |
| syntax | `compiler/lexer`, `compiler/parser*`, `compiler/ast`, `compiler/printer`; `src/lexer.rs`, `src/parser.rs` |
| a rule of the type checker, a message, a builtin | the `compiler/check*` file of that kind of code, `src/check.rs`; then add a case with `tests/tools/add_check_case.py` |
| the code that comes out | `compiler/lower*`, `compiler/opt*`, `compiler/regalloc`, `compiler/x64*`; `src/lower.rs`, `src/opt.rs`, `src/regalloc.rs`, `src/x64.rs`; [BACKEND.md](BACKEND.md) |
| what a system has or lacks, WebAssembly | `compiler/target`, `compiler/wasm*`, `std/os_wasm*`; [WASM.md](WASM.md). `src/` does not have it |
| microcontrollers | `compiler/rv*`, `std/os_chip*`, `std/chip`; [BACKEND.md](BACKEND.md#risc-v-for-chips) and [EMBEDDED.md](EMBEDDED.md). `src/` does not have it |
| the executable file | `compiler/pe`, `compiler/elf`; `src/pe.rs`, `src/elf.rs` |
| a command | `compiler/lyc`; `src/main.rs`, `src/pkg.rs`, `src/lsp.rs`, `src/mcp.rs` |
| imports, packages, which names a file sees | `compiler/load*`; `src/main.rs`, `src/scope.rs`, `src/pkg.rs` |

The two compilers must write the same bytes and the same messages, so a change to one is a change to both, in functions with matching names (`ck_binary` and `fn binary`, `lw_match` and the case of `match` in `src/lower.rs`).

## How the compiler is layered

```
lyc -> load -> parser -> lexer          text to tokens to syntax tree (ast)
         |
       check -> tast                    names and types; sugar becomes calls of the library
         |
       lower -> ir                      typed tree to intermediate form, with reference counts
         |
       back -> opt, regalloc            passes, then a register for every value
         |
       x64 -> pe, elf                   machine code, then the file
       wasm -> wasm_func -> wasm_inst   or a WebAssembly module, only in this compiler
       rv -> rv_range, rv_select, rv_alloc, rv_emit   or the flash image of a chip, only in this compiler
```

- A stage reads what the stage before it left (`ast`, `tast`, `ir`) and calls no function of a later one.
- `stage.lych` is the entry of a stage: import that one. `stage_part.lych` is a part: it is about one responsibility, its first line says which, and it imports the files whose names it uses, so its imports are its dependencies. Parts of one stage may import each other in a circle, as expressions and statements do.
- Every function of a stage starts with its prefix: `px_` front end, `ck_` checker, `te_` `ts_` `tt_` typed tree, `ld_` loader, `lw_` lowering, `op_` passes, `ra_` registers, `xm_` `xe_` machine code, `wm_` `wx_` `wc_` `wl_` WebAssembly, `rv_` `rr_` `rs_` `ra_bin` `rl_` `ru_` `rt_` `re_` RISC-V, `rd_` `rm_` its simulator, `tg_` targets. A search for `fn ck_binary` finds the one definition.

## How the library is layered

- Every program starts with the files of the prelude and those of the system layer of its target (`std/os_windows*`, `std/os_linux*`, `std/os_wasm*` or `std/os_chip*`, which define the same `__os_` functions). Only the `__os_` functions talk to the system.
- `std/module.lych` is what programs import. `std/module_part.lych` is a part of it that no program imports: `lychee summary std/module` shows both together.
- All files of the library share one set of names. Names that start with `__` cannot be used by programs, and they carry the prefix of their module (`__http_`, `__db_`), because nothing else keeps them apart.
- A program pays only for what it uses: at each build the bodies of library functions are skipped, and only those that the program reaches are parsed, checked and compiled. So the length and the number of the files of `std/` do not slow programs down, and an error in a function that nobody calls stays hidden: `LYCHEE_CHECK=all lychee check file.lych` checks everything, and so does `cargo test`.
- That skipping needs the canonical form: `fn` in column 1, `{` at the end of its line, and the closing `}` in column 1.

## Rules for new files

1. **At most 600 lines in a file of `compiler/` and `std/`**, which is 4,000 to 7,000 tokens. That is one reading of a file by an agent at a price that is small beside the rest of a task, and it is still room for a whole responsibility. `python tools/repo_map.py --check` fails above it.
2. Split by responsibility, never at a line count: a file is right when its first line can say what it is for without "and also". A function that only one part uses stays in that part.
3. The first comment line says what the file is for. The table below is made of those lines: run `python tools/repo_map.py` after adding, removing or renaming a file, or an item of `docs/todo/`.
4. A new file of `std/` goes into the lists in `src/main.rs` (`STD`, `HIDDEN`, `PRELUDE`, `OS_WINDOWS`, `OS_LINUX`) in `compiler/std_files.lych`, and in `compiler/load.lych` (`ld_std_modules`, `ld_std_hidden`, `ld_base`); a file of a system layer into `compiler/target.lych`. A file that only WebAssembly or chip programs use is not in `src/main.rs`. One that uses raw memory also goes into `RAW` (the test `raw_memory_stays_in_known_files` in `src/main.rs`) and into [SECURITY-REVIEW.md](SECURITY-REVIEW.md).
5. In `compiler/`, a name that starts with `_` is private to its file. Leave the underscore out of what another part needs.
6. A document is about one subject. When a section is read for other reasons than the rest, it is a file of its own, and the document keeps a link: `MODULES.md`, `MEASUREMENTS.md`, `RESEARCH.md` and `TODO.md` are lists of such files.

Files that are long on purpose:

- `compiler/check_cases.lych` is a table of erroneous programs and their messages, appended to by a script. Nobody reads it: search it, or run `add_check_case.py`.
- `compiler/crypto_code.lych` is written by `src/stubs/gen.py`.
- `docs/REFERENCE.md` is one text because `lychee spec full` prints it.
- Test files and the tools in `tests/tools/` are independent blocks: find the one block by its name. Cutting them would only add programs to compile.

## Files

<!-- map: written by tools/repo_map.py -->

| `compiler/` | Lines | What it is |
|---|---|---|
| ast | 270 | Syntax tree of a Lychee file, as built by parser.lych and printed by printer.lych |
| back | 150 | From the lowered program to the homes of its registers: the part of `generate` in src/x64.rs that comes before machine code |
| borrow | 430 | Which references need no count of their own, a port of src/borrow.rs |
| check | 440 | Name resolution and type checking, a port of src/check.rs |
| check_assign | 200 | Checks assignments and the forms that change a value in place |
| check_call | 520 | Checks calls: the builtins, methods of other languages, and plain functions |
| check_cases | 700 | Erroneous programs for check_tests.lych, each checked as t.lych, and the standard modules checked as user files |
| check_expr | 440 | Checks expressions: names, literals, indexing, error handling |
| check_generic | 490 | Checks function literals and calls of generic functions, variants and structs |
| check_json | 460 | Calls with type arguments written, and the JSON and database conversions made for each type |
| check_match | 210 | Checks `match` and `assert`, with the text that a failed assert shows |
| check_names | 330 | Which definition a name means in a file, private names, and `did you mean` |
| check_ops | 290 | Checks `make`, fields, struct literals and operators |
| check_record | 250 | What a check records for the language server: every local declaration, every checked expression with its type and what its name refers to, and the types of ... |
| check_scope | 330 | Locals: scopes and slots, what function literals capture, and which values end up inside others |
| check_state | 330 | What the checker works on: the program before checking, the state of the checker, and errors |
| check_stmt | 400 | Checks statements: blocks, conditions and loops, and which of them end a function |
| check_tests | 270 | Tests of the type checker written in Lychee |
| check_tree | 310 | The parser's tree to the untyped tree that the checker reads, in the shape of the Rust parser's |
| check_types | 510 | Types as written to types of the table, and generic types: substitution, instances, unification |
| check_values | 380 | Typed nodes, and conversions between types |
| crypto_code | 340 | Written by src/stubs/gen.py; do not edit |
| elf | 100 | Writes a static Linux x86-64 executable (ELF64) directly, without a linker: a port of src/elf.rs |
| fixes | 260 | The fix of a diagnostic as changes to the text, where it is mechanical, and diagnostics as JSON |
| fmt | 30 | Formats a Lychee file: lychee run compiler/fmt.lych file.lych Prints the canonical source, which also rewrites the accepted foreign forms (`let`, `->`, ... |
| ir | 360 | The intermediate form between the typed tree and machine code, a port of src/ir.rs |
| ir_tests | 300 | Tests of the back end written in Lychee, from the lowering to the executable files |
| json | 60 | Reading and building the JSON messages of `mcp` and `lsp` |
| lexer | 500 | Source text to tokens, following src/lexer.rs |
| load | 520 | The loader, following src/main.rs: it reads the main file, the prelude, the operating system layer and every import, and combines them into one program with ... |
| load_names | 210 | The names each file sees, following src/scope.rs: private names, clashes, `import as` |
| lower | 150 | Typed tree to intermediate form, a port of src/lower.rs, function by function |
| lower_call | 320 | Lowers calls and intrinsics |
| lower_emit | 270 | Writes blocks and instructions, and the reference counting of values |
| lower_expr | 420 | Lowers expressions |
| lower_facts | 360 | Facts about the program that the lowering needs: reachable functions, what each may change, slots that own their value |
| lower_keep | 150 | References that a function may borrow, because something else keeps them alive |
| lower_state | 220 | What the lowering works on: constants, the state of a function, static objects |
| lower_stmt | 420 | Lowers statements |
| lsp | 380 | The language server: `lychee lsp` speaks the Language Server Protocol 3.17 on standard input and output |
| lsp_check | 220 | Part of lsp: one check of a document with everything it imports, and the tables that the queries read |
| lsp_complete | 490 | Part of lsp: what can be written at a cursor: completion, and the help on the call around it |
| lsp_names | 490 | Part of lsp: what the name at a place of the source refers to, from the notes of the checker and, where it left none, from the tokens around the name |
| lsp_refs | 170 | Part of lsp: where a symbol is defined and every place it is written, for "go to definition", "find references" and "rename" |
| lsp_show | 380 | Part of lsp: a symbol as text: the labels of functions, the page of a hover, the diagnostics and the outline of a document |
| lsp_tests | 100 | Tests of the language server written in Lychee: positions, parsing that goes on after errors, what the checker records, and the answers about a small document |
| lsp_text | 160 | Part of lsp: positions, ranges and addresses of files as the protocol writes them |
| lyc | 530 | The Lychee compiler written in Lychee |
| lyc_chip | 50 | What `build`, `run` and `test` do with a program for a chip: an image or an ELF file, and the simulator |
| lyc_wasm | 40 | What `build`, `run` and `test` do with a WebAssembly module: it is written with its loader and runs in node |
| mcp | 360 | `mcp`: the compiler as a Model Context Protocol server on stdin and stdout, one JSON-RPC message per line |
| new | 80 | `new <template> <dir>`: writes a working project from a template inside the compiler |
| opt | 240 | Passes over the intermediate form, a port of src/opt.rs, pass by pass and in the same order |
| opt_flow | 180 | Pass: control flow cleanup; and changes to lists of instructions |
| opt_fold | 410 | Passes: constants and copies, and dead code |
| opt_inline | 110 | Pass: inlining |
| opt_ranges | 230 | Pass: overflow and bounds checks that the values prove unnecessary |
| opt_rc | 90 | Pass: reference counts that cancel out |
| opt_reuse | 380 | Passes: values already at hand, and work moved out of loops |
| opt_strength | 320 | Passes: strength reduction, address folding and local rewrites |
| opt_tests | 230 | Tests of the passes over the intermediate form and of the register allocator, one at a time on instructions written by hand |
| opt_values | 390 | Which values a register may hold at a place: what its writes allow, narrowed by the tests on the way |
| parser | 460 | Tokens to syntax tree, following src/parser.rs: the same language, the same error messages and fix hints |
| parser_expr | 450 | Parser of expressions and calls |
| parser_literal | 140 | Parser of the literals of structs and functions, and of the tokens that tell them apart |
| parser_stmt | 290 | Parser of statements and blocks |
| parser_tokens | 280 | What the parser is made of: reading tokens, layout of bracketed items, node ids and comments |
| paths | 170 | Paths, directories and the encoding of text, for the parts of the compiler that read and write files |
| pe | 230 | Writes a Windows x86-64 executable (PE32+) directly, without a linker: a port of src/pe.rs |
| pkg | 590 | Packages: libraries kept in git repositories |
| pkg_tests | 150 | Tests of packages and of the versions that `upgrade` compares |
| playground | 70 | The compiler of the playground on the website: checks main.lych and writes it as main.wasm |
| printer | 540 | Syntax tree back to canonical Lychee source |
| regalloc | 490 | Register allocation by linear scan over live intervals, a port of src/regalloc.rs |
| rv | 340 | RISC-V (RV32IMC) for chips without an operating system: from the lowered program to the image for the flash memory |
| rv_alloc | 210 | Machine registers of RISC-V for the values of a function, by linear scan as in regalloc.lych |
| rv_arith | 450 | Arithmetic and comparisons of 64-bit values with RISC-V instructions of 32 bits |
| rv_decode | 220 | Decodes instructions of RV32IMC, for the simulator |
| rv_elf | 80 | The ELF file of a chip image, for debuggers, disassemblers and tools that write flash memory |
| rv_emit | 380 | Machine code of one RISC-V function: frame, moves around calls, and jumps of the right size |
| rv_enc | 210 | Encodes instructions of RV32IMC: 4 bytes, or 2 where the compressed set has the same instruction |
| rv_flow | 220 | Which values of a RISC-V function are needed later, and what can go away because of it |
| rv_lir | 170 | Instructions of RISC-V (RV32IM) before registers are chosen: a flat list per function, on values of 32 bits |
| rv_range | 220 | Which values fit in 32 bits: ranges of every register, through the whole program, for chips of 32 bits |
| rv_select | 490 | From the optimized form to RISC-V instructions on halves of 32 bits: operands, control flow, memory and calls |
| rv_sim | 350 | A simulator of the ESP32-C3 for tests: its processor (RV32IMC), its memories, and the few devices that std/os_chip.lych and std/chip.lych use |
| rv_stubs | 300 | Machine code for a RISC-V chip that is not a function of the program: start, exceptions, and the primitives of std/os_chip*.lych |
| rv_tests | 370 | Tests of the RISC-V back end for chips, and of its simulator |
| rv_trace | 60 | The table for stack traces on a chip, which std/os_chip_trap.lych reads and describes |
| std_files | 110 | The standard library inside the compiler: each file of std/ as it is when the compiler is built |
| summary | 240 | `summary <file\|module>`: the public signatures of a file, a package, a standard module or the core library |
| target | 140 | What the compiler knows about each system it builds for, besides the code generator itself. docs/BACKEND.md, "Adding a target", says what a new one must supply |
| tast | 520 | The typed, lowered program that check.lych produces for the code generator, following what src/check.rs leaves in the Rust syntax tree after checking |
| tast_walk | 130 | Walks over the typed tree |
| tests | 400 | Tests of the Lychee front end written in Lychee |
| upgrade | 180 | `upgrade`: replaces the running compiler with the latest GitHub release |
| wasm | 460 | WebAssembly: from the optimized form (ir.lych) to a module, encoded here byte by byte |
| wasm_cfg | 340 | The shape of a function's blocks as WebAssembly wants it: from a graph with jumps to nested blocks and loops |
| wasm_code | 150 | What the generator of WebAssembly knows about the module: shapes of functions, numbers as bytes, static data |
| wasm_emit | 360 | Pushes values in WebAssembly: operands, memory operands, conditions and instructions without effects |
| wasm_func | 320 | One function in WebAssembly: its blocks as nested code, its locals, and the values that need none |
| wasm_inst | 320 | Instructions with effects in WebAssembly: checked arithmetic, traps, reference counts, calls, stores |
| wasm_loops | 170 | Loops of functions that run once, as functions of their own |
| wasm_tests | 280 | Tests of the WebAssembly back end |
| x64 | 480 | Intermediate form to x86-64 machine code, the same for Windows and Linux: a port of src/x64.rs |
| x64_arith | 280 | Machine code of arithmetic: checked, integer, division, floats |
| x64_asm | 360 | Encoding of x86-64 instructions, labels and jumps |
| x64_func | 330 | A function as a whole: prologue, epilogue, early returns, the code out of line, calls |
| x64_inst | 340 | Instructions of the intermediate form to machine code |
| x64_operands | 430 | The state of the emitter of a function, and where its values are: registers, stack slots, memory |

| `std/` | Lines | What it is |
|---|---|---|
| chip | 60 | The pins and device registers of a microcontroller, for programs built with --target esp32c3 |
| crypto | 120 | Cryptography |
| crypto_aes | 260 | Part of std/crypto: the AES block cipher, in constant time without its instructions |
| crypto_bignum | 250 | Part of std/crypto: big numbers and arithmetic modulo a number |
| crypto_chacha | 360 | Part of std/crypto: ChaCha20 and Poly1305 |
| crypto_ecdsa | 360 | Part of std/crypto: the curves P-256 and P-384, and ECDSA signature checks |
| crypto_gcm | 320 | Part of std/crypto: AES-GCM |
| crypto_password | 220 | Part of std/crypto: password hashing, PBKDF2 and scrypt |
| crypto_rsa | 110 | Part of std/crypto: RSA signature checks |
| crypto_sha512 | 110 | Part of std/crypto: SHA-512 and SHA-384 |
| crypto_sign | 280 | Part of std/crypto: making ECDSA signatures and keys, in constant time |
| crypto_x25519 | 150 | Part of std/crypto: X25519 |
| csv | 110 | CSV text as rows of fields, following RFC 4180 |
| db | 280 | Embedded database in one file, with a write-ahead log |
| db_log | 260 | Part of std/db: transactions, the write-ahead log and recovery |
| db_pages | 500 | Part of std/db: bytes, the frame cache, pages and overflow values |
| db_rows | 170 | Part of std/db: rows to bytes and back |
| db_tables | 540 | Part of std/db: tables, indexes and queries |
| db_tree | 280 | Part of std/db: the tree of keys: find, set, split, unset, walk |
| deque | 60 | A queue with two ends: push and pop at the front and at the back |
| encoding | 150 | Hex and base64 text encodings of bytes |
| fs | 120 | File access |
| hash | 140 | Hash functions |
| heap | 70 | A priority queue: items come out smallest key first |
| http | 400 | Minimal blocking HTTP/1.1 server |
| http_client | 590 | HTTP/1.1 client, loaded by import "std/http" |
| http_conn | 500 | Part of std/http: one connection of http_serve, from the bytes read to the answer sent |
| http_file | 120 | Part of std/http: files as answers, ranges and content types |
| http_serve | 560 | Part of std/http: http_serve, its workers and the event loop |
| http_tls | 170 | Part of std/http: https for http_serve, and the redirect to it |
| http_upload | 390 | Part of std/http: large uploads that go to files |
| js | 60 | JavaScript around a program built with --target wasm: a page, or node |
| json | 370 | JSON values, parsing and writing, and typed conversion |
| json_typed | 520 | Part of std/json: json_decode, json_encode and form_decode for any type |
| linalg | 260 | Vectors and matrices of floats |
| linalg_eigen | 200 | Part of std/linalg: eigenvalues and singular values |
| linalg_loops | 240 | Part of std/linalg: the loops everything else is made of, on addresses |
| linalg_solve | 420 | Part of std/linalg: linear systems, LU, Cholesky, QR and least squares |
| math | 510 | Floating point math in pure Lychee |
| math_int | 150 | Part of std/math: functions over ints |
| math_trig | 440 | Part of std/math: trigonometric and hyperbolic functions |
| os_chip | 260 | System layer for a chip without an operating system: the ESP32-C3 (RISC-V, RV32IMC) |
| os_chip_float | 310 | Floats of 64 bits without hardware (IEEE 754, to the nearest, ties to even), with the results of x86-64 |
| os_chip_heap | 190 | The heap of a chip: a fixed piece of memory, blocks in steps of 16 bytes, neighbours joined when it is full |
| os_chip_lacks | 60 | What a chip without an operating system does not have, for std modules that name it: files and sockets |
| os_chip_math | 160 | Arithmetic that a 32-bit chip lacks: division of 64-bit numbers and checked products |
| os_chip_text | 60 | Text functions of the prelude for a chip of 32 bits, which reads words only at multiples of four |
| os_chip_trap | 200 | The report of errors on a chip: the message, the line and the calls, sent to the serial port |
| os_linux | 340 | Operating system layer for Linux x86-64 |
| os_linux_files | 280 | Operating system layer for Linux: files |
| os_linux_net | 510 | Operating system layer for Linux: sockets, for std/http and its client |
| os_linux_run | 310 | Operating system layer for Linux: running other programs |
| os_wasm | 400 | Operating system layer for WebAssembly, over WASI preview 1: the process, memory, clocks and what WebAssembly lacks. std/os_windows.lych and ... |
| os_wasm_files | 400 | Operating system layer for WebAssembly: files, for std/fs and std/db |
| os_windows | 370 | Operating system layer for Windows |
| os_windows_files | 270 | Operating system layer for Windows: files |
| os_windows_net | 350 | Operating system layer for Windows: sockets, for std/http and its client |
| os_windows_run | 430 | Operating system layer for Windows: running other programs |
| prelude | 370 | Lychee runtime and core library |
| prelude_copies | 270 | Core library: copies of values between threads |
| prelude_decimals | 160 | Core library: whole numbers of any length in base 10^9, for the exact text of floats |
| prelude_floats | 450 | Core library: floats to text and back, exactly |
| prelude_format | 200 | Core library: rounding, fmt, repeat and padding |
| prelude_lists | 320 | Core library: what the compiler calls for lists and texts: make, join, slice, grow, append, remove |
| prelude_maps | 280 | Core library: maps, an insertion-ordered hash table |
| prelude_show | 200 | Core library: text form and equality of any value, guided by type descriptors |
| prelude_sort | 370 | Core library: map, filter, fold and sorting |
| prelude_system | 320 | Core library: arguments, input, time, random numbers, environment and other programs |
| prelude_text | 480 | Core library: functions over texts, and small ones over numbers and lists |
| prelude_threads | 480 | Core library: threads, spawn, wait and channels |
| prelude_trace | 240 | Core library: recover points and stack traces |
| regex | 320 | Regular expressions without backtracking blowup |
| regex_parse | 290 | Part of std/regex: the pattern to a tree |
| regex_run | 250 | Part of std/regex: runs a compiled pattern over a text |
| solve | 430 | Equations, integrals, differential equations and minima |
| solve_calculus | 210 | Part of std/solve: integrals and differential equations |
| solve_minima | 180 | Part of std/solve: minima of functions |
| template | 270 | A small text template engine for HTML |
| template_html | 350 | Part of std/template: the place of a value in the HTML, and how it is escaped there |
| time | 190 | Calendar dates in UTC, proleptic Gregorian calendar |
| tls13 | 260 | TLS 1.3 (RFC 8446): the server side for std/http, the same on both systems, and the pieces of the key schedule that the client for Linux (std/tls) shares |
| tls13_handshake | 530 | Part of std/tls13: the handshake of the server, and session tickets |
| tls13_records | 390 | Part of std/tls13: the block of a connection, and records in and out |
| tls_linux | 580 | TLS 1.3 client for std/http_client on Linux, written in Lychee (RFC 8446) |
| tls_wasm | 10 | std/tls for WebAssembly, which has no sockets (compiler/target.lych). std/http_client needs these names to compile; a program that reaches them is refused ... |
| tls_windows | 280 | TLS for std/http_client on Windows, through SChannel |
| url | 240 | URLs, percent-encoding and query strings |
| web | 380 | Websites on top of std/http, safe by default |
| web_answer | 280 | Part of std/web: answers, forms with files and static files |
| web_session | 200 | Part of std/web: sessions, logins and cookies |
| ws | 310 | WebSockets (RFC 6455): the server side on top of http_serve, and a small client for ws:// |
| ws_receive | 420 | Part of std/ws: input, frames and their checks |
| ws_send | 440 | Part of std/ws: output of a connection, and rooms |
| x509 | 340 | X.509 certificates: DER parsing, signature checks and chain validation for https on Linux (std/tls), and the PEM files of servers (std/tls13) |
| x509_pem | 90 | Part of std/x509: PEM files, certificates and private keys |
| x509_verify | 170 | Part of std/x509: chains of certificates up to a root, and name constraints |

<!-- end of map -->
