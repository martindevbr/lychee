"""Whole random programs for fuzz_programs.py: valid by construction, and they end.

A program is several files: kit.lych, whose names everybody sees, the packages left/ and right/,
whose types and functions share their names, and main.lych. It mixes structs, enums and match,
generics, optionals, errors, closures, lists, maps, texts, the modules of the library that need no
network, and threads with channels when asked for. What it computes it prints as it goes. Loops have
fixed ends, a function calls only what was written before it (or itself with a smaller number), and
each has a price, so that nothing takes long. Ints are kept where they cannot overflow and floats
where they stay finite.

The result is a tree and not a text, so that fuzz_programs.py can make a program small by
taking parts away: X is an expression with its type and a plain value to put in its place, St a
statement or a definition, with the blocks inside it.
"""
import re

INT, FLOAT, STR, BOOL = ("int",), ("float",), ("str",), ("bool",)

# Names that a compiler or a runtime may well use for something of its own.
FUNCS = """block chunk pages thread wake grow release move clone text slice hash show eq alloc raw step runner next collect
part item init node frame stack lock mark sweep heap queue push_all state table index load store branch loop_all
trap flush cell pool share spread pack unpack class size_of""".split()
TYPES = "Item Node Entry Block Thread List Text Map Frame State Cell Page Heap Buf Pair Range Tree Leaf Shape".split()
VARIANTS = "Dot Line Many One Two Leafy Fork Empty Full Named Open Shut Num Word".split()
WORDS = ["a", "bc", "x=1", "Hello", "seven 7", "a,b", "tail ", "0", "-12", "3.5", "[z]", "k\\\"q", "{}", "é", "日本", "line\\nbreak", ""]


class X:
    __slots__ = ("t", "parts", "zero")

    def __init__(self, t, parts, zero):
        self.t, self.parts, self.zero = t, parts, zero


class St:
    """parts for a plain statement; blocks [(head parts, [St])] for one with blocks inside."""
    __slots__ = ("parts", "blocks")

    def __init__(self, parts=None, blocks=None):
        self.parts, self.blocks = parts, blocks


def text_of(parts):
    return "".join(p if isinstance(p, str) else text_of(p.parts) for p in parts)


def render(sts, depth, out):
    tab = "\t" * depth
    for s in sts:
        if s.blocks is None:
            out.append(tab + text_of(s.parts).replace("\n", "\n" + tab))
            continue
        for head, body in s.blocks:
            out.append(tab + text_of(head))
            render(body, depth + 1, out)
        out.append(tab + "}")


class Func:
    def __init__(self, pkg, name, params, ret, fall=False):
        self.pkg, self.name, self.params, self.ret, self.fall = pkg, name, params, ret, fall
        # The types that it changes in place, the steps it takes, the lines it prints.
        self.mut, self.cost, self.lines, self.rec, self.svc = set(), 1, 0, False, False


class Scope:
    def __init__(self, pkg, fn):
        self.pkg, self.fn = pkg, fn
        self.vars, self.frozen, self.mult, self.fall = [], set(), 1, fn.fall
        self.svc, self.quiet = None, False

    def inner(self, mult=1, fall=None):
        s = Scope(self.pkg, self.fn)
        s.vars, s.frozen, s.mult = list(self.vars), set(self.frozen), self.mult * mult
        s.fall = self.fall if fall is None else fall
        s.svc, s.quiet = self.svc, self.quiet
        return s


class Gen:
    LIMIT = 3000

    def __init__(self, r, threads=True):
        self.r, self.threads, self.n = r, threads, 0
        self.structs, self.enums, self.funcs = {}, {}, []
        self.files, self.uses = {}, {}
        # Variables that a function literal took: they cannot be assigned any more.
        self.captured = set()

    # ---- names and types ----

    def new(self, p="v"):
        self.n += 1
        return "%s%d" % (p, self.n)

    def sees(self, pkg, other):
        return other in (pkg, "kit") or (pkg == "main" and other != "main") or (pkg == "right" and other == "left" and self.right_left)

    def q(self, pkg, other, name):
        return name if other in (pkg, "kit") else other + "." + name

    def use(self, sc, module):
        self.uses.setdefault(sc.pkg, set()).add("std/" + module)

    def ty(self, t, pkg):
        k = t[0]
        if k == "list":
            return "[]" + self.ty(t[1], pkg)
        if k == "map":
            return "map[%s]%s" % (t[1], self.ty(t[2], pkg))
        if k == "opt":
            return "?" + self.ty(t[1], pkg)
        if k == "fn":
            return "fn(%s) %s" % (", ".join(self.ty(a, pkg) for a in t[1]), self.ty(t[2], pkg))
        if k == "n":
            return self.q(pkg, t[1], t[2]) + ("[%s]" % ", ".join(self.ty(a, pkg) for a in t[3]) if t[3] else "")
        return k

    def named(self, pkg):
        return [("n", p, n, ()) for (p, n), d in list(self.structs.items()) + list(self.enums.items()) if self.sees(pkg, p) and not d.get("params")]

    def type(self, pkg, d=2, opt=True):
        r = self.r
        k = r.randrange(14)
        own = self.named(pkg)
        if d <= 0 or k < 5:
            return r.choice([INT, INT, FLOAT, STR, STR, BOOL])
        if k < 9 and own:
            return r.choice(own)
        if k == 9:
            n, count = r.choice([("Duo", 2), ("Box", 1)])
            return ("n", "kit", n, tuple(self.type(pkg, d - 1, opt=n == "Duo") for _ in range(count)))
        if k == 10 and opt:
            return ("opt", self.type(pkg, d - 1, opt=False))
        if k == 11:
            return ("map", r.choice(["str", "int"]), self.type(pkg, d - 1, opt=False))
        return ("list", self.type(pkg, d - 1, opt=False))

    def subst(self, t, args):
        if t[0] == "p":
            return args[t[1]]
        if t[0] in ("list", "opt"):
            return (t[0], self.subst(t[1], args))
        return t

    def fields(self, t):
        return [(n, self.subst(f, t[3])) for n, f in self.structs[t[1], t[2]]["fields"]]

    def variants(self, t):
        return self.enums[t[1], t[2]]["variants"]

    def is_struct(self, t):
        return t[0] == "n" and (t[1], t[2]) in self.structs

    def is_enum(self, t):
        return t[0] == "n" and (t[1], t[2]) in self.enums

    def reach(self, t, seen=None):
        """Every type that a value of this one can hold."""
        seen = set() if seen is None else seen
        if t in seen:
            return seen
        seen.add(t)
        parts = [t[-1]] if t[0] in ("list", "map", "opt") else []
        if self.is_struct(t):
            parts = [f for _, f in self.fields(t)]
        elif self.is_enum(t):
            parts = [a for _, ts in self.variants(t) for a in ts]
        for p in parts:
            self.reach(p, seen)
        return seen

    # ---- plain values ----

    def zero(self, t, pkg, known=False):
        """The shortest value of a type. `known` says that the place tells the type."""
        k = t[0]
        if k in ("int", "float", "str", "bool"):
            return {"int": "1", "float": "1.5", "str": '"z"', "bool": "true"}[k]
        if k in ("list", "map"):
            return "make(%s%s)" % (self.ty(t, pkg), ", 0" if k == "list" else "")
        if k == "opt":
            return "none" if known else self.zero(t[1], pkg)
        if k == "fn":
            return "fn(%s) %s { return %s }" % (", ".join("p%d %s" % (i, self.ty(a, pkg)) for i, a in enumerate(t[1])), self.ty(t[2], pkg), self.zero(t[2], pkg, True))
        if self.is_struct(t):
            return "%s{%s}" % (self.ty(t, pkg), ", ".join("%s: %s" % (n, self.zero(f, pkg, True)) for n, f in self.fields(t)))
        # Every enum has a variant without values.
        return self.q(pkg, t[1], next(v for v, ts in self.variants(t) if not ts))

    def commas(self, xs):
        out = []
        for i, x in enumerate(xs):
            out += ([", "] if i else []) + [x]
        return out

    def lit(self, t, d, sc, known):
        """A value written out, with expressions inside."""
        r, pkg, k = self.r, sc.pkg, t[0]
        z = self.zero(t, pkg, known)
        if k == "int":
            return X(t, [str(r.choice([0, 1, 2, 3, 7, 10, 63, 100, 255, 4096, 65535, 1 << 31, 1 << 40, r.randrange(1000), r.randrange(1 << 50)]))], z)
        if k == "float":
            return X(t, [r.choice(["0.0", "0.5", "1.0", "2.25", "0.1", "1e-7", "12345.678", "%d.%d" % (r.randrange(99), r.randrange(99))])], z)
        if k == "str":
            return X(t, ['"%s"' % r.choice(WORDS)], z)
        if k == "bool":
            return X(t, [r.choice(["true", "false"])], z)
        if k == "opt":
            if known and (d < 0 or r.randrange(3) == 0):
                return X(t, ["none"], z)
            return X(t, [self.ex(t[1], d - 1, sc)], z)
        if k == "fn":
            return self.closure(t, d, sc)
        if k == "list":
            n = r.choice([0, 1, 2, 3, 3, 4]) if d > 0 else 0
            if n == 0:
                return X(t, [z], z)
            return X(t, ["["] + self.commas([self.ex(t[1], d - 1, sc) for _ in range(n)]) + ["]"], z)
        if k == "map":
            parts = ["{"]
            for i in range(r.randrange(1, 4) if d > 0 else 0):
                parts += [", " if i else "", '"k%d": ' % (i * 3 + 1) if t[1] == "str" else "%d: " % (i * 37 + 1), self.ex(t[2], d - 1, sc)]
            return X(t, parts + ["}"], z) if len(parts) > 1 else X(t, [z], z)
        if self.is_struct(t):
            parts = [self.ty(t, pkg) + "{"]
            for i, (n, f) in enumerate(self.fields(t)):
                parts += [", " if i else "", n + ": ", self.ex(f, d - 1, sc, True)]
            return X(t, parts + ["}"], z)
        v, ts = r.choice(self.variants(t))
        if d <= 0 or not ts:
            return X(t, [z if ts else self.q(pkg, t[1], v)], z)
        return X(t, [self.q(pkg, t[1], v), "("] + self.commas([self.ex(a, d - 1, sc, True) for a in ts]) + [")"], z)

    def closure(self, t, d, sc, typed=True):
        """A function value; what it captures is whatever is in scope."""
        s = sc.inner(8, fall=False)
        s.quiet = True
        ps = [(self.new("p"), a) for a in t[1]]
        s.vars += [(n, a, False) for n, a in ps]
        body = self.ex(t[2], min(d, 2), s, typed)
        self.captured |= set(re.findall(r"\w+", text_of([body])))
        if typed:
            return X(t, ["fn(%s) %s { return " % (", ".join("%s %s" % (n, self.ty(a, sc.pkg)) for n, a in ps), self.ty(t[2], sc.pkg)), body, " }"], self.zero(t, sc.pkg))
        # The parameters get their types from the place.
        head = "%s => " % (ps[0][0] if len(ps) == 1 else "(%s)" % ", ".join(n for n, _ in ps))
        return X(t, [head + "(", body, ")"], head + self.zero(t[2], sc.pkg))

    # ---- expressions ----

    def paths(self, t, sc):
        """What is in scope and has this type: variables, and fields of structs."""
        out = []
        for n, vt, _ in sc.vars:
            if vt == t:
                out += [n, n]
            if self.is_struct(vt):
                for f, ft in self.fields(vt):
                    if ft == t:
                        out.append("%s.%s" % (n, f))
                    if self.is_struct(ft):
                        out += ["%s.%s.%s" % (n, f, g) for g, gt in self.fields(ft) if gt == t]
        return out

    def may_call(self, f, sc):
        if f.svc and f.svc != sc.svc or not self.sees(sc.pkg, f.pkg) or f.mut & sc.frozen:
            return False
        if f.cost * sc.mult + sc.fn.cost >= self.LIMIT:
            return False
        return not f.lines or (not sc.quiet and sc.fn.lines + f.lines * sc.mult < 60)

    def called(self, f, sc, d):
        """The parts of a call, without what handles its error."""
        sc.fn.cost += f.cost * sc.mult
        sc.fn.lines += f.lines * sc.mult
        sc.fn.mut |= f.mut
        args = [self.ex(a, d - 1, sc, True) for _, a in f.params]
        if f.rec:
            args[0] = X(INT, [str(self.r.randrange(4))], "1")
        return [self.q(sc.pkg, f.pkg, f.name) + "(" + ("q" + (", " if args else "") if f.svc else "")] + self.commas(args) + [")"]

    def call(self, t, d, sc):
        """A call of a function that gives a value of this type, or None."""
        fs = [f for f in self.funcs if f.ret == t and self.may_call(f, sc)]
        if not fs:
            return None
        f = self.r.choice(fs)
        c = self.called(f, sc, d)
        z = self.zero(t, sc.pkg)
        if f.fall:
            if sc.fall and self.r.randrange(2):
                return X(t, c + ["?"], z)
            return X(t, ["("] + c + [" or ", self.ex(t, 0, sc, True), ")"], z)
        return X(t, c, z)

    def ex(self, t, d, sc, known=False):
        r = self.r
        ps = self.paths(t, sc)
        z = self.zero(t, sc.pkg, known)
        if ps and (d <= 0 or r.randrange(3) == 0):
            return X(t, [r.choice(ps)], z)
        if d <= 0:
            return self.lit(t, 0, sc, known)
        if r.randrange(4) == 0:
            c = self.call(t, d, sc)
            if c:
                return c
        k = t[0]
        if r.randrange(8) == 0 and k not in ("fn", "opt"):
            x = self.taken(t, d, sc)
            if x:
                return x
        if k in ("int", "float", "str", "bool"):
            return getattr(self, k)(d, sc)
        if k == "list":
            return self.list(t, d, sc, known)
        return self.lit(t, d, sc, known)

    def taken(self, t, d, sc):
        """Out of a container of such values, out of an optional, or from a function value."""
        r, z = self.r, self.zero(t, sc.pkg)
        how = r.randrange(4)
        if how == 0:
            return X(t, ["at(", self.ex(("list", t), d - 1, sc, True), ", ", self.ex(INT, d - 1, sc), ", ", self.ex(t, 0, sc, True), ")"], z)
        if how == 1:
            o = self.paths(("opt", t), sc)
            if o:
                return X(t, ["(%s or " % r.choice(o), self.ex(t, d - 1, sc, True), ")"], z)
        if how == 2:
            m = [(p, k) for k in ("str", "int") for p in self.paths(("map", k, t), sc)]
            if m:
                p, key = r.choice(m)
                return X(t, ["(%s[" % p, self.ex((key,), d - 1, sc), "] or ", self.ex(t, 0, sc, True), ")"], z)
        if how == 3:
            f = [(n, vt) for n, vt, _ in sc.vars if vt[0] == "fn" and vt[2] == t]
            if f:
                n, vt = r.choice(f)
                return X(t, [n + "("] + self.commas([self.ex(a, d - 1, sc, True) for a in vt[1]]) + [")"], z)
        return None

    def any_of(self, sc, d=1):
        """A value of some type that can be printed and compared."""
        vs = [(n, t) for n, t, _ in sc.vars if t[0] != "fn"]
        if vs and self.r.randrange(3):
            n, t = self.r.choice(vs)
            return X(t, [n], self.zero(t, sc.pkg))
        return self.ex(self.r.choice([INT, STR, FLOAT, BOOL]), d, sc)

    def int(self, d, sc):
        r, e = self.r, lambda t=INT: self.ex(t, d - 1, sc)
        k = r.randrange(20)
        m = r.choice(["7", "10", "64", "100", "1009"])
        if k < 3:
            p = ["(", e(), " %% %s %s (" % (m, r.choice("+-*")), e(), " %% %s))" % r.choice(["13", "1000", "256"])]
        elif k < 6:
            p = ["(", e(), " %s " % r.choice("^&|"), e(), ")"]
        elif k < 8:
            p = ["wrapping_%s(" % r.choice(["add", "sub", "mul"]), e(), ", ", e(), ")"]
        elif k == 8:
            p = ["(", e(), r.choice([" / ", " % "]) + m + ")"]
        elif k == 9:
            p = ["(", e(), " %s %d)" % (r.choice([">>", "<<"]), r.randrange(1, 40))]
        elif k == 10:
            p = ["%s(" % r.choice(["min", "max"]), e(), ", ", e(), ")"]
        elif k == 11:
            p = ["len(", e(r.choice([STR, ("list", self.type(sc.pkg, 1, False)), ("map", "str", self.type(sc.pkg, 1, False))])), ")"]
        elif k == 12:
            p = ["abs(", e(), " %% %s)" % m]
        elif k == 13:
            p = ["int(tame(", e(FLOAT), "))"]
        elif k == 14:
            t = self.type(sc.pkg, 1, False)
            f = self.closure(("fn", (t,), INT), d - 1, sc, typed=False)
            # Each is cut before they are added: a sum of large ones overflows.
            p = ["sum(map(", e(("list", t)), ", ", X(f.t, [f.parts[0], f.parts[1], " % 100003)"], f.zero), "))"]
        elif k == 15:
            t = self.type(sc.pkg, 1, False)
            s = sc.inner(8, fall=False)
            s.quiet = True
            a, x = self.new("a"), self.new("x")
            s.vars += [(a, INT, False), (x, t, False)]
            body = self.ex(INT, d - 1, s)
            self.captured |= set(re.findall(r"\w+", text_of([body])))
            p = ["fold(", e(("list", t)), ", ", e(), ", (%s, %s) => (" % (a, x), body, "))"]
        elif k == 16:
            p = ["(parse_int(", e(STR), ") or ", e(), ")"]
        elif k == 17:
            p = ["find(", e(STR), ", ", e(STR), ")"]
        elif k == 18:
            self.use(sc, "hash")
            p = ["(fnv1a(", e(STR), ") % 1000)"]
        else:
            return self.lit(INT, d, sc, False)
        return X(INT, p, "1")

    def float(self, d, sc):
        r, e = self.r, lambda t=FLOAT: self.ex(t, d - 1, sc)
        k = r.randrange(9)
        if k < 3:
            p = [e(), " %s " % r.choice("+-*"), e()]
        elif k == 3:
            p = [e(), " / %s" % r.choice(["2.0", "3.0", "0.7", "1024.0"])]
        elif k == 4:
            p = ["float(", e(INT), " % 100000) * 0.5"]
        elif k == 5:
            p = ["sqrt(abs(", e(), "))"]
        elif k == 6:
            p = ["%s(" % r.choice(["min", "max"]), e(), ", ", e(), ")"]
        elif k == 7:
            self.use(sc, "math")
            p = r.choice([lambda: ["sin(", e(), ")"], lambda: ["fma(", e(), ", ", e(), ", ", e(), ")"], lambda: ["exp(-abs(", e(), "))"]])()
        else:
            return self.lit(FLOAT, d, sc, False)
        return X(FLOAT, ["tame("] + p + [")"], "1.5")

    def str(self, d, sc):
        r, e = self.r, lambda t=STR: self.ex(t, d - 1, sc)
        k = r.randrange(14)
        if k < 3:
            p = ['"%s${' % r.choice(["", "<", "v="]), self.any_of(sc, d - 1), "}%s${" % r.choice(["", "-", " "]), self.any_of(sc, d - 1), '}"']
        elif k == 3:
            p = [e(), " + ", e()]
        elif k == 4:
            p = ["%s(" % r.choice(["upper", "lower", "trim"]), e(), ")"]
        elif k == 5:
            p = ["replace(", e(), ', "%s", ' % r.choice(["a", "1", "k", "ll"]), e(), ")"]
        elif k == 6:
            p = ["join(", e(("list", r.choice([INT, STR, FLOAT]))), ', "%s")' % r.choice(["", ",", "--"])]
        elif k == 7:
            p = ["repeat(", e(), ", %d)" % r.randrange(3)]
        elif k == 8:
            p = ["fmt(tame(", e(FLOAT), "), %d)" % r.randrange(6)]
        elif k == 9:
            p = ["pad_%s(" % r.choice(["left", "right"]), e(), ", %d)" % r.randrange(12)]
        elif k == 10:
            self.use(sc, "json")
            p = ["json_encode(", self.any_of(sc, d - 1), ")"]
        elif k == 11:
            p = self.library(d, sc)
        elif k == 12:
            p = ["str(", self.any_of(sc, d - 1), ")"]
        else:
            return self.lit(STR, d, sc, False)
        return X(STR, ["cut("] + p + [")"], '"z"')

    def library(self, d, sc):
        """A text from a module of the library."""
        r, e = self.r, lambda t=STR: self.ex(t, d - 1, sc)
        k = r.randrange(8)
        self.use(sc, "big csv regex time hash encoding decimal big".split()[k])
        if k == 0:
            return ["big_text(big_%s(big(" % r.choice(["add", "mul", "sub"]), e(INT), "), big_pow(big(", e(INT), " %% 1000), %d)))" % r.randrange(9)]
        if k == 1:
            return ["csv_text([split(", e(), ', ","), [', e(), ", ", e(), "]])"]
        if k == 2:
            return ['swapped("%s", ' % r.choice(["[a-z]+", "([0-9]+)", "a|b", "^.", "[^a-z ]"]), e(), ")"]
        if k == 3:
            return ["date_iso(date_add_days(date_from_unix(abs(", e(INT), " % 4000000000)), ", e(INT), " % 5000))"]
        if k == 4:
            return ["sha256_hex(", e(), ")"]
        if k == 5:
            return ["base64_encode(bytes(", e(), "))"]
        if k == 6:
            return ["dec_fmt(dec_of_units(", e(INT), " %% 1000000, 3), %d)" % r.randrange(4)]
        return ["frac_text(frac_add(frac(", e(INT), " % 100, 7), frac(", e(INT), " % 100, 12)))"]

    def bool(self, d, sc):
        r, e = self.r, lambda t=BOOL: self.ex(t, d - 1, sc)
        k = r.randrange(10)
        if k < 3:
            t = r.choice([INT, INT, FLOAT, STR])
            p = ["(", e(t), " %s " % r.choice(["==", "!="] if t == STR else ["<", ">", "<=", ">=", "==", "!="]), e(t), ")"]
        elif k < 5:
            a = self.any_of(sc, d - 1)
            p = ["(", a, " %s " % r.choice(["==", "!="]), e(a.t), ")"]
        elif k == 5:
            p = ["(", e(), " %s " % r.choice(["&&", "||"]), e(), ")"]
        elif k == 6:
            p = ["!", e()]
        elif k == 7:
            p = ["contains(", e(STR), ", ", e(STR), ")"]
        else:
            t = self.type(sc.pkg, 1, False)
            if k == 8:
                p = ["%s(" % r.choice(["any", "all"]), e(("list", t)), ", ", self.closure(("fn", (t,), BOOL), d - 1, sc, typed=False), ")"]
            else:
                p = ["contains(", e(("list", t)), ", ", e(t), ")"]
        return X(BOOL, p, "true")

    def list(self, t, d, sc, known):
        r, k = self.r, self.r.randrange(9)
        z, a = self.zero(t, sc.pkg), t[1]
        if k < 2:
            b = self.type(sc.pkg, 1, False)
            return X(t, ["map(", self.ex(("list", b), d - 1, sc), ", ", self.closure(("fn", (b,), a), d - 1, sc, typed=False), ")"], z)
        if k == 2:
            return X(t, ["filter(", self.ex(t, d - 1, sc), ", ", self.closure(("fn", (a,), BOOL), d - 1, sc, typed=False), ")"], z)
        if k == 3 and a == STR:
            return X(t, ["split(", self.ex(STR, d - 1, sc), ', "%s")' % r.choice([",", " ", "a"])], z)
        if k == 3 and a in (INT, STR):
            m = self.paths(("map", a[0], INT), sc)
            if m:
                return X(t, ["keys(%s)" % r.choice(m)], z)
        ps = self.paths(t, sc)
        if ps and k < 7:
            return X(t, [r.choice(["@[..]", "@[min(len(@), 1)..]", "@[..min(len(@), 2)]"]).replace("@", r.choice(ps))], z)
        return self.lit(t, d, sc, known)

    # ---- statements ----

    def show(self, sc, what=None):
        sc.fn.lines += sc.mult
        return St(['println("%s", ' % self.new("#"), what or self.any_of(sc, 2), ")"])

    def block(self, sc, n):
        out = []
        for _ in range(n):
            self.stmt(sc, out)
        return out

    def stmt(self, sc, out):
        r = self.r
        sc.fn.cost += sc.mult
        k = r.randrange(30)
        if k < 6 or not sc.vars:
            t, v = self.type(sc.pkg, 2), self.new()
            if t[0] == "opt" or r.randrange(5) == 0:
                out.append(St(["var %s %s = " % (v, self.ty(t, sc.pkg)), self.ex(t, 3, sc, True)]))
            else:
                out.append(St([v + " := ", self.ex(t, 3, sc)]))
            sc.vars.append((v, t, True))
        elif k == 6:
            t = ("fn", tuple(self.type(sc.pkg, 1, False) for _ in range(r.choice([1, 1, 2]))), self.type(sc.pkg, 1))
            v = self.new("f")
            out.append(St([v + " := ", self.closure(t, 3, sc)]))
            sc.vars.append((v, t, False))
        elif k < 9:
            if not sc.quiet and sc.fn.lines + sc.mult < 40:
                out.append(self.show(sc))
        elif k < 12:
            muts = [(n, t) for n, t, m in sc.vars if m and n not in sc.frozen and n not in self.captured]
            if muts:
                v, t = r.choice(muts)
                x = self.ex(t, 3, sc, True)
                if v not in self.captured:
                    out.append(St([v + " = ", x]))
        elif k < 17:
            self.change(sc, out)
        elif k < 20:
            blocks = [(["if (", self.ex(BOOL, 2, sc), ") {"], self.block(sc.inner(), r.randrange(1, 4)))]
            if r.randrange(2):
                blocks.append((["} else {"], self.block(sc.inner(), r.randrange(1, 3))))
            out.append(St(blocks=blocks))
        elif k < 23:
            if sc.mult < 60:
                self.loop(sc, out)
        elif k == 23:
            t = self.type(sc.pkg, 2, False)
            ps = self.paths(("opt", t), sc)
            o = X(("opt", t), [r.choice(ps)], self.zero(t, sc.pkg)) if ps else self.call(("opt", t), 2, sc)
            if o:
                v, s = self.new(), sc.inner()
                s.vars.append((v, t, False))
                out.append(St(blocks=[(["if %s := (" % v, o, ") {"], self.block(s, r.randrange(1, 4))), (["} else {"], self.block(sc.inner(), 1))]))
        elif k < 26:
            self.match(sc, out)
        elif k == 26:
            if sc.fall:
                out.append(St(["if (", self.ex(BOOL, 2, sc), ') { fail cut("e ${', self.any_of(sc), '}") }']))
        elif k == 27:
            fs = [f for f in self.funcs if f.fall and self.may_call(f, sc)]
            if fs and not sc.quiet and sc.fn.lines < 30:
                f = r.choice(fs)
                c = self.called(f, sc, 2)
                v, err, s = self.new(), self.new("e"), sc.inner(fall=False)
                s.vars.append((err, STR, False))
                out.append(St(blocks=[([v + " := "] + c + [" catch %s {" % err], [self.show(sc, X(STR, [err], '"z"')), St(["(", self.ex(f.ret, 1, s, True), ")"])])]))
                sc.vars.append((v, f.ret, True))
        else:
            self.back(sc, out)

    def change(self, sc, out):
        """Changes something in place: others may refer to it."""
        r = self.r
        spots = []
        for n, t, _ in sc.vars:
            if t[0] in ("list", "map"):
                spots.append((n, t))
            if self.is_struct(t):
                for f, ft in self.fields(t):
                    if t not in self.reach(ft):
                        spots.append(("%s.%s" % (n, f), ("field", ft)))
                    if ft[0] in ("list", "map"):
                        spots.append(("%s.%s" % (n, f), ft))
        if not spots:
            return
        p, t = r.choice(spots)
        # What holds itself would never be freed.
        if t in sc.frozen or (t[0] != "field" and t in self.reach(t[-1])):
            return
        sc.fn.mut.add(t)
        k = r.randrange(6)
        if t[0] == "field":
            out.append(St([p + " = ", self.ex(t[1], 2, sc, True)]))
        elif t[0] == "map":
            if k < 4:
                out.append(St(["if len(%s) < 20 { %s[" % (p, p), self.ex((t[1],), 1, sc), "] = ", self.ex(t[2], 2, sc, True), " }"]))
            else:
                out.append(St(["delete(%s, " % p, self.ex((t[1],), 1, sc), ")"]))
        elif k < 2:
            out.append(St(["if len(%s) < 30 { append(%s, " % (p, p), self.ex(t[1], 2, sc, True), ") }"]))
        elif k == 2:
            # What is computed for the place may change the list itself, so it comes first.
            v = self.new()
            out.append(St([v + " := ", self.ex(t[1], 2, sc)]))
            out.append(St(["if len(%s) > 0 { %s[%d %% len(%s)] = %s }" % (p, p, r.randrange(9), p, v)]))
        elif k == 3:
            out.append(St(["if len(%s) > 2 { remove(%s, %d) }" % (p, p, r.randrange(3))]))
        elif k == 4:
            out.append(St(["reverse(%s)" % p]))
        else:
            s = sc.inner()
            s.frozen |= {t, ("field", t)}
            out.append(St(["sort_by(%s, " % p, self.closure(("fn", (t[1],), r.choice([INT, STR, FLOAT])), 1, s, typed=False), ")"]))

    def loop(self, sc, out):
        r = self.r
        k, n = r.randrange(5), r.randrange(1, 4)
        if k == 0:
            c = r.choice([2, 3, 5, 8])
            s, i = sc.inner(c), self.new("i")
            s.vars.append((i, INT, False))
            out.append(St(blocks=[(["for %s in 0..%d {" % (i, c)], self.block(s, n) + self.jump(s))]))
        elif k < 3:
            t = ("list", self.type(sc.pkg, 1, False)) if k == 1 else ("map", r.choice(["str", "int"]), self.type(sc.pkg, 1, False))
            s, v, i = sc.inner(10), self.new(), self.new("i")
            ps = self.paths(t, sc)
            if ps:
                src = r.choice(ps)
                # It may be known by other names: nothing in the loop changes one of this type.
                s.frozen |= {t, ("field", t), src, src.split(".")[0]}
                if k == 1 and r.randrange(2):
                    src += "[..]"
            else:
                src = self.lit(t, 1, sc, False)
            s.vars.append((v, t[-1], False))
            if k == 2 or r.randrange(2):
                s.vars.append((i, (t[1],) if k == 2 else INT, False))
                v = "%s, %s" % (i, v)
            out.append(St(blocks=[(["for %s in (" % v, src, ") {"], self.block(s, n) + self.jump(s))]))
        elif k == 3:
            i, s = self.new("w"), sc.inner(6)
            out.append(St([i + " := 0"]))
            head = ["while %s < %d && (" % (i, r.randrange(2, 7)), self.ex(BOOL, 1, s), ") {"]
            s.vars.append((i, INT, False))
            out.append(St(blocks=[(head, [St([i + " += 1"])] + self.block(s, n))]))
        else:
            # Numbers side by side, as loops over vectors take them.
            v, t, i, c = self.new(), self.new(), self.new("i"), r.choice([5, 31, 64, 67])
            x, y = r.choice(["0.5", "3.0", "-1.25"]), r.choice(["2.0", "0.1", "7.5"])
            for line in ("@ := make([]float, #, X)", "for I in 0..# { @[I] = @[I] * Y + float(I) }", "for I in 1..# { @[I] = @[I] + @[I] * X }",
                         "T := 0.0", "for I in 0..# { T += @[I] }", "T = tame(T)"):
                for a, b in (("@", v), ("#", str(c)), ("X", x), ("Y", y), ("T", t), ("I", i)):
                    line = line.replace(a, b)
                out.append(St([line]))
            sc.vars += [(v, ("list", FLOAT), True), (t, FLOAT, True)]

    def jump(self, sc):
        if self.r.randrange(4):
            return []
        return [St(["if (", self.ex(BOOL, 1, sc), ") { %s }" % self.r.choice(["break", "continue"])])]

    def match(self, sc, out):
        r = self.r
        es = [t for t in self.named(sc.pkg) if self.is_enum(t)]
        if not es:
            return
        t = r.choice(es)
        vs = self.variants(t)
        head = ["match (", self.ex(t, 2, sc), ") {"]
        some = vs[:] if r.randrange(2) else r.sample(vs, r.randrange(1, len(vs) + 1))
        arms = []
        for v, ts in some:
            s = sc.inner()
            names = [self.new() if r.randrange(5) else "_" for _ in ts]
            s.vars += [(n, a, False) for n, a in zip(names, ts) if n != "_"]
            arms.append(St(blocks=[(["%s%s {" % (v, "(%s)" % ", ".join(names) if ts else "")], self.block(s, r.randrange(1, 3)))]))
        if len(some) < len(vs):
            arms.append(St(blocks=[(["else {"], self.block(sc.inner(), 1))]))
        out.append(St(blocks=[(head, arms)]))

    def back(self, sc, out):
        """To JSON and back is the same value."""
        vs = [(n, t) for n, t, _ in sc.vars if t[0] in ("n", "list", "map")]
        if not vs or sc.mult > 10:
            return
        n, t = self.r.choice(vs)
        self.use(sc, "json")
        v = self.new()
        out.append(St(["%s := json_decode[%s](json_encode(%s)) or %s" % (v, self.ty(t, sc.pkg), n, n)]))
        if not sc.quiet:
            out.append(self.show(sc, X(BOOL, ["%s == %s" % (v, n)], "true")))
        sc.vars.append((v, t, True))

    # ---- definitions ----

    def struct(self, pkg, name):
        r = self.r
        fs = [("%s%d" % (r.choice("abnxkv"), i), self.type(pkg, 2)) for i in range(r.randrange(1, 5))]
        self.structs[pkg, name] = {"fields": fs}
        return St(blocks=[(["struct %s {" % name], [St(["%s %s" % (n, self.ty(t, pkg))]) for n, t in fs])])

    def enum(self, pkg, name, names):
        r = self.r
        me = ("n", pkg, name, ())
        vs = [(names.pop(), [])]
        for i in range(r.randrange(1, 5)):
            ts = [self.type(pkg, 1) for _ in range(r.choice([0, 1, 1, 2, 3]))]
            if r.randrange(4) == 0:
                ts.append(r.choice([me, ("list", me), ("opt", me)]))
            vs.append((names.pop(), ts))
        r.shuffle(vs)
        self.enums[pkg, name] = {"variants": vs}
        return St(blocks=[(["enum %s {" % name], [St(["%s%s" % (v, "(%s)" % ", ".join(self.ty(t, pkg) for t in ts) if ts else "")]) for v, ts in vs])])

    def tree(self, pkg, name, fn):
        """A struct that refers to itself, with what makes one and what walks through it."""
        t = ("n", pkg, name, ())
        self.structs[pkg, name] = {"fields": [("v", INT), ("s", STR), ("kids", ("list", t)), ("up", ("opt", t))], "rec": True}
        make, weigh = Func(pkg, "make_" + fn, [("n", INT), ("k", INT)], t), Func(pkg, "weigh_" + fn, [("x", t)], INT)
        make.rec, make.cost, weigh.cost = True, 40, 60
        self.funcs += [make, weigh]
        kids = self.r.randrange(1, 3)
        return [St(["struct %s {\n\tv int\n\ts str\n\tkids []%s\n\tup ?%s\n}" % (name, name, name)]),
                St(["fn make_%s(n int, k int) %s {\n\tx := %s{v: k %% 1000, s: \"t${n}\", kids: make([]%s, 0), up: none}\n\tif n > 0 {\n\t\tfor i in 0..%d { append(x.kids, make_%s(n - 1, k %% 1000 + i)) }\n\t\tx.up = make_%s(n - 1, 5)\n\t}\n\treturn x\n}" % (fn, name, name, name, kids, fn, fn)]),
                St(["fn weigh_%s(x %s) int {\n\tt := x.v %% 1000 + len(x.s)\n\tfor c in x.kids { t += weigh_%s(c) %% 100003 }\n\tif u := x.up { t = t * 3 %% 100003 + weigh_%s(u) %% 100003 }\n\treturn t\n}" % (fn, name, fn, fn)])]

    def func(self, pkg, name):
        r = self.r
        params = [(self.new("q"), self.type(pkg, 2)) for _ in range(r.randrange(1, 4))]
        f = Func(pkg, name, params, self.type(pkg, 2), fall=r.randrange(3) == 0)
        sc = Scope(pkg, f)
        sc.vars = [(n, t, True) for n, t in params]
        body, rec = [], r.randrange(5) == 0
        if rec:
            body.append(St(["if n <= 0 { return ", self.ex(f.ret, 1, sc, True), " }"]))
        body += self.block(sc, r.randrange(2, 7))
        if rec:
            v = self.new()
            body.append(St([v + " := %s(n - 1" % name] + sum([[", ", self.ex(t, 1, sc, True)] for _, t in params], []) + [")" + ("?" if f.fall else "")]))
            sc.vars.append((v, f.ret, True))
        body.append(St(["return ", self.ex(f.ret, 3, sc, True)]))
        if rec:
            params.insert(0, ("n", INT))
            f.cost, f.lines, f.rec = f.cost * 4, f.lines * 4, True
        self.funcs.append(f)
        head = "fn %s(%s) %s%s {" % (name, ", ".join("%s %s" % (n, self.ty(t, pkg)) for n, t in params), "!" if f.fall else "", self.ty(f.ret, pkg))
        return St(blocks=[([head], body)])

    # ---- threads ----

    def aside(self, var, t):
        """A scope in another thread: it sees one value, and prints nothing."""
        sc = Scope("main", Func("main", "", [], INT))
        sc.quiet, sc.vars = True, [(var, t, False)]
        return sc

    def service(self, k):
        """A thread that answers, and a function that asks it: a call that waits, usable anywhere."""
        a, b = self.type("main", 2), self.type("main", 2)
        sc = self.aside("v", a)
        ta, tb = self.ty(a, "main"), self.ty(b, "main")
        work = St(blocks=[(["for v in q.ins {"], self.block(sc, 2) + [St(["send(q.outs, ", self.ex(b, 3, sc, True), ")"])])])
        f = Func("main", "ask%d" % k, [("v", a)], b)
        f.svc, f.cost = k + 1, 30
        self.funcs.append(f)
        return [St(["struct Svc%d {\n\tins chan %s\n\touts chan %s\n}" % (k, ta, tb)]),
                St(blocks=[(["fn serve%d(q Svc%d) {" % (k, k)], [work])]),
                St(["fn ask%d(q Svc%d, v %s) %s {\n\tsend(q.ins, v)\n\treturn recv(q.outs) or %s\n}" % (k, k, ta, tb, self.zero(b, "main", True))])]

    def farm(self, sc, defs, k):
        """Several threads that take work from one channel; the results are put in order."""
        r = self.r
        a, b = self.type("main", 2, False), self.type("main", 2)
        w = self.aside("v", a)
        ta, tb = self.ty(a, "main"), self.ty(b, "main")
        defs.append(St(["struct Job%d {\n\tn int\n\tv %s\n}" % (k, ta)]))
        defs.append(St(["struct Done%d {\n\tn int\n\tv %s\n}" % (k, tb)]))
        body = [St(["v := j.v"])] + self.block(w, 2) + [St(["send(outs, Done%d{n: j.n, v: " % k, self.ex(b, 3, w, True), "})"])]
        defs.append(St(blocks=[(["fn work%d(ins chan Job%d, outs chan Done%d) {" % (k, k, k)], [St(blocks=[(["for j in ins {"], body)])])]))
        n, th = r.randrange(1, 7), r.randrange(1, 4)
        out = [St(["ins%d := make(chan Job%d%s)" % (k, k, r.choice(["", ", 2"]))]), St(["outs%d := make(chan Done%d)" % (k, k)])]
        out += [St(["t%d%d := spawn(work%d, ins%d, outs%d)" % (k, i, k, k, k)]) for i in range(th)]
        out += [St(["send(ins%d, Job%d{n: %d, v: " % (k, k, i), self.ex(a, 2, self.calm(sc), True), "})"]) for i in range(n)]
        out += [St(["close(ins%d)" % k]), St(["all%d := make([]Done%d, 0)" % (k, k)]),
                St(["for i in 0..%d { append(all%d, recv(outs%d) or Done%d{n: -1, v: %s}) }" % (n, k, k, k, self.zero(b, "main", True))]),
                St(["sort_by(all%d, d => d.n)" % k]), St(['println("farm", all%d)' % k])]
        return out + [St(["wait(t%d%d)" % (k, i)]) for i in range(th)]

    def calm(self, sc):
        """An error that left the function here would leave threads behind."""
        return sc.inner(fall=False)

    # ---- the whole ----

    def program(self):
        r = self.r
        self.right_left = r.randrange(2) == 0
        self.structs["kit", "Duo"] = {"fields": [("a", ("p", 0)), ("b", ("p", 1))], "params": 2}
        self.structs["kit", "Box"] = {"fields": [("all", ("list", ("p", 0))), ("last", ("opt", ("p", 0)))], "params": 1}
        self.uses["kit"] = {"std/regex"}
        self.files["kit"] = [St([t]) for t in (
            "struct Duo[A, B] {\n\ta A\n\tb B\n}", "struct Box[T] {\n\tall []T\n\tlast ?T\n}",
            "fn cut(s str) str { return s[..min(len(s), 80)] }",
            "fn tame(x float) float { return min(max(x, -1000000.0), 1000000.0) }",
            "fn at[T](xs []T, i int, d T) T {\n\tif len(xs) == 0 { return d }\n\treturn xs[abs(i % len(xs))]\n}",
            "fn swapped(pattern str, s str) str {\n\tre := regex_compile(pattern) catch e { return e }\n\treturn regex_replace(re, s, \"<$0>\")\n}")]
        types, funcs = r.sample(TYPES, 6), r.sample(FUNCS, len(FUNCS))
        for pkg in ("left", "right"):
            vs = r.sample(VARIANTS, len(VARIANTS))
            defs = [self.struct(pkg, types[0]), self.enum(pkg, types[1], vs)]
            if r.randrange(2):
                defs.append(self.struct(pkg, types[2]) if r.randrange(2) else self.enum(pkg, types[2], vs))
            if r.randrange(3) == 0:
                defs += self.tree(pkg, "Limb", funcs[8])
            self.files[pkg] = defs + [self.func(pkg, n) for n in funcs[:3]]
        defs = [self.struct("main", types[3]), self.enum("main", types[4], ["Red", "Green", "Blue", "Grey", "Teal", "Pink"])]
        if r.randrange(2):
            defs += self.tree("main", types[5], funcs[9])
        defs += [self.func("main", f) for f in funcs[10:10 + r.randrange(1, 4)]]
        services = range(r.randrange(3)) if self.threads else []
        for k in services:
            defs += self.service(k)
        cases = r.randrange(2, 4)
        for c in range(cases):
            sc = Scope("main", Func("main", "body%d" % c, [], INT, fall=True))
            k = r.choice(services) if services else None
            sc.svc = None if k is None else k + 1
            body = self.block(sc, r.randrange(4, 9))
            if self.threads and r.randrange(3) == 0:
                body += self.farm(sc, defs, c)
            body += self.block(sc, r.randrange(1, 5))
            body += [self.show(sc, X(t, [n], self.zero(t, "main"))) for n, t, _ in sc.vars if t[0] != "fn"]
            defs.append(St(blocks=[(["fn body%d(%s) ! {" % (c, "" if k is None else "q Svc%d" % k)], body)]))
            call = 'body%d(%s) catch e { println("error", e) }' % (c, "" if k is None else "q")
            if k is not None:
                ask = next(f for f in self.funcs if f.svc == k + 1)
                call = "q := Svc%d{ins: make(chan %s), outs: make(chan %s)}\nt := spawn(serve%d, q)\n%s\nclose(q.ins)\nwait(t)" % (k, self.ty(ask.params[0][1], "main"), self.ty(ask.ret, "main"), k, call)
            defs.append(St(blocks=[(["fn case%d() {" % c], [St([call])])]))
        self.files["main"] = defs
        self.cases = [St(["case%d()" % c]) for c in range(cases)]


def sources(gen):
    """The files of a program: name -> text."""
    out = {}
    calls = []
    render(gen.cases, 1, calls)
    for name, defs in gen.files.items():
        lines = ['import "%s"' % u for u in sorted(gen.uses.get(name, ()))]
        if name == "main":
            lines += ['import "kit.lych"', 'import "left"', 'import "right"']
        elif name != "kit":
            lines += ['import "../kit.lych"'] + (['import "../left"'] if name == "right" and gen.right_left else [])
        lines.append("")
        render(defs, 0, lines)
        if name == "main":
            lines += ["fn main() {"] + calls + ["}", 'test "all" {'] + calls + ["}"]
        out[name + ".lych" if name in ("kit", "main") else "%s/%s.lych" % (name, name)] = "\n".join(lines) + "\n"
    return out
