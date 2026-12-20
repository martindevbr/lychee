// std/encoding. Run with: lychee test tests/encoding.ly
import "std/encoding"

// A byte list from int values; a list literal of numbers is always []int.
fn bs(xs []int) []byte {
	out := make([]byte, 0)
	for x in xs { append(out, byte(x)) }
	return out
}

fn sample(n int, seed int) []byte {
	out := make([]byte, 0)
	for i in 0..n { append(out, byte((i * 37 + seed * 11 + i * i) & 255)) }
	return out
}

fn b64_fails(s str) bool {
	ok := true
	base64_decode(s) catch e { ok = false }
	return !ok
}

fn url_fails(s str) bool {
	ok := true
	base64url_decode(s) catch e { ok = false }
	return !ok
}

fn hex_fails(s str) bool {
	ok := true
	hex_decode(s) catch e { ok = false }
	return !ok
}

test "hex encode" {
	assert hex_encode(bytes("")) == ""
	assert hex_encode(bytes("Hello")) == "48656c6c6f"
	assert hex_encode(bs([0, 1, 15, 16, 127, 128, 255])) == "00010f107f80ff"
	assert hex_encode(bytes("\n")) == "0a"
}

test "hex decode" {
	assert hex_decode("")? == bytes("")
	assert str(hex_decode("48656c6c6f")?) == "Hello"
	assert str(hex_decode("48656C6C6F")?) == "Hello"
	assert hex_decode("00ff")? == bs([0, 255])
	assert hex_decode("0a")? == bs([10])
}

test "hex errors" {
	assert hex_fails("abc")
	assert hex_fails("a")
	assert hex_fails("zz")
	assert hex_fails("0g")
	assert hex_fails("g0")
	assert hex_fails("0x12")
	assert hex_fails("12 ")
	assert hex_fails("-1")
	msg := ""
	hex_decode("12zz") catch e { msg = e }
	assert msg == "hex: bad character at position 2"
	hex_decode("123") catch e { msg = e }
	assert msg == "hex: odd length 3"
}

test "hex round trip" {
	for n in 0..70 {
		data := sample(n, n)
		text := hex_encode(data)
		assert len(text) == 2 * n
		assert hex_decode(text)? == data
		assert hex_decode(upper(text))? == data
	}
}

test "base64 vectors" {
	assert base64_encode(bytes("")) == ""
	assert base64_encode(bytes("f")) == "Zg=="
	assert base64_encode(bytes("fo")) == "Zm8="
	assert base64_encode(bytes("foo")) == "Zm9v"
	assert base64_encode(bytes("foob")) == "Zm9vYg=="
	assert base64_encode(bytes("fooba")) == "Zm9vYmE="
	assert base64_encode(bytes("foobar")) == "Zm9vYmFy"
	assert base64_encode(bytes("Man")) == "TWFu"
	assert base64_encode(bs([251, 255])) == "+/8="
	assert base64_encode(bs([255, 255, 255])) == "////"
	assert base64_encode(bs([0, 0, 0])) == "AAAA"
	assert str(base64_decode("")?) == ""
	assert str(base64_decode("Zg==")?) == "f"
	assert str(base64_decode("Zm8=")?) == "fo"
	assert str(base64_decode("Zm9vYmFy")?) == "foobar"
	assert str(base64_decode("SGVsbG8sIHdvcmxkIQ==")?) == "Hello, world!"
	assert base64_decode("+/8=")? == bs([251, 255])
}

test "base64 errors" {
	assert b64_fails("Zg")
	assert b64_fails("Zg=")
	assert b64_fails("Z")
	assert b64_fails("Zm9v=")
	assert b64_fails("====")
	assert b64_fails("Z===")
	assert b64_fails("Zg=a")
	assert b64_fails("Z=g=")
	assert b64_fails("Zm 9")
	assert b64_fails("Zm9v\n")
	assert b64_fails("Zm-_")
	assert b64_fails("Zh==")
	assert b64_fails("Zm9=")
	assert b64_fails("Zm9v====")
	assert b64_fails("Zm9vYg")
	assert !b64_fails("Zg==")
	msg := ""
	base64_decode("Zm9") catch e { msg = e }
	assert msg == "base64: length 3 is not a multiple of 4"
	base64_decode("Zm!v") catch e { msg = e }
	assert msg == "base64: bad character at position 2"
}

test "base64url" {
	assert base64url_encode(bytes("")) == ""
	assert base64url_encode(bytes("f")) == "Zg"
	assert base64url_encode(bytes("fo")) == "Zm8"
	assert base64url_encode(bytes("foo")) == "Zm9v"
	assert base64url_encode(bs([251, 255])) == "-_8"
	assert base64url_encode(bs([255, 255, 255, 254])) == "_____g"
	assert base64url_decode("")? == bytes("")
	assert str(base64url_decode("Zg")?) == "f"
	assert str(base64url_decode("Zm8")?) == "fo"
	assert base64url_decode("-_8")? == bs([251, 255])
	assert url_fails("Zg==")
	assert url_fails("Z")
	assert url_fails("Zm9vY")
	assert url_fails("+/8")
	assert url_fails("-_8=")
	assert url_fails("Zh")
	assert url_fails("Zm 9")
}

test "base64 round trip" {
	for n in 0..130 {
		data := sample(n, n * 3)
		std := base64_encode(data)
		assert len(std) % 4 == 0
		assert len(std) == (n + 2) / 3 * 4
		assert base64_decode(std)? == data
		url := base64url_encode(data)
		assert !contains(url, "=") && !contains(url, "+") && !contains(url, "/")
		assert base64url_decode(url)? == data
		assert replace(replace(replace(std, "+", "-"), "/", "_"), "=", "") == url
	}
	all := make([]byte, 0)
	for i in 0..256 { append(all, byte(i)) }
	assert base64_decode(base64_encode(all))? == all
	assert hex_decode(hex_encode(all))? == all
	assert base64url_decode(base64url_encode(all))? == all
}

test "encoding frees its memory" {
	before := live_objects()
	for i in 0..200 {
		data := sample(i % 40, i)
		assert hex_decode(hex_encode(data))? == data
		assert base64_decode(base64_encode(data))? == data
		assert base64url_decode(base64url_encode(data))? == data
		bad := base64_decode("Zm9") or data
		assert len(bad) == len(data)
	}
	assert live_objects() == before
}
