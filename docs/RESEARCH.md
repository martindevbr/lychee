# Research notes behind the roadmap

Three literature reviews were done in December 2026 to decide the next steps of Lychee: one on fast code generation in small compilers, one on memory management without a tracing collector, and one on what is known about models writing code in unfamiliar languages. This file records what was found, what was decided, and what is still unverified. Numbers are quoted from the sources named; estimates are marked as such.

## 1. Speed of the generated code

**State before:** a tree-walking generator, every value through `rax`, temporaries on the machine stack, all locals in memory.

**Findings**

- Most of the gain between an unoptimized and an optimized build comes from keeping values in registers. zeux's study of Proebsting's law measured 2x to 4.2x between `-O0` and `-O2`.
- Small compilers with an SSA intermediate form and linear scan allocation get close to the big ones: QBE reports about 63% of the speed of `gcc -O2` on CoreMark, and Cranelift about 14% slower than LLVM while compiling about ten times faster. Poletto and Sarkar measured linear scan within 12% of graph coloring.
- Bounds checks account for about half of Rust's overhead against C in one measurement (arXiv 2611.33490), and hoisting them out of loops is cheap when the language guarantees a list cannot shrink under the loop.
- A language like this one can legitimately beat Rust or C in specific cases: allocation-heavy programs, whole-program removal of checks, startup time, executable size and build time. It cannot in general, because safe Rust gives LLVM the same aliasing guarantees.

**Done in 0.3**

- The most used locals of each function live in callee-saved registers. No local can have its address taken, so a register is always a valid home.
- Conditions compile to compare-and-branch instead of materializing a boolean.
- Constants and locals are used as direct operands, without a round trip through the stack.
- Arguments travel in registers end to end, and the last argument computed is never stored.
- Division by a constant skips the zero and overflow checks.

Measured effect on the repository benchmark: 0.41 s to 0.31 s. Optimized Rust takes 0.16 s.

**Next, in order of expected gain per line of compiler** (estimates): inlining of small functions such as the fast path of `append`; removing bounds checks in `for i in 0..len(xs)`; a stack of temporary registers; scalar replacement of structs that do not escape; then an SSA form with linear scan if the numbers stall. Estimated ceiling after all of it: 1.15x to 1.5x of optimized Rust on general code.

## 2. Memory management

**State:** memory is allocated and never freed.

**Finding that changed the plan.** The roadmap used to say "scoped arenas with escape checking". The review argues against that for this language:

- A server's state changes one entry at a time, while an arena frees a whole scope. Storing request data in a long-lived map either fails an escape check or is copied into an outer arena that grows as keys are overwritten.
- The MLKit retrospective (Tofte and others) reports exactly this class of space leak for region inference, to the point that a region profiler and later a garbage collector were added.
- Go put its arena package on hold because arenas "compose poorly with the language and standard library".
- Rust-style ownership would break Lychee's shared references and would bring back the kind of compile error that models repair poorly. RustAssistant and SafeTrans report about 74% success on fixing borrow errors.

**Decision: reference counting placed and mostly removed by the compiler**, in the style of Lobster and Perceus, with arenas kept only as a hidden optimization for values that never escape.

- The programmer writes nothing. Memory is freed when the last reference goes away.
- Counts are not atomic. Threads came later, but they share nothing (section 4), so this still holds. Parameters are borrowed with no count change unless a whole-program summary shows the callee keeps them. The last use of a local is a move.
- Lobster's author reports that this removes about 95% of count operations with no annotations. That figure is the author's own and has to be measured here.
- Cycles are not freed. A store that provably creates a cycle is a compile error whose fix is to link by index, and test runs report leaked objects with their allocation site.

**Done in 0.4:** the first step. Every object has a count, the compiler releases values at the end of blocks, on overwrite and on every early exit, the allocator reuses freed blocks, and `lychee test` reports objects that were never released. A server that used to grow without bound now stays at a constant size under load. No count operation is removed yet.

**Order of work:** allocator with size classes, counts and free functions, with a leak count in `lychee test`; then removal of redundant counts; then cycle reporting; then hidden regions and reuse of freed blocks; then the microcontroller specifics (deferred frees, fixed pages, peak heap report).

## 3. Models writing an unfamiliar language

**Findings**

- In agent sessions the cost is dominated by input tokens, because every tool step sends the whole context again (Bai and others, 34 thousand runs). Cached input is billed at about a tenth of the normal price by the main vendors. So the number of steps matters more than the length of the program or of the specification.
- Runs of the same task vary widely in tokens. A difference of 10% between two single runs says nothing.
- A model's score on a language follows how much of that language it saw in training (MultiPL-T). Staying close to a well-known syntax is the cheapest way to borrow that training.
- Accepting code written in a neighboring language and repairing it automatically took a model from nothing useful to 84.8% parsable programs in one study (SPEAC, NeurIPS 2024).
- Instructions carried in the prompt can cancel the savings of a compact notation (measured for the TOON data format).
- A tool that refuses broken edits improved agent results in SWE-agent (18.0% against 15.0%), and short, bounded tool output did better than long output.
- Evidence that examples beat rules is mixed. Evidence on braces against indentation, or on naming, for model correctness was not found.

**Done in 0.3**

- The compiler accepts the forms models bring from other languages when they have one obvious meaning: `let x = 1`, `fn f(a: int) -> int`, `x.len()`, `xs.push(v)`, `for cond { }`, `[]`, `nil`, `and`/`not`, `x++`, `"n=" + n`, `Shape.Circle(1)`, struct literals with fields left out, and `return f()` for a fallible `f`.
- `append(xs, v)` written alone now changes the list. Before, it compiled and silently lost the result.
- Any two values of the same type compare with `==`, and failed assertions print both values, since the review found that most remaining failures are logic and test-expectation errors.
- The specification went from about 3,100 to about 1,650 tokens.
- `lychee test a.lych b.lych` checks several files in one step.

**Not done yet:** `lychee fix`, which would rewrite accepted foreign forms into the canonical one on disk; a write-time check for agent harnesses; the experimental protocol below.

**Protocol for a sound comparison:** five tasks, four languages (Lychee, Python, Go, Rust), five repetitions, one inexpensive model, then Lychee and Python again with a model from another vendor. Same harness and instructions, hidden tests deciding correctness, cost computed from the four usage fields, results paired by task with a confidence interval, and the threshold for "cheaper" fixed in advance.

## 4. Concurrency

**Question.** How to let one program use every processor, and serve many connections at once, without data races, without slowing down single-threaded code, and in a form a model gets right the first time.

**Options considered.**

- Shared memory with locks (C, Java, Go with `sync`). Fast when right, but data races are the classic bug that no test finds reliably, and models write them too. It would also force atomic reference counts on every object, which Swift and Rust's `Arc` show cost a lot on code that does not share.
- Ownership transfer (Rust's `Send`, Pony's isolated references). No copies, but needs a type system for uniqueness; the review in section 2 already rejected borrow-style errors for this language.
- Shared-nothing threads that talk only through channels with copies (Erlang processes, Go's advice "share memory by communicating", Web Workers with structured clone). Every object stays private to one thread, so the non-atomic counts and the lock-free allocator stay exactly as they are.

**Decision: shared-nothing threads.** Each thread gets its own heap and its own copy of every `global`; `spawn(f, x)` and `send(c, x)` deep-copy the value. Copying costs time proportional to the message, which is the price of having no races by construction. The API borrows Go's names (`make(chan T)`, `close`, `for v in c`) and Python's `wait`-style join, since models know those best, and stays at seven names. Because the language has no closures, `spawn` takes a function and one value; the checker refuses a function that returns something, with the fix to send the result through a channel.

**Thread-local globals.** Measured in [BACKEND.md](BACKEND.md): reaching the globals block through `fs` (Linux) and the TEB word `gs:[0x28]` (Windows) costs nothing visible on the three benchmarks, while reserving a register cost up to 7%.

**The server.** `http_serve(port, handler)` runs one worker per processor. What serves best differs by system, so it was measured on this laptop (12 logical processors; server on 4, load generator on the other 8; 64 keep-alive connections; tiny response):

| Server design | Windows | Linux (WSL 2) |
|---|---|---|
| A thread per connection: workers accept and serve one connection each, the pool grows | 244,000 requests/s | 86,000 |
| One event loop per worker (`WSAPoll` on Windows, `epoll` plus `SO_REUSEPORT` on Linux) | 230,000 | 89,000 to 92,000 |

On Windows the thread per connection won, so `http_serve` uses it there; `WSAPoll` is a level-triggered scan of all sockets on every call. On Linux epoll won by a few percent with fewer threads, and it does not need a thread per open connection, so 10,000 idle keep-alive clients cost buffers rather than threads; Linux uses it. IOCP was not tried: it needs overlapped buffers owned by the kernel during a call, which is a large change for a few percent that the numbers above do not promise. The figures under WSL 2 vary by 20% from run to run and the load generator is the limit there; see the README.

A load generator that drove several non-blocking connections per thread was tried and was slower on both systems (a read that finds nothing still costs a system call), so the benchmark uses one blocking thread per connection.

**Not done.** Channels have no capacity limit (no back pressure). There is no `select` over several channels and no timeout on `recv`. A slow handler in the Linux event loop delays the other connections of its worker. Copies do not preserve sharing inside a value, and a cyclic value cannot be sent.

## Sources

- QBE: https://c9x.me/compile
- Poletto and Sarkar, Linear Scan Register Allocation: https://www.cse.iitm.ac.in/~krishna/cs3300/linearscan.pdf
- Wimmer and Franz, Linear Scan Register Allocation on SSA Form: https://bernsteinbear.com/assets/img/wimmer-linear-scan-ssa.pdf
- zeux, On Proebsting's Law: https://zeux.io/2022/01/08/on-proebstings-law/
- Lobster memory management: https://aardappel.github.io/lobster/memory_management.html
- Perceus, garbage free reference counting with reuse: https://www.microsoft.com/en-us/research/publication/perceus-garbage-free-reference-counting-with-reuse/
- Tofte and others, a retrospective on region-based memory management: https://elsman.com/mlkit/pdf/retro.pdf
- Go memory regions discussion: https://github.com/golang/go/discussions/70257
- Bai and others, How Do AI Agents Spend Your Money: https://arxiv.org/abs/2604.22750
- SWE-agent: https://arxiv.org/abs/2405.15793
- SPEAC, Synthetic Programming Elicitation: https://arxiv.org/abs/2406.03636
- MultiPL-T: https://arxiv.org/abs/2308.09895

These reviews were not independently re-checked line by line. Figures attributed to a source should be confirmed there before being repeated.
