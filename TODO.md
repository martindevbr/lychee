# TODO

Everything Lychee still lacks to reach its goals, as of version 0.10. The goals are three: an AI agent can build a whole website or system in Lychee, the programs are as fast as the fastest languages, and a model spends fewer tokens in Lychee than in any other language.

Each item says what is missing in plain words, how it works underneath, why it matters, and how it could be done. Sizes are rough: **S** is a few days of work, **M** one to two weeks, **L** a month or more.

Priorities:

- **P1**: blocks one of the three goals.
- **P2**: needed for serious use.
- **P3**: improves things but nothing waits on it.

## Contents

1. [Proving the token goal](#1-proving-the-token-goal)
2. [Speed](#2-speed)
3. [Memory](#3-memory)
4. [Web and network](#4-web-and-network)
5. [Concurrency](#5-concurrency)
6. [Language](#6-language)
7. [Standard library](#7-standard-library)
8. [Database](#8-database)
9. [Tools](#9-tools)
10. [Platforms](#10-platforms)
11. [Self-hosting](#11-self-hosting)
12. [Quality and trust](#12-quality-and-trust)

---

## 1. Proving the token goal

### 1.1 Measure a full agent session again on 0.10 (P1, M)

**In short:** we do not know yet whether Lychee is cheaper for a model than Python. The last measurement said it was not.

**Underneath:** a model's cost is not only the program it writes. It also reads the specification, reads compiler errors, and rewrites code that failed. In version 0.9, Lychee programs were about 25% shorter than Python and failed less often. Even so, a whole agent session cost 8 to 11% more tokens, mostly because the model reads `SPEC.md` first. Version 0.10 grew `SPEC.md` from about 2,000 to 2,940 tokens. In exchange, closures and generics made the programs shorter (one report program went from 387 to 272 tokens, against 286 in Python).

**Why it matters:** this is the central promise of the project, and right now no measurement supports it.

**How:**
- Repeat the trials in `docs/trials` with the same tasks in Lychee and Python. Use several models, including small ones, and several runs per task.
- Count everything: input, output, errors read, and retries.
- Publish the result in the Scoreboard whichever way it goes.

### 1.2 Shrink what a model must read first (P1, M)

**In short:** make the specification cheaper to read without making the model guess wrong.

**Underneath:** every token of `SPEC.md` is paid in every session. Three ideas could cut it:
- a short core specification, with module details loaded only when the program imports the module (`lychee summary std/x` already exists);
- examples that show several rules at once instead of one paragraph per rule;
- removing rules that the compiler can teach on the first error through its `fix:` hints.

**How:** measure the first-try success rate and the total session tokens for each version of the specification, and keep the cheapest version that does not lower success.

### 1.3 Trials of the new features by models (P1, S)

**In short:** no model has written closures, generics, threads or database code in Lychee yet.

**How:**
- Give fresh models tasks that need these features, for example a parallel crawler, a typed cache, or a web app with persistence.
- Log every error.
- Turn each common mistake into a better `fix:` hint or into accepted alternative syntax, as was already done for habits from other languages.

---

## 2. Speed

Current position (pinned to one core): Lychee is faster than Rust on allocation-heavy (`trees`) and text-and-map (`words`) programs. It is 1.25 times slower on pure calls and arithmetic (`numbers`) and 2.3 times slower on a pipeline of function literals.

### 2.1 Loop optimizations (P1, L)

**In short:** the compiler translates loops almost literally. Rust's compiler (LLVM) rewrites them to do less work.

**Underneath:** the missing passes are these.
- **Loop-invariant code motion:** compute once, before the loop, what does not change inside it.
- **Strength reduction:** replace `i * 8` by a running sum.
- **Induction variable simplification.**
- **Unrolling:** do several iterations per jump.

The IR in `src/ir.rs` and the passes in `src/opt.rs` are where they belong. Loops must first be recognized in the control flow graph, using dominators and back edges.

**Why:** this is most of the remaining gap on `numbers`.

### 2.2 Bounds check removal (P1, M)

**In short:** every `xs[i]` checks that `i` is inside the list. When the compiler can prove it, the check is wasted work.

**Underneath:** in `for i in 0..len(xs)` the index is always valid, as long as the list's length does not change inside the loop. A range analysis can track the known minimum and maximum of each integer and drop the check when it is proven safe. A check can also be hoisted out of a loop by checking the largest index once.

### 2.3 Function literals without overhead (P1, M)

**In short:** `map(xs, x => x * 2)` is already compiled into a plain loop. A literal that captures variables still allocates an environment object each time it is created, and calls through function values are indirect.

**Underneath:**
- Escape analysis: a literal that never outlives the call that receives it can keep its environment on the stack.
- Inlining of small functions called through a known value.

This is the 2.3 times gap on `pipeline`.

### 2.4 Vector instructions (SIMD) (P2, L)

**In short:** modern processors can add 4 to 16 numbers in one instruction. Lychee uses one number per instruction.

**Underneath:** the cheapest wins come first. Byte searches (`find`, `split`, `contains`), copies and comparisons of strings can use SSE2 and AVX2 in the runtime, written by hand through new intrinsics. Then simple loop vectorization: loops with no dependency between iterations, over lists of int or float.

### 2.5 Faster cryptography (P2, M)

**In short:** HTTPS works, but encryption is 5 to 30 times slower than OpenSSL, and the handshake takes about 3 times as long.

**Underneath:** OpenSSL uses dedicated processor instructions: AES-NI for AES, PCLMULQDQ for GCM, and SIMD for ChaCha20 and SHA. Lychee does it with tables and plain arithmetic.

**How:**
- Add these instructions as intrinsics in `src/x64.rs`, with detection through CPUID and a fallback.
- Speed up ECDSA verification (about 2.5 ms each) with better field arithmetic: Montgomery form and fixed windows.

### 2.6 Better register allocation and instruction choice (P3, M)

**In short:** the allocator is a linear scan, which is fast to run but leaves some values in memory that could stay in registers.

**Underneath:**
- Live range splitting.
- Coalescing of copies.
- Better use of x86 addressing modes (`[base + index*8 + disp]`) and of `lea`.
- Measure with a profiler before choosing what to do.

---

## 3. Memory

### 3.1 Remove most reference count operations (P1, L)

**In short:** every time a reference is copied, a counter goes up and later goes down. Most of these operations can be proven useless.

**Underneath:**
- **Borrowing:** a parameter that the function never stores does not need its count raised.
- **Move at last use:** the last use of a variable can hand over its reference instead of copying it.
- **Fusion:** cancel an increment followed by a decrement on the same value.

Research such as Perceus (Koka) and Lean 4 shows this removes most count traffic. See `docs/RESEARCH.md`.

**Why:** it speeds up almost every program and helps reach Rust on `numbers`.

### 3.2 Cycles (P2, L)

**In short:** two values that point to each other are never freed, so a long-running server can slowly leak.

**Underneath:** reference counting cannot see cycles. There are three options:
- **(a)** A cycle collector that runs from time to time on suspect objects (trial deletion, as in Python and Swift's research).
- **(b)** Weak references, written explicitly by the programmer.
- **(c)** Compile-time rules that forbid more cycle patterns.

Option (a) keeps the language simple for models. Its cost is a pause, so it should be measured.

### 3.3 Value structs and stack allocation (P2, L)

**In short:** today every struct lives in the heap, even a small `Point { x, y }`.

**Underneath:** small structs that never escape could live in registers or on the stack and be copied instead of counted. This needs escape analysis and a second struct representation in the backend. The behavior a program sees must not change: today structs are references, so a value struct must not be changed through two names.

### 3.4 Return memory to the system (P3, S)

**In short:** freed memory is reused by the program but never given back to the operating system.

**Underneath:** release large empty regions with `munmap` or `VirtualFree` when a size class stays empty long enough.

---

## 4. Web and network

### 4.1 HTTPS server (P1, L)

**In short:** a Lychee program can call HTTPS sites, but it cannot serve HTTPS itself. A public website needs a proxy such as nginx or Caddy in front of it.

**Underneath:** the TLS 1.3 code exists only for the client side. A server needs:
- the server side of the handshake;
- signing with a private key (ECDSA P-256 is enough);
- loading certificate and key files (PEM);
- ideally, automatic certificates with ACME (Let's Encrypt).

On Windows, SChannel can also act as a server.

**Why:** it closes the case "an agent builds and deploys a whole site with nothing else".

### 4.2 WebSocket, cookies, sessions, uploads (P1, M)

**In short:** pieces almost every web app needs and that a model would otherwise write by hand, spending tokens and making mistakes.

**Underneath:**
- WebSocket: the upgrade handshake, frames and masking.
- Cookies: parsing and `Set-Cookie` with safe defaults.
- Signed session cookies, with HMAC from `std/crypto`.
- `multipart/form-data` parsing for uploads.
- Static file serving with correct types and caching headers.

### 4.3 Compression and HTTP/2 (P3, L)

**In short:** gzip makes pages smaller to send. HTTP/2 sends many requests over one connection.

**Underneath:**
- Deflate, compression and decompression, written in Lychee.
- HTTP/2 needs a binary framing layer and HPACK header compression. It is large, and HTTP/1.1 with keep-alive already serves most needs.

### 4.4 TLS 1.2 on Linux, revocation, missing intermediates (P2, M)

**In short:** some older servers speak only TLS 1.2, and those fail on Linux today.

**Underneath:** TLS 1.2 has a different handshake and key schedule. Supporting it safely means the ECDHE suites with AEAD ciphers only, no RSA key exchange and no CBC. Revocation (OCSP) and fetching missing intermediate certificates (AIA) are also absent. Windows does these through SChannel.

### 4.5 Package manager (P2, L)

**In short:** there is no way to download and reuse other people's Lychee code.

**Underneath:**
- `import "github.com/user/repo/file"` with a version.
- A lock file with content hashes.
- A cache of downloads.
- No central registry needed at first: git hosting is enough.

The HTTP client now exists, so this is possible. Simplicity matters more than features here, because every concept costs model tokens.

---

## 5. Concurrency

### 5.1 `select` and timeouts on channels (P2, M)

**In short:** a thread can wait on one channel only, and forever.

**Underneath:**
- `select` waits on several channels and takes the first one ready.
- `recv` gets a time limit.
- Channels get a capacity, so a fast sender cannot fill memory.

Under the hood this is a wait list per channel and a condition variable per waiting thread.

### 5.2 Non-blocking handlers (P2, L)

**In short:** on Linux, a slow request handler delays the other connections served by the same worker.

**Underneath:** each worker runs an epoll loop, and a handler that blocks stops the whole loop. There are two options:
- **(a)** Move slow handlers to a pool of threads.
- **(b)** Green threads: many lightweight threads with their own small stacks, switched by the runtime when they would block. Go does this. It is the cleaner model for a programmer and for a model, but it is a large change to the runtime.

### 5.3 Sharing large read-only data between threads (P3, M)

**In short:** values cross threads only as copies, which is safe but costs time for big data.

**Underneath:** a frozen value could be shared without copying, because nobody can change it. It would need an atomic count, used only for frozen values, so normal code stays fast.

---

## 6. Language

### 6.1 Interfaces (P3, M)

**In short:** there is no way to say "any type that can do X". Today generic code is checked again for each type it is used with.

**Underneath:** structural constraints such as `T: Show` (a type qualifies by having the functions) give errors at the definition instead of at each use. They were left out on purpose until model trials show they are needed. See `docs/RESEARCH.md`.

### 6.2 Remaining type gaps (P2, S)

**In short:** small things that surprise a model.
- `send(c, Nothing)` with a generic enum cannot infer the type yet.
- Calling a call result, `f(x)(y)`, is not supported.
- A captured variable cannot be reassigned.
- Floats lack formatting options.

**How:** fix each one, or give it a precise `fix:` hint, guided by trial logs.

### 6.3 Better error recovery in the compiler (P3, M)

**In short:** the compiler stops after one syntax error per function. The language server already recovers better.

**Underneath:** reuse the language server's recovery in normal compiles, so one run reports more errors. This also means fewer model round trips.

---

## 7. Standard library

### 7.1 What is still missing (P2, M each)

- **Dates and time zones:** formatting, parsing and zone data. `std/time` is basic.
- **Big math:** `std/math` exists, but there are no arbitrary-precision numbers outside crypto.
- **Unicode:** strings are bytes. There is no character iteration, case folding or normalization beyond ASCII.
- **Logging and command line arguments:** parsing helpers for flags.
- **Email (SMTP), image formats, compression:** wanted by real sites.
- **Templates:** auto-escaping by context (HTML, attributes, URLs, JavaScript).

Each module should be measured in tokens: a short API a model guesses right beats a complete one.

---

## 8. Database

### 8.1 Queries with joins, or a small SQL (P2, L)

**In short:** `std/db` finds rows by one field. It cannot combine tables.

**Underneath:** a plain SQL interface measured 14% more tokens than the function API, and its errors only show when the program runs. A join could be added to the function API: a `Query` that names a second table and the fields to match. It would be executed as an index nested-loop join.

### 8.2 Several programs and compaction (P2, M)

**In short:**
- only one program can open a database at a time;
- the file never gets smaller;
- a large transaction keeps all its pages in memory.

**Underneath:**
- A shared lock protocol, or a small server mode, for several programs.
- Vacuum: copy the live pages to a new file.
- Merging of half-empty pages.
- Spill of large transactions to the log before commit.

### 8.3 Faster indexed inserts (P3, S)

**In short:** inserting rows with indexes is 1.2 times slower than SQLite.

**Underneath:** batch the index updates in a transaction and sort them, so pages are touched once.

---

## 9. Tools

### 9.1 Debugger support (P2, L)

**In short:** when a program misbehaves, the only tool is `println`.

**Underneath:**
- Emit debug information: PDB or CodeView for Windows, DWARF for Linux. Then standard debuggers (WinDbg, Visual Studio, gdb, lldb) can show source lines, variables and stacks.
- A first step is stack traces with function names and lines when the program stops on an error.

### 9.2 Profiler (P3, M)

**In short:** see where a program spends its time.

**Underneath:** sampling the instruction pointer with a timer and mapping it back to functions, or emitting perf maps on Linux. It also guides the speed work in section 2.

### 9.3 Language server: formatting and workspace search (P3, M)

**In short:** the editor cannot format code or search symbols across the project.

**Underneath:**
- Port the formatter from `compiler/fmt.lych` into the Rust compiler, or run it through the self-hosted compiler.
- Index all files of a project for workspace symbols and references.
- Recheck only what changed, so big files stay fast (40 to 80 ms today for the largest).

---

## 10. Platforms

### 10.1 ESP32 and microcontrollers (P2, L)

**In short:** one goal was firmware for ESP32 boards with very little memory. The work was paused at a bytecode virtual machine prototype.

**Underneath:** two paths. They can be combined: the VM first, native code later.
- **(a)** A compact bytecode with a small interpreter in C on ESP-IDF. Programs stay small and can be loaded without flashing again.
- **(b)** Native code for RISC-V (ESP32-C3) and Xtensa (ESP32-S3). This means new backends after the IR.

The plan is in `docs/EMBEDDED.md`.

### 10.2 ARM64 and macOS (P2, L)

**In short:** Lychee runs only on x86-64 Windows and Linux. Apple computers, ARM servers and Raspberry Pi are not covered.

**Underneath:**
- A new instruction encoder for ARM64.
- A Mach-O file writer for macOS. macOS also requires code signing and has no stable system call interface, so it has to call `libSystem`.

### 10.3 WebAssembly (P3, M)

**In short:** run Lychee in the browser, next to the HTML a site serves.

**Underneath:** WebAssembly is a stack machine. The IR maps to it well, and memory is a single array, which fits the allocator.

---

## 11. Self-hosting

### 11.1 Code generator in Lychee (P3, L)

**In short:** the lexer, parser, formatter and type checker are already written in Lychee. The code generator is still in Rust.

**Underneath:** port `src/lower.rs`, `opt.rs`, `regalloc.rs`, `x64.rs`, `pe.rs` and `elf.rs`, about 5,000 lines. Then build the compiler with itself, and check that two generations produce identical executables. A partial port exists in a paused branch.

**Why:** it proves the language can carry large programs, and it is the best test of the compiler. Users get nothing directly from it.

---

## 12. Quality and trust

### 12.1 Much more code through the compiler (P1, M)

**In short:** the compiler has seen only the programs in this repository and a few model trials. Real users will find bugs.

**Underneath:**
- Fuzzing of the parser and checker with random and mutated programs. Part of this exists for the checker.
- Differential testing against the self-hosted checker.
- A corpus of larger example apps written by models.
- Running every example on both systems in CI.

### 12.2 Security review of TLS and crypto (P2, M)

**In short:** the TLS and crypto code is new and written from scratch. It passes official test vectors, but it has not been reviewed.

**Underneath:**
- Constant-time code paths, so no timing leaks of keys.
- Fuzzing of certificate and record parsing.
- A review of the certificate checks against the RFC 5280 and RFC 8446 rules.
- Until then, document it as not audited.

### 12.3 Windows thread pointer risk (P3, S)

**In short:** thread-local globals on Windows use a reserved slot in the thread's system block (`gs:[0x28]`). The documented alternative is slower.

**Underneath:** the Windows loader borrows that slot while it maps a DLL. Go used the same slot for years, but it is not a documented API. A test that loads DLLs from many threads would show whether it is safe. The fallback, `TlsAlloc`, costs about 4% on `trees`.

### 12.4 Stable language version (P3, S)

**In short:** the language changes every version, so code written today may need edits later.

**Underneath:** at 1.0, freeze the syntax and core library. Keep `lychee fix` rewrites for every later change, so models and users can update old code automatically.
