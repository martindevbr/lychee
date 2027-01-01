# What works today

| Area | State |
|---|---|
| Functions, structs, lists, strings, optionals, constants | Working, covered by [tests/core.lych](../tests/core.lych) |
| Enums with data, exhaustive `match`, maps, 64-bit floats | Working, covered by [tests/types.lych](../tests/types.lych) |
| Fallible functions with `?`, `or`, `catch`, `fail` | Working |
| String interpolation, slicing, core string library | Working |
| Bounds checks, division checks, located runtime traps | Working |
| Integer overflow checks with `wrapping_add`, `wrapping_sub`, `wrapping_mul`; stack traces on every runtime error; a reported stack overflow | Working, covered by [tests/errors.lych](../tests/errors.lych) on both systems |
| `http_serve`: a runtime error answers 500 and the server goes on; `stopping()` and a graceful stop on Ctrl+C or SIGTERM | Working, covered by [tests/http_serve.lych](../tests/http_serve.lych) (the signal test on Linux) |
| Test blocks and `lychee test` | Working |
| Diagnostics with fix hints, JSON output | Working |
| Language server (`lychee lsp`): errors as you type, hover, definition, completion, signature help, outline, references, rename, quick fixes | Working, covered by [tests/lsp](../tests/lsp) |
| Core library: strings with upper and lower case beyond ASCII, lists, sorting, conversion | Working, covered by [tests/text_case.lych](../tests/text_case.lych) and [tests/lists.lych](../tests/lists.lych) |
| Equality by content for any type, accepted forms from other languages, default field values | Working, covered by [tests/habits.lych](../tests/habits.lych) |
| Automatic memory release by reference counting, with cycles found by a search, and a leak report in test runs | Working, covered by [tests/memory.lych](../tests/memory.lych), [tests/cycles.lych](../tests/cycles.lych) and [tests/cycles_random.lych](../tests/cycles_random.lych) |
| Functions as values, `sort` with a comparison function | Working, covered by [tests/functions.lych](../tests/functions.lych) |
| Function literals with captures, generic functions, structs and enums, `map` `filter` `fold` `any` `all` `sum` `sort_by` | Working, covered by [tests/closures.lych](../tests/closures.lych) and [tests/generics.lych](../tests/generics.lych) |
| Text form of any value in `print`, `str` and interpolation: structs, enums, lists, maps, optionals | Working, covered by [tests/text.lych](../tests/text.lych) |
| `std/fs`, `std/http`, `std/json`, calls of C libraries with `extern` | Working |
| Libraries for C and Python, `lychee build --lib` | Working on Windows and Linux, on x86-64 and on Linux for ARM64; new on macOS |
| Typed JSON (`json_decode[T]`, `json_encode`), forms into structs, database rows as structs, with the conversions written by the compiler for each type | Working, covered by [tests/json.lych](../tests/json.lych) and [tests/db.lych](../tests/db.lych) |
| Threads, channels with or without a limit, `select`, `recv` with a time limit, `http_serve` with keep-alive on every processor, and other requests answered beside slow ones | Working, covered by [tests/threads.lych](../tests/threads.lych) and [tests/http_serve.lych](../tests/http_serve.lych) on both systems |
| HTTP client: `http_get`, `http_post`, `http_fetch`, `http_stream` for answers in pieces, chunked and gzip bodies, redirects, kept connections, time limits | Working, covered by [tests/http_client.lych](../tests/http_client.lych) against a local server |
| Certificates by themselves (`http_tls_auto`, ACME) | Working against an authority written for the tests, [tests/acme.lych](../tests/acme.lych); not yet tried with Let's Encrypt |
| https server (`http_tls`): TLS 1.3 in Lychee, the same on both systems | Working, covered by [tests/tls_server.lych](../tests/tls_server.lych) and [tests/tools/tls_check.py](../tests/tools/tls_check.py) against OpenSSL, SChannel and curl; not audited |
| https client: SChannel on Windows but for hosts of `net_trust`; for those, and on Linux, a client for TLS 1.3 and 1.2 in Lychee with certificate checks | Working, covered by [tests/x509.lych](../tests/x509.lych) and, on Linux, [tests/tls.lych](../tests/tls.lych) against `openssl s_server` |
| Other programs: `run`, `run_input`, `start`, `wait_proc`, `kill`; `std/proc` watches and limits them | Working, covered by [tests/proc.lych](../tests/proc.lych) and [tests/process.lych](../tests/process.lych) |
| `std/crypto`: SHA-2, HMAC, HKDF, ChaCha20-Poly1305, AES-GCM, X25519, ECDSA and RSA signatures and their checks | Working, covered by [tests/crypto.lych](../tests/crypto.lych) with the published test vectors; not audited |
| Password hashing: scrypt, PBKDF2-HMAC-SHA256, `password_hash` and `password_check`, constant-time comparison | Working, covered by [tests/password.lych](../tests/password.lych) with the RFC 7914 vectors |
| `std/web`: routes, cookies, encrypted sessions (in the cookie or in std/db), limits per client address, CSRF checks with the field added to forms, urlencoded and multipart forms, static files with ETag and path checks, security headers, `web_serve` | Working, covered by [tests/web.lych](../tests/web.lych) against a local server, with attack cases; see [MODULES.md](modules/web.md) |
| Templates that escape each value for its place in the HTML: text, attributes, URLs, scripts, event attributes, styles. A wrong constant template is an error of the compiler | Working, covered by [tests/template_ctx.lych](../tests/template_ctx.lych) |
| Arguments, standard input, environment, time, random numbers, number formatting | Working, covered by [tests/library.lych](../tests/library.lych) |
| Multiple files with `import`, private `_names`, `import "x" as x` with `x.name`, clashes reported where used | Working, covered by [tests/modules.lych](../tests/modules.lych) and the checker cases |
| Directories as packages: `import "shop/stock"` gives `stock.take(x)` | Working, covered by [tests/packages.lych](../tests/packages.lych) |
| Packages from git repositories: `lychee add`, `lychee get`, `lychee.lock` with commits and SHA-256, offline builds that check the hash | Working, covered by [compiler/pkg_tests.lych](../compiler/pkg_tests.lych) and [the recorded commands](../tests/recorded) with local repositories |
| `lychee fmt`, `doc`, `summary`, `profile` (Windows, and Linux on x86-64), `test` with `--only`, `--coverage`, `--slow`, `--bench` and `--seed`, `mcp`, `new`, `upgrade` | Working, covered by [compiler/tools_tests.lych](../compiler/tools_tests.lych), [tests/mcp](../tests/mcp) and [tests/install](../tests/install) |
| Native Windows x86-64 output without external tools | Working |
| Native Linux x86-64 output: static ELF, system calls only, no libc | Working, same suites pass on both systems |
| The same for Linux on ARM64, and `lychee` itself there | Working, the suites pass on a server of GitHub; not tried on a Raspberry Pi, nor with pages of 16 or 64 KB; see [ARM64.md](ARM64.md) |
| WebAssembly for pages and node, threads included; JavaScript with `std/js` | Working, covered by [tests/tools/wasm.py](../tests/tools/wasm.py) against native programs, in node and Edge; not tested in Firefox and Safari; see [WASM.md](WASM.md) |
| Programs for the ESP32-S3 without an operating system, `std/chip` | Working on one core and without radio; I2C and SPI with `std/bus`, on Linux too; covered by [tests/tools/chip.py](../tests/tools/chip.py) in a simulator and [tests/tools/board.py](../tests/tools/board.py) on a board; see [EMBEDDED.md](EMBEDDED.md) |
| The same for the ESP32-C3 | Working in the simulator; **never run on a chip** |
| `std/math`, `std/encoding`, `std/hash`, `std/csv` (whole or row by row), `std/regex`, `std/template`, `std/url`, `std/heap`, `std/deque`, `std/pack` | Working, see [MODULES.md](MODULES.md) |
| `std/time`: dates, time zones with summer time, ISO 8601 and RFC 2822, patterns in both directions | Working, covered by [tests/time.lych](../tests/time.lych), [tests/time_zone.lych](../tests/time_zone.lych) and comparisons with Python |
| `std/big`, `std/decimal`: whole numbers of any size, exact fractions, decimals for money | Working, covered by [tests/big.lych](../tests/big.lych), [tests/decimal.lych](../tests/decimal.lych) and comparisons with Python |
| `std/linalg`, `std/sparse`, `std/solve`: matrices, equations, integrals, minima, linear programming, curve fitting | Working, covered by [tests/linalg.lych](../tests/linalg.lych), [tests/solve.lych](../tests/solve.lych) and comparisons with NumPy and SciPy |
| `std/stats`, `std/special`, `std/fourier`: statistics, distributions, Fourier transforms | Working, covered by comparisons with NumPy and SciPy; see [MODULES.md](MODULES.md) |
| `std/serial`: serial ports; `lychee flash` and `lychee monitor` for the ESP32-S3 and ESP32-C3 | Working on Windows, Linux and macOS; covered by [tests/serial.lych](../tests/serial.lych) and [tests/macos/serial.lych](../tests/macos/serial.lych), and against a false chip by [compiler/flash_tests.lych](../compiler/flash_tests.lych) and [tests/tools/false_board.lych](../tests/tools/false_board.lych); not yet seen by a real chip |
| `std/net`: connections over TCP and TLS, UDP, for any protocol | Working, covered by [tests/net.lych](../tests/net.lych), [tests/net_tls.lych](../tests/net_tls.lych) for servers with TLS, and comparisons with Python and OpenSSL; see [its page](modules/net.md) |
| `std/ws`: WebSockets with rooms, on the port of the server; a client for `ws://` and `wss://` | Working, covered by [tests/ws.lych](../tests/ws.lych) and [tests/tools/ws_frames.py](../tests/tools/ws_frames.py) |
| `std/compress`, `std/zip`, `std/args`: gzip, zlib, deflate and zip archives with limits on what unpacks; command-line arguments as a struct or an enum; packed answers of `http_serve` | Working, covered by [tests/compress.lych](../tests/compress.lych), [tests/zip.lych](../tests/zip.lych), [tests/args.lych](../tests/args.lych), [tests/http_gzip.lych](../tests/http_gzip.lych) and comparisons with Python; see [MODULES.md](MODULES.md) |
| `std/xlsx`: spreadsheets read and written, as text or as structs | Working, covered by [tests/xlsx.lych](../tests/xlsx.lych) and comparisons with openpyxl and XlsxWriter; not tried with files saved by Excel or LibreOffice |
| `std/pdf`: PDF files with text, tables, images, TrueType fonts and links | Working, covered by [tests/pdf.lych](../tests/pdf.lych); read back by hand with MuPDF, pypdf and fontTools, not tried with Adobe Reader |
| `std/db`: a database in one file with a write-ahead log, crash recovery, transactions larger than memory, tables of rows, indexes, queries with a join, counts and sums, files that shrink, shared by the threads of a program, `db_check` for a file in doubt | Working, covered by [tests/db.lych](../tests/db.lych), [tests/db_join.lych](../tests/db_join.lych) and [tests/tools/db_power.py](../tests/tools/db_power.py), which simulates crashes; see [its page](modules/db.md) |
| `std/postgres`: a client with a pool, typed rows, transactions, checked TLS | Working, covered by [tests/postgres.lych](../tests/postgres.lych) and by [tests/tools/pg_check.py](../tests/tools/pg_check.py) with a real server and a hostile one |
| `std/log`, `std/jobs`: log lines, numbers for Prometheus, work for later in a table | Working, covered by [tests/log.lych](../tests/log.lych) and [tests/jobs.lych](../tests/jobs.lych) |
| `std/ai`: language models, answers in pieces and as structs, tools | Works against false providers of both forms, [tests/ai.lych](../tests/ai.lych); **never tried with a real one** |
| `std/mail`: sending mail over SMTP, with files and DKIM | Works against false servers, [tests/mail.lych](../tests/mail.lych); **never tried with a real one** |
| `std/oauth`: sign-in with an OpenID provider or GitHub, passkeys | Works against false providers and the virtual device of a browser, [tests/oauth.lych](../tests/oauth.lych); **never tried with a real one** |

## Roadmap

What is still missing, with priorities, is in [TODO.md](../TODO.md). Which libraries come next is in [LIBRARIES.md](LIBRARIES.md). What to expect of what exists is in [LIMITS.md](LIMITS.md).
