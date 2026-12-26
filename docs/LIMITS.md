# Limits you should know

What can be tried on this page is tried on every change by [check_docs.lych](../tests/tools/check_docs.lych). Times and speeds carry the version or the day they are from.

## Systems

- **Windows on x86-64, Linux on x86-64 and ARM64.** macOS and Windows on ARM are missing. On ARM64 the matrices of std/linalg, std/fourier and SHA-512 do not use the special instructions of the processor yet, there is no `lychee profile`, and nobody has measured the speed on a real processor ([ARM64.md](ARM64.md)). A page or node runs programs built with `--target wasm`; [WASM.md](WASM.md) says what they lack.
- **Two microcontrollers, without radio.** Programs for the ESP32-S3 were tested on two boards, on one of the two cores of the chip. Those for the ESP32-C3 have only run in a simulator. I2C and SPI exist on the ESP32-S3 (std/bus). Wi-Fi, Bluetooth, interrupts, sleep modes and threads are missing; see [EMBEDDED.md](EMBEDDED.md).
- **Libraries in Lychee (`build --lib`) on x86-64 only**, for Windows and Linux. They take and give numbers, bools, texts and bytes: no lists, no structs, no functions of the host. Memory that runs out ends the host. A thread that the library started and that fails while others wait for its message leaves them waiting. Once loaded, a library stays until the process ends. Node has no way of its own to call a library: that takes a package from npm, and nobody has tried one.
- **Calls of C libraries** (`extern`) are for functions of a DLL on Windows and of a shared library on Linux. A structure passed by value, not by its address, is missing. An exception of C++ cannot pass through functions of a program that it calls back, and a library cannot call the program on a thread that it made itself.

## Language

- **One value per return and per assignment.** No `a, b = b, a` and no `fn f() (int, int)`. A `for` range goes up by one, and there is no `~`: write `x ^ -1`. On ten math problems this and the like make the Lychee solutions 9% longer than Python's ([docs/problems](problems)).
- **Two number types**, `int` and `float`, of 64 bits, and `byte`. Big integers, fractions and decimals are in std/big and std/decimal, as functions: operators work on int and float only, and `${x}` shows the fields of a `Big`, not its digits.
- **Function literals copy what they capture.** A captured variable cannot be assigned inside the literal or after it (keep changing state in a struct field or a list). A literal that captures allocates one object each time it is created. A literal cannot call itself.
- **Generic bodies are checked per use.** The body of a generic function is checked for each set of types it is called with, so a function that is never called is checked only in its signature, and an error can appear when a new type is used. There are no interfaces or declared constraints. Each instance is a copy of the code.
- **A map literal evaluates its keys before its values.** `{f(): g(), h(): k()}` calls f, h, g, k. It shows only when they have effects on each other; everything else goes from left to right.
- **Syntax errors are reported one per function or type**, up to ten per run. Type errors are reported in groups of up to twenty. The language server goes further: it skips a broken statement and checks the rest of the function.

## Memory

- **Cycles are freed late.** Values that refer to each other are found by a search when the heap grows, not when the last reference to them goes. Until then they take memory: a few MB when a program leaves many small groups behind, up to 64 MB or as much as is in use when it drops a large one. Programs whose types cannot form cycles pay nothing. Others pay nothing for letting go of a value, and 0 to 8% in all in most programs measured, but twice the time for a linked list of small nodes that grows beyond 64 MB ([research](research/12-cycles.md)). A group of a million objects stops the program for 20 ms before it is freed. A channel inside of a message that nobody receives is never freed, so neither is one that holds a message with itself inside. Printing, comparing, encoding or sending a value that leads back to itself ends with a stack overflow, and so takes down a `web_serve` that runs on one thread. A thread that goes on after a stack overflow, as the worker of a server does, frees no more cycles, since objects may be broken: another worker takes over once its heap has grown. On a chip there is no other.
- **Small objects keep their memory.** Freed blocks of up to 512 KB are reused by the program and go back to the system only when their thread ends, which the main thread does with the program. Of larger ones, up to 64 MB may wait to be used again, and the rest goes back.
- **Structs are always references.** There are no value structs, and no structs inside a list without a block of their own. So sorting structs with a comparison is slower than in Rust: `sort_by` with a key is the fast way.

## Speed

- **Not faster than C and Rust in general.** Of the six small programs of the chart, with 0.20 on a quiet desktop: against Rust it is ahead in most, level with 12 threads, and 4% behind on Windows where function literals do the work (`pipeline`). Against gcc on Linux it is level on calls (2% behind) and on text (7% behind). They are small programs, chosen by the project ([measurements](MEASUREMENTS.md#scoreboard)).
- **Only simple loops are vectorized:** those over `[]int`, `[]float`, `[]byte`, texts and `[]bool` that go up by one, without calls. Only the ones over bytes, texts and flags may stop early. Sums and products of floats over a list are not, because another order gives another result. Loops over fields of structs, and loops that count down, handle one number at a time and may keep their bounds checks. A program of five bodies, the Mandelbrot set and a matrix product took 1.3 times as long as in Rust with 0.13; its five bodies, whose numbers are fields, still took 1.6 times when the vectors were built.
- **Overflow checks cost something on arithmetic between call results**: 3 to 4% on the calls-and-arithmetic benchmark of version 0.10. The internal functions of the standard library (names starting with `__`) are not checked. On chips, stack traces leave out the calls that the compiler expanded in place.
- **Some public-key operations are slower than OpenSSL's**: a P-256 signature 1.5 times, an X25519 product 1.2 times, SHA-512 1.4 times. RSA and the check of a P-256 signature are as fast on a processor with `mulx`, `adcx` and `adox`; without them, and on ARM64, an RSA check takes some four times as long. ChaCha20-Poly1305 and AES-GCM are ahead of OpenSSL on a processor with AVX2 and VAES, and AES-GCM is far slower on one without the AES instructions ([measurements](measurements/crypto.md)).
- **More expensive than Python for a small model.** Over eleven small tasks, a session in Lychee costs 1.5 to 2 times one in Python with Claude Haiku, and 1.4 to 1.6 times when it changes a program of 1,240 lines (about 1.13 with Sonnet): the model reads the specification and reasons longer about a language it has never seen. Its programs passed every hidden test ([measurements](measurements/models.md#whole-sessions-of-a-model)).

## Threads

- **Threads share nothing, on purpose.** Values cross threads only as copies, which costs time proportional to their size; a value with a cycle cannot be sent, two references to one list inside a value arrive as two lists, and a function literal that captures values cannot go to another thread: a compile error (E012) where the literal or a variable made with it stands in the call, also inside of a struct, list, map or enum, and else a runtime error. Each thread is one of the system, with a heap of its own.
- **`make(chan T)` takes any number of values.** A producer that is faster than its consumers fills the memory. `make(chan T, n)` makes `send` wait instead.
- **`stopping()` is polled**: there is no channel for a stop request, so `select` cannot wait for one. The first call is what takes Ctrl+C over from the system.

## Servers and network

- **Some 500 slow handlers of `http_serve` may run at once on Linux**; more of them delay the other connections of their workers. `web_serve` answers as if one request came after the other: requests run beside each other when the handler changes nothing but databases, else all wait for one thread, where any runtime error of a handler ends the program, also a stack overflow from printing a value that leads back to itself ([what decides it](modules/web.md#requests-beside-each-other)). State in memory that handlers share must live in a thread of its own, reached through a channel, or in std/db, whose `Db` all threads may use. A runtime error in a handler answers 500, but what the handler had allocated is abandoned, not freed (a worker that has abandoned too much is replaced, which bounds the memory). The blocking form (`http_accept`, `http_read`) handles one connection at a time.
- **The https server has not been audited.** `http_tls` serves TLS 1.3 only, and there is no HTTP/2. Certificates are files that you bring, or come from Let's Encrypt by themselves (`http_tls_auto`), for names but not for `*.` names; that was tested with an authority of our own, not yet with Let's Encrypt ([HTTPS server](REFERENCE.md#https-server)). Where a mistake in TLS would be costly, put a proxy such as Caddy or nginx in front, and set `https` in std/web's settings.
- **Limits are per client address.** Requests have limits on size and header count, a connection silent for 30 seconds is closed, one address gets at most a quarter of the open connections, and `web_limit` and `Web.rate` count what one address does. Nothing stops an attack from many addresses.
- **Servers listen on IPv4 only**, and refuse request bodies sent with `Transfer-Encoding`.
- **std/web sessions live in an encrypted cookie** unless a database is given: browsers keep about 4 KB per cookie, and an old cookie works until it ends.
- **The HTTP client is HTTP/1.1 only**: no HTTP/2, no compression but gzip, no proxies, and no cookies kept between requests. A thread makes one request at a time.
- **https on Linux needs TLS 1.3, with X25519 or P-256.** Servers that offer only TLS 1.2 fail with a clear error; SChannel on Windows also speaks TLS 1.2. Linux does not fetch missing intermediate certificates, and neither system checks revocation. See [LINUX.md](LINUX.md).
- **None of the cryptography has been audited** by an outside party. [SECURITY-REVIEW.md](SECURITY-REVIEW.md) says what the project checked itself.
- **std/ai, std/mail and std/oauth have never met a real provider.** They were written after the public documents and tested against false servers that also answer wrongly. Try them with yours before you rely on them.
- **Few protocols.** The library has HTTP, WebSockets and PostgreSQL. std/mail sends mail and does not receive any; std/net gives plain connections over TCP, TLS and UDP to build others on.

## Data

- **The database is for one program at a time**, has no SQL, no outer join, and one join per query. The threads of the program share it, one transaction after the other. See [its limits](modules/db.md#limits). For a server that several programs share there is a client for PostgreSQL ([std/postgres](modules/postgres.md)); there are none for MySQL, SQLite or Redis.
- **Database rows as structs** hold only int, float, bool, byte, str and optionals of them. Forms are flat.
- **Map hashes are seeded, not cryptographic.** The seed is random (from the kernel on Linux, from `rdrand` and the clock of the processor on Windows), another one in each run and thread, and the hash is a multiplication per word. It stops keys prepared in advance; it is not SipHash.
- **Text is bytes.** `len`, `s[i]` and slices count bytes of UTF-8, not letters, and `is_letter` knows a to z only.

## Tools

- **The language server is basic.** It rechecks the whole program on each change (3 ms for a small file; about 53 ms for a large one of the compiler, with 0.22), has no formatting (`lychee fmt` does that), no workspace-wide symbol search, and finds references only in the files the open document loads. Completion after `.` reads the expression before the dot from the text, so it knows names, fields, calls and indexing but not every expression. The standard library opened through "go to definition" is a read-only copy in a temporary folder and is not checked.
- **No debugger.** `lychee profile` runs on Windows and on Linux x86-64 only. Only programs for Linux x86-64 can [record a run](RECORDING.md) for `lychee replay`.
- **Packages are minimal.** There is no registry, no search and no `lychee audit`; a package is found by its git URL and pinned by commit and hash. A package that is no longer needed stays in `lychee.lock` until it is removed by hand. Without git only github.com packages can be downloaded, and an archive from GitHub leaves out files that the repository marks `export-ignore`, so its hash can differ from a clone of the same commit.
- **Small test surface.** The compiler is new and has seen only the programs in this repository and the [model trials](trials/README.md).
