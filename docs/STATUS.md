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
| Automatic memory release by reference counting, with a leak report in test runs and a compile error for certain cycles | Working, covered by [tests/memory.lych](../tests/memory.lych) |
| Functions as values, `sort` with a comparison function | Working, covered by [tests/functions.lych](../tests/functions.lych) |
| Function literals with captures, generic functions, structs and enums, `map` `filter` `fold` `any` `all` `sum` `sort_by` | Working, covered by [tests/closures.lych](../tests/closures.lych) and [tests/generics.lych](../tests/generics.lych) |
| Text form of any value in `print`, `str` and interpolation: structs, enums, lists, maps, optionals | Working, covered by [tests/text.lych](../tests/text.lych) |
| `std/fs`, `std/http`, `std/json`, direct DLL calls with `extern` | Working |
| Typed JSON (`json_decode[T]`, `json_encode`), forms into structs, database rows as structs, with the conversions written by the compiler for each type | Working, covered by [tests/json.lych](../tests/json.lych) and [tests/db.lych](../tests/db.lych) |
| Threads, channels with or without a limit, `select`, `recv` with a time limit, `http_serve` with keep-alive on every processor | Working, covered by [tests/threads.lych](../tests/threads.lych) and [tests/http_serve.lych](../tests/http_serve.lych) on both systems |
| HTTP client: `http_get`, `http_post`, `http_fetch`, chunked and gzip bodies, redirects, kept connections, time limits | Working, covered by [tests/http_client.lych](../tests/http_client.lych) against a local server |
| Certificates by themselves (`http_tls_auto`, ACME) | Working against an authority written for the tests, [tests/acme.lych](../tests/acme.lych); not yet tried with Let's Encrypt |
| https server (`http_tls`): TLS 1.3 in Lychee, the same on both systems | Working, covered by [tests/tls_server.lych](../tests/tls_server.lych) and [tests/tools/tls_check.py](../tests/tools/tls_check.py) against OpenSSL, SChannel and curl; not audited |
| https client: SChannel on Windows, a TLS 1.3 client in Lychee with certificate checks on Linux | Working, covered by [tests/x509.lych](../tests/x509.lych) and, on Linux, [tests/tls.lych](../tests/tls.lych) against `openssl s_server` |
| Other programs: `run`, `run_input`, `start`, `wait_proc`, `kill` | Working, covered by [tests/proc.lych](../tests/proc.lych) |
| `std/crypto`: SHA-2, HMAC, HKDF, ChaCha20-Poly1305, AES-GCM, X25519, ECDSA signatures, RSA and ECDSA checks | Working, covered by [tests/crypto.lych](../tests/crypto.lych) with the published test vectors |
| Password hashing: scrypt, PBKDF2-HMAC-SHA256, `password_hash` and `password_check`, constant-time comparison | Working, covered by [tests/password.lych](../tests/password.lych) with the RFC 7914 vectors |
| `std/web`: routes, cookies, encrypted sessions (in the cookie or in std/db), limits per client address, CSRF checks with the field added to forms, urlencoded and multipart forms, static files with ETag and path checks, security headers, `web_serve` | Working, covered by [tests/web.lych](../tests/web.lych) against a local server, with attack cases; see [MODULES.md](modules/web.md) |
| Templates that escape each value for its place in the HTML: text, attributes, URLs, scripts, event attributes, styles | Working, covered by [tests/template_ctx.lych](../tests/template_ctx.lych) |
| Arguments, standard input, environment, time, random numbers, number formatting | Working, covered by [tests/library.lych](../tests/library.lych) |
| Multiple files with `import`, private `_names`, `import "x" as x` with `x.name`, clashes reported where used | Working, covered by [tests/modules.lych](../tests/modules.lych) and the checker cases |
| Directories as packages: `import "shop/stock"` gives `stock.take(x)` | Working, covered by [tests/packages.lych](../tests/packages.lych) |
| Packages from git repositories: `lychee add`, `lychee get`, `lychee.lock` with commits and SHA-256, offline builds that check the hash | Working, covered by [compiler/pkg_tests.lych](../compiler/pkg_tests.lych) and [the recorded commands](../tests/recorded) with local repositories |
| `lychee fmt`, `doc`, `summary`, `profile` (Windows, and Linux on x86-64), `test` with `--only`, `--coverage`, `--slow`, `--bench` and `--seed`, `mcp`, `new`, `upgrade` | Working, covered by [compiler/tools_tests.lych](../compiler/tools_tests.lych), [tests/mcp](../tests/mcp) and [tests/install](../tests/install) |
| Native Windows x86-64 output without external tools | Working |
| Native Linux x86-64 output: static ELF, system calls only, no libc | Working, same suites pass on both systems |
| WebAssembly for pages and node, threads included; JavaScript with `std/js` | Working, covered by [tests/tools/wasm.py](../tests/tools/wasm.py) against native programs, in node and Edge; not tested in Firefox and Safari; see [WASM.md](WASM.md) |
| Programs for the ESP32-S3 without an operating system, `std/chip` | Working on one core and without radio, covered by [tests/tools/chip.py](../tests/tools/chip.py) in a simulator and [tests/tools/board.py](../tests/tools/board.py) on a board; see [EMBEDDED.md](EMBEDDED.md) |
| The same for the ESP32-C3 | Working in the simulator; **never run on a chip** |
| `std/math`, `std/encoding`, `std/hash`, `std/csv`, `std/regex`, `std/template`, `std/url`, `std/heap`, `std/deque` | Working, see [MODULES.md](MODULES.md) |
| `std/time`: dates, time zones with summer time, ISO 8601 and RFC 2822, patterns in both directions | Working, covered by [tests/time.lych](../tests/time.lych), [tests/time_zone.lych](../tests/time_zone.lych) and comparisons with Python |
| `std/big`, `std/decimal`: whole numbers of any size, exact fractions, decimals for money | Working, covered by [tests/big.lych](../tests/big.lych), [tests/decimal.lych](../tests/decimal.lych) and comparisons with Python |
| `std/linalg`, `std/solve`: matrices, equations, integrals, minima | Working, covered by [tests/linalg.lych](../tests/linalg.lych) and [tests/solve.lych](../tests/solve.lych) |
| `std/net`: connections over TCP and TLS, UDP, for any protocol | Working, covered by [tests/net.lych](../tests/net.lych) and comparisons with Python and OpenSSL; see [its page](modules/net.md) |
| `std/ws`: WebSockets with rooms, on the port of the server; a client for `ws://` and `wss://` | Working, covered by [tests/ws.lych](../tests/ws.lych) and [tests/tools/ws_frames.py](../tests/tools/ws_frames.py) |
| `std/compress`, `std/zip`, `std/args`: gzip, zlib, deflate and zip archives with limits on what unpacks; command-line arguments as a struct or an enum; packed answers of `http_serve` | Working, covered by [tests/compress.lych](../tests/compress.lych), [tests/zip.lych](../tests/zip.lych), [tests/args.lych](../tests/args.lych), [tests/http_gzip.lych](../tests/http_gzip.lych) and comparisons with Python; see [MODULES.md](MODULES.md) |
| `std/xlsx`: spreadsheets read and written, as text or as structs | Working, covered by [tests/xlsx.lych](../tests/xlsx.lych) and comparisons with openpyxl and XlsxWriter; not tried with files saved by Excel or LibreOffice |
| `std/db`: a database in one file with a write-ahead log, crash recovery, transactions larger than memory, tables of rows, indexes, queries with a join, counts and sums, files that shrink | Working, covered by [tests/db.lych](../tests/db.lych), [tests/db_join.lych](../tests/db_join.lych) and [tests/tools/db_power.py](../tests/tools/db_power.py), which simulates crashes; see [MODULES.md](modules/db.md) |

## Roadmap

What is still missing, with priorities, is in [TODO.md](../TODO.md). Which libraries come next is in [LIBRARIES.md](LIBRARIES.md). What to expect of what exists is in [LIMITS.md](LIMITS.md).
