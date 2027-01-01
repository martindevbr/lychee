# Map of the repository

Which file to open for what. Read this page and then only the files it names: every file of code is made to be read alone.

## Directories

| Directory | What is in it |
|---|---|
| `compiler/` | the compiler, written in Lychee; it builds itself |
| `std/` | the standard library, in Lychee. The compiler carries it inside |
| `tests/` | one test file per subject, run with `lychee test`; `tests/tools/` compares compilers, or one with `tests/recorded/`, and fuzzes; `tests/lsp`, `tests/mcp`, `tests/install` test those commands |
| `docs/` | one document per subject; `docs/bench`, `docs/tokens`, `docs/problems` and `docs/trials` hold the Lychee programs that the measurements ran; those in other languages are in [lychee-comparisons](https://github.com/martindevbr/lychee-comparisons) |
| `site/` | the website, and the program in Lychee that builds it: `lychee run site/build.lych` |
| `editors/`, `templates/`, `examples/` | the editor extensions, the projects of `lychee new`, example programs |
| `SPEC.md`, `docs/REFERENCE.md` | what `lychee spec` and `lychee spec full` print: both are part of the compiler |

## What to open for a change

| Change | Files |
|---|---|
| a library function | its file in `std/` ([FILES.md](FILES.md)), the test of the module in `tests/`, its page in `docs/modules/`, one line in `SPEC.md` when models need it |
| syntax | `compiler/syntax`: `lexer`, `parser*`, `ast`, `printer*` |
| a rule of the type checker, a message, a builtin | the file of `compiler/check` for that kind of code; then add a case with `tests/tools/check_cases.lych` |
| `type Cents int` | `compiler/check/own_types.lych`: such a program is checked twice, and everything behind the checker sees only the base |
| what the type parameters of a generic function need | `compiler/check/needs.lych` |
| the code that comes out | `compiler/lower`, `compiler/opt`, `compiler/back`, `compiler/x64`; [BACKEND.md](BACKEND.md) |
| what a system has or lacks, WebAssembly | `compiler/load/target`, `compiler/lower/missing`, `compiler/wasm`, `std/os_wasm*`; [WASM.md](WASM.md) |
| Linux on ARM64 | `compiler/arm64`, `std/os_linux_arm64`; [ARM64.md](ARM64.md) |
| macOS | `compiler/arm64/macho`, `std/os_macos*`; [MACOS.md](MACOS.md) |
| microcontrollers | `compiler/riscv`, `compiler/xtensa`, `std/os_chip*`, `std/chip`; [BACKEND.md](BACKEND.md#risc-v-for-chips) and [EMBEDDED.md](EMBEDDED.md) |
| the executable file | `compiler/native/pe`, `compiler/native/elf` |
| a command | `compiler/commands/commands`, and its own file there or in `compiler/server`: `lsp*`, `mcp`, `doc`, `summary`; `compiler/load/pkg` for `add` and `get`; `compiler/ask` for `context` and `edit`, whose page [EDITING.md](EDITING.md) is what `lychee spec edit` prints |
| imports, packages, which names a file sees | `compiler/load` |

What the commands print is recorded in `tests/recorded/`: after a change of a message, `compare_cli.lych --record` or `compare_lsp.lych --record`, and read the diff. The compiler is built by the release pinned in `tools/seed.json`, so `compiler/` uses only what that one understands.

## How the compiler is layered

The directories of `compiler/` are packages ([REFERENCE.md](REFERENCE.md#directories-as-packages)). A package uses only those above it in this list, which `compiler/layers_tests.lych` checks with the loader of the compiler itself:

| Package | What it holds |
|---|---|
| `paths` | paths, directories, the encoding of text |
| `syntax` | text to tokens to the syntax tree (`ast`), the way back (`printer`), messages (`fixes`) |
| `tree` | the types and the typed tree that the checker makes |
| `shape` | the types of std/wire as a text: whether two versions fit, and values turned from one into the other; `tools/gen_wire.lych` makes std/wire_shape from it |
| `check` | names and types; sugar becomes calls of the library |
| `load` | which files a program has: imports, packages, `lychee.mod`, the library inside the compiler; what each target has (`target`) |
| `ir` | the intermediate form, and in it the programs for vectors |
| `proof` | runs a loop as written and in the form that a pass gave it, on made-up inputs, and compares. It knows nothing but `ir`, and nothing of the passes |
| `lower` | typed tree to intermediate form, with reference counts; what a target lacks (`missing`), the table of types (`table`) |
| `opt` | the passes. They know nothing but `ir` |
| `back` | which functions and parts of the runtime are kept, then a home for every value (`regalloc`) |
| `native` | what x86-64 and ARM64 share: the program in machine code, labels, the table for traces, PE and ELF files |
| `x64`, `arm64`, `wasm`, `riscv`, `xtensa` | a generator each. `xtensa` takes the second form of `riscv` |
| `proved` | when the compiler compiles itself: the loops of the library are compared (`proof`) once, and the compiler carries which comparisons found nothing wrong |
| `hardware` | what a program for a chip does with pins, buses and memory, held against the chip and its board: `uses` follows the calls, `boards` is the table |
| `powers` | what a program and each of its packages can do, held against the limits of `lychee.mod`: `doors` is the table of what the library reaches the system with, `look` follows the calls, `copies` makes the checks at run time know for which package they are |
| `arm64_sim`, `chip_sim` | the simulators. They use no other package, so an error of an encoder is not repeated in them |
| `interp` | runs the optimized form, and checks memory |
| `server` | what answers questions about a program: the language server, `mcp`, `doc`, `summary` |
| `ask` | `context` and `edit`: definitions found, changed and renamed by name, over all files of a directory |
| `android` | an app around a page: its bytecode, manifest, table of resources, archive and signature. It knows nothing of the compiler |
| `ios` | the same for iOS: the shell around the page, a program in Lychee, its Info.plist, its picture and its signature. What both systems share is in `android` |
| `flash` | the boot code of the ESP32 chips over a serial port: `wire` its frames, `rom` who the chip is and its registers, `write` the flash memory, `ports` where the board is, `false_chip` for tests |
| `commands` | the words after `lychee`, and the way of a program through all this |

In `compiler/` itself stand the programs (`lyc`, the compiler; `stage1`, `playground`, `arm_run`) and the tests, with what only they use (`check_cases`, `opt_make`).

- A stage reads what the stage before it left (`ast`, `tree`, `ir`) and calls no function of a later one.
- The files of a package see each other's names, so they have no import lines for each other, and what is imported is what the package depends on. A file is about one responsibility, and its first line says which.
- `lychee summary compiler/opt` prints what a package offers, in place of reading it.
- Names have no prefix for their package: `opt.guards`, `check.member_type`. A prefix that is left tells groups inside a package apart (`te_` makes typed nodes, `tt_` asks the table of types; `rs_` chooses instructions, `rr_` finds ranges; the constants `TK_`, `TY_`, `IR_`, `IB_`), or the short name was taken. `grep -rn "fn member_type" compiler` finds the one definition.

## How the library is layered

- Every program starts with the files of the prelude and those of the system layer of its target (`std/os_windows*`, `std/os_linux*`, `std/os_wasm*` or `std/os_chip*`, which define the same `__os_` functions). Only the `__os_` functions talk to the system.
- `std/module.lych` is what programs import. `std/module_part.lych` is a part of it that no program imports: `lychee summary std/module` shows both together.
- All files of the library share one set of names. Names that start with `__` cannot be used by programs, and they carry the prefix of their module (`__http_`, `__db_`), because nothing else keeps them apart.
- A program pays only for what it uses: at each build the bodies of library functions are skipped, and only those that the program reaches are parsed, checked and compiled. So the length and the number of the files of `std/` do not slow programs down, and an error in a function that nobody calls stays hidden: `LYCHEE_CHECK=all lychee check file.lych` checks everything, and so does `compiler/check_tests.lych`.
- Most of that is done before: the compiler carries the library also as data, with what each file defines and the checked bodies of most functions ([SELFHOST.md](SELFHOST.md#the-library-as-data)).
- That skipping needs the canonical form: `fn` in column 1, `{` at the end of its line, and the closing `}` in column 1.

## Rules for new files

1. **At most 600 lines in a file of `compiler/` and `std/`**, which is 4,000 to 7,000 tokens. That is one reading of a file by an agent at a price that is small beside the rest of a task, and it is still room for a whole responsibility. `lychee run tools/repo_map.lych --check` fails above it.
2. Split by responsibility, never at a line count: a file is right when its first line can say what it is for without "and also". A function that only one part uses stays in that part.
3. The first comment line says what the file is for. [FILES.md](FILES.md) is made of those lines: run `lychee run tools/repo_map.lych` after adding, removing or renaming a file, or an item of `docs/todo/`.
4. A new file of `std/` goes into the lists in `compiler/load/std_files.lych` and in `compiler/load/std_names.lych` (`load.std_modules`, `load.std_hidden`, `load.ld_base`); a file of a system layer into `compiler/load/target.lych`. One that uses raw memory also goes into `RAW` of `tests/std_rules.lych` and into [SECURITY-REVIEW.md](SECURITY-REVIEW.md).
5. In `compiler/`, a name that starts with `_` is private to its package. Leave the underscore out of what another package needs. A new package gets its place in `LAYERS` of `compiler/layers_tests.lych` and a line in the table above.
6. A document is about one subject. When a section is read for other reasons than the rest, it is a file of its own, and the document keeps a link: `MODULES.md`, `MEASUREMENTS.md`, `RESEARCH.md` and `TODO.md` are lists of such files.

Files that are long on purpose:

- `compiler/check_cases.lych` is a table of erroneous programs and their messages, appended to by a script. Nobody reads it: search it, or run `check_cases.lych`.
- `compiler/x64/crypto_code.lych` is written by `tools/gen_stubs.py`.
- `docs/REFERENCE.md` is one text because `lychee spec full` prints it.
- Test files and the tools in `tests/tools/` are independent blocks: find the one block by its name. Cutting them would only add programs to compile.

## Files

Every file of `compiler/`, `std/` and the generator of the site, its length and what it is for, is a line of [FILES.md](FILES.md). Search it instead of reading it: `grep '^| check/' docs/FILES.md` lists the parts of the checker.
