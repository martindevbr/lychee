"""Differential test of std/hash and std/crypto against hashlib and Python ints.

    python tests/tools/diff_crypto.py [--seed N] [--cases N] [--cpu BITS]

--cpu hides what the processor has but for these bits of __cpu (std/prelude_threads.lych), so
that the code for older ones is tested too: 0 for none of the machine code, 9 for AES without
AVX2, 45 for AVX2 without the wide AES and BMI2.

Covers sha256/384/512, hmac, hkdf, pbkdf2, scrypt and fnv1a on every length
around the block boundaries, chacha20 and poly1305 against references written
here, and x25519, ecdh, rsa_verify, rsa_pss_verify and ecdsa_verify against Python
ints. When the `cryptography` package is installed the two AEADs are compared
with it too.

The big-number routines (__bn_*, __mont_*, __mod_*, the X25519 limbs) are
internal: a program outside std cannot call them (diff_stubs.py calls their
machine code directly). They are reached through
the public functions with inputs built to put the edge values inside them:
  - RSA moduli of known factorisation and awkward shapes (Mersenne primes,
    whose limbs are all ones, primes just below and just above a power of two,
    moduli whose top limb holds one byte or the value 1), so that Python can
    make the signature whose power must come out as one exact number;
  - ECDSA signatures where s, the nonce and the digest are chosen freely (zero,
    one, q - 1, q, all-ones words) and the key is solved for, and keys G, 2G
    and -G, which make the point sum hit the doubling and the point at infinity;
  - X25519 points 0, 1, p - 1, p, p + 1, 2^255 - 1, 2^256 - 1 and low-order points.
A wrong carry anywhere makes a valid signature fail, so each accepted case
checks every multiplication on its way.
"""
import hashlib
import hmac as pyhmac
import os
import random
import shutil
import struct

import lychdiff

PROGRAM = r'''
import "std/fs"
import "std/hash"
import "std/crypto"
''' + lychdiff.HEX_HELPERS + r'''
fn hb(b []byte) str {
	return tohex(str(b))
}

fn ub(h str) []byte {
	return bytes(unhex(h))
}

fn main() ! {
	for line in split(read_file(args()[0])?, "\n") {
		p := split(line, " ")
		c := p[0]
		if c == "h" {
			d := ub(p[1])
			println("${hb(sha256(d))} ${hb(sha384(d))} ${hb(sha512(d))} ${sha256_hex(unhex(p[1]))} ${fnv1a(unhex(p[1]))}")
		} else if c == "m" {
			k := ub(p[1])
			d := ub(p[2])
			println("${hb(hmac_sha256(k, d))} ${hb(hmac_sha384(k, d))} ${hb(hmac_sha512(k, d))}")
		} else if c == "k" {
			prk := hkdf_extract(ub(p[1]), ub(p[2]))
			println("${hb(prk)} ${hb(hkdf_expand(prk, ub(p[3]), parse_int(p[4])?))}")
		} else if c == "p" {
			println(hb(pbkdf2_sha256(ub(p[1]), ub(p[2]), parse_int(p[3])?, parse_int(p[4])?)))
		} else if c == "s" {
			println(hb(scrypt(ub(p[1]), ub(p[2]), parse_int(p[3])?, parse_int(p[4])?, parse_int(p[5])?, parse_int(p[6])?)))
		} else if c == "x" {
			println(hb(x25519(ub(p[1]), ub(p[2]))))
		} else if c == "rv" {
			n := ub(p[1])
			e := ub(p[2])
			println("${rsa_verify(n, e, p[3], ub(p[4]), ub(p[5]))} ${rsa_pss_verify(n, e, p[3], ub(p[4]), ub(p[5]))}")
		} else if c == "dh" {
			println("${hb(ecdsa_public(p[1], ub(p[2])) or [])} ${hb(ecdh(p[1], ub(p[2]), ub(p[3])) or [])}")
		} else if c == "ec" {
			println(ecdsa_verify(p[1], ub(p[2]), ub(p[3]), ub(p[4])))
		} else if c == "cc" {
			println(hb(chacha20(ub(p[1]), ub(p[2]), parse_int(p[3])?, ub(p[4]))))
		} else if c == "po" {
			println(hb(poly1305(ub(p[1]), ub(p[2]))))
		} else if c == "ae" {
			key := ub(p[2])
			nonce := ub(p[3])
			aad := ub(p[4])
			text := ub(p[5])
			sealed := make([]byte, 0)
			if p[1] == "chacha" { sealed = chacha20_poly1305_seal(key, nonce, aad, text) } else { sealed = aes_gcm_seal(key, nonce, aad, text) }
			opened := make([]byte, 0)
			if p[1] == "chacha" { opened = chacha20_poly1305_open(key, nonce, aad, sealed)? } else { opened = aes_gcm_open(key, nonce, aad, sealed)? }
			println("${hb(sealed)} ${opened == text}")
		} else if c == "ao" {
			// Opening damaged text must fail.
			ok := true
			if p[1] == "chacha" {
				chacha20_poly1305_open(ub(p[2]), ub(p[3]), ub(p[4]), ub(p[5])) catch e { ok = false }
			} else {
				aes_gcm_open(ub(p[2]), ub(p[3]), ub(p[4]), ub(p[5])) catch e { ok = false }
			}
			println(ok)
		}
	}
}
'''

M32 = 0xFFFFFFFF


def h(b):
    return bytes(b).hex()


def tf(b):
    return "true" if b else "false"


def fnv1a(data):
    x = 2166136261
    for b in data:
        x = ((x ^ b) * 16777619) & M32
    return x


def hkdf_expand(prk, info, n):
    out = b""
    t = b""
    i = 1
    while len(out) < n:
        t = pyhmac.new(prk, t + info + bytes([i]), "sha256").digest()
        out += t
        i += 1
    return out[:n]


# ---- X25519 (RFC 7748) ----
P25519 = 2**255 - 19


def x25519(k, u):
    k = bytearray(k)
    k[0] &= 248
    k[31] &= 127
    k[31] |= 64
    k = int.from_bytes(k, "little")
    u = int.from_bytes(u, "little") & (2**255 - 1)
    x1, x2, z2, x3, z3, swap = u, 1, 0, u, 1, 0
    for t in range(254, -1, -1):
        kt = (k >> t) & 1
        swap ^= kt
        if swap:
            x2, x3, z2, z3 = x3, x2, z3, z2
        swap = kt
        a = (x2 + z2) % P25519
        aa = a * a % P25519
        b = (x2 - z2) % P25519
        bb = b * b % P25519
        e = (aa - bb) % P25519
        c = (x3 + z3) % P25519
        d = (x3 - z3) % P25519
        da = d * a % P25519
        cb = c * b % P25519
        x3 = (da + cb) ** 2 % P25519
        z3 = x1 * (da - cb) ** 2 % P25519
        x2 = aa * bb % P25519
        z2 = e * (aa + 121665 * e) % P25519
    if swap:
        x2, x3, z2, z3 = x3, x2, z3, z2
    return (x2 * pow(z2, P25519 - 2, P25519) % P25519).to_bytes(32, "little")


# ---- ChaCha20 and Poly1305 (RFC 8439) ----
def chacha20(key, nonce, counter, data):
    def rotl(v, n):
        return ((v << n) & M32) | (v >> (32 - n))

    def qr(s, a, b, c, d):
        s[a] = (s[a] + s[b]) & M32
        s[d] = rotl(s[d] ^ s[a], 16)
        s[c] = (s[c] + s[d]) & M32
        s[b] = rotl(s[b] ^ s[c], 12)
        s[a] = (s[a] + s[b]) & M32
        s[d] = rotl(s[d] ^ s[a], 8)
        s[c] = (s[c] + s[d]) & M32
        s[b] = rotl(s[b] ^ s[c], 7)

    out = bytearray()
    for off in range(0, len(data), 64):
        init = [0x61707865, 0x3320646e, 0x79622d32, 0x6b206574] + list(struct.unpack("<8I", key)) + [(counter + off // 64) & M32] + list(struct.unpack("<3I", nonce))
        s = list(init)
        for _ in range(10):
            qr(s, 0, 4, 8, 12)
            qr(s, 1, 5, 9, 13)
            qr(s, 2, 6, 10, 14)
            qr(s, 3, 7, 11, 15)
            qr(s, 0, 5, 10, 15)
            qr(s, 1, 6, 11, 12)
            qr(s, 2, 7, 8, 13)
            qr(s, 3, 4, 9, 14)
        ks = struct.pack("<16I", *[(a + b) & M32 for a, b in zip(s, init)])
        out += bytes(x ^ y for x, y in zip(data[off:off + 64], ks))
    return bytes(out)


def poly1305(key, msg):
    r = int.from_bytes(key[:16], "little") & 0x0ffffffc0ffffffc0ffffffc0fffffff
    s = int.from_bytes(key[16:], "little")
    p = (1 << 130) - 5
    acc = 0
    for i in range(0, len(msg), 16):
        acc = (acc + int.from_bytes(msg[i:i + 16] + b"\x01", "little")) * r % p
    return ((acc + s) & ((1 << 128) - 1)).to_bytes(16, "little")


# ---- elliptic curves ----
CURVES = {
    "P-256": dict(
        p=0xffffffff00000001000000000000000000000000ffffffffffffffffffffffff,
        q=0xffffffff00000000ffffffffffffffffbce6faada7179e84f3b9cac2fc632551,
        b=0x5ac635d8aa3a93e7b3ebbd55769886bc651d06b0cc53b0f63bce3c3e27d2604b,
        gx=0x6b17d1f2e12c4247f8bce6e563a440f277037d812deb33a0f4a13945d898c296,
        gy=0x4fe342e2fe1a7f9b8ee7eb4a7c0f9e162bce33576b315ececbb6406837bf51f5, size=32),
    "P-384": dict(
        p=0xfffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffeffffffff0000000000000000ffffffff,
        q=0xffffffffffffffffffffffffffffffffffffffffffffffffc7634d81f4372ddf581a0db248b0a77aecec196accc52973,
        b=0xb3312fa7e23ee7e4988e056be3f82d19181d9c6efe8141120314088f5013875ac656398d8a2ed19d2a85c8edd3ec2aef,
        gx=0xaa87ca22be8b05378eb1c71ef320ad746e1d3b628ba79b9859f741e082542a385502f25dbf55296c3a545e3872760ab7,
        gy=0x3617de4a96262c6f5d9e98bf9292dc29f8f41dbd289a147ce9da3113b5f0b8c00a60b1ce1d7e819d7a431d7c90ea0e5f, size=48),
}


def ec_add(c, a, b):
    p = c["p"]
    if a is None:
        return b
    if b is None:
        return a
    if a[0] == b[0]:
        if (a[1] + b[1]) % p == 0:
            return None
        lam = (3 * a[0] * a[0] - 3) * pow(2 * a[1], -1, p) % p
    else:
        lam = (b[1] - a[1]) * pow(b[0] - a[0], -1, p) % p
    x = (lam * lam - a[0] - b[0]) % p
    return x, (lam * (a[0] - x) - a[1]) % p


def ec_mul(c, k, pt):
    acc = None
    while k:
        if k & 1:
            acc = ec_add(c, acc, pt)
        pt = ec_add(c, pt, pt)
        k >>= 1
    return acc


def on_curve(c, x, y):
    return (y * y - (x * x * x - 3 * x + c["b"])) % c["p"] == 0


def der_int(v):
    b = v.to_bytes(max(1, (v.bit_length() + 7) // 8), "big")
    if b[0] & 0x80:
        b = b"\x00" + b
    return b"\x02" + bytes([len(b)]) + b


def der_sig(r, s):
    body = der_int(r) + der_int(s)
    if len(body) < 128:
        return b"\x30" + bytes([len(body)]) + body
    return b"\x30\x81" + bytes([len(body)]) + body


def ecdsa_math(c, pub, digest, r, s):
    """The verification equation on numbers."""
    q = c["q"]
    if not (1 <= r < q and 1 <= s < q):
        return False
    d = digest[:c["size"]]
    e = int.from_bytes(d, "big")
    w = pow(s, -1, q)
    pt = ec_add(c, ec_mul(c, e * w % q, (c["gx"], c["gy"])), ec_mul(c, r * w % q, pub))
    return pt is not None and pt[0] % q == r


def ecdsa_ref(c, key, digest, sig):
    """ecdsa_verify: the signature has to be DER, with no other way of writing the numbers."""
    size = c["size"]
    if len(key) != 2 * size + 1 or key[0] != 4:
        return False
    x = int.from_bytes(key[1:size + 1], "big")
    y = int.from_bytes(key[size + 1:], "big")
    if x >= c["p"] or y >= c["p"] or not on_curve(c, x, y):
        return False
    if len(sig) < 8 or not strict_der(sig):
        return False
    at = 2
    if sig[1] >= 128:
        if sig[1] != 0x81:
            return False
        at = 3
    nums = []
    for _ in range(2):
        if at + 2 > len(sig) or sig[at] != 2:
            return False
        n = sig[at + 1]
        if n >= 128 or n == 0 or at + 2 + n > len(sig) or n > size + 1:
            return False
        nums.append(int.from_bytes(sig[at + 2:at + 2 + n], "big"))
        at += 2 + n
    if at != len(sig):
        return False
    return ecdsa_math(c, (x, y), digest, nums[0], nums[1])


def strict_der(sig):
    """True for a canonical DER signature of two positive INTEGERs."""
    try:
        if sig[0] != 0x30:
            return False
        at = 2
        ln = sig[1]
        if ln == 0x81:
            ln = sig[2]
            at = 3
            if ln < 128:
                return False
        elif ln >= 128:
            return False
        if at + ln != len(sig):
            return False
        for _ in range(2):
            if sig[at] != 2:
                return False
            n = sig[at + 1]
            v = sig[at + 2:at + 2 + n]
            if n == 0 or n >= 128 or len(v) != n or v[0] & 0x80 or (n > 1 and v[0] == 0 and not v[1] & 0x80):
                return False
            at += 2 + n
        return at == len(sig)
    except IndexError:
        return False


# ---- RSA ----
SMALL_PRIMES = [x for x in range(2, 3000) if all(x % y for y in range(2, int(x ** 0.5) + 1))]


def prime_from(start, step, rng):
    """The first prime at or after `start` (before it when step is negative), odd steps apart."""
    x = start | 1
    while not is_prime(x, rng):
        x += 2 * step
    return x


def shaped_moduli(rng):
    """(modulus, phi) pairs with a known factorisation and limbs that stress the carries."""
    out = []
    mers = {b: (1 << b) - 1 for b in (521, 607, 1279, 2203)}
    for b, m in mers.items():
        out.append((m, m - 1))
    out.append((mers[521] * mers[607], (mers[521] - 1) * (mers[607] - 1)))
    out.append((mers[607] * mers[1279], (mers[607] - 1) * (mers[1279] - 1)))
    for b in (512, 520, 1024, 1056):
        m = prime_from((1 << b) - 1, -1, rng)
        out.append((m, m - 1))
    for b in (512, 1024):
        m = prime_from((1 << (b - 1)) + 1, 1, rng)
        out.append((m, m - 1))
    # The top limb is 1, then zeros; and a top limb of a single byte.
    m = prime_from((1 << 992) + 1, 1, rng)
    out.append((m, m - 1))
    m = prime_from((0xff << 1024) + 1, 1, rng)
    out.append((m, m - 1))
    for pattern in ("ffffffff00000000" * 16, "00000000ffffffff" * 16, "80000000" * 31 + "80000001", "fffffffe" * 32):
        m = prime_from(int(pattern, 16) | (1 << 1023), 1, rng)
        out.append((m, m - 1))
    # Two primes just below 2^512: the product has a long run of ones, then of zeros.
    a = prime_from((1 << 512) - 1, -1, rng)
    b = prime_from(a - 2, -1, rng)
    out.append((a * b, (a - 1) * (b - 1)))
    return out


def is_prime(n, rng):
    if n < 2:
        return False
    for sp in SMALL_PRIMES:
        if n % sp == 0:
            return n == sp
    if pow(2, n - 1, n) != 1:
        return False
    d = n - 1
    r = 0
    while d % 2 == 0:
        d //= 2
        r += 1
    for _ in range(12):
        x = pow(rng.randrange(2, n - 1), d, n)
        if x in (1, n - 1):
            continue
        for _ in range(r - 1):
            x = x * x % n
            if x == n - 1:
                break
        else:
            return False
    return True


def rsa_key(bits, e, rng):
    def prime(nbits):
        while True:
            x = rng.getrandbits(nbits) | (3 << (nbits - 2)) | 1
            if (x - 1) % e and is_prime(x, rng):
                return x

    while True:
        p = prime(bits // 2)
        q = prime(bits - bits // 2)
        if p != q and (p * q).bit_length() == bits:
            return p * q, pow(e, -1, (p - 1) * (q - 1))


PKCS_PREFIX = {
    "sha256": "3031300d060960864801650304020105000420",
    "sha384": "3041300d060960864801650304020205000430",
    "sha512": "3051300d060960864801650304020305000440",
}


def pkcs1_em(hash_name, digest, size):
    info = bytes.fromhex(PKCS_PREFIX[hash_name]) + digest
    if size < len(info) + 11:
        return None
    return b"\x00\x01" + b"\xff" * (size - len(info) - 3) + b"\x00" + info


def mgf1(hash_name, seed, n):
    out = b""
    c = 0
    while len(out) < n:
        out += hashlib.new(hash_name, seed + c.to_bytes(4, "big")).digest()
        c += 1
    return out[:n]


def pss_em(hash_name, digest, embits, salt):
    hl = len(digest)
    emlen = (embits + 7) // 8
    if emlen < hl + len(salt) + 2:
        return None
    hh = hashlib.new(hash_name, bytes(8) + digest + salt).digest()
    db = bytes(emlen - len(salt) - hl - 2) + b"\x01" + salt
    mask = mgf1(hash_name, hh, len(db))
    masked = bytearray(x ^ y for x, y in zip(db, mask))
    masked[0] &= 0xff >> (8 * emlen - embits)
    return bytes(masked) + hh + b"\xbc"


def pss_ref(n, hash_name, digest, em_int, size):
    """EMSA-PSS-VERIFY of RFC 8017 with a salt as long as the digest."""
    embits = n.bit_length() - 1
    emlen = (embits + 7) // 8
    full = em_int.to_bytes(size, "big")
    if any(full[:size - emlen]):
        return False
    em = full[size - emlen:]
    hl = len(digest)
    if emlen < 2 * hl + 2 or em[-1] != 0xbc:
        return False
    masked = em[:emlen - hl - 1]
    hh = em[emlen - hl - 1:-1]
    top = 8 * emlen - embits
    if top and masked[0] >> (8 - top):
        return False
    db = bytearray(x ^ y for x, y in zip(masked, mgf1(hash_name, hh, len(masked))))
    if top:
        db[0] &= 0xff >> top
    ps = len(db) - hl - 1
    if any(db[:ps]) or db[ps] != 1:
        return False
    return hashlib.new(hash_name, bytes(8) + digest + bytes(db[ps + 1:])).digest() == hh


def main():
    ap = lychdiff.parser(__doc__.split("\n")[0], 4000)
    ap.add_argument("--cpu", type=int, help="hide the processor's instructions but for these bits")
    args = ap.parse_args()
    if args.cpu is not None:
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        std = os.path.join(lychdiff.WORK, "std-cpu")
        shutil.rmtree(std, ignore_errors=True)
        shutil.copytree(os.path.join(root, "std"), std)
        path = os.path.join(std, "prelude_threads.lych")
        text = open(path, encoding="utf-8").read()
        assert text.count("__cpu_crypto() | 16") == 1
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text.replace("__cpu_crypto() | 16", "(__cpu_crypto() & %d) | 16" % args.cpu))
        os.environ["LYCHEE_STD"] = std
    rng = random.Random(args.seed)
    rep = lychdiff.Report("std/hash and std/crypto")
    n = args.cases

    # Hashes: every length 0..300, the block boundaries beyond, a few large ones.
    lens = list(range(0, 301)) + [x + d for x in (320, 384, 448, 512, 640, 1024, 4096, 8192, 65536) for d in (-9, -8, -1, 0, 1, 55, 56, 63, 111, 112, 119, 120, 127)] + [100000, 1000003]
    datas = [rng.randbytes(x) for x in lens] + [bytes(x) for x in (0, 1, 55, 56, 64, 111, 112, 128)] + [b"\xff" * x for x in (1, 55, 56, 63, 64, 65, 111, 112, 119, 120, 127, 128, 129)]
    datas += [rng.randbytes(rng.randint(0, 200)) for _ in range(n)]
    want = ["%s %s %s %s %d" % (hashlib.sha256(d).hexdigest(), hashlib.sha384(d).hexdigest(), hashlib.sha512(d).hexdigest(), hashlib.sha256(d).hexdigest(), fnv1a(d)) for d in datas]
    got = lychdiff.run_lychee(args.lychee, "cr_hash", PROGRAM, ["h " + h(d) for d in datas])
    lychdiff.compare(rep, "sha256, sha384, sha512, sha256_hex, fnv1a", ["%d bytes %s" % (len(d), h(d[:24])) for d in datas], got, want)

    # HMAC: key lengths around both block sizes.
    pairs = [(rng.randbytes(k), rng.randbytes(m)) for k in list(range(0, 140)) + [200, 255, 256, 1000] for m in (0, 1, 55, 64, 111, 200)]
    pairs += [(rng.randbytes(rng.randint(0, 150)), rng.randbytes(rng.randint(0, 300))) for _ in range(n // 2)]
    want = ["%s %s %s" % tuple(pyhmac.new(k, d, a).hexdigest() for a in ("sha256", "sha384", "sha512")) for k, d in pairs]
    got = lychdiff.run_lychee(args.lychee, "cr_hmac", PROGRAM, ["m %s %s" % (h(k), h(d)) for k, d in pairs])
    lychdiff.compare(rep, "hmac_sha256, hmac_sha384, hmac_sha512", ["key %d bytes, data %d bytes" % (len(k), len(d)) for k, d in pairs], got, want)

    # HKDF, PBKDF2, scrypt.
    lines = []
    want = []
    for _ in range(n // 10):
        salt, ikm, info, ln = rng.randbytes(rng.randint(0, 80)), rng.randbytes(rng.randint(0, 80)), rng.randbytes(rng.randint(0, 80)), rng.choice([0, 1, 31, 32, 33, 64, 65, 100, 255 * 32])
        prk = pyhmac.new(salt, ikm, "sha256").digest()
        lines.append("k %s %s %s %d" % (h(salt), h(ikm), h(info), ln))
        want.append("%s %s" % (h(prk), h(hkdf_expand(prk, info, ln))))
    for _ in range(n // 20):
        pw, salt, it, ln = rng.randbytes(rng.randint(0, 100)), rng.randbytes(rng.randint(0, 100)), rng.randint(1, 20), rng.choice([1, 20, 31, 32, 33, 64, 65, 100])
        lines.append("p %s %s %d %d" % (h(pw), h(salt), it, ln))
        want.append(h(hashlib.pbkdf2_hmac("sha256", pw, salt, it, ln)))
    if hasattr(hashlib, "scrypt"):
        for _ in range(n // 100):
            pw, salt = rng.randbytes(rng.randint(0, 70)), rng.randbytes(rng.randint(0, 70))
            nn, r, p, ln = 1 << rng.randint(1, 8), rng.randint(1, 4), rng.randint(1, 3), rng.choice([1, 16, 32, 33, 64, 100])
            lines.append("s %s %s %d %d %d %d" % (h(pw), h(salt), nn, r, p, ln))
            want.append(h(hashlib.scrypt(pw, salt=salt, n=nn, r=r, p=p, dklen=ln)))
    else:
        rep.note("hashlib.scrypt is missing: scrypt was not compared")
    got = lychdiff.run_lychee(args.lychee, "cr_kdf", PROGRAM, lines)
    lychdiff.compare(rep, "hkdf, pbkdf2_sha256, scrypt", [x[:100] for x in lines], got, want)

    p = P25519
    # x25519 itself: RFC 7748 vectors, low-order and non-canonical points, random pairs.
    v1 = ("a546e36bf0527c9d3b16154b82465edd62144c0ac1fc5a18506a2244ba449ac4", "e6db6867583030db3594c1a424b15f7c726624ec26b3353b10a903a6d0ab1c4c", "c3da55379de9c6908e94ea4df28d084f32eccf03491c71f754b4075577a28552")
    v2 = ("4b66e9d4d1b4673c5ad22691957d6af5c11b6421e0ea01d42ca4169e7918ba0d", "e5210f12786811d3f4b7959d0538ae2c31dbe7106fc03c3efc4cd549c715a493", "95cbde9476e8907d7aade45cb4b873f88b595a68799fa152e6f8f7647aac7957")
    for k, u, out in (v1, v2):
        assert x25519(bytes.fromhex(k), bytes.fromhex(u)).hex() == out
    points = [0, 1, 2, 9, p - 1, p, p + 1, 2**255 - 1, 2**255, 2**256 - 1, 325606250916557431795983626356110631294008115727848805560023387167927233504, 39382357235489614581723060781553021112529911719440698176882885853963445705823]
    scalars = [bytes(32), b"\xff" * 32, b"\x01" + bytes(31), bytes(31) + b"\x80", bytes.fromhex(v1[0])]
    prs = [(s, (u % 2**256).to_bytes(32, "little")) for s in scalars for u in points] + [(rng.randbytes(32), rng.randbytes(32)) for _ in range(max(20, n // 20))]
    lines = ["x %s %s" % (h(s), h(u)) for s, u in prs]
    got = lychdiff.run_lychee(args.lychee, "cr_x25519", PROGRAM, lines)
    lychdiff.compare(rep, "x25519", lines, got, [h(x25519(s, u)) for s, u in prs])

    lines = []
    want = []
    import math
    keys = []
    for bits, e in ((1024, 65537), (1024, 3), (1025, 17), (1031, 65537), (2048, 65537), (768, 65537), (1536, 3), (521, 5)):
        m, d = rsa_key(bits, e, rng)
        keys.append((m, e, d))
    for m, phi in shaped_moduli(rng):
        es = [e for e in (3, 5, 17, 257, 65537, 2**32 + 15, 2**64 - 59) if math.gcd(e, phi) == 1]
        for e in es[:2] + es[-1:]:
            keys.append((m, e, pow(e, -1, phi)))
    for m, e, d in keys:
        bits = m.bit_length()
        size = (bits + 7) // 8
        nb = m.to_bytes(size, "big")
        eb = e.to_bytes((e.bit_length() + 7) // 8, "big")
        # Numbers at the ends of the range are never valid signatures, and must not trap.
        for sv in (0, 1, 2, m - 1, m, m + 1, (1 << (8 * size)) - 1):
            dg = rng.randbytes(32)
            lines.append("rv %s %s sha256 %s %s" % (h(nb), h(eb), h(dg), h(sv.to_bytes(size + 1, "big")[-size:] if sv < (1 << (8 * size)) else b"" + bytes(size))))
            want.append("false false")
        for _ in range(max(4, n // 300)):
            name = rng.choice(["sha256", "sha384", "sha512"])
            digest = hashlib.new(name, rng.randbytes(20)).digest()
            ems = []
            em = pkcs1_em(name, digest, size)
            if em:
                ems.append(int.from_bytes(em, "big"))
                bad = bytearray(em)
                bad[rng.randrange(len(bad))] ^= 1 << rng.randrange(8)
                ems.append(int.from_bytes(bad, "big"))
                # The forgery shape: short padding and room for garbage after the digest.
                info = bytes.fromhex(PKCS_PREFIX[name]) + digest
                ems.append(int.from_bytes(b"\x00\x01" + b"\xff" * 8 + b"\x00" + info + rng.randbytes(size - len(info) - 11), "big"))
            for salt_len in (len(digest), 0, 20, len(digest) + 1):
                pe = pss_em(name, digest, bits - 1, rng.randbytes(salt_len))
                if pe:
                    ems.append(int.from_bytes(pe, "big"))
                    if salt_len == len(digest):
                        bad = bytearray(pe)
                        bad[rng.randrange(len(bad))] ^= 1 << rng.randrange(8)
                        ems.append(int.from_bytes(bad, "big"))
            for em_int in ems:
                if em_int >= m:
                    continue
                sig_int = pow(em_int, d, m)
                for sig in {sig_int.to_bytes(size, "big"), sig_int.to_bytes(size, "big").lstrip(b"\x00")}:
                    for dg in (digest, bytes([digest[0] ^ 1]) + digest[1:]):
                        lines.append("rv %s %s %s %s %s" % (h(nb), h(eb), name, h(dg), h(sig)))
                        # RFC 8017 wants the signature as long as the modulus.
                        ok1 = len(sig) == size and pkcs1_em(name, dg, size) is not None and int.from_bytes(pkcs1_em(name, dg, size), "big") == em_int
                        ok2 = len(sig) == size and pss_ref(m, name, dg, em_int, size)
                        want.append("%s %s" % (tf(ok1), tf(ok2)))
    got = lychdiff.run_lychee(args.lychee, "cr_rsa", PROGRAM, lines)
    lychdiff.compare(rep, "rsa_verify, rsa_pss_verify", [x[-200:] for x in lines], got, want)
    assert any(w.startswith("true") for w in want) and any(w.endswith("true") for w in want)

    # ECDSA: signatures made here, special keys, numbers at the ends of the range, damaged DER.
    lines = []
    want = []
    for name, c in CURVES.items():
        size, q, g = c["size"], c["q"], (c["gx"], c["gy"])
        privs = [1, 2, 3, q - 1, q - 2] + [rng.randrange(1, q) for _ in range(max(6, n // 150))]
        p = c["p"]
        for dpriv in privs + [0, q]:
            own = ec_mul(c, dpriv, g)
            for peer in rng.sample(privs, 4) + [1, dpriv % q or 1, (q - dpriv) % q or 1]:
                x, y = ec_mul(c, peer, g)
                for bx, by in [(x, y), (x, (y + 1) % p), (y, x), (x, p - y), (x + p, y), (0, 0)]:
                    if bx >= 1 << (8 * size):
                        continue
                    good = own is not None and bx < p and on_curve(c, bx, by)
                    lines.append("dh %s %s %s" % (name, h(dpriv.to_bytes(size, "big")), h(b"\x04" + bx.to_bytes(size, "big") + by.to_bytes(size, "big"))))
                    want.append("%s %s" % (h(b"\x04" + own[0].to_bytes(size, "big") + own[1].to_bytes(size, "big")) if own else "", h(ec_mul(c, dpriv, (bx, by))[0].to_bytes(size, "big")) if good else ""))
        for dpriv in privs:
            pub = ec_mul(c, dpriv, g)
            key = b"\x04" + pub[0].to_bytes(size, "big") + pub[1].to_bytes(size, "big")
            for _ in range(4):
                dl = rng.choice([size, size, 32, 48, 64, 20])
                digest = rng.choice([rng.randbytes(dl), bytes(dl), b"\xff" * dl, (q % (1 << (8 * min(dl, size)))).to_bytes(min(dl, size), "big").rjust(dl, b"\x00")])
                e = int.from_bytes(digest[:size], "big")
                kk = rng.choice([1, 2, q - 1, rng.randrange(1, q), rng.randrange(1, q)])
                r = ec_mul(c, kk, g)[0] % q
                s = pow(kk, -1, q) * (e + r * dpriv) % q
                if r == 0 or s == 0:
                    continue
                sigs = [der_sig(r, s), der_sig(r, q - s), der_sig(s, r), der_sig(r, (s + 1) % q), der_sig((r + 1) % q, s), der_sig(0, s), der_sig(r, 0), der_sig(q, s), der_sig(r, q), der_sig(r + q, s), der_sig(r, s + q), der_sig(q - r, s), der_sig(1, 1), der_sig(q - 1, q - 1)]
                good = der_sig(r, s)
                # Damaged or unusual encodings.
                sigs += [good[:-1], good + b"\x00", b"\x31" + good[1:], good[:1] + bytes([good[1] ^ 1]) + good[2:], b"\x30\x81" + good[1:], b"\x30\x80" + good[2:], b""]
                rb, sb = r.to_bytes(size, "big"), s.to_bytes(size, "big")
                sigs += [b"\x30" + bytes([2 * size + 4]) + b"\x02" + bytes([size]) + rb + b"\x02" + bytes([size]) + sb]
                sigs += [b"\x30" + bytes([2 * size + 6]) + b"\x02" + bytes([size + 1]) + b"\x00" + rb + b"\x02" + bytes([size + 1]) + b"\x00" + sb]
                sigs += [b"\x30" + bytes([2 * size + 8]) + b"\x02" + bytes([size + 2]) + b"\x00\x00" + rb + b"\x02" + bytes([size + 2]) + b"\x00\x00" + sb]
                for sig in sigs:
                    lines.append("ec %s %s %s %s" % (name, h(key), h(digest), h(sig)))
                    want.append(tf(ecdsa_ref(c, key, digest, sig)))
            # Keys that are not points, or not well formed.
            digest = rng.randbytes(size)
            bad_keys = [key[:-1], key + b"\x00", b"\x02" + key[1:], b"\x04" + pub[0].to_bytes(size, "big") + ((pub[1] + 1) % c["p"]).to_bytes(size, "big"), b"\x04" + bytes(2 * size), b"\x04" + c["p"].to_bytes(size, "big") + pub[1].to_bytes(size, "big"), b"\x04" + pub[0].to_bytes(size, "big") + (c["p"] - pub[1]).to_bytes(size, "big")]
            kk = rng.randrange(1, q)
            r = ec_mul(c, kk, g)[0] % q
            s = pow(kk, -1, q) * (int.from_bytes(digest, "big") + r * dpriv) % q
            for bk in bad_keys:
                lines.append("ec %s %s %s %s" % (name, h(bk), h(digest), h(der_sig(r, s))))
                want.append(tf(ecdsa_ref(c, bk, digest, der_sig(r, s))))
        # s, the nonce and the digest chosen freely, the key solved for: d = (k s - e) / r.
        words = size // 4
        edge = [1, 2, 3, q - 1, q - 2, q // 2, q // 2 + 1, 2**32 - 1, 2**32, 2**64 - 1, 2**64, (1 << (8 * size - 1)) % q, int("ffffffff00000000" * (words // 2), 16) % q, int("00000000ffffffff" * (words // 2), 16) % q, (1 << (8 * size)) - 1 - q]
        top = 1 << (8 * size)
        digests = [0, 1, 2, q - 1, q, q + 1, top - 1, top - 2, q // 2, int("ffffffff00000000" * (words // 2), 16), int("00000000ffffffff" * (words // 2), 16)]
        made = 0
        for i in range(max(60, n // 8)):
            s = rng.choice(edge) if i % 3 else rng.randrange(1, q)
            kk = rng.choice(edge) if i % 4 < 2 else rng.randrange(1, q)
            ev = rng.choice(digests) if i % 5 else rng.randrange(top)
            pt = ec_mul(c, kk, g)
            r = pt[0] % q
            if r == 0:
                continue
            dpriv = (kk * s - ev) * pow(r, -1, q) % q
            if dpriv == 0:
                continue
            pub = ec_mul(c, dpriv, g)
            key = b"" + pub[0].to_bytes(size, "big") + pub[1].to_bytes(size, "big")
            digest = ev.to_bytes(size, "big")
            assert ecdsa_ref(c, key, digest, der_sig(r, s)), "construction"
            made += 1
            for sig in (der_sig(r, s), der_sig(r, rng.choice(edge)), der_sig(rng.choice(edge), s)):
                lines.append("ec %s %s %s %s" % (name, h(key), h(digest), h(sig)))
                want.append(tf(ecdsa_ref(c, key, digest, sig)))
        assert made > 40
        # The sum chosen, the key solved for: Q = (R - u1 G) / u2. An x of R from q to p - 1
        # is r + q, which chance never gives; and u1 G = -u2 Q gives the point at infinity.
        p = c["p"]
        xs = []
        for x0 in (q + 1, p - 60, rng.randrange(q, p - 60)):
            for x in range(x0, x0 + 60):
                yy = (x * x * x - 3 * x + c["b"]) % p
                y = pow(yy, (p + 1) // 4, p)
                if y * y % p == yy:
                    xs.append((x, y))
        assert len(xs) > 40
        for x, y in xs:
            u1, u2 = rng.randrange(1, q), rng.randrange(1, q)
            minus = ec_mul(c, q - u1, g)
            pub = ec_mul(c, pow(u2, -1, q), ec_add(c, (x, y), minus))
            key = b"\x04" + pub[0].to_bytes(size, "big") + pub[1].to_bytes(size, "big")
            r = x - q
            s = r * pow(u2, -1, q) % q
            digest = (u1 * s % q).to_bytes(size, "big")
            assert ecdsa_ref(c, key, digest, der_sig(r, s)), "construction with x above q"
            for sig in (der_sig(r, s), der_sig(x, s), der_sig(r + 1, s), der_sig(p - q, s), der_sig(p - q - 1, s)):
                lines.append("ec %s %s %s %s" % (name, h(key), h(digest), h(sig)))
                want.append(tf(ecdsa_ref(c, key, digest, sig)))
        for _ in range(8):
            dpriv, r, s = (rng.randrange(1, q) for _ in range(3))
            pub = ec_mul(c, dpriv, g)
            key = b"\x04" + pub[0].to_bytes(size, "big") + pub[1].to_bytes(size, "big")
            digest = (-r * dpriv % q).to_bytes(size, "big")
            lines.append("ec %s %s %s %s" % (name, h(key), h(digest), h(der_sig(r, s))))
            want.append(tf(ecdsa_ref(c, key, digest, der_sig(r, s))))
        lines.append("ec P-521 %s %s %s" % (h(key), h(digest), h(der_sig(r, s))))
        want.append("false")
    got = lychdiff.run_lychee(args.lychee, "cr_ecdsa", PROGRAM, lines)
    lychdiff.compare(rep, "ecdsa_verify", [x[:60] + " ... " + x[-150:] for x in lines], got, want)
    assert want.count("true") > 50

    # ChaCha20 and Poly1305 against the references above.
    lines = []
    want = []
    for ln in list(range(0, 200)) + [255, 256, 257, 511, 512, 513, 1000, 4096, 70000]:
        key, nonce, counter, data = rng.randbytes(32), rng.randbytes(12), rng.choice([0, 1, 2, 2**31, 2**32 - 3]), rng.randbytes(ln)
        if counter + ln // 64 + 1 > 2**32:
            counter = 1
        lines.append("cc %s %s %d %s" % (h(key), h(nonce), counter, h(data)))
        want.append(h(chacha20(key, nonce, counter, data)))
    polys = [(rng.randbytes(32), rng.randbytes(ln)) for ln in list(range(0, 130)) + [255, 256, 257, 1000, 4097]]
    # Keys and blocks that push every limb to its limit.
    for key in (b"\xff" * 32, bytes(32), b"\xff" * 16 + bytes(16), bytes(16) + b"\xff" * 16, bytes.fromhex("ffffff0ffcffff0ffcffff0ffcffff0f") + b"\xff" * 16, b"\x01" + bytes(31), b"\x02" + bytes(15) + b"\xff" * 16):
        for msg in (b"\xff" * 16, b"\xff" * 32, b"\xff" * 48, b"\xff" * 15, b"\xff" * 17, b"\xfb" + b"\xff" * 15, b"\xfa" + b"\xff" * 15 + b"\xfb" + b"\xff" * 15, bytes(16), bytes(64), b"\xff" * 160, b"\xfb" + b"\xff" * 15 + b"\x03" + bytes(15)):
            polys.append((key, msg))
    polys += [(rng.randbytes(32), rng.randbytes(rng.randint(0, 80))) for _ in range(n)]
    for key, msg in polys:
        lines.append("po %s %s" % (h(key), h(msg)))
        want.append(h(poly1305(key, msg)))
    got = lychdiff.run_lychee(args.lychee, "cr_chacha", PROGRAM, lines)
    lychdiff.compare(rep, "chacha20, poly1305", [x[:200] for x in lines], got, want)

    # The two AEADs against the cryptography package, when it is there.
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM, ChaCha20Poly1305
    except ImportError:
        rep.note("the cryptography package is not installed: chacha20_poly1305 and aes_gcm were not compared")
        rep.finish()
    lines = []
    want = []
    for ln in list(range(0, 100)) + [127, 128, 129, 255, 256, 257, 447, 448, 449, 511, 512, 513, 767, 959, 960, 961, 1000, 1471, 1472, 1473, 4096, 16385, 65537] + [rng.randint(300, 5000) for _ in range(n // 20)] + [rng.randint(0, 300) for _ in range(n // 10)]:
        for kind in ("chacha", "aes128", "aes256"):
            key = rng.randbytes(16 if kind == "aes128" else 32)
            nonce, aad, text = rng.randbytes(12), rng.randbytes(rng.choice([0, 1, 13, 16, 17, 32, 100])), rng.randbytes(ln)
            if rng.random() < 0.05:
                key, nonce = rng.choice([bytes(len(key)), b"\xff" * len(key)]), rng.choice([bytes(12), b"\xff" * 12])
            aead = ChaCha20Poly1305(key) if kind == "chacha" else AESGCM(key)
            sealed = aead.encrypt(nonce, text, aad)
            lines.append("ae %s %s %s %s %s" % (kind, h(key), h(nonce), h(aad), h(text)))
            want.append("%s true" % h(sealed))
            bad = bytearray(sealed)
            bad[rng.randrange(len(bad))] ^= 1 << rng.randrange(8)
            lines.append("ao %s %s %s %s %s" % (kind, h(key), h(nonce), h(aad), h(bad)))
            want.append("false")
            lines.append("ao %s %s %s %s %s" % (kind, h(key), h(nonce), h(aad), h(sealed[:rng.randint(0, 15)])))
            want.append("false")
    got = lychdiff.run_lychee(args.lychee, "cr_aead", PROGRAM, lines)
    lychdiff.compare(rep, "chacha20_poly1305, aes_gcm", [x[:200] for x in lines], got, want)
    rep.finish()


if __name__ == "__main__":
    main()
