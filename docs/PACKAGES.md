# Packages: a directory as a namespace

The design of `import "shop/stock"`; the rules for users are in [REFERENCE.md](REFERENCE.md#directories-as-packages). It answers two problems. A large program in Lychee has one namespace per group of files that import each other, so every name of the compiler carries a prefix (`ck_error`, `LS_FUNC`). And each file lists the files it uses, about 350 import lines in `compiler/`, although nearly all of them say "the files beside me".

## Rules

1. **Importing a directory makes it a package.** `import "shop/stock"` loads the `.lych` files of that directory, by name order, and gives their public names as `stock.take(x)`, `stock.Item{...}`, `stock.LIMIT`. The path is relative to the importing file, as for a file. The name is the last part of the path; `import "shop/stock" as s` chooses another.
2. **Files of a package see each other's names** without an import, `_names` too. Each public or private name is defined once in the package. An import counts only for the file that writes it, and a package gives away only names of its own files.
3. **Nothing else changes.** `import "stock.lych"` adds the names of a file as before, standard modules keep plain names, `_` in a file outside a package stays in the file. A path that names a file (`shop/stock.lych` exists) is that file, so no program that builds today means something else.

Methods need no package name: `item.take()` already looks in the place that defines the type of `item`, which is now its package. A `match` needs none for the variants either. That keeps most uses short.

The rule says "importing", not "every directory". That is the change to the first proposal, and it is what lets `examples/` and `tests/` stay directories of separate programs, with no marker and nothing to configure.

## Hard cases

- **Main files.** A file that defines `main` is a program and never part of a package, also when it lies in the directory. The main file sees only what it imports.
- **Tests.** Test blocks may stand in any file. Files named `*_test.lych` or `*_tests.lych` are left out when the directory is imported. `lychee test shop/stock` takes the directory with them; `check` and `summary` take a directory too.
- **One file of a package, given alone** to `check`, `test` or the language server. It is read as a program of its own, as today. Only when it has no `main`, and a name it lacks is defined in a file beside it, is it read again with its package. The second reading happens only to a file that is in error today.
- **A name of this file wins for `x.f()` too**, as it does today: in a file with its own `take`, `i.take(1)` calls that one, and `stock.take(i, 1)` the other.
- **A local variable with the package's name** hides it, as it hides an import alias today: `stock := stock.load()` works, and `stock.take(x)` after it is an error that says the variable hides the package and offers `as`.
- **Cycles** between packages are allowed, as between files: names are settled after everything is loaded, so forbidding them would only add an error that a model has to repair. `compiler/` forbids them to itself in a test.
- **A directory whose name is no Lychee name** (`my-shop`, `2d`, `map`) needs `as`; the error writes the line.
- **Packages from git** (`lychee.mod`): `import "github.com/user/repo/x"` is `x.lych` as today, or else the directory `x`. `import "github.com/user/repo"` stays `lib.lych`; without that file the root is a package. The hash already covers all files.
- **`embed` paths** stay relative to the file that has them.
- **Two packages with the same name** in one file: E015, use `as`. The same function name in two packages is no clash.
- **Messages and traces** show names as written and give the file and line, as now. An unknown name that an imported package has gets `write stock.take`; one of another package of the program, the import line too. The language server completes after `stock.`, goes to definitions, and renames in all files that the open document reaches.
- **The playground** has one file and no directories, so no packages of its own.

## Rejected

1. **A `package` line in each file**, as in Java. It repeats the directory, costs 3 to 5 tokens in every file, and can be wrong.
2. **Every directory is a package**, as in Go. `examples/` and `tests/` would each be one program with many `main`s, and an old program would change when a file is put beside it.
3. **Every file is a namespace** (`import "stock"` gives `stock.take` from stock.lych), as in Python and Zig. It has the most qualified names per program, and splitting a file changes all its users.

Also not taken: paths from the project's root (they need a root, and single programs have none), and `pub` (a token on most declarations, where `_` marks the few).

## Cost

- **At run time: none.** Names are settled by the checker; no instruction depends on them.
- **Tokens of a program** (o200k_base). `examples/board` has 8,824 as four files. Turned into packages of one file each, with every use qualified, it has at most 8,906: 0.9% more. So a program of a few files should not use packages, and SPEC.md will say so. They pay where prefixes or long import lists exist.
- **SPEC.md**: 5,472 tokens before, 5,526 with it.
- **Compile time**: one directory listing per package. Files of a package that nobody uses are still parsed and checked, as an imported file is.

## The compiler's own files

A plan. `tools/seed.json` pins 0.15.0, the first release that knows packages, so all of `compiler/` may use them. Each package uses only those above it in this list.

| Package | Files | Uses |
|---|---|---|
| `paths` | paths, encoding, the name a path gives a package | |
| `syntax` | lexer, ast, parser*, printer, fixes | paths |
| `tree` | types and the typed tree: tast, tast_walk | |
| `check` | check* | paths, syntax, tree |
| `load` | load*, std_files, target, pkg, summary | paths, syntax, tree, check |
| `ir` | ir | |
| `lower` | lower*, borrow | tree, ir |
| `opt` | opt*, regalloc, back | ir, lower |
| `x64` | x64*, crypto_code, pe, elf | tree, ir, lower, opt |
| `interp` | interp* | paths, ir, lower, opt, x64 |
| `wasm` | wasm* | tree, check, ir, lower, opt, x64 |
| `riscv` | rv* | tree, check, ir, lower, opt, x64 |
| `arm64` | arm* | the same |
| `server` | lsp*, mcp, json, doc: what answers questions about a program | paths, syntax, tree, check, load |

In `compiler/` itself stay the programs (`lyc`, `stage1`, `playground`, `fmt`), the commands and the tests, which are main files or test several packages. So `compiler/*_tests.lych` keeps its paths.

**Names.** Of 2,300 global names about 1,390 lose their prefix: `ck_member_type` is `member_type` in its package and `check.member_type` outside. These stay:

- the prefixes that tell groups apart inside a package: the variants `Ex` `St` `Te` `Ts` `U` `Ty`, the constants `TK_` `TY_` `IR_` `IB_` `CC_` and the like, `te_` for making typed nodes, `tt_` for the table of types;
- some 280 names whose short form is taken: by a word of the language or the library (`px_match`, `op_swap`), by a second name of the package (`cv_expr` beside `ck_expr`), or by a local variable where it is used (`ck_body`).

Tried on a copy with the ARM64 back end and the commands `fmt` and `doc` merged, by 0.15.0: about 2% fewer tokens, no cycles, the same compile time within the noise. Before and after, the compiler has the same lowered functions, one by one, but for positions and the numbers of texts and types; its optimized code differs in places, since the order of functions decides what is inlined first. The programs it writes are the same bytes.

**The commits.** First the small changes by hand: a file `missing.lych` for the check of what a target lacks, which made `load` use `lower`; the name of a package moves to `paths`; local variables called `ir`, `check` and `syntax` get other names. Then one commit made by `python tools/repackage.py --move` and nothing else. Then the documents and the tools that look for files, with a check in `tools/repo_map.py` that the packages have no cycles. `--bring` takes a branch from before over the move; its first lines say how.
