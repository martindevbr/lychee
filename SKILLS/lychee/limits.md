# What Lychee cannot do

Say so when a task needs one of these, and offer the way around instead of guessing at an API.

- **Platforms:** executables for Windows and Linux on x86-64 (`lychee build --target linux`). No macOS, ARM, browser or microcontroller.
- **Interface:** no windows, graphics or terminal libraries. A local website is the usual answer.
- **Libraries:** the standard modules and packages from git repositories in Lychee. No npm, PyPI or crates; no C libraries, only functions of a Windows DLL with `extern`. For the rest, call another program with `run(cmd)`.
- **Databases:** `std/db` only, for one program at a time, without SQL or joins. No drivers for PostgreSQL, MySQL, SQLite or Redis.
- **Network:** no TLS in the server (put Caddy or nginx in front), no HTTP/2, no `wss://` client, no raw TCP or UDP module, no e-mail.
- **Numbers:** 64-bit `int`, `float`, `byte`. No big integers or decimals: keep money in whole cents. `fmt(x, decimals)` is the only format.
- **Language:** no interfaces, inheritance, reflection, macros, exceptions, operator overloading, default arguments, async or mutexes. Instead: enums with `match`, functions as struct fields, generics, threads with channels. There is no `select` over channels and no timeout on `recv`.
- **Tools:** no formatter, debugger or profiler.

For anything not listed here, `lychee spec` and `lychee summary std/NAME` decide: a function that is in neither does not exist.
