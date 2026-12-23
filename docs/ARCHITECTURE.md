# Map of the repository

Which file to open for what. Read this page and then only the files it names: every file of code is made to be read alone.

## Directories

| Directory | What is in it |
|---|---|
| `compiler/` | the compiler, written in Lychee; it builds itself |
| `std/` | the standard library, in Lychee. The compiler carries it inside |
| `tests/` | one test file per subject, run with `lychee test`; `tests/tools/` compares compilers, or one with `tests/recorded/`, and fuzzes; `tests/lsp`, `tests/mcp`, `tests/install` test those commands |
| `docs/` | one document per subject; `docs/bench`, `docs/tokens`, `docs/problems` and `docs/trials` hold the programs that the measurements ran |
| `site/`, `editors/`, `templates/`, `examples/` | the website, the editor extensions, the projects of `lychee new`, example programs |
| `SPEC.md`, `docs/REFERENCE.md` | what `lychee spec` and `lychee spec full` print: both are part of the compiler |

## What to open for a change

| Change | Files |
|---|---|
| a library function | its file in `std/` ([FILES.md](FILES.md)), the test of the module in `tests/`, its page in `docs/modules/`, one line in `SPEC.md` when models need it |
| syntax | `compiler/syntax/lexer`, `compiler/parser*`, `compiler/syntax/ast`, `compiler/syntax/printer` |
| a rule of the type checker, a message, a builtin | the `compiler/check*` file of that kind of code; then add a case with `tests/tools/add_check_case.py` |
| the code that comes out | `compiler/lower*`, `compiler/opt*`, `compiler/back/regalloc`, `compiler/x64*`; [BACKEND.md](BACKEND.md) |
| what a system has or lacks, WebAssembly | `compiler/load/target`, `compiler/wasm*`, `std/os_wasm*`; [WASM.md](WASM.md) |
| Linux on ARM64 | `compiler/arm*`, `std/os_linux_arm64`; [ARM64.md](ARM64.md) |
| microcontrollers | `compiler/rv*`, `compiler/xt*`, `std/os_chip*`, `std/chip`; [BACKEND.md](BACKEND.md#risc-v-for-chips) and [EMBEDDED.md](EMBEDDED.md) |
| the executable file | `compiler/native/pe`, `compiler/native/elf` |
| a command | `compiler/lyc`, and its own file: `pkg`, `lsp*`, `mcp`, `summary`, `new`, `upgrade` |
| imports, packages, which names a file sees | `compiler/load*` |

What the commands print is recorded in `tests/recorded/`: after a change of a message, `compare_cli.py --record` or `compare_lsp.py --record`, and read the diff. The compiler is built by the release pinned in `tools/seed.json`, so `compiler/` uses only what that one understands.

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
       arm -> arm64/func, arm64/inst, arm64/asm   or machine code for Linux on ARM64
       wasm -> wasm/func -> wasm/inst   or a WebAssembly module, only in this compiler
       rv -> riscv/range, riscv/select, riscv/alloc, riscv.rv_emit   or the flash image of a chip, only in this compiler
```

- A stage reads what the stage before it left (`ast`, `tast`, `ir`) and calls no function of a later one.
- `stage.lych` is the entry of a stage: import that one. `stage_part.lych` is a part: it is about one responsibility, its first line says which, and it imports the files whose names it uses, so its imports are its dependencies. Parts of one stage may import each other in a circle, as expressions and statements do.
- Every function of a stage starts with its prefix: `px_` front end, `ck_` checker, `te_` `ts_` `tt_` typed tree, `ld_` loader, `lw_` lowering, `op_` passes, `ra_` registers, `xm_` `xe_` machine code, `wm_` `wx_` `wc_` `wl_` WebAssembly, `rv_` `rr_` `rs_` `riscv.ra_bin` `rl_` `ru_` `rt_` `re_` RISC-V, `xa_` `xl_` `xt_` `xs_` `xi_` Xtensa, `rd_` `rm_` `xd_` `xr_` their simulators, `am_` `ae_` `an_` `as_` `aq_` `au_` `ay_` `ak_` ARM64, `ad_` `ax_` `ah_` `av_` its simulator, `tg_` targets. A search for `fn check.binary` finds the one definition.

## How the library is layered

- Every program starts with the files of the prelude and those of the system layer of its target (`std/os_windows*`, `std/os_linux*`, `std/os_wasm*` or `std/os_chip*`, which define the same `__os_` functions). Only the `__os_` functions talk to the system.
- `std/module.lych` is what programs import. `std/module_part.lych` is a part of it that no program imports: `lychee summary std/module` shows both together.
- All files of the library share one set of names. Names that start with `__` cannot be used by programs, and they carry the prefix of their module (`__http_`, `__db_`), because nothing else keeps them apart.
- A program pays only for what it uses: at each build the bodies of library functions are skipped, and only those that the program reaches are parsed, checked and compiled. So the length and the number of the files of `std/` do not slow programs down, and an error in a function that nobody calls stays hidden: `LYCHEE_CHECK=all lychee check file.lych` checks everything, and so does `compiler/check_tests.lych`.
- That skipping needs the canonical form: `fn` in column 1, `{` at the end of its line, and the closing `}` in column 1.

## Rules for new files

1. **At most 600 lines in a file of `compiler/` and `std/`**, which is 4,000 to 7,000 tokens. That is one reading of a file by an agent at a price that is small beside the rest of a task, and it is still room for a whole responsibility. `python tools/repo_map.py --check` fails above it.
2. Split by responsibility, never at a line count: a file is right when its first line can say what it is for without "and also". A function that only one part uses stays in that part.
3. The first comment line says what the file is for. [FILES.md](FILES.md) is made of those lines: run `python tools/repo_map.py` after adding, removing or renaming a file, or an item of `docs/todo/`.
4. A new file of `std/` goes into the lists in `compiler/load/std_files.lych` and in `compiler/load/load.lych` (`load.std_modules`, `load.std_hidden`, `load.ld_base`); a file of a system layer into `compiler/load/target.lych`. One that uses raw memory also goes into `RAW` of `tests/std_rules.lych` and into [SECURITY-REVIEW.md](SECURITY-REVIEW.md).
5. In `compiler/`, a name that starts with `_` is private to its file. Leave the underscore out of what another part needs.
6. A document is about one subject. When a section is read for other reasons than the rest, it is a file of its own, and the document keeps a link: `MODULES.md`, `MEASUREMENTS.md`, `RESEARCH.md` and `TODO.md` are lists of such files.

Files that are long on purpose:

- `compiler/check_cases.lych` is a table of erroneous programs and their messages, appended to by a script. Nobody reads it: search it, or run `add_check_case.py`.
- `compiler/x64/crypto_code.lych` is written by `tools/gen_stubs.py`.
- `docs/REFERENCE.md` is one text because `lychee spec full` prints it.
- Test files and the tools in `tests/tools/` are independent blocks: find the one block by its name. Cutting them would only add programs to compile.

## Files

Every file of `compiler/` and `std/`, its length and what it is for, is a line of [FILES.md](FILES.md). Search it instead of reading it: `grep '^| check' docs/FILES.md` lists the parts of the checker.
