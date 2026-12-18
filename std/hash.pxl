// Hash functions. import "std/hash"
// Ints are 64 bits wide, so every 32-bit word is kept masked with 0xFFFFFFFF.

fn __hash_k() []int {
	return [
		0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
		0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
		0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
		0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
		0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
		0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
		0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
		0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
	]
}

// Rotates a 32-bit value right.
fn __hash_rotr(x int, n int) int {
	return ((x >> n) | (x << (32 - n))) & 0xFFFFFFFF
}

// The SHA-256 digest of the bytes: 32 bytes.
fn sha256(data []byte) []byte {
	n := len(data)
	// Message, a 1 bit, zeros, then the bit length in 8 bytes; a whole number of 64-byte blocks.
	total := ((n + 8) / 64 + 1) * 64
	msg := make([]byte, 0)
	for b in data { append(msg, b) }
	append(msg, 128)
	while len(msg) < total - 8 { append(msg, 0) }
	bitlen := n * 8
	for i in 0..8 { append(msg, byte((bitlen >> (56 - 8 * i)) & 255)) }

	k := __hash_k()
	h := [0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19]
	w := make([]int, 64)
	block := 0
	while block < total {
		for t in 0..16 {
			j := block + t * 4
			w[t] = (msg[j] << 24) | (msg[j + 1] << 16) | (msg[j + 2] << 8) | msg[j + 3]
		}
		for t in 16..64 {
			x := w[t - 15]
			y := w[t - 2]
			s0 := __hash_rotr(x, 7) ^ __hash_rotr(x, 18) ^ (x >> 3)
			s1 := __hash_rotr(y, 17) ^ __hash_rotr(y, 19) ^ (y >> 10)
			w[t] = (w[t - 16] + s0 + w[t - 7] + s1) & 0xFFFFFFFF
		}
		a := h[0]
		b := h[1]
		c := h[2]
		d := h[3]
		e := h[4]
		f := h[5]
		g := h[6]
		hh := h[7]
		for t in 0..64 {
			big1 := __hash_rotr(e, 6) ^ __hash_rotr(e, 11) ^ __hash_rotr(e, 25)
			ch := (e & f) ^ ((e ^ 0xFFFFFFFF) & g)
			t1 := (hh + big1 + ch + k[t] + w[t]) & 0xFFFFFFFF
			big0 := __hash_rotr(a, 2) ^ __hash_rotr(a, 13) ^ __hash_rotr(a, 22)
			maj := (a & b) ^ (a & c) ^ (b & c)
			t2 := (big0 + maj) & 0xFFFFFFFF
			hh = g
			g = f
			f = e
			e = (d + t1) & 0xFFFFFFFF
			d = c
			c = b
			b = a
			a = (t1 + t2) & 0xFFFFFFFF
		}
		h[0] = (h[0] + a) & 0xFFFFFFFF
		h[1] = (h[1] + b) & 0xFFFFFFFF
		h[2] = (h[2] + c) & 0xFFFFFFFF
		h[3] = (h[3] + d) & 0xFFFFFFFF
		h[4] = (h[4] + e) & 0xFFFFFFFF
		h[5] = (h[5] + f) & 0xFFFFFFFF
		h[6] = (h[6] + g) & 0xFFFFFFFF
		h[7] = (h[7] + hh) & 0xFFFFFFFF
		block += 64
	}
	out := make([]byte, 0)
	for v in h {
		for i in 0..4 { append(out, byte((v >> (24 - 8 * i)) & 255)) }
	}
	return out
}

// The SHA-256 digest of a text as 64 lower-case hex characters.
fn sha256_hex(s str) str {
	digits := "0123456789abcdef"
	out := make([]byte, 0)
	for b in sha256(bytes(s)) {
		append(out, digits[b >> 4])
		append(out, digits[b & 15])
	}
	return str(out)
}

// 32-bit FNV-1a hash of the bytes of a text, as a non-negative int below 2^32.
fn fnv1a(s str) int {
	h := 2166136261
	for b in s {
		h = ((h ^ b) * 16777619) & 0xFFFFFFFF
	}
	return h
}
