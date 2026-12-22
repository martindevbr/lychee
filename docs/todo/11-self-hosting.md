# 11. Self-hosting

## 11.1 Code generator in Lychee (P3, L)

**Done** (0.14): the compiler in Lychee does everything that the one in Rust does. What still uses Rust (release and CI builds, comparison tools, 18 cargo tests) and the order of removing it are in [docs/SELFHOST.md](../SELFHOST.md) under "What remains".

**In short:** the lexer, parser, formatter and type checker are already written in Lychee. The code generator is still in Rust.

**Underneath:** port `src/lower.rs`, `opt.rs`, `regalloc.rs`, `x64.rs`, `pe.rs` and `elf.rs`, about 5,000 lines. Then build the compiler with itself, and check that two generations produce identical executables. A partial port exists in a paused branch.

**Done** (0.13): `compiler/` holds the whole compiler. lyc1 (built by the compiler in Rust), lyc2 (built by lyc1) and lyc3 (built by lyc2) are the same file on both systems, and lyc2 passes the test suite. A change in a ported file of `src/` must be made in both; CI compares executables.

**To replace the compiler in Rust** these are still missing in Lychee: the language server (2,600 lines of Rust), the interpreter and a WebAssembly back end for the playground, packages (780), the MCP server (360), `upgrade` (270), `summary` (170), `new`, `spec` and `--json`; and a way to put files inside an executable, since `lyc` reads `std/` from the disk. A release would then be built by the release before it.

**Why:** it proves the language can carry large programs, and it is the best test of the compiler. Users get nothing directly from it.

---
