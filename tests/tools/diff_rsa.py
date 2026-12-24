"""The machine code of RSA in compiler/x64/crypto_code.lych against Python ints.

    python tests/tools/diff_rsa.py [--seed N] [--cases N]     random numbers and edges
    python tests/tools/diff_rsa.py --planted                  does the test see errors?

Windows or Linux, x86-64; without mulx, adcx and adox only mont_mul, the plain path, is run.
rsa_mul (products and squares), rsa_enter (the division that enters Montgomery's form) and mont_mul
get numbers of 8 to 128 words. Half of them have words of all zeros, all ones and the like, or are
next to the ends, where carries go wrong. Every result is compared with the one number that is
right, and nothing may be written beside it, into the operands, or into a register to be kept.

--planted (Linux, with python3-capstone) damages one instruction with a carry at a time (the other chain of carries, or no carry
at all) and runs the same test until it fails. It prints the places where it never did; each of
them must be one where the carry is always 0, or the two chains are equal.
"""
import argparse
import ctypes
import os
import random
import signal
import sys

from stub_bounds import CALLER, able, code_of, pages

M64 = (1 << 64) - 1
GUARD = 0x5AA5C33C5AA5C33C
EXTREME = [0, 1, M64, M64 - 1, 1 << 63, (1 << 63) - 1, 0xFFFFFFFF, M64 ^ 0xFFFFFFFF]
SIZES = [8, 16, 24, 32, 32, 32, 48, 64, 128]


def num(at, k):
    return int.from_bytes(ctypes.string_at(at, 8 * k), "little")


def fill(at, v, k):
    ctypes.memmove(at, v.to_bytes(8 * k, "little"), 8 * k)


class Machine:
    def __init__(self):
        base = pages(1 << 16, "run")
        ctypes.memmove(base, CALLER, len(CALLER))
        self.at = {"caller": base}
        self.code = {}
        for i, n in enumerate(("mont_mul", "rsa_mul", "rsa_enter")):
            self.code[n] = code_of(n)
            self.at[n] = base + 4096 + i * 16384
            self.put(n, self.code[n])
        self.call = ctypes.CFUNCTYPE(None, ctypes.c_void_p)(base)
        # Room for the largest numbers, used again for each case; each buffer ends in a guard.
        self.room = {n: (ctypes.c_uint64 * size)() for n, size in dict(o=129, a=129, b=129, m=5 + 128 + 258 + 1, t=257, c=128, n=128).items()}

    def put(self, name, code):
        ctypes.memmove(self.at[name], code, len(code))

    def run(self, name, *args):
        keep = [random.getrandbits(64) for _ in range(8)]
        regs = (ctypes.c_uint64 * 13)(self.at[name], *args, *keep)
        self.call(ctypes.addressof(regs))
        return list(regs[5:]) == keep


def extreme(rng, k):
    return b"".join(rng.choice(EXTREME + [rng.getrandbits(64)]).to_bytes(8, "little") for _ in range(k))


def modulus(rng, k):
    """Odd, with its highest bit set, as the modulus and the primes of RSA are."""
    c = rng.randrange(8)
    top = 1 << (64 * k)
    if c < 3:
        n = rng.getrandbits(64 * k)
    elif c == 3:
        n = top - 1 - rng.choice([0, 2, rng.getrandbits(8), rng.getrandbits(64 * rng.randrange(1, k))])
    elif c == 4:
        n = top // 2 + rng.choice([0, 1 << 64, rng.getrandbits(8), rng.getrandbits(64 * rng.randrange(1, k)), top // (1 << 65) * ((1 << 64) - 1)])
    else:
        n = int.from_bytes(extreme(rng, k), "little")
    return n | 1 | top // 2


def operand(rng, k, n):
    c = rng.randrange(10)
    if c < 3:
        return rng.randrange(n)
    if c == 3:
        return rng.choice([0, 1, 2, n - 1, n - 2, n >> 1, (n >> 1) + 1, (1 << 64 * k) - n, 1 << rng.randrange(64 * k - 1), n - (1 << rng.randrange(64 * k - 1))])
    if c == 4:
        # The highest words of n, then others: the first digit of a division is the largest one.
        return n - 1 - rng.getrandbits(rng.randrange(1, 64 * k - 1))
    if c == 5:
        # All ones for a while.
        return (((1 << rng.randrange(1, 64 * k)) - 1) << rng.randrange(64)) % n
    return int.from_bytes(extreme(rng, k), "little") % n


def product(mc, rng, name, k):
    """One case; what went wrong, or none."""
    n = modulus(rng, k)
    r = mc.room
    m = r["m"]
    m[0], m[1], m[2], m[4] = pow(-n, -1, 1 << 64), k, 0, 0
    m[3] = ctypes.addressof(m) + 8 * (5 + k)
    fill(ctypes.addressof(m) + 40, n, k)
    end = 5 + k + 2 * k + 2
    m[end] = GUARD
    x = operand(rng, k, n)
    square = rng.randrange(2)
    y = x if square else operand(rng, k, n)
    if not square and rng.randrange(4) == 0:
        # The first factor may be any number of k words (the halves of a message, std/crypto_rsa_sign).
        x = rng.choice([(1 << (64 * k)) - 1, n, int.from_bytes(extreme(rng, k), "little"), rng.getrandbits(64 * k)])
    # Where the result goes: elsewhere, onto a or onto b.
    shape = rng.randrange(3)
    pa, pb = ctypes.addressof(r["a"]), ctypes.addressof(r["a" if square else "b"])
    fill(pa, x, k)
    fill(pb, y, k)
    out = r["o"] if shape == 0 else r["a"] if shape == 1 or square else r["b"]
    for z in (r["a"], r["b"], r["o"]):
        z[k] = GUARD
    kept = mc.run(name, ctypes.addressof(out), pa, pb, ctypes.addressof(m))
    z = num(ctypes.addressof(out), k)
    if z >= n or ((z << (64 * k)) - x * y) % n:
        return "%s k=%d square=%d n=%x a=%x b=%x got %x" % (name, k, square, n, x, y, z)
    inputs = num(ctypes.addressof(m) + 40, k) == n and (shape or num(pa, k) == x)
    if not kept or not inputs or m[end] != GUARD or any(z[k] != GUARD for z in (r["a"], r["b"], r["o"])) or m[1] != k:
        return name + " wrote where it may not"
    return None


def enter(mc, rng, name, k):
    n = modulus(rng, k)
    r = mc.room
    x = operand(rng, k, n)
    low = 0 if rng.randrange(2) else int.from_bytes(extreme(rng, k), "little")
    t = ctypes.addressof(r["t"])
    fill(t, x << (64 * k) | low, 2 * k)
    r["t"][2 * k] = GUARD
    fill(ctypes.addressof(r["c"]), (1 << (64 * k)) - n, k)
    fill(ctypes.addressof(r["n"]), n, k)
    kept = mc.run(name, t, ctypes.addressof(r["c"]), ctypes.addressof(r["n"]), k)
    z = num(t, k)
    if z != (x << (64 * k) | low) % n:
        return "%s k=%d n=%x a=%x low=%x got %x" % (name, k, n, x, low, z)
    if not kept or r["t"][2 * k] != GUARD or num(ctypes.addressof(r["n"]), k) != n:
        return name + " wrote where it may not"
    return None


def damaged(code):
    """Every instruction with a carry, made wrong: place, what it was, the code."""
    import capstone
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    for ins in md.disasm(code, 0):
        b = bytearray(ins.bytes)
        if ins.mnemonic in ("adcx", "adox"):
            i = b.index(0x66 if ins.mnemonic == "adcx" else 0xF3)
            b[i] ^= 0x66 ^ 0xF3
        elif ins.mnemonic in ("adc", "sbb"):
            # adc is add + 0x10 and sbb sub - 0x10, as an opcode or in the middle of the next byte.
            if b[1] in (0x83, 0x81):
                b[2] ^= 0x10 if ins.mnemonic == "adc" else 0x30
            else:
                b[1] ^= 0x10 if ins.mnemonic == "adc" else 0x30
        else:
            continue
        yield ins.address, "%s %s" % (ins.mnemonic, ins.op_str), code[:ins.address] + bytes(b) + code[ins.address + ins.size:]


def planted(mc, seed):
    for name, test in (("rsa_mul", product), ("rsa_enter", enter), ("mont_mul", product)):
        count = most = missed = 0
        # Of mont_mul the part for any length; the shapes for 4 and 6 words are for diff_stubs.py.
        start = mc.code[name].index(bytes.fromhex("4989c44c8b6918")) if name == "mont_mul" else 0
        for at, what, wrong in damaged(mc.code[name]):
            if at < start:
                continue
            count += 1
            r, w = os.pipe()
            pid = os.fork()
            if pid == 0:
                # A process of its own, since damaged code may crash or never end.
                signal.alarm(30)
                mc.put(name, wrong)
                rng = random.Random(seed)
                for i in range(20000):
                    if test(mc, rng, name, rng.choice([8, 8, 16, 16, 24, 32])):
                        os.write(w, b"%d" % (i + 1))
                        os._exit(1)
                os._exit(0)
            os.close(w)
            seen = os.read(r, 20)
            os.close(r)
            if os.waitpid(pid, 0)[1] == 0:
                missed += 1
                print("not seen: %s + %#x, %s" % (name, at, what), flush=True)
            most = max(most, int(seen or b"0"))
        print("%s: %d damaged instructions, %d not seen, the others after %d cases at most" % (name, count, missed, most), flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--cases", type=int, default=100000)
    ap.add_argument("--planted", action="store_true")
    a = ap.parse_args()
    mc = Machine()
    if a.planted:
        planted(mc, a.seed)
        return 0
    rng = random.Random(a.seed)
    wide = able("rsa_mul")
    done = {}
    for i in range(a.cases):
        name = rng.choice(["rsa_mul", "rsa_mul", "rsa_enter", "mont_mul"]) if wide else "mont_mul"
        k = rng.choice(SIZES)
        if name == "mont_mul" and rng.randrange(2):
            # The plain path takes the sizes between as well.
            k = rng.choice([7, 9, 15, 17, 25, 31, 33, 47])
        bad = (enter if name == "rsa_enter" else product)(mc, rng, name, k)
        if bad:
            print("DIFFERENT, case %d: %s" % (i, bad))
            return 1
        done[name] = done.get(name, 0) + 1
    print("RSA machine code, seed %d: %s; no difference" % (a.seed, ", ".join("%d %s" % (v, n) for n, v in sorted(done.items()))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
