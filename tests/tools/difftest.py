"""Differential test of Lychee's numbers against Python.

Generates random expressions and small programs over ints and floats, runs them in
Lychee and in a Python model of the language (64-bit ints that stop the program on
overflow, IEEE doubles) and compares every result, including which runtime error stops
a case. Run from the repository root:

    python tests/tools/difftest.py                    all modes, 120,000 cases
    python tests/tools/difftest.py --mode int --cases 50000 --seed 7

Modes:
    int     integer expressions, each compiled twice: with the values as literals (so the
            compiler folds them) and with the values read at run time
    prog    small programs with loops, conditions and list indexes, to catch a check that
            the optimizer removes but the program needs
    float   float expressions and conversions to int
    text    parse_float, str(float), fmt(x, decimals) and parse_int on hard inputs

Exit status 1 when any case differs. The generated programs stay in target/difftest.
"""
import argparse
import math
import os
import random
import re
import struct
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal, ROUND_HALF_UP, getcontext

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
WORK = os.path.join(ROOT, "target", "difftest")
MAX = 2**63 - 1
MIN = -2**63
getcontext().prec = 2000

OVF = "integer overflow"
DIV = "division by zero"
SHIFT = "shift count out of range"
INDEX = "index out of bounds"


class Trap(Exception):
    pass


class Fuel(Exception):
    pass


def chk(v):
    if v < MIN or v > MAX:
        raise Trap(OVF)
    return v


def wrap(v):
    v &= 2**64 - 1
    return v - 2**64 if v >= 2**63 else v


def tdiv(a, b):
    if b == 0:
        raise Trap(DIV)
    q = abs(a) // abs(b)
    return chk(-q if (a < 0) != (b < 0) else q)


def trem(a, b):
    if b == 0:
        raise Trap(DIV)
    r = abs(a) % abs(b)
    return -r if a < 0 else r


def shl(a, b):
    if b < 0 or b > 63:
        raise Trap(SHIFT)
    return wrap(a << b)


def sar(a, b):
    if b < 0 or b > 63:
        raise Trap(SHIFT)
    return a >> b


def iabs(a):
    return chk(-a) if a < 0 else a


BIN = {
    "+": lambda a, b: chk(a + b),
    "-": lambda a, b: chk(a - b),
    "*": lambda a, b: chk(a * b),
    "/": tdiv,
    "%": trem,
    "&": lambda a, b: a & b,
    "|": lambda a, b: a | b,
    "^": lambda a, b: a ^ b,
    "<<": shl,
    ">>": sar,
}
CALL2 = {
    "min": min,
    "max": max,
    "wrapping_add": lambda a, b: wrap(a + b),
    "wrapping_sub": lambda a, b: wrap(a - b),
    "wrapping_mul": lambda a, b: wrap(a * b),
}
CMP = {
    "==": lambda a, b: a == b,
    "!=": lambda a, b: a != b,
    "<": lambda a, b: a < b,
    "<=": lambda a, b: a <= b,
    ">": lambda a, b: a > b,
    ">=": lambda a, b: a >= b,
}
# Go-like precedence: the level of each binary operator, higher binds tighter.
LEVEL = {"+": 4, "-": 4, "|": 4, "^": 4, "*": 5, "/": 5, "%": 5, "<<": 5, ">>": 5, "&": 5}

EDGES = [0, 1, -1, 2, -2, 3, 7, 10, 63, 64, 255, 256, 2**31 - 1, 2**31, 2**32, -2**31, 2**62, -2**62,
         MAX, MAX - 1, MIN, MIN + 1, MAX // 2, MAX // 3, 3037000499, 3037000500, -3037000500, 2**53, 2**53 + 1]


def rand_int(rng):
    r = rng.random()
    if r < 0.35:
        return rng.choice(EDGES)
    if r < 0.6:
        return rng.randint(-20, 20)
    bits = rng.randint(1, 63)
    v = rng.getrandbits(bits)
    if rng.random() < 0.3:
        v += rng.randint(-2, 2) + (1 << bits) * rng.choice([0, 1])
    v = max(MIN, min(MAX, v))
    return -v if rng.random() < 0.4 and v != MIN else v


def lit(v):
    if v == MIN:
        return "(-9223372036854775807 - 1)"
    return str(v) if v >= 0 else "(%d)" % v


# ---- expressions: tuples ("lit", v) ("var", name) ("leaf", k) ("bin", op, a, b)
# ("neg", a) ("abs", a) ("call", name, a, b) ("idx", a) ("byte", a) ----

class Gen:
    def __init__(self, rng, leaves, names=()):
        self.rng = rng
        self.leaves = leaves
        self.names = list(names)

    def atom(self):
        r = self.rng.random()
        if self.names and r < 0.45:
            return ("var", self.rng.choice(self.names))
        if r < 0.75:
            self.leaves.append(rand_int(self.rng))
            return ("leaf", len(self.leaves) - 1)
        return ("lit", rand_int(self.rng))

    def expr(self, depth):
        rng = self.rng
        if depth <= 0 or rng.random() < 0.2:
            return self.atom()
        r = rng.random()
        if r < 0.72:
            op = rng.choice(["+", "+", "-", "-", "*", "*", "/", "%", "&", "|", "^", "<<", ">>"])
            a = self.expr(depth - 1)
            if op in ("<<", ">>") and rng.random() < 0.8:
                b = ("bin", "&", self.expr(depth - 1), ("lit", 63)) if rng.random() < 0.5 else ("lit", rng.randint(0, 63))
            elif op in ("/", "%") and rng.random() < 0.5:
                b = ("lit", rng.choice([1, -1, 2, 3, 7, 10, 16, 255, 1000, -2, -3, 2**32, MAX, MIN, 1 << rng.randint(1, 62)]))
            else:
                b = self.expr(depth - 1)
            return ("bin", op, a, b)
        if r < 0.8:
            return ("neg", self.expr(depth - 1))
        if r < 0.85:
            return ("abs", self.expr(depth - 1))
        if r < 0.9:
            return ("byte", self.expr(depth - 1))
        return ("call", rng.choice(list(CALL2)), self.expr(depth - 1), self.expr(depth - 1))

    def cond(self, depth):
        rng = self.rng
        if depth > 0 and rng.random() < 0.25:
            return ("logic", rng.choice(["&&", "||"]), self.cond(depth - 1), self.cond(depth - 1))
        a = self.expr(1) if rng.random() < 0.3 else self.atom()
        b = ("lit", rand_int(rng)) if rng.random() < 0.6 else self.expr(1)
        return ("cmp", rng.choice(list(CMP)), a, b)


def ev(e, env):
    k = e[0]
    if k == "lit":
        return e[1]
    if k == "leaf":
        return env["$v"][e[1]]
    if k == "var":
        return env[e[1]]
    if k == "bin":
        a = ev(e[2], env)
        b = ev(e[3], env)
        return BIN[e[1]](a, b)
    if k == "neg":
        return chk(-ev(e[1], env))
    if k == "abs":
        return iabs(ev(e[1], env))
    if k == "byte":
        return ev(e[1], env) & 255
    if k == "call":
        a = ev(e[2], env)
        b = ev(e[3], env)
        return CALL2[e[1]](a, b)
    if k == "idx":
        i = ev(e[1], env)
        xs = env["xs"]
        if i < 0 or i >= len(xs):
            raise Trap(INDEX)
        return xs[i]
    if k == "cmp":
        a = ev(e[2], env)
        b = ev(e[3], env)
        return CMP[e[1]](a, b)
    if k == "logic":
        a = ev(e[2], env)
        if e[1] == "&&":
            return a and ev(e[3], env)
        return a or ev(e[3], env)
    raise AssertionError(k)


def show(e, const, vals, parens=True, level=0):
    """Lychee text of an expression. `const` writes leaves as literals. With parens=False
    only the parentheses that the precedence needs are written."""
    k = e[0]
    if k == "lit":
        return lit(e[1])
    if k == "leaf":
        return lit(vals[e[1]]) if const else "v[%d]" % e[1]
    if k == "var":
        return e[1]
    if k == "bin":
        lv = LEVEL[e[1]]
        if parens:
            return "(%s %s %s)" % (show(e[2], const, vals), e[1], show(e[3], const, vals))
        s = "%s %s %s" % (show(e[2], const, vals, False, lv), e[1], show(e[3], const, vals, False, lv + 1))
        return "(%s)" % s if lv < level else s
    if k == "neg":
        return "(-%s)" % show(e[1], const, vals, True)
    if k == "abs":
        return "abs(%s)" % show(e[1], const, vals, parens)
    if k == "byte":
        return "int(byte(%s))" % show(e[1], const, vals, parens)
    if k == "call":
        return "%s(%s, %s)" % (e[1], show(e[2], const, vals, parens), show(e[3], const, vals, parens))
    if k == "idx":
        return "xs[%s]" % show(e[1], const, vals, parens)
    if k == "cmp":
        return "%s %s %s" % (show(e[2], const, vals), e[1], show(e[3], const, vals))
    if k == "logic":
        return "(%s %s %s)" % (show(e[2], const, vals), e[1], show(e[3], const, vals))
    raise AssertionError(k)


# ---- programs: statements over the variables a, b, c and the list xs ----

class ProgGen:
    def __init__(self, rng, leaves):
        self.rng = rng
        self.leaves = leaves
        self.fresh = 0

    def name(self, p):
        self.fresh += 1
        return "%s%d" % (p, self.fresh)

    def expr(self, scope, depth=2):
        g = Gen(self.rng, self.leaves, scope)
        e = g.expr(depth)
        if self.rng.random() < 0.2:
            i = g.expr(1)
            form = self.rng.random()
            if form < 0.5:
                i = ("bin", "&", i, ("lit", 7))
            elif form < 0.8:
                i = ("bin", "%", i, ("lit", 8))
            e = ("bin", self.rng.choice(["+", "-", "^"]), e, ("idx", i))
        return e

    def block(self, scope, depth):
        return [self.stmt(scope, depth) for _ in range(self.rng.randint(1, 3))]

    def stmt(self, scope, depth):
        rng = self.rng
        r = rng.random()
        target = rng.choice(["a", "b", "c"])
        if depth <= 0 or r < 0.4:
            if rng.random() < 0.15:
                i = Gen(rng, self.leaves, scope).expr(1)
                if rng.random() < 0.7:
                    i = ("bin", "&", i, ("lit", 7))
                return ("put", i, self.expr(scope, 1))
            return ("set", target, rng.choice(["=", "=", "+=", "-=", "*=", "/="]), self.expr(scope))
        if r < 0.65:
            c = Gen(rng, self.leaves, scope).cond(1)
            return ("if", c, self.block(scope, depth - 1), self.block(scope, depth - 1) if rng.random() < 0.5 else [])
        if r < 0.85:
            i = self.name("i")
            form = rng.random()
            if form < 0.4:
                lo = rand_int(rng)
                lo = min(lo, MAX - 12)
                bounds = (("lit", lo), ("lit", lo + rng.randint(0, 12)))
            elif form < 0.7:
                g = Gen(rng, self.leaves, scope)
                bounds = (("bin", "&", g.expr(1), ("lit", 7)), ("bin", "&", g.expr(1), ("lit", 15)))
            else:
                g = Gen(rng, self.leaves, scope)
                base = g.atom()
                bounds = (base, ("bin", "+", base, ("lit", rng.randint(0, 9))))
            return ("for", i, bounds[0], bounds[1], self.block(scope + [i], depth - 1))
        n = self.name("n")
        c = Gen(rng, self.leaves, scope).cond(0)
        body = self.block(scope, depth - 1)
        if rng.random() < 0.8:
            body.append(("set", target, rng.choice(["+=", "-=", "*="]), ("lit", rng.choice([1, 1, 2, 3, 16, 2**61, MAX // 4]))))
        return ("while", n, c, body)


def run_block(stmts, env, fuel):
    for s in stmts:
        fuel[0] -= 1
        if fuel[0] < 0:
            raise Fuel()
        k = s[0]
        if k == "set":
            v = ev(s[3], env)
            if s[2] == "=":
                env[s[1]] = v
            else:
                env[s[1]] = BIN[s[2][0]](env[s[1]], v)
        elif k == "put":
            i = ev(s[1], env)
            v = ev(s[2], env)
            if i < 0 or i >= len(env["xs"]):
                raise Trap(INDEX)
            env["xs"][i] = v
        elif k == "if":
            run_block(s[2] if ev(s[1], env) else s[3], env, fuel)
        elif k == "for":
            lo = ev(s[2], env)
            hi = ev(s[3], env)
            if hi - lo > 64:
                raise Fuel()
            i = lo
            while i < hi:
                env[s[1]] = i
                run_block(s[4], env, fuel)
                i += 1
        elif k == "while":
            env[s[1]] = 0
            while ev(s[2], env) and env[s[1]] < 12:
                env[s[1]] += 1
                run_block(s[3], env, fuel)


def show_block(stmts, const, vals, ind, out):
    t = "\t" * ind
    for s in stmts:
        k = s[0]
        if k == "set":
            out.append("%s%s %s %s" % (t, s[1], s[2], show(s[3], const, vals)))
        elif k == "put":
            out.append("%sxs[%s] = %s" % (t, show(s[1], const, vals), show(s[2], const, vals)))
        elif k == "if":
            out.append("%sif %s {" % (t, show(s[1], const, vals)))
            show_block(s[2], const, vals, ind + 1, out)
            if s[3]:
                out.append("%s} else {" % t)
                show_block(s[3], const, vals, ind + 1, out)
            out.append("%s}" % t)
        elif k == "for":
            out.append("%sfor %s in %s..%s {" % (t, s[1], show(s[2], const, vals), show(s[3], const, vals)))
            show_block(s[4], const, vals, ind + 1, out)
            out.append("%s}" % t)
        elif k == "while":
            out.append("%s%s := 0" % (t, s[1]))
            out.append("%swhile %s && %s < 12 {" % (t, show(s[2], const, vals), s[1]))
            out.append("%s\t%s += 1" % (t, s[1]))
            show_block(s[3], const, vals, ind + 1, out)
            out.append("%s}" % t)


# ---- floats ----

def bits_of(x):
    return struct.unpack("<q", struct.pack("<d", x))[0]


def from_bits(b):
    return struct.unpack("<d", struct.pack("<Q", b & (2**64 - 1)))[0]


def ftext(x):
    """str(x) as Lychee defines it: the shortest digits that read back; plain decimals from
    0.0001 up to 10^15, an exponent outside that; always a decimal point."""
    if x != x:
        return "nan"
    if math.isinf(x):
        return "inf" if x > 0 else "-inf"
    sign = "-" if math.copysign(1.0, x) < 0 else ""
    x = abs(x)
    if x == 0:
        return sign + "0.0"
    t = Decimal(repr(x)).as_tuple()
    digits = "".join(map(str, t.digits)).lstrip("0")
    exp = t.exponent
    while digits.endswith("0"):
        digits = digits[:-1]
        exp += 1
    n = len(digits)
    k = n + exp
    if k > 15 or k < -3:
        return "%s%s.%se%d" % (sign, digits[0], digits[1:] or "0", k - 1)
    if k <= 0:
        return "%s0.%s%s" % (sign, "0" * -k, digits)
    if n <= k:
        return "%s%s%s.0" % (sign, digits, "0" * (k - n))
    return "%s%s.%s" % (sign, digits[:k], digits[k:])


def fixed(x, d):
    """fmt(x, d): the exact value rounded to d decimals, ties away from zero."""
    if x != x or math.isinf(x):
        return ftext(x)
    d = max(d, 0)
    q = Decimal(x).quantize(Decimal(1).scaleb(-d), rounding=ROUND_HALF_UP)
    s = format(abs(q), "f")
    if q != 0 and x < 0:
        s = "-" + s
    return s


FEDGES = [0.0, -0.0, 1.0, -1.0, 0.5, -0.5, 1.5, 2.5, -2.5, 0.1, 0.2, 0.3, 1e15, 1e16, 1e-4, 1e-5, 9.5, 0.49999999999999994,
          4503599627370497.0, 9007199254740992.0, 9007199254740993.0, 9.223372036854775e18, 9223372036854775808.0,
          -9223372036854775808.0, -9.223372036854778e18, 1e19, 1e300, 1e-300, 5e-324, 2.2250738585072014e-308,
          1.7976931348623157e308, math.inf, -math.inf, math.nan, 3.141592653589793, 123456.789, 1e21, 1e22, 2.0**62, 2.0**63 - 1024]


def rand_float(rng):
    r = rng.random()
    if r < 0.3:
        return rng.choice(FEDGES)
    if r < 0.5:
        return float(rng.randint(-1000, 1000)) / rng.choice([1, 2, 4, 8, 10, 100, 1000])
    if r < 0.7:
        return from_bits(rng.getrandbits(64))
    if r < 0.85:
        return rng.uniform(-1e6, 1e6)
    return float(rand_int(rng)) + rng.choice([0.0, 0.5, -0.5, 0.25])


def flit(x):
    if x != x:
        return "(0.0 / 0.0)"
    if math.isinf(x):
        return "(1.0 / 0.0)" if x > 0 else "(-1.0 / 0.0)"
    s = repr(x)
    if "e" in s and "." not in s:
        s = s.replace("e", ".0e")
    s = s.replace("e+", "e")
    if "." not in s and "e" not in s:
        s += ".0"
    return s if x >= 0 and math.copysign(1.0, x) > 0 else "(%s)" % s


FBIN = {
    "+": lambda a, b: a + b,
    "-": lambda a, b: a - b,
    "*": lambda a, b: a * b,
    "/": lambda a, b: fdiv(a, b),
}


def fdiv(a, b):
    if b == 0:
        if a != a or a == 0:
            return math.nan
        return math.copysign(math.inf, a) * math.copysign(1.0, b)
    return a / b


def fmul(a, b):
    return a * b


def fexpr(rng, leaves, depth):
    if depth <= 0 or rng.random() < 0.25:
        leaves.append(rand_float(rng))
        return ("leaf", len(leaves) - 1)
    r = rng.random()
    if r < 0.75:
        return ("bin", rng.choice("+-*/"), fexpr(rng, leaves, depth - 1), fexpr(rng, leaves, depth - 1))
    if r < 0.85:
        return ("neg", fexpr(rng, leaves, depth - 1))
    if r < 0.93:
        return ("sqrt", fexpr(rng, leaves, depth - 1))
    return ("float", rand_int(rng))


def fev(e, vals):
    k = e[0]
    if k == "leaf":
        return vals[e[1]]
    if k == "bin":
        a = fev(e[2], vals)
        b = fev(e[3], vals)
        try:
            return FBIN[e[1]](a, b)
        except OverflowError:
            return math.inf if (a > 0) == (b > 0) else -math.inf
    if k == "neg":
        return -fev(e[1], vals)
    if k == "sqrt":
        a = fev(e[1], vals)
        if a != a or a < 0:
            return math.nan
        return math.sqrt(a) if not math.isinf(a) else a
    if k == "float":
        return float(e[1])
    raise AssertionError(k)


def fshow(e, const, vals):
    k = e[0]
    if k == "leaf":
        return flit(vals[e[1]]) if const else "f[%d]" % e[1]
    if k == "bin":
        return "(%s %s %s)" % (fshow(e[2], const, vals), e[1], fshow(e[3], const, vals))
    if k == "neg":
        return "(-%s)" % fshow(e[1], const, vals)
    if k == "sqrt":
        return "sqrt(%s)" % fshow(e[1], const, vals)
    if k == "float":
        return "float(%s)" % lit(e[1])
    raise AssertionError(k)


def to_int(x, how):
    if x != x or math.isinf(x):
        raise Trap(OVF)
    if how == "int":
        v = math.trunc(x)
    elif how == "floor":
        v = math.floor(x)
    elif how == "ceil":
        v = math.ceil(x)
    else:
        v = math.trunc(x)
        d = Decimal(x) - v
        if d >= Decimal("0.5"):
            v += 1
        elif d <= Decimal("-0.5"):
            v -= 1
    # The truncation must fit; floor and ceil then step by one, which can leave the range.
    if math.trunc(x) < MIN or math.trunc(x) > MAX:
        raise Trap(OVF)
    return chk(v)


# ---- cases ----

class Case:
    def __init__(self, body, want, note):
        self.body = body      # lines of the function body
        self.want = want      # the line it prints, or "!message" when it must stop
        self.note = note


def trap_or(f):
    try:
        return f()
    except Trap as t:
        return "!" + str(t)


def btext(v):
    return "true" if v else "false"


def int_cases(rng, n):
    out = []
    while len(out) < n:
        leaves = []
        g = Gen(rng, leaves)
        if rng.random() < 0.15:
            e = g.cond(1)
            want = trap_or(lambda: btext(ev(e, {"$v": leaves})))
        else:
            e = g.expr(rng.randint(1, 4))
            want = trap_or(lambda: str(ev(e, {"$v": leaves})))
        for const in (True, False):
            parens = rng.random() < 0.7 or e[0] in ("cmp", "logic")
            out.append(Case(["println(%s)" % show(e, const, leaves, parens)], want, leaves))
    return out


def prog_cases(rng, n):
    out = []
    while len(out) < n:
        leaves = [rand_int(rng) for _ in range(3)]
        pg = ProgGen(rng, leaves)
        stmts = pg.block(["a", "b", "c"], 3)
        env = {"$v": leaves, "a": leaves[0], "b": leaves[1], "c": leaves[2]}
        env["xs"] = [leaves[0], leaves[1], leaves[2], 0, 1, -1, MAX, MIN]
        try:
            run_block(stmts, env, [400])
            want = "%d %d %d %s" % (env["a"], env["b"], env["c"], " ".join(map(str, env["xs"])))
        except Trap as t:
            want = "!" + str(t)
        except Fuel:
            continue
        for const in (True, False):
            body = []
            for k, name in enumerate("abc"):
                body.append("%s := %s" % (name, lit(leaves[k]) if const else "v[%d]" % k))
            body.append("xs := [a, b, c, 0, 1, -1, 9223372036854775807, -9223372036854775807 - 1]")
            show_block(stmts, const, leaves, 1, body)
            body.append('println(a, b, c, xs[0], xs[1], xs[2], xs[3], xs[4], xs[5], xs[6], xs[7])')
            body = [b[1:] if b.startswith("\t") else b for b in body]
            out.append(Case(body, want, leaves))
    return out


def float_cases(rng, n):
    out = []
    while len(out) < n:
        leaves = []
        e = fexpr(rng, leaves, rng.randint(0, 3))
        x = fev(e, leaves)
        r = rng.random()
        if r < 0.5:
            want, wrapf = ftext(x), "%s"
        elif r < 0.8:
            how = rng.choice(["int", "floor", "ceil", "round"])
            want, wrapf = trap_or(lambda: str(to_int(x, how))), how + "(%s)"
        else:
            op = rng.choice(list(CMP))
            leaves2 = leaves
            e2 = fexpr(rng, leaves2, 1)
            y = fev(e2, leaves2)
            want = btext(CMP[op](x, y))
            for const in (True, False):
                out.append(Case(["println(%s %s %s)" % (fshow(e, const, leaves), op, fshow(e2, const, leaves))], want, leaves))
            continue
        for const in (True, False):
            out.append(Case(["println(%s)" % (wrapf % fshow(e, const, leaves))], want, leaves))
    return out


FLOAT_RE = re.compile(r"[+-]?((\d+\.?\d*|\.\d+)([eE][+-]?\d+)?|inf|nan)\Z")
INT_RE = re.compile(r"-?\d+\Z")


def moderate(rng):
    """Numbers of ordinary size, where the fast paths of str and parse_float work: floats
    from 2^-9 to 2^56 in full, halfway points cut to 17 or 18 digits, long whole numbers
    with a small power of ten."""
    r = rng.random()
    x = from_bits((rng.randint(1023 - 9, 1023 + 56) << 52) | rng.getrandbits(52))
    if r < 0.4:
        return repr(x)
    if r < 0.5:
        return repr(float(rng.randint(10**14, 2**54)))
    if r < 0.8:
        mid = (Decimal(x) + Decimal(math.nextafter(x, math.inf))) / 2
        nd = rng.choice([16, 17, 18, 19])
        q = Decimal(1).scaleb(mid.adjusted() - nd + 1)
        return format(mid.quantize(q, rounding=rng.choice(["ROUND_DOWN", "ROUND_UP", "ROUND_HALF_EVEN"])), rng.choice(["e", "f"]))
    m = rng.randint(1, 10**rng.choice([16, 17, 18]))
    if rng.random() < 0.3:
        m = (2**53 + rng.randint(0, 2000)) * rng.choice([1, 5, 10, 25, 125])
    return "%de%d" % (m, rng.randint(-25, 25))


def hard_decimal(rng):
    if rng.random() < 0.35:
        return moderate(rng)
    r = rng.random()
    if r < 0.2:
        # The exact halfway point between two neighbouring floats, and its neighbours.
        b = rng.getrandbits(63) & ~(0x7FF << 52) | (rng.randint(0, 2046) << 52)
        lo = from_bits(b)
        hi = from_bits(b + 1)
        if math.isinf(hi):
            hi = lo
        mid = (Decimal(lo) + Decimal(hi)) / 2
        t = rng.random()
        if t < 0.3:
            mid += Decimal(1).scaleb(mid.adjusted() - rng.choice([20, 40, 790, 900]))
        elif t < 0.6:
            mid -= Decimal(1).scaleb(mid.adjusted() - rng.choice([20, 40, 790, 900]))
        return format(mid, "e" if rng.random() < 0.5 else "f").replace("e+", rng.choice(["e", "e+", "E"]))
    if r < 0.4:
        return repr(from_bits(rng.getrandbits(63)))
    if r < 0.5:
        return repr(from_bits(rng.getrandbits(52) | (rng.choice([0, 0, 1, 2]) << 52)))
    if r < 0.75:
        nd = rng.choice([1, 2, 5, 15, 16, 17, 18, 19, 20, 25, 40])
        digits = "".join(rng.choice("0123456789") for _ in range(nd))
        p = rng.randint(0, nd)
        s = digits[:p] + rng.choice([".", ""]) + digits[p:]
        if rng.random() < 0.7:
            s += rng.choice("eE") + rng.choice(["", "+", "-"]) + str(rng.choice([0, 1, 5, 22, 23, 100, 300, 308, 309, 320, 324, 330, 400, rng.randint(0, 340)]))
        return rng.choice(["", "", "-", "+"]) + s
    if r < 0.8:
        nd = rng.choice([700, 800, 801, 900, 1500])
        s = "".join(rng.choice("0123456789") for _ in range(nd))
        p = rng.randint(0, 40)
        return s[:p] + "." + s[p:] + rng.choice(["", "e-600", "e300", "e-1100"])
    if r < 0.9:
        return rng.choice(["", "-", "+", ".", "e5", "1e", "1e+", "1.e5", ".5e1", "5.", "0x10", "1_0", " 1", "1 ", "inf", "-inf", "+inf", "nan", "Infinity",
                           "infinity", "NaN", "1e400", "-1e400", "1e-400", "4.9e-324", "2.4703282292062327e-324", "2.4703282292062328e-324",
                           "2.2250738585072011e-308", "2.2250738585072012e-308", "1.7976931348623158e308", "1.7976931348623159e308",
                           "9007199254740993", "9007199254740992.5", "0.1e1", "1..2", "1e5.5", "--1", "1e99999999999999999999", "1e-99999999999999999999",
                           "0e99999999999999999999", "00012.5000", "0.0000000000000000000000000000000000001"])
    return repr(rng.uniform(-1e6, 1e6))[: rng.randint(3, 20)]


def text_cases(rng, n):
    """Lines "kind input" for the text program, with the expected output lines."""
    lines, want = [], []
    while len(lines) < n:
        r = rng.random()
        if r < 0.55:
            s = hard_decimal(rng)
            if "\n" in s or len(s) == 0 and rng.random() < 0.9:
                continue
            lines.append("f " + s)
            want.append(ftext(float(s)) if FLOAT_RE.match(s) else "ERR")
        elif r < 0.85:
            if rng.random() < 0.5:
                x = rand_float(rng)
            else:
                d0 = rng.randint(0, 6)
                x = (rng.randint(-10**6, 10**6) * 2 + 1) / (2 * 10.0**d0) * rng.choice([1, 1, 1e3, 1e-3])
            d = rng.choice([0, 1, 2, 2, 3, 6, 10, 15, 16, 20, 30]) if rng.random() < 0.9 else rng.randint(-2, 400)
            lines.append("m %d %s" % (d, ftext(x)))
            want.append(fixed(x, d))
        else:
            v = rand_int(rng)
            s = str(v)
            t = rng.random()
            if t < 0.2:
                s = str(v + rng.choice([MAX, -MAX, 2**63, -2**63, 10**19, 1]))
            elif t < 0.3:
                s = rng.choice(["", "-", "+5", " 5", "5 ", "0x10", "1_000", "00012", "-0", "--5", "1e3", "9223372036854775808", "-9223372036854775809",
                                "99999999999999999999999999", "12a"])
            lines.append("i " + s)
            want.append(str(int(s)) if INT_RE.match(s) and MIN <= int(s) <= MAX else "ERR")
    return lines, want


TEXT_PROG = '''
fn main() {
	for line in split(DATA, "\\n") {
		if len(line) < 2 { continue }
		rest := line[2..]
		if line[0] == 'f' {
			x := parse_float(rest) catch e {
				println("ERR")
				continue
			}
			println(x)
		} else if line[0] == 'm' {
			sp := find(rest, " ")
			d := parse_int(rest[..sp]) or 0
			x := parse_float(rest[sp + 1..]) or 0.0
			println(fmt(x, d))
		} else {
			v := parse_int(rest) catch e {
				println("ERR")
				continue
			}
			println(v)
		}
	}
}
'''


def quote(s):
    return s.replace("\\", "\\\\").replace('"', '\\"').replace("$", "\\$")


def program(cases, floats):
    """One Lychee program that runs every case under __try and prints one line each."""
    src = []
    leaves = []
    for k, c in enumerate(cases):
        src.append("fn c%d(%s) int {" % (k, "f []float" if floats else "v []int"))
        if not floats:
            base = len(leaves)
            leaves.extend(c.note)
            if base:
                c_body = [re.sub(r"v\[(\d+)\]", lambda m: "v[%d]" % (int(m.group(1)) + base), b) for b in c.body]
            else:
                c_body = c.body
        else:
            base = len(leaves)
            leaves.extend(c.note)
            c_body = [re.sub(r"f\[(\d+)\]", lambda m: "f[%d]" % (int(m.group(1)) + base), b) for b in c.body] if base else c.body
        src.extend("\t" + b for b in c_body)
        src.append("\treturn 0")
        src.append("}")
        src.append("")
    data = " ".join(ftext(x) if floats else str(x) for x in leaves)
    src.append('const DATA = "%s"' % data)
    src.append("")
    src.append("fn main() {")
    if floats:
        src.append("\tv := make([]float, 0)")
        src.append('\tfor w in split(DATA, " ") { append(v, parse_float(w) or 0.0) }')
    else:
        src.append("\tv := make([]int, 0)")
        src.append('\tfor w in split(DATA, " ") { append(v, parse_int(w) or 0) }')
    step = 50
    for a in range(0, len(cases), step):
        src.append("\tfor g in [%s] {" % ", ".join("c%d" % k for k in range(a, min(a + step, len(cases)))))
        src.append("\t\te := __try(g, v)")
        src.append('\t\tif e != "" { println("!" + e[6..find(e, " at ")]) }')
        src.append("\t}")
    src.append("}")
    return "\n".join(src) + "\n"


def run_program(lychee, name, source):
    os.makedirs(WORK, exist_ok=True)
    path = os.path.join(WORK, name + ".lych")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(source)
    r = subprocess.run([lychee, "run", path], capture_output=True, timeout=900)
    out = r.stdout.decode("latin-1").replace("\r\n", "\n").split("\n")
    if out and out[-1] == "":
        out.pop()
    return r.returncode, out, r.stderr.decode("latin-1")


def check_batch(lychee, name, cases, floats):
    """Returns the list of (case, got) that differ."""
    code, got, err = run_program(lychee, name, program(cases, floats))
    if code != 0 or len(got) != len(cases):
        if len(cases) == 1:
            return [(cases[0], "exit %d: %s %s" % (code, " | ".join(got[-3:]), err[-400:]))]
        # Something stopped the whole program, or a case printed nothing: split to find it.
        h = len(cases) // 2
        return check_batch(lychee, name + "a", cases[:h], floats) + check_batch(lychee, name + "b", cases[h:], floats)
    return [(c, g) for c, g in zip(cases, got) if g != c.want]


def main():
    ap = argparse.ArgumentParser(description="Differential test of Lychee's numbers against Python.")
    ap.add_argument("--mode", default="all", choices=["all", "int", "prog", "float", "text"])
    ap.add_argument("--cases", type=int, default=120000, help="total number of cases (default 120000)")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--batch", type=int, default=400, help="cases per generated program")
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--lychee", default=os.path.join(ROOT, "target", "release", "lychee.exe" if os.name == "nt" else "lychee"))
    a = ap.parse_args()
    modes = ["int", "prog", "float", "text"] if a.mode == "all" else [a.mode]
    share = {"int": 0.3, "prog": 0.25, "float": 0.25, "text": 0.2}
    total = sum(share[m] for m in modes)
    bad = 0
    for m in modes:
        n = int(a.cases * share[m] / total)
        rng = random.Random(a.seed * 1000003 + len(m) * 7919 + ord(m[0]))
        fails = []
        if m == "text":
            jobs = []
            for b in range(0, n, 5000):
                lines, want = text_cases(rng, min(5000, n - b))
                jobs.append((lines, want, 'const DATA = "%s"\n%s' % (quote("\n".join(lines)), TEXT_PROG)))

            def one(job, k):
                code, got, err = run_program(a.lychee, "text%d_%d" % (a.seed, k), job[2])
                if code != 0 or len(got) != len(job[0]):
                    return [("(program)", "exit %d with %d lines for %d cases: %s" % (code, len(got), len(job[0]), err[-600:]), "")]
                return [(l, g, w) for l, g, w in zip(job[0], got, job[1]) if g != w]

            with ThreadPoolExecutor(a.jobs) as ex:
                for res in ex.map(lambda t: one(t[1], t[0]), enumerate(jobs)):
                    fails.extend(res)
            for l, g, w in fails[:12]:
                print("MISMATCH text: %s\n   lychee: %s\n   python: %s" % (l[:300], g[:300], w[:300]))
        else:
            cases = {"int": int_cases, "prog": prog_cases, "float": float_cases}[m](rng, n)
            batches = [cases[b:b + a.batch] for b in range(0, len(cases), a.batch)]
            with ThreadPoolExecutor(a.jobs) as ex:
                for res in ex.map(lambda t: check_batch(a.lychee, "%s%d_%d" % (m, a.seed, t[0]), t[1], m == "float"), enumerate(batches)):
                    fails.extend(res)
            for c, g in fails[:12]:
                print("MISMATCH %s:\n\t%s\n   values: %s\n   lychee: %s\n   python: %s" % (m, "\n\t".join(c.body), c.note, g, c.want))
            n = len(cases)
        print("%-5s %7d cases, %d mismatches" % (m, n, len(fails)))
        bad += len(fails)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
