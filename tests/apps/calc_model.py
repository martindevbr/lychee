"""A second spreadsheet, written apart from calc.lych: random commands must give the same in both.

It knows nothing of dependencies: every question computes everything that it needs again, and a cell
that is asked for while it is being computed is in a circle.
"""
import math
import random

ERRS = ["#DIV/0!", "#VALUE!", "#REF!", "#N/A", "#NUM!", "#NAME?"]


class Bad(Exception):
    pass


class Circle(Exception):
    pass


def name(c):
    return chr(65 + c)


# A formula is a tuple: ("num", x) ("str", s) ("ref", row, col, absrow, abscol) ("range", ref, ref)
# ("neg", a) ("op", o, a, b) ("call", f, args) ("lost",)
PREC = {"=": 0, "<>": 0, "<": 0, ">": 0, "<=": 0, ">=": 0, "&": 1, "+": 2, "-": 2, "*": 3, "/": 3}


def write(n, level=0):
    k = n[0]
    if k == "num":
        return show(n[1])
    if k == "str":
        return '"' + n[1].replace('"', '""') + '"'
    if k == "ref":
        return ("$" if n[4] else "") + name(n[2]) + ("$" if n[3] else "") + str(n[1] + 1)
    if k == "range":
        return write(n[1]) + ":" + write(n[2])
    if k == "neg":
        return "-" + write(n[1], 5)
    if k == "op":
        p = PREC[n[1]]
        s = write(n[2], p) + n[1] + write(n[3], p + 1)
        return "(" + s + ")" if p < level else s
    if k == "call":
        return n[1] + "(" + ",".join(write(a) for a in n[2]) + ")"
    return "#REF!"


def show(v):
    if v is None:
        return ""
    if v is True or v is False:
        return "TRUE" if v else "FALSE"
    if isinstance(v, str):
        return v
    if v == int(v) and abs(v) < 1e15:
        return str(int(v))
    from decimal import ROUND_HALF_UP, Decimal
    s = format(Decimal(v).quantize(Decimal(1).scaleb(-10), ROUND_HALF_UP), "f")
    return s.rstrip("0").rstrip(".")


class Sheet:
    def __init__(self):
        self.cells = {}
        self.past = []

    # ---- values ----

    def value(self, p, busy):
        if p not in self.cells:
            return None
        x = self.cells[p]
        if not isinstance(x, tuple):
            return x
        if p in self.known:
            got = self.known[p]
        elif p in busy:
            raise Circle()
        else:
            try:
                got = self.eval(x, busy | {p})
                got = 0.0 if got is None else got
            except Bad as e:
                got = e
            self.known[p] = got
        if isinstance(got, Bad):
            raise Bad(*got.args)
        return got

    def num(self, v):
        if v is None:
            return 0.0
        if isinstance(v, bool):
            return float(v)
        if isinstance(v, str):
            try:
                return float(v)
            except ValueError:
                raise Bad("#VALUE!")
        return v

    def eval(self, n, busy):
        k = n[0]
        if k in ("num", "str"):
            return n[1]
        if k == "ref":
            return self.value((n[1], n[2]), busy)
        if k == "lost":
            raise Bad("#REF!")
        if k == "neg":
            return 0.0 - self.num(self.eval(n[1], busy))
        if k == "op":
            a, b = self.eval(n[2], busy), self.eval(n[3], busy)
            if n[1] == "&":
                return show(a) + show(b)
            if PREC[n[1]] == 0:
                c = self.compare(a, b)
                return {"=": c == 0, "<>": c != 0, "<": c < 0, ">": c > 0, "<=": c <= 0, ">=": c >= 0}[n[1]]
            x, y = self.num(a), self.num(b)
            if n[1] == "/":
                if y == 0:
                    raise Bad("#DIV/0!")
                return x / y
            return {"+": x + y, "-": x - y, "*": x * y}[n[1]]
        return self.call(n[1], n[2], busy)

    def compare(self, a, b):
        def settle(v, o):
            return v if v is not None else "" if isinstance(o, str) else False if isinstance(o, bool) else 0.0
        a, b = settle(a, b), settle(b, a)
        key = lambda v: (2, v) if isinstance(v, bool) else (1, v.lower()) if isinstance(v, str) else (0, v)
        x, y = key(a), key(b)
        return (x > y) - (x < y)

    def area(self, n, busy):
        (_, r1, c1, *_), (_, r2, c2, *_) = n[1], n[2]
        out = []
        for r in range(min(r1, r2), max(r1, r2) + 1):
            for c in range(min(c1, c2), max(c1, c2) + 1):
                try:
                    out.append(self.value((r, c), busy))
                except Bad as e:
                    out.append(e)
        return out

    def call(self, f, args, busy):
        if f == "IF":
            return self.eval(args[1] if self.truth(self.eval(args[0], busy)) else args[2], busy)
        if f == "IFERROR":
            try:
                return self.eval(args[0], busy)
            except Bad:
                return self.eval(args[1], busy)
        # Every argument is computed before the first of them is used.
        vals = [self.area(a, busy) if a[0] == "range" else self.eval(a, busy) for a in args]
        xs = []
        for v in vals:
            if isinstance(v, list):
                for x in v:
                    if isinstance(x, Bad) and f != "COUNT":
                        raise x
                    if isinstance(x, float):
                        xs.append(x)
            elif f != "COUNT":
                xs.append(self.num(v))
            elif isinstance(v, float):
                xs.append(v)
        if f == "COUNT":
            return float(len(xs))
        if f in ("MIN", "MAX"):
            return (min if f == "MIN" else max)(xs) if xs else 0.0
        total = 0.0
        for x in xs:
            total += x
        if f == "SUM":
            return total
        if f == "AVERAGE":
            if not xs:
                raise Bad("#DIV/0!")
            return total / len(xs)
        assert f == "ABS"
        return abs(xs[0])

    def truth(self, v):
        if isinstance(v, str):
            if v.upper() not in ("TRUE", "FALSE"):
                raise Bad("#VALUE!")
            return v.upper() == "TRUE"
        return bool(v)

    def get(self, p):
        self.known = {}
        try:
            return show(self.value(p, frozenset()))
        except Bad as e:
            return e.args[0]

    def circular(self):
        """Whether anything reads itself, or what does."""
        self.known, state = {}, {}

        def refs(n):
            if n[0] == "ref":
                yield (n[1], n[2])
            elif n[0] == "range":
                for r in range(min(n[1][1], n[2][1]), max(n[1][1], n[2][1]) + 1):
                    for c in range(min(n[1][2], n[2][2]), max(n[1][2], n[2][2]) + 1):
                        yield (r, c)
            else:
                for a in n[1:]:
                    for x in a if isinstance(a, list) else [a]:
                        if isinstance(x, tuple):
                            yield from refs(x)

        def walk(p):
            if state.get(p) == 1:
                return True
            if p in state or not isinstance(self.cells.get(p), tuple):
                return False
            state[p] = 1
            if any(walk(q) for q in refs(self.cells[p])):
                return True
            state[p] = 2
            return False
        return any(walk(p) for p in list(self.cells))

    # ---- commands ----

    def step(self):
        self.past.append(dict(self.cells))

    def shift(self, n, rows, cols):
        if n[0] == "ref":
            r, c = n[1] + (0 if n[3] else rows), n[2] + (0 if n[4] else cols)
            return ("ref", r, c, n[3], n[4]) if r >= 0 and c >= 0 else ("lost",)
        return self.walk(n, lambda x: self.shift(x, rows, cols))

    def space(self, n, at, by):
        if n[0] == "ref":
            r = n[1]
            if by < 0 and at <= r < at - by:
                return ("lost",)
            return ("ref", r + by if r >= at else r, *n[2:])
        if n[0] == "range":
            # The rows that are left of it, where they are afterwards.
            a, b = n[1], n[2]
            rows = range(min(a[1], b[1]), max(a[1], b[1]) + 1)
            left = [r + by if r >= at else r for r in rows if not (by < 0 and at <= r < at - by)]
            return ("range", ("ref", left[0], *a[2:]), ("ref", left[-1], *b[2:])) if left else ("lost",)
        return self.walk(n, lambda x: self.space(x, at, by))

    def walk(self, n, f):
        if n[0] == "range":
            a, b = f(n[1]), f(n[2])
            return ("lost",) if ("lost",) in (a, b) else ("range", a, b)
        return tuple(f(x) if isinstance(x, tuple) else [f(y) for y in x] if isinstance(x, list) else x for x in n)

    def rows(self, at, by):
        self.step()
        out = {}
        for (r, c), x in self.cells.items():
            if by < 0 and at <= r < at - by:
                continue
            out[r + by if r >= at else r, c] = self.space(x, at, by) if isinstance(x, tuple) else x
        self.cells = out


ROWS, COLS = 9, 5


def formula(r, d):
    k = r.randrange(12)
    ref = lambda: ("ref", r.randrange(ROWS), r.randrange(COLS), r.random() < 0.2, r.random() < 0.2)
    if d == 0 or k < 3:
        return r.choice([ref(), ref(), ref(), ("num", float(r.choice([0, 1, 2, 3, 10, 0.5, 0.25, 7]))), ("str", r.choice(["a", "B", 'q"t', "12"]))])
    if k == 3:
        return ("neg", formula(r, d - 1))
    if k < 8:
        return ("op", r.choice(list(PREC)), formula(r, d - 1), formula(r, d - 1))
    f = r.choice(["SUM", "MIN", "MAX", "COUNT", "AVERAGE", "IF", "IFERROR", "ABS"])
    if f == "IF":
        return ("call", f, [formula(r, d - 1) for _ in range(3)])
    if f == "IFERROR":
        return ("call", f, [formula(r, d - 1) for _ in range(2)])
    if f == "ABS":
        return ("call", f, [formula(r, d - 1)])
    return ("call", f, [("range", ref(), ref()) if r.random() < 0.7 else formula(r, d - 1) for _ in range(r.randrange(1, 4))])


def script(seed, steps=60):
    """Commands, and what they must print."""
    r, s, lines, want = random.Random(seed), Sheet(), [], []
    for _ in range(steps):
        k, p = r.randrange(20), (r.randrange(ROWS), r.randrange(COLS))
        at = name(p[1]) + str(p[0] + 1)
        if k < 12:
            s.step()
            x = r.choice([float(r.randrange(50)), r.randrange(50) / 8, "word", None]) if k < 5 else formula(r, 3)
            if x is None:
                s.cells.pop(p, None)
            else:
                s.cells[p] = x
            cmd = "set %s %s" % (at, "=" + write(x) if isinstance(x, tuple) else show(x))
        elif k < 15:
            a, b = sorted((r.randrange(ROWS), r.randrange(ROWS))), sorted((r.randrange(COLS), r.randrange(COLS)))
            s.step()
            x = s.cells.get(p)
            for row in range(a[0], a[1] + 1):
                for col in range(b[0], b[1] + 1):
                    if x is None:
                        s.cells.pop((row, col), None)
                    else:
                        s.cells[row, col] = s.shift(x, row - p[0], col - p[1]) if isinstance(x, tuple) else x
            cmd = "copy %s %s%d:%s%d" % (at, name(b[0]), a[0] + 1, name(b[1]), a[1] + 1)
        elif k < 18:
            n = r.randrange(1, 4)
            s.rows(p[0], n if k == 15 else -n)
            cmd = "%s %d %d" % ("insert" if k == 15 else "delete", p[0] + 1, n)
        elif s.past:
            s.cells = s.past.pop()
            cmd = "undo"
        else:
            continue
        if s.circular():
            # What stands beside a circle is a matter of taste: IF may not look there. Back.
            s.cells = s.past.pop() if cmd != "undo" else s.cells
            if cmd == "undo":
                break
            lines += [cmd, "undo"]
            continue
        lines.append(cmd)
        for q in sorted(s.cells):
            t = name(q[1]) + str(q[0] + 1)
            x = s.cells[q]
            for ask, answer in (("get", s.get(q)), ("formula", "=" + write(x) if isinstance(x, tuple) else show(x))):
                if r.random() < 0.3:
                    lines.append(ask + " " + t)
                    if answer:
                        want.append((ask + " " + t, answer))
    return lines, want


def same(a, b):
    """Two numbers may differ in the last of ten decimals."""
    try:
        return a == b or math.isclose(float(a), float(b), rel_tol=1e-9, abs_tol=2e-10)
    except ValueError:
        return False
