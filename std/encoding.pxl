// Hex and base64 text encodings of bytes. import "std/encoding"

fn __enc_hex_digit(n int) byte {
	if n < 10 { return byte(48 + n) }
	return byte(87 + n)
}

fn __enc_hex_value(c int) int {
	if c >= '0' && c <= '9' { return c - '0' }
	if c >= 'a' && c <= 'f' { return c - 'a' + 10 }
	if c >= 'A' && c <= 'F' { return c - 'A' + 10 }
	return -1
}

// Lower-case hex text of the bytes, two characters per byte.
fn hex_encode(data []byte) str {
	out := make([]byte, 0)
	for b in data {
		append(out, __enc_hex_digit(b >> 4))
		append(out, __enc_hex_digit(b & 15))
	}
	return str(out)
}

// The bytes of a hex text. Upper and lower case are accepted; an odd length or any
// other character is an error.
fn hex_decode(s str) ![]byte {
	n := len(s)
	if n % 2 != 0 { fail "hex: odd length ${n}" }
	out := make([]byte, 0)
	i := 0
	while i < n {
		hi := __enc_hex_value(s[i])
		lo := __enc_hex_value(s[i + 1])
		if hi < 0 { fail "hex: bad character at position ${i}" }
		if lo < 0 { fail "hex: bad character at position ${i + 1}" }
		append(out, byte(hi * 16 + lo))
		i += 2
	}
	return out
}

fn __enc_b64_char(n int, url bool) byte {
	if n < 26 { return byte(65 + n) }
	if n < 52 { return byte(97 + n - 26) }
	if n < 62 { return byte(48 + n - 52) }
	if n == 62 {
		if url { return '-' }
		return '+'
	}
	if url { return '_' }
	return '/'
}

fn __enc_b64_value(c int, url bool) int {
	if c >= 'A' && c <= 'Z' { return c - 'A' }
	if c >= 'a' && c <= 'z' { return c - 'a' + 26 }
	if c >= '0' && c <= '9' { return c - '0' + 52 }
	if url {
		if c == '-' { return 62 }
		if c == '_' { return 63 }
		return -1
	}
	if c == '+' { return 62 }
	if c == '/' { return 63 }
	return -1
}

fn __enc_b64_encode(data []byte, url bool, pad bool) str {
	out := make([]byte, 0)
	n := len(data)
	i := 0
	while i + 2 < n {
		v := (data[i] << 16) | (data[i + 1] << 8) | data[i + 2]
		append(out, __enc_b64_char((v >> 18) & 63, url))
		append(out, __enc_b64_char((v >> 12) & 63, url))
		append(out, __enc_b64_char((v >> 6) & 63, url))
		append(out, __enc_b64_char(v & 63, url))
		i += 3
	}
	rest := n - i
	if rest == 1 {
		v := data[i] << 16
		append(out, __enc_b64_char((v >> 18) & 63, url))
		append(out, __enc_b64_char((v >> 12) & 63, url))
		if pad { push(out, "==") }
	} else if rest == 2 {
		v := (data[i] << 16) | (data[i + 1] << 8)
		append(out, __enc_b64_char((v >> 18) & 63, url))
		append(out, __enc_b64_char((v >> 12) & 63, url))
		append(out, __enc_b64_char((v >> 6) & 63, url))
		if pad { push(out, "=") }
	}
	return str(out)
}

// `count` is the number of data characters, without padding.
fn __enc_b64_decode(s str, count int, url bool) ![]byte {
	out := make([]byte, 0)
	acc := 0
	bits := 0
	for i in 0..count {
		v := __enc_b64_value(s[i], url)
		if v < 0 { fail "base64: bad character at position ${i}" }
		acc = ((acc << 6) | v) & 0xFFFFFF
		bits += 6
		if bits >= 8 {
			bits -= 8
			append(out, byte((acc >> bits) & 255))
		}
	}
	// Leftover bits must be zero, so every byte string has one text form.
	if bits > 0 && (acc & ((1 << bits) - 1)) != 0 { fail "base64: non-zero trailing bits" }
	return out
}

// Standard base64 with the + and / characters and = padding.
fn base64_encode(data []byte) str {
	return __enc_b64_encode(data, false, true)
}

// Decodes standard base64. The length must be a multiple of 4, padding only at the
// end, and no stray characters or whitespace.
fn base64_decode(s str) ![]byte {
	n := len(s)
	if n % 4 != 0 { fail "base64: length ${n} is not a multiple of 4" }
	body := n
	if n > 0 && s[n - 1] == '=' {
		body = n - 1
		if s[n - 2] == '=' { body = n - 2 }
	}
	return __enc_b64_decode(s, body, false)
}

// URL-safe base64 with - and _ and no padding.
fn base64url_encode(data []byte) str {
	return __enc_b64_encode(data, true, false)
}

// Decodes URL-safe base64 without padding. An = anywhere is an error.
fn base64url_decode(s str) ![]byte {
	if len(s) % 4 == 1 { fail "base64url: bad length ${len(s)}" }
	return __enc_b64_decode(s, len(s), true)
}
