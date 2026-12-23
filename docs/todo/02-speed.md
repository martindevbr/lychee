# 2. Speed

Where it stands: [the scoreboard](../MEASUREMENTS.md#scoreboard), measured with 0.29.2 on a quiet machine.

## 2.1 Loops: what is left (P3, M)

**In short:** loops that count up or down, binary searches and loops that fill a new list keep no index checks that the values settle.

Since 0.30 a loop has a copy for each state of a flag that it carries, and a matrix product written with `i * n + j` steps its addresses.

**What is missing:** `sieve` (1.1 times gcc), and `find` of a word that is a few letters away (1.9 times): what a call costs before the search begins. A flag set to an unknown value, as in `last = is_space(c)`, gets no copies. The table is in [BACKEND.md](../BACKEND.md).

## 2.3 Function literals without overhead (P3, M)

**In short:** the literals given to `map`, `filter` and `sort_by` are copied into the loops. What is left are large ones and those kept in variables: each that captures something allocates an object, and calls through it are indirect.

Measured (0.13): calls are not what separates `pipeline` from Rust, so do this only when a program shows that it matters.

## 2.4 Vector instructions (SIMD) (P3, L)

**In short:** loops over `[]float`, `[]int`, `[]byte`, texts and `[]bool` whose turns do not depend on each other use AVX2 or SSE2, and so do sums, counts and the smallest and largest of ints.

**What is missing:** ARM64 and WebAssembly take these loops one at a time. On x86-64: lists filled by `append` or at an index that grows only in some turns, bytes mixed with ints or floats in one loop, products of ints, fields of structs (the five bodies of `floats`, 1.1 times Rust), and short rows without a call for each. `for c in bytes(s)` copies the text first.

## 2.5 Faster cryptography (P3, S)

**In short:** ChaCha20-Poly1305 and AES-GCM are ahead of OpenSSL on a processor with AVX2 and VAES, and X25519 and P-256 use `mulx`, `adcx` and `adox` since 0.20.

**What is missing:** a comparison of X25519 and P-256 with OpenSSL since then; a squaring of its own for the RSA check (4 times slower than OpenSSL); SHA-512 with AVX2.

## 2.6 Better register allocation and instruction choice (P3, M)

**In short:** values share a register in the gaps of each other. Left: splitting the life of a value, and addresses such as `[base + index*8 + disp]`. Look with `lychee profile` before choosing.
