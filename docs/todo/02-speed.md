# 2. Speed

The branch `agente-estrutura` (calls and arithmetic, sums of lists) was not merged when this was written. Its own notes put `numbers` on Linux at 95 to 106 ms, from 137, where gcc took 107 in the session of 20 December. That was a busy machine: item 2.7 settles it.

## 2.1 Loops: what is left (P2, M)

**In short:** invariant values, running sums, rows and the checks of the index leave the innermost loops that count up. A `[]bool` takes a byte for each element.

**What is missing:** loops that count down (insertion sort keeps its checks), and loops with calls or `append` in them. Unrolling checked sums was tried and made them slower. The table of fourteen loops against C and Rust is in [BACKEND.md](../BACKEND.md); the binary search is 1.3 times slower than gcc for a reason not found.

## 2.3 Function literals without overhead (P3, M)

**In short:** the literals given to `map`, `filter` and `sort_by` are copied into the loops. What is left are large ones and those kept in variables: each that captures something allocates an object, and calls through it are indirect.

Measured (0.13): calls are not what separates `pipeline` from Rust, so do this only when a program shows that it matters.

## 2.4 Vector instructions (SIMD) (P2, L)

**In short:** modern processors handle 4 to 16 numbers in one instruction. The compiler uses one number per instruction; only the routines for ciphers, hashes, matrices and sums do more.

**Underneath:** first loops with no dependency between turns over lists of float, then counts and smallest or largest of ints, where Rust is about twice as fast. Text search works on 8 bytes at a time; SSE2 would roughly double it.

## 2.5 Faster cryptography (P3, M)

**In short:** with the branch `agente-ws` (not merged when this was written) AES-GCM and ChaCha20-Poly1305 are level with OpenSSL or ahead of it on processors with AVX2. Behind: an RSA check (4 times), an ECDSA P-256 check and an X25519 product (1.6 to 1.7 times).

**How:** `mulx` and `adx`, a squaring of its own for RSA, SHA-512 with AVX2.

## 2.6 Better register allocation and instruction choice (P3, M)

**In short:** the branch `agente-estrutura` lets values share a register in the gaps of each other. Left: splitting the life of a value, and addresses such as `[base + index*8 + disp]`. Measure with a profiler (item 9.2) before choosing.

## 2.7 Measure again for the chart (P1, S)

**In short:** the goal is to be as fast as the fastest languages, and the figures that say how far it is are older than the work that closed the gap. The speed rows of the README are from just before 0.14, and other programs used the machine during most later sessions.

**How:** on a machine with nothing else running, after the speed branches are merged: `docs/bench/measure.py` in all languages in turns, `docs/charts/make_charts.py`, the ciphers, std/db against SQLite with an index, the HTTP servers, and the size of a hello world (the table says 16 KB; 22,016 bytes were measured on Windows on 22 December). Publish it whichever way it goes.
