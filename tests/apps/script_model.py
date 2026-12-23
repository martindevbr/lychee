"""Random programs for script.lych, and the same programs in Python, which says what they print."""
import random

HELP = '''
import decimal
def wrap(n): return (n + (1 << 63)) % (1 << 64) - (1 << 63)
def isint(x): return type(x) is int
class Stop(Exception): pass
def add(a, b):
    if type(a) is str or type(a) is list: return a + b
    return wrap(a + b) if isint(a) and isint(b) else float(a) + float(b)
def sub(a, b): return wrap(a - b) if isint(a) and isint(b) else float(a) - float(b)
def mul(a, b): return wrap(a * b) if isint(a) and isint(b) else float(a) * float(b)
def div(a, b):
    if b == 0: raise Stop("division by zero")
    return wrap(a // b) if isint(a) and isint(b) else a / b
def mod(a, b):
    if b == 0: raise Stop("division by zero")
    return a % b
def at(xs, i):
    if type(xs) is dict:
        if i not in xs: raise Stop("no key " + text(i, True))
        return xs[i]
    if i < -len(xs) or i >= len(xs): raise Stop("index %d is outside of %d elements" % (i, len(xs)))
    return xs[i]
def put(xs, i, v):
    if type(xs) is list and (i < -len(xs) or i >= len(xs)): raise Stop("index %d is outside of %d elements" % (i, len(xs)))
    xs[i] = v
def truth(v): return v is not None and v is not False
def text(v, inside=False):
    if v is None: return "nil"
    if type(v) is bool: return "true" if v else "false"
    if type(v) is str: return '"' + v + '"' if inside else v
    if type(v) is list: return "[" + ", ".join(text(x, True) for x in v) + "]"
    if type(v) is dict:
        return "{" + ", ".join(text(k, True) + ": " + text(x, True) for k, x in sorted(v.items(), key=lambda p: type(p[0]) is int)) + "}"
    if type(v) is not float or v != v or v in (float("inf"), float("-inf")) or v == 0 or 1e-4 <= abs(v) < 1e15: return str(v)
    # Python has the same digits, and other places from which on an exponent is written.
    sign, digits, exp = decimal.Decimal(repr(v)).normalize().as_tuple()
    return "-" * sign + "%d.%se%d" % (digits[0], "".join(map(str, digits[1:])) or "0", exp + len(digits) - 1)
def show(*vs): out.append(" ".join(text(v) for v in vs))
'''


class Gen:
    """Every value has a kind: i int, f float, s str, b bool, l list of ints, m map of str to int."""

    def __init__(self, seed):
        self.r, self.n, self.mini, self.py, self.funcs = random.Random(seed), 0, [], [], []

    def name(self, p):
        self.n += 1
        return "%s%d" % (p, self.n)

    def ex(self, k, vs, d):
        """An expression of kind k in both languages."""
        r, e = self.r, lambda kind: self.ex(kind, vs, d - 1)
        own = [n for n, kind in vs if kind == k]
        if own and r.random() < 0.4 or d <= 0:
            if own:
                return (r.choice(own),) * 2
            return {"i": lambda: (str(r.randrange(100)),) * 2, "f": lambda: (r.choice(["0.5", "2.25", "10.0", "0.1"]),) * 2, "s": lambda: (r.choice(['"ab"', '"x y"', '""', '"e+z"']),) * 2,
                    "b": lambda: r.choice([("true", "True"), ("false", "False")]), "l": lambda: ("[1, 5, 3]",) * 2, "m": lambda: ('{"a": 1, "q": 2}',) * 2}[k]()
        if r.random() < 0.15:
            fs = [f for f in self.funcs if f[2] == k]
            if fs:
                f = r.choice(fs)
                args = [e(a) for a in f[1]]
                return tuple("%s(%s)" % (f[0], ", ".join(a[i] for a in args)) for i in (0, 1))
        if k in "if":
            a, b = e(k), e(r.choice("if") if k == "f" else "i")
            op, py = r.choice([("+", "add"), ("-", "sub"), ("*", "mul"), ("/", "div")] + ([("%", "mod")] if k == "i" else []))
            c = r.randrange(6)
            if k == "i" and c == 0:
                x = e(r.choice("slm"))
                return "len(%s)" % x[0], "size(%s)" % x[1]
            if k == "i" and c == 1:
                x, i = e("l"), e("i")
                more = "" if r.random() < 0.02 else " + [7, 8, 9, 4]"
                return "(%s%s)[%s %% 4]" % (x[0], more, i[0]), "at(%s%s, mod(%s, 4))" % (x[1], more, i[1])
            if k == "i" and c == 2:
                x = e("m")
                key = r.choice(["a", "q", "zz"])
                if r.random() < 0.02:
                    return "%s.%s" % (paren(x[0]), key), 'at(%s, "%s")' % (x[1], key)
                return 'get(%s, "%s")' % (x[0], key), '%s.get("%s", -1)' % (x[1], key)
            if op in "/%" and r.random() < 0.98:
                b = (str(r.randrange(1, 9)),) * 2
            return "(%s %s %s)" % (a[0], op, b[0]), "%s(%s, %s)" % (py, a[1], b[1])
        if k == "s":
            if r.randrange(2):
                x = e(r.choice("ifblm"))
                return "str(%s)" % x[0], "text(%s)" % x[1]
            a, b = e("s"), e("s")
            # Texts must not double again and again.
            return "slice(%s + %s, 0, 40)" % (a[0], b[0]), "cut(add(%s, %s))" % (a[1], b[1])
        if k == "b":
            c = r.randrange(4)
            if c == 0:
                x = e("b")
                return "!%s" % paren(x[0]), "(not truth(%s))" % x[1]
            if c == 1:
                a, b, op = e("b"), e("b"), r.choice(["&&", "||"])
                return "(%s %s %s)" % (a[0], op, b[0]), "(truth(%s) %s truth(%s))" % (a[1], {"&&": "and", "||": "or"}[op], b[1])
            kind = r.choice("ifs")
            a, b, op = e(kind), e(kind), r.choice(["<", "<=", ">", ">=", "==", "!="])
            by = ".encode()" if kind == "s" else ""
            return "(%s %s %s)" % (a[0], op, b[0]), "(%s%s %s %s%s)" % (a[1], by, op, b[1], by)
        if k == "l":
            if r.randrange(3):
                xs = [e("i") for _ in range(r.randrange(4))]
                return tuple("[%s]" % ", ".join(x[i] for x in xs) for i in (0, 1))
            a, b = e("l"), e("l")
            return "slice(sort(%s + %s), 0, 9)" % (a[0], b[0]), "sorted(%s + %s)[:9]" % (a[1], b[1])
        xs = [(r.choice("aqzbc"), e("i")) for _ in range(r.randrange(4))]
        return tuple("{%s}" % ", ".join('"%s": %s' % (n, x[i]) for n, x in xs) for i in (0, 1))

    def line(self, tab, mini, py):
        self.mini.append("\t" * tab + mini)
        if py:
            self.py.append("    " * tab + py)

    def block(self, tab, vs, n, d, ret=None, fixed=()):
        for _ in range(n):
            self.stmt(tab, vs, d, ret, fixed)

    def stmt(self, tab, vs, d, ret, fixed):
        r = self.r
        k = r.randrange(10)
        if k < 3 or not vs:
            v, kind = self.name("v"), r.choice("iiifsblm")
            x = self.ex(kind, vs, 3)
            self.line(tab, "let %s = %s" % (v, x[0]), "%s = %s" % (v, x[1]))
            vs.append((v, kind))
        elif k == 3:
            v = r.choice(vs)
            if v[0] not in fixed:
                x = self.ex(v[1], vs, 3)
                self.line(tab, "%s = %s" % (v[0], x[0]), "%s = %s" % (v[0], x[1]))
        elif k == 4:
            own = [n for n, kind in vs if kind == "l"]
            if own:
                v, x = r.choice(own), self.ex("i", vs, 2)
                if r.randrange(2):
                    self.line(tab, "if len(%s) < 20 { push(%s, %s) }" % (v, v, x[0]), "if len(%s) < 20: %s.append(%s)" % (v, v, x[1]))
                else:
                    i = r.randrange(3)
                    guard = i if r.random() < 0.95 else 0
                    self.line(tab, "if len(%s) > %d { %s[%d] = %s }" % (v, guard, v, i, x[0]), "if len(%s) > %d: put(%s, %d, %s)" % (v, guard, v, i, x[1]))
        elif k == 5:
            own = [n for n, kind in vs if kind == "m"]
            if own:
                v, x, key = r.choice(own), self.ex("i", vs, 2), r.choice(["a", "new", "z"])
                self.line(tab, "%s.%s = %s" % (v, key, x[0]), '%s["%s"] = %s' % (v, key, x[1]))
        elif k == 6 and d > 0:
            c = self.ex("b", vs, 2)
            self.line(tab, "if %s {" % c[0], "if truth(%s):" % c[1])
            self.py.append("    " * (tab + 1) + "pass")
            self.block(tab + 1, vs[:], r.randrange(1, 4), d - 1, ret, fixed)
            self.line(tab, "} else {", "else:")
            self.py.append("    " * (tab + 1) + "pass")
            self.block(tab + 1, vs[:], r.randrange(3), d - 1, ret, fixed)
            self.line(tab, "}", None)
        elif k == 7 and d > 0:
            v = self.name("i")
            x = r.choice([("range(0, %d)",) * 2, None])
            x = (x[0] % 4, x[1] % 4) if x else self.ex("l", vs, 1)
            self.line(tab, "for %s in %s {" % (v, x[0]), "for %s in %s:" % (v, x[1]))
            inner = vs[:] + [(v, "i")]
            self.block(tab + 1, inner, r.randrange(1, 4), d - 1, ret, fixed)
            c = self.ex("b", inner, 1)
            w = r.choice(["break", "continue"])
            self.line(tab + 1, "if %s { %s }" % (c[0], w), "if truth(%s): %s" % (c[1], w))
            self.line(tab, "}", None)
        elif k == 8 and ret:
            c, x = self.ex("b", vs, 2), self.ex(ret, vs, 2)
            self.line(tab, "if %s { return %s }" % (c[0], x[0]), "if truth(%s): return %s" % (c[1], x[1]))
        else:
            xs = [self.ex(r.choice("ifsblm"), vs, 2) for _ in range(r.randrange(1, 3))]
            self.line(tab, "print(%s)" % ", ".join(x[0] for x in xs), "show(%s)" % ", ".join(x[1] for x in xs))

    def program(self):
        r = self.r
        self.mini.append("fn get(m, k) { if has(m, k) { return m[k] } return -1 }")
        for _ in range(r.randrange(1, 4)):
            f, kinds, ret = self.name("f"), [r.choice("iifslm") for _ in range(r.randrange(3))], r.choice("iifsblm")
            ps = [self.name("p") for _ in kinds]
            self.line(0, "fn %s(%s) {" % (f, ", ".join(ps)), "def %s(%s):" % (f, ", ".join(ps)))
            vs = list(zip(ps, kinds))
            # A variable that an inner function changes.
            c, g = self.name("c"), self.name("g")
            self.line(1, "let %s = 0" % c, "%s = 0" % c)
            self.line(1, "let %s = fn(x) { %s = %s + x return %s }" % (g, c, c, c), "def %s(x):" % g)
            self.py += ["        nonlocal " + c, "        %s = add(%s, x)" % (c, c), "        return " + c]
            self.block(1, vs, r.randrange(2, 6), 2, ret)
            x, y = self.ex("i", vs, 2), self.ex(ret, vs, 2)
            self.line(1, "print(%s(%s), %s(1), %s)" % (g, x[0], g, c), "show(%s(%s), %s(1), %s)" % (g, x[1], g, c))
            self.line(1, "return " + y[0], "return " + y[1])
            self.line(0, "}", None)
            self.funcs.append((f, kinds, ret))
        # Python must not take a global for a local: all of this is inside a function there.
        start, vs = len(self.py), []
        self.block(0, vs, r.randrange(5, 12), 3)
        for v, _ in vs:
            self.line(0, "print(%s)" % v, "show(%s)" % v)
        main = ["def main():", "    pass"] + ["    " + l for l in self.py[start:]]
        return "\n".join(self.mini) + "\n", HELP + EXTRA + "\n".join(self.py[:start] + main + ["main()"])


EXTRA = '''
def size(x): return len(x.encode()) if type(x) is str else len(x)
def cut(s): return s.encode()[:40].decode("utf-8", "surrogateescape")
'''


def paren(s):
    return s if s.replace("_", "").isalnum() or s[0] in "[{(" else "(" + s + ")"


def expected(py):
    """What the Python program prints; an error is the last line, without the place."""
    names = {"out": []}
    try:
        exec(py, names)
    except Exception as e:
        if type(e).__name__ != "Stop":
            raise
        names["out"].append("error: " + str(e))
    return names["out"]
