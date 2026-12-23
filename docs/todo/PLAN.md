# The plan of work

Written on 22 December 2026. A package is the work of one agent. At most five run at a time, and two in the same wave never edit the same files. The numbers are items of [the list](../../TODO.md) and of [the libraries](../LIBRARIES.md) (`L1`).

## Rules for every package

- A worktree and a branch of its own. The one who coordinates merges, pushes, and edits `CHANGELOG.md`, `TODO.md`, `docs/todo/` and `docs/FILES.md`; the agent puts the text for them into its report.
- One heavy job at a time on Linux, through the tool of package 1A as soon as it exists.
- Finished means: tests against something written by others, the fuzzers and the checking mode where they apply, both systems, the page in `docs/modules/`, and one real program in `examples/` that CI runs.
- What the owner has to do or allow is at the top of [TODO.md](../../TODO.md). No package waits for it silently.

## Before wave 1: the coordinator

1. **Merge the four branches**, in this order: `agente-ws`, `agente-estrutura`, `agente-wasm`, `agente-esp32s3`. Tried with `git merge-tree`: none conflicts with `volta33`. Between them, besides `docs/FILES.md`, which is generated: `back.lych` (ws and estrutura), `regalloc.lych` (estrutura and wasm; estrutura rewrote most of it, so test ARM64 again), and twelve small places between wasm and esp32s3. Then all suites once, on the result.
2. **One commit that registers the new modules**, so that packages do not meet in the same lists: `net`, `log`, `jobs`, `bus`, `postgres`, `mail`, `ai`, `oauth`, `xlsx`, `pdf`, `serial`, `stats` as a file with one comment line each in `std/`, their names in `compiler/std_files.lych` and `compiler/load.lych`, an empty section each in `SPEC.md`, a page in `docs/modules/`, and `net` and `bus` in `RAW` of `tests/std_rules.lych`. A module that is not finished at a release is taken out of the lists for it.

## Wave 1: starts when that is done

| | Package | Goal | Files | Proof | Size |
|---|---|---|---|---|---|
| 1A | Test tool (9.6) | no agent waits half an hour, the machine does not run out of memory | `tools/check.py`, `tests/tools/interpreter.sh`, `chip.py`, `wasm.py`, `.github/workflows/ci.yml` | time of the long round before and after; a planted error is found with selection and memory of results on; a killed test is "killed", not "failed" | M |
| 1B | `std/net` (L1, 4.5, 4.2) | TCP, TLS and UDP for programs; `wss://`; answers of `http_fetch` in pieces | `std/net*`, `std/http_client*`, `std/tls_*`, `std/ws*`, `std/os_*_net` | echo against Python, TLS against `openssl s_server`, cuts at every byte | M |
| 1C | `std/bus` (L9, 20.1, 20.3) | I2C and SPI on the ESP32-S3, on Linux, and replayed anywhere | `std/bus*`, `std/chip`, `std/os_chip*`, `compiler/xt_sim`, `compiler/target`, `examples/chip` | two controllers of the chip talking to each other on the board; recordings that run on both systems | M |
| 1D | `std/log`, `std/jobs`, regex (L5, L8, 19.7) | logs and metrics; work for later that survives a crash; `regex_find_all` in line with the text | `std/log*`, `std/jobs*`, `std/regex*` | process killed at many moments; hostile text in logs; the time of the search on growing texts | M |
| 1E | Messages and small gaps (6.2) | the four wrong hints right, and the forms that could simply work | `compiler/check*`, `compiler/parser*`, `compiler/lexer`, `compiler/ast`, `compiler/printer`, `tests/recorded` | a case for each; `fuzz_check.py`; old programs give the same bytes | S |

1C and 1E both work in `compiler/`, on different files. 1E is small on purpose: it has to be merged before the move.

## Alone, on a quiet machine: measuring (2.7, 19.11)

After wave 1 is merged and before wave 2 starts, with **no other agent running**: about a night. The speed branches are in by then, and the move after it does not change the programs. Files: `docs/bench/`, `docs/measurements/`, `docs/MEASUREMENTS.md`, `docs/charts/`, and the chart of the README. This is also the moment for a release, when the owner says yes.

## Wave 2: the compiler moves, the library goes on

| | Package | Goal | Files | Proof | Size | After |
|---|---|---|---|---|---|---|
| 2A | Compiler into packages (11.3) | short names, layers that the compiler checks | all of `compiler/`, `tools/`, `docs/ARCHITECTURE.md`, `docs/PACKAGES.md`, `docs/BACKEND.md` | the programs it writes are the same bytes; no cycles | M | every branch that touches `compiler/` |
| 2B | `std/postgres` (L2, 14.1) | the database of existing systems | `std/postgres*` | a server of version 17 started by the test; a false, hostile server | M | 1B |
| 2C | `std/mail`, `std/xlsx` (L4, L11) | mail out; spreadsheets both ways | `std/mail*`, `std/xlsx*` | Python's `email` reads the messages; hostile archives | M | 1B |
| 2D | `std/ai` (L3, 14.3) | models as a service, tools and pieces of answers | `std/ai*` | a false server that replays and damages answers; a local model server | M | 1B |
| 2E | Documents that are behind, `std/stats` (17.3, 18.7) | no page says less than there is; statistics | `docs/LIMITS.md`, `docs/STATUS.md`, `docs/WHY.md` and the other guides, `CONTRIBUTING.md`, `std/stats*` | claims that can be run are run in CI; results against Python's `statistics` | M | 1A |

`tools/repackage.py` was written before the ESP32-S3: 2A first gives the `xt*` files a package. Nobody else touches `compiler/` in this wave.

## Wave 3: on the new layout

| | Package | Goal | Files | Proof | Size | After |
|---|---|---|---|---|---|---|
| 3A | The compiler checks the hardware (20.2, 20.6, 19.8 first step) | report, board, lock, budget; the same for packages on servers | `compiler/load`, `compiler/riscv`, `compiler/xtensa`, the commands, `std/bus*`, `std/chip` | ten common mistakes with boards, found before flashing, next to ESPHome and Rust | L | 2A, 1C |
| 3B | Floats and vectors (18.1, 2.4, 2.1) | loops over floats and counts as fast as Rust's | `compiler/opt`, `compiler/x64`, `compiler/lower` | `docs/bench/loops.lych` and `floats.lych`; the fuzzers with and without the passes | L | 2A |
| 3C | `std/ui` (L6, 10.3) | interactive pages without JavaScript | `std/ui*`, `std/js`, `std/os_wasm*`, `examples/browser` | three apps against plain JavaScript in tokens; stop if it is not shorter | L | 2A |
| 3D | Servers under load (5.2, 3.2 first step) | a slow handler does not hold others back; leaks are seen | `std/http_serve`, `std/http_conn`, `std/prelude_threads` | the time of fast requests beside slow ones; the throughput of today is kept | L | 1B |
| 3E | `std/oauth` (L7, 7.4) | sign in with others, passkeys | `std/oauth*`, `std/web*`, `std/x509*` | a false provider that lies in each field; an authenticator in Chrome | M | 1B |

Measure again after 3B, alone, as above.

## Wave 4

| | Package | Files | Size | After |
|---|---|---|---|---|
| 4A | `std/serial`, `lychee flash` and `monitor` (L10, 10.2), then `std/ble` (20.4) | `std/serial*`, `std/ble*`, `std/os_chip*`, the commands | L | 1C, 3A; a radio board |
| 4B | `std/pdf` (L12) | `std/pdf*` | M | |
| 4C | C libraries on Linux (13.1) | `compiler/x64`, `compiler/lower`, `std/os_linux*` | L | 3B |
| 4D | TLS 1.2 client, revocation, IPv6 servers (4.4, 4.1) | `std/tls_linux`, `std/x509*`, `std/http*`, `std/os_*_net` | M | 3D |
| 4E | Larger programs and mixed random ones (12.1) | `examples/`, `tests/` | M | wave 2 |

## Not in a wave yet

macOS (10.4) comes next if there is a machine to test on. Cycles (3.2), the ARM64 speed work (10.1), nested tools for people (9.1, 9.2, 9.5) and everything marked P3 wait until something asks for them.

The token goal (1.1) is not a package, because every trial costs money. The time for it is after wave 2: then tasks exist where a library does the work.

## Where whole programs lose time (22 December 2026)

Measured on Linux on a machine that was not quiet; the shares are firmer than the times. "At most" is computed, not promised.

| | Share today | At most |
|---|---|---|
| Loading and checking the library in every build, run and test | 49 of 87 million instructions for hello | a third of a hello build |
| `csv_parse` holds the whole file | 1,256 MB for 100 MB, 1.7 times Go's time | rows one at a time: a few MB, up to 40% of the time |
| gzip packing: the search for copies | about 70% of the time, twice Go's instructions | half |
| `read_line` and `split` over a large log | 1.35 times Go's time | a quarter |
| Page data goes to a template as JSON text | 15% of the server's own processor time | 8% of a request |
| `==` and printing of structs look the type up by text | 19% of one large suite | most of it |
| Two `fstat` for each small file | 22% of the system calls | little |

Little is left in small HTTP answers (85% is the kernel's), many small files, the JSON service, worker pools and new HTTPS connections; the last four take less time than Go's.
