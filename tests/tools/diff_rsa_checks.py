"""RSA of std/crypto as a whole, against Python ints and the `cryptography` package (OpenSSL).

    python tests/tools/diff_rsa_checks.py [--seed N] [--cases N] [--cpu BITS]
    python tests/tools/diff_rsa_checks.py --planted          every error of `PLANTED` is seen
    LYCHDIFF_ARM=1 python3 tests/tools/diff_rsa_checks.py --few --cases 300     for ARM64 (lychdiff.py)

--cpu hides what the processor has, as in diff_crypto.py: 127 hides mulx, adcx and adox, so that
the plain path of the products is tested.

- Powers: s^e mod n and m^d mod n by the internal functions (a copy of std/ makes them public), for
  moduli of 512 to 8192 bits, also lengths that are no multiple of 64 or 512 bits, with s at the
  ends of its range and made of extreme words, and e from 1 to 2^64 - 1.
- Signatures that `cryptography` made, with exponents 3 and 65537: all are accepted, and the same
  with any one bit of the signature or the digest changed is refused, every bit in turn.
- Paddings made wrong in every way that is listed in `paddings`, and signed with the key: refused,
  and `cryptography` refuses them as well.
- Signatures of another length, or not below n: refused.
- Signatures that Lychee made, both kinds, checked by `cryptography`.
"""
import hashlib
import os
import random
import shutil
import subprocess
import sys

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.asymmetric.utils import Prehashed

import lychdiff
from diff_crypto import PKCS_PREFIX, mgf1, pkcs1_em, pss_em, rsa_key

PROGRAM = r'''
import "std/fs"
import "std/crypto"
import "std/encoding"

fn ub(h str) []byte { return hex_decode(h) or [] }

// One digit a check, to keep millions of lines short.
fn both(n []byte, e []byte, hash str, d []byte, sig []byte) int {
	return int(rsa_verify(n, e, hash, d, sig)) + 2 * int(rsa_pss_verify(n, e, hash, d, sig))
}

fn main() ! {
	key := RsaKey{}
	for line in split(read_file(args()[0])?, "\n") {
		p := split(line, " ")
		if p[0] == "o" { println(hex_encode(rsa_open_raw(ub(p[1]), ub(p[2]), ub(p[3])))) }
		if p[0] == "v" { println(both(ub(p[1]), ub(p[2]), p[3], ub(p[4]), ub(p[5]))) }
		if p[0] == "f" {
			// Every bit of the signature and of the digest: how many were accepted, of how many.
			n := ub(p[1])
			e := ub(p[2])
			d := ub(p[4])
			sig := ub(p[5])
			first := both(n, e, p[3], d, sig)
			taken := 0
			count := 0
			for b in [sig, d] {
				for i in 0..8 * len(b) {
					b[i / 8] = byte(b[i / 8] ^ (1 << (i % 8)))
					taken += both(n, e, p[3], d, sig)
					count += 1
					b[i / 8] = byte(b[i / 8] ^ (1 << (i % 8)))
				}
			}
			println("${first} ${taken} ${count} ${both(n, e, p[3], d, sig)}")
		}
		if p[0] == "k" {
			x := map(p[1..], ub)
			key = rsa_key(RsaKey{n: x[0], e: x[1], p: x[2], q: x[3], dp: x[4], dq: x[5], qi: x[6]})?
			println("key")
		}
		if p[0] == "d" { println(hex_encode(rsa_private_raw(key, ub(p[1])))) }
		if p[0] == "s" { println("${hex_encode(rsa_sign(key, p[1], ub(p[2]))?)} ${hex_encode(rsa_pss_sign(key, p[1], ub(p[2]))?)}") }
	}
}
'''
RAW = '''
fn rsa_open_raw(n []byte, e []byte, s []byte) []byte { return __rsa_open(n, e, s) or [] }

fn rsa_private_raw(key RsaKey, m []byte) []byte { return __rsa_private(key, m) }
'''
# File, text, what stands there instead.
PLANTED = [
    ("crypto_rsa", "	if !__bn_less(s, nn) { return none }\n", "	if __bn_less(nn, s) { return none }\n"),
    ("crypto_rsa", " || len(sig) != size", ""),
    ("crypto_rsa", "if i == 0 { by = s }", ""),
    ("crypto_rsa", "if ee[0] & 1 == 0 || ee[0] == 1 {", "if ee[0] & 1 == 0 {"),
    ("crypto_rsa", "if ee[0] & 1 == 0 || ee[0] == 1 {", "if ee[0] == 1 {"),
    ("crypto_rsa", " || n[k - 1] >= 0", ""),
    ("crypto_rsa", "k % 8 == 0 && ", ""),
    ("crypto_rsa", "	__st(c, __ld(c) + 1)\n", ""),
    ("crypto_rsa", "	__fill(t, k * 8, 0)\n", "	__fill(t, k * 8, 1)\n"),
    ("crypto_rsa", "	return __cr_same(em, want)", "	return __cr_same(em[len(em) - len(info)..], info)"),
    ("crypto_rsa", "	return __cr_same(em, want)", "	return __cr_same(em[1..], want[1..]) || em[1] == 2"),
    ("crypto_rsa", " || em[emlen - 1] != 0xbc", ""),
    ("crypto_rsa", "	if top > 0 && (db[0] >> (8 - top)) != 0 { return false }\n", ""),
    ("crypto_rsa", "		if db[i] != 0 { return false }\n", ""),
    ("crypto_rsa", "	if db[ps] != 1 { return false }\n", ""),
    ("crypto_rsa", "	return __cr_same(__hash_by(hash, m), h)", "	return true"),
    ("crypto_rsa_sign", "		if k + i < len(x) { high[i] = x[k + i] }\n", ""),
    ("crypto_rsa_sign", "	__rsa_mul(__wp(high), __wp(high), __m_rr(m), m)\n	__rsa_mul(__wp(high)", "	__rsa_mul(__wp(high)"),
    ("crypto_rsa_sign", "	w := 16 * k - 1\n", "	w := 16 * k - 2\n"),
    ("crypto_rsa_sign", "((j ^ digit) - 1) >> 63", "((j ^ digit) - 2) >> 63"),
]
HASHES = {"sha256": hashes.SHA256(), "sha384": hashes.SHA384(), "sha512": hashes.SHA512()}


def library(cpu, planted=None):
    root = lychdiff.ROOT
    std = os.path.join(lychdiff.WORK, "std-rsa-%s" % cpu)
    shutil.rmtree(std, ignore_errors=True)
    shutil.copytree(os.path.join(root, "std"), std)
    with open(os.path.join(std, "crypto_rsa.lych"), "a", encoding="utf-8", newline="\n") as f:
        f.write(RAW)
    if planted:
        path = os.path.join(std, planted[0] + ".lych")
        text = open(path, encoding="utf-8").read()
        assert text.count(planted[1]) == 1, planted
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text.replace(planted[1], planted[2]))
    if cpu is not None:
        path = os.path.join(std, "prelude_threads.lych")
        text = open(path, encoding="utf-8").read()
        assert text.count("__cpu_crypto() | 16") == 1
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text.replace("__cpu_crypto() | 16", "(__cpu_crypto() & %d) | 16" % cpu))
    os.environ["LYCHEE_STD"] = std


def raw(v, size=None):
    return v.to_bytes(size or (v.bit_length() + 7) // 8 or 1, "big").hex()


def extreme(rng, bits):
    """A number below 2^bits of words that make carries run."""
    v = 0
    for _ in range(bits // 64 + 1):
        v = v << 64 | rng.choice([0, 1, (1 << 64) - 1, (1 << 64) - 2, 1 << 63, (1 << 63) - 1, 0xFFFFFFFF, rng.getrandbits(64)])
    return v % (1 << bits)


def below(rng, n):
    bits = n.bit_length()
    return rng.choice([lambda: rng.randrange(n), lambda: extreme(rng, bits) % n, lambda: rng.choice([0, 1, 2, n - 1, n - 2, n >> 1, (1 << bits) - n, 1 << (bits - 2)]), lambda: n - 1 - rng.getrandbits(rng.randrange(1, bits - 1)), lambda: rng.getrandbits(rng.randrange(1, bits - 1))])() % n


def powers(rng, count):
    lines, want = [], []
    for i in range(count):
        bits = rng.choice([512, 1024, 1536, 2048, 2048, 2048, 3072, 4096, 8192, 520, 1025, 2040, 2047, 2049, 2056, 2560, 2624, 3000, 3071, 4088, 1984])
        n = (rng.getrandbits(bits) if rng.randrange(2) else extreme(rng, bits)) | 1 << (bits - 1) | 1
        e = rng.choice([65537, 65537, 65537, 3, 3, 1, 2, 4, 5, 17, 257, 65536, 2**32 + 1, 2**63, 2**64 - 1, rng.getrandbits(64) | 1, rng.getrandbits(20) + 1])
        s = below(rng, n)
        size = (bits + 7) // 8
        if rng.randrange(20) == 0:
            # Not below n: none.
            s = rng.choice([n, n + 1, n | (1 << 8 * size) - 1, n + rng.getrandbits(60)]) % (1 << 8 * size)
        lines.append("o %s%s %s %s" % (rng.choice(["", "", "00", "0000"]), raw(n), raw(e), raw(s, size)))
        want.append(raw(pow(s, e, n), size) if s < n else "")
    return lines, want


def made(bits, e):
    k = rsa.generate_private_key(e, bits)
    return k, k.private_numbers()


def paddings(name, digest, size, rng, step):
    """(name, encoded message) of paddings that are wrong, each in one way; one byte of `step` is damaged alone."""
    info = bytes.fromhex(PKCS_PREFIX[name]) + digest
    good = pkcs1_em(name, digest, size)
    out = []

    def one(what, head, body):
        out.append(("PKCS #1: " + what, head + b"\xff" * (size - len(head) - len(body)) + body))
    one("block type 2", b"\x00\x02", b"\x00" + info)
    one("block type 0", b"\x00\x00", b"\x00" + info)
    one("no zero in front of the hash", b"\x00\x01", info)
    one("two zeros in front of the hash", b"\x00\x01", b"\x00\x00" + info)
    for pad in (0, 1, 7, 8, 9, 100):
        rest = size - 3 - pad - len(info)
        out.append(("PKCS #1: %d bytes of padding and garbage at the end" % pad, b"\x00\x01" + b"\xff" * pad + b"\x00" + info + rng.randbytes(rest)))
        out.append(("PKCS #1: %d bytes of padding and zeros at the end" % pad, b"\x00\x01" + b"\xff" * pad + b"\x00" + info + bytes(rest)))
        out.append(("PKCS #1: %d bytes of padding and garbage in front of the hash" % pad, b"\x00\x01" + b"\xff" * pad + b"\x00" + rng.randbytes(rest) + info))
    # Without the NULL of the parameters, with garbage in their place, other lengths in the DER.
    hl = len(digest)
    assert info == bytes([0x30, 17 + hl, 0x30, 13]) + info[4:15] + b"\x05\x00\x04" + bytes([hl]) + digest
    alg = info[4:15]
    one("no parameters", b"\x00\x01", b"\x00" + bytes([0x30, 15 + hl, 0x30, 11]) + alg + bytes([4, hl]) + digest)
    one("other parameters", b"\x00\x01", b"\x00" + bytes([0x30, 21 + hl, 0x30, 17]) + alg + b"\x04\x04abcd" + bytes([4, hl]) + digest)
    one("a length in two bytes", b"\x00\x01", b"\x00" + bytes([0x30, 0x81, 17 + hl]) + info[2:])
    one("the length without an end", b"\x00\x01", b"\x00" + bytes([0x30, 0x80]) + info[2:] + b"\x00\x00")
    one("the digest alone", b"\x00\x01", b"\x00" + digest)
    one("the digest one byte shorter", b"\x00\x01", b"\x00" + info[:-1])
    one("one byte after the digest", b"\x00\x01", b"\x00" + info + b"\x00")
    for other in PKCS_PREFIX:
        if other != name:
            one("the name of " + other, b"\x00\x01", b"\x00" + bytes.fromhex(PKCS_PREFIX[other]) + digest)
    for i in range(rng.randrange(step) or 1, size, step):
        bad = bytearray(good)
        bad[i] ^= 1 << rng.randrange(8)
        out.append(("PKCS #1: byte %d" % i, bytes(bad)))
    # PSS, with the highest bit of n set: the encoded message has 8 size - 1 bits.
    for salt in (0, 1, hl - 1, hl + 1, size - hl - 2):
        out.append(("PSS: a salt of %d bytes" % salt, pss_em(name, digest, 8 * size - 1, rng.randbytes(salt))))

    def pss(change, tail=b"\xbc", eight=bytes(8), dg=digest, mask_by=name):
        salt = rng.randbytes(hl)
        hh = hashlib.new(name, eight + dg + salt).digest()
        db = bytearray(bytes(size - 2 * hl - 2) + b"\x01" + salt)
        change(db)
        masked = bytearray(x ^ y for x, y in zip(db, mgf1(mask_by, hh, len(db))))
        masked[0] &= 127
        return bytes(masked) + hh + tail
    same = lambda db: None
    ps = size - 2 * hl - 2
    out.append(("PSS: another last byte", pss(same, b"\xcc")))
    out.append(("PSS: another prefix", pss(same, eight=bytes(7) + b"\x01")))
    out.append(("PSS: another digest", pss(same, dg=bytes(hl))))
    for other in PKCS_PREFIX:
        if other != name:
            out.append(("PSS: mask by " + other, pss(same, mask_by=other)))
    for i in [ps, *range(rng.randrange(step), ps, step)]:
        bit = rng.randrange(8)
        if i == 0:
            bit = rng.randrange(7)  # the highest one is cut off

        def change(db):
            db[i] ^= 1 << bit
        out.append(("PSS: byte %d of the zeros and the one" % i, pss(change)))
    top = bytearray(pss_em(name, digest, 8 * size - 1, rng.randbytes(hl)))
    top[0] |= 128
    out.append(("PSS: the highest bit", bytes(top)))
    return out


def private(v, m):
    """m^d mod n by the primes."""
    a, b = pow(m, v.dmp1, v.p), pow(m, v.dmq1, v.q)
    return b + (a - b) * v.iqmp % v.p * v.q


def refuses(pub, sig, digest, name):
    alg = Prehashed(HASHES[name])
    for pad in (padding.PKCS1v15(), padding.PSS(padding.MGF1(HASHES[name]), len(digest))):
        try:
            pub.verify(sig, digest, pad, alg)
            return False
        except InvalidSignature:
            pass
    return True


def main():
    ap = lychdiff.parser(__doc__.split("\n")[0], 20000)
    ap.add_argument("--cpu", type=int, help="hide the processor's instructions but for these bits")
    ap.add_argument("--planted", action="store_true")
    ap.add_argument("--plant", type=int, help="the error of this number (--planted does all, one after the other)")
    ap.add_argument("--few", action="store_true", help="2048 bits only, and no signature with each bit changed: for a simulator")
    a = ap.parse_args()
    if a.planted:
        unseen = 0
        for i, (name, text, instead) in enumerate(PLANTED):
            r = subprocess.run([sys.executable, os.path.abspath(__file__), "--plant", str(i), "--cases", "1000", "--lychee", a.lychee], capture_output=True, text=True)
            out = (r.stdout + r.stderr).strip().split("\n")
            print("%s  %s: %r -> %r: %s" % ("seen" if r.returncode else "NOT SEEN", name, text.strip(), instead.strip(), out[-1][:100]), flush=True)
            unseen += r.returncode == 0
        return unseen > 0
    few = a.few or a.plant is not None
    library(a.cpu, None if a.plant is None else PLANTED[a.plant])
    rng = random.Random(a.seed)
    rep = lychdiff.Report("RSA, " + ("all instructions" if a.cpu is None else "bits %d of the processor" % a.cpu))

    def run(what, lines, want):
        got = lychdiff.run_lychee(a.lychee, "rsa_checks_%s" % a.cpu, PROGRAM, lines)
        lychdiff.compare(rep, what, [x[:60] + " ... " + x[-60:] for x in lines], got, want)

    left = a.cases
    while left > 0:
        run("s^e mod n", *powers(rng, min(left, 20000)))
        left -= 20000

    sizes = (2048,) if few else (2048, 3072, 4096)
    keys = [(bits, e) + made(bits, e) for bits in sizes for e in (3, 65537)]
    lines, want, flips = [], [], [[], []]
    refused = 0
    for bits, e, k, v in keys:
        n, d = v.public_numbers.n, v.d
        size = bits // 8
        head = "%s %s" % (raw(n), raw(e))
        pub = k.public_key()
        for name, alg in HASHES.items():
            pss = padding.PSS(padding.MGF1(alg), alg.digest_size)
            for i in range(max(4, a.cases // 500)):
                dg = hashlib.new(name, rng.randbytes(8)).digest()
                sigs = [k.sign(dg, padding.PKCS1v15(), Prehashed(alg)), k.sign(dg, pss, Prehashed(alg))]
                for kind, sig in enumerate(sigs):
                    lines.append("v %s %s %s %s" % (head, name, dg.hex(), sig.hex()))
                    want.append(str(kind + 1))
                    if i:
                        continue
                    if bits < 4096 or a.cases >= 20000:
                        flips[0].append("f" + lines[-1][1:])
                        flips[1].append("%d 0 %d %d" % (kind + 1, 8 * (size + len(dg)), kind + 1))
                    # Other lengths, and s plus n where it fits.
                    s = int.from_bytes(sig, "big")
                    others = [b"\x00" + sig, sig + b"\x00", sig[:-1], sig[1:], b"", sig + sig, bytes(size), b"\xff" * size, bytes.fromhex(raw(n, size)), bytes.fromhex(raw(n - 1, size)), bytes.fromhex(raw(n - s, size)), bytes.fromhex(raw(1, size)), bytes.fromhex(raw(s + n))]
                    if s + n < 1 << bits:
                        others.append(bytes.fromhex(raw(s + n, size)))
                    for o in others:
                        lines.append("v %s %s %s %s" % (head, name, dg.hex(), o.hex()))
                        want.append("0")
            dg = hashlib.new(name, rng.randbytes(8)).digest()
            step = 1 if bits == 2048 and name == "sha256" else 37
            for what, em in paddings(name, dg, size, rng, step):
                assert len(em) == size, what
                m = int.from_bytes(em, "big")
                if m >= n:
                    continue
                s = private(v, m).to_bytes(size, "big")
                assert refuses(pub, s, dg, name), "cryptography accepts " + what
                refused += 1
                lines.append("v %s %s %s %s" % (head, name, dg.hex(), s.hex()))
                want.append("0")
    run("signatures of `cryptography`, and wrong ones", lines, want)
    if not a.few:
        run("every bit of the signature and the digest changed", *flips)

    # The private power, and signatures made here.
    lines, want, sign = [], [], []
    more = []
    for bits in (2048, 2064, 3072, 3088, 4080)[:2 if few else 5]:
        n, d = rsa_key(bits, 65537, rng)
        more.append((n, d))
    for item in keys + more:
        if len(item) == 4:
            bits, e, k, v = item
            n, d, p, q = v.public_numbers.n, v.d, v.p, v.q
        else:
            n, d = item
            e, k = 65537, None
            p, q = rsa.rsa_recover_prime_factors(n, e, d)
            bits = n.bit_length()
        half = bits // 16
        size = bits // 8
        lines.append("k %s %s %s" % (raw(n), raw(e), " ".join(raw(x, half) for x in (p, q, d % (p - 1), d % (q - 1), pow(q, -1, p)))))
        want.append("key")
        for _ in range(max(10, a.cases // 100)):
            m = rng.choice([below(rng, n), below(rng, n), below(rng, p) * rng.choice([1, q]), below(rng, q) + q, p, q]) % n
            lines.append("d " + raw(m, size))
            want.append(raw(pow(m, d, n), size))
    run("m^d mod n by the primes", lines, want)
    lines, checks = [], []
    for bits, e, k, v in keys:
        half = bits // 16
        lines.append("k %s %s %s" % (raw(v.public_numbers.n), raw(e), " ".join(raw(x, half) for x in (v.p, v.q, v.dmp1, v.dmq1, v.iqmp))))
        checks.append(None)
        for name, alg in HASHES.items():
            for _ in range(20):
                dg = hashlib.new(name, rng.randbytes(8)).digest()
                lines.append("s %s %s" % (name, dg.hex()))
                checks.append((k.public_key(), alg, dg))
    got = lychdiff.run_lychee(a.lychee, "rsa_checks_%s" % a.cpu, PROGRAM, lines)
    good = 0
    assert len(got) == len(checks)
    for line, c in zip(got, checks):
        if c:
            pub, alg, dg = c
            old, pss = map(bytes.fromhex, line.split())
            pub.verify(old, dg, padding.PKCS1v15(), Prehashed(alg))
            pub.verify(pss, dg, padding.PSS(padding.MGF1(alg), len(dg)), Prehashed(alg))
            good += 2
    rep.note("%d wrong paddings; %d signatures made here pass `cryptography`" % (refused, good))
    return rep.finish()


if __name__ == "__main__":
    sys.exit(main())
