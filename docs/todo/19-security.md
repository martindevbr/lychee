# 19. Security

**Goal:** the safest language to write software in, with no loss of speed. Safety here means that whole classes of bugs cannot happen, not that programmers must be careful.

What already holds in user code:
- **No memory corruption.** There are no pointers, no manual `free`, and every index is checked.
- **No null.** `?T` must be checked before use.
- **Errors are explicit.** A failing call must be handled.
- **No data races.** Threads share nothing.
- **No silent overflow.** `+ - *` on ints are checked.
- **No SQL injection in `std/db`.** It has no query language.
- **Escaping in templates.** `std/template` escapes each value for its place in the HTML.
- **Hardened executables.** They mark the stack and data as not executable (NX).

The items below are what is still missing.

## 19.2 Configurable stack size of threads (P3, S)

**In short:** a stack overflow stops the program with the function, the line and the calls. How deep a thread may go cannot be chosen.

## 19.3 Control flow protection (P3, M)

**In short:** programs are loaded at a random address on both systems, but an indirect call may still land anywhere. User code cannot corrupt memory, so this guards only against mistakes in the raw part of the library.

**Underneath:** Intel CET (shadow stack and IBT) and Windows CFG for indirect calls. The recover points of `__guard`, which move the stack pointer back, would have to work with a shadow stack.

## 19.5 An outside audit of cryptography and TLS (P1, M)

**In short:** the code is new and written from scratch. The project reviewed it itself: constant time, hostile input, the rules of RFC 5280 and RFC 8446, one by one, in the [security review](../SECURITY-REVIEW.md). Nobody else has.

**What is missing:** the audit, which the owner has to order. Until then it is documented as not audited. What the project can do before it: run outside suites of known TLS attacks and test vectors (Wycheproof), once the owner allows the download.

## 19.7 Denial of service (P2, S)

**In short:** an attacker should not be able to stop a server with cheap requests. Sizes, silent and slow clients, connections per address, prepared map keys and costly password hashes are covered.

**What is missing:**
- **`regex_find_all` takes quadratic time** when each match reads to the end of the text. Measured on 22 December 2026 with `a*b|a` on a run of `a`: 0.6 s for 5,000 bytes, 9.8 s for 20,000. A site that searches texts of its users with such a pattern can be stopped with one request.
- Cycles in long-running servers (item 3.2).

## 19.8 Capabilities and least privilege (P2, L)

**In short:** a program, or a package inside it, should only be able to do what it was allowed to do.

**Underneath:** the compiler already follows which functions a program reaches, and refuses those that the target lacks (E051, `tg_missing` in `compiler/target.lych`). The same walk can say what each package reaches: network, files, other programs, raw memory. Capslock does this for Go as a separate tool ([its page](https://github.com/google/capslock)).
- **First step (M):** `lychee build` can print what the program and each package can do, `lychee.lock` keeps it, and a new version of a package that can do more is an error until someone accepts it.
- **Later:** the system enforces it too: seccomp on Linux, a restricted token on Windows.

It is the same machinery as item 20.2, so build it once.

## 19.9 Supply chain: signed releases (P3, S)

**In short:** packages are pinned by commit and hash, builds never use the network, nothing in a package runs when it is downloaded, and CI compares the compiler built on Windows and on Linux byte by byte. Open: signatures of the releases, and `lychee audit` against a list of known problems, once there are packages to audit.

## 19.10 Proving the compiler correct (P3, L)

**In short:** all guarantees depend on the compiler producing correct machine code. The fuzzers compare random programs with and without each pass, against the interpreter and between targets. The next step would be to check, for each compiled function, that the optimized form means the same as the original.

## 19.11 Measuring safety without loss (P2, S)

**In short:** the goal is safety with no loss of speed. The overflow checks cost 0 to 1% on four benchmarks and 3 to 4% on calls and arithmetic. Bounds checks and reference counts are not measured apart. Do it with item 2.7, on the same quiet machine.
