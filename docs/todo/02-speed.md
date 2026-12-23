# 2. Speed

Where it stands: [the scoreboard](../MEASUREMENTS.md#scoreboard), measured with 0.20 on a quiet machine.

## 2.1 Loops: what is left (P2, M)

**In short:** invariant values, running sums, rows and the checks of the index leave the innermost loops that count up. A `[]bool` takes a byte for each element.

**What is missing:** loops that count down (insertion sort keeps its checks), and loops with calls or `append` in them. Unrolling checked sums was tried and made them slower. The table of fourteen loops against C and Rust is in [BACKEND.md](../BACKEND.md); the binary search is 1.3 times slower than gcc for a reason not found.

## 2.3 Function literals without overhead (P3, M)

**In short:** the literals given to `map`, `filter` and `sort_by` are copied into the loops. What is left are large ones and those kept in variables: each that captures something allocates an object, and calls through it are indirect.

Measured (0.13): calls are not what separates `pipeline` from Rust, so do this only when a program shows that it matters.

## 2.4 Vector instructions: what is left (P3, M)

**In short:** simple loops over `[]int` and `[]float` take two or four numbers at a time (0.19), and so do sums of ints, the search in texts, ciphers and matrices.

**What is missing:** loops over bytes and `[]bool`, products of ints, conversions, an `if` that stays a jump, and numbers that are fields of structs, where Rust takes 20 ms and Lychee 32 for five bodies. As WebAssembly nothing uses vectors.

## 2.5 Faster cryptography (P3, S)

**In short:** ChaCha20-Poly1305 and AES-GCM are ahead of OpenSSL on a processor with AVX2 and VAES, and X25519 and P-256 use `mulx`, `adcx` and `adox` since 0.20.

**What is missing:** a comparison of X25519 and P-256 with OpenSSL since then; a squaring of its own for the RSA check (4 times slower than OpenSSL); SHA-512 with AVX2.

## 2.6 Better register allocation and instruction choice (P3, M)

**In short:** values share a register in the gaps of each other. Left: splitting the life of a value, and addresses such as `[base + index*8 + disp]`. Look with `lychee profile` before choosing.
