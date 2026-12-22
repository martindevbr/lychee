# For agents working on this repository

Lychee is a compiled language. This repository has its compiler twice (`src/` in Rust, `compiler/` in Lychee), its standard library (`std/`, in Lychee) and its documents.

1. Read [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): it says which files to open for a change. Every file of `compiler/` and `std/` is short enough to be read whole; `src/`, the tests and the documents marked there are not: search them.
2. To write Lychee, read what `lychee spec` prints (`SPEC.md`).
3. A change to one compiler goes into the other too: they must write the same bytes and the same messages.

Build and check, from the root of the repository:

```
cargo build --release                                 the compiler, target/release/lychee
target/release/lychee test tests/json.lych            one test file; run those of what you changed
target/release/lychee test compiler/check_tests.lych  the checker in Lychee (also tests and the other *_tests)
cargo test --release                                  tests of the Rust compiler; checks all of std/
python tests/tools/compare_ir.py --only file          both compilers write the same files
python tests/tools/bootstrap.py --suite               the compiler in Lychee builds itself and runs every test
python tests/tools/record_std_checks.py               after changing line numbers in std/
python tests/tools/compare_ir.py --record             after changing the code that comes out
python tools/repo_map.py                              after adding, removing or renaming a file, or an item of docs/todo/
```

Tests start servers: set `LYCHEE_HOST=127.0.0.1` so that they listen on this machine only. The style of the code is what `lychee run compiler/fmt.lych file.lych` prints.
