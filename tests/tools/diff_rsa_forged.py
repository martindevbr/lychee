"""Forged RSA signatures and hostile keys against std/crypto and std/x509.

    python tests/tools/diff_rsa_forged.py [--seed N] [--cases N] [--cpu BITS]

--cpu 127 hides mulx, adcx and adox, as in diff_rsa_checks.py.

- Forgeries without the private key, for exponent 3: cubes that begin with a right padding and hash
  and end in garbage (Bleichenbacher), and cubes that end in the right hash behind a wrong padding;
  as signatures and inside certificates.
- Keys of every length in bytes from 0 to 1026, of 16,384 bits, even ones, 0, 1; exponents that are
  empty, 0, too long; s at the ends of its range. The power is compared with Python where the key is
  allowed, and refused elsewhere.
- Every byte of a right padding changed, for lengths that leave part of a byte or of a block free.
- Signing with a key that was damaged after it was loaded: no signature comes out, for a bit in any of
  the numbers of either prime.
"""
import datetime
import hashlib
import random
import sys

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

import lychdiff
from diff_rsa_checks import library, private

PROGRAM = r'''
import "std/fs"
import "std/crypto"
import "std/encoding"
import "std/x509"

fn ub(h str) []byte { return hex_decode(h) or [] }

fn sign(key RsaKey) str {
	a := "signed"
	b := "signed"
	if len(rsa_sign(key, "sha256", sha256(bytes("x"))) or []) == 0 { a = "refused" }
	if len(rsa_pss_sign(key, "sha256", sha256(bytes("x"))) or []) == 0 { b = "refused" }
	return "${a} ${b}"
}

fn main() ! {
	for line in split(read_file(args()[0])?, "\n") {
		p := split(line, " ")
		if p[0] == "o" { println("=" + hex_encode(rsa_open_raw(ub(p[1]), ub(p[2]), ub(p[3])))) }
		if p[0] == "v" { println("${int(rsa_verify(ub(p[1]), ub(p[2]), p[3], ub(p[4]), ub(p[5])))}${int(rsa_pss_verify(ub(p[1]), ub(p[2]), p[3], ub(p[4]), ub(p[5])))}") }
		if p[0] == "c" {
			ca := x509_parse(ub(p[1]))?
			leaf := x509_parse(ub(p[2]))?
			println("${x509_signed_by(leaf, ca)}")
		}
	}
}
'''
INFO = bytes.fromhex("3031300d060960864801650304020105000420")


def root3(v):
    lo, hi = 0, 1 << (v.bit_length() // 3 + 2)
    while lo < hi:
        mid = (lo + hi) // 2
        if mid ** 3 < v:
            lo = mid + 1
        else:
            hi = mid
    return lo


def in_front(info, size, pad):
    """s whose cube is 0, 1, pad times 255, 0, info and then anything."""
    head = b"\x00\x01" + b"\xff" * pad + b"\x00" + info
    low = int.from_bytes(head, "big") << 8 * (size - len(head))
    s = root3(low)
    assert (s ** 3).to_bytes(size, "big").startswith(head)
    return s


def behind(info, size):
    """s whose cube ends in 0 and info (which must be odd), with a right start 0, 1, 255."""
    tail = b"\x00" + info
    want, bits = int.from_bytes(tail, "big"), 8 * len(tail)
    s = 1
    for i in range(1, bits):
        if (s ** 3 ^ want) >> i & 1:
            s |= 1 << i
    assert s ** 3 % (1 << bits) == want
    high = root3(int.from_bytes(b"\x00\x01\xff\xff\xff\xff\xff\xff" + bytes(size - 8), "big"))
    s |= high >> bits << bits
    if s ** 3 >> 8 * (size - 2) != 1:
        s += 1 << bits
    em = (s ** 3).to_bytes(size, "big")
    assert em.endswith(tail) and em[:2] == b"\x00\x01"
    return s


def main():
    ap = lychdiff.parser(__doc__.split("\n")[0], 3000)
    ap.add_argument("--cpu", type=int)
    a = ap.parse_args()
    library(a.cpu)
    rng = random.Random(a.seed)
    rep = lychdiff.Report("forged RSA, " + ("all instructions" if a.cpu is None else "bits %d of the processor" % a.cpu))

    def run(what, lines, want):
        got = lychdiff.run_lychee(a.lychee, "rsa_forged_%s" % a.cpu, PROGRAM, lines)
        lychdiff.compare(rep, what, [x[:80] for x in lines], got, want)

    hx = lambda v, size: v.to_bytes(size, "big").hex()
    lines, want = [], []

    def add(line, answer):
        lines.append(line)
        want.append(answer)

    keys = {bits: rsa.generate_private_key(3, bits) for bits in (1024, 1031, 1032, 2047, 2048, 2049, 3072, 4096)}
    for bits, key in keys.items():
        nums = key.private_numbers()
        n, size = nums.public_numbers.n, (bits + 7) // 8
        dg = hashlib.sha256(b"forged").digest()
        while dg[-1] % 2 == 0:
            dg = hashlib.sha256(dg).digest()
        info = INFO + dg
        head = "v %s 03 sha256 %s " % (hx(n, size), dg.hex())
        for pad in (0, 1, 8, 9, 20):
            # Below n: the cube is a number that needs no modulus.
            if size - 3 - pad - len(info) > size * 2 // 3 + 1:
                s = in_front(info, size, pad)
                assert s ** 3 < n
                add(head + hx(s, size), "00")
        if bits >= 2047:
            s = behind(info, size)
            assert s ** 3 < n
            add(head + hx(s, size), "00")
        good = b"\x00\x01" + b"\xff" * (size - 3 - len(info)) + b"\x00" + info
        m = int.from_bytes(good, "big")
        add(head + hx(private(nums, m), size), "10")
        # The same number in other forms.
        s = private(nums, m)
        for other in ("00" + hx(s, size), hx(s, size)[2:], hx(s + n, size + 1), hx(s, size) + "00", hx(n - s, size)):
            add(head + other, "00")
        if s + n < 1 << 8 * size:
            add(head + hx(s + n, size), "00")
        add("v 0000%s 000003 sha256 %s %s" % (hx(n, size), dg.hex(), hx(s, size)), "10")
        for name in ("sha384", "sha512"):
            add("v %s 03 %s %s %s" % (hx(n, size), name, dg.hex(), hx(s, size)), "00")
        for i in range(size):
            for x in (1, 128, 255) if bits < 3000 else (1 << rng.randrange(8),):
                bad = bytearray(good)
                bad[i] ^= x
                v = int.from_bytes(bad, "big")
                if v < n:
                    add(head + hx(private(nums, v), size), "00")
    run("forged signatures", lines, want)

    # Certificates: the public key of a real one, and a signature without the private key.
    lines, want = [], []
    key = keys[3072]
    name = lambda t: x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, t)])
    day = datetime.datetime(2026, 1, 1)
    build = lambda subject, pub: x509.CertificateBuilder().subject_name(name(subject)).issuer_name(name("ca")).public_key(pub).serial_number(7).not_valid_before(day).not_valid_after(day + datetime.timedelta(days=4000))
    ca = build("ca", key.public_key()).sign(key, hashes.SHA256()).public_bytes(serialization.Encoding.DER)
    i = 0
    while True:
        i += 1
        leaf = build("leaf %d" % i, keys[2048].public_key()).sign(key, hashes.SHA256())
        dg = hashlib.sha256(leaf.tbs_certificate_bytes).digest()
        if dg[-1] & 1:
            break
    der = leaf.public_bytes(serialization.Encoding.DER)
    assert der.endswith(leaf.signature)
    add("c %s %s" % (ca.hex(), der.hex()), "true")
    for s in [in_front(INFO + dg, 384, pad) for pad in (0, 1, 8, 9, 40)] + [behind(INFO + dg, 384), 0, 1, key.public_key().public_numbers().n - 1]:
        add("c %s %s" % (ca.hex(), (der[:-384] + s.to_bytes(384, "big")).hex()), "false")
    run("forged certificates", lines, want)

    # Keys nobody would make.
    lines, want = [], []
    ones = lambda size: (1 << 8 * size) - 1

    def power(n, e, s, size, ok=True):
        add("o %s %s %s" % (hx(n, size), e.hex(), hx(s, size)), "=" + (hx(pow(s, int.from_bytes(e, "big"), n), size) if ok and s < n else ""))
    for size in [*range(0, 1027), 2048, 4096]:
        allowed = 64 <= size <= 1024
        for n in (ones(size), (1 << 8 * size >> 1) + 1, 1 << 8 * max(size - 1, 0) | 1, rng.getrandbits(8 * size) | 1 | 1 << 8 * max(size - 1, 0)):
            if size == 0:
                n = 0
            for s in (0, 1, n - 1, n, rng.randrange(n or 1)):
                if 0 <= s < 1 << 8 * size:
                    power(n, rng.choice([b"\x03", b"\x01\x00\x01", b"\x01", b"\x02", b"\xff" * 8, b"\x80" + bytes(7)]), s, size, allowed)
    for size in (128, 129, 256, 512):
        n = rng.getrandbits(8 * size) | 1 | 1 << 8 * size - 1
        s = rng.randrange(n)
        for e in (b"", b"\x00", bytes(8), bytes(8) + b"\x03", b"\x01" + bytes(8)):
            power(n, e or b"", s, size, False)
        power(n - 1, b"\x03", s, size, False)
        power(ones(size) - 1, b"\x01\x00\x01", s, size, False)
        add("o %s 03 %s" % ("00" * size, hx(s, size)), "=")
        add("o %s 03 %s" % ("00" * size + "01", "00"), "=")
    for _ in range(a.cases):
        size = 8 * rng.randrange(8, 129) if rng.randrange(2) else 64 * rng.randrange(1, 17)
        top = 1 << 8 * size
        n = rng.choice([ones(size) - 2 * rng.getrandbits(8), top // 2 + 1 + 2 * rng.getrandbits(8), top // 2 + top // (1 << 64) - 1, top - top // (1 << 64) + 1, rng.getrandbits(8 * size) | top // 2 | 1])
        s = rng.choice([n - 1 - rng.getrandbits(8), n >> rng.randrange(1, 70), rng.getrandbits(66), rng.randrange(n), top % n, (top - 1) % n, pow(top, -1, n), n - pow(top, -1, n)])
        power(n, rng.choice([b"\x03", b"\x01\x00\x01", b"\x11", b"\x02", b"\x01"]), s, size)
    run("hostile keys", lines, want)

    # A fault in one half of a signature.
    lines, want = [], []
    # Of the tables: a word of the prime, of 1 and of R^2 in Montgomery's form (16 words each, from 5 on).
    fields = ("p", "q", "dp", "dq", "qi", "mp", "mq")
    source = PROGRAM[:PROGRAM.index("fn main()")] + '''fn main() ! {
	x := map(split(read_file(args()[0])?, "\\n"), ub)
	key := rsa_key(RsaKey{n: x[0], e: x[1], p: x[2], q: x[3], dp: x[4], dq: x[5], qi: x[6]})?
	println(sign(key))
''' + "".join('''	for i in [8, 25, 40] {
		good := key.%s[i]
		key.%s[i] = %s
		println("%s " + sign(key))
		key.%s[i] = good
	}
''' % (f, f, ("byte(good ^ 4)" if f[0] != "m" else "good ^ 4"), f, f) for f in fields) + "	println(sign(key))\n}\n"
    v = keys[2048].private_numbers()
    data = [hx(v.public_numbers.n, 256), "03", *[hx(z, 128) for z in (v.p, v.q, v.dmp1, v.dmq1, v.iqmp)]]
    got = lychdiff.run_lychee(a.lychee, "rsa_fault_%s" % a.cpu, source, data)
    # The prime p itself serves only through its table.
    want = ["signed signed"] + ["%s %s" % (f, "signed signed" if f == "p" else "refused refused") for f in fields for _ in range(3)] + ["signed signed"]
    lychdiff.compare(rep, "damaged keys", want, got, want)
    return rep.finish()


if __name__ == "__main__":
    sys.exit(main())
