"""Differential test of the number routines in compiler/x64/crypto_code.lych against Python ints.

    python tests/tools/diff_stubs.py [--seed N] [--cases N]        (Windows, x86-64)

Runs the machine code itself (mont_mul, mod_add, mod_sub, x25519, sha512, the three of Poly1305, the steps
on P-256 and the base point of X25519) with ctypes, so the
operands can be anything, which the public functions of std/crypto do not allow. Half of them
have limbs of all zeros, all ones and the like, where carries go wrong. Also checks that no
callee-saved register changes and that nothing is written past the result.
"""
import argparse
import ctypes
import hashlib
import pathlib
import random
import re
import sys

from diff_crypto import CURVES, P25519, ec_add, ec_mul, x25519

M64 = (1 << 64) - 1
GUARD = 0x5AA5C33C5AA5C33C
SRC = (pathlib.Path(__file__).parents[2] / "compiler" / "x64" / "crypto_code.lych").read_text(encoding="utf-8")


def code_of(name):
    return bytes.fromhex(re.search(r'^const XC_%s = "([0-9a-f\n]+)"' % name.upper(), SRC, re.M).group(1))


# f(regs): regs = [address, 4 arguments, 8 values for rbx rsi rdi rbp r12-r15]; calls the
# routine with them and stores the registers back after it.
CALLER = bytes.fromhex(
    "53565755415441554156415751"  # push rbx rsi rdi rbp r12-r15 rcx
    "488b5928488b7130488b7938488b69404c8b61484c8b69504c8b71584c8b7960"
    "488b01488b51104c8b41184c8b4920488b4908ffd0"
    "59488959284889713048897938488969404c8961484c8969504c8971584c897960"
    "415f415e415d415c5d5f5e5bc3")


def load():
    k = ctypes.WinDLL("kernel32")
    k.VirtualAlloc.restype = ctypes.c_void_p
    k.VirtualAlloc.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32, ctypes.c_uint32]
    base = k.VirtualAlloc(None, 1 << 17, 0x3000, 0x40)
    at = {}
    pos = 0
    for n in ("caller", "mont_mul", "mod_add", "mod_sub", "x25519", "x25519_adx", "x25519_base", "fe_mul", "fe_add", "fe_sub", "p256_double", "p256_add", "p256_base", "sha512", "poly1305", "poly1305_wide", "chacha20", "chacha20_poly1305"):
        code = CALLER if n == "caller" else code_of(n)
        ctypes.memmove(base + pos, code, len(code))
        at[n] = base + pos
        pos += (len(code) + 63) & ~63
    call = ctypes.CFUNCTYPE(None, ctypes.c_void_p)(at["caller"])

    def run(name, *args):
        keep = [random.getrandbits(64) for _ in range(8)]
        regs = (ctypes.c_uint64 * 13)(at[name], *(list(args) + [0] * (4 - len(args))), *keep)
        call(ctypes.addressof(regs))
        assert list(regs[5:]) == keep, name + " changed a callee-saved register"
    return run


def words(v, k):
    return [(v >> (64 * i)) & M64 for i in range(k)]


def num(ws):
    return sum(w << (64 * i) for i, w in enumerate(ws))


def operand(rng, k, n):
    """A number below n: random, near the ends, or of extreme limbs."""
    c = rng.randrange(8)
    if c < 3:
        return rng.randrange(n)
    if c == 3:
        return rng.choice([0, 1, 2, n - 1, n - 2, n >> 1, (n >> 1) + 1, (1 << (64 * k)) % n, (1 << (64 * k)) - 1 - n if 2 * n > 1 << (64 * k) else 3]) % n
    if c == 4:
        return (n - rng.getrandbits(rng.choice([8, 64, 65, 128]))) % n
    return num([rng.choice([0, 1, M64, M64 - 1, 1 << 63, (1 << 63) - 1, 0xFFFFFFFF, M64 ^ 0xFFFFFFFF, rng.getrandbits(64)]) for _ in range(k)]) % n


def edge25519(rng):
    """Any 256 bits may stand for a number modulo 2^255 - 19: those at the ends above all."""
    return rng.choice([rng.getrandbits(256), rng.randrange(80), (1 << 256) - 1 - rng.randrange(80), P25519 + rng.randrange(-40, 40), 2 * P25519 + rng.randrange(-40, 38), num([rng.choice([0, 1, M64, M64 - 37, M64 - 38]) for _ in range(4)])])


def base_table():
    """The table of std/crypto_x25519, made here with plain fractions."""
    p, d = P25519, -121665 * pow(121666, -1, P25519) % P25519

    def add(a, b):
        t = d * a[0] * b[0] * a[1] * b[1]
        return (a[0] * b[1] + a[1] * b[0]) * pow(1 + t, -1, p) % p, (a[1] * b[1] + a[0] * b[0]) * pow(1 - t, -1, p) % p
    y = 4 * pow(5, -1, p) % p
    x = pow((y * y - 1) * pow(d * y * y + 1, -1, p), (p + 3) // 8, p)
    if (x * x * (d * y * y + 1) - (y * y - 1)) % p:
        x = x * pow(2, (p - 1) // 4, p) % p
    base = (min(x, p - x) if min(x, p - x) % 2 == 0 else max(x, p - x), y)
    out = []
    for _ in range(32):
        q = base
        for _ in range(8):
            for v in (q[1] + q[0], q[1] - q[0], 2 * d * q[0] * q[1]):
                out += words(v % p, 4)
            last, q = q, add(q, base)
        base = last
        for _ in range(5):
            base = add(base, base)
    return (ctypes.c_uint64 * len(out))(*out)


def more_curves(rng, run, check, cases):
    count = 0
    for _ in range(cases * 20):
        a, b = edge25519(rng), edge25519(rng)
        name, want = rng.choice([("fe_mul", a * b), ("fe_add", a + b), ("fe_sub", a - b)])
        x, y = (ctypes.c_uint64 * 4)(*words(a, 4)), (ctypes.c_uint64 * 4)(*words(b, 4))
        o = rng.choice([x, y, (ctypes.c_uint64 * 5)(*([GUARD] * 5))])
        run(name, *[ctypes.addressof(z) for z in (o, x, y)])
        check("%s %x %x" % (name, a, b), num(o[:4]) % P25519, want % P25519)
        assert len(o) == 4 or o[4] == GUARD
        count += 1
    table = base_table()
    for i in range(cases):
        # Digits from -8 to 8: all alike, those of a scalar, or any at all.
        e = [rng.choice([-8, 8, 0, 7, -1, 1])] * 64 if i % 3 == 0 else [rng.randrange(-8, 9) for _ in range(64)]
        n = sum(v << (4 * j) for j, v in enumerate(e))
        e = (ctypes.c_int8 * 64)(*e)
        out = (ctypes.c_uint64 * 5)(*([GUARD] * 5))
        run("x25519_base", ctypes.addressof(out), ctypes.addressof(e), ctypes.addressof(table))
        order = (1 << 252) + 27742317777372353535851937790883648493
        want = ladder_any(n % order) if n % order else 0
        check("x25519_base %s" % n, num(out[:4]), want)
        assert out[4] == GUARD
        count += 1
    c = CURVES["P-256"]
    p, q, g = c["p"], c["q"], (c["gx"], c["gy"])
    one = (1 << 256) % p

    def jacobian(pt):
        z = rng.choice([1, p - 1, rng.randrange(1, p), rng.randrange(1, p)])
        return (ctypes.c_uint64 * 13)(*[w for v in (pt[0] * z * z, pt[1] * z ** 3, z) for w in words(v * one % p, 4)], GUARD)

    def affine(o):
        x, y, z = (num(o[4 * i:4 * i + 4]) for i in range(3))
        assert max(x, y, z) < p and o[12] == GUARD
        x, y, z = (v * pow(one, -1, p) % p for v in (x, y, z))
        if z == 0:
            return None
        i = pow(z, -1, p)
        return x * i * i % p, y * i ** 3 % p

    def same(what, got, want):
        check(what, got[0] << 256 | got[1] if got else 0, want[0] << 256 | want[1] if want else 0)

    points = [ec_mul(c, k, g) for k in [1, 2, 3, q - 1, q - 2] + [rng.randrange(1, q) for _ in range(40)]]
    for _ in range(cases * 4):
        u, v = rng.choice(points), rng.choice(points)
        a, b = jacobian(u), jacobian(v)
        o = rng.choice([a, (ctypes.c_uint64 * 13)(*([GUARD] * 13))])
        if rng.randrange(2):
            n = rng.choice([1, 1, 2, 5, 40])
            run("p256_double", ctypes.addressof(o), ctypes.addressof(a), n)
            same("p256_double %d times" % n, affine(o), ec_mul(c, 1 << n, u))
        else:
            neg = rng.randrange(2)
            before = list(o)
            run("p256_add", ctypes.addressof(o), ctypes.addressof(a), ctypes.addressof(b), neg)
            if u[0] == v[0]:
                assert list(o) == before, "p256_add of points with the same x wrote something"
            else:
                same("p256_add", affine(o), ec_add(c, u, (v[0], (p - v[1]) % p if neg else v[1])))
        count += 1
    table = []
    base = g
    for _ in range(64):
        pt = None
        for _ in range(15):
            pt = ec_add(c, pt, base)
            table += [w for v in pt for w in words(v * one % p, 4)]
        base = ec_add(c, pt, base)
    table = (ctypes.c_uint64 * len(table))(*table)
    b = (ctypes.c_uint64 * 4)(*words(c["b"] * one % p, 4))
    for i in range(cases):
        k = rng.choice([rng.randrange(q), rng.randrange(q), rng.randrange(20), q - 1 - rng.randrange(20), (1 << 256) - 1 - rng.getrandbits(8), num([rng.choice([0, M64, 0x1111111111111111, 1 << 60]) for _ in range(4)])])
        s = (ctypes.c_uint64 * 4)(*words(k, 4))
        o = (ctypes.c_uint64 * 13)(*([GUARD] * 13))
        run("p256_base", ctypes.addressof(o), ctypes.addressof(s), ctypes.addressof(table), ctypes.addressof(b))
        x, y, z = (num(o[4 * j:4 * j + 4]) for j in range(3))
        assert max(x, y, z) < p and o[12] == GUARD
        i = pow(z, -1, p) if z else 0
        same("p256_base %x" % k, (x * i % p, y * i % p) if z else None, ec_mul(c, k % q, g))
        count += 1
    return count


def ladder_any(n):
    """The u of n times the base point of X25519, for any n."""
    x2, z2, x3, z3 = 1, 0, 9, 1
    p = P25519
    for t in range(n.bit_length() - 1, -1, -1):
        bit = n >> t & 1
        if bit:
            x2, x3, z2, z3 = x3, x2, z3, z2
        a, b, c, d = x2 + z2, x2 - z2, x3 + z3, x3 - z3
        aa, bb, da, cb = a * a, b * b, d * a, c * b
        x3, z3 = (da + cb) ** 2 % p, 9 * (da - cb) ** 2 % p
        e = aa - bb
        x2, z2 = aa * bb % p, e * (aa + 121665 * e) % p
        if bit:
            x2, x3, z2, z3 = x3, x2, z3, z2
    return x2 * pow(z2, -1, p) % p


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--cases", type=int, default=100000)
    a = ap.parse_args()
    if sys.platform != "win32":
        sys.exit("diff_stubs.py runs on Windows only")
    rng = random.Random(a.seed)
    run = load()
    bad = 0

    def check(what, got, want):
        nonlocal bad
        if got != want:
            bad += 1
            if bad <= 10:
                print("DIFFERENT", what, "\n  got ", hex(got), "\n  want", hex(want))

    fixed = [(4, CURVES["P-256"]["p"], 1), (4, CURVES["P-256"]["p"], 0), (4, CURVES["P-256"]["q"], 0), (6, CURVES["P-384"]["p"], 0), (6, CURVES["P-384"]["q"], 0)]
    count = 0
    for i in range(a.cases):
        if i % 4:
            k, n, kind = rng.choice(fixed)
        else:
            k = rng.choice([2, 3, 4, 5, 6, 7, 8, 9, 16, 17, 32, 33])
            n = (num([rng.choice([0, 1, M64, 1 << 63, rng.getrandbits(64)]) for _ in range(k)]) | 1 | rng.choice([1 << (64 * k - 1), 1 << (64 * k - 64)]))
            kind = 0
        if k == 4:
            kind += 2 * rng.randrange(2)
        size = 5 + k + 2 * k + 2 + 1
        m = (ctypes.c_uint64 * size)(pow(-n, -1, 1 << 64), k, kind, 0, 0, *words(n, k))
        m[3] = ctypes.addressof(m) + 8 * (5 + k)
        m[size - 1] = GUARD
        x, y = operand(rng, k, n), operand(rng, k, n)
        for name in ("mont_mul", "mod_add", "mod_sub") if k in (4, 6) else ("mont_mul",):
            shape = rng.randrange(4)  # where the result goes: elsewhere, on a, on b; or a is b
            yy = x if shape == 3 else y
            ab = (ctypes.c_uint64 * k)(*words(x, k))
            bb = ab if shape == 3 else (ctypes.c_uint64 * k)(*words(yy, k))
            ob = ab if shape == 1 else bb if shape == 2 else (ctypes.c_uint64 * (k + 1))(*([GUARD] * (k + 1)))
            run(name, *[ctypes.addressof(z) for z in (ob, ab, bb, m)])
            want = x * yy * pow(1 << (64 * k), -1, n) % n if name == "mont_mul" else (x + yy) % n if name == "mod_add" else (x - yy) % n
            check("%s k=%d kind=%d n=%x a=%x b=%x" % (name, k, kind, n, x, yy), num(ob[:k]), want)
            assert shape in (1, 2) or ob[k] == GUARD
            count += 1
        assert m[size - 1] == GUARD and num(m[5:5 + k]) == n
    for i in range(a.cases // 100):
        s = bytearray(rng.choice([rng.randbytes(32), b"\xff" * 32, bytes(32), bytes([rng.choice([0, 255, 85]) for _ in range(32)])]))
        s[0] &= 248
        s[31] = s[31] & 127 | 64
        u = rng.choice([rng.getrandbits(255), rng.randrange(20), P25519 + rng.randrange(-20, 19), (1 << 255) - 1 - rng.getrandbits(70), num([rng.choice([0, M64, 1, M64 - 1]) for _ in range(4)]) & ((1 << 255) - 1)])
        out = (ctypes.c_uint64 * 5)(*([GUARD] * 5))
        sb = (ctypes.c_uint8 * 32)(*s)
        ub = (ctypes.c_uint64 * 4)(*words(u, 4))
        run(rng.choice(["x25519", "x25519_adx"]), *[ctypes.addressof(z) for z in (out, sb, ub)])
        check("x25519 %s %x" % (s.hex(), u), num(out[:4]), int.from_bytes(x25519(s, u.to_bytes(32, "little")), "little"))
        assert out[4] == GUARD
        count += 1
    count += more_curves(rng, run, check, a.cases // 100)
    iv = [0x6a09e667f3bcc908, 0xbb67ae8584caa73b, 0x3c6ef372fe94f82b, 0xa54ff53a5f1d36f1, 0x510e527fade682d1, 0x9b05688c2b3e6c1f, 0x1f83d9abfb41bd6b, 0x5be0cd19137e2179]
    for i in range(a.cases // 100):
        d = rng.randbytes(rng.randrange(600)) if i % 2 else bytes([rng.choice([0, 255])]) * rng.randrange(600)
        msg = d + b"\x80" + bytes(-(len(d) + 17) % 128) + (8 * len(d)).to_bytes(16, "big")
        st = (ctypes.c_uint64 * 9)(*iv, GUARD)
        buf = ctypes.create_string_buffer(msg, len(msg))
        run("sha512", ctypes.addressof(st), ctypes.addressof(buf), len(msg) // 128)
        check("sha512 of %d bytes" % len(d), int.from_bytes(b"".join(w.to_bytes(8, "big") for w in st[:8]), "big"), int.from_bytes(hashlib.sha512(d).digest(), "big"))
        assert st[8] == GUARD
        count += 1
    # Poly1305: from any value below 2^130 (and a little above, as the routines leave it), with the
    # largest r and blocks of all ones, where the limbs of 26 bits are fullest.
    prime = (1 << 130) - 5
    most = 0x0ffffffc0ffffffc0ffffffc0fffffff
    for i in range(a.cases // 20):
        r = rng.choice([most, rng.getrandbits(128), rng.getrandbits(128), 0, 4]) & most
        h0 = rng.choice([0, prime - 1, prime, (1 << 130) - 1, (1 << 130) + 5, rng.getrandbits(130), rng.getrandbits(130)])
        name = rng.choice(["poly1305", "poly1305_wide", "chacha20_poly1305"])
        n = rng.randrange(12)
        blocks = n if name == "poly1305" else 4 + 8 * n if name == "poly1305_wide" else 32 * (n // 4)
        kind = rng.randrange(4)
        d = b"\xff" * (16 * blocks) if kind == 0 else rng.randbytes(16 * blocks) if kind == 1 else b"".join(rng.choice([b"\xff" * 16, bytes(16), b"\xfb" + b"\xff" * 15, rng.randbytes(16)]) for _ in range(blocks))
        st = (ctypes.c_uint64 * 6)(*words(h0, 3), *words(r, 2), GUARD)
        buf = ctypes.create_string_buffer(d + b"guard", len(d) + 5)
        top = 1 << 128
        if name == "chacha20_poly1305":
            # The cipher in place, over what is hashed: compared with the cipher alone.
            state = rng.randbytes(64)
            alone = ctypes.create_string_buffer(d + b"guard", len(d) + 5)
            keep = ctypes.create_string_buffer(state, 64)
            run("chacha20", ctypes.addressof(keep), ctypes.addressof(alone), ctypes.addressof(alone), blocks // 32)
            args = (ctypes.c_uint64 * 6)(ctypes.addressof(keep), ctypes.addressof(buf), ctypes.addressof(buf), blocks // 32, ctypes.addressof(st), ctypes.addressof(buf))
            run(name, ctypes.addressof(args))
            check("chacha20 inside chacha20_poly1305", int(buf.raw != alone.raw), 0)
            assert buf.raw[len(d):] == b"guard" and keep.raw == state
        elif name == "poly1305":
            whole = rng.randrange(2)
            top = whole << 128
            run(name, ctypes.addressof(st), ctypes.addressof(buf), blocks, whole)
        else:
            run(name, ctypes.addressof(st), ctypes.addressof(buf), n)
        want = h0
        for k in range(blocks):
            want = (want + int.from_bytes(d[16 * k:16 * k + 16], "little") + top) * r % prime
        check("%s of %d blocks, h=%x r=%x" % (name, blocks, h0, r), num(st[:3]) % prime, want % prime)
        assert (st[2] < 8 or blocks == 0) and st[5] == GUARD
        count += 1
    print("machine code routines, seed %d: %d cases, %d different" % (a.seed, count, bad))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
