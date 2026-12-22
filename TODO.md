# TODO

Everything Lychee still lacks to reach its goals, as of version 0.14. The goals are five: an AI agent can build a whole website or system in Lychee, the programs are as fast as the fastest languages, a model spends fewer tokens in Lychee than in any other language, the same language runs everywhere, from microcontrollers to browsers and servers, and it is the safest language to write software in, with no loss of speed.

Each item says what is missing in plain words, how it works underneath, why it matters, and how it could be done. Sizes are rough: **S** is a few days of work, **M** one to two weeks, **L** a month or more.

Priorities:

- **P1**: blocks one of the five goals.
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
13. [Low level and interop](#13-low-level-and-interop)
14. [Data and other services](#14-data-and-other-services)
15. [Working with AI agents](#15-working-with-ai-agents)
16. [Distribution](#16-distribution)
17. [Documentation and community](#17-documentation-and-community)
18. [Math and heavy computation](#18-math-and-heavy-computation)
19. [Security](#19-security)

---

## 1. Proving the token goal

### 1.1 Measure a full agent session again on 0.10 (P1, M)

**Now** (0.14): with equal prompts a session costs 1.5 times one in Python on five tasks and 2.0 times on six new ones; the goal is not met. What is left is reasoning about a language the model was not trained on. Next: larger projects, where `lychee summary` is 5 to 21% of the source, larger models, and the skill together with the new specification.

**In short:** we do not know yet whether Lychee is cheaper for a model than Python. The last measurement said it was not.

**Underneath:** a model's cost is not only the program it writes. It also reads the specification, reads compiler errors, and rewrites code that failed. In version 0.9, Lychee programs were about 25% shorter than Python and failed less often. Even so, a whole agent session cost 8 to 11% more tokens, mostly because the model reads `SPEC.md` first. Version 0.10 grew `SPEC.md` from about 2,000 to 2,940 tokens. In exchange, closures and generics made the programs shorter (one report program went from 387 to 272 tokens, against 286 in Python).

**Why it matters:** this is the central promise of the project, and right now no measurement supports it.

**Progress** (0.13): measured with [docs/trials/sessions/run.py](docs/trials/sessions/run.py), five tasks with hidden tests and Claude Haiku. A session cost 3.3 times one in Python, and 2.7 times with the specification divided by module: the 8 to 11% above came from a harness whose own instructions hid the difference. All 30 Lychee programs were right. Still to do: larger models, longer tasks, work on existing code, and prompts that ask exactly the same of both languages.

**How:**
- Repeat the trials in `docs/trials` with the same tasks in Lychee and Python. Use several models, including small ones, and several runs per task.
- Count everything: input, output, errors read, and retries.
- Publish the result in the Scoreboard whichever way it goes.

### 1.2 Shrink what a model must read first (P1, M)

**Done** (0.14) for size: `lychee spec` is 2,375 tokens, with threads, packages, JSON of unknown shape and each module on demand.

**In short:** make the specification cheaper to read without making the model guess wrong.

**Underneath:** every token of `SPEC.md` is paid in every session. Three ideas could cut it:
- a short core specification, with module details loaded only when the program imports the module (`lychee summary std/x` already exists);
- examples that show several rules at once instead of one paragraph per rule;
- removing rules that the compiler can teach on the first error through its `fix:` hints.

**Progress** (0.13): `lychee spec` prints the language and the core library (3,150 tokens, from 4,450), and `lychee spec http` the section of a module. Sessions cost 16% less. Most of the remaining cost is reasoning and extra steps, not the text of the specification.

The skill in `SKILLS/lychee` lowers the cost by another 21% (0.90 to 0.70 US cents, against 0.31 in Python).

**How:** measure the first-try success rate and the total session tokens for each version of the specification, and keep the cheapest version that does not lower success.

### 1.3 Trials of the new features by models (P1, S)

**In short:** no model has written closures, generics, threads or database code in Lychee yet.

**How:**
- Give fresh models tasks that need these features, for example a parallel crawler, a typed cache, or a web app with persistence.
- Log every error.
- Turn each common mistake into a better `fix:` hint or into accepted alternative syntax, as was already done for habits from other languages.

**Progress:** a first round on 0.12 ([docs/trials](docs/trials/README.md#third-set-function-literals-generics-threads-and-the-database-012)): three Haiku sessions wrote a generic cache with function literals, a program with threads and a channel, and a notes program on std/db. All three work, with one failed run in 33 compiler calls. What they hit: `?V` instantiated with int (E014, see item 6.2), the result of `spawn` not named in the specification (fixed), and `db_update` with a struct overwriting fields left empty (now documented in docs/MODULES.md). Still to do: more sessions per task, a Python counterpart, a web app with persistence.

---

## 2. Speed

Current position (pinned to one core): Lychee is faster than Rust on allocation-heavy (`trees`) and text-and-map (`words`) programs. It is 1.25 times slower on pure calls and arithmetic (`numbers`) and 2.3 times slower on a pipeline of function literals. (After 0.12, on another machine: 1.2 and 1.5 times.)

### 2.1 Loop optimizations (P1, L)

**In short:** the compiler translates loops almost literally. Rust's compiler (LLVM) rewrites them to do less work.

**Underneath:** the missing passes are these.
- **Loop-invariant code motion:** compute once, before the loop, what does not change inside it.
- **Strength reduction:** replace `i * 8` by a running sum.
- **Induction variable simplification.**
- **Unrolling:** do several iterations per jump.

The IR in `src/ir.rs` and the passes in `src/opt.rs` are where they belong. Loops must first be recognized in the control flow graph, using dominators and back edges.

**Why:** this is most of the remaining gap on `numbers`.

**Done so far** (after 0.11): division and remainder by a power of two of a value the range pass shows is never negative are one shift and one mask (a loop of `i % 8` and `i / 16` went from 399 to 145 ms). Division by other constants was already a multiplication. After 0.12: lengths and element addresses, multiplications and float operations that do not change leave the loop (`opt::hoist`), and values at hand are reused (`opt::reuse`). Still missing: checked operations such as `i * n` in the inner loop of a matrix product, running sums in place of `k * n`, and unrolling.

### 2.2 Bounds check removal (P1, M)

**In short:** every `xs[i]` checks that `i` is inside the list. When the compiler can prove it, the check is wasted work.

**Underneath:** in `for i in 0..len(xs)` the index is always valid, as long as the list's length does not change inside the loop. A range analysis can track the known minimum and maximum of each integer and drop the check when it is proven safe. A check can also be hoisted out of a loop by checking the largest index once.

**Done** (0.13) for an index bounded by a loop or an `if` against the length of the same list, also through additions, subtractions and halving (`Ranges::below` in `src/opt.rs`). Not yet: a list whose length the loop may change through a call or `append`, a length kept in another variable than the list was made with (`make([]bool, n + 1)` and `j <= n`), and checking the largest index once before the loop.

### 2.3 Function literals without overhead (P1, M)

**In short:** `map(xs, x => x * 2)` is already compiled into a plain loop. A literal that captures variables still allocates an environment object each time it is created, and calls through function values are indirect.

**Underneath:**
- Escape analysis: a literal that never outlives the call that receives it can keep its environment on the stack.
- Inlining of small functions called through a known value.

**Measured** (0.13): the literals of `pipeline` are already copied into the loops of `map`, `filter` and `best`; its remaining gap (86 against 66 ms) is reference counts, objects of their own for each struct (item 3.3) and page faults, not calls. What is left here are the literals that are not copied: large ones, and those kept in variables.

### 2.4 Vector instructions (SIMD) (P2, L)

**In short:** modern processors can add 4 to 16 numbers in one instruction. Lychee uses one number per instruction.

**Underneath:** the cheapest wins come first. Byte searches (`find`, `split`, `contains`), copies and comparisons of strings can use SSE2 and AVX2 in the runtime, written by hand through new intrinsics. Then simple loop vectorization: loops with no dependency between iterations, over lists of int or float.

**Done in the runtime, without SIMD** (after 0.11): one-byte search tests 8 bytes per step with word arithmetic, longer patterns use Horspool's skip table with a linear fallback, and comparison, `upper` and `lower` work a word at a time. `find` of a byte in 7 MB went from 8.3 to 0.45 ms, of a 23-byte pattern from 14 to 2.1 ms. SSE2 would roughly double these again.

### 2.5 Faster cryptography (P2, M)

**In short:** the ciphers and the checks of the handshake are now within 1.7 times of OpenSSL, except RSA (4 times).

**Done** (0.13): AES-GCM, ChaCha20-Poly1305 and SHA-256 with AES, PCLMULQDQ, SHA and AVX2 instructions, chosen with CPUID, with the code in Lychee as fallback (`src/stubs/gen.py`).

**How:**
- **Done** (0.13): Montgomery products of 64-bit words, windows for ECDSA, X25519 and SHA-512 in machine code. A whole HTTPS request with a new handshake takes 0.88 ms, less than Python with OpenSSL.
- Left: `mulx` and `adx`, a squaring of its own for RSA, SHA-512 with AVX2.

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

**Done** (0.14), except values from maps and globals, and fields that the same function may assign: borrowed locals, lent arguments and moves (`src/borrow.rs`, `compiler/borrow.lych`). `pipeline` got only about 1% faster, so counts were not what separates it from Rust; the likely cause, not measured, is that each struct is a heap block of its own (item 3.3).

**In short:** every time a reference is copied, a counter goes up and later goes down. Most of these operations can be proven useless.

**Underneath:**
- **Borrowing:** a parameter that the function never stores does not need its count raised.
- **Move at last use:** the last use of a variable can hand over its reference instead of copying it.
- **Fusion:** cancel an increment followed by a decrement on the same value.

Research such as Perceus (Koka) and Lean 4 shows this removes most count traffic. See `docs/RESEARCH.md`.

**Progress** (0.13): parameters were already borrowed, and a returned local already moves. Loop variables and `b := xs[i]` now borrow from the list when no reachable code takes elements out of lists (`body_keeps` and `droppers` in `src/lower.rs`). Still missing: a local taken from a field (`n := node.next`) or a map, functions that change lists of another type than the one read, move at last use for arguments and for `append(xs, v)` of a new object, and calls through function values, which count as able to do anything.

**Why:** it speeds up almost every program and helps reach Rust on `numbers`.

### 3.2 Cycles (P2, L)

**In short:** two values that point to each other are never freed, so a long-running server can slowly leak.

**Underneath:** reference counting cannot see cycles. There are three options:
- **(a)** A cycle collector that runs from time to time on suspect objects (trial deletion, as in Python and Swift's research).
- **(b)** Weak references, written explicitly by the programmer.
- **(c)** Compile-time rules that forbid more cycle patterns.

Option (a) keeps the language simple for models. Its cost is a pause, so it should be measured.

### 3.3 Value structs and stack allocation (P2, L)

**Measured** (0.14): memory layout is what separated `pipeline` from Rust; the same Rust program with each struct in an `Rc` takes 252 ms, against 73 with plain structs and 96 for Lychee then. A header of one word closed about half of the gap. Structs stored inside lists would gain about 8 of the remaining 75 ms, for structs that no code ever changes, and cost the lead in `filter` and `sort`: designed in docs/BACKEND.md, not built.

**In short:** today every struct lives in the heap, even a small `Point { x, y }`.

**Underneath:** small structs that never escape could live in registers or on the stack and be copied instead of counted. This needs escape analysis and a second struct representation in the backend. The behavior a program sees must not change: today structs are references, so a value struct must not be changed through two names.

### 3.4 Return memory to the system (P3, S)

**In short:** freed memory is reused by the program but never given back to the operating system.

**Underneath:** release large empty regions with `munmap` or `VirtualFree` when a size class stays empty long enough.

---

## 4. Web and network

### 4.1 HTTPS server (P1, L)

**Done** (0.14), except automatic certificates (ACME). Also open: an outside audit, RSA keys, P-256 and X25519MLKEM768 key exchange, AES-256-GCM, OCSP stapling, `wss://` in `ws_connect`.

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

**Done in std/web:** cookies with safe defaults, signed session cookies (or sessions in std/db), CSRF tokens, urlencoded and `multipart/form-data` forms, static files with content types, ETag, Last-Modified and 304, routes with `:name` parts, and `web_serve` to run a handler with a database on one thread. See [docs/MODULES.md](docs/MODULES.md#stdweb) and [examples/app.lych](examples/app.lych).

**Still missing:**
- **Done** (0.13): WebSocket servers in `std/ws`, files sent in pieces, Range requests.
- **Done** (0.13): uploads streamed to files under the paths of `http_max_body`.
- A limit per client address, `wss://` in `ws_connect`, and compression (item 4.3).

### 4.3 Compression and HTTP/2 (P3, L)

**In short:** gzip makes pages smaller to send. HTTP/2 sends many requests over one connection.

**Underneath:**
- Deflate, compression and decompression, written in Lychee.
- HTTP/2 needs a binary framing layer and HPACK header compression. It is large, and HTTP/1.1 with keep-alive already serves most needs.

### 4.4 TLS 1.2 on Linux, revocation, missing intermediates (P2, M)

**In short:** some older servers speak only TLS 1.2, and those fail on Linux today.

**Underneath:** TLS 1.2 has a different handshake and key schedule. Supporting it safely means the ECDHE suites with AEAD ciphers only, no RSA key exchange and no CBC. Revocation (OCSP) and fetching missing intermediate certificates (AIA) are also absent. Windows does these through SChannel.

### 4.5 Plain TCP and UDP for programs (P2, S)

**In short:** sockets exist inside the standard library, but a program can only use them through HTTP. Writing a client for Redis, SMTP, MQTT or any custom protocol is not possible yet.

**Underneath:**
- A small public API: `tcp_connect(host, port) !Conn`, `read`, `write`, `close`, `tcp_listen`, and `udp_open`, `udp_send`, `udp_recv`.
- TLS on the same connection for protocols that need it.
- A server that listens on IPv6.

### 4.6 Package manager (P2, L)

**In short:** there is no way to download and reuse other people's Lychee code.

**Underneath:**
- `import "github.com/user/repo/file"` with a version.
- A lock file with content hashes.
- A cache of downloads.
- No central registry needed at first: git hosting is enough.

The HTTP client now exists, so this is possible. Simplicity matters more than features here, because every concept costs model tokens.

**Progress:** done in its minimal form. `lychee add github.com/user/repo@v1.2.0` downloads with git (or, for github.com without git, the archive over HTTPS with curl or PowerShell), writes `lychee.mod` and `lychee.lock` (exact commit and SHA-256 of the files) and locks the packages it needs; `lychee get` fills the cache from the lock; builds read only the cache and check the hash. Rules and reasons are in [docs/REFERENCE.md](docs/REFERENCE.md#packages) and [docs/RESEARCH.md](docs/RESEARCH.md#7-modules-and-packages). **Still open:** `lychee remove` and pruning of packages no longer needed, a registry or search, mirrors.

---

## 5. Concurrency

### 5.1 `select` and timeouts on channels (P2, M)

**Done** (0.14): `select(a, b, ms)`, `recv(c, ms)`, limits with `make(chan T, n)`, and `ws_messages`. The cost of these to plain `send` and `recv` is not measured yet.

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

### 5.3 A crash in one request must not stop the server (P1, M)

**In short:** if a request handler divides by zero or reads past the end of a list, the whole program stops, and every other user of the site loses the connection.

**Underneath:** a runtime error ends the process today. A server needs that error to end only the request:
- answer 500;
- log the message and the line;
- free or abandon that request's memory;
- keep serving.

Because threads share nothing, a worker thread can be restarted safely. The open question is how to recover the memory the handler held.

**Done** (after 0.10). Each request runs under a recover point: a runtime error answers 500, goes to stderr with the request, the place and the trace, and the worker goes on. The objects the failed handler held are abandoned; a worker whose failures have left more than 100,000 objects behind hands its socket to a new worker and ends, which returns its heap. 100,000 failing requests leave the server at 21 MB instead of 212 MB. Still open: the blocking API (`http_accept`, `http_read`) has no recover point. See [docs/RESEARCH.md](docs/RESEARCH.md#8-a-runtime-error-inside-a-server).

### 5.4 Graceful shutdown and signals (P2, S)

**In short:** Ctrl+C or a stop from the system kills the program at once. A server should finish the requests in progress, close the database and then exit.

**Underneath:**
- Catch SIGINT and SIGTERM on Linux and the console control event on Windows.
- Expose them as a channel the program can `recv` from.
- Make `http_serve` stop accepting and drain its connections.

**Done** (after 0.10), as `stopping() bool` rather than a channel: a signal handler cannot allocate or take a lock, and the Windows handler runs on a thread without globals, so both only set a word that `stopping()` reads. The first call takes over Ctrl+C, SIGTERM, SIGHUP and closing the console. `http_serve` stops accepting, answers the requests under way, closes idle connections and returns within 10 seconds; a program closes its database after it. Still open: a way to wait for the stop without polling (a channel fed by a watcher thread would do).

### 5.5 Sharing large read-only data between threads (P3, M)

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
- `f(x)(y)` and `fs[0](x)` work since 0.13. A function in a field of something that is not a plain variable needs parentheses, `(t.ops[i].run)(a, b)`; without them the message speaks of a function named `run`.
- `b := [1, 2.5]` is an error, and its hint suggests `int(x)`; `max(1, x)` with a float `x` is rejected; `[[], [1.0]]` fails even where the type is known.
- `f() or g() or 4`, with fallible `f` and `g`, is an error because `or` groups to the left, and its message does not suggest `f() or (g() or 4)`.
- A captured variable cannot be reassigned.
- Floats lack formatting options beyond `fmt(x, decimals)`.
- Found while writing ten math problems in Lychee and Python ([docs/problems](docs/problems)), in the order of the tokens they cost:
  - A function returns one value and an assignment sets one variable. `a, b = b, a + b` and `fn f() (int, int)` are the first thing a model writes; today each gets a message that says what to write instead. Two-value returns would also let `heap_pop` give the key with the item.
  - No big integers and no fractions (item 18.5): F(1000) and exact sums of fractions are written by hand, 250 tokens more than Python on one problem.
  - No stepped or descending range: `for j in i * i..n step i` is a `while` loop of four lines.
  - No unary `~` (the message says `x ^ -1`), no `**`, and `str` is not a function value (`map(xs, str)`).
- Found by the trials of 0.12 and while writing the playground examples:
  - Reading standard input to the end takes four lines: `read_line() or break` is a syntax error (`expected an expression, found keyword 'break'`), and `catch` does not apply to an optional. Allowing `break`, `continue` and `return` after `or`, or `for line in stdin_lines()`, would make it one.
  - `println(sort_ints(xs))` says `cannot convert nothing to str`; the message could say that `sort_ints` sorts in place and returns nothing.

**How:** fix each one, or give it a precise `fix:` hint, guided by trial logs.

### 6.3 Integer types and overflow (P2, M)

**In short:** the only integer types are `int` (64-bit, signed) and `byte`. There is no `u32`, `i16` or `u64`, and overflow wraps silently.

**Underneath:**
- Binary formats, network protocols, hashes and firmware registers all need exact widths and unsigned arithmetic. Today these are emulated with masks, which costs tokens and speed.
- Silent wrapping hides bugs. Options: trap on overflow in tests and debug builds, or always, as Swift does. Add explicit `wrapping_add` style functions for code that wants wrapping. **Done** (after 0.10): always, see item 19.1.

### 6.4 Compile-time evaluation and fixed-size arrays (P3, M)

**In short:** tables computed once (CRC tables, lookup tables) are built at run time today, and there are no fixed-size arrays such as `[16]byte`.

**Underneath:** evaluate `const` expressions and pure functions in the compiler and place the result in the data section. Fixed-size arrays can live inline in structs and on the stack, with no allocation and no length field.

### 6.5 Typed JSON and data mapping (P1, M)

**In short:** turning JSON into a struct, and a struct into JSON, is written by hand field by field. Every web API needs this, and it is where a model spends many tokens.

**Underneath:** let the compiler generate the conversion for any struct: `json_decode[User](text)` and `json_encode(user)`, with field names taken from the struct and optional fields mapped to `?T`. This is code generation from type information that the checker already has. The same idea serves database rows (`std/db`) and form data.

**Progress:** done for JSON, forms and flat database rows. `json_decode[T]`, `json_encode`, `form_decode[T]`, `web_form[T]` in std/web, `db_insert` and `db_update` with a struct, `db_select_as[T]` and `db_row_as[T]`; calls may give type arguments explicitly; the conversions are written by the checker per type and mirrored in `compiler/check.lych`. Decisions and measurements in [docs/RESEARCH.md](docs/RESEARCH.md) section 6. Still open:
- Optional numbers and bools (`?int`, `?float`, `?byte`, `?bool`) exist since 0.13, also in JSON, where `null` or a missing key gives `none`. Database rows and forms take them too.
- No way to rename a field; keys that are Lychee keywords need a `Json` field. Measured not to be worth a tag for now.
- Database rows are flat; nested values have to be stored as JSON text by hand. Nested forms (`a[b]=1`, repeated keys as lists) are not read.

### 6.6 Modules fit for libraries: private names and namespaces (P1, M)

**In short:** today `import "file.lych"` pastes all of a file's names into one shared namespace. Two libraries that both define `parse` cannot be used together (error E015), a library cannot hide its helper functions, and only the standard library may use the reserved `__` prefix for private names.

**Underneath:**
- **Private by default or by marker.** Names starting with `_` stay inside their file, so a library can change its internals without breaking users. The checker already knows each function's file, so this is a lookup rule plus a diagnostic.
- **Namespaces with no extra tokens in the common case.** Keep plain names when they are unique, and resolve clashes with a prefix: `import "github.com/a/csv" as csv`, then `csv.parse(...)`. The compiler can suggest the prefix in the `fix:` of E015.
- **A library manifest** (`lychee.mod`: name, version, minimum compiler version), read by the package manager (item 4.6).
- **Documentation and tests travel with the library:** `lychee summary` and `lychee doc` (item 9.3) work on any library, so a model learns a library from its summary instead of reading its source. That is the cheapest way in tokens.
- **Stable interfaces between versions:** a check that warns when a new version of a library removes or changes a public function.

**Progress:** private names (`_name`, seen only in their file, E052), `import "x" as a` with `a.name`, `a.Type`, `a.Type{...}`, `a.Variant` and `a.Variant(x)` arms, clashes reported where the name is used with a fix that suggests `as` (E015), a file's own names winning over imported ones, `x.f()` finding `f` in the file of x's type, `lychee.mod` and `lychee summary` of any file or package (public names only). The language server and the self-hosted checker follow the same rules. **Still open:** `lychee doc` and the interface check between versions.

### 6.7 Better error recovery in the compiler (P3, M)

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

**First step done** (after 0.10). Every executable carries a table of its functions (code range, frame size, prologue, the line of each call), and a runtime error prints the calls that led to it, read from that table with no cost while the program runs. Functions that were inlined show under their caller's name. Debug information for debuggers (PDB, DWARF) is still to do.

### 9.2 Profiler (P3, M)

**In short:** see where a program spends its time.

**Underneath:** sampling the instruction pointer with a timer and mapping it back to functions, or emitting perf maps on Linux. It also guides the speed work in section 2.

### 9.3 `lychee fmt`, `lychee doc` and test tools (P2, M)

**In short:** there is no formatter command, no generated documentation, and the test runner has no filters, coverage or benchmarks.

**Underneath:**
- `lychee fmt` from the formatter already written in `compiler/fmt.lych`.
- `lychee doc`, which turns the `//` comments above functions into pages; `lychee summary` is already a start.
- Test filters by name, code coverage, property-based tests (random inputs) and a `bench` block that times code the way `test` checks it.

### 9.4 Compile speed for big projects (P3, M)

**In short:** each build compiles everything from scratch. That is fast today because programs are small, but it will not scale.

**Underneath:** cache the checked and lowered form of each module, keyed by a hash of its source and of what it imports, and rebuild only what changed. Parallel compilation of functions is possible because they are independent after checking.

### 9.5 Language server: formatting and workspace search (P3, M)

**In short:** the editor cannot format code or search symbols across the project.

**Underneath:**
- Port the formatter from `compiler/fmt.lych` into the Rust compiler, or run it through the self-hosted compiler.
- Index all files of a project for workspace symbols and references.
- Recheck only what changed, so big files stay fast (40 to 80 ms today for the largest).

---

## 10. Platforms

**Goal:** one language for every place code runs: microcontrollers, phones, browsers, desktops and servers. The same source should build for each target, and the compiler should say exactly which features a target lacks.

Today Lychee runs on x86-64 Windows and x86-64 Linux only.

### 10.1 A portable compiler architecture (P1, L)

**Done** (0.14) for systems: `compiler/target.lych`, errors for what a target lacks, and "Adding a target" in docs/BACKEND.md. Left: triples and other instruction sets.

**In short:** before adding many targets, the compiler must be shaped so that a new target is a small, separate piece of work, not a rewrite.

**Underneath:** split the work into three layers.

- **Backends by instruction set**, below the IR. Each is an instruction selector, a register description and an encoder: x86-64 (done), ARM64, ARM Thumb-2, RISC-V (RV32 and RV64), Xtensa, WebAssembly, and later AVR.
- **Object formats**: PE (done), ELF (done, static only), Mach-O, Wasm modules, raw binary and Intel HEX for chips.
- **Runtime layers by system**, in Lychee, like `std/os_windows.lych` and `std/os_linux.lych` today. Each layer defines the same `__os_*` functions: Windows, Linux, macOS, the BSDs, Android, iOS, WASI, the browser, FreeRTOS/ESP-IDF, and bare metal with no system at all.

Then a target is a triple such as `riscv32-esp32c3-baremetal` or `arm64-macos`, chosen with `--target`.

**Also needed:**
- **Capability checks.** A target declares what it has: files, threads, network, floats in hardware, heap size. Using `std/fs` on a chip without files must be a compile error with a clear `fix:`, not a crash.
- **A portable intermediate.** Every backend shares the same optimizations, so speed work in section 2 helps every target at once.
- **Testing every target in CI with emulators:** QEMU for ARM, RISC-V and Xtensa, Wasmtime for WASI, and a headless browser.

### 10.2 Microcontrollers (P1, L)

**Progress** (after 0.13): works in a simulator for the ESP32-C3: RV32IMC generator, system layer, `std/chip`, simulator in Lychee. Missing: a test on a real chip, clock, interrupts, sleep, device libraries, radio, smaller list elements, and Xtensa for the ESP32-S3.

**In short:** run Lychee firmware on chips with a few hundred kilobytes of RAM or less. That covers the ESP32 family, STM32 and other Cortex-M boards, Raspberry Pi Pico (RP2040 and RP2350), nRF52 and nRF53, and even 8-bit AVR (Arduino Uno). The ESP32 work is paused at a bytecode virtual machine prototype.

**Underneath:**
- **Two delivery forms.**
  - Native code per chip, the fastest form.
  - A compact bytecode with a tiny interpreter, for chips without a backend yet and for updating programs without reflashing.
- **Instruction sets:** RISC-V RV32IMC (ESP32-C3/C6/H2, GD32V, CH32V), Xtensa LX6/LX7 (ESP32, ESP32-S3), ARM Thumb-2 (Cortex-M0+/M3/M4/M7/M33), and AVR as a stretch.
- **Memory with no operating system:**
  - a fixed heap given at link time, with reference counting kept, because it is deterministic, which suits firmware;
  - stack and heap limits checked at compile time where possible;
  - no allocation in interrupt handlers.
- **Hardware access:**
  - volatile register reads and writes (item 13.3);
  - interrupts declared as functions;
  - a small portable layer for GPIO, timers, I2C, SPI, UART, ADC and PWM, so the same program runs on different boards;
  - board files that describe pins and peripherals.
- **Vendor SDKs:** on ESP32, link with ESP-IDF to get Wi-Fi, Bluetooth and FreeRTOS tasks. Elsewhere, run bare metal or on Zephyr or FreeRTOS. Threads (section 5) map to RTOS tasks.
- **Tooling:** `lychee flash` and `lychee monitor` for each board family, and a size report that shows flash and RAM used by each function.
- **Low memory:** dead code removal (item 16.3), no runtime parts a program does not use, and integer types of exact width (item 6.3).

The plan and its open questions are in `docs/EMBEDDED.md`.

### 10.3 Web browsers (P1, M)

**Done** (0.14): the backend, the WASI layer, `std/js` and the playground on compiled code. Left: threads on Web Workers, a small UI library, tests in Firefox and Safari.

**In short:** run Lychee in the browser, so a site's front end and back end can be written in one language.

**Underneath:**
- **A WebAssembly backend.** Wasm is a stack machine with one linear memory, which fits the IR and the allocator. Tail calls and reference counting need care: Wasm has no stack scanning, but Lychee does not need it.
- **A browser runtime layer:**
  - DOM access, events, `fetch` and timers, through small JavaScript glue generated by the compiler;
  - threads mapped to Web Workers, where the browser allows it.
- **Output size matters on the web:** dead code removal and a size budget for "hello world" (a few kilobytes).
- **A small UI library** for building pages: components, state and events. It should be designed by the same token measurements as the rest of the language.

**Progress:** the compiler itself runs in the browser (`wasm32-wasip1`), and `src/interp.rs` runs programs there by interpreting the optimized intermediate form against a flat memory with the native object layout. It is 25 to 70 times slower than native code and has no DOM access, so it is a playground, not this item. It does give a WebAssembly backend a reference to compare against: the same IR, the same memory layout, and 27 test suites that already pass on it.

### 10.4 Servers and desktops (P2, L)

**In short:** cover every common server and desktop system.

**Underneath:**
- **ARM64 on Linux and Windows:** cloud servers such as AWS Graviton, and Windows on ARM laptops.
- **macOS on Intel and Apple Silicon:** a Mach-O writer, calls through `libSystem` (macOS has no stable system call interface), and ad-hoc code signing, which Apple Silicon requires.
- **FreeBSD, OpenBSD and NetBSD:** small layers, since they are close to Linux.
- **Containers:** a static Linux binary already runs in an empty container image. Document it and give a template.
- **WASI:** WebAssembly outside the browser, for serverless platforms and sandboxes (Cloudflare Workers, Fastly, Wasmtime).

### 10.5 Phones (P3, L)

**In short:** Android and iOS apps.

**Underneath:**
- **Android:** ARM64 Linux with the Android system library (Bionic). An app needs a Java or Kotlin shell, so Lychee would produce a native library (item 13.2) called through JNI.
- **iOS:** ARM64 Mach-O, a static library linked into an Xcode project, and Apple signing.
- In both, the UI either stays native or uses a web view with the browser target (item 10.3).

### 10.6 GPUs and accelerators (P3, L)

**In short:** run number-heavy code on graphics cards.

**Underneath:** compile a restricted subset of Lychee (no allocation, no strings) to SPIR-V for Vulkan or to WGSL for WebGPU, the same way other languages offer GPU kernels. This is far from the current goals and is listed so it is not forgotten.

---

## 11. Self-hosting

### 11.1 Code generator in Lychee (P3, L)

**Done** (0.14): the compiler in Lychee does everything that the one in Rust does. What still uses Rust (release and CI builds, comparison tools, 18 cargo tests) and the order of removing it are in [docs/SELFHOST.md](docs/SELFHOST.md) under "What remains".

**In short:** the lexer, parser, formatter and type checker are already written in Lychee. The code generator is still in Rust.

**Underneath:** port `src/lower.rs`, `opt.rs`, `regalloc.rs`, `x64.rs`, `pe.rs` and `elf.rs`, about 5,000 lines. Then build the compiler with itself, and check that two generations produce identical executables. A partial port exists in a paused branch.

**Done** (0.13): `compiler/` holds the whole compiler. lyc1 (built by the compiler in Rust), lyc2 (built by lyc1) and lyc3 (built by lyc2) are the same file on both systems, and lyc2 passes the test suite. A change in a ported file of `src/` must be made in both; CI compares executables.

**To replace the compiler in Rust** these are still missing in Lychee: the language server (2,600 lines of Rust), the interpreter and a WebAssembly back end for the playground, packages (780), the MCP server (360), `upgrade` (270), `summary` (170), `new`, `spec` and `--json`; and a way to put files inside an executable, since `lyc` reads `std/` from the disk. A release would then be built by the release before it.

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

**Progress** (0.13): `tests/tools/fuzz_check.py` damages the programs of the repository, half of them only in names, types and values, and compares the compilers in Rust and in Lychee. It found a stack overflow on nested code, a crash on JSON structs with an unknown field type, and differences between the compilers. CI runs 1,500 programs each time. Larger applications written by models are still missing.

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

---

## 13. Low level and interop

### 13.1 Calling C libraries on Linux (P2, L)

**In short:** on Windows a program can call any DLL with `extern`. On Linux it cannot call C libraries at all, because executables are static and do not load shared libraries.

**Underneath:**
- Either a dynamic ELF that loads `libc.so` and others through the system loader, with the System V calling convention for `extern` functions, or a small loader written in Lychee.
- This opens SQLite, GPU drivers, image libraries and anything else written in C. It must stay optional, so simple programs keep their static, dependency-free form.

### 13.2 Producing libraries (P3, M)

**In short:** Lychee can only produce programs, not libraries that other languages can call.

**Underneath:** write DLL and `.so` files with an export table, and a way to mark functions as exported with the C calling convention. This lets Lychee code be used from Python, Node or C.

### 13.3 Raw memory and inline assembly for systems code (P3, M)

**In short:** pointer access and special instructions exist only as intrinsics reserved for the standard library. Drivers, firmware and high-speed code need them in user programs too.

**Underneath:** an explicit `unsafe` block that allows pointer reads and writes, volatile access (needed for hardware registers) and a small inline assembly form. Normal code stays safe, and the unsafe parts are easy to find and review.

---

## 14. Data and other services

### 14.1 Clients for common databases and services (P2, L)

**In short:** real systems often talk to PostgreSQL, MySQL, Redis or S3-style storage. Lychee has its own embedded database but no clients for these.

**Underneath:** each is a wire protocol over TCP, sometimes with TLS. PostgreSQL's protocol is well documented, and Redis's protocol (RESP) is very small. They depend on item 4.5 (plain TCP) and benefit from item 6.5 (typed data mapping).

### 14.2 Email, images, compression, archives (P3, M each)

**In short:** sending email (SMTP), reading and resizing images (PNG, JPEG), gzip and zip files are common needs of websites and systems.

**Underneath:** each is a self-contained module written in Lychee. Deflate is shared by gzip, zip and PNG, so it should come first.

---

## 15. Working with AI agents

### 15.1 Ready-made setup for coding agents (P1, S)

**In short:** the language is designed for AI agents, but an agent has to be told by hand where the specification is and how to run the compiler.

**Underneath:**
- A ready instruction file (`AGENTS.md`, `CLAUDE.md` and similar) that `lychee init` writes into a new project.
- An `llms.txt` on the website.
- An MCP server or plugin exposing `check`, `run`, `test` and `spec` as tools, with compact, structured output.

The fewer tokens it takes to get started, the better the session cost in item 1.1.

**Status:** partly done. `lychee new` writes `AGENTS.md` and a `CLAUDE.md` that points to it, and `llms.txt` is at the repository root. `lychee mcp` (0.13) serves `spec`, `summary`, `check`, `test` and `run` over the Model Context Protocol, and `lychee new` writes an `.mcp.json`. Still to do: measure a session with the tools against one with the command line (item 1.1).

### 15.2 Machine-readable diagnostics (P2, S)

**In short:** errors are lines of text. Agents and tools would read them more reliably as structured data.

**Underneath:** a `--json` flag for `check`, `test` and `run` that prints code, position, message and a structured fix (text to insert or replace). An agent could then apply fixes without spending a model call. This is the same data the language server already uses for quick fixes.

**Status:** done. `--json` lines carry `edits`, taken from the quick fixes of the language server (docs/REFERENCE.md, JSON diagnostics).

### 15.3 Project templates (P2, S)

**In short:** `lychee new site`, `lychee new api` or `lychee new cli` would give a model a working skeleton instead of writing one.

**Underneath:** templates embedded in the compiler, each tested in CI, each following the patterns that trials show models get right.

**Status:** done. `lychee new site|api|cli|worker <dir>`; CI checks and tests every template.

---

## 16. Distribution

### 16.1 Releases and installation (P1, S)

**In short:** to use Lychee today you need Rust installed and must build the compiler yourself.

**Underneath:**
- Tagged releases on GitHub with ready binaries for Windows and Linux, built by CI.
- A one-line install script.
- Later, packages for winget, Scoop, Homebrew and apt.
- A `lychee upgrade` command.
- A changelog with every release.

**Status:** done except the package managers. The release workflow, `install.ps1`, `install.sh`, `lychee upgrade` and CHANGELOG.md are in place, and releases 0.11.0 and 0.12.0 are published with binaries for Windows and Linux.

### 16.2 Antivirus and code signing on Windows (P2, S)

**In short:** executables written directly by a custom compiler are often flagged by antivirus programs and by SmartScreen, because they look unusual and are unsigned.

**Underneath:**
- Make the PE files look standard: correct checksum, a rich header is not needed, a version resource, a manifest.
- Sign the compiler releases with a code-signing certificate.
- Report false positives to the vendors. Test with Windows Defender in CI.

### 16.3 Smaller executables (P3, S)

**In short:** "hello world" is 5.5 KB, and a guestbook site is 27 KB. That is already small, but the runtime parts that a program does not use (threads, for example) are always included.

**Underneath:** a reachability pass over the whole program that drops unused runtime and library functions, including those reached only through the thread machinery.

---

## 17. Documentation and community

### 17.1 Website, tutorial and playground (P2, M)

**In short:** documentation lives only in the repository. There is no website, no tutorial for people, and no way to try the language without installing it.

**Underneath:**
- A static site generated from `SPEC.md`, `docs/REFERENCE.md` and the module docs.
- A tutorial that builds one small app step by step.
- A playground: a server that compiles and runs code in a sandbox, or a browser version once WebAssembly exists (item 10.3).

**Status:** the site and the playground are done: https://martindevbr.github.io/lychee/, made from the repository by `site/build.py` and published on every push. The playground runs the real compiler as WebAssembly with an interpreter of the intermediate form ([docs/PLAYGROUND.md](docs/PLAYGROUND.md)). Still missing: the tutorial that builds one app step by step, and a search over the documentation.

### 17.2 Contributing and governance (P3, S)

**In short:** there is no guide for people who want to help, no issue templates and no stated rules for changes to the language.

**Underneath:**
- `CONTRIBUTING.md` with how to build, test and propose changes.
- Issue and pull request templates.
- A short process for language changes that requires a measurement (tokens, first-try success, speed) for each change, as the project already does internally.

---

## 18. Math and heavy computation

**Goal:** solving equations, simulations, statistics and other number-heavy work should be short to write and as fast as C with tuned libraries. Today `std/math` has the basic functions, floats print with up to six decimals, and there is no vector, matrix or solver type.

**Done** (after 0.11): `std/math` follows fdlibm and is within 1 unit in the last place on every function (2 on `sinh` and `tanh`), with `tests/tools/math_accuracy.py` measuring it against mpmath; floats print as the shortest text that reads back and parse to the nearest float; the rules of every number operation are written down in docs/REFERENCE.md and tested against Python by `tests/tools/difftest.py`. Whole-number helpers (`ipow isqrt pow_mod inv_mod is_prime choose`), a priority queue and a deque exist. A call of `sin` or `exp` costs 35 to 55 ns, several times C, because of item 18.1.

### 18.1 Fast float arithmetic in the compiler (P1, M)

**In short:** before any math library, the compiler itself must make float code fast.

**Underneath:**
- Keep floats in SSE/AVX registers across whole loops, and use fused multiply-add (FMA), which does `a * b + c` in one step and with one rounding.
- Inline `sqrt`, `abs`, `floor`, `min` and `max` as single instructions.
- An opt-in "fast math" block that allows reordering of float operations (which changes the last digits of results), so sums and dot products can be vectorized.
- Vectorized `sin`, `cos`, `exp` and `log` with known error bounds, written in Lychee.

**Progress** (0.13): floats live in xmm registers unless they are live across a call, `sqrt` is one instruction, and comparisons branch directly. `docs/bench/floats.lych` takes 1.3 times the time of Rust; it was 3.8. Still missing: FMA, `floor` and the others as instructions, float registers that survive calls, constants kept in registers inside loops, and everything vectorized.

### 18.2 Vectors and matrices (P1, L)

**In short:** a matrix type with the usual operations, so `c := a * b` is one line and runs at the speed of tuned libraries such as OpenBLAS or Intel MKL.

**Underneath:**
- **Storage:** a dense `Mat` type with flat storage (one block of memory, rows and columns, a stride), plus small fixed vectors (`Vec2`, `Vec3`, `Vec4`) stored inline for graphics and physics.
- **Operators:** this needs operator overloading for library types, or a few built-in operators on these types.
- **Matrix multiply speed** comes from three techniques that libraries like OpenBLAS use:
  - blocking the work into tiles that fit the processor caches;
  - packing the tiles into contiguous memory;
  - a hand-tuned inner kernel with SIMD and FMA.
  This is about 30 times faster than the naive triple loop on large matrices.
- **Threads:** large operations split across cores automatically, using the shared-nothing threads with read-only sharing (item 5.5).

**Done** (0.13) in `std/linalg`, with a kernel in machine code (AVX2 and FMA). Left: a faster SVD and blocked QR (2 to 10 times behind NumPy), eigenvalues of non-symmetric and sparse matrices.

### 18.3 Equation solvers (P1, L)

**In short:** ready, fast functions to solve equations, so a model calls `solve(a, b)` instead of writing (and getting wrong) a numerical method.

**Underneath:**
- **Linear systems:** LU decomposition with pivoting (`solve`, `inverse`, `det`), Cholesky for symmetric positive matrices, QR and least squares for fitting data. Sparse matrices with conjugate gradient for large systems such as physics meshes.
- **Eigenvalues and SVD:** for statistics, principal component analysis, vibration analysis and recommendation systems.
- **Nonlinear equations:**
  - roots of one function: bisection, Brent, Newton;
  - systems of equations: Newton with a line search;
  - polynomial roots.
- **Differential equations:** Runge-Kutta 4 and adaptive Dormand-Prince for ordinary differential equations, and an implicit method for stiff problems such as chemistry and circuits.
- **Optimization:**
  - minimizing a function: gradient descent, L-BFGS, Nelder-Mead;
  - linear programming with simplex, for planning and scheduling problems.
- **Integration and interpolation:** adaptive quadrature, splines.

Each solver should report failure through `!` (a singular matrix, no convergence) instead of returning wrong numbers.

**Done** (0.13) in `std/solve`. Left: stiff differential equations and linear programming.

### 18.4 Automatic differentiation (P2, M)

**In short:** compute exact derivatives of a function written in normal code, without doing calculus by hand. Optimizers, physics and machine learning all need this.

**Underneath:** forward mode with dual numbers is simple and works through generics: run the same function with a number type that carries its derivative. Reverse mode, which is what neural networks use, records operations and replays them backwards, and fits large problems better. Because the compiler sees the whole program, it could also generate derivative code at compile time, as Enzyme does for LLVM.

### 18.5 Exact and big numbers (P2, M)

**In short:** some problems need numbers larger than 64 bits or results without rounding: money, cryptography, number theory, exact fractions.

**Underneath:**
- `BigInt`, an arbitrary-precision integer with fast multiplication (Karatsuba, then FFT-based for huge numbers). The crypto module already has big-number code to start from.
- `Rational` for exact fractions.
- `Decimal` for money, with exact decimal rounding rules, so that `0.1 + 0.2` is exactly `0.3`.

### 18.6 Symbolic math (P3, L)

**In short:** work with formulas as formulas: simplify `2x + 3x` to `5x`, differentiate, solve `x^2 - 4 = 0` exactly to get `x = 2` or `x = -2`.

**Underneath:** an expression tree with rewrite rules, polynomial arithmetic, and exact solving of linear and polynomial equations. A model can use it to check its own algebra. A smaller first step: a function that compiles a formula given as text into fast code at run time.

### 18.7 Signals, statistics and random numbers (P2, M)

**In short:** common building blocks of data and engineering work.

**Underneath:**
- **FFT** (fast Fourier transform) for audio, images and fast convolution. It is also used by big-number multiplication.
- **Statistics:**
  - mean, variance, percentiles, correlation and linear regression;
  - histograms;
  - common distributions (normal, Poisson, binomial), with sampling and their probability functions.
- **Random numbers:** a fast, good generator such as xoshiro or PCG, separate from the cryptographic one, with seeds for reproducible results. Partly done: `random(n)` is unbiased, `random_seed(n)` repeats a sequence and `random_float()` exists; the generator is still xorshift64*, and there are no distributions.

### 18.8 The compiler helping with heavy computation (P2, L)

**In short:** beyond libraries, the compiler can speed up math code that people write themselves.

**Underneath:**
- **Parallel loops:** a `for` marked as independent (`par for i in 0..n`) splits across cores. The compiler checks that iterations do not write to the same data.
- **Memoization:** remember the results of a pure function for repeated arguments, as an opt-in marker.
- **Tail calls:** recursive algorithms run without growing the stack.
- **Specialization by constant:** a function called with a constant size (a 3x3 matrix, for example) is compiled for that size, with loops fully unrolled.
- **GPU offload** for large array math, using the GPU backend of item 10.6.

### 18.9 Measuring it (P1, S)

**In short:** each piece above needs proof that it is fast and correct.

**Underneath:**
- Benchmarks against C with OpenBLAS, NumPy, Julia and Rust (nalgebra and ndarray) on matrix multiply, solve, FFT and an ODE.
- Accuracy tests against known solutions and reference results, such as the NIST statistical reference datasets.
- Results go to the Scoreboard like every other measurement.

---

## 19. Security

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

### 19.1 Integer overflow (P1, S)

**In short:** `9223372036854775807 + 1` silently becomes a large negative number. This class of bug leads to wrong sizes, wrong prices and security holes.

**Underneath:** trap on overflow, with the line number, for `+ - *` on `int`, and offer explicit wrapping functions. The cost is one `jo` instruction after the operation, which the processor predicts as not taken. Range analysis (item 2.2) removes it where the result is provably in range, as Swift and checked Rust builds show.

**Done** (after 0.10). `+ - *`, the compound assignments, negation, `int(float)` out of range and shifts by 64 or more stop the program; `wrapping_add`, `wrapping_sub` and `wrapping_mul` wrap. A range pass (`opt::ranges`) removes the checks that constants, bytes, lengths, masks, loop counters and loop tests make unnecessary. The internal `__` functions of the standard library are not checked. Measured cost: 0 to 1% on four of the five benchmarks, 3 to 4% on `numbers`, where `fib(n - 1) + fib(n - 2)` adds two call results that cannot be bounded; see the README Scoreboard.

### 19.2 Clear stop on stack overflow (P2, S)

**In short:** very deep recursion stops the program with no message (exit code 127 on Windows). Memory is protected by a guard page, so nothing is corrupted, but the user is not told what happened.

**Underneath:** catch the fault on the guard page with a vectored exception handler on Windows, and with a signal handler on an alternate stack on Linux. Print "stack overflow in function f at line n", and give threads a configurable stack size.

**Done** (after 0.10), except the configurable stack size. Every thread reports `stack overflow in f` with the trace (a vectored handler and `SetThreadStackGuarantee` on Windows, `sigaltstack` and SIGSEGV on Linux); an access to memory that does not exist from the program's code is reported the same way. Inside an `http_serve` handler the overflow is recovered like any runtime error.

### 19.3 Address space randomization (ASLR) (P1, M)

**In short:** programs are always loaded at the same address, which makes some attacks easier when another bug exists (for example in C code called through `extern`).

**Underneath:**
- Windows: emit base relocations and set the DYNAMIC_BASE and HIGH_ENTROPY_VA flags.
- Linux: produce static position-independent executables (static-pie) that relocate themselves at startup.
- The cost at run time is close to zero, since x86-64 code can address data relative to the instruction pointer.
- Add control flow protection (Intel CET shadow stack and IBT, Windows CFG) for indirect calls.

**Done** (0.13) for the first three: `tests/tools/check_aslr.py` checks on both systems that the address changes. Control flow protection is open; the recover points of `__guard`, which move the stack pointer back, would have to work with a shadow stack.

### 19.4 Safe boundaries for unsafe code (P1, M)

**Done** (0.14) with the checking mode, fuzzing of every parser and a list of the files that use raw memory; left: the `unsafe` mark.

**In short:** the standard library uses raw memory intrinsics (`__ld`, `__st`) and `extern` calls. A bug there breaks every guarantee above.

**Underneath:**
- Keep all raw access in a small, audited set of files.
- Mark it with `unsafe` (item 13.3), so tools can list it.
- Fuzz every parser that reads outside data: HTTP, JSON, TLS records, X.509, URL, CSV, the database file format.
- Run the test suites under a checking mode where intrinsics verify their bounds.

### 19.5 Cryptography and TLS audit (P1, M)

**Done** (0.14) by the project itself: [docs/SECURITY-REVIEW.md](docs/SECURITY-REVIEW.md). Open: an outside audit, outside attack suites, revocation.

**In short:** the TLS and crypto code is new. It passes official test vectors, but nobody has reviewed it for attacks.

**Underneath:**
- **Constant time:** check that secret data never decides a branch or a memory address. The AES tables are a known risk for cache timing attacks. AES-NI (item 2.5) removes it.
- **Hostile input:** fuzz the handshake, certificate and record parsing with broken inputs.
- **Known attacks:** test against suites of known TLS attacks.
- **Rules:** verify the certificate checks against RFC 5280.
- Until reviewed, document it as unaudited.

### 19.6 Web safety by default (P1, M)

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

### 19.7 Denial of service (P2, M)

**In short:** an attacker should not be able to stop a server with cheap requests.

**Underneath:**
- **Crashes:** one failing request must not stop the server (item 5.3).
- **Map hashing:** done after 0.11. Every hash mixes in a number that differs in each run and each thread (clock, heap and stack addresses), and text is hashed a word at a time. It is not SipHash: it stops keys prepared in advance, not an attacker who can time many requests against one process.
- **Leaks:** cycles must not leak memory in long-running servers (item 3.2).
- **Regex:** verified after 0.11. One search takes time in line with the text on `(a*)*b`, `(a|aa)+$`, `(a+)+$`, `(.*)*x` and twenty more (`tests/tools/regex_linear.py`: 3 to 10 ms for 100,000 bytes). Still quadratic: `regex_find_all` when each of n matches reads to the end of the text (`a*b|a` on a run of `a`), and a pattern that grows with the text, which the limit of 100,000 instructions refuses.
- **Requests:** done for size (head, header count, body) and, where a worker serves one connection (Windows), for silent clients. Missing: an idle and slow-request timeout in the Linux event loop, and a cap on connections per client address. `password_check` refuses hashes that ask for more than ln=20, r=32 or p=16, so stored text cannot make a login take minutes.

### 19.8 Capabilities and least privilege (P2, L)

**In short:** a program, or a library inside it, should only be able to do what it was allowed to do.

**Underneath:**
- **The manifest declares what is allowed:** network, files and which paths, processes, environment.
- **The compiler enforces it:** using `std/http` without the network permission is a compile error.
- **The system enforces it too,** at run time: seccomp on Linux, an AppContainer or restricted token on Windows.
- **Libraries** from the package manager get permissions separately, which blocks a whole class of supply chain attacks.

### 19.9 Supply chain (P2, M)

**In short:** code downloaded from others is the most common way attacks enter projects today.

**Underneath:**
- **Locking:** a lock file with content hashes, and no code run at install time.
- **Reproducible builds:** the same source gives the same executable, byte for byte. Lychee has no dependencies and writes executables directly, which makes this easy.
- **Signatures:** signed releases of the compiler.
- **Audits:** `lychee audit`, which checks dependencies against a list of known problems.

**Progress:** locking is done: `lychee.lock` pins each package to a commit and the SHA-256 of its files, every build checks the hash, builds never use the network, and nothing in a package runs when it is downloaded (item 4.6). **Still open:** signed releases, `lychee audit`, and a test that two builds give the same executable byte for byte.

### 19.10 Proving the compiler correct (P3, L)

**In short:** all guarantees depend on the compiler producing correct machine code.

**Underneath:**
- **Differential testing:** compile the same random programs with different optimization levels and with the self-hosted compiler, and compare the results.
- **Translation validation for the optimization passes:** check, for each compiled function, that the optimized IR means the same as the original.
- **A formal semantics** of the core language, in the long run.

### 19.11 Measuring safety without loss (P1, S)

**In short:** every safety check has a price in speed, and the goal is that the price is near zero.

**Underneath:**
- Measure each check (bounds, overflow, reference counts) on the benchmarks, with the check on and with it off.
- Publish the difference in the Scoreboard. **Done for the overflow checks** (the "safety cost" row); bounds checks and reference counts are not measured separately yet.
- A check that costs more than about 1% is a target for the optimizer (items 2.1, 2.2, 3.1), not for removal.
