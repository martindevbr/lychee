# 2. Speed

Where it stands: [the scoreboard](../MEASUREMENTS.md#scoreboard), measured with 0.35.0 on a quiet machine.

## 2.1 Loops: what is left (P3, M)

**In short:** loops that count up or down, binary searches and loops that fill a new list keep no index checks that the values settle.

Since 0.30 a loop has a copy for each state of a flag that it carries, and a matrix product written with `i * n + j` steps its addresses.

**What is missing:** `find` of a word that is a few letters away (1.9 times): what a call costs before the search begins. A flag set to an unknown value, as in `last = is_space(c)`, gets no copies. The table is in [BACKEND.md](../BACKEND.md).
- **A `parallel for` that sums a short list on a chip** is slower than the plain loop (2.0 times on the simulated S3 for 4,000 ints): handing out its blocks costs more than their work. One plain loop instead would stop on overflow in other cases than the blocks do, and the result must not depend on the machine. Left: several blocks in one call of the body, which keeps their sums apart.

## 2.3 Function literals without overhead (P3, M)

**In short:** the literals given to `map`, `filter` and `sort_by` are copied into the loops. What is left are large ones and those kept in variables: each that captures something allocates an object, and calls through it are indirect.

Measured (0.13): calls are not what separates `pipeline` from Rust, so do this only when a program shows that it matters.

## 2.4 Vector instructions (SIMD) (P3, L)

**In short:** loops over `[]float`, `[]int`, `[]byte`, texts and `[]bool` whose turns do not depend on each other use AVX2, SSE2 or NEON, and so do sums, counts and the smallest and largest of ints.

**What is missing:** WebAssembly takes these loops one at a time. Elsewhere: lists filled by `append` or at an index that grows only in some turns, bytes mixed with ints or floats in one loop, products of ints, fields of structs (2.7), and short rows without a call for each. `for c in bytes(s)` copies the text first.

## 2.5 Faster cryptography (P3, S)

**In short:** ChaCha20-Poly1305 and AES-GCM are ahead of OpenSSL on a processor with AVX2 and VAES, RSA is level with it and P-384 ahead ([measurements](../measurements/crypto.md)).

**What is missing:** P-256 signatures (1.5 times OpenSSL), X25519 (1.2) and SHA-512 (1.4), each worth less than 10 us in a handshake; squaring of its own for RSA on ARM64.

- A `match` of 1,000 arms, nested ones above all, is said to compile slowly (judge two, 25 December): generate one, look with `LYCHEE_TIME=1`, find the quadratic place.

## 2.6 Better register allocation and instruction choice (P3, M)

**In short:** values share a register in the gaps of each other. Left: splitting the life of a value, and addresses such as `[base + index*8 + disp]`. Look with `lychee profile` before choosing.

## 2.7 Pairs of equal float operations (P3, L)

**In short:** `dx = b.x - c.x` and `dy = b.y - c.y` could be one instruction for two floats, outside of loops over lists too.

Measured on 25 December 2026 with models written by hand in Rust: simulations of bodies gain 10 to 13% from pairs within a turn, and 12 to 26% when the roots and divisions of two turns are paired as well. Five bodies stay behind Rust even then: Rust knows their number and writes out all ten pairs. With the number hidden, a pair takes 5.8 ns here and 5.25 in Rust, and with 40 bodies 5.35 and 4.67. It needs a pass, registers of 128 bits in the allocator and new instructions for x86-64 and ARM64. Worth it when a real program shows such code.
