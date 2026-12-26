# Lychee on ARM64

`lychee build --target linux-arm64 prog.lych` writes a static program for Linux on 64-bit ARM: servers such as AWS Graviton and Ampere, and the Raspberry Pi with a 64-bit system. Any computer that runs `lychee` can make one.

**It is new.** It was written and tested in a simulator that is part of this repository, on x86-64, and first ran on a real processor on 22 December 2026: the test suites passed on a server of GitHub (`ubuntu-24.04-arm`), where the CI job `arm64` now repeats them. It has not been tried on a Raspberry Pi, on kernels with pages of 16 or 64 KB, or under load for long.

## What works

The whole language and library: threads and channels, files, `std/db`, `http_serve` and https, WebSockets, running other programs, traps with their traces, the stop signals. A program gives the same output and the same exit codes as on x86-64, bit for bit in floats too, with two exceptions: the sign bit of a NaN that an operation made, which only `float_bits` shows, and the last digits of results of std/linalg, whose loops use the fused multiply-add (FMA) of x86-64 processors and not that of ARM64 ([why](modules/linalg.md)).

`lychee` itself runs there and then builds for ARM64 without `--target`: the compiler knows from the system layer it was built with. `--target linux` always means x86-64. On another processor `lychee run --target linux-arm64` says that the program cannot run; copy the file, or use the simulator (`tests/tools/arm.py`).

It needs nothing beyond ARMv8.0, the first version. Where the kernel says that the processor has the instructions for AES, for products of polynomials and for SHA-256 (all of Graviton and Ampere, and the Raspberry Pi 5), AES-GCM and SHA-256 use them; elsewhere, as on the Raspberry Pi 4, the code in Lychee does the same work. The long numbers of the key exchange and of signatures (X25519, P-256, P-384, RSA) have machine code that every processor can run. ChaCha20 has it too, with vectors, which every ARM64 processor has, and Poly1305. SHA-384 and SHA-512 and the kernels of `std/linalg` and `std/fourier` run the versions written in Lychee everywhere, several times slower than the machine code that x86-64 has for them. The atomic instructions of version 8.1 are not used.

## Size and speed

Bytes of the program, and instructions for the pieces of work in `tests/tools/chip_bench.lych`, counted one at a time on both sides:

| | ARM64 | x86-64 | |
|---|---|---|---|
| `lychee` itself, bytes | 4,403,431 | 4,271,634 | 1.03 |
| `hello`, bytes | 390 | 334 | 1.17 |
| `chip_bench`, bytes | 41,911 | 40,767 | 1.03 |
| `crc` | 337,783 | 416,821 | 0.81 |
| `words`, updates of a map | 538,064 | 618,317 | 0.87 |
| `trees`, objects | 667,946 | 756,703 | 0.88 |
| `texts` | 616,898 | 640,302 | 0.96 |
| `floats` | 41,776 | 41,975 | 1.00 |
| `sort` | 560,966 | 521,753 | 1.08 |
| `sieve` | 380,896 | 363,312 | 1.05 |
| `fib(18)` | 88,199 | 77,750 | 1.13 |

Instructions are not time. How fast programs are on a real processor is not known yet.

## How it is made

The loader, the checker, the lowering and all the passes are the ones of the other targets, and so are the register allocator, the static data, the type table and the trace table. New are:

| File | Contents |
|---|---|
| `compiler/arm64/arm64.lych` | the program as a whole, the start of the process, the ELF file |
| `compiler/arm64/func.lych`, `arm64/inst.lych`, `arm64/emit.lych` | functions, instructions, operands |
| `compiler/arm64/asm.lych` | encoding, constants, jumps, and the registers for the allocator |
| `compiler/arm64/stubs.lych` | the primitives: atomic operations, recover points, thread start, copy and fill |
| `compiler/arm64/crypto.lych` | AES-GCM and SHA-256 with the instructions of the processor |
| `compiler/arm64/numbers.lych`, `arm64/x25519.lych` | products and sums modulo a prime or an RSA modulus; X25519 |
| `compiler/arm64/chacha.lych` | ChaCha20 and Poly1305 |
| `compiler/arm64/vec.lych`, `arm64/vec_bytes.lych` | loops over lists with vectors: words, and bytes |
| `compiler/arm64/sums.lych` | the sum of a list of ints |
| `compiler/arm64/sys.lych` | the numbers of the system calls |
| `compiler/arm64/clib.lych` | calls of C libraries, and what they call back ([BACKEND.md](BACKEND.md#c-libraries-on-linux)) |
| `std/os_linux_arm64.lych` | the few functions of the system layer that differ |

**Registers.** `x0` to `x7` carry arguments and `x0` and `x1` the result and the error; the ninth argument and the ones after it are on the stack. `x0` to `x15` hold values between calls, `x19` to `x27` and `x29` across them, `d8` to `d15` floats across calls. `x16`, `x17`, `d30` and `d31` are scratch. `x18` is left alone, since some systems use it. `x28` is the address of the globals of the running thread for all its life; the kernel keeps it in signal handlers and in the child of `clone`. A system call for the thread pointer is not needed.

**Frames.** A call leaves the return address in `x30`. A function that calls something stores it in the highest word of its frame, where a trace finds it as on x86-64; one that does not and needs no other register has no frame. Every frame of 4 KB or more touches each page, so that the page below a stack catches an overflow. A fault may come before `x30` is stored, which is just what a stack overflow does: the table marks that part of a function, and the report then goes on from the `x30` of the signal context.

**Alignment.** Loads and stores of ordinary memory may be at any address, as on x86-64, and the library uses that for text. The atomic operations need a multiple of 8, and every word they are used on is one. The stack pointer is a multiple of 16 at every moment, not only at calls.

**Pages** have 4, 16 or 64 KB, as the kernel was built (16 KB on a Raspberry Pi 5, 64 KB on some servers). The segments of the file are 64 KB apart, and the library gives the system only addresses that it got from it, or that are multiples of 2 MB.

**System calls.** The number goes into `x8`, the arguments into `x0` to `x5`. Linux gave newer processors a shorter list of calls: there is no `open`, `mkdir`, `fork`, `poll` or `epoll_wait`. The library names calls by their numbers on x86-64, and `arm64/sys.lych` turns each into the general one that exists (`openat`, `mkdirat`, `clone`), with the arguments that this one wants, at compile time. Where a structure in memory differs (`stat`, `epoll_event`, the context of a signal, the time of `ppoll`), `std/os_linux_arm64.lych` has another function. All numbers were compared with the headers of the kernel.

**Floats to ints.** ARM64 gives the nearest int for a float that does not fit, and 0 for NaN; the generated code turns both into what x86-64 gives, because the library decides by that value.

**Ciphers.** The routines have the names and arguments of those for x86-64. AES runs on eight blocks at a time; the round keys are made with the instruction for the S-box, so no table is read. For GHASH the bits of each byte are turned around, which makes a block a plain polynomial, and four products share one reduction. `compiler/arm_crypto_tests.lych` runs them in the simulator with different keys and data and compares every address that is run or touched: they must be the same. It also gives each buffer a page of its own, with nothing around it.

**Long numbers.** A product changes no flags on this processor, so the products of a row stand between the additions of one chain of carries. Modulo the prime of P-256 the reduction is shifts and additions; for other moduli it is a second row. No branch depends on a number, not even the last subtraction of an RSA product. X25519 keeps numbers in four words below 2^256, not always in their smallest form. Counted in the simulator, a key exchange takes 276,000 instructions with X25519 and 1.26 million with P-256, a P-256 signature 438,000 and its check 776,000: between 12 and 37 times fewer than the code in Lychee.

**Sums.** The sum of a list of ints (`opt/sums.lych`) runs 32 numbers in a turn (`compiler/arm64/sums.lych`) as long as each is below 2^47 in size and the sum below 2^62, so that no overflow can be missed; what is left goes to the loop that traps.

**Constants** that take two instructions or more stay in a register over a loop, if one is free there.

**Vectors.** Loops that the pass `opt/vec.lych` finds run eight elements in a turn, in four registers, for as long as there are so many, and then two. Longer programs, and those that need more registers, take four, and the longest ones two. The pass promises only that lists are 32 bytes apart or the same; what eight elements need, 64, is asked before the loop. Whether a sum or a difference overflows is `sqadd` or `sqsub` compared with it, where only a check asks.

**Small loops** without another one inside begin at a multiple of 64 bytes of the program (`am_loop`), for which its code does so too: one that crossed such a line took a quarter longer on a Neoverse N2.

**Neighbors in a list**, `a[i + 1]` and `a[i + 2]`, share the instruction that adds list and index: `_still` in `emit.lych` looks whether anything has written the registers since. x86-64 asks before each such loop what the processor has; here all of it is always there, comparisons, the smaller and the larger of two and `fma` included, so there is one form and no question. `fma(a, b, c)` is one instruction. `compiler/arm_vec_tests.lych` runs random programs with every operation and compares each element with a plain reading of what the operations mean.

Loops over bytes, texts and flags (`opt/bytes.lych`) run 32 elements in a turn, in two registers, for as long as there are so many, and then 16. Every value of the second half has a register of its own, 24 to 31 and those that the first half leaves free, so both halves are one group as with AVX2: all loads before all stores. A program with more than 16 operations in a turn, or without enough registers, takes 16 at a time.

- **The end of a loop.** x86-64 collects the highest bit of each lane in a word; NEON has no such instruction. `shrn` by 4 leaves 4 bits of each lane in 64, which go to a general register; `rbit`, `clz` and a shift by 2 give the lane. For 32 lanes only the question is asked first (`orr`, `umaxp`, `fmov`, `cbnz`), and the loop with 16 finds the place. By LLVM's tables `shrn` and `umaxp` take 2 to 3 cycles from Cortex-A57 to Neoverse V2, and `umaxv` over 16 lanes 4 to 8.
- **Fewer instructions than the program has.** `better` writes three things in the way of this processor: `min(x, c) == x` is `cmhs`; a choice by a mask is `bsl`, `bit` or `bif`; and a sum of ones where a mask holds adds the mask itself, whose lanes are -1, with `saddlp` and `sadalp`, and is subtracted at the end.

Speed was not measured here, for there is no such processor: `.github/workflows/arm-speed.yml` prints the table, before and after and next to gcc.

## Order of memory

Threads of Lychee share nothing, so a program has no races of its own. The library under them does share memory: locks, channels, the state of a server. There x86-64 forgives what ARM64 does not.

What x86-64 promises for plain loads and stores: other threads see the stores of a thread in the order in which it made them, and a thread's loads happen in the order in which they are written. ARM64 promises neither. A thread may see a flag set and still read the old value of what the flag speaks of. What ARM64 does promise: a value read *through* an address is not older than the address, if the thread that published the address gave it order.

The rules of the library, and why they are enough:

1. **Atomic operations are complete barriers**, as the `lock` instructions of x86-64 are: `__xchg`, `__cas` and `__xadd` are a loop of `ldaxr` and `stlxr` with `dmb ish` behind it. So every place that was right on x86-64 because of an atomic operation stays right.
2. **What a lock protects** is reached only between `__os_lock` and `__os_unlock`, which are atomic operations: whoever takes the lock sees all that was written before it was given back. Channels, the shared heap, rooms and queues of WebSockets are of this kind.
3. **An address published with `__cas`** and read with a plain load needs nothing more on the reading side: the certificates and tickets of https, tables of curves, the list of upload limits.
4. **A word read or written outside of a lock that speaks of other words** goes through `__get_shared` and `__set_shared` (`std/prelude_threads.lych`): plain accesses on x86-64, `ldar` and `stlr` here. An audit of `std/` found these places: the end of a thread in `wait`, the slot with which the end of a server closes a waiting connection, the count of running workers, and the state of a WebSocket.
5. **Words that speak of nothing else** stay plain: the word of `stopping()`, times of last activity, a port number.
6. **The kernel** orders the rest: what a thread wrote before `clone` is there for the new one, and a wake of a futex is a barrier for both sides.

The simulator can make memory as unordered as the rules allow, and then the tests still have to pass (below). It proves nothing: a real processor and `40 times in a row` in CI are the next evidence.

## How it is tested

`compiler/arm_run.lych` runs a program for ARM64 on x86-64 Linux. It interprets the instructions, about 70 million a second, and passes the system calls on, with numbers and structures translated: files, sockets, signals, other programs. Threads take turns of random length. Every access is checked against the pages of the program. A program for ARM64 that starts itself gets the simulator again.

```
python3 tests/tools/arm.py                  suites and examples against the native ones
python3 tests/tools/arm.py --weak           the same with memory out of order
python3 tests/tools/arm.py --llvm           the code of `lychee` and another program, read by the simulator and
                                            by llvm-objdump
python3 tests/tools/arm.py --plant          errors planted in the generator and the library must be found
lychee run tests/tools/fuzz_loops.lych --against arm random programs; also fuzz_floats.lych, fuzz_refs.lych, fuzz_vectors.lych and fuzz_fma.py
lychee run tests/tools/fuzz_bytes.lych --ways arm   loops over bytes, against the loops as written
lychee test compiler/arm_tests.lych         encodings, constants, arithmetic, copies, order of memory
lychee test compiler/arm_crypto_tests.lych  ciphers and long numbers: one path for all keys, no step outside of the buffers
lychee test compiler/arm_numbers_tests.lych long numbers against std/big, most of all where carries are rare
lychee test compiler/arm_sum_tests.lych     sums of lists, with numbers and sums at the limits
lychee run tests/tools/vector_pairs.lych --arm         every operation of vectors over all pairs of bytes
lychee test compiler/arm_vec_tests.lych     vectors: random programs with every operation, on words and on bytes
python3 tests/tools/arm.py --speed          on ARM64: ciphers and matrices, with the instructions for them and without
```

**With `--weak`**, a store is visible to the other threads only later, and stores to different words in any order; a load may give an older value, unless its address, a barrier or an earlier look at the same word forbids it. Two of the tests in `arm_tests.lych` first show that it does this: without `ldar` or without `stlr` the flag comes before the message, in some of 1,500 runs, and with both it never does. Not covered: a load that goes ahead of a later store of the same thread, and pairs of 16 bytes torn in two.

What was run is in the list below. Times are not among it: the simulator says nothing about them.

- The suites of `tests/` give the native output: https, WebSockets, the database and child processes included. The slowest ones ran test by test. Tests that wait for something with a limit of a second or less may fail in the simulator, which is some fifty times slower than a processor.
- `lychee` for ARM64 compiled itself and the one for x86-64, and both were byte for byte what x86-64 had made.
- `compiler/tests.lych` and `compiler/check_tests.lych` take too long for the simulator and wait for the CI job.
- 585,545 instructions of four programs are read the same by llvm-objdump 19 and by the simulator, which was written from the manual and not from the encoder.

## What is missing

- **A run with pages of 16 and 64 KB**, on a Raspberry Pi, and measurements of time.
- **`lychee profile`.**
- **Speed work for the processor**: the atomic instructions of ARMv8.1, which scale better with many cores; vectors for the kernels of `std/linalg` and `std/fourier`; SHA-512 with the instructions of ARMv8.2; `madd`; the return before the prologue that x86-64 has.
- **The checking mode** of the interpreter (`LYCHEE_INTERP=check`) on ARM64: it makes the system calls of x86-64.
- **Windows on ARM64.** macOS has [a page of its own](MACOS.md).
