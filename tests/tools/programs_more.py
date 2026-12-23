"""More of what the random programs of programs_gen.py do: channels read with select and with a time
limit, in one thread and between several, imports under another name, packages of two files, floats
that are nan or infinite, a generic enum, and errors that go through function values.

Everything that waits is written so that its output does not depend on who is faster: the values of
each channel are gathered apart, and "timeout" means only that the program looks again.
"""
import re

from programs_values import BOOL, FLOAT, INT, STR, St, X, Func, Values, render

# Other names for a package or a file. Some are also names of functions and of variables elsewhere.
ALIASES = ["near", "far", "k", "words", "list", "it", "left2", "std", "map2"]

KIT = [
    "enum Either[A, B] {\n\tGood(A)\n\tBad(B)\n\tBoth(A, []B)\n\tNope\n}",
    "struct Later[A, B] {\n\tname str\n\trun fn(A) B\n}",
    "fn nope[A, B]() Either[A, B] { return Nope }",
    "fn good[A, B](x A) Either[A, B] { return Good(x) }",
    "fn bad[A, B](x B) Either[A, B] { return Bad(x) }",
    # Every value for which f does not fail.
    "fn tries[A, B](xs []A, f fn(A) !B) []B {\n\tout := make([]B, 0)\n\tfor x in xs { append(out, f(x) or continue) }\n\treturn out\n}",
    "fn first_ok[A, B](xs []A, f fn(A) !B) !B {\n\tlast := \"empty\"\n\tfor x in xs {\n\t\tv := f(x) catch e {\n\t\t\tlast = cut(e + last)\n\t\t\tcontinue\n\t\t}\n\t\treturn v\n\t}\n\tfail last\n}",
    "fn sorted_out[A, B](xs []A, f fn(A) !B) []Either[B, str] {\n\tout := make([]Either[B, str], 0)\n\tfor x in xs {\n\t\tv := f(x) catch e {\n\t\t\tappend(out, Bad(e))\n\t\t\tcontinue\n\t\t}\n\t\tappend(out, Good(v))\n\t}\n\treturn out\n}",
    "fn good_of[A, B](e Either[A, B], d A) A {\n\tmatch e {\n\t\tGood(x) { return x }\n\t\tBoth(x, _) { return x }\n\t\telse { return d }\n\t}\n}",
    "fn search[T](xs []T, f fn(T) bool) ?T {\n\tfor x in xs {\n\t\tif f(x) { return x }\n\t}\n\treturn none\n}",
    # All that a channel has, waiting a little at a time.
    "fn drained[T](c chan T, ms int) []T {\n\tout := make([]T, 0)\n\twhile true {\n\t\tx := recv(c, ms) catch e {\n\t\t\tif e == \"timeout\" && ms > 0 { continue }\n\t\t\treturn out\n\t\t}\n\t\tappend(out, x)\n\t}\n\treturn out\n}",
]


class More(Values):
    # ---- nan and the infinities ----

    def wild_float(self, d, sc):
        """A float that may be anything."""
        e, k = lambda: self.ex(FLOAT, d - 1, sc), self.r.randrange(8)
        if k == 0:
            return ['(parse_float("%s") or 0.0)' % self.r.choice(["nan", "inf", "-inf", "1e308", "-0.0", "5e-324"])]
        if k == 1:
            return ["(", e(), " / 0.0)"]
        if k == 2:
            return ["sqrt(", e(), ")"]
        if k == 3:
            return ["(", e(), " %s " % self.r.choice("+-*/"), e(), ")"]
        if k == 4:
            return ["(-", e(), ")"]
        if k == 5:
            return ["%s(" % self.r.choice(["min", "max"]), e(), ", ", e(), ")"]
        if k == 6:
            return ["abs(", e(), ")"]
        self.use(sc, "math")
        return ["%s(" % self.r.choice(["ln", "exp", "atan", "cbrt", "tanh"]), e(), ")"]

    # ---- names ----

    def choose_names(self):
        """The names under which each file knows the packages, and perhaps kit.lych a second time."""
        r = self.r
        names = r.sample(ALIASES, 6)
        self.alias = {}
        for i, (pkg, other) in enumerate([("main", "left"), ("main", "right"), ("right", "left"), ("main", "kit"), ("right", "kit"), ("left", "kit")]):
            if r.randrange(2):
                self.alias[pkg, other] = names[i]
        self.halves = {p for p in ("left", "right") if r.randrange(2)}

    # ---- the generic enum ----

    def either(self, t, d, sc, known):
        a, b = t[3]
        args = ", ".join(self.ty(x, sc.pkg) for x in t[3])
        z, k = self.zero(t, sc.pkg, known), self.r.randrange(5)
        if d <= 0 or k == 0:
            return X(t, [z], z)
        if k < 3:
            how, x = self.r.choice([("good", a), ("bad", b)])
            if known and self.r.randrange(2):
                return X(t, [how.capitalize() + "(", self.ex(x, d - 1, sc, True), ")"], z)
            return X(t, ["%s[%s](" % (self.q(sc.pkg, "kit", how), args), self.ex(x, d - 1, sc, True), ")"], z)
        if known:
            return X(t, ["Both(", self.ex(a, d - 1, sc, True), ", ", self.ex(("list", b), d - 1, sc, True), ")"], z)
        return X(t, ["pick(", self.ex(BOOL, d - 1, sc), ", %s[%s]()" % (self.q(sc.pkg, "kit", "nope"), args), ", ", self.either(t, d - 1, sc, False), ")"], z)

    # ---- errors through function values ----

    def failing(self, v, t, sc, out):
        """A function value that may fail, with statements in it."""
        s = self.apart(sc)
        s.vars, s.ret, s.fall = [(n, a, False) for n, a, _ in s.vars], t[2], True
        p = self.new("p")
        s.vars.append((p, t[1][0], True))
        body = [St(["if (", self.ex(BOOL, 2, s), ') { fail cut("f ${', self.any_of(s), '}") }'])]
        body += self.block(s, self.r.randrange(1, 4)) + [St(["return ", self.ex(t[2], 2, s, True)])]
        lines = []
        render(body, 0, lines)
        self.captured |= set(re.findall(r"\w+", " ".join(lines)))
        head = "%s := fn(%s %s) !%s {" % (v, p, self.ty(t[1][0], sc.pkg), self.ty(t[2], sc.pkg))
        out.append(St(blocks=[([head], body)]))

    def risky(self, sc, out):
        r = self.r
        a, b, f = self.type(sc.pkg, 1, False), self.type(sc.pkg, 1), self.new("f")
        self.failing(f, ("fn", (a,), b), sc, out)
        v, lb = self.new(), self.ty(b, sc.pkg)
        xs = lambda: self.ex(("list", a), 2, sc, True)
        how = r.randrange(6)
        if how == 0 and b[0] != "opt":
            out.append(St(["%s := tries(" % v, xs(), ", %s)" % f]))
            t = ("list", b)
        elif how == 1:
            out.append(St(["var %s %s = first_ok(" % (v, lb), xs(), ", %s)" % f, *(["?"] if sc.fall else [" or ", self.ex(b, 1, sc, True)])]))
            t = b
        elif how == 2:
            t = ("list", ("n", "kit", "Either", (b, STR)))
            out.append(St(["%s := sorted_out(" % v, xs(), ", %s)" % f]))
        elif how == 3:
            t, e, s = b, self.new("e"), sc.inner(fall=False)
            s.vars.append((e, STR, False))
            tail = [St(["return ", self.ex(sc.ret, 1, s, True)])] if sc.ret and r.randrange(3) == 0 else [St(["(", self.ex(b, 1, s, True), ")"])]
            out.append(St(["var %s %s = " % (v, lb), self.ex(b, 0, sc, True)]))
            out.append(St(blocks=[(["%s = %s(" % (v, f), self.ex(a, 1, sc, True), ") catch %s {" % e], self.block(s, r.randrange(1, 3)) + tail)]))
        elif how == 4:
            # From one function value into another, and out of that by ?.
            t, g, p = b, self.new("f"), self.new("p")
            out.append(St(["%s := fn(%s %s) !%s { return %s(%s)? }" % (g, p, self.ty(a, sc.pkg), lb, f, p)]))
            out.append(St(["var %s %s = %s(" % (v, lb, g), self.ex(a, 1, sc, True), ") or %s(" % f, self.ex(a, 1, sc, True), ") or ", self.ex(b, 1, sc, True)]))
        else:
            t = ("opt", STR)
            out.append(St(["%s := error_of(%s(" % (v, f), self.ex(a, 1, sc, True), "))"]))
        sc.vars.append((v, t, True))

    def leave(self, sc, out):
        """A value or away: or continue, or break, or return, or fail."""
        r, t = self.r, self.type(sc.pkg, 1, False)
        ways = (["break", "continue"] if sc.loop else []) + ([["return ", self.ex(sc.ret, 1, sc, True)]] if sc.ret else [])
        if sc.fall:
            ways.append(['fail cut("left ${', self.any_of(sc), '}")'])
        if not ways:
            return
        o = self.paths(("opt", t), sc)
        src = X(("opt", t), [r.choice(o)], "") if o else None
        if not src:
            la, p = self.type(sc.pkg, 1, False), None
            t = la
            src = X(("opt", t), ["search(", self.ex(("list", t), 2, sc), ", ", self.closure(("fn", (t,), BOOL), 1, sc, typed=False), ")"], "")
        w = r.choice(ways)
        v = self.new()
        out.append(St(["%s := " % v, *src.parts, " or ", *([w] if isinstance(w, str) else w)]))
        sc.vars.append((v, t, True))

    def holder(self, sc, out):
        """Function values in a struct, a list and a map, and called out of them."""
        t = ("fn", (self.type(sc.pkg, 1, False),), self.type(sc.pkg, 1))
        v, k, ta = self.new("h"), self.r.randrange(3), self.ty(t, sc.pkg)
        f, g = self.closure(t, 2, sc), self.closure(t, 2, sc)
        if k == 0:
            out.append(St(["%s := %s[%s, %s]{name: \"%s\", run: " % (v, self.q(sc.pkg, "kit", "Later"), self.ty(t[1][0], sc.pkg), self.ty(t[2], sc.pkg), v), f, "}"]))
            sc.vars.append((v + ".run", t, False))
        elif k == 1:
            out.append(St(["%s := [" % v, f, ", ", g, "]"]))
            sc.vars += [(v + "[0]", t, False), (v + "[1]", t, False)]
        else:
            out.append(St(["%s := make(map[str]%s)" % (v, ta)]))
            out.append(St(['%s["a"] = ' % v, f]))
            sc.vars.append((v + '["a"]', t, False))

    # ---- channels ----

    def channels(self, sc, out):
        """Two channels in one thread, read by select until nothing is left."""
        r = self.r
        a, b = self.type(sc.pkg, 1), self.type(sc.pkg, 1)
        c, d, n, s = self.new("c"), self.new("c"), self.new("w"), self.new("s")
        for ch, t in ((c, a), (d, b)):
            out.append(St(["%s := make(chan %s%s)" % (ch, self.ty(t, sc.pkg), r.choice(["", ", 3"]))]))
            out += [St(["send(%s, " % ch, self.ex(t, 2, sc, True), ")"]) for _ in range(r.randrange(4))]
        shut = r.randrange(3) == 0
        if shut:
            out.append(St(["close(%s)" % r.choice([c, d])]))
        arms = []
        for i, (ch, t) in enumerate(((c, a), (d, b))):
            v, e, inner, lost = self.new(), self.new("e"), sc.inner(3), sc.inner(3)
            lost.vars.append((e, STR, False))
            inner.loop = lost.loop = True
            body = [St(blocks=[(["%s := recv(%s%s) catch %s {" % (v, ch, r.choice(["", ", 0", ", 50"]), e)], ([self.show(lost, X(STR, [e], '"z"'))] if not sc.quiet else []) + self.block(lost, r.randrange(2)) + [St(["break"])])])]
            inner.vars.append((v, t, True))
            arms.append((["%sif %s == %d {" % ("} else " if i else "", s, i)], body + self.block(inner, r.randrange(1, 3))))
        arms.append((["} else {"], [St(["break"])]))
        out.append(St(["%s := 0" % n]))
        out.append(St(blocks=[(["while %s < 6 {" % n], [St(["%s += 1" % n]), St(["%s := select(%s, %s, %s)" % (s, c, d, r.choice(["0", "0", "1"]))]), St(blocks=arms)])]))
        if not sc.quiet:
            out.append(self.show(sc, X(INT, ["select(%s, %s, 0)" % (d, c)], "1")))
            out.append(self.show(sc, X(("opt", STR), ["error_of(recv(%s, 0))" % c], '"z"')))

    def relay(self, sc, defs, k):
        """Threads with a channel each, gathered by one select that also gives up waiting now and then."""
        r = self.r
        a, b, c = self.type("main", 2, False), self.type("main", 2), self.type("main", 1)
        w, u = self.aside("v", a), self.aside("v", a)
        ta, tb, tc = (self.ty(t, "main") for t in (a, b, c))
        defs.append(St(blocks=[(["fn feed%d(xs []%s, outs chan %s) {" % (k, ta, tb)], [St(blocks=[(["for v in xs {"], self.block(w, 2) + [St(["send(outs, ", self.ex(b, 3, w, True), ")"])])]), St(["close(outs)"])])]))
        # Stops when told to, but not before it has done what was sent before.
        work = self.block(u, 1) + [St(["send(outs, ", self.ex(c, 2, u, True), ")"])]
        defs.append(St(blocks=[(["fn obey%d(ins chan %s, outs chan %s, stop chan bool) {" % (k, ta, tc)], [
            St(["more := 1"]),
            St(blocks=[(["while more > 0 {"], [
                St(["i := select(ins, stop, %d)" % r.choice([1, 5, 1000])]),
                St(["if i == 1 { more = 0 }"]),
                St(blocks=[(["for v in drained(ins, 0) {"], work)])])]),
            St(["close(outs)"])])]))
        n, m = r.randrange(5), r.randrange(4)
        s = self.calm(sc)
        out = [St(["a%d := make(chan %s%s)" % (k, tb, r.choice(["", ", 1"]))]), St(["b%d := make(chan %s)" % (k, tc)]),
               St(["in%d := make(chan %s)" % (k, ta)]), St(["stop%d := make(chan bool)" % k]),
               St(["x%d := spawn(feed%d, " % (k, k), X(("list", a), ["["] + self.commas([self.ex(a, 2, s, True) for _ in range(n)]) + ["]"] if n else [self.zero(("list", a), "main")], self.zero(("list", a), "main")), ", a%d)" % k]),
               St(["y%d := spawn(obey%d, in%d, b%d, stop%d)" % ((k,) * 5)])]
        out += [St(["send(in%d, " % k, self.ex(a, 2, s, True), ")"]) for _ in range(m)]
        out += [St(["send(stop%d, true)" % k]),
                St(["as%d := make([]%s, 0)" % (k, tb)]), St(["bs%d := make([]%s, 0)" % (k, tc)]),
                St((("open_a := true\nopen_b := true\nwhile open_a || open_b {\n\ti := -1\n\tif open_a && open_b { i = select(a#, b#, %d) } else if open_a { i = 0 } else { i = 1 }\n"
                     "\tif i == 0 {\n\t\tx := recv(a#, 1) catch e {\n\t\t\tif e != \"timeout\" { open_a = false }\n\t\t\tcontinue\n\t\t}\n\t\tappend(as#, x)\n\t}\n"
                     "\tif i == 1 {\n\t\tx := recv(b#, 1) catch e {\n\t\t\tif e != \"timeout\" { open_b = false }\n\t\t\tcontinue\n\t\t}\n\t\tappend(bs#, x)\n\t}\n}") % r.choice([1, 2, 1000])).replace("#", str(k)).replace("open_", "open%d_" % k).split("@@")),
                St(["wait(x%d)" % k]), St(["wait(y%d)" % k]), St(['println("relay", as%d, bs%d)' % (k, k)]),
                St(['println("empty", drained(a%d, 1), drained(b%d, 0), select(a%d, b%d))' % (k, k, k, k)])]
        return out
