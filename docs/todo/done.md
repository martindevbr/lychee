# Done

Items of the list that are finished, with the version. What an item left open is still in the part it belongs to, under the same number.

| Item | What there is | Since |
|---|---|---|
| 1.2 Shrink what a model must read first | `lychee spec` is 2,375 tokens; threads, packages, JSON of unknown shape and each module on demand | 0.14 |
| 3.2 Cycles | Values that refer to each other are found by a search in small steps ([research](../research/12-cycles.md)). Programs whose types cannot form cycles pay nothing | 0.34 |
| 4.1 HTTPS server | `http_tls` and `http_to_https` in std/http, TLS 1.3 in std/tls13 | 0.14 |
| 4.2 WebSocket, cookies, sessions, uploads | std/ws, std/web, uploads to files, Range requests, `web_limit` | 0.14 |
| 4.6 Package manager | `lychee add`, `lychee get`, `lychee.lock` with commits and hashes | 0.11 |
| 5.1 `select` and timeouts on channels | `select(a, b, ms)`, `recv(c, ms)`, limits with `make(chan T, n)`, `ws_messages`. Their cost to plain `send` and `recv` is not measured | 0.14 |
| 5.3 A crash in one request must not stop the server | recover points in `http_serve` | 0.11 |
| 5.4 Graceful shutdown and signals | `stopping()`; `http_serve` ends its requests | 0.11 |
| 6.5 Typed JSON and data mapping | `json_decode[T]`, `json_encode`, `form_decode[T]`, rows as structs, optional numbers | 0.11 |
| 6.6 Private names and namespaces | `_name`, `import "x" as a`, `lychee.mod`, `lychee summary` | 0.11 |
| 10.1 A portable compiler architecture | `compiler/load/target.lych`, errors for what a target lacks | 0.14 |
| 10.3 Web browsers | WebAssembly, std/js, the playground on compiled code | 0.14 |
| 11.1 Code generator in Lychee | the whole compiler with its commands and language server; it builds itself | 0.14 |
| 11.2 Removing the compiler in Rust | releases, CI and the tools start from the release pinned in `tools/seed.json` | 0.15 |
| 12.2 Security review of TLS and crypto | by the project itself, [SECURITY-REVIEW.md](../SECURITY-REVIEW.md); an outside one is item 19.5 | 0.14 |
| 15.1 Ready-made setup for coding agents | `lychee new`, `lychee mcp`, `llms.txt`, the skill in `SKILLS/lychee` | 0.13 |
| 15.2 Machine-readable diagnostics | `--json` with edits | 0.11 |
| 15.3 Project templates | `lychee new site\|api\|cli\|worker` | 0.11 |
| 16.1 Releases and installation | releases, `install.ps1`, `install.sh`, `lychee upgrade` | 0.11 |
| 17.1 Website, tutorial and playground | the site, [TUTORIAL.md](../TUTORIAL.md), the playground | 0.13 |
| 18.2 Vectors and matrices, 18.3 equation solvers | std/linalg, std/solve | 0.13 |
| 19.1 Integer overflow | checked `+ - *`, `wrapping_add` and the others; the cost is in [the measurements](../MEASUREMENTS.md#scoreboard) | 0.11 |
| 19.2 Clear stop on stack overflow | reported with the calls, on both systems | 0.11 |
| 19.3 Address space randomization | on both systems | 0.13 |
| 19.4 Safe boundaries for unsafe code | known files, fuzzed parsers, the checking mode | 0.14 |
| 19.6 Web safety by default | escaping by place, safe cookies, CSRF, headers, limits, processes without a shell, encrypted sessions | 0.14 |
| 2.2 Bounds check removal | one look before a loop replaces the checks in it; `[]bool` in bytes; what is left is item 2.1 | 0.15, 0.16 |
| 3.1 Most reference count operations | borrowed locals, lent arguments, moves at the last use; what is left keeps the number | 0.14 |
| 3.4 Large blocks go back to the system | large lists grow in place | 0.17 |
| 4.3 Compression | std/compress, packed answers of `http_serve`, unpacking in the http client | 0.17 |
| 4.1 Certificates by themselves | `http_tls_auto`, tried only against an authority of our own; RSA keys | 0.17 |
| 6.2 `[1, x]`, `max(1, x)` and `[[], [1.0]]` with a float | checked on 22 December 2026 | 0.14 |
| 6.3 Overflow stops the program | see 19.1; types of exact width are still open | 0.11 |
| 7.1 Dates and time zones, command-line arguments, big numbers, templates by context | std/time, std/args, std/big, std/template | 0.16, templates 0.14 |
| 8.1 Joins, groups, files that shrink, large transactions | [std/db](../modules/db.md) | 0.17 |
| 9.1 Stack traces | every runtime error prints its calls with lines | 0.11 |
| 9.3 Formatter, documentation, test options | `lychee fmt`, `lychee doc`, `lychee test --only --coverage --bench` | 0.17 |
| 10.3 Threads in the browser | Web Workers, nothing shared | 0.15 |
| 10.2 First microcontroller | ESP32-C3, in a simulator | 0.15 |
| 14.2 gzip and zip | std/compress, std/zip | 0.17 |
| 16.3 No code for threads in programs without them | 22 KB against 36 KB on Windows, before hello world shrank | checked 22 December 2026 |
| 17.1 Search in the documentation | on the website | 0.17 |
| 18.5 Big integers, fractions, decimals | std/big, std/decimal | 0.17 |
| 18.9 Measuring the math | std/linalg and std/solve against NumPy and SciPy, [numbers](../measurements/linalg.md) | 0.13 |
| 19.7 Limits against cheap attacks | sizes, slow clients, connections per address, seeded hashes, regex searches in line with the text | 0.11 to 0.17 |
| 19.9 Reproducible builds | CI compares the compiler built on both systems, byte by byte | 0.15 |
| 4.2, 4.5 TCP, TLS and UDP for programs | `std/net`, `wss://` in `ws_connect`, answers in pieces with `http_stream` | 0.17 |
| 14.1 PostgreSQL | `std/postgres`: a pool, typed rows level with libpq, SCRAM and checked TLS | 0.18 |
| 14.4 Spreadsheets | `std/xlsx` | 0.18 |
| 17.3 Documents that are true | `check_docs.py` runs in CI what the pages claim | 0.18 |
| 18.7 Statistics | `std/stats`, `std/special`, `std/fourier` | 0.18 |
| Logs, jobs, processes | `std/log`, `std/jobs`, `std/proc` | 0.18 |
| 20.1 A bus for chips and Linux | `std/bus`, tried on an ESP32-S3 with a screen, a keyboard and a motion sensor | 0.18 |
| 2.7 Measured again for the chart | a quiet desktop, all languages in turns, `docs/bench/compare.py`; the next time after a change that speed depends on | 0.20 |
| 9.6 Tests that hold nobody | `tools/check`: one queue with limits, results kept by the program; complete sets on GitHub in about ten minutes | 0.17 |
| 9.2 A profiler | `lychee profile`, Windows and Linux x86-64 | 0.25 |
| 5.2 Slow handlers of `http_serve` | another thread takes the other connections over, Linux | 0.24 |
| 14.3 Models as a service, 7.4 sign-in, mail | `std/ai`, `std/oauth`, `std/mail`; not yet against real providers | 0.19 to 0.23 |
| 2.4 Vectors in simple loops, 18.1 `fma`, `floor` without jumps | [what becomes vectors](../BACKEND.md#loops-with-vectors) | 0.19 |
| 2.5 Ciphers ahead of OpenSSL, X25519 and P-256 with `mulx` | [the numbers](../measurements/crypto.md) | 0.17, 0.20 |
| 8.2 A database for all threads of a program | `db_snapshot`, `db_check`; 0.26.0 could damage a file, 0.26.1 and 0.27.1 repaired that and more | 0.26, 0.27.1 |
| 8.3 Commits level with SQLite, CSV into structs, floats with an exponent read fast | std/db, `csv_row_as` | 0.20, 0.21 |
| 10.1 Linux on ARM64 | the suites pass on a server of GitHub; releases have it | 0.19 |
| 10.2 A chip on a real board | ESP32-S3, and a calculator for the Cardputer ADV | 0.17, 0.18 |
| 11.3 The compiler in packages | 20 packages in layers, and a test that keeps them so | 0.22 |
| 16.3 Smaller executables | hello world: 342 bytes on Linux, 1,024 on Windows; [size.md](../measurements/size.md) | 0.19 |
| 17.2 A guide for contributors | `CONTRIBUTING.md`; templates for issues are open | 0.18 |
| 18.2 Sparse matrices, `eig`, products on several threads; 18.3 stiff equations, linear programming, fitting | std/sparse, std/linalg, std/solve | 0.19 |
| 18.4 Derivatives given by the program | `minimize_grad`, `curve_fit_grad` | 0.19 |
| 19.6 Templates checked by the compiler | a wrong constant template is an error with its line | 0.24 |
| 19.7 Values that a server leaves behind are seen | `log_metrics` names the paths; freeing cycles is item 3.2 | 0.24 |
| 12.1 Whole random programs | `fuzz_programs.py`, on every target | 0.27 |
| 13.1 C libraries on Linux; 13.2 libraries for C and Python | `extern "libx.so.1" fn`, `lychee build --lib` | 0.46 |
| 18.8 Parallel loops | `parallel for`, `parallel_map` | 0.46 |
