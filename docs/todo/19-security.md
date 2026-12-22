# 19. Security

**Goal:** the safest language to write software in, with no loss of speed. Safety here means that whole classes of bugs cannot happen, not that programmers must be careful.

What already holds in user code:
- **No memory corruption.** There are no pointers, no manual `free`, and every index is checked.
- **No null.** `?T` must be checked before use.
- **Errors are explicit.** A failing call must be handled.
- **No data races.** Threads share nothing.
- **No SQL injection in `std/db`.** It has no query language.
- **Escaping in templates.** `std/template` escapes each value for its place in the HTML.
- **Hardened executables.** They mark the stack and data as not executable (NX).

The items below are what is still missing.

## 19.2 Configurable stack size of threads (P3, S)

**In short:** a stack overflow stops the program with the function, the line and the calls. How deep a thread may go cannot be chosen.

## 19.3 Control flow protection (P2, M)

**In short:** programs are loaded at a random address on both systems (`tests/tools/check_aslr.py`), but an indirect call may still land anywhere.

**Underneath:** Intel CET (shadow stack and IBT) and Windows CFG for indirect calls. The recover points of `__guard`, which move the stack pointer back, would have to work with a shadow stack.

## 19.4 Marking unsafe code (P2, S)

**In short:** raw memory stays in a known list of files, every parser is fuzzed, and the suites run in a mode that checks each access ([security review](../SECURITY-REVIEW.md)). User code that will need raw access (item 13.3) has no mark yet.

**Underneath:** an `unsafe` mark that tools can list.

## 19.5 An outside audit of cryptography and TLS (P1, M)

**In short:** the code is new and written from scratch. The project reviewed it itself: constant time, hostile input, the rules of RFC 5280 and RFC 8446, one by one, in the [security review](../SECURITY-REVIEW.md). Nobody else has.

**What is missing:** an outside audit, outside suites of known TLS attacks, and revocation (item 4.4). Until then it is documented as not audited.

## 19.7 Denial of service (P2, M)

**In short:** an attacker should not be able to stop a server with cheap requests.

**Underneath:**
- **Map hashing:** done after 0.11. Every hash mixes in a number that differs in each run and each thread (clock, heap and stack addresses), and text is hashed a word at a time. It is not SipHash: it stops keys prepared in advance, not an attacker who can time many requests against one process.
- **Leaks:** cycles must not leak memory in long-running servers (item 3.2).
- **Regex:** verified after 0.11. One search takes time in line with the text on `(a*)*b`, `(a|aa)+$`, `(a+)+$`, `(.*)*x` and twenty more (`tests/tools/regex_linear.py`: 3 to 10 ms for 100,000 bytes). Still quadratic: `regex_find_all` when each of n matches reads to the end of the text (`a*b|a` on a run of `a`), and a pattern that grows with the text, which the limit of 100,000 instructions refuses.
- **Requests:** done for size (head, header count, body) and, where a worker serves one connection (Windows), for silent clients. Missing: an idle and slow-request timeout in the Linux event loop, and a cap on connections per client address. `password_check` refuses hashes that ask for more than ln=20, r=32 or p=16, so stored text cannot make a login take minutes.

## 19.8 Capabilities and least privilege (P2, L)

**In short:** a program, or a library inside it, should only be able to do what it was allowed to do.

**Underneath:**
- **The manifest declares what is allowed:** network, files and which paths, processes, environment.
- **The compiler enforces it:** using `std/http` without the network permission is a compile error.
- **The system enforces it too,** at run time: seccomp on Linux, an AppContainer or restricted token on Windows.
- **Libraries** from the package manager get permissions separately, which blocks a whole class of supply chain attacks.

## 19.9 Supply chain (P2, M)

**In short:** code downloaded from others is the most common way attacks enter projects today.

**Underneath:**
- **Locking:** a lock file with content hashes, and no code run at install time.
- **Reproducible builds:** the same source gives the same executable, byte for byte. Lychee has no dependencies and writes executables directly, which makes this easy.
- **Signatures:** signed releases of the compiler.
- **Audits:** `lychee audit`, which checks dependencies against a list of known problems.

**Progress:** locking is done: `lychee.lock` pins each package to a commit and the SHA-256 of its files, every build checks the hash, builds never use the network, and nothing in a package runs when it is downloaded (item 4.6). **Still open:** signed releases, `lychee audit`, and a test that two builds give the same executable byte for byte.

## 19.10 Proving the compiler correct (P3, L)

**In short:** all guarantees depend on the compiler producing correct machine code.

**Underneath:**
- **Differential testing:** compile the same random programs with different optimization levels and with the self-hosted compiler, and compare the results.
- **Translation validation for the optimization passes:** check, for each compiled function, that the optimized IR means the same as the original.
- **A formal semantics** of the core language, in the long run.

## 19.11 Measuring safety without loss (P1, S)

**In short:** every safety check has a price in speed, and the goal is that the price is near zero.

**Underneath:**
- Measure each check (bounds, overflow, reference counts) on the benchmarks, with the check on and with it off.
- Publish the difference in the Scoreboard. **Done for the overflow checks** (the "safety cost" row); bounds checks and reference counts are not measured separately yet.
- A check that costs more than about 1% is a target for the optimizer (items 2.1, 2.2, 3.1), not for removal.
