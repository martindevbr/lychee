# Limits you should know

What can be tried on this page is tried on every change by [check_docs.py](../tests/tools/check_docs.py). Times and speeds carry the version or the day they are from.

## Systems

- **Windows on x86-64, Linux on x86-64 and ARM64.** macOS and Windows on ARM are missing. On ARM64 matrices, and ciphers other than AES-GCM, do not use the special instructions of the processor yet ([ARM64.md](ARM64.md)). A page or node runs programs built with `--target wasm`; [WASM.md](WASM.md) says what they lack.
- **Two microcontrollers, without radio.** Programs for the ESP32-S3 were tested on a board, on one of its two cores. Those for the ESP32-C3 have only run in a simulator. Wi-Fi, Bluetooth, interrupts, sleep modes, I2C and SPI are missing; see [EMBEDDED.md](EMBEDDED.md).
- **No C libraries.** `extern` calls functions of a Windows DLL. On Linux there is nothing like it.

## Language

- **One value per return and per assignment.** No `a, b = b, a` and no `fn f() (int, int)`. A `for` range goes up by one, and there is no `~`: write `x ^ -1`. On ten math problems this and the like make the Lychee solutions 11% longer than Python's ([docs/problems](problems)).
- **Two number types**, `int` and `float`, of 64 bits, and `byte`. Big integers, fractions and decimals are in std/big and std/decimal, as functions: operators work on int and float only, and `${x}` shows the fields of a `Big`, not its digits.
- **Function literals copy what they capture.** A captured variable cannot be assigned inside the literal or after it (keep changing state in a struct field or a list). A literal that captures allocates one object each time it is created. A literal cannot call itself.
- **Generic bodies are checked per use.** The body of a generic function is checked for each set of types it is called with, so a function that is never called is checked only in its signature, and an error can appear when a new type is used. There are no interfaces or declared constraints. Each instance is a copy of the code.
- **A map literal evaluates its keys before its values.** `{f(): g(), h(): k()}` calls f, h, g, k. It shows only when they have effects on each other; everything else goes from left to right.
- **Syntax errors are reported one per function or type**, up to ten per run. Type errors are reported in groups of up to twenty. The language server goes further: it skips a broken statement and checks the rest of the function.

## Memory

- **Cycles are not freed.** Memory is reclaimed by reference counting, so two values that refer to each other stay allocated. `lychee test` reports them as leaked objects, and the compiler refuses the plainest cases. The usual fix is to link by an index into a list.
- **Small objects keep their memory.** Freed blocks of up to 512 KB are reused by the program and go back to the system only when their thread ends. Of larger ones, up to 64 MB may wait to be used again, and the rest goes back.
- **Structs are always references.** There are no value structs, and no structs inside a list without a block of their own. So sorting structs with a comparison is slower than in Rust: `sort_by` with a key is the fast way.

## Speed

- **Not faster than Rust in general.** Just before version 0.14 it was faster on allocation, and on text on Windows; it took 1.1 times as long on calls and arithmetic, and 1.1 (Windows) to 1.5 times (Linux) as long on the pipeline of function literals. `words`, which splits text, took 2.1 times as long as in C ([measurements](measurements/speed.md)).
- **Hardly any loop of a program is vectorized.** Loops lose repeated work and the bounds checks that they already prove, but all except sums of lists of int handle one number per instruction. Ciphers, hashes and the matrices of std/linalg use the vector instructions. A program of five bodies, the Mandelbrot set and a matrix product took 1.3 times as long as in Rust ([measurements](measurements/speed.md#speed-against-more-languages)).
- **Overflow checks cost something on arithmetic between call results**: 3 to 4% on the calls-and-arithmetic benchmark of version 0.10. The internal functions of the standard library (names starting with `__`) are not checked. On chips, stack traces leave out the calls that the compiler expanded in place.
- **The public-key ciphers are slower than OpenSSL**: 4 times for an RSA check, 1.6 to 1.7 times for ECDSA on P-256 and X25519. ChaCha20-Poly1305 and AES-GCM are about level with it on a processor with AVX2 and VAES, and far slower on one without the AES instructions ([measurements](measurements/crypto.md)).
- **More expensive than Python for a small model.** Over eleven small tasks, a session in Lychee costs 1.5 to 2 times one in Python with Claude Haiku, and 1.4 to 1.6 times when it changes a program of 1,240 lines (about 1.13 with Sonnet): the model reads the specification and reasons longer about a language it has never seen. Its programs passed every hidden test ([measurements](measurements/models.md#whole-sessions-of-a-model)).

## Threads

- **Threads share nothing, on purpose.** Values cross threads only as copies, which costs time proportional to their size; a value with a cycle cannot be sent, two references to one list inside a value arrive as two lists, and a function literal that captures values cannot go to another thread. Each thread is one of the system, with a heap of its own.
- **`make(chan T)` takes any number of values.** A producer that is faster than its consumers fills the memory. `make(chan T, n)` makes `send` wait instead.
- **`stopping()` is polled**: there is no channel for a stop request, so `select` cannot wait for one. The first call is what takes Ctrl+C over from the system.

## Servers and network

- **Some 500 slow handlers of `http_serve` may run at once on Linux**; more of them delay the other connections of their workers. In `web_serve` every request waits for the one thread. State that handlers share must live in a thread of its own, reached through a channel. A runtime error in a handler answers 500, but what the handler had allocated is abandoned, not freed (a worker that has abandoned too much is replaced, which bounds the memory). `web_serve` runs its handler for one request at a time, and there a runtime error ends the program. The blocking form (`http_accept`, `http_read`) handles one connection at a time.
- **The https server has not been audited.** `http_tls` serves TLS 1.3 only, and there is no HTTP/2. Certificates are files that you bring, or come from Let's Encrypt by themselves (`http_tls_auto`), for names but not for `*.` names; that was tested with an authority of our own, not yet with Let's Encrypt ([HTTPS server](REFERENCE.md#https-server)). Where a mistake in TLS would be costly, put a proxy such as Caddy or nginx in front, and set `https` in std/web's settings.
- **Limits are per client address.** Requests have limits on size and header count, a connection silent for 30 seconds is closed, one address gets at most a quarter of the open connections, and `web_limit` and `Web.rate` count what one address does. Nothing stops an attack from many addresses.
- **Servers listen on IPv4 only**, and refuse request bodies sent with `Transfer-Encoding`.
- **std/web sessions live in an encrypted cookie** unless a database is given: browsers keep about 4 KB per cookie, and an old cookie works until it ends.
- **The HTTP client is HTTP/1.1 only**: no HTTP/2, no compression but gzip, no proxies, and no cookies kept between requests. A thread makes one request at a time.
- **https on Linux needs TLS 1.3, with X25519 or P-256.** Servers that offer only TLS 1.2 fail with a clear error; SChannel on Windows also speaks TLS 1.2. Linux does not fetch missing intermediate certificates, and neither system checks revocation. See [LINUX.md](LINUX.md).
- **None of the cryptography has been audited** by an outside party. [SECURITY-REVIEW.md](SECURITY-REVIEW.md) says what the project checked itself.
- **Few protocols.** The library has HTTP, WebSockets, PostgreSQL, and std/mail sends mail but does not receive any; std/net gives plain connections over TCP, TLS and UDP to build others on.

## Data

- **The database is for one program at a time**, has no SQL, and one join per query. See [its limits](modules/db.md#limits). For a server that several programs share there is a client for PostgreSQL ([std/postgres](modules/postgres.md)); there are none for MySQL, SQLite or Redis.
- **Database rows as structs** hold only int, float, bool, byte, str and optionals of them. Forms are flat.
- **Map hashes are seeded, not cryptographic.** The seed differs in each run and comes from the clock and from addresses, and the hash is a multiplication per word. It stops keys prepared in advance; it is not SipHash.
- **Text is bytes.** `len`, `s[i]` and slices count bytes of UTF-8, not letters, and `is_letter` knows a to z only.

## Tools

- **The language server is basic.** It rechecks the whole program on each change (3 ms for a small file, 40 to 80 ms for one of 3,900 lines, measured before 0.15), has no formatting (`lychee fmt` does that), no workspace-wide symbol search, and finds references only in the files the open document loads. Completion after `.` reads the expression before the dot from the text, so it knows names, fields, calls and indexing but not every expression. The standard library opened through "go to definition" is a read-only copy in a temporary folder and is not checked.
- **No debugger and no profiler.**
- **Packages are minimal.** There is no registry, no search and no `lychee audit`; a package is found by its git URL and pinned by commit and hash. A package that is no longer needed stays in `lychee.lock` until it is removed by hand. Without git only github.com packages can be downloaded, and an archive from GitHub leaves out files that the repository marks `export-ignore`, so its hash can differ from a clone of the same commit.
- **Small test surface.** The compiler is new and has seen only the programs in this repository and the [model trials](trials/README.md).
