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

1,024 bytes on Windows is the floor of the format in its normal form: 512 bytes of headers and one block of 512. Smaller files exist that lay the headers over each other or give a smaller alignment; nothing here does that.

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

From starting the process to its end, output to nothing, 400 runs in turns on Linux and 150 on Windows; the machine was busy with tests (load 14), so only differences of a half mean something.

| | Least | Median |
|---|---|---|
| Linux: Lychee 0.17 | 166 us | 519 us |
| Linux: Lychee now | 141 us | 433 us |
| Linux: C without libc, position independent | 144 us | 468 us |
| Linux: C, libc inside | 362 us | 783 us |
| Linux: C with the libc of the system | 473 us | 970 us |
| Linux: Rust for size | 693 us | 1,290 us |
| Windows: Lychee 0.17 | 6.65 ms | 8.37 ms |
| Windows: Lychee now | 6.53 ms | 8.56 ms |
| Windows: Rust for size | 8.68 ms | 10.59 ms |
