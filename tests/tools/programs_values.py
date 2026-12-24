"""The names, types and values of the random programs of programs_gen.py: what an expression can be.

X is an expression with its type and a plain value that can take its place, St a statement or a
definition, with the blocks inside it.
"""
import re

INT, FLOAT, STR, BOOL, BYTE = ("int",), ("float",), ("str",), ("bool",), ("byte",)
PLAIN = [t[0] for t in (INT, FLOAT, STR, BOOL, BYTE)]

# Names that a compiler or a runtime may well use for something of its own.
FUNCS = """block chunk pages thread wake grow release move clone text slice hash show eq alloc raw step runner next collect
part item init node frame stack lock mark sweep heap queue push_all state table index load store branch loop_all
trap cell pool spill share spread pack unpack class size_of""".split()
TYPES = "Item Node Entry Block Thread List Text Map Frame State Cell Page Heap Buf Pair Range Tree Leaf Shape".split()
VARIANTS = "Dot Line Many One Two Leafy Fork Empty Full Named Open Shut Num Word".split()
WORDS = ["a", "bc", "x=1", "Hello", "seven 7", "a,b", "tail ", "0", "-12", "3.5", "[z]", "k\\\"q", "{}", "é", "日本", "line\\nbreak", ""]


class X:
    __slots__ = ("t", "parts", "zero")

    def __init__(self, t, parts, zero):
        self.t, self.parts, self.zero = t, parts, zero


class St:
    """parts for a plain statement; blocks [(head parts, [St])] for one with blocks inside."""
    __slots__ = ("parts", "blocks", "end")

    def __init__(self, parts=None, blocks=None, end="}"):
        self.parts, self.blocks, self.end = parts, blocks, end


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
        out.append(tab + s.end)


class Func:
    def __init__(self, pkg, name, params, ret, fall=False):
        self.pkg, self.name, self.params, self.ret, self.fall = pkg, name, params, ret, fall
        # The types that it changes in place, the steps it takes, the lines it prints.
        self.mut, self.cost, self.lines, self.rec, self.svc = set(), 1, 0, False, False


class Scope:
    def __init__(self, pkg, fn):
        self.pkg, self.fn = pkg, fn
        self.vars, self.frozen, self.mult, self.fall = [], set(), 1, fn.fall
        self.svc, self.quiet, self.pure = None, False, False
        # Whether break and continue have a loop to act on.
        self.loop = False
        # The type that a return gives here; none in a function without one.
        self.ret = None

    def inner(self, mult=1, fall=None):
        s = Scope(self.pkg, self.fn)
        s.vars, s.frozen, s.mult = list(self.vars), set(self.frozen), self.mult * mult
        s.fall = self.fall if fall is None else fall
        s.svc, s.quiet, s.pure, s.ret, s.loop = self.svc, self.quiet, self.pure, self.ret, self.loop
        return s


class Values:
    LIMIT = 3000

    def __init__(self, r, threads=True):
        self.r, self.threads, self.n = r, threads, 0
        self.structs, self.enums, self.funcs, self.consts = {}, {}, [], []
        self.files, self.uses = {}, {}
        # Structs with a function renew_NAME.
        self.renews = set()
        # Variables that a function literal took: they cannot be assigned any more.
        self.captured = set()
        # Whether floats may be nan or infinite, other names for packages, and packages of two files.
        self.wild, self.alias, self.halves = False, {}, set()

    # ---- names and types ----

    def new(self, p="v"):
        self.n += 1
        return "%s%d" % (p, self.n)

    def sees(self, pkg, other):
        return other in (pkg, "kit") or (pkg == "main" and other != "main") or (pkg == "right" and other == "left" and self.right_left)

    def q(self, pkg, other, name):
        """The name of something of another file, written in this one. What kit.lych has, main.lych
        may know under two names."""
        a = self.alias.get((pkg, other))
        if other == pkg or other == "kit" and (not a or self.r.randrange(2)):
            return name
        return (a or other) + "." + name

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
            return r.choice([INT, INT, INT, FLOAT, FLOAT, STR, STR, STR, BOOL, BYTE])
        if k < 9 and own:
            return r.choice(own)
        if k == 9:
            n, count = r.choice([("Duo", 2), ("Box", 1), ("Either", 2)])
            return ("n", "kit", n, tuple(self.type(pkg, d - 1, opt=n == "Duo" or n == "Either" and i == 0) for i in range(count)))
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
        vs = self.enums[t[1], t[2]]["variants"]
        return [(v, [self.subst(a, t[3]) for a in ts]) for v, ts in vs] if t[3] else vs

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
        if k in PLAIN:
            return {"int": "1", "float": "1.5", "str": '"z"', "bool": "true", "byte": "byte(1)"}[k]
        if k in ("list", "map"):
            return "make(%s%s)" % (self.ty(t, pkg), ", 0" if k == "list" else "")
        if k == "opt":
            return "none" if known else self.zero(t[1], pkg)
        if k == "fn":
            return "fn(%s) %s { return %s }" % (", ".join("p%d %s" % (i, self.ty(a, pkg)) for i, a in enumerate(t[1])), self.ty(t[2], pkg), self.zero(t[2], pkg, True))
        if self.is_struct(t):
            return "%s{%s}" % (self.ty(t, pkg), ", ".join("%s: %s" % (n, self.zero(f, pkg, True)) for n, f in self.fields(t)))
        if t[3] and not known:
            return "%s[%s]()" % (self.q(pkg, "kit", "nope"), ", ".join(self.ty(a, pkg) for a in t[3]))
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
        if k == "byte":
            return X(t, ["byte(%s)" % r.choice(["0", "7", "10", "97", "200", "255"])], z)
        if k == "opt":
            if known and (d < 0 or r.randrange(3) == 0):
                return X(t, ["none"], z)
            if d > 0 and r.randrange(5) == 0:
                return X(t, ["(odd(", self.ex(t[1], d - 1, sc), ", ", self.ex(INT, 0, sc), ") or ", self.ex(t, d - 1, sc, r.randrange(2) == 0) if r.randrange(2) and self.paths(t, sc) else "none", ")"], z)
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
                parts += [", " if i else "", n + ": ", self.ex(f, d - 1, self.without(sc, t, f), True)]
            return X(t, parts + ["}"], z)
        if t[3]:
            return self.either(t, d, sc, known)
        v, ts = r.choice(self.variants(t))
        if d <= 0 or not ts:
            return X(t, [z if ts else self.q(pkg, t[1], v)], z)
        return X(t, [self.q(pkg, t[1], v), "("] + self.commas([self.ex(a, d - 1, self.without(sc, t, a), True) for a in ts]) + [")"], z)

    def without(self, sc, t, part):
        """The scope for a part of a value of type t. One that can hold another t gets no variable
        that does: twice itself inside itself, again and again, would grow without end."""
        if t not in self.reach(part):
            return sc
        s = sc.inner()
        s.vars = [v for v in sc.vars if t not in self.reach(v[1])]
        return s

    def apart(self, sc):
        """The scope of a function value. It may be called while a list that it could change is
        gone through, so it changes nothing."""
        s = sc.inner(8, fall=False)
        s.quiet, s.pure, s.loop = True, True, False
        return s

    def closure(self, t, d, sc, typed=True):
        """A function value; what it captures is whatever is in scope."""
        s = self.apart(sc)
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
        out = [self.q(sc.pkg, p, n) for p, n, ct in self.consts if ct == t and self.sees(sc.pkg, p)]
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
        if f.name[0] == "_" and f.pkg != sc.pkg or f.svc and f.svc != sc.svc or not self.sees(sc.pkg, f.pkg) or f.mut & sc.frozen or f.mut and sc.pure:
            return False
        if f.cost * sc.mult + sc.fn.cost >= self.LIMIT:
            return False
        return not f.lines or (not sc.quiet and sc.fn.lines + f.lines * sc.mult < 60)

    def called(self, f, sc, d, given=None):
        """The parts of a call, without what handles its error. `given` has arguments by their place."""
        sc.fn.cost += f.cost * sc.mult
        sc.fn.lines += f.lines * sc.mult
        sc.fn.mut |= f.mut
        args = [(given or {}).get(i) or self.ex(a, d - 1, sc, True) for i, (_, a) in enumerate(f.params)]
        if f.rec:
            args[0] = X(INT, [str(self.r.randrange(4))], "1")
        first = f.params[0][1] if f.params else INT
        if first[0] == "n" and first[1] == f.pkg and sc.pkg in (f.pkg, "main") and not f.svc and self.r.randrange(2):
            # As a method: the name is found where the type is, unless this package has one too.
            return ["(", args[0], ").%s(" % f.name] + self.commas(args[1:]) + [")"]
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
        if r.randrange(14) == 0:
            return self.branches(t, d, sc, known)
        if k in PLAIN:
            return getattr(self, k)(d, sc)
        if k == "list" and r.randrange(12) == 0:
            return X(t, ["append(", self.ex(t, d - 1, sc, known), "[..], ", self.ex(t, d - 1, sc, known), "...)"], z)
        if k == "list":
            return self.list(t, d, sc, known)
        if t[:3] == ("n", "kit", "Box") and r.randrange(2):
            return X(t, ["boxed(", self.ex(("list", t[3][0]), d - 1, sc), ")"], z)
        if k == "map" and t[1] == "str" and t[2][0] == "list" and r.randrange(2):
            return X(t, ["group(", self.ex(t[2], d - 1, sc), ", ", self.closure(("fn", (t[2][1],), STR), d - 1, sc, typed=False), ")"], z)
        return self.lit(t, d, sc, known)

    def branches(self, t, d, sc, known):
        """`if` as a value. A branch may have a local of its own."""
        r, z = self.r, self.zero(t, sc.pkg, known)
        parts = ["(if ", self.ex(BOOL, d - 1, sc), " { "]
        if r.randrange(2):
            v, vt = self.new(), r.choice([INT, STR, t if t[0] not in ("opt", "fn") else INT])
            parts += [v + " := ", self.ex(vt, d - 1, sc), "; "]
            sc.vars.append((v, vt, False))
            parts.append(self.ex(t, d - 1, sc, known))
            sc.vars.pop()
        else:
            parts.append(self.ex(t, d - 1, sc, known))
        if r.randrange(3) == 0:
            parts += [" } else if ", self.ex(BOOL, d - 1, sc), " { ", self.ex(t, 0, sc, known)]
        return X(t, parts + [" } else { ", self.ex(t, d - 1, sc, known), " })"], z)

    def taken(self, t, d, sc):
        """Out of a container of such values, out of an optional, or from a function value."""
        r, z = self.r, self.zero(t, sc.pkg)
        how = r.randrange(6)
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
        if how == 4:
            return X(t, ["pick(", self.ex(BOOL, d - 1, sc), ", ", self.ex(t, d - 1, sc), ", ", self.ex(t, 0, sc), ")"], z)
        if how == 5:
            return X(t, ["twice(", self.ex(t, d - 1, sc), ", ", self.closure(("fn", (t,), t), d - 1, sc, typed=False), ")"], z)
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
        k = r.randrange(24)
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
            s = self.apart(sc)
            a, x = self.new("a"), self.new("x")
            s.vars += [(a, INT, False), (x, t, False)]
            body = self.ex(INT, d - 1, s)
            self.captured |= set(re.findall(r"\w+", text_of([body])))
            p = ["fold(", e(("list", t)), ", ", e(), ", (%s, %s) => (" % (a, x), body, "))"]
        elif k == 16:
            p = ["(parse_int(", e(STR), ") or ", e(), ")"]
        elif k == 17:
            p = ["find(", e(STR), ", ", e(STR), ")"]
        elif k == 21:
            # By a number that nobody knows before: small, or as long as the other.
            wide = lambda: X(INT, ["wrapping_mul(", e(), ", 7046029254386353131)"], "1")
            p = ["(", wide(), " %s (abs(" % r.choice("/%"), r.choice([e, wide])(), r.choice([" % 1000) + 1))", " >> 1) | 1))", " >> 24) | 1))"])]
        elif k == 22:
            # All 64 bits are in use.
            p = ["wrapping_mul(", e(), ", 7046029254386353131)"]
        elif k == 20:
            p = ["((", e(), " >> 32) * (", e(), " >> 33))"]
        elif k == 19:
            p = ["int(", e(BYTE), ")"]
        elif k == 18:
            self.use(sc, "hash")
            p = ["(fnv1a(", e(STR), ") % 1000)"]
        else:
            return self.lit(INT, d, sc, False)
        return X(INT, p, "1")

    def byte(self, d, sc):
        k, e = self.r.randrange(3), lambda t: self.ex(t, d - 1, sc)
        if k == 0:
            return X(BYTE, ["byte(", e(INT), " & 255)"], "byte(1)")
        if k == 1:
            return X(BYTE, ["at(bytes(", e(STR), "), ", e(INT), ", byte(0))"], "byte(1)")
        return self.lit(BYTE, d, sc, False)

    def float(self, d, sc):
        r, e = self.r, lambda t=FLOAT: self.ex(t, d - 1, sc)
        if self.wild and r.randrange(3) == 0:
            return X(FLOAT, self.wild_float(d, sc), "1.5")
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
        return X(FLOAT, ["(" if self.wild and r.randrange(2) else "tame("] + p + [")"], "1.5")

    def str(self, d, sc):
        r, e = self.r, lambda t=STR: self.ex(t, d - 1, sc)
        k = r.randrange(15)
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
            p = ["fmt((" if self.wild else "fmt(tame(", e(FLOAT), "), %d)" % r.randrange(6)]
        elif k == 9:
            p = ["pad_%s(" % r.choice(["left", "right"]), e(), ", %d)" % r.randrange(12)]
        elif k == 10:
            self.use(sc, "json")
            p = ["json_encode(", self.any_of(sc, d - 1), ")"]
        elif k == 11:
            p = self.library(d, sc)
        elif k == 13:
            p = ["shown(", e(("list", BYTE)), ")"]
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
            if self.wild and r.randrange(4) == 0:
                # Only nan is not equal to itself, and what has one inside is.
                return X(BOOL, ["(", a, " == ", a, ")"], "true")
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
        if k == 3 and a == BYTE:
            return X(t, ["bytes(", self.ex(STR, d - 1, sc), ")"], z)
        if k == 3 and a[:3] == ("n", "kit", "Duo"):
            x, y = a[3]
            if y[0] not in ("opt", "fn") and x[0] not in ("opt", "fn"):
                return X(t, ["duos(", self.ex(("list", x), d - 1, sc), ", ", self.closure(("fn", (x,), y), d - 1, sc, typed=False), ")"], z)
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
