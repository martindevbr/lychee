# Packages: a directory as a namespace

The design of `import "shop/stock"`; the rules for users are in [REFERENCE.md](REFERENCE.md#directories-as-packages). It answers two problems. A large program in Lychee has one namespace per group of files that import each other, so every name of the compiler carried a prefix (`ck_error`, `LS_FUNC`). And each file lists the files it uses, about 350 import lines in `compiler/` at that time, although nearly all of them say "the files beside me".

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

## Proposal: an error for circles

Not decided, and not in the language: today packages may import each other. A trial (branch `trial-package-circles`, 144 lines in `load/circle.lych`) reports the shortest circle, at the import in it that the fewest names go through:

```
shop/stock/stock.lych:1:1 E053 packages import each other in a circle: shop/order -> shop/stock -> shop/order | fix: take this import out: move what it is used for (order.Line) to a package that both can import, or pass it in as an argument
```

**What it would give.** The order of the packages can be relied on: a package can be read, tested and taken elsewhere with only what stands below it. It makes no program faster, since names are settled after everything is loaded.

**What it costs.**

- To compile: nothing that can be measured in a small program, 0.1% of the instructions of `check` for the compiler with its 20 packages. The compiler grows by 8 KB.
- To write: the example above, two packages of 180 tokens with their `main`, needs a third package for the type both use, and has 191. A model that wrote the circle has one more round.

**What breaks.** Of the 504 source files in this repository the trial refuses five, all of them the test in `tests/packages`, which has a circle on purpose; with it 11 recorded runs of `compare_cli.lych`. Programs of others that have a circle since 0.15 stop to build, and nobody can say how many there are.

**What the rule has to leave alone.** Files that import each other as files (`tests/circle.lych`), because one namespace is what they ask for. Imports of `*_test.lych`, or a test could not use a package above its own. A circle through a file outside the packages counts: it is one all the same.

**A warning first?** The compiler has none: a program has errors or it builds, and `--json`, the language server and `mcp` pass on nothing else. A kind of message for one rule would cost all of them something, and output beside a successful build is easily passed over by a model. Two ways need no warning:

1. **An error at once**, in a release that says so. The message names the import and what to move, so that the repair is one step.
2. **Only where it is asked for**: a line `layers` in `lychee.mod`. Nothing breaks, and the compiler could use it in place of its own test; but it is one more thing to know, and those who do not know it get no help.

The recommendation is the first, before 1.0, and only if a trial with models shows that they repair it in one round. The gain is order in large programs, and there are few of those yet, so nothing is lost by waiting for that trial.

## The compiler's own files

`compiler/` was one directory of 150 files whose names started with what they were part of, and it is the first large program that uses packages: 20 of them, since the release after 0.21. [ARCHITECTURE.md](ARCHITECTURE.md#how-the-compiler-is-layered) lists them in their order, each using only those before it, and `compiler/layers_tests.lych` fails when that changes. The programs, and the tests, which look into several packages, stay in `compiler/` itself.

**Before the move**, small changes by hand took the circles out: what a target lacks is asked after lowering (`lower/missing`); what x86-64 and ARM64 share left the files of x86-64 (`native`); the table of types and the header of static objects, which every generator and the interpreter write, are in `lower/table`; the commands are a package and `lyc.lych` only its `main`. Then `python tools/repackage.py --move` made two commits: the files in their directories with nothing changed but the paths of imports, so that git follows them, and then the names. `--bring` takes a branch from before over both; its first lines say how.

**Names.** 1,854 of 3,470 global names lost a prefix: `ck_member_type` is `member_type` in its package and `check.member_type` outside. These stay:

- the prefixes that tell groups apart inside a package: the variants `Ex` `St` `Te` `Ts` `U` `Ty`, the constants `TK_` `TY_` `IR_` `IB_` `CC_` and the like, `te_` for making typed nodes, `tt_` for the table of types;
- 117 names whose short form is a word of the language or the library (`px_match`, `op_swap`), 210 that a second name of the package would get as well (`cv_expr` beside `ck_expr`), and 117 that are the name of a local variable where they are used (`ck_body`).

**What it gave.** The programs that the compiler writes are the same bytes. For the compiler itself, with the same compiler before and after:

| | Before | After |
|---|---|---|
| its source, without tables | 612,528 tokens | 602,192 |
| import lines in it | 6,004 tokens | 1,988 |
| a file and all files that define what it uses, the middle one of 166 and of 172 | 20,282 tokens | 19,292 |
| the same for the instructions of ARM64 | 44,972 tokens | 38,544 |
| instructions to check it, to build it | 1,062 and 3,908 million | 1,050 and 3,900 million |
| memory to check it, to build it | 121 and 199 MB | 111 and 189 MB |
| the language server after an edit of the checker's main file | 125 ms | 53 ms |

It also found an error in the compiler: types of the same name in two packages were compared and printed wrong (`tests/same_names.lych`).

**What was awkward**, as wishes for the language and its messages:

1. **Constants of another package are long.** A generator reads `if op == ir.IR_BIN && i.sub == ir.IB_FMA`: 3,200 of the 8,100 qualified names are constants, and the group prefix has to stay, because `ir.BIN` and `ir.ADD` do not say of what. A `match` over an enum needs neither. What is missing is a cheap way to give a set of numbers the same comfort.
2. **Nothing says that packages are layers.** The compiler has a test of its own for it. A line in `lychee.mod`, or an option of `check`, could do it for every program; see [the proposal](#proposal-an-error-for-circles).
3. **One missing import in a directory of separate programs gives a wall of errors.** `lychee check` of a file reads it again with the files beside it when a name is missing. In the old `compiler/` that ended in more than forty messages about private names defined twice, and none about the name. The first error should win when the second reading fails.
4. **A private name belongs to the package.** Four pairs of files each had a `_name` of their own, and one of each pair had to change.
