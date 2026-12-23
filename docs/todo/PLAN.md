# The plan of work

Written on 22 December 2026 and shortened on 23 December to what is left. A package is the work of one agent, and two that run at the same time never edit the same files. The numbers are items of [the list](../../TODO.md) and of [the libraries](../LIBRARIES.md) (`L6`).

Of the first plan these are done: the test tool, `std/net`, `std/bus`, `std/log`, `std/jobs`, the clearer messages, the measuring on a quiet machine, the compiler in packages, `std/postgres`, `std/mail`, `std/xlsx`, `std/ai`, `std/stats`, vectors in loops, servers beside slow requests and `std/oauth`. [done.md](done.md) says since when.

## Rules for every package

- A worktree and a branch of its own. The one who coordinates merges, pushes, and edits `CHANGELOG.md`, `TODO.md`, `docs/todo/` and `docs/FILES.md`; the agent puts the text for them into its report.
- Tests by name through [tools/check](../TESTING.md); complete sets run on GitHub.
- Finished means: tests against something written by others, the fuzzers and the checking mode where they apply, both systems, the page in `docs/modules/`, and one real program in `examples/` that CI runs.
- What the owner has to do or allow is at the top of [TODO.md](../../TODO.md). No package waits for it silently.

## What only a trial can tell

They need accounts, a domain name or money, so the owner starts them. Until then the pages say "never tried".

- `std/ai`, `std/mail` and `std/oauth` with a real provider each (14.3, 14.2, 7.4).
- `http_tls_auto` against Let's Encrypt (4.1).
- Whole sessions of models on tasks where a library does the work (1.1). The token goal is not met, and this is the only way left to find out whether it can be.

## Packages

| | Package | Goal | Files | Proof | Size | Needs |
|---|---|---|---|---|---|---|
| A | The compiler checks the hardware (20.2, 20.6, 19.8 first step) | report, board, lock, budget; the same for packages on servers | `compiler/load`, `compiler/riscv`, `compiler/xtensa`, the commands, `std/bus*`, `std/chip` | ten common mistakes with boards, found before flashing, next to ESPHome and Rust | L | |
| B | `std/ui` (L6, 10.3) | interactive pages without JavaScript | `std/ui*`, `std/js`, `std/os_wasm*`, `examples/browser` | three apps against plain JavaScript in tokens; stop if it is not shorter | L | |
| C | `std/serial`, `lychee flash` and `monitor` (L10, 10.2), then `std/ble` (20.4) | a board without other tools; Bluetooth | `std/serial*`, `std/ble*`, `std/os_chip*`, the commands | recorded traffic, a false controller, a phone | L | A; a radio board |
| D | `std/pdf` (L12) | invoices, tickets, reports | `std/pdf*` | text taken out again by another program | M | |
| E | C libraries on Linux (13.1) | what will never be written here | `compiler/x64`, `compiler/lower`, `std/os_linux*` | calls of `libc` and of one large library | L | |
| F | TLS 1.2 client, revocation, IPv6 servers (4.4, 4.1) | old servers, new networks | `std/tls_linux`, `std/x509*`, `std/http*`, `std/os_*_net` | `openssl s_server` with old settings | M | |
| G | Larger programs (12.1) | faults that small programs do not show | `examples/`, `tests/` | real applications in CI, with errors of the system injected | M | |
| H | Cycles (3.2) | servers that run for months | `std/prelude*`, `compiler/lower` | the pause, measured; no loss for programs without cycles | L | |

macOS (10.4) comes next if there is a machine to test on. What is left of ARM64 (10.1), tools for people (9.1, 9.5) and everything marked P3 wait until something asks for them.

## Where whole programs lose time (22 December 2026)

Measured on Linux on a machine that was not quiet, and before 0.21, 0.25 and 0.26 took work out of the first row; the shares are firmer than the times. "At most" is computed, not promised.

| | Share then | At most |
|---|---|---|
| Loading and checking the library in every build, run and test | 49 of 87 million instructions for hello | a third of a hello build |
| gzip packing | 1.6 to 2.2 times the cycles of Go's default, whose files are 2 to 13% larger; about level at equal sizes | little without larger files |
| Two `fstat` for each small file | 22% of the system calls | little |

Little is left in small HTTP answers (85% is the kernel's), many small files, the JSON service, worker pools and new HTTPS connections; the last four take less time than Go's.
