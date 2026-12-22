# 13. Low level and interop

## 13.1 Calling C libraries on Linux (P2, L)

**In short:** on Windows a program can call any DLL with `extern`. On Linux it cannot call C libraries at all, because executables are static and do not load shared libraries.

**Underneath:**
- Either a dynamic ELF that loads `libc.so` and others through the system loader, with the System V calling convention for `extern` functions, or a small loader written in Lychee.
- This opens SQLite, GPU drivers, image libraries and anything else written in C. It must stay optional, so simple programs keep their static, dependency-free form.

## 13.2 Producing libraries (P3, M)

**In short:** Lychee can only produce programs, not libraries that other languages can call.

**Underneath:** write DLL and `.so` files with an export table, and a way to mark functions as exported with the C calling convention. This lets Lychee code be used from Python, Node or C.

## 13.3 Raw memory and inline assembly for systems code (P3, M)

**In short:** pointer access and special instructions exist only as intrinsics reserved for the standard library. Drivers, firmware and high-speed code need them in user programs too.

**Underneath:** an explicit `unsafe` block that allows pointer reads and writes, volatile access (needed for hardware registers) and a small inline assembly form. Normal code stays safe, and the unsafe parts are easy to find and review.

---
