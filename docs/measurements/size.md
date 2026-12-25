# Size of small programs

22 December 2026, Windows 11 and Debian in WSL, `println("Hello, world!")` in each language. gcc 14.2, clang 19.1.7, rustc 1.100.1 on Linux and 1.99.0 on Windows, go 1.27.5 (on Windows, for both systems).

| Linux x86-64 | Bytes | Built with |
|---|---|---|
| Lychee | 342 | `lychee build` |
| C, no libc, fixed address | 616 | `gcc` or `clang -Os -s -nostdlib -static -fno-pie -no-pie -fno-asynchronous-unwind-tables -fcf-protection=none -Wl,--build-id=none -Wl,-z,noseparate-code` |
| Rust, `no_std`, no `main`, position independent | 1,856 | `rustc -C opt-level=z -C panic=abort -C strip=symbols` with `-nostartfiles -nostdlib -static-pie --build-id=none -z noseparate-code` for the linker |
| C, no libc, position independent | 4,848 (clang 4,856) | as above with `-static-pie -fPIE` |
| C, no libc, without those options | 8,800 (clang 8,904) | `gcc -Os -s -nostdlib -static` |
| C with the libc of the system | 14,472 (clang 14,504) | `gcc -Os -s`; needs the libc and its loader at run time |
| Rust, for size | 281,936 | `rustc -C opt-level=z -C lto -C panic=abort -C codegen-units=1 -C strip=symbols` |
| C, libc inside | 676,288 (clang 684,592) | `gcc -Os -s -static` |
| Go, without the tables for debuggers | 1,507,488 | `fmt.Println`, `CGO_ENABLED=0 go build -trimpath -ldflags "-s -w"`; 1,306,784 with `os.Stdout.WriteString` in its place |
| Go | 2,342,217 | `CGO_ENABLED=0 go build` |
| Rust | 4,492,320 | `rustc -O` |

The programs without a library write with a system call of their own in assembler, once, and look at no error; that of Lychee repeats a write that was interrupted or took a part of the bytes. A linker script or an assembler can make files as small as this one or smaller: the text and one call without that loop fit in about 230 bytes with the same headers.

| Windows x86-64 | Bytes | Built with |
|---|---|---|
| Lychee | 1,024 | `lychee build` |
| Rust, for size | 108,544 | as above |
| Rust | 130,560 | `rustc -O` |
| Go, without the tables for debuggers | 1,652,224 | as above; 1,480,192 with `os.Stdout.WriteString` |
| Go | 2,494,464 | `go build` |

1,024 bytes on Windows is the floor of the format in its normal form: 512 bytes of headers and one block of 512.

## Below 1,024 bytes on Windows

Two unusual forms were tried on one Windows 11 (10.0.26300) with [windows_forms.py](https://github.com/martindevbr/lychee-comparisons/blob/main/docs/bench/windows_forms.py). Neither is in the compiler.

| Form | Bytes | Pages of the running process | Random address | Signing |
|---|---|---|---|---|
| normal | 1,024 | headers read; code read, run; globals read, write | yes | yes |
| last block not filled up to 512 | 988 | the same | yes | yes |
| sections and file aligned to 16 bytes | 864 (856 with 4) | **one page for all: read, write, run** | yes | yes |

- **Low alignment costs a protection.** Permissions exist for whole pages. With less than a page between the parts, Windows maps the file as one piece, and code, constants and headers can all be written and run, whatever the section asks for. So it is not used.
- **The unfilled block costs no protection there, and is not used either.** The documentation of the format asks that the size of a section in the file is a multiple of the alignment of the file. Windows accepted another size here, but nothing says that every version does, or that other tools do. 36 bytes are not worth that.
- Defender found nothing in any of these forms. Signed with a certificate made for the trial, the forms verified up to the unknown issuer, a changed byte was noticed and the signed files ran; a signed file has more than 2,000 bytes in any form. A file that ends early while its header still says 512 runs, but cannot be signed.

| Other targets | Now | 0.17 |
|---|---|---|
| WebAssembly (the loader in JavaScript, the same for every program, is a file of its own) | 357 | 2,257 |
| ESP32-C3 | 672 | 10,876 |
| ESP32-S3 | 2,080 | 10,272 |

## Programs that do more

Bytes, 0.17 and now:

| Program | Linux, 0.17 | now | Windows, 0.17 | now |
|---|---|---|---|---|
| `examples/hello.lych` | 23,136 | 18,454 | 25,088 | 19,968 |
| `examples/primes.lych` | 22,832 | 18,192 | 24,576 | 19,968 |
| `examples/shapes.lych` | 37,976 | 30,861 | 41,472 | 33,280 |
| `examples/site.lych` | 64,968 | 52,241 | 70,144 | 55,808 |
| `examples/api.lych` | 101,080 | 77,112 | 107,520 | 81,920 |
| `examples/notes.lych` | 248,376 | 163,656 | 251,392 | 165,376 |
| `examples/server.lych` | 241,024 | 124,007 | 193,536 | 125,952 |
| `examples/board` | 696,328 | 497,636 | 674,816 | 494,080 |

Where it went, in `notes`: the table for stack traces has a fifth of its former size (46 KB less), a check no longer carries its place as a text (18 KB), and the description of types has only those that are printed or compared (4 KB). Then 16 KB of joins, groups and other options that no query here names. A server without https also loses 22 KB of encryption, to which only a clean-up for connections of the client led, now that the compiler sees that there never is one. The jump from 342 bytes to 17 KB is what a program needs that can stop with an error: the heap, the texts and the trace.

What `examples/server.lych` carries now, of 87 KB of functions, roughly: 26 KB are HTTP itself, 16 KB packing answers with gzip, 7 KB reading uploads, 10 KB the heap and the traces, 6 KB threads and channels, 4 KB sockets, the rest texts, maps and the program. gzip and uploads are there because the client decides about them: a request can ask for the one and bring the other, and the server has to answer as it does. That is where leaving out ends.

A command that counts lines in the files of its arguments takes 21 KB for Linux.

## Time to start

Linux, `docs/bench/hello.lych`: from before the start of the process to after its end, output to nothing, one core of a Ryzen 5 5600GT in WSL 2, 3,000 runs in turns, two rounds. No test ran, but other work used 37 to 94% of the machine; the least of the runs is the steadier number, and the medians are those of the two rounds. Microseconds.

| Program | Started by `fork`: least | median | By `vfork`: least | median |
|---|---|---|---|---|
| none: the child ends without `exec` | 119 | 131, 168 | 26 | 32, 44 |
| one that only ends | 165 | 179, 226 | 75 | 92, 124 |
| **Lychee** | **163** | **176, 222** | **71** | **88, 120** |
| Lychee 0.17 | 180 | 195, 245 | 88 | 110, 148 |
| C without libc, position independent | 167 | 180, 226 | 75 | 93, 126 |
| C, libc inside | 295 | 322, 441 | 206 | 261, 356 |
| C with the system's libc, gcc | 422 | 462, 632 | 323 | 418, 563 |
| C with the system's libc, clang | 417 | 454, 581 | 324 | 404, 542 |

Of the 163, some 120 are the copy of the starter by `fork` and the end of the child, and some 45 `exec`, loading and taking down a new program. What the program itself does cannot be told from nothing: it is as fast as one that only ends. 0.17 took about 17 more, for its heap, its buffer and the handler for faults.

**What [compare.py](https://github.com/martindevbr/lychee-comparisons/blob/main/docs/bench/compare.py) shows is mostly Python.** It starts programs with `subprocess.Popen` and a function that runs in the child, and that alone takes about a millisecond:

| Program, started as `compare.py` does | Least | Median of two rounds |
|---|---|---|
| one that only ends | 908 | 1,297, 1,102 |
| **Lychee** | 932 | 1,297, 1,105 |
| Lychee 0.17 | 946 | 1,310, 1,114 |
| C with the system's libc, gcc | 1,226 | 1,670, 1,475 |

So its published 1.3 ms for `hello` cannot go below 0.5 ms with any program: the one that does nothing takes as long. Measured with a starter in C ([start_time.c](https://github.com/martindevbr/lychee-comparisons/blob/main/docs/bench/start_time.c)), Lychee starts and ends in 0.16 to 0.22 ms. The script itself said 1.9 and 1.4 ms in these rounds, against 2.5 and 1.8 for gcc.

Windows, 150 runs in turns started from Python, on a machine busy with tests; before the faster texts of 0.19:

| Program | Least | Median |
|---|---|---|
| Lychee 0.17 | 6.65 ms | 8.37 ms |
| Lychee | 6.53 ms | 8.56 ms |
| Rust for size | 8.68 ms | 10.59 ms |
