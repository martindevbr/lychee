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

## 4. Function literals and generics

Section 8 of [AI-STUDY.md](AI-STUDY.md) named generic functions as the next request after enums. Function literals and generics were added together, because the helpers that save the most tokens (`map`, `filter`, `sort_by`) need both.

**Syntax.** The arrow form `x => x * 2`, `(a, b) => a < b` was chosen as the canonical literal. Measured with `o200k_base`, `x => x * 2` is 6 tokens, `|x| x * 2` and `fn(x) x * 2` are 7, and the Go-style `fn(x int) int { return x * 2 }` is 12. The arrow form is also the one most present in training data (JavaScript, TypeScript, C#, Java's `->` is close). The fully typed `fn(x int) int { }` form stays canonical for literals whose types cannot be inferred, since it mirrors the function declaration. The Rust spelling `|x|` is accepted and rewritten by the formatter. Type parameters use brackets, `fn map[T, U]`, like Go, because Lychee already writes `[]T` and `map[K]V`; `<T>` is accepted.

**Captures.** A literal copies the variables it uses when it is created, as Java and C++ value captures do. For a struct, list or map the copy is the same object, so the reference semantics of the rest of the language hold. Go, JavaScript and Python share the variable instead, so a model coming from them can expect a later assignment to be seen. Rather than let that expectation fail silently, the checker rejects the two cases where the difference shows: assigning a captured variable inside the literal, and assigning it after the literal in the enclosing function. Both errors name the fix (a struct field or a list). A literal created in a loop sees the values of its iteration, which is what Go 1.22 changed its loop variables to give. Sharing variables through heap cells, as Go does, was considered and left out: it would remove the two errors at the cost of a rewrite pass over every function and its literals in both checkers.

**Speed.** Function values became objects whose first word is the code address; a named function used as a value is a static object, so passing `double` costs nothing more than before, and a call through a value costs one load more. Generic functions are compiled once per set of type arguments and also once per known function argument, which turns `f(x)` inside `map` into a direct call that the inliner can expand. This is how Rust compiles `iter().map(|x| ...)`, and it is why `map(xs, x => x * 2)` is a plain loop. The price is code size, one instance per call site that passes a different literal.

**Interfaces: not added.** The third item considered was an interface mechanism. It was left out for now:

- Generic bodies are checked per instance, so a constraint is already structural and implicit: `fn largest[T](xs []T) T` that uses `>` works for every type that supports `>`, and a call with a type that does not gets the error at the comparison, reported at the program's call when the function is in the library. This covers the uses of `Ord`, `Comparable` and `Stringer` that small programs need, since `==` and the text form work on every type.
- Dynamic dispatch is already possible with function values in struct fields and maps of functions, which the trials showed models write without help.
- Methods would bring back the question "which function does `x.f()` call", which section 4 of [AI-STUDY.md](AI-STUDY.md) removed on purpose, and the compiler already reads `x.f(a)` as `f(x, a)`.

No program in the trials or in this repository needed more. The decision should be revisited if model sessions start to fail on generic bodies whose errors appear only at instantiation.

## 5. Concurrency

**Question.** How to let one program use every processor, and serve many connections at once, without data races, without slowing down single-threaded code, and in a form a model gets right the first time.

**Options considered.**

- Shared memory with locks (C, Java, Go with `sync`). Fast when right, but data races are the classic bug that no test finds reliably, and models write them too. It would also force atomic reference counts on every object, which Swift and Rust's `Arc` show cost a lot on code that does not share.
- Ownership transfer (Rust's `Send`, Pony's isolated references). No copies, but needs a type system for uniqueness; the review in section 2 already rejected borrow-style errors for this language.
- Shared-nothing threads that talk only through channels with copies (Erlang processes, Go's advice "share memory by communicating", Web Workers with structured clone). Every object stays private to one thread, so the non-atomic counts and the lock-free allocator stay exactly as they are.

**Decision: shared-nothing threads.** Each thread gets its own heap and its own copy of every `global`; `spawn(f, x)` and `send(c, x)` deep-copy the value. Copying costs time proportional to the message, which is the price of having no races by construction. The API borrows Go's names (`make(chan T)`, `close`, `for v in c`) and Python's `wait`-style join, since models know those best, and stays at seven names. `spawn` takes a function and one value; the checker refuses a function that returns something, with the fix to send the result through a channel. A function literal that captures values keeps them in the heap of the thread that created it, so it cannot go to another thread: the checker refuses one written in the call, and `spawn` and the copies stop the program with a message for one that arrives in a variable. Named functions and literals that capture nothing are static objects and cross freely.

**Thread-local globals.** Measured in [BACKEND.md](BACKEND.md): reaching the globals block through `fs` (Linux) and the TEB word `gs:[0x28]` (Windows) costs nothing visible on the three benchmarks, while reserving a register cost up to 7%.

**The server.** `http_serve(port, handler)` runs one worker per processor. What serves best differs by system, so it was measured on this laptop (12 logical processors; server on 4, load generator on the other 8; 64 keep-alive connections; tiny response):

| Server design | Windows | Linux (WSL 2) |
|---|---|---|
| A thread per connection: workers accept and serve one connection each, the pool grows | 244,000 requests/s | 86,000 |
| One event loop per worker (`WSAPoll` on Windows, `epoll` plus `SO_REUSEPORT` on Linux) | 230,000 | 89,000 to 92,000 |

On Windows the thread per connection won, so `http_serve` uses it there; `WSAPoll` is a level-triggered scan of all sockets on every call. On Linux epoll won by a few percent with fewer threads, and it does not need a thread per open connection, so 10,000 idle keep-alive clients cost buffers rather than threads; Linux uses it. IOCP was not tried: it needs overlapped buffers owned by the kernel during a call, which is a large change for a few percent that the numbers above do not promise. The figures under WSL 2 vary by 20% from run to run and the load generator is the limit there; see the README.

A load generator that drove several non-blocking connections per thread was tried and was slower on both systems (a read that finds nothing still costs a system call), so the benchmark uses one blocking thread per connection.

**Not done.** Channels have no capacity limit (no back pressure). There is no `select` over several channels and no timeout on `recv`. A slow handler in the Linux event loop delays the other connections of its worker. Copies do not preserve sharing inside a value, and a cyclic value cannot be sent.

**Names for threads and for other programs.** The process functions that came with the HTTP client were called `spawn(cmd)` and `wait(p)`, the same names the threads wanted. Overloading by argument type works for `spawn` (a string against a function) but not for `wait`, whose argument is an int in both cases, and a thread number passed to the process `wait` would fail at run time, not at compile time. Threads got the short names because they are the more common use in a program and because `spawn` is the thread call of Rust (`thread::spawn`) and many other languages. Processes became `start(cmd) !int` (one token, Go's `cmd.Start()`), `wait_proc(p) int` and `kill(p)`. A model that writes `spawn("cmd")` from habit gets `spawn needs a function, got str` with the fix `start another program with start(cmd)?`, so the old name costs one compile.

## 6. Typed JSON and data mapping

Before this, a program that read JSON walked a `Json` tree with `match` and wrote the copy into its structs by hand. The [API client sample](tokens/api-0.10.lych) spends four helper functions and a nested `field(field(it, "user"), "login")` on it, and a missing or mistyped field silently becomes `""` or `0`.

**Call form.** Measured with `o200k_base`:

| Form | Tokens |
|---|---|
| `u := json_decode[User](text)?` | 9 |
| `var u User = json_decode(text)?` | 8 |
| `u := User.from_json(text)?` | 7 |
| `u = User(**json.loads(text))` (Python) | 8 |
| `let u: User = serde_json::from_str(&text)?;` (Rust) | 14 |
| `var u User` + `json.Unmarshal([]byte(text), &u)` (Go) | 15 |

`User.from_json` is the shortest, but it is a method on a type, which Lychee has nowhere else, and a model would then expect `User.to_json`, `User.parse` and so on. A generic function with its type in brackets reuses what the language already has (`fn first[T]`, `Pair[int, str]`) and is what Go 1.18 and TypeScript programmers write. So calls may now give type arguments explicitly, `name[A, B](args)`, for every generic function, and the type can also come from where the value goes: `var u User = json_decode(text)?`, `return json_decode(text)` in a function that returns `!User`, `append(users, json_decode(t)?)` and an argument of a known type. A call written `u := json_decode(text)?` gets E018 with both forms in its fix. `json_encode(v)` takes the type from its argument.

**Decisions.**

- *Field names are the keys, 1:1.* Lychee accepts any identifier as a field name, so a camelCase API is decoded with `avatarUrl str` (4 tokens). A rename tag such as Go's `` `json:"avatarUrl"` `` costs 10 tokens per field, Rust's `#[serde(rename = ...)]` 15, and both are one more thing to get right. `type`, the most common key that is a keyword elsewhere, is a valid field name. Keys that are Lychee keywords (`fn`, `in`, `for`, `match`, `if`, `else`, `struct`...) cannot be fields; none appeared in the APIs looked at (GitHub, Stripe, OpenAI responses), so no tag was added. Decode into a `Json` field when a key cannot be a name.
- *A missing field is an error, unless its type is optional.* Zero values would hide a misspelled field name, which is the mistake a model is most likely to make with an API it has not seen; the error `field "user.login": missing` names it on the first run. Unknown keys are skipped, so a struct lists only what the program uses.
- *Optionals.* `none` is written as `null`; reading accepts `null` or a missing key. Optionals of int, float and bool do not exist in Lychee, so a number that may be absent needs a `Json` field or a sentinel. This is the main gap left.
- *Enums* follow serde's default form: `"Empty"`, `{"Circle": 1.5}`, `{"Rect": [2, 3]}`. It is the most common tagged form in existing JSON and reads back without ambiguity.
- *Floats* are read with correct rounding and written with the fewest digits that read back to the same value, as JavaScript does, using big integers where 64 bits are not enough. Cross-checked against Python's `repr` on 20,000 random doubles over the whole range: no difference. `json_text` uses the same writer, so `Json` numbers no longer lose digits. Integers are read exactly up to the 64-bit limits; a larger one is an error, not a rounded value.
- *Errors* are `!` failures with a path: `field "items[2].price": expected float, found string`; syntax errors give the byte position. Nesting deeper than 500 levels fails instead of overflowing the stack.

**Implementation.** The checker writes an encoder and a decoder for each struct and enum it meets, as Lychee source, and checks them like instances of generic functions; lists, maps and optionals use generic functions of std/json, and numbers, text and bools are plain functions there. Nothing is looked up at run time. Decoding reads the text once, straight into locals and then the struct: keys are compared in place without allocating, strings without escapes are one copy, unknown values are skipped without building anything. On 20,000 orders (5.3 MB, nested objects and lists, [docs/bench/json_typed.lych](bench/json_typed.lych)), on the same laptop in one session:

| | ms |
|---|---|
| `json_decode[[]Order]` | 40 |
| `json_parse` and a copy by hand | 250 |
| `json_parse` alone | 220 |
| `json_encode` | 32 |
| Python 3.13 `json.loads` and dataclasses | 833 |
| Python `json.loads` alone (C code) | 363 |
| Python `asdict` and `json.dumps` | 556 |

Serde was not measured: Lychee has no access to crates.

**Tokens.** The API client ([api.lych](tokens/api.lych)) went from 422 tokens to 338 (20% fewer) and has no helper functions left; Python with plain dicts ([api.py](tokens/api.py)) is 227, a third shorter again, because it declares no types and checks nothing. The blog backend with rows and forms as structs ([blog.lych](tokens/blog.lych)) is 643 tokens against 621 before ([blog-0.10.lych](tokens/blog-0.10.lych)): the struct declarations cost more than `db_json` and `query_get` saved, in exchange for numbers that are JSON numbers and form fields that are checked.

**Forms and database rows.** Both are text, so the same conversion runs in a loose mode: strings are read as numbers and bools, and missing fields are zero (an unchecked checkbox is false, a field added to a struct later is empty in old rows). `form_decode[T](body)` is in std/json so that a web module can call it. `db_insert` and `db_update` take a struct as well as a `map[str]str`, and `db_select_as[T]` and `db_row_as[T]` read rows as structs. Rows stay flat: the checker accepts only structs of int, float, bool, byte, str and ?str fields there, and says so at compile time.

## 7. Modules and packages

**The problem.** Until 0.10 an import pasted every name of a file into one namespace. Two libraries that both defined `parse` could not be used together (E015), a library could not hide its helpers, and only the standard library had private names (`__`). The rules below were chosen for two things: what a model expects without reading documentation, and how few tokens the common case costs.

**What other languages do.**

- Python: `import x` needs `x.f` everywhere, `from x import f` is plain, and a later import silently replaces an earlier name. `_name` is private by convention only.
- Go: every use is qualified by the package name (`csv.Parse`), and capitalization decides what is exported. Unused imports are errors.
- Rust: `use` brings names in plainly; two glob imports with the same name are an error only where the name is used. A local definition shadows a glob import.
- Zig and Deno: a file is a value or a URL; names are always reached through it.
- Haskell: like Rust, ambiguity is reported at the use, not at the import.

**Rules chosen, and why.**

- **Plain names stay the default.** Most programs import one or two of their own files and never clash. Requiring a prefix everywhere (Go, Zig) would add a token to every call in the common case and break every program written so far.
- **`_name` is private.** It is the convention models already follow from Python, Dart and many codebases, so a model reading `fn _helper` knows what it means. Go's capitalization rule would collide with Lychee's rule that types and variants start with an uppercase letter. The `__` prefix stays reserved for the standard library, as before.
- **`as` gives a prefix when it is wanted.** `import "x" as csv` and then `csv.parse(...)`, `csv.Row`, `csv.Row{...}`, `csv.Num(1)` and `csv.Num(v)` in a match arm. This is Python's spelling and needs no new keyword. Names of an aliased file are not also available plainly, so a reader sees at each use where a name comes from.
- **A clash is an error where the name is used, with the fix in the message.** Reporting at the import (as the old E015 did) would make adding a function to a library a breaking change for programs that never call it. Reporting at the use, as Rust and Haskell do, keeps those programs working and puts the error on the line the model is editing. The fix names the second import and writes the `as` form out: `import one of them with a name: import "b.lych" as b, then write b.parse`.
- **A file's own definition wins over an imported one.** This is the rule the compiler already had for the standard library: a program may define its own `split`, its code calls it, and the library keeps calling its own. Making imports behave the same way leaves one rule to learn instead of two, and it is what Rust does for glob imports. A silent shadow could surprise a reader, but the definition is in the same file, which is where the reader already is.
- **Imports pass on their names.** A file sees what its imports import (without `as`). This keeps old programs working, lets a library be split into several files behind one main file, and matches what `lychee summary` shows for that main file. A file that wants to keep a helper file to itself imports it with `as` or names its helpers with `_`.
- **Method calls look in the receiver's file.** `row.width()` finds `width` among this file's names first, then among the public functions of the file that defines the type of `row`. It removes the prefix from the most common calls on values of an aliased library, the way methods work in most languages, without adding methods to the language.
- **Standard names are visible everywhere and cannot be aliased.** They are a fixed set that the model already learned from the specification; prefixing them would only cost tokens.

**Implementation.** The loader gives a name defined in several user files an internal name per file (`parse@3`); the main file keeps its names, so programs and the code generator see no change. Each file gets a table from the names it may write to internal names; the checker consults it wherever a name is resolved (identifiers, calls, struct literals, types, aliases and method calls) using the file of the expression, so generic functions keep the scope of the file that defines them. Messages and printed values show names as written. The self-hosted checker follows the same tables and gives the same messages.

**Packages.** The aim was the smallest system that is reproducible and safe, since every concept costs a model tokens.

- **No registry.** A package is its git URL, as in Go and Deno: `import "github.com/user/repo"` (its `lib.lych`) or `".../repo/x"` (its `x.lych`). A registry needs accounts, names and moderation, and git hosting already gives all three.
- **Versions live in `lychee.mod`, not in import lines.** Writing a version in every import (Deno) repeats it in every file and makes an upgrade an edit of many files; one line per package in the manifest is the cheapest in tokens.
- **The lock pins a commit and a content hash.** A tag can be moved; a commit cannot, and the SHA-256 of the files catches a cache changed on disk or a history that was rewritten. The hash covers the file contents and paths only, so a clone and a GitHub archive of the same commit give the same hash (both tested), and line endings are kept as committed.
- **Builds never use the network.** Only `lychee add` and `lychee get` download. A build reads the cache, checks the hash of each package it imports, and stops with E002 and the fix `lychee get` when something is missing or different. This makes builds reproducible and lets an agent work offline once the cache is filled.
- **No code runs at install time.** There are no install scripts or build hooks, and `git clone` runs none of a repository's hooks. This removes the most common way attacks enter through packages (TODO 19.9).
- **Packages a package needs are locked too.** Each package's own `lychee.mod` lists its requirements; when two need different versions of the same package the newer one is kept, which is close to Go's minimal version selection for the usual case and needs no solver.
- **Downloads use tools already on the machine.** `git` when installed; for github.com without git, the archive over HTTPS with curl, or PowerShell on old Windows, and `tar`. The compiler stays free of network and archive code.

**Not done.** `lychee remove` and pruning of packages no longer needed, a check that warns when a new version removes or changes a public function (TODO 6.6), `lychee audit` (TODO 19.9), and signatures of releases.

## 8. A runtime error inside a server

**Question.** A request handler that reads past the end of a list, divides by zero, overflows or recurses without end used to stop the whole process, and every other user of the site lost their connection. How should such an error end only its request?

**Options considered.**

- **Let the worker thread die and start another.** Threads share nothing, so a dead worker cannot leave another thread's data half changed, and a thread that ends gives all the pages of its heap back to the system: nothing leaks. But on Linux one worker serves many connections from one event loop, and all of them would be cut; each thread start also costs a system thread and a fresh heap.
- **A recover point per request** (`setjmp`/`longjmp`). The worker saves its registers before calling the handler; a runtime error jumps back there. Other connections of the worker go on untouched and the cost is a few instructions per request. The price is memory: the frames that the jump abandons held references, and the objects behind them are never released.
- **Unwinding** (C++, Rust panics): run the cleanup of every abandoned frame. It frees everything, but needs unwind tables and landing pads in every function, which costs code size and compile time, and the cleanup itself can fail.
- **Tracing what the request allocated** and freeing it after a failure. Unsafe here: the handler can store objects in places that outlive the request (a cache, a connection pool, the copy of the state), and freeing those would leave dangling references.

**Decision: a recover point per request, and a worker that has leaked too much hands over to a fresh one.** `__guard` (machine code) saves the callee-saved registers and the stack pointer, then calls the handler. `__trap` and the fault handlers check the thread's current recover point and, when there is one, put their report in a global and jump back with `__unwind`. The objects the abandoned frames held stay allocated: reference counts only ever err upward this way, so nothing is freed twice and no memory is corrupted. Each worker counts the objects its failed requests left behind (the growth of its live object count across the failed call); past 100,000 it answers that request with `Connection: close`, starts a new worker on the same listening socket, finishes its own connections and ends, which returns its whole heap to the system. No connection is cut and memory stays bounded.

Locks are not a concern: the runtime never traps while it holds one (`send` on a closed channel unlocks first), and shared-nothing threads keep no other locks.

**Measured** on a server whose handler splits and joins a few strings and then reads past the end of a list, 100,000 failing requests on one keep-alive connection from Python's `http.client`, Windows 11, private bytes of the server process:

| | after 1,000 good requests | 1,000 failing | 10,000 failing | 100,000 failing |
|---|---|---|---|---|
| Leaking, no hand-over | 16.9 MB | 17.9 MB | 35.9 MB | 212 MB |
| With the hand-over | 16.7 MB | 17.7 MB | 21.8 MB | 20.8 MB |

A failed request of that handler leaves about 2 KB behind: its own lists and strings, and the request, whose fields the abandoned frames still counted. With the hand-over the server stays near 21 MB however many requests fail. Five stack overflows in handlers add 8 MB, the stack pages they committed, and the server goes on serving. The recover point costs a 16-byte block, one small struct and the save of eight registers per request.

**Stack overflow.** On Linux the SIGSEGV handler runs on an alternate stack and is installed with `SA_NODEFER`, so jumping out of it leaves the signal unblocked. On Windows the system commits the whole stack on an overflow, down to its last reserved page, and guards nothing afterwards. A first fix made the lowest committed page a guard page again; the next overflow then faulted with about 1.5 KB of stack left for the vectored handler, the frame of the exception dispatcher included. That was enough on one machine and not on some GitHub runners, probably those whose processors make the dispatcher push a larger XSAVE area with the CONTEXT: there the second overflow on a worker ended the process without a word, and the next request found nothing listening. Now, after the jump back to the recover point, `__os_restack` does what `_resetstkoflw` does: it decommits the pages below the recover point's frame (keeping 64 KB for its own calls), makes the page below them a guard page and moves `StackLimit` in the TEB above it, so that the stack looks as if it had only grown to there and every overflow finds the 64 KB of `SetThreadStackGuarantee`. `StackLimit` must move too: `__chkstk` in system code skips its probes above it. The handler stops with "no stack left to report it" when it starts with less than 32 KB, so a misplaced guard page fails the test of five overflows in a row on any machine instead of only where the dispatcher frame is large. The trace of an overflow walks about 520,000 frames; it builds a line only when the function or call changes, which brought a recovered overflow from about 100 ms to about 15 ms.

**Not done.** The blocking API (`http_accept`, `http_read`, a handler the program calls itself) has no recover point: there is no handler call to guard, and exposing recover points to programs would be a language feature of its own (Go's `recover`), not a library change.

**Shutdown.** `stopping()` reads a word in the data section that a signal handler (Linux: SIGINT, SIGTERM, SIGHUP with `SA_RESTART`) or the console control handler (Windows) sets. The Windows handler runs on a thread the system creates, which has no globals block, so it only writes that word; for closing the window it then waits, since the system ends the process when it returns. The handlers are installed by the first call, so a program that never asks keeps the default (Ctrl+C ends it at once). `http_serve` calls it: the calling thread only watches, the event loops wait at most 250 ms at a time and then check the word, blocking workers are woken by closing the shared listening socket and the idle keep-alive connections they wait on, requests under way are answered, and `http_serve` returns within 10 seconds.

## 9. Numbers and the algorithms of the library

**Question.** Are the numbers right, on every path, and are the algorithms under `find`, `split`, maps, sorting and float text the ones a fast language would use? Version 0.11 had never been checked against another implementation.

**Method.** Python is the oracle. Four scripts under `tests/tools` generate inputs, run them through Lychee in batches and compare every result:

- `difftest.py`: random int and float expressions, each compiled twice (with literals, so the compiler folds them, and with values read at run time), random small programs with loops, conditions and list indexes, and text of numbers. The Python side models 64-bit ints that stop on overflow, including which error stops a case; a case that must stop runs under the same recover point that `http_serve` uses, so one process carries hundreds of them.
- `diff_core.py`: sorting, maps and text search against `sorted`, `dict` and `str`.
- `math_accuracy.py`: std/math against mpmath, in units of the last place.
- `diff_time.py`, `diff_encoding.py` and the others of that family: one per module.

**What was wrong.**

| Found | Was | Now |
|---|---|---|
| `(-9223372036854775807 - 1) / -1` | the same number again, silently | stops with `integer overflow`, like `-x` |
| `int(-9223372036854775808.0)` | stopped, although the value fits | the smallest int |
| `round(0.49999999999999994)`, `round(4503599627370497.0)` | 1 and 4503599627370498 (`floor(x + 0.5)` rounds twice) | 0 and 4503599627370497 |
| `round(-2.5)` | -2, while `fmt(-2.5, 0)` gave `-3` | -3: a half goes away from zero in both |
| `str(0.1 + 0.2)`, `str(1.0 / 3.0)` | `0.3`, `0.333333`: six decimals, not the value | `0.30000000000000004`, `0.3333333333333333` |
| `str(-0.0)` | `0.0` | `-0.0` |
| `parse_float("0.3")` | 0.30000000000000004 (digits added one by one) | 0.3 |
| `parse_float("1e+5")`, `"inf"`, `"nan"` | errors | 100000.0, inf, nan |
| `fmt(1.115, 2)` | `1.12` (the float is below 1.115) | `1.11` |
| `fmt(0.0 / 0.0, 2)`, `fmt(x, 19)` | stopped with `integer overflow` | `nan`, the digits |
| `xs[f(a)] = xs[g(b)] + 1` | rejected as a compound assignment with a call | accepted |
| `m[parse_int(k) or 0]` | syntax error | accepted |
| `9_223_372_036_854_775_807` | "does not fit in 64 bits" | accepted |
| `random(n)` for a large n | results below 2^64 mod n came up more often (3 in 8 instead of 1 in 3 for the first third of 3 * 2^61) | each result as likely |
| std/math | up to 4 ulp on `exp`, `ln`, `atan`; `pow` wrong in the last digits for large results; `sin(1e22)` nan; signs of zero and `atan2` of infinities wrong | within 1 ulp (2 for `sinh`, `tanh`), edges as in C |

Nothing was found in the optimizer: 110,000 random programs and 100,000 random expressions, half of them with every value constant, gave the same results and the same stops as the model, and so did the same runs with `LYCHEE_OPT=0`. The range pass was also read line by line: every range it derives is either exact or the full range.

**Decisions.**

- **`/` rounds toward zero and `%` follows the left side**, as in C, Go, Rust and Java, and as the machine instruction does. Python's floor division would cost a correction after every division; `mod(a, m)` covers the case where the sign matters.
- **The smallest int divided by -1 stops the program.** The alternative, wrapping, was the one place where an int operation silently gave a wrong number.
- **Shifts do not check for lost bits.** `1 << 63` is the smallest int. A shift is how code builds masks and hashes; only the count is checked.
- **`str(float)` is the shortest text that reads back.** Six decimals were pleasant in examples and wrong everywhere else: a float written to a file, a database row or a form came back as another number. `fmt(x, d)` is the way to ask for decimals.
- **Ties in `round` and `fmt` go away from zero.** That is what C, Go and Rust do for `round`, and what people expect from prices. `fmt` works from the exact binary value, so `fmt(1.005, 2)` is `1.00`: the tie rule only decides values such as 0.125 and 2.5, which a float holds exactly.
- **Float text without big numbers in the common case.** Digits for floats from 1/64 to 2^53 come from 64-bit fixed point (the Steele and White method with the fraction in one word). Text of up to 18 digits with a power of ten up to 22 is read in double-length float arithmetic (Dekker), and the result is accepted unless it lies within 10^-12 of half a unit from a rounding boundary. Everything else goes through the exact big-number path that JSON already had. Tables of powers (Ryu, Eisel-Lemire) would be faster still, at about 10 KB of constants in every program that prints a float.
- **std/math follows fdlibm.** Its methods are public, proven and small. The reduction of large arguments for `sin`, `cos` and `tan` is not fdlibm's: it multiplies the 53 bits of x by 240 bits of 2/pi chosen by the exponent, in whole numbers, which takes forty lines and reaches the same accuracy.
- **Search.** One byte: eight bytes per step with the zero-byte test on a word. Two or three bytes: that scan for the first byte, then the rest. Longer: Horspool's skip table, and when the comparisons wasted exceed twice the text passed, Knuth-Morris-Pratt for the rest, so the worst case is linear. Two-Way would need no table and no fallback, at twice the code.
- **Maps keep insertion order and now delete in constant time.** `delete` used to close the gap in the entry arrays and rebuild the whole table, 46 microseconds for a map of 20,000. It now leaves a hole, takes the entry out of the table by moving back the entries that follow it in the same run, and squeezes the holes out when they are half of the arrays or when something walks the entries.
- **Hashes are seeded.** Each run mixes a different number into every hash (the clock, the address of the heap and of the stack). Text is hashed eight bytes at a time with a multiplication and a fold per word. This is not SipHash: it stops keys prepared in advance, not an attacker who can measure timings for long. SipHash-1-3 would cost about 3 times as much on short keys.
- **Sorting.** `sort_ints` and `sort_by` with int keys use a radix sort by bytes, which skips a byte that is the same in every key; `sort_strs` and `sort` use the merge sort, which now copies two runs that are already in order instead of merging them. Shell sort is gone.
- **A heap keyed by a value, not by a function.** `heap_push(h, key, item)` needs no struct and no comparison function for the usual cases (Dijkstra, the k smallest, events by time), which is where the tokens go.

**Measured**, pinned to one performance core, `docs/bench/micro.lych` before and after:

| Operation | Before | After |
|---|---|---|
| find rare | 580 ms | 84 ms |
| find byte | 333 ms | 18 ms |
| find near miss | 63 ms | 9 ms |
| split lines | 59 ms | 19 ms |
| split words | 40 ms | 28 ms |
| replace | 96 ms | 75 ms |
| contains short | 6 ms | 5 ms |
| upper lower | 138 ms | 26 ms |
| str equal | 184 ms | 55 ms |
| map int insert | 50 ms | 49 ms |
| map int lookup | 51 ms | 57 ms |
| map seq keys | 77 ms | 77 ms |
| map str | 54 ms | 44 ms |
| map delete 10k of 20k | 944 ms | 0 ms |
| map churn 30k | 16 ms | 1 ms |
| sort ints random 1M | 163 ms | 19 ms |
| sort ints sorted 1M | 15 ms | 1 ms |
| sort ints few keys 1M | 30 ms | 14 ms |
| sort strs | 205 ms | 68 ms |
| sort_by int key 1M | 95 ms | 40 ms |
| sort cmp 1M | 21 ms | 21 ms |
| str(int) 3M | 168 ms | 83 ms |
| parse_int 3M | 52 ms | 56 ms |
| str(float) 200k | 39 ms | 39 ms |
| parse_float 200k | 16 ms | 31 ms |
| fmt(x, 2) 200k | 20 ms | 14 ms |
| str(short float) 200k | 28 ms | 10 ms |
| push 2M | 13 ms | 16 ms |
| join 1M | 12 ms | 14 ms |
| s = s + x 20k | 39 ms | 38 ms |
| interpolate 1M | 167 ms | 103 ms |

**The standard modules** went through the same treatment, one script each. std/time, std/encoding, std/csv, std/url and the digests agreed with Python except for six bugs (two in dates at the ends of the int range, two in the regex parser, two in URLs). std/regex is a Pike machine, so one search is linear in the text; it was measured on 24 patterns built to defeat backtracking, and made about 3 times faster by giving a search one working memory and by skipping to the bytes a match can start with. Where a loop's body can match nothing, as in `(a*)*`, it gives a correct leftmost match that is not always the one Python or JavaScript pick (229 of 131,392 pairs); following either exactly would mean splitting states, and the difference is documented instead.

**Not done.** Substrings that share the text they come from: `split` still allocates each piece ([BACKEND.md](BACKEND.md#where-linux-and-short-texts-lost-time) has what that costs now, and why sharing would not pay). Removal of bounds checks. One lookup instead of two for `m[k] = (m[k] or 0) + 1`. Float arithmetic in SSE registers, which is what std/math now waits for.

## 10. WebSockets

Three shapes were weighed for std/ws:

- **Callbacks** (`on_message`, `on_close`, as in the browser and Node). Every connection's data must live somewhere between calls, which in Lychee means a map in the one thread that runs them, and there is no place to write a conversation in order.
- **A channel per connection.** It fits the language, but channels have no capacity, so a fast client could fill memory, and a chat needs one thread that owns the list of members, with messages to join, leave and speak: about 30 lines that every program would repeat.
- **A function per connection that reads in a loop**, as in Python's `websockets`, FastAPI and Go. Chosen: it is the shape models write, `?` ends it when the client leaves, and the variables of the function are the state of the connection.

The function needs a thread, because Lychee has no green threads (TODO 5.2). With 64 KB heap blocks for these threads, 1,000 idle connections take 17 to 28 MB.

Since threads share nothing, a chat needs help to reach the other connections. Rooms by name (Socket.IO's idea) take no setup and no state passed around, and any thread can broadcast. A `Ws` is also a value that can be sent through a channel, for programs that want their own list.

The chat of docs/MODULES.md with its page in a file is 113 tokens. The same written for FastAPI is 158 and for the `websockets` library 208 (o200k_base; the Python versions were counted, not run).

## 11. Matrices and equation solvers

**Names.** A model that writes Lychee has read far more NumPy and SciPy than any other code of this kind. `solve(a, b)`, `lstsq`, `eigh`, `brentq(f, a, b)` and `quad(f, a, b)` therefore have the names and the order of the arguments that it will write without looking, and one line of the specification can say so instead of listing signatures. Departures: `solve_ivp` takes the tolerance as an argument, since no good default exists, and returns y at the times it is given, which replaces `t_eval`, `sol.y[:, -1]` and the transposed result; `newton` needs the derivative.

**No operators.** The language has no operator for user types, and `matmul(a, b)` costs about three tokens more than `a @ b`. Adding `*` for matrices alone would have to choose between the two products, which is a known source of mistakes in MATLAB and NumPy.

**What stops and what fails.** `matmul` could return `!Mat`. Every product would then need `?`, nested products two of them, for a mistake that no program handles: it stops the program with both sizes in the message, as an index out of range does. A singular matrix comes from the data, so it is an error.

**When is a matrix singular?** Testing for a zero pivot finds almost none of them. LAPACK's drivers warn when the condition number passes 2^53, but the usual one depends on the units: diag(1, 1e-20) looks singular. `std/linalg` estimates Skeel's condition number, which does not change when a row is multiplied by a number, after dividing the columns by their largest element, with Higham's version of Hager's estimator (a few triangular solves, up to a third of the time of `solve` for 100 rows and little for 1000). For `lstsq` rows must not be scaled: there a small last row of R is the sign of dependent columns.

**One kernel.** The machine code is 0.9 KB: the 4x12 kernel of the matrix product, dot product, `y += s x`, and the rotation of two rows. LU and the triangular solves are written as recursive halves, so that nearly all their work is matrix products; `qr`, `cholesky`, `eigh` and `svd` walk along rows and use the other three. A is not packed when its rows are close together and B always is, which keeps small products cheap. Against the Lychee version of the same blocked loops the kernel is 6 times faster at 100 to 1000 rows, and 25 times faster than the plain triple loop at 1000.

**Left out.** An SVD by bidiagonalization and a blocked QR (more code; NumPy is 5 to 9 times faster at the SVD of 100 to 300 rows and 2 times at the QR of 500); eigenvalues of matrices that are not symmetric; sparse matrices; stiff differential equations; constrained and linear programming; splines; threads, which would copy both matrices to each worker as long as threads share nothing.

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
- FreeBSD msun (fdlibm), the methods of std/math: https://github.com/freebsd/freebsd-src/tree/main/lib/msun/src
- Steele and White, How to Print Floating-Point Numbers Accurately: https://dl.acm.org/doi/10.1145/93542.93559
- Dekker, A Floating-Point Technique for Extending the Available Precision: https://doi.org/10.1007/BF01397083
- Goto and van de Geijn, Anatomy of High-Performance Matrix Multiplication: https://doi.org/10.1145/1356052.1356053
- Higham, Accuracy and Stability of Numerical Algorithms (condition estimation, refinement): https://doi.org/10.1137/1.9780898718027
- Toledo, Locality of Reference in LU Decomposition with Partial Pivoting: https://doi.org/10.1137/S0895479896297744
- Bini, Numerical Computation of Polynomial Zeros by Means of Aberth's Method: https://doi.org/10.1007/BF02207694
- Hairer, Norsett and Wanner, Solving Ordinary Differential Equations I: https://doi.org/10.1007/978-3-540-78862-1
- RFC 6455, The WebSocket Protocol: https://www.rfc-editor.org/rfc/rfc6455
- RFC 9110, HTTP Semantics (section 14, Range Requests): https://www.rfc-editor.org/rfc/rfc9110
- Horspool, Practical Fast Searching in Strings: https://doi.org/10.1002/spe.4380100608

These reviews were not independently re-checked line by line. Figures attributed to a source should be confirmed there before being repeated.
