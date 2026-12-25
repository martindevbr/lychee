# For agents working on this repository

Lychee is a compiled language. This repository has its compiler (`compiler/`), its standard library (`std/`), both written in Lychee, and its documents.

1. Read [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): it says which files to open for a change. Every file of `compiler/` and `std/` is short enough to be read whole; the tests and the documents marked there are not: search them.
2. To write Lychee, read what `lychee spec` prints (`SPEC.md`).
3. The compiler builds itself, so `compiler/` may only use what the release pinned in `tools/seed.json` understands. A new form of the language is used there after the next release.
4. Work on a branch of its own from `develop`, never on `main`: [docs/BRANCHES.md](docs/BRANCHES.md).

Tests run in the background through one queue for the machine, `check start` and `check wait`: [docs/TESTING.md](docs/TESTING.md). By hand, from the root of the repository:

```
lychee run tools/build.lych                           the compiler, target/release/lychee; it needs a lychee to
                                                      start from: one on the PATH, --seed PATH, or --download
lychee run tools/build.lych --quick                   the same in a second, by the one built before: while you
                                                      work on compiler/ or std/
target/release/lychee test tests/json.lych            one test file; run those of what you changed
target/release/lychee test compiler/check_tests.lych  the checker in Lychee (also tests and the other *_tests)
target/release/lychee test tests/std_rules.lych       after touching raw memory in std/
lychee run tests/tools/compare_cli.lych               the commands answer as recorded; also compare_lsp.lych
python tests/tools/bootstrap.py --suite               the compiler in Lychee builds itself and runs every test
python tests/tools/record_std_checks.py               after changing line numbers in std/
python tests/tools/compare_ir.py --record             after changing the code that comes out
python tests/tools/check_docs.py                      after changing a document, or something that one describes
lychee run tools/repo_map.lych                        after adding, removing or renaming a file, or an item of docs/todo/
```

Tests start servers: set `LYCHEE_HOST=127.0.0.1` so that they listen on this machine only. `target/release/lychee fmt file.lych` puts a file in the style of the code.
