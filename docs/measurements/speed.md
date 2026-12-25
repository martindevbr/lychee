# Speed

## Speed, build time and size

This first part is the history, of versions 0.7 and 0.10 on a laptop; the numbers of today are under [Speed against more languages](#speed-against-more-languages).

Four programs, each also written in Rust and built with `rustc -C opt-level=3`. Times are the median of 15 runs with the process pinned to one core, taken with [docs/bench/measure.py](https://github.com/martindevbr/lychee-comparisons/blob/main/docs/bench/measure.py). Sources are in [docs/bench](../bench).

| Program | Lychee 0.10 | Lychee 0.7 | Rust | CPython 3.13 |
|---|---|---|---|---|
| `numbers`: recursive `fib(38)` plus 100 million list additions | 0.16 s | 0.28 s | 0.13 s | not measured |
| `trees`: build and walk 40 binary trees of depth 16 | 0.06 s | 0.08 s | 0.24 s | not measured |
| `words`: 300,000 lines of text split, counted in a map, upper-cased | 0.13 s | 0.19 s | 0.15 s | 0.23 s |
| `pipeline`: 2 million structs filtered, mapped, folded and sorted by key with function literals | 0.20 s | cannot compile it | 0.09 s | 2.1 s |

- **Calls and arithmetic** (`numbers`): Lychee takes 1.25 times the Rust time (0.16 s after loop alignment; it was 0.17 s). Version 0.8 replaced the code generator with one that has an intermediate form, register allocation by linear scan, inlining and a few cheap passes, which cut this test by 40%. The remaining distance was loop optimization and vectorization, which came after 0.17.
- **Allocation** (`trees`): Lychee is about 4 times faster than Rust with `Box`. Its allocator takes and returns fixed-size blocks from free lists, and an enum variant without values (the tree's leaf) is a shared constant that is never allocated. This is a favorable case and not evidence about programs in general.
- **Text and maps** (`words`): Lychee is slightly faster than Rust written in the plain way (`String`, `HashMap`, `format!`) and 1.8 times faster than Python.
- **Closures and generics** (`pipeline`): Lychee takes about 2.3 times the Rust time and is about 10 times faster than CPython. The literals are inlined into the instances of `filter`, `map` and `fold`; what remains is allocation (each order is a heap object, where Rust stores them inline in the vector), and `sort_by`, which takes about 90 ms of the 0.22 s. With a comparison function instead of a key, the sort alone takes about 0.27 s, because each comparison reads two structs from scattered memory. Times varied between 0.20 and 0.24 s across sessions on this machine. The three programs that do not use function values compile to the same bytes as before function literals were added.

| | Lychee | Rust |
|---|---|---|
| Build of a small program | about 0.05 to 0.2 s | about 0.4 s |
| Hello world executable, Windows | 1,024 bytes; 23,040 in 0.17 | 130 KB |
| Hello world executable, Linux | 342 bytes; 21,184 in 0.17 | 4.5 MB, 282 KB for size ([size.md](size.md)) |
| Guestbook web application of that time | 44 KB in 0.13 | not written |

What a hello world does not use is left out since 0.18; programs that can stop with an error keep the rest, about 18 KB. The executables grew after 0.10 (5.5 KB, 4.6 KB and 27 KB before) with the stack trace table, the code that prints traces, and the handlers for stack overflow and stop requests.

**Safety cost.** Integer overflow stops the program (after 0.10). The same compiler built each program with the checks and without them (`LYCHEE_OVF=0`), and both were timed interleaved, pinned to one core, 31 runs each:

| Program | Without checks | With checks | Cost |
|---|---|---|---|
| `numbers` | 172 ms | 179 ms | +3 to +4% |
| `trees` | 80 ms | 83 ms | 0 to +2% |
| `words` | 131 ms | 130 ms | none visible |
| `pipeline` | 195 ms | 197 ms | +1% |
| `crypto` (std/crypto, mostly unchecked internals) | 278 ms | 279 ms | +0.5% |

Medians in wall time; the counts of processor cycles gave the same picture (+3.1%, 0, -1.3%, +0.8%, +0.7%). The range pass removes most checks: loop counters, indexes below a length, bytes, masks. What is left in `numbers` is `fib(n - 1) + fib(n - 2)`, an addition of two call results that nothing can bound, one `jo` per call, and `total += x` in the summing loop. Against the compiler before this work, which also lacked the stack traces, the five programs moved by -0.5% to +3.7%, and the HTTP server benchmark measured 211k to 214k requests/s against 213k to 222k, within its noise.

These are three small programs on one laptop. They show where the compiler stands, not how every program will behave.

## Speed against more languages

The four programs above, the primes of [CPU-parallel work](http-server.md) and a hello world were also written in C, Go, Java, JavaScript and Python, next to the Rust versions, all in [docs/bench](../bench): the same algorithm in each, in the usual style of the language, with its standard library only. The results are in the [Scoreboard](../MEASUREMENTS.md#scoreboard) and the [charts](../MEASUREMENTS.md#charts), and the raw medians with the versions of every tool are in [docs/bench/results](../bench/results).

To run them again, from the repository root, on Windows or Linux:

```
lychee run tools/build.lych
python docs/bench/compare.py            all programs, 15 runs each; --runs 21 was used
```

The script finds the compilers on `PATH` (or in the variables `LYCHEE`, `RUSTC`, `GO`, `GCC`, `CLANG`, `JAVA`, `JAVAC`, `NODE`, `PYTHON`), builds each program, checks that every language prints the same output as Lychee, and writes `docs/bench/results/windows.json` or `linux.json`. Then `python docs/charts/make_charts.py` redraws the charts.

How the numbers were taken, on 22 December 2026:

- One desktop, AMD Ryzen 5 5600GT (6 cores, 12 threads), Windows 11 for one set and WSL 2 with Parrot 7.4 (kernel 6.18) for the other, one after the other. Nothing else was running.
- Each run is the whole process from start to exit, so it includes the start-up of the JVM, Node and the Python interpreter, and the JIT warm-up of Java and JavaScript. The `hello` row shows that cost alone. No run is discarded as warm-up.
- Each process is confined to one logical processor before it starts (on Windows it is created suspended, given its affinity and high priority, then resumed; on Linux the affinity is set before `exec`), so the runtimes see one core. The languages take turns run by run, so that a change in clock speed hits all of them alike. Figures are medians of 21 runs; the primes are medians of 5 runs with 1 to 12 threads.
- Compilers and flags: Lychee 0.20.0; Rust 1.99 on Windows and 1.100 on Linux, with `-C opt-level=3`; Go 1.27.5 (default flags), on Windows only; gcc 14.2 and clang 19.1 with `-O2`, on Linux only; OpenJDK 21 on Windows and 25 on Linux; Node 24.22 and 20.19; CPython 3.12 and 3.13.
- Where a language lacks something, the version says so in a comment: C has no map, so `words.c` carries a small hash table, and its `qsort` is not stable, so `pipeline.c` breaks ties by id; JavaScript cannot hold the 64-bit seed product of `pipeline` in a double and computes it modulo 2^32 with `Math.imul`, which gives the same numbers; Python runs the primes in processes, as its threads share one lock. In `trees` the leaf is a shared value or a null pointer in every language except Rust, which boxes each leaf as before.

The sets taken with version 0.10 on a laptop are in `windows-laptop-0.10.json` and `linux-laptop-0.10.json`. Against Rust on Windows, `pipeline` went from 2.2 times its time to 1.04, and `numbers` from 1.23 to 0.75. What made the difference is in [BACKEND.md](../BACKEND.md#measurements).

Float arithmetic has its own program, [floats.lych](../bench/floats.lych) and [floats.rs](https://github.com/martindevbr/lychee-comparisons/blob/main/docs/bench/floats.rs): five bodies under gravity, the Mandelbrot set and a matrix product, with the same printed results. On the same desktop with 0.13, medians of 21 runs on one core: 177 ms in Lychee and 134 ms in Rust, 1.3 times. Before floats had registers of their own it took 511 ms. It is written in these two languages only, so it is not in the chart.

Read differences under about 10% as ties.
