"""Secrets decide no branch and no address in the cryptography of the standard library.

    python tests/tools/constant_time.py [path to lychee]

Under LYCHEE_INTERP=check a program can mark bytes as secret. The interpreter follows what is
computed from them and stops the program when a secret decides a branch, an address, the
length of a copy or the time of a division, which are what shows from outside through the time
a program takes. Each case marks a key or a message and uses it. The last ones do it wrong on
purpose, or use code that is documented as not safe for secrets, and have to be caught.

What runs is the Lychee code of each function, after the optimizer. The machine code routines
of compiler/x64/crypto_code.lych are not covered: their few branches are loops over public lengths.
"""

import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LYCHEE = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.join(ROOT, "target", "release", "lychee" + (".exe" if os.name == "nt" else ""))

HEAD = """// raw memory: LYCHEE_INTERP=check
import "std/crypto"
%s
// n bytes that nobody may learn from the time the program takes.
fn secret(n int) []byte {
	b := make([]byte, n)
	for i in 0..n { b[i] = byte(i * 37 + 11) }
	hide(b)
	return b
}

fn hide(b []byte) { __syscall(9001, __buf(__addr(b)), len(b), 0, 0, 0, 0) }

fn show(b []byte) []byte {
	__syscall(9002, __buf(__addr(b)), len(b), 0, 0, 0, 0)
	return b
}

fn main() ! {
	msg := bytes(repeat("message ", 40))
	nonce := make([]byte, 12)
%s
	println("done")
}
"""

def rsa_key():
    """The RSA key of tests/crypto.lych, as a constant for a case."""
    text = open(os.path.join(ROOT, "tests", "crypto.lych"), encoding="utf-8").read()
    return re.search(r'const RSA = "[^"]*"', text).group(0)


# name, code, what the report says (None: nothing is found), imports
CASES = [
    ("SHA-256", "show(sha256(secret(200)))", None),
    ("SHA-384 and SHA-512", "show(sha384(secret(200)))\nshow(sha512(secret(300)))", None),
    ("HMAC", "show(hmac_sha256(secret(32), msg))\nshow(hmac_sha256(secret(100), msg))\nshow(hmac_sha384(secret(48), msg))\nshow(hmac_sha512(secret(64), msg))", None),
    ("HKDF", "prk := hkdf_extract(secret(32), secret(32))\nshow(hkdf_expand(prk, [1, 2], 80))", None),
    ("PBKDF2", "show(pbkdf2_sha256(secret(20), msg, 3, 40))", None),
    ("ChaCha20 and Poly1305", "show(chacha20(secret(32), nonce, 1, secret(200)))\nshow(poly1305(secret(32), secret(77)))", None),
    ("ChaCha20-Poly1305", "k := secret(32)\nfor n in [0, 1, 63, 64, 200] { chacha20_poly1305_open(k, nonce, msg, show(chacha20_poly1305_seal(k, nonce, msg, secret(n))))? }", None),
    ("AES-128-GCM", "k := secret(16)\nfor n in [0, 1, 63, 64, 200] { aes_gcm_open(k, nonce, msg, show(aes_gcm_seal(k, nonce, msg, secret(n))))? }", None),
    ("AES-256-GCM", "aes_gcm_open(secret(32), nonce, msg, show(aes_gcm_seal(secret(32), nonce, msg, secret(50))))?", None),
    ("X25519", "k := secret(32)\npub := show(x25519_base(k))\nshow(x25519(k, pub))", None),
    ("comparing", "a := secret(32)\nassert same_bytes(a, secret(32))\nassert !same_bytes(a, secret(31))\nassert same_text(str(a), str(secret(32)))", None),
    ("TLS keys and records", """t := TlsState{on: true, host: "x", suite: 0x1303, enc: make([]byte, 0), hs: make([]byte, 0)}
	fds := make([]int, 1)
	__syscall(53, 1, 1, 0, __buf(__addr(fds)), 0, 0)
	for suite in [0x1301, 0x1303] {
		t.suite = suite
		master := hkdf_extract(secret(32), x25519(secret(32), msg[..32]))
		__tls_keys(t, __tls_label(master, "s ap traffic", sha256(msg), 32), true)
		__tls_keys(t, __tls_label(master, "s ap traffic", sha256(msg), 32), false)
		__tls_write(t, fds[0] >> 32, 23, secret(100))
		t.enc = make([]byte, 0)
		t.epos = 0
		assert __tls_next(t, fds[0] & 0xFFFFFFFF) == 23
	}""", None, 'import "std/http"'),
    # The steps of ecdsa_sign that see the key or the nonce; its result is public. The whole of it
    # is compared, as machine code, by ct_trace.py.
    ("ECDSA signatures", """for curve in ["P-256", "P-384"] {
		c := __curve(curve)
		k := __ld(c + 8)
		tab := __comb(curve)
		n := __bn(secret(k * 8), k)
		acc := make([]int, 3 * k)
		__ec_base(c, tab, __wp(n), __wp(acc))
		zi := __mont_inv(c, acc[2 * k..])
		x := make([]int, k)
		__mont_mul(__wp(x), __wp(acc), __wp(zi), c)
		q := __c_q(c)
		ni := __mont_inv(q, n)
		__mont_mul(__wp(x), __wp(x), __wp(ni), q)
		__mod_add(__wp(x), __wp(x), __wp(ni), q)
		__mod_sub(__wp(x), __wp(x), __wp(ni), q)
		x[0] = x[0] ^ __in_range(n, __m_n(q))
		show(__bn_bytes(x, k * 8))
	}""", None),
    ("ECDH", """for curve in ["P-256", "P-384"] {
		c := __curve(curve)
		k := __ld(c + 8)
		p := make([]int, 3 * k)
		peer := make([]byte, k * 8)
		peer[k * 8 - 1] = 9
		assert __ec_point(c, ecdsa_public(curve, peer)?, __wp(p))
		n := __bn(secret(k * 8), k)
		acc := make([]int, 3 * k)
		__ec_times(c, __wp(p), __wp(n), __wp(acc))
		zi := __mont_inv(c, acc[2 * k..])
		x := make([]int, k)
		__mont_mul(__wp(x), __wp(acc), __wp(zi), c)
		show(__bn_bytes(x, k * 8))
	}""", None),
    ("RSA signatures, but for the check at their end, which sees public numbers", """key := pem_rsa_key(RSA)? or RsaKey{}
	for part in [key.p, key.q, key.dp, key.dq, key.qi] { hide(part) }
	__syscall(9001, __wp(key.mp) + 40, 24 * key.k, 0, 0, 0, 0)
	__syscall(9001, __wp(key.mq) + 40, 24 * key.k, 0, 0, 0, 0)
	__syscall(9001, __wp(key.mp), 8, 0, 0, 0, 0)
	__syscall(9001, __wp(key.mq), 8, 0, 0, 0, 0)
	em := make([]byte, 256, 7)
	show(__rsa_private(key, em))""", None, 'import "std/x509"\n' + rsa_key()),
    ("TLS server keys and records", """for suite in [0x1301, 0x1303] {
		t := __ts_new()
		__st(t + 8, suite)
		__st(t, 1)
		traffic := secret(32)
		__ts_keys(t, __TS_W, traffic)
		__ts_keys(t, __TS_R, traffic)
		data := secret(100)
		q := __ts_room(t)
		__ts_seal(t, q, 23, __buf(__addr(data)), 100)
		tag := make([]byte, 16)
		__ts_crypt(t, __TS_R, q, q + 5, 101, __buf(__addr(tag)), false)
		assert same_bytes(tag, __ts_bytes(q + 106, 16))
		__ts_update(t, __TS_W)
		__ts_free(t)
	}""", None, 'import "std/tls13"'),
    # Found, as they have to be.
    ("planted: a branch", "k := secret(4)\nif k[1] == 7 { println(1) }", "a branch"),
    ("planted: a table", "k := secret(4)\nxs := make([]int, 256)\np := __buf(__addr(xs)) + int(k[0]) * 8\nprintln(__ld(p))", "the address of a read"),
    ("planted: a sum of many", "k := secret(4)\nn := 0\nfor b in k { n = n * 3 ^ b }\nm := [n, 1]\nif m[0] > 5 { println(1) }", "a branch"),
    ("planted: a division", "k := secret(4)\nprintln(int(k[0]) / len(msg))", "a division"),
    ("planted: an early end", "a := secret(32)\nassert a == show(secret(32))", "a branch"),
    ("planted: a secret text compared as any other", "a := str(secret(5))\nassert a == str(secret(5))", "a branch"),
    ("planted: a secret text as the key of a map", "m := make(map[str]int)\nm[str(secret(5))] = 1", "the address of a read"),
    ("planted: a piece of a secret text", "s := str(secret(20))[3..8]\nif s[0] == 7 { println(1) }", "a branch"),
    ("planted: a masked read at a secret place", "k := secret(4)\np := __raw(32)\nprintln(__tail_up(p + int(k[0]) % 4 * 8, 3))", "a secret decides"),
    ("scrypt reads memory by the password (RFC 7914 is made so)", "show(scrypt(secret(8), nonce, 16, 1, 1, 32))", "the address"),
    ("the arithmetic of signature checks is for public numbers", "g := hex_decode(\"046b17d1f2e12c4247f8bce6e563a440f277037d812deb33a0f4a13945d898c2964fe342e2fe1a7f9b8ee7eb4a7c0f9e162bce33576b315ececbb6406837bf51f5\")?\necdsa_verify(\"P-256\", g, secret(32), [0x30, 6, 2, 1, 1, 2, 1, 1])", "a branch"),
]


def main():
    failed = 0
    env = dict(os.environ, LYCHEE_INTERP="check", LYCHEE_OPT="inline", LYCHEE_HOST="127.0.0.1")
    cases = [c + ("",) * (4 - len(c)) for c in CASES]
    if not sys.platform.startswith("linux"):
        # The TLS client in Lychee and the pair of sockets are only there on Linux.
        cases = [c for c in cases if "TLS" not in c[0]]
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "case.lych")
        for name, code, want, imports in cases:
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(HEAD % (imports, "\t" + code.replace("\n", "\n\t")))
            r = subprocess.run([LYCHEE, "run", path], capture_output=True, text=True, encoding="utf-8", env=env, timeout=300)
            if want is None:
                good = r.returncode == 0 and r.stdout.endswith("done\n")
            else:
                good = r.returncode == 3 and "a secret decides" in r.stderr and want in r.stderr
            if not good:
                failed += 1
                print("FAIL %s: exit %d\n%s%s" % (name, r.returncode, r.stdout, r.stderr))
    print("constant time: %d cases, %d failed" % (len(cases), failed))
    sys.exit(failed > 0)


if __name__ == "__main__":
    main()
