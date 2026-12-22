# Done

Items of the list that are finished, with the version. What an item left open is still in the part it belongs to, under the same number.

| Item | What there is | Since |
|---|---|---|
| 1.2 Shrink what a model must read first | `lychee spec` is 2,375 tokens; threads, packages, JSON of unknown shape and each module on demand | 0.14 |
| 4.1 HTTPS server | `http_tls` and `http_to_https` in std/http, TLS 1.3 in std/tls13 | 0.14 |
| 4.2 WebSocket, cookies, sessions, uploads | std/ws, std/web, uploads to files, Range requests, `web_limit` | 0.14 |
| 4.6 Package manager | `lychee add`, `lychee get`, `lychee.lock` with commits and hashes | 0.11 |
| 5.1 `select` and timeouts on channels | `select(a, b, ms)`, `recv(c, ms)`, limits with `make(chan T, n)`, `ws_messages`. Their cost to plain `send` and `recv` is not measured | 0.14 |
| 5.3 A crash in one request must not stop the server | recover points in `http_serve` | 0.11 |
| 5.4 Graceful shutdown and signals | `stopping()`; `http_serve` ends its requests | 0.11 |
| 6.5 Typed JSON and data mapping | `json_decode[T]`, `json_encode`, `form_decode[T]`, rows as structs, optional numbers | 0.11 |
| 6.6 Private names and namespaces | `_name`, `import "x" as a`, `lychee.mod`, `lychee summary` | 0.11 |
| 10.1 A portable compiler architecture | `compiler/target.lych`, errors for what a target lacks | 0.14 |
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
