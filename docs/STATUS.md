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
| Core library: strings, lists, `remove`, `sort_ints`, `sort_strs`, conversion | Working |
| Equality by content for any type, accepted forms from other languages, default field values | Working, covered by [tests/habits.lych](../tests/habits.lych) |
| Automatic memory release by reference counting, with a leak report in test runs and a compile error for certain cycles | Working, covered by [tests/memory.lych](../tests/memory.lych) |
| Functions as values, `sort` with a comparison function | Working, covered by [tests/functions.lych](../tests/functions.lych) |
| Function literals with captures, generic functions, structs and enums, `map` `filter` `fold` `any` `all` `sum` `sort_by` | Working, covered by [tests/closures.lych](../tests/closures.lych) and [tests/generics.lych](../tests/generics.lych) |
| Text form of any value in `print`, `str` and interpolation: structs, enums, lists, maps, optionals | Working, covered by [tests/text.lych](../tests/text.lych) |
| `std/fs`, `std/http`, `std/json`, direct DLL calls with `extern` | Working |
| Typed JSON (`json_decode[T]`, `json_encode`), forms into structs, database rows as structs, with the conversions written by the compiler for each type | Working, covered by [tests/json.lych](../tests/json.lych) and [tests/db.lych](../tests/db.lych) |
| Threads, channels, `http_serve` with keep-alive on every processor | Working, covered by [tests/threads.lych](../tests/threads.lych) and [tests/http_serve.lych](../tests/http_serve.lych) on both systems |
| HTTP client: `http_get`, `http_post`, `http_fetch`, chunked bodies, redirects, kept connections, time limits | Working, covered by [tests/http_client.lych](../tests/http_client.lych) against a local server |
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
| Packages from git repositories: `lychee add`, `lychee get`, `lychee.lock` with commits and SHA-256, offline builds that check the hash | Working, covered by the Rust tests with local repositories and by [tests/pkgproj](../tests/pkgproj) |
| Native Windows x86-64 output without external tools | Working |
| Native Linux x86-64 output: static ELF, system calls only, no libc | Working, same suites pass on both systems |
| `std/math`, `std/time`, `std/encoding`, `std/hash`, `std/csv`, `std/regex`, `std/template`, `std/url`, `std/heap`, `std/deque` | Working, see [MODULES.md](MODULES.md) |
| `std/compress`, `std/zip`, `std/args`: gzip, zlib, deflate and zip archives with limits on what unpacks; command-line arguments as a struct or an enum; packed answers of `http_serve` | Working, covered by [tests/compress.lych](../tests/compress.lych), [tests/zip.lych](../tests/zip.lych), [tests/args.lych](../tests/args.lych), [tests/http_gzip.lych](../tests/http_gzip.lych) and comparisons with Python; see [MODULES.md](MODULES.md) |
| `std/db`: a database in one file with a write-ahead log, crash recovery, transactions, tables of rows, indexes and queries | Working, covered by [tests/db.lych](../tests/db.lych), including simulated crashes; see [MODULES.md](modules/db.md) |

## Roadmap

The full list of what is still missing, explained item by item, is in [TODO.md](../TODO.md).

1. Removing most reference count operations (borrowed values, moves at the last use) and reporting provable cycles at compile time.
2. Loop optimizations and removal of bounds checks. The design of the code generator is in [BACKEND.md](BACKEND.md).
3. Microcontrollers: RISC-V first (ESP32-C3), then Xtensa (ESP32-S3). The plan and its open questions are in [EMBEDDED.md](EMBEDDED.md).
4. One compiler, written in Lychee and built by the release before it. See [SELFHOST.md](SELFHOST.md).
