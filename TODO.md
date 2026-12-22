# TODO

What Lychee still lacks to reach its goals, checked against the code on 22 December 2026 (0.15.0 and what is unreleased). The goals are five: an AI agent can build a whole website or system in Lychee, the programs are as fast as the fastest languages, a model spends fewer tokens in Lychee than in any other language, the same language runs everywhere, from microcontrollers to browsers and servers, and it is the safest language to write software in, with no loss of speed.

Which libraries come next and why: [docs/LIBRARIES.md](docs/LIBRARIES.md). Who does what, in which order: [docs/todo/PLAN.md](docs/todo/PLAN.md).

Sizes are rough: **S** is a few days of work, **M** one to two weeks, **L** a month or more.

## Only the owner can do these

- **Say yes to a release.** The unreleased part of the [changelog](CHANGELOG.md) repairs wrong results of WebAssembly programs in 0.15.0.
- **A real domain name** for the first run against Let's Encrypt (4.1). Its staging side is free.
- **Paid trials with models** (1.1), and one run of `std/ai` against paid services (14.3).
- **An outside audit** of the cryptography and TLS (19.5), or leave to download public test suites for it.
- **A code-signing certificate** for Windows (16.2).
- **Hardware:** a sensor and a display for the ESP32-S3, a board as radio (20.1, 20.4), an ESP32-C3 (10.2); a Mac if macOS is wanted (10.4).
- **The colors of the website:** four palettes wait on the branch `agente-site`.
- Closed code of a chip maker stays out unless the owner says otherwise (20.5).

## How to read the list

Priorities:

- **P1**: one of the five goals waits on it.
- **P2**: needed for serious use.
- **P3**: improves things but nothing waits on it.

"In doubt" in an item means that it may not be worth doing. What is finished is in [docs/todo/done.md](docs/todo/done.md), one line each. An item that is finished moves there; what it left open stays under its number.

## Open items

Each part is a file of `docs/todo/`; open only the one you need.

<!-- items: written by tools/repo_map.py -->

### [1. Proving the token goal](docs/todo/01-proving-the-token-goal.md)

- 1.1 Sessions cheaper than in Python (P1, M)

### [2. Speed](docs/todo/02-speed.md)

- 2.1 Loops: what is left (P2, M)
- 2.3 Function literals without overhead (P3, M)
- 2.4 Vector instructions (SIMD) (P2, L)
- 2.5 Faster cryptography (P3, M)
- 2.6 Better register allocation and instruction choice (P3, M)
- 2.7 Measure again for the chart (P1, S)

### [3. Memory](docs/todo/03-memory.md)

- 3.1 The reference counts that are left (P3, M)
- 3.2 Cycles (P2, L)
- 3.3 Structs inside lists (P3, L)
- 3.4 Return memory to the system (P3, S)

### [4. Web and network](docs/todo/04-web-and-network.md)

- 4.1 Automatic certificates in the field, and what else HTTPS servers lack (P2, M)
- 4.2 `wss://` in the WebSocket client (P2, S)
- 4.3 HTTP/2 (P3, L)
- 4.4 TLS 1.2 on Linux, revocation, missing intermediates (P2, M)
- 4.5 Plain TCP and UDP for programs, and answers in pieces (P1, M)
- 4.6 Package manager: removing a package (P3, S)

### [5. Concurrency](docs/todo/05-concurrency.md)

- 5.2 Non-blocking handlers (P2, L)
- 5.4 Waiting for the stop without polling (P3, S)
- 5.5 Sharing large read-only data between threads (P3, M)

### [6. Language](docs/todo/06-language.md)

- 6.1 Interfaces (P3, M)
- 6.2 Remaining type gaps (P2, S)
- 6.3 Integer types of exact width (P2, M)
- 6.4 Compile-time evaluation and fixed-size arrays (P3, M)
- 6.5 Typed data: nested forms and rows (P3, S)
- 6.6 Interfaces that stay the same between versions of a library (P3, M)
- 6.7 Better error recovery in the compiler (P3, M)

### [7. Standard library](docs/todo/07-standard-library.md)

- 7.1 Characters beyond ASCII (P3, M)
- 7.2 Logs and metrics (P2, S)
- 7.3 Work for later: a queue and a clock (P2, S)
- 7.4 Sign in with others, and passkeys (P2, M)

### [8. Database](docs/todo/08-database.md)

- 8.2 Several programs on one database (P3, M)
- 8.3 What is still slow or missing (P3, S)

### [9. Tools](docs/todo/09-tools.md)

- 9.1 Debugger support (P3, L)
- 9.2 Profiler (P3, M)
- 9.4 Compile speed for big projects (P3, M)
- 9.5 Language server: formatting and workspace search (P3, M)
- 9.6 Tests that do not hold an agent for half an hour (P1, M)

### [10. Platforms](docs/todo/10-platforms.md)

- 10.1 ARM64 on real processors (P2, S)
- 10.2 Microcontrollers: clock, interrupts, sleep (P2, L)
- 10.3 Web browsers: a UI library (P2, L)
- 10.4 macOS, and WebAssembly outside the browser (P2, L)
- 10.5 Phones (P3, L)

### [11. Self-hosting](docs/todo/11-self-hosting.md)

- 11.3 The compiler in packages (P2, M)

### [12. Quality and trust](docs/todo/12-quality-and-trust.md)

- 12.1 Much more code through the compiler (P1, M)
- 12.3 Windows thread pointer risk (P3, S)
- 12.4 Stable language version (P3, S)

### [13. Low level and interop](docs/todo/13-low-level-and-interop.md)

- 13.1 Calling C libraries on Linux (P2, L)
- 13.2 Producing libraries (P3, M)
- 13.3 Raw memory for systems code (P3, M)

### [14. Data and other services](docs/todo/14-data-and-other-services.md)

- 14.1 A client for PostgreSQL (P1, M)
- 14.2 Mail (P2, S)
- 14.3 Models as a service (P2, M)
- 14.4 Spreadsheets and PDF (P3, M)

### [16. Distribution](docs/todo/16-distribution.md)

- 16.1 Package managers of the systems (P3, S)
- 16.2 Antivirus and code signing on Windows (P2, S)
- 16.3 Smaller executables (P3, S)

### [17. Documentation and community](docs/todo/17-documentation-and-community.md)

- 17.2 Contributing and governance (P3, S)
- 17.3 Documents that say less than there is (P2, S)

### [18. Math and heavy computation](docs/todo/18-math-and-heavy-computation.md)

- 18.1 Fast float arithmetic in the compiler (P2, M)
- 18.2 Larger matrices (P3, M)
- 18.3 Stiff equations and linear programming (P3, M)
- 18.4 Automatic differentiation (P3, M)
- 18.7 Statistics (P2, S)
- 18.8 Parallel loops (P3, M)

### [19. Security](docs/todo/19-security.md)

- 19.2 Configurable stack size of threads (P3, S)
- 19.3 Control flow protection (P3, M)
- 19.5 An outside audit of cryptography and TLS (P1, M)
- 19.7 Denial of service (P2, S)
- 19.8 Capabilities and least privilege (P2, L)
- 19.9 Supply chain: signed releases (P3, S)
- 19.10 Proving the compiler correct (P3, L)
- 19.11 Measuring safety without loss (P2, S)

### [20. Devices and radio](docs/todo/20-devices-and-radio.md)

- 20.1 One description of a device for every system (P1, M)
- 20.2 The compiler checks the hardware (P2, L)
- 20.3 Record a device, replay it without one (P2, S)
- 20.4 Bluetooth Low Energy (P2, L)
- 20.5 Wi-Fi and the network on chips (P3, L)
- 20.6 Only what is used (P2, S)
- 20.7 Faster on the ESP32-S3 (P3, M)

<!-- end of items -->
