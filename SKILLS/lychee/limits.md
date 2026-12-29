# What Lychee cannot do

Say so when a task needs one of these, and offer the way around instead of guessing at an API.

- **Platforms:** executables for Windows on x86-64 and Linux on x86-64 and ARM64 (`lychee build --target linux`, `linux-arm64`), macOS on Apple silicon (`macos-arm64`), WebAssembly for pages and node (`--target wasm`), programs without radio for the ESP32-S3 (`--target esp32s3`) and, tried only in a simulator, the ESP32-C3. No Macs with Intel, no Windows on ARM, no phones.
- **Interface:** no windows, graphics or terminal libraries. A local website is the usual answer. In a page, `std/js` calls JavaScript.
- **Libraries:** the standard modules and packages from git repositories in Lychee. No npm, PyPI or crates. Functions of C libraries are called with `extern "x.dll|libx.so.1" fn f(p ptr, n int) int`, on Windows, Linux and macOS; `lychee build --lib x.lych` makes a library for C and Python (`lychee spec extern`). For the rest, call another program with `run(["prog", x])`.
- **Databases:** `std/db` for one program at a time, shared by its threads, without SQL; a query joins two tables at most. `std/postgres` for a PostgreSQL server. No drivers for MySQL, SQLite or Redis.
- **Network:** no HTTP/2, no receiving of e-mail (std/mail sends), no clients for other protocols: write one with std/net (TCP, TLS, UDP). Servers do have https: `http_tls_auto` gets the certificate, `http_tls` takes files; the TLS code has not been audited.
- **Not tried with a real provider yet:** `std/ai`, `std/mail`, `std/oauth`. Say so, and let the user try them with their own account.
- **Numbers:** `int` and `float` of 64 bits, and `byte`. Larger ints, fractions and decimals are functions of std/big and std/decimal, without operators.
- **Language:** no interfaces, inheritance, reflection, macros, exceptions, operator overloading, default arguments, async or mutexes. Instead: enums with `match`, functions as struct fields, generics, threads with channels and `select`.
- **Tools:** no debugger; `lychee replay` answers questions about a recorded run (recording: Linux x86-64). `lychee profile` runs on Windows, macOS and Linux x86-64, and for WebAssembly in node.

For anything not listed here, `lychee spec` and `lychee summary std/NAME` decide: a function that is in neither does not exist.
