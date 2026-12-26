# Threads and the HTTP server

**HTTP throughput.** The same small server (`/` answers `hello`) in Lychee ([server.lych](../bench/http/server.lych), `http_serve`), Rust with the standard library only ([server.rs](https://github.com/martindevbr/lychee-comparisons/blob/main/docs/bench/http/server.rs), a pool of 128 threads accepting on one socket, built with `rustc -C opt-level=3`) and Python ([server.py](https://github.com/martindevbr/lychee-comparisons/blob/main/docs/bench/http/server.py), `ThreadingHTTPServer`). The load generator is written in Rust with the standard library ([load.rs](https://github.com/martindevbr/lychee-comparisons/blob/main/docs/bench/http/load.rs)): 64 keep-alive connections, one request in flight on each, 10 seconds after one second of warm-up. Server pinned to logical processors 0 to 3 (two performance cores with hyper-threading), load generator to 4 to 11, with [run.py](https://github.com/martindevbr/lychee-comparisons/blob/main/docs/bench/http/run.py) on Windows and [run_linux.sh](https://github.com/martindevbr/lychee-comparisons/blob/main/docs/bench/http/run_linux.sh) under WSL 2. Go, Java and Node were not measured with this load generator.

With 0.35.0 on 24 December 2026, on the Ryzen desktop of most other pages with nothing else running, server on logical processors 0 to 3 and load on 4 to 11, medians of five runs of 10 seconds in turns (Python: three):

| Server | Windows 11 | Linux (WSL 2) |
|---|---|---|
| Lychee | 86,800 requests/s, p50 latency 76 us | 157,200 requests/s, 405 us |
| Rust (std threads) | 87,000, 76 us | 135,900, 469 us |
| Python | 10,400, 4.4 ms | 1,400, 44 ms |

On Windows both are at the ceiling of the loopback connection (below). In one run of each, connections broke and the figure fell to 11,600 and 7,000; Windows on this machine does that to plain Python servers too. Python on Linux waits 40 ms for a delayed acknowledgement, since its server sends head and body apart.

After 0.44, on 25 December 2026, beside a server in C that does nothing but one `recv` and one `send` for each request (an epoll loop in each of four threads, the answer ready): Linux, medians of two to three runs of three seconds in turns, on a machine in use by others. The time of the processor counts all four threads of the server.

| | 64 connections | processor per request, program and kernel | 1 connection |
|---|---|---|---|
| Lychee, `http_serve` | 162,600 requests/s | 2.5 + 22.0 us | 18,350 requests/s |
| Bare server in C | 186,400 | 0.3 + 19.1 us | 19,400 |

So `http_serve` reaches 87 to 95% of what the kernel lets through, and what is left to win is at most 2 us of 24. Counted for one request with 64 connections (26 December 2026): one `recv`, one `send` and 0.07 `epoll_wait`, 8,800 instructions in the program, 16 objects, and a thread that sleeps 0.14 times; the Rust server takes 11,400 instructions and sleeps 1.02 times.

The older figures of this table come from the laptop with an i5-12450HX that the project was measured on at first, not from the Ryzen desktop of most other pages.

| Server | Windows 11 | Linux (WSL 2) |
|---|---|---|
| Lychee | 176,000 to 244,000 requests/s, p50 latency 32 to 46 us | 81,000 to 92,000 requests/s |
| Rust (std threads) | 134,000 to 213,000, p50 39 to 44 us | 75,000 to 81,000 |
| Python 3.13 | 16,000, p50 2.5 ms | 1,400 |

Each figure is the range of two to four runs of 10 seconds; in every pair of runs taken one after the other, Lychee was ahead of Rust, by 5 to 30%. The machine is a laptop whose speed varies with temperature, so the ranges are wide. Both servers are limited by the system calls of the loopback connection more than by their own code: with the server on two processors instead of four, both fall by half. Under WSL 2 the load generator is the limit (the server used 2.5 of its 4 processors), so the Linux figures understate both servers. Lychee answers with one `send` per response and parses the request in place; the Rust server reads lines through a `BufReader`, which is the plain way to write it, not the fastest possible.

**The ceiling on Windows.** Could a server answer 500,000 requests/s in this test? [ceiling.py](https://github.com/martindevbr/lychee-comparisons/blob/main/docs/bench/http/ceiling.py) asks the same load program to measure servers that do nothing but receive and send an answer that is ready ([bare.rs](https://github.com/martindevbr/lychee-comparisons/blob/main/docs/bench/http/bare.rs)). Ryzen 5 5600GT (6 cores, 12 threads), 22 December 2026, while other programs kept much of the machine busy; medians of three rounds:

| Requests/s | Server on processors 0 to 3, load on 4 to 11 | Both on all 12 |
|---|---|---|
| Lychee, `http_serve` | 79,000 | 106,000 |
| Bare, a blocking thread for each connection | 83,000 | 116,000 |
| Bare, an I/O completion port with 4 threads | 84,000 | 68,000 |
| Bare, registered I/O (RIO), 4 threads that never sleep | 84,000 | 69,000 |

On this machine no: Lychee is at 92 to 95% of the best server that does nothing, and neither completion ports nor registered I/O move the limit. About nine tenths of the processor time on both sides is spent in Windows, on the loopback connection. The load program alone takes some 45 us of a processor for each request, so 500,000 of them would need 22 processors for the load before any server had answered. With less beside it the same machine gave 110,000 to 130,000 for Lychee and for Rust. Only another method would give more: several requests at once on each connection, or a load from other machines.

**Fast requests beside slow ones.** [slow.py](https://github.com/martindevbr/lychee-comparisons/blob/main/docs/bench/http/slow.py) keeps 32 connections open that ask for `/` every few milliseconds, and others that ask for a path whose handler takes long, without a pause, for 4 seconds. Linux (WSL 2) on the Ryzen 5 5600GT, 23 December 2026, on a busy machine; before and after threads took over the loops of slow handlers:

| Slow connections | Worst fast answer | Fast answers | Slow answers |
|---|---|---|---|
| none | 0.6 ms, now 0.8 | 24,770, now 24,808 | |
| 8, the handler waits 200 ms | 599 ms, now 39 | 8,184, now 24,646 | 141, now 160 |
| 32, the handler waits 200 ms | 1,798 ms, now 66 | 2,602, now 24,555 | 241, now 640 |
| 8, the handler computes for 50 ms | 248 ms, now 32 | 14,923, now 24,683 | 403, now 640 |

What is left of the worst times comes from the first moments: once a connection has sent a slow request it keeps its thread while it goes on. Without slow handlers the throughput is the same, 181,000 against 182,000 requests/s (medians of 10 rounds in turns), and so is the processor time of an idle server. Windows, where each connection has a thread, answered all fast requests within 0.4 ms beside 8 slow ones, before and after. `tests/tools/http_slow.py` checks that nothing is lost or mixed up on the way.

**CPU-parallel work.** Counting the primes below 10 million by trial division, split over threads ([parallel.lych](../bench/parallel.lych), [parallel.rs](https://github.com/martindevbr/lychee-comparisons/blob/main/docs/bench/parallel.rs), timed by [par_time.py](https://github.com/martindevbr/lychee-comparisons/blob/main/docs/bench/par_time.py), high priority, up to 8 threads on the performance cores, median of 5 runs):

| Threads | 1 | 2 | 4 | 8 | 12 |
|---|---|---|---|---|---|
| Lychee, Windows | 1.28 s | 0.66 s | 0.34 s | 0.34 s | 0.24 s |
| Rust, Windows | 1.29 s | 0.66 s | 0.34 s | 0.34 s | 0.25 s |
| Lychee, Linux | 1.29 s | | 0.46 s | | 0.25 s |
| Rust, Linux | 1.28 s | | 0.41 s | | 0.24 s |

The work scales with the number of cores; hyper-threading adds nothing to a loop of divisions, and the four efficiency cores add a little. Before this version Lychee took 2.13 s on one thread: a division by a variable now uses the 32-bit divide when both operands fit, as LLVM does.

**Single-threaded code** did not get slower. Each thread having its own globals, reached through the thread's TLS, was measured against the previous version on the three benchmarks above (medians of 41 pinned runs): `numbers` 177 ms before, 163 ms after; `trees` 60 and 59 ms; `words` 127 and 126 ms. The gain on `numbers` comes from aligning loops, added while measuring. Details in [docs/BACKEND.md](../BACKEND.md).

**After threads and function literals were combined** in 0.10, everything was measured again in one session, against the compilers of each feature alone: `numbers` 160 ms (162 with threads alone, 173 with function literals alone), `trees` 56 ms (59, 59), `words` 126 ms (124, 123), `pipeline` 195 ms (204 with function literals alone), the HTTP server 212,000 to 223,000 requests/s (214,000 to 220,000 with threads alone; Rust 196,000 to 203,000 in the same runs), and the primes on 12 threads 0.24 s (0.26 with threads alone, Rust 0.26). The executables grew with the threads support (16-byte alignment of functions and loop heads, globals reached through the thread): the guestbook from 25 to 27 KB, hello world from 5.0 to 5.5 KB.

## A site of std/web on many threads

23 December 2026, Ryzen 5 5600GT (6 cores, 12 threads), 32 connections on the same machine, [sites.py](https://github.com/martindevbr/lychee-comparisons/blob/main/docs/bench/http/sites.py): requests per second, and in brackets where the slowest 1% begins. One database of 10,000 rows. *read* is a page with 20 rows of an indexed table, *write* changes one row, *mix* has nine pages to one write, *think* waits 5 ms before it reads, as for something outside. On one thread the same site also counts its requests in its state; 0.29.2 gives the same numbers as that within 5%, except for writes on Windows (390 and 367, which the disk sets).

| | Linux (WSL 2), one thread | Linux, many | Windows, one thread | Windows, many |
|---|---|---|---|---|
| read | 28,641 (3 ms) | 119,195 (1 ms) | 34,995 (2 ms) | 67,477 (4 ms) |
| write | 1,911 (46 ms) | 11,939 (9 ms) | 390 (99 ms) | 5,674 (20 ms) |
| mix | 11,541 (9 ms) | 53,569 (4 ms) | 3,414 (27 ms) | 27,233 (9 ms) |
| think | 204 (496 ms) | 5,500 (21 ms) | 84 (477 ms) | 2,006 (31 ms) |

What it costs: with the server on one processor and the files in memory, writing is 5% slower (14,108 and 14,797 with 0.29.2), and reading 25% faster. On Windows with 400 connections, reading goes from 32,670 to 68,020 per second, but the slowest 1% from 16 to 61 ms; the site then takes about 125 MB for its caches where it took 52.
