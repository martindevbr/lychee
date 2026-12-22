# 12. Quality and trust

## 12.1 Much more code through the compiler (P1, M)

**In short:** the compiler has seen only the programs in this repository and a few model trials. Real users will find bugs.

**Underneath:**
- Fuzzing of the parser and checker with random and mutated programs. Part of this exists for the checker.
- Differential testing against the self-hosted checker.
- A corpus of larger example apps written by models.
- Running every example on both systems in CI.

**Progress** (0.13): `tests/tools/fuzz_check.py` damages the programs of the repository, half of them only in names, types and values, and compared the compiler in Rust that there was then with the one in Lychee. It found a stack overflow on nested code, a crash on JSON structs with an unknown field type, and differences between the compilers. CI runs 1,500 programs each time. Larger applications written by models are still missing.

## 12.3 Windows thread pointer risk (P3, S)

**In short:** thread-local globals on Windows use a reserved slot in the thread's system block (`gs:[0x28]`). The documented alternative is slower.

**Underneath:** the Windows loader borrows that slot while it maps a DLL. Go used the same slot for years, but it is not a documented API. A test that loads DLLs from many threads would show whether it is safe. The fallback, `TlsAlloc`, costs about 4% on `trees`.

## 12.4 Stable language version (P3, S)

**In short:** the language changes every version, so code written today may need edits later.

**Underneath:** at 1.0, freeze the syntax and core library. Keep `lychee fix` rewrites for every later change, so models and users can update old code automatically.
