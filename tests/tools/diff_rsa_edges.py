"""The machine code of RSA at the numbers where it is most likely to be wrong.

    python tests/tools/diff_rsa_edges.py [--seed N] [--cases N]
    python tests/tools/diff_rsa_edges.py --planted      errors in the code are seen

Written apart from diff_rsa.py, which takes words of ones and zeros at random. Here the operands are
worked out from the result that is wanted:

- rsa_enter: a dividend is made as Q n + R, from the digits Q the division must find. A model of
  the division counts how often each of its ways is taken: the digit 2^64 - 1 without a division, a
  digit corrected by the second word, n added back, both of the first and last together. The claim
  that n is added back once at most is checked for every dividend with digits of 2 and 3 bits.
- rsa_mul and mont_mul: a = r 2^(64k) / b mod n for a wanted r (0, 1, n - 1, ...), so that the number
  before the last subtraction is n, n - 1 or n + 1; and factors at the ends of k words for which it
  has a carry above them.

Every buffer lies between pages that cannot be touched, at the end or at the start of its room.
"""
import argparse
import ctypes
import random
import subprocess
import sys

from stub_bounds import CALLER, Room, able, code_of, pages

B = 1 << 64
TOPS = [1 << 63, (1 << 63) + 1, B - 1, B - 2, (1 << 63) + (1 << 32), 3 << 62]
NEXT = [0, 1, B - 1, B - 2, 1 << 63, (1 << 63) - 1]


def small_bases():
    """Every normalized n of three digits and every u below n b: how far is the digit off?"""
    for b in (4, 8):
        most, count = 0, 0
        for n in range(b * b * b // 2, b * b * b):
            d, e = n // (b * b), n // b % b
            for u in range(n * b):
                hi, lo, third = u // b ** 3, u // (b * b) % b, u // b % b
                if hi >= d:
                    assert hi == d
                    q = b - 1
                else:
                    q, r = divmod(hi * b + lo, d)
                    assert q < 2 * b
                    if q * e > r * b + third:
                        q -= 1
                off = q - u // n
                assert 0 <= off <= 1 and q < b, (b, n, u, q)
                most = max(most, off)
                count += 1
        assert most == 1
        print("base %d: %d divisions of one digit, never too low, at most 1 too high" % (b, count))


def model(u, n, k, seen):
    """The ways of rsa_enter for u, counted; returns u mod n."""
    d, e = n >> 64 * (k - 1), n >> 64 * (k - 2) & B - 1
    for i in range(k - 1, -1, -1):
        part = u >> 64 * i
        hi, lo, third = part >> 64 * k, part >> 64 * (k - 1) & B - 1, part >> 64 * (k - 2) & B - 1
        way = "divided"
        if hi >= d:
            q, way = B - 1, "all ones"
        else:
            q, r = divmod(hi << 64 | lo, d)
            assert q < B
            if q * e > (r << 64 | third):
                q, way = q - 1, "corrected"
        left = part - q * n
        if left < 0:
            left, way = left + n, way + ", n added back"
        assert 0 <= left < n
        seen[way] = seen.get(way, 0) + 1
        u = left << 64 * i | u & (1 << 64 * i) - 1
    return u


def words(ws):
    v = 0
    for w in ws:
        v = v << 64 | w
    return v


def modulus(rng, k):
    rest = rng.choice([lambda: [0] * (k - 2), lambda: [B - 1] * (k - 2), lambda: [rng.getrandbits(64) for _ in range(k - 2)], lambda: [rng.choice(NEXT) for _ in range(k - 2)]])()
    return words([rng.choice(TOPS + [rng.getrandbits(64) | 1 << 63]), rng.choice(NEXT + [rng.getrandbits(64)]), *rest]) | 1


class Machine:
    def __init__(self):
        self.base = pages(1 << 17, "run")
        ctypes.memmove(self.base, CALLER, len(CALLER))
        self.call = ctypes.CFUNCTYPE(None, ctypes.c_void_p)(self.base)
        self.at = {}
        for i, n in enumerate(("mont_mul", "rsa_mul", "rsa_enter")):
            self.at[n] = self.base + 4096 + i * 16384
            self.put(n, code_of(n))
        self.rooms = [Room(8192) for _ in range(4)]

    def put(self, name, code):
        ctypes.memmove(self.at[name], code, len(code))

    def run(self, name, *args):
        keep = [random.getrandbits(64) for _ in range(8)]
        regs = (ctypes.c_uint64 * 13)(self.at[name], *args, *keep)
        self.call(ctypes.addressof(regs))
        assert list(regs[5:]) == keep, name + " changed a register to be kept"

    def give(self, i, v, k, end):
        return self.rooms[i].give(v.to_bytes(8 * k, "little"), end)


def read(p, k):
    return int.from_bytes(ctypes.string_at(p, 8 * k), "little")


def enter(mc, rng, k, seen, end):
    n = modulus(rng, k)
    if rng.randrange(3) == 0:
        # Digits 2^64 - 2 while the highest word equals that of n: n is added back in every step.
        n = words([1 << 63, B - 1, *[rng.choice([B - 1, rng.getrandbits(64)]) for _ in range(k - 2)]]) | 1
        q = words([B - 2] * k)
    else:
        q = words([rng.choice([0, 1, B - 1, B - 1, B - 2, 1 << 63, rng.getrandbits(64)]) for _ in range(k)])
    r = rng.choice([0, 1, n - 1, n - 1, n - 2, n >> 1, rng.randrange(n)])
    u = q * n + r
    if rng.randrange(4) == 0:
        u = u >> 64 * k << 64 * k  # as in __rsa_begin: s with zeros below
    want = model(u, n, k, seen)
    assert want == u % n
    t, c, m = mc.give(0, u, 2 * k, end), mc.give(1, (1 << 64 * k) - n, k, end), mc.give(2, n, k, end)
    mc.run("rsa_enter", t, c, m, k)
    assert read(m, k) == n and read(c, k) == (1 << 64 * k) - n
    return read(t, k) == want, (k, hex(n), hex(u))


def product(mc, rng, k, seen, end, name):
    top = 1 << 64 * k
    n = modulus(rng, k)
    square = rng.randrange(3) == 0
    b = rng.choice([rng.randrange(n), n - 1, n - 2, modulus(rng, k) % n, 1, 0])
    c = rng.randrange(3)
    if square:
        a = b
    elif c == 0:
        # From the wanted result.
        r = rng.choice([0, 1, 2, n - 1, n - 2, top % n, (top - 1) % n])
        try:
            a = r * top * pow(b, -1, n) % n
        except ValueError:
            a = n
        if a + n < top and rng.randrange(2):
            a += n
    elif c == 1:
        a = rng.choice([top - 1, n, n + 1 if n + 1 < top else n, top - B, words([B - 1, *[0] * (k - 1)])])
    else:
        a = rng.getrandbits(64 * k)
    inv = pow(-n, -1, B)
    before = (a * b + (a * b * inv_full(n, k) % top) * n) >> 64 * k
    for what, hit in (("carry above", before >= top), ("n itself", before == n), ("n - 1", before == n - 1), ("n + 1", before == n + 1), ("above n", before > n), ("below n", before < n)):
        if hit:
            seen[what] = seen.get(what, 0) + 1
    assert before < 2 * n
    size = 5 + 5 * k + 2
    m = mc.give(0, 0, size, end)
    head = (ctypes.c_uint64 * 5)(inv, k, 0, m + 8 * (5 + 3 * k), 0)
    ctypes.memmove(m, head, 40)
    ctypes.memmove(m + 40, n.to_bytes(8 * k, "little"), 8 * k)
    pa = mc.give(1, a, k, end)
    pb = pa if square else mc.give(2, b, k, end)
    o = rng.choice([mc.give(3, 0, k, end), pa, pb])
    mc.run(name, o, pa, pb, m)
    assert read(m + 40, k) == n and ctypes.string_at(m, 40) == bytes(head)
    return read(o, k) == (before - n if before >= n else before), (name, k, square, hex(n), hex(a), hex(b))


def inv_full(n, k):
    return pow(-n, -1, 1 << 64 * k)


def rounds(mc, seed, cases, wide):
    rng = random.Random(seed)
    seen = {"rsa_enter": {}, "rsa_mul": {}, "mont_mul": {}}
    for i in range(cases):
        name = rng.choice(["rsa_enter", "rsa_mul", "rsa_mul", "mont_mul"]) if wide else "mont_mul"
        # 512 to 8192 bits.
        k = rng.choice([8, 8, 16, 16, 24, 32, 32, 40, 48, 56, 64, 96, 120, 128])
        if name == "mont_mul" and rng.randrange(2):
            k = rng.choice([9, 15, 17, 23, 31, 33, 63, 65, 127])
        end = bool(i & 1)
        good, what = enter(mc, rng, k, seen[name], end) if name == "rsa_enter" else product(mc, rng, k, seen[name], end, name)
        if not good:
            print("DIFFERENT, case %d: %s" % (i, what))
            return 1
    for name, s in seen.items():
        if s:
            print("%s: %s" % (name, ", ".join("%s %d" % (v, c) for v, c in sorted(s.items()))))
    print("no difference in %d cases" % cases)
    return 0


# Leaving out the comparison with the third word is no error: a digit that is 2 too high is so by far
# more than 2^64, and one that is 1 too high is put right by adding n back.
# Routine, what is wrong, bytes that stand there once, what stands there instead.
PLANTED = [
    ("rsa_enter", "n is not added back", "7423" "4c89cb", "eb23" "4c89cb"),
    ("rsa_enter", "a division also when the highest words are equal", "4d39dd" "731e", "4d39dd" "771e"),
    ("rsa_enter", "the digit is not corrected", "4983df00", "4983c700"),
    ("rsa_enter", "2^64 - 2 for 2^64 - 1", "49c7c7ffffffff", "49c7c7feffffff"),
    ("rsa_enter", "adding n back loses the carry", "48f7dd" "481104df", "4885ed" "481104df"),
    ("rsa_mul", "the carry above the words is ignored at the end", "48395c2448" "4819db", "48f7db" "9090909090"),
    ("rsa_mul", "the carry of a block is lost", "488b442448" "48f7d8", "488b442448" "4885c0"),
    ("rsa_mul", "the borrow of a block is lost", "48f7db" "4c8b06" "4c1b02", "4885db" "4c8b06" "4c1b02"),
]


def planted(seed):
    unseen = 0
    for i, (name, what, _, _) in enumerate(PLANTED):
        r = subprocess.run([sys.executable, __file__, "--plant", str(i), "--seed", str(seed), "--cases", "20000"], capture_output=True, text=True)
        last = (r.stdout.strip().split("\n") or [""])[-1]
        print("%s  %s, %s: %s" % ("seen" if r.returncode else "NOT SEEN", name, what, last[:60] if "DIFFERENT" in last else "status %d" % r.returncode), flush=True)
        unseen += r.returncode == 0
    return unseen > 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--cases", type=int, default=60000)
    ap.add_argument("--planted", action="store_true")
    ap.add_argument("--plant", type=int)
    a = ap.parse_args()
    if a.planted:
        return planted(a.seed)
    mc = Machine()
    if a.plant is None:
        small_bases()
    else:
        name, _, there, instead = PLANTED[a.plant]
        code, there, instead = code_of(name), bytes.fromhex(there), bytes.fromhex(instead)
        assert code.count(there) == 1 and len(there) == len(instead)
        mc.put(name, code.replace(there, instead))
    return rounds(mc, a.seed, a.cases, able("rsa_mul"))


if __name__ == "__main__":
    sys.exit(main())
