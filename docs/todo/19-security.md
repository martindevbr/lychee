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

## 19.1 Integer overflow (P1, S)

**In short:** `9223372036854775807 + 1` silently becomes a large negative number. This class of bug leads to wrong sizes, wrong prices and security holes.

**Underneath:** trap on overflow, with the line number, for `+ - *` on `int`, and offer explicit wrapping functions. The cost is one `jo` instruction after the operation, which the processor predicts as not taken. Range analysis (item 2.2) removes it where the result is provably in range, as Swift and checked Rust builds show.

**Done** (after 0.10). `+ - *`, the compound assignments, negation, `int(float)` out of range and shifts by 64 or more stop the program; `wrapping_add`, `wrapping_sub` and `wrapping_mul` wrap. A range pass (`opt::ranges`) removes the checks that constants, bytes, lengths, masks, loop counters and loop tests make unnecessary. The internal `__` functions of the standard library are not checked. Measured cost: 0 to 1% on four of the five benchmarks, 3 to 4% on `numbers`, where `fib(n - 1) + fib(n - 2)` adds two call results that cannot be bounded; see the README Scoreboard.

## 19.2 Clear stop on stack overflow (P2, S)

**In short:** very deep recursion stops the program with no message (exit code 127 on Windows). Memory is protected by a guard page, so nothing is corrupted, but the user is not told what happened.

**Underneath:** catch the fault on the guard page with a vectored exception handler on Windows, and with a signal handler on an alternate stack on Linux. Print "stack overflow in function f at line n", and give threads a configurable stack size.

**Done** (after 0.10), except the configurable stack size. Every thread reports `stack overflow in f` with the trace (a vectored handler and `SetThreadStackGuarantee` on Windows, `sigaltstack` and SIGSEGV on Linux); an access to memory that does not exist from the program's code is reported the same way. Inside an `http_serve` handler the overflow is recovered like any runtime error.

## 19.3 Address space randomization (ASLR) (P1, M)

**In short:** programs are always loaded at the same address, which makes some attacks easier when another bug exists (for example in C code called through `extern`).

**Underneath:**
- Windows: emit base relocations and set the DYNAMIC_BASE and HIGH_ENTROPY_VA flags.
- Linux: produce static position-independent executables (static-pie) that relocate themselves at startup.
- The cost at run time is close to zero, since x86-64 code can address data relative to the instruction pointer.
- Add control flow protection (Intel CET shadow stack and IBT, Windows CFG) for indirect calls.

**Done** (0.13) for the first three: `tests/tools/check_aslr.py` checks on both systems that the address changes. Control flow protection is open; the recover points of `__guard`, which move the stack pointer back, would have to work with a shadow stack.

## 19.4 Safe boundaries for unsafe code (P1, M)

**Done** (0.14) with the checking mode, fuzzing of every parser and a list of the files that use raw memory; left: the `unsafe` mark.

**In short:** the standard library uses raw memory intrinsics (`__ld`, `__st`) and `extern` calls. A bug there breaks every guarantee above.

**Underneath:**
- Keep all raw access in a small, audited set of files.
- Mark it with `unsafe` (item 13.3), so tools can list it.
- Fuzz every parser that reads outside data: HTTP, JSON, TLS records, X.509, URL, CSV, the database file format.
- Run the test suites under a checking mode where intrinsics verify their bounds.

## 19.5 Cryptography and TLS audit (P1, M)

**Done** (0.14) by the project itself: [docs/SECURITY-REVIEW.md](../SECURITY-REVIEW.md). Open: an outside audit, outside attack suites, revocation.

**In short:** the TLS and crypto code is new. It passes official test vectors, but nobody has reviewed it for attacks.

**Underneath:**
- **Constant time:** check that secret data never decides a branch or a memory address. The AES tables are a known risk for cache timing attacks. AES-NI (item 2.5) removes it.
- **Hostile input:** fuzz the handshake, certificate and record parsing with broken inputs.
- **Known attacks:** test against suites of known TLS attacks.
- **Rules:** verify the certificate checks against RFC 5280.
- Until reviewed, document it as unaudited.

## 19.6 Web safety by default (P1, M)

**Done** (0.14): processes without a shell, `web_limit`, encrypted sessions.

**In short:** most real attacks hit web apps: injection, cross-site scripting, stolen sessions, forged requests. The standard library should make the safe way the shortest way.

**Done:**
- **Escaping by context.** std/template escapes each value for HTML text, attributes, the start of URLs (blocking `javascript:`), JavaScript strings and values, event attributes, CSS and unquoted attributes, with prefixes to choose by hand.
- **Safe cookie defaults** (`HttpOnly`, `Secure`, `SameSite=Lax`, `__Host-` prefix over https), signed sessions with a new id at login, and CSRF tokens added to POST forms and checked with the Origin on every unsafe request (std/web).
- **Security headers by default:** CSP, HSTS, X-Content-Type-Options, X-Frame-Options, Referrer-Policy.
- **Silent connections close after 30 seconds** on Windows and Linux.
- **Limits on request size and header count** in std/http (64 KB head, 100 header lines, 16 MB body, no `Transfer-Encoding` or conflicting `Content-Length`) and a body limit per site in std/web; header values cannot carry line breaks into the answer.
- **Path checks** in static file serving: `..`, encoded and double-encoded forms, backslashes, drive letters, dot files and Windows device names.
- **Password hashing** with scrypt in std/crypto (`password_hash`, `password_check`), with the RFC 7914 vectors.

**Still missing:**
- **Safe process calls.** A `start` and `run` form that takes an argument list without a shell, so user input cannot inject commands.
- **Rate limits** for logins and per client address.
- **Encrypted sessions** for data the visitor should not read (the session cookie is signed, not encrypted), with ChaCha20-Poly1305 from std/crypto.

## 19.7 Denial of service (P2, M)

**In short:** an attacker should not be able to stop a server with cheap requests.

**Underneath:**
- **Crashes:** one failing request must not stop the server (item 5.3).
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
