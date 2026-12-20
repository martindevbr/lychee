// std/hash. Run with: lychee test tests/hash.ly
import "std/hash"
import "std/encoding"

test "sha256 standard vectors" {
	assert sha256_hex("") == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
	assert sha256_hex("abc") == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
	// 448 bits
	assert sha256_hex("abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq") == "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1"
	// 896 bits
	assert sha256_hex("abcdefghbcdefghicdefghijdefghijkefghijklfghijklmghijklmnhijklmnoijklmnopjklmnopqklmnopqrlmnopqrsmnopqrstnopqrstu") == "cf5b16a778af8380036ce59e7b0492370b249b11e8f07a51afac45037afee9d1"
}

test "sha256 one million a" {
	data := make([]byte, 0)
	for i in 0..1000000 { append(data, 'a') }
	assert hex_encode(sha256(data)) == "cdc76e5c9914fb9281a1c7e284d73e67f1809a48a497200e046d39ccc7112cd0"
}

test "sha256 padding boundaries" {
	assert sha256_hex(repeat("x", 1)) == "2d711642b726b04401627ca9fbac32f5c8530fb1903cc4db02258717921a4881"
	assert sha256_hex(repeat("x", 55)) == "d5e285683cd4efc02d021a5c62014694958901005d6f71e89e0989fac77e4072"
	assert sha256_hex(repeat("x", 56)) == "04c26261370ee7541549d16dee320c723e3fd14671e66a099afe0a377c16888e"
	assert sha256_hex(repeat("x", 63)) == "75220b47218278e656f2013bb8f0c455a25eaf01e86c64924e9d48d89776d6f2"
	assert sha256_hex(repeat("x", 64)) == "7ce100971f64e7001e8fe5a51973ecdfe1ced42befe7ee8d5fd6219506b5393c"
	assert sha256_hex(repeat("x", 65)) == "9537c5fdf120482f7d58d25e9ed583f52c02b4e304ea814db1633ad565aed7e9"
	assert sha256_hex(repeat("x", 119)) == "000b48d4edf0fa7bee3c6236ecd2785baa5db4eeb8bb54341b029e0d9fa5fb0c"
	assert sha256_hex(repeat("x", 120)) == "13f05a0b594787f5ecd315edc96141bd3243203d1b7d4f0836f37308b276ba98"
	assert sha256_hex(repeat("x", 128)) == "24da1b81d0b16df6428eee73c69fcb2a93c76bc6df706f0c6670fe6bfe800464"
}

test "sha256 bytes" {
	d := sha256(bytes("abc"))
	assert len(d) == 32
	assert d[0] == 0xba && d[31] == 0xad
	assert hex_encode(d) == sha256_hex("abc")
	all := make([]byte, 0)
	for i in 0..256 { append(all, byte(i)) }
	assert hex_encode(sha256(all)) == "40aff2e9d2d8922e47afd4648e6967497158785fbd1da870e7110266bf944880"
	assert hex_encode(sha256(make([]byte, 0))) == sha256_hex("")
	assert sha256_hex("héllo wörld") == "a1003f7d04a4115711d0b48a2eaf1359ce565d2d2a6fd65098dfcffadeeef59f"
	assert sha256_hex("abc") != sha256_hex("abd")
}

test "sha256 does not change its input" {
	data := bytes("keep me")
	copy := bytes("keep me")
	sha256(data)
	assert data == copy
}

test "fnv1a" {
	assert fnv1a("") == 0x811c9dc5
	assert fnv1a("a") == 0xe40c292c
	assert fnv1a("foobar") == 0xbf9cf968
	assert fnv1a("hello") == 0x4f9f2cab
	assert fnv1a("a") != fnv1a("b")
	for i in 0..100 {
		h := fnv1a("key ${i}")
		assert h >= 0 && h <= 0xFFFFFFFF
	}
}

test "hash frees its memory" {
	before := live_objects()
	for i in 0..100 {
		text := "message number ${i}"
		assert len(sha256_hex(text)) == 64
		assert len(sha256(bytes(text))) == 32
		assert fnv1a(text) >= 0
	}
	assert live_objects() == before
}
