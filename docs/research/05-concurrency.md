# 5. Concurrency

**Question.** How to let one program use every processor, and serve many connections at once, without data races, without slowing down single-threaded code, and in a form a model gets right the first time.

**Options considered.**

- Shared memory with locks (C, Java, Go with `sync`). Fast when right, but data races are the classic bug that no test finds reliably, and models write them too. It would also force atomic reference counts on every object, which Swift and Rust's `Arc` show cost a lot on code that does not share.
- Ownership transfer (Rust's `Send`, Pony's isolated references). No copies, but needs a type system for uniqueness; the review in section 2 already rejected borrow-style errors for this language.
- Shared-nothing threads that talk only through channels with copies (Erlang processes, Go's advice "share memory by communicating", Web Workers with structured clone). Every object stays private to one thread, so the non-atomic counts and the lock-free allocator stay exactly as they are.

**Decision: shared-nothing threads.** Each thread gets its own heap and its own copy of every `global`; `spawn(f, x)` and `send(c, x)` deep-copy the value. Copying costs time proportional to the message, which is the price of having no races by construction. The API borrows Go's names (`make(chan T)`, `close`, `for v in c`) and Python's `wait`-style join, since models know those best, and stays at seven names. `spawn` takes a function and one value; the checker refuses a function that returns something, with the fix to send the result through a channel. A function literal that captures values keeps them in the heap of the thread that created it, so it cannot go to another thread: the checker refuses one written in the call, and `spawn` and the copies stop the program with a message for one that arrives in a variable. Named functions and literals that capture nothing are static objects and cross freely.

**Thread-local globals.** Measured in [BACKEND.md](../BACKEND.md): reaching the globals block through `fs` (Linux) and the TEB word `gs:[0x28]` (Windows) costs nothing visible on the three benchmarks, while reserving a register cost up to 7%.

**The server.** `http_serve(port, handler)` runs one worker per processor. What serves best differs by system, so it was measured on this laptop (12 logical processors; server on 4, load generator on the other 8; 64 keep-alive connections; tiny response):

| Server design | Windows | Linux (WSL 2) |
|---|---|---|
| A thread per connection: workers accept and serve one connection each, the pool grows | 244,000 requests/s | 86,000 |
| One event loop per worker (`WSAPoll` on Windows, `epoll` plus `SO_REUSEPORT` on Linux) | 230,000 | 89,000 to 92,000 |

On Windows the thread per connection won, so `http_serve` uses it there; `WSAPoll` is a level-triggered scan of all sockets on every call. On Linux epoll won by a few percent with fewer threads, and it does not need a thread per open connection, so 10,000 idle keep-alive clients cost buffers rather than threads; Linux uses it. IOCP was not tried: it needs overlapped buffers owned by the kernel during a call, which is a large change for a few percent that the numbers above do not promise. The figures under WSL 2 vary by 20% from run to run and the load generator is the limit there; see the README.

A load generator that drove several non-blocking connections per thread was tried and was slower on both systems (a read that finds nothing still costs a system call), so the benchmark uses one blocking thread per connection.

**Not done.** Channels have no capacity limit (no back pressure). There is no `select` over several channels and no timeout on `recv`. A slow handler in the Linux event loop delays the other connections of its worker. Copies do not preserve sharing inside a value, and a cyclic value cannot be sent.

**Names for threads and for other programs.** The process functions that came with the HTTP client were called `spawn(cmd)` and `wait(p)`, the same names the threads wanted. Overloading by argument type works for `spawn` (a string against a function) but not for `wait`, whose argument is an int in both cases, and a thread number passed to the process `wait` would fail at run time, not at compile time. Threads got the short names because they are the more common use in a program and because `spawn` is the thread call of Rust (`thread::spawn`) and many other languages. Processes became `start(cmd) !int` (one token, Go's `cmd.Start()`), `wait_proc(p) int` and `kill(p)`. A model that writes `spawn("cmd")` from habit gets `spawn needs a function, got str` with the fix `start another program with start(cmd)?`, so the old name costs one compile.
