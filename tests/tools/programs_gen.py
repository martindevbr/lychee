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

from programs_more import KIT, More
from programs_values import BOOL, BYTE, FLOAT, FUNCS, INT, STR, St, TYPES, VARIANTS, X, Func, Scope, render, text_of


class Gen(More):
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
        k = r.randrange(39)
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
            if r.randrange(2):
                out.append(St([v + " := ", self.closure(t, 3, sc)]))
            else:
                self.literal(v, t, sc, out)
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
            ms = [(n, vt) for n, vt, _ in sc.vars if vt[0] == "map"]
            if r.randrange(2):
                # What a map has under a key, also in a map that nobody else holds.
                key = r.choice([STR, INT])
                t = self.type(sc.pkg, 1, False)
                n, vt = r.choice(ms) if ms and r.randrange(4) else (self.lit(("map", key[0], t), 2, sc, False), ("map", key[0], t))
                t = vt[2]
                at = r.choice(['"k1"', '"k4"']) if vt[1] == "str" else r.choice(["1", "38"])
                o = X(("opt", t), [n, "[", r.choice([at, self.ex((vt[1],), 1, sc)]), "]"], self.zero(t, sc.pkg))
            if o:
                v, s = self.new(), sc.inner()
                s.vars.append((v, t, False))
                out.append(St(blocks=[(["if %s := (" % v, o, ") {"], self.block(s, r.randrange(1, 4))), (["} else {"], self.block(sc.inner(), 1))]))
        elif k < 26:
            self.match(sc, out)
        elif k == 26:
            if sc.ret and r.randrange(2):
                out.append(St(["if (", self.ex(BOOL, 2, sc), ") { return ", self.ex(sc.ret, 1, sc, True), " }"]))
            elif sc.fall:
                out.append(St(["if (", self.ex(BOOL, 2, sc), ') { fail cut("e ${', self.any_of(sc), '}") }']))
        elif k == 27 and r.randrange(2):
            self.late(sc, out)
        elif k == 27:
            fs = [f for f in self.funcs if f.fall and self.may_call(f, sc)]
            if fs and not sc.quiet and sc.fn.lines < 30:
                f = r.choice(fs)
                c = self.called(f, sc, 2)
                v, err, s = self.new(), self.new("e"), sc.inner(fall=False)
                s.vars.append((err, STR, False))
                out.append(St(blocks=[([v + " := "] + c + [" catch %s {" % err], [self.show(sc, X(STR, [err], '"z"'))] + self.block(s, r.randrange(3)) + [St(["(", self.ex(f.ret, 1, s, True), ")"])])]))
                sc.vars.append((v, f.ret, True))
        elif k < 30:
            self.back(sc, out)
        elif k < 32:
            self.over(sc, out)
        elif k < 35:
            self.risky(sc, out)
        elif k < 37:
            self.leave(sc, out)
        elif k == 37:
            self.holder(sc, out)
        elif sc.mult < 40:
            self.channels(sc, out)

    def late(self, sc, out):
        """An argument whose variable gets another value while the next argument is computed."""
        muts = [(n, t) for n, t, m in sc.vars if m and t[0] not in ("fn", "opt") and n not in sc.frozen and n not in self.captured]
        if not muts:
            return
        v, t = self.r.choice(muts)
        b, s = self.type(sc.pkg, 1, False), sc.inner(fall=False)
        new, got, value, first = self.ex(t, 2, s, True), self.new(), self.ex(b, 1, s, True), self.ex(b, 1, s)
        if v in self.captured:
            return
        # Every way of running it would be wrong in the same way here, so the program itself looks.
        old = self.new()
        out.append(St(["%s := %s" % (old, v)]))
        out.append(St(blocks=[([got + " := both(%s, odd(" % v, first, ", %d) catch e {" % self.r.randrange(4)], [St([v + " = ", new]), St(["(", value, ")"])])], end="})"))
        out.append(St(['if !starts_with(%s, kept(%s, 1)) { println("WRONG", %s, %s) }' % (got, old, got, old)]))
        sc.vars.append((got, STR, True))
        if not sc.quiet and sc.fn.lines + sc.mult < 50:
            out.append(self.show(sc, X(STR, [got], '"z"')))

    def over(self, sc, out):
        """What a field had is in use after a call that may have given it another value."""
        r = self.r
        own = [(v, t) for v, t, _ in sc.vars if t in self.renews and not sc.pure and not any(("field", ft) in sc.frozen for _, ft in self.fields(t))]
        if own and r.randrange(2):
            v, t = r.choice(own)
            sc.fn.mut |= {("field", ft) for _, ft in self.fields(t)}
            olds = [(self.new(), n, ft) for n, ft in self.fields(t) if ft[0] not in ("fn", "opt")]
            out += [St(["%s := %s.%s" % (o, v, n)]) for o, n, _ in olds]
            out.append(St([self.q(sc.pkg, t[1], "renew_" + t[2].lower()) + "(%s, " % v, self.lit(t, 2, sc, True), ", 2)"]))
            sc.vars += [(o, ft, True) for o, _, ft in olds]
            if not sc.quiet and sc.fn.lines + sc.mult < 50:
                out += [self.show(sc, X(ft, [o], self.zero(ft, sc.pkg))) for o, _, ft in olds]
            return
        fs = [(f, i, v) for f in self.funcs if f.mut and self.may_call(f, sc) for i, (_, t) in enumerate(f.params)
              for v, vt, _ in sc.vars if vt == t and self.is_struct(t) and any(("field", ft) in f.mut for _, ft in self.fields(t))]
        if not fs:
            return
        f, i, v = r.choice(fs)
        c = self.called(f, sc, 1, {i: X(f.params[i][1], [v], self.zero(f.params[i][1], sc.pkg))})
        z = X(f.ret, c, self.zero(f.ret, sc.pkg)) if not f.fall else X(f.ret, ["("] + c + [" or ", self.ex(f.ret, 0, sc, True), ")"], self.zero(f.ret, sc.pkg))
        olds = [(self.new(), "%s.%s" % (v, n), ft) for n, ft in self.fields(f.params[i][1]) if ft[0] not in ("fn", "opt")]
        out += [St(["%s := %s" % (o, p)]) for o, p, _ in olds]
        x = self.new()
        out.append(St(["var %s %s = " % (x, self.ty(f.ret, sc.pkg)), z]))
        if not sc.quiet and sc.fn.lines + sc.mult < 50:
            out += [self.show(sc, X(BOOL, ["%s == %s" % (o, p)], "true")) for o, p, _ in olds]
            out += [self.show(sc, X(ft, [o], self.zero(ft, sc.pkg))) for o, _, ft in olds]
        sc.vars += [(o, ft, True) for o, _, ft in olds] + [(x, f.ret, True)]

    def literal(self, v, t, sc, out):
        """A function value with statements in it."""
        s = self.apart(sc)
        s.vars, s.ret = [(n, a, False) for n, a, _ in s.vars], t[2]
        ps = [(self.new("p"), a) for a in t[1]]
        s.vars += [(n, a, True) for n, a in ps]
        body = self.block(s, self.r.randrange(1, 4)) + [St(["return ", self.ex(t[2], 2, s, True)])]
        lines = []
        render(body, 0, lines)
        self.captured |= set(re.findall(r"\w+", " ".join(lines)))
        head = "%s := fn(%s) %s {" % (v, ", ".join("%s %s" % (n, self.ty(a, sc.pkg)) for n, a in ps), self.ty(t[2], sc.pkg))
        out.append(St(blocks=[([head], body)]))

    def change(self, sc, out):
        """Changes something in place: others may refer to it."""
        r = self.r
        if sc.pure:
            return
        tables = [(self.q(sc.pkg, p, n), t) for p, n, t in self.consts if t[0] == "list" and self.sees(sc.pkg, p)]
        if tables and r.randrange(6) == 0:
            # A function changes what it takes for its own list, or one inside it.
            p, t = r.choice(tables)
            if t[1][0] == "list" and r.randrange(3):
                if r.randrange(2):
                    v = self.new()
                    out.append(St(blocks=[(["for %s in %s {" % (v, p)], [St(["append(%s, " % v, self.ex(t[1][1], 1, sc), ")"])])]))
                    return
                p, t = p + "[0]", t[1]
            v = self.new()
            how = r.randrange(3)
            if how == 0:
                out.append(St(["%s := emptied(%s)" % (v, p)]))
                sc.vars.append((v, t, True))
            elif how == 1:
                out.append(St(["refill(%s, " % p, self.ex(t[1], 1, sc), ")"]))
            else:
                out.append(St(["%s := moved(%s, " % (v, p), self.ex(t[1], 1, sc), ", 0)"]))
                sc.vars.append((v, STR, True))
            return
        spots = []
        for n, t, _ in sc.vars:
            if t[0] in ("list", "map"):
                spots.append((n, t))
                if t[0] == "list" and self.is_struct(t[1]):
                    spots += [("%s[%d %% len(%s)].%s" % (n, r.randrange(9), n, f), ("field", ft, n)) for f, ft in self.fields(t[1]) if t[1] not in self.reach(ft)]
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
        if t[:2] in sc.frozen or t in sc.frozen or (t[0] != "field" and t in self.reach(t[-1])):
            return
        sc.fn.mut.add(t[:2] if t[0] == "field" else t)
        k = r.randrange(6)
        if len(t) > 2 and t[0] == "field":
            v = self.new()
            out.append(St(["var %s %s = " % (v, self.ty(t[1], sc.pkg)), self.ex(t[1], 2, sc, True)]))
            out.append(St(["if len(%s) > 0 { %s = %s }" % (t[2], p, v)]))
        elif t[0] == "field":
            v = self.new() if t[1][0] not in ("opt", "fn") and r.randrange(3) == 0 else None
            if v:
                out.append(St(["%s := %s" % (v, p)]))
            out.append(St([p + " = ", self.ex(t[1], 2, sc, True)]))
            if v:
                sc.vars.append((v, t[1], True))
        elif t[0] == "map":
            if k == 0:
                # Many entries come and go: the map makes room, and grows.
                out.append(St(["churn_%s(%s, " % (t[1], p), self.ex(t[2], 1, sc), ", %d)" % r.choice([5, 13, 40, 90])]))
            elif k < 4:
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
        elif k == 3 and not sc.quiet and sc.fn.lines + sc.mult < 40:
            # The same element before and after a call that moves the list to another place.
            i = r.randrange(2)
            out.append(St(blocks=[(["if len(%s) > %d && len(%s) < 20 {" % (p, i, p)], [
                self.show(sc, X(STR, ["moved(%s, " % p, self.ex(t[1], 1, sc), ", %d)" % i], '"z"'))])]))
        elif k == 3 and r.randrange(2):
            # The last element, which may be the only one that holds it.
            v = self.new()
            if r.randrange(3) == 0 and not sc.quiet and sc.fn.lines + sc.mult < 40:
                # Read before it goes, and used when it is gone.
                out.append(St(blocks=[(["if len(%s) > 1 {" % p], [St(["%s := %s[len(%s) - 1]" % (v, p, p)]), St(["pop(%s)" % p]), St(['others := map([1, 2, 3, 4], i => ["other ${i}"])']), St(["if len(others) == 4 { others = [] }"]), self.show(sc, X(t[1], [v], self.zero(t[1], sc.pkg)))])]))
            elif r.randrange(3) == 0:
                out.append(St(["%s := emptied(%s)" % (v, p)]))
                sc.vars.append((v, t, True))
            else:
                out.append(St(["var %s %s = " % (v, self.ty(t[1], sc.pkg)), self.ex(t[1], 1, sc, True)]))
                out.append(St([r.choice(["if len(%s) > 0 { %s = pop(%s) }" % (p, v, p), "if len(%s) > 1 { pop(%s) }" % (p, p)])]))
                sc.vars.append((v, t[1], True))
        elif k == 3:
            out.append(St(["if len(%s) > 2 { remove(%s, %d) }" % (p, p, r.randrange(3))]))
        elif k == 4 and r.randrange(2):
            out.append(St(["reverse(%s)" % p]))
        elif k == 4:
            # What was in the list is still in use when a call has emptied it.
            v = self.new()
            out.append(St(["%s := at(%s, %d, " % (v, p, r.randrange(3)), self.ex(t[1], 0, sc), ")"]))
            out.append(St(["refill(%s, " % p, self.ex(t[1], 1, sc), ")"]))
            sc.vars.append((v, t[1], True))
            if not sc.quiet and sc.fn.lines + sc.mult < 40:
                out.append(self.show(sc, X(t[1], [v], self.zero(t[1], sc.pkg))))
        else:
            s = sc.inner()
            s.frozen |= {t, ("field", t)}
            out.append(St(["sort_by(%s, " % p, self.closure(("fn", (t[1],), r.choice([INT, STR, FLOAT, BOOL, BYTE] + [("list", k) for k in (INT, STR, FLOAT, BOOL, BYTE)])), 1, s, typed=False), ")"]))

    def loop(self, sc, out):
        r = self.r
        k, n = r.randrange(6), r.randrange(1, 4)
        within, sc = sc, sc.inner()
        sc.loop = True
        ups = [(v, t) for v, t, _ in sc.vars if self.is_struct(t) and self.structs[t[1], t[2]].get("rec")]
        if k == 5 and ups:
            # Up a tree, by an optional that ends the loop.
            (root, t), u, v, s = r.choice(ups), self.new("u"), self.new(), sc.inner(5)
            s.vars.append((v, t, False))
            out.append(St(["%s := %s.up" % (u, root)]))
            out.append(St(blocks=[(["while %s := %s {" % (v, u)], [St(["%s = %s.up" % (u, v)])] + self.block(s, n) + self.jump(s))]))
        elif k == 0:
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
            within.vars += [(v, ("list", FLOAT), True), (t, FLOAT, True)]

    def jump(self, sc):
        if self.r.randrange(4):
            return []
        return [St(["if (", self.ex(BOOL, 1, sc), ") { %s }" % self.r.choice(["break", "continue"])])]

    def match(self, sc, out):
        r = self.r
        es = [t for t in self.named(sc.pkg) if self.is_enum(t)] + [t for _, t, _ in sc.vars if self.is_enum(t) and t[3]]
        if not es:
            return
        t = r.choice(es)
        vs = self.variants(t)
        head = ["match (", self.ex(t, 2, sc), ") {"]
        some = vs[:] if r.randrange(2) else r.sample(vs, r.randrange(1, len(vs) + 1))
        arms = []
        r.shuffle(some)
        while some:
            v, ts = some.pop()
            s = sc.inner()
            names = [self.new() if r.randrange(5) else "_" for _ in ts]
            # Further variants of the arm, which give the names that all of them can give.
            n = min(len(some), r.choice([0, 0, 0, 1, 2]))
            some.sort(key=lambda x: sorted(map(str, x[1])) == sorted(map(str, ts)))
            group = [(v, ts)] + [some.pop() for _ in range(n)]
            shared = [(n, a) for n, a in zip(names, ts) if n != "_"]
            for _, us in group[1:]:
                left = list(us)
                keep = []
                for n, a in shared:
                    if a in left:
                        left.remove(a)
                        keep.append((n, a))
                shared = keep
            s.vars += [(n, a, False) for n, a in shared]
            heads = []
            for v, us in group:
                left, given = list(shared), []
                r.shuffle(left)
                for a in us:
                    hit = next((x for x in left if x[1] == a), None)
                    given.append(hit[0] if hit else "_")
                    if hit:
                        left.remove(hit)
                v = self.q(sc.pkg, t[1], v) if r.randrange(3) == 0 else v
                heads.append("%s%s" % (v, "(%s)" % ", ".join(given) if us else ""))
            arms.append(St(blocks=[([" | ".join(heads) + " {"], self.block(s, r.randrange(1, 3)))]))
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
            # nan is no nan, and comes back as none where that is possible.
            out.append(St([('if json_encode(%s) != json_encode(%s)' if self.wild else 'if %s != %s') % (v, n) + ' { println("WRONG", %s, %s) }' % (v, n)]))
        sc.vars.append((v, t, True))

    # ---- definitions ----

    def struct(self, pkg, name):
        """A struct, and a function that gives one the values of another."""
        r = self.r
        fs = [("%s%d" % (r.choice("abnxkv"), i), self.type(pkg, 2)) for i in range(r.randrange(1, 5))]
        self.structs[pkg, name] = {"fields": fs}
        self.renews.add(("n", pkg, name, ()))
        # It calls itself, so that no copy of it takes the place of a call.
        renew = "fn renew_%s(x %s, y %s, n int) {\n\tif n > 0 {\n\t\trenew_%s(x, y, n - 1)\n\t\treturn\n\t}\n%s\n}" % (name.lower(), name, name, name.lower(), "\n".join("\tx.%s = y.%s" % (n, n) for n, _ in fs))
        # One block of code from end to end, where counts of references may cancel out.
        olds = [n for n, ft in fs if ft[0] != "fn"][:2]
        give = "fn give_%s(x %s, y %s) str {\n%s\n\trenew_%s(x, y, 2)\n\treturn %s\n}" % (name.lower(), name, name, "\n".join("\told%d := x.%s" % (i, n) for i, n in enumerate(olds)), name.lower(), " + ".join("kept(old%d, 2)" % i for i in range(len(olds))))
        me = ("n", pkg, name, ())
        f = Func(pkg, "give_" + name.lower(), [("x", me), ("y", me)], STR)
        f.mut, f.cost = {("field", ft) for _, ft in fs}, 12
        self.funcs.append(f)
        # The last use of y is there only when b is false.
        once = "fn once_%s(x %s, b bool) bool {\n\ty := %s{%s}\n\treturn b || len([y]) != 1\n}" % (name.lower(), name, name, ", ".join("%s: x.%s" % (n, n) for n, _ in fs))
        self.funcs.append(Func(pkg, "once_" + name.lower(), [("x", me), ("b", BOOL)], BOOL))
        return St([renew]), St([give]), St([once]), St(blocks=[(["struct %s {" % name], [St(["%s %s" % (n, self.ty(t, pkg))]) for n, t in fs])])

    def enum(self, pkg, name, names):
        r = self.r
        me = ("n", pkg, name, ())
        vs = [(names.pop(), [])]
        for i in range(r.randrange(1, 5)):
            ts = [self.type(pkg, 1) for _ in range(r.choice([0, 1, 1, 2, 3]))]
            if r.randrange(4) == 0:
                ts.append(r.choice([me, ("list", me), ("opt", me)]))
            # Often with the values of the one before in another order, which an arm for both can name.
            if i and vs[-1][1] and r.randrange(2):
                ts = list(vs[-1][1])
                r.shuffle(ts)
            vs.append((names.pop(), ts))
        r.shuffle(vs)
        self.enums[pkg, name] = {"variants": vs}
        return St(blocks=[(["enum %s {" % name], [St(["%s%s" % (v, "(%s)" % ", ".join(self.ty(t, pkg) for t in ts) if ts else "")]) for v, ts in vs])])

    def const_list(self, pkg, name):
        """A const list. Every use of it is a list of its own as far as a program can tell."""
        r = self.r
        elem = r.choice([INT, INT, FLOAT, STR, STR, BOOL, BYTE])
        t = r.choice([("list", elem)] * 2 + [("list", ("list", elem))])

        def lit(t):
            named = [self.q(pkg, p, n) for p, n, ct in self.consts if ct == t and self.sees(pkg, p)]
            if named and r.randrange(3) == 0:
                return r.choice(named)
            if t == BYTE:
                return r.choice(["0", "7", "97", "255"])
            if t[0] != "list":
                return text_of([self.lit(t, 0, Scope(pkg, Func(pkg, "", [], INT)), False)])
            return (self.ty(t, pkg) + "{%s}" if t[1] == BYTE else "[%s]") % ", ".join(lit(t[1]) for _ in range(r.randrange(1, 6)))

        got = lit(t)
        # A name alone is no list.
        if got[-1] not in "]}":
            got = "[%s]" % got
            t = ("list", t)
        self.consts.append((pkg, name, t))
        return St(["const %s = " % name, got])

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
        sc.ret = f.ret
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

    def large(self, out):
        """A product of matrices that std/linalg shares out among threads of its own."""
        self.uses.setdefault("main", set()).add("std/linalg")
        m, a, b = self.new("m"), self.r.randrange(2, 9), self.r.randrange(2, 9)
        out.append(St(["%s := zeros(256, 256)\nfor i in 0..len(%s.data) { %s.data[i] = float(i %% %d - %d) }" % (m, m, m, a * 7 + 3, a)]))
        out.append(St(["%s = matmul(%s, %s)\nprintln(\"product\", sum(%s.data), %s.data[%d..%d])" % (m, m, m, m, m, b * 1000, b * 1000 + 4)]))

    def calm(self, sc):
        """An error that left the function here would leave threads behind."""
        return sc.inner(fall=False)

    # ---- the whole ----

    def program(self):
        r = self.r
        self.right_left, self.wild = r.randrange(2) == 0, r.randrange(3) == 0
        self.choose_names()
        self.enums["kit", "Either"] = {"variants": [("Good", [("p", 0)]), ("Bad", [("p", 1)]), ("Both", [("p", 0), ("list", ("p", 1))]), ("Nope", [])], "params": 2}
        self.structs["kit", "Duo"] = {"fields": [("a", ("p", 0)), ("b", ("p", 1))], "params": 2}
        self.structs["kit", "Box"] = {"fields": [("all", ("list", ("p", 0))), ("last", ("opt", ("p", 0)))], "params": 1}
        self.uses["kit"] = {"std/regex"}
        self.files["kit"] = [St([t]) for t in (
            "struct Duo[A, B] {\n\ta A\n\tb B\n}", "struct Box[T] {\n\tall []T\n\tlast ?T\n}",
            *KIT, "fn cut(s str) str { return s[..min(len(s), 80)] }",
            "fn tame(x float) float {\n\tif !(x > -1000000.0) { return -1000000.0 }\n\treturn min(x, 1000000.0)\n}",
            "fn at[T](xs []T, i int, d T) T {\n\tif len(xs) == 0 { return d }\n\treturn xs[abs(i % len(xs))]\n}",
            "fn refill[T](xs []T, v T) {\n\twhile len(xs) > 0 { remove(xs, len(xs) - 1) }\n\tappend(xs, v)\n}",
            "fn emptied[T](xs []T) []T {\n\tout := make([]T, 0)\n\twhile len(xs) > 0 { append(out, pop(xs)) }\n\treturn out\n}",
            "fn kept[T](x T, n int) str {\n\tif n > 0 { return kept(x, n - 1) }\n\treturn cut(str(x))\n}",
            "fn grown[T](xs []T, v T, n int) {\n\tif n > 0 { grown(xs, v, n - 1) }\n\tappend(xs, v)\n\treverse(xs)\n}",
            "fn moved[T](xs []T, v T, i int) str {\n\tif i < 0 { return moved(xs, v, -i) }\n\ta := xs[i]\n\tgrown(xs, v, 9)\n\tb := xs[i]\n\treturn kept(a, 1) + kept(b, 1)\n}",
            "fn odd[T](x T, n int) !T {\n\tif n % 2 == 1 { fail \"odd ${n}\" }\n\treturn x\n}",
            "fn both[A, B](a A, b B) str { return cut(kept(a, 1) + kept(b, 1)) }",
            "fn churn_int[T](m map[int]T, v T, n int) {\n\tfor i in 0..n {\n\t\tm[i * 5 % 23] = v\n\t\tif i % 3 > 0 { delete(m, i * 7 % 23) }\n\t}\n}",
            "fn churn_str[T](m map[str]T, v T, n int) {\n\tfor i in 0..n {\n\t\tm[\"key ${i * 5 % 23}\"] = v\n\t\tif i % 3 > 0 { delete(m, \"key ${i * 7 % 23}\") }\n\t}\n}",
            "fn pick[T](c bool, a T, b T) T {\n\tif c { return a }\n\treturn b\n}",
            "fn twice[T](x T, f fn(T) T) T { return f(f(x)) }",
            "fn boxed[T](xs []T) Box[T] {\n\tb := Box[T]{all: xs, last: none}\n\tif len(xs) > 0 { b.last = xs[len(xs) - 1] }\n\treturn b\n}",
            "fn group[T](xs []T, f fn(T) str) map[str][]T {\n\tm := make(map[str][]T)\n\tfor x in xs {\n\t\tk := f(x)\n\t\tif !has(m, k) { m[k] = make([]T, 0) }\n\t\tappend(m[k], x)\n\t}\n\treturn m\n}",
            "fn duos[A, B](xs []A, f fn(A) B) []Duo[A, B] {\n\treturn map(xs, x => Duo[A, B]{a: x, b: f(x)})\n}",
            "fn shown(bs []byte) str {\n\tout := make([]byte, 0)\n\tfor b in bs {\n\t\tif is_letter(b) { append(out, b) } else { push(out, \"${int(b)}.\") }\n\t}\n\treturn str(out)\n}",
            "fn swapped(pattern str, s str) str {\n\tre := regex_compile(pattern) catch e { return e }\n\treturn regex_replace(re, s, \"<$0>\")\n}")]
        types, funcs = r.sample(TYPES, 6), r.sample(FUNCS, len(FUNCS))
        for pkg in ("left", "right", "main"):
            self.files[pkg] = []
            for n in r.sample(["LIMIT", "SIZE", "MAX", "HEAP"], 2):
                t = r.choice([INT, FLOAT, STR])
                self.files[pkg].append(St(["const %s = " % n, self.lit(t, 0, Scope(pkg, Func(pkg, "", [], INT)), False)]))
                self.consts.append((pkg, n, t))
            for n in r.sample(["TABLE", "GRID", "WORDS", "DEEP"], 2):
                self.files[pkg].append(self.const_list(pkg, n))
        for pkg in ("left", "right"):
            vs = r.sample(VARIANTS, len(VARIANTS))
            defs = [*self.struct(pkg, types[0]), self.enum(pkg, types[1], vs)]
            if r.randrange(2):
                defs += self.struct(pkg, types[2]) if r.randrange(2) else [self.enum(pkg, types[2], vs)]
            if r.randrange(3) == 0:
                defs += self.tree(pkg, "Limb", funcs[8])
            self.files[pkg] += defs + [self.func(pkg, r.choice(["", "", "_"]) + n) for n in funcs[:3]]
        defs = [*self.struct("main", types[3]), self.enum("main", types[4], ["Red", "Green", "Blue", "Grey", "Teal", "Pink"])]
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
            if self.threads and r.randrange(3) == 0:
                body += self.relay(sc, defs, c)
            if self.threads and r.randrange(12) == 0:
                self.large(body)
            body += self.block(sc, r.randrange(1, 5))
            body += [self.show(sc, X(t, [n], self.zero(t, "main"))) for n, t, _ in sc.vars if t[0] != "fn"]
            defs.append(St(blocks=[(["fn body%d(%s) ! {" % (c, "" if k is None else "q Svc%d" % k)], body)]))
            call = 'body%d(%s) catch e { println("error", e) }' % (c, "" if k is None else "q")
            if k is not None:
                ask = next(f for f in self.funcs if f.svc == k + 1)
                call = "q := Svc%d{ins: make(chan %s), outs: make(chan %s)}\nt := spawn(serve%d, q)\n%s\nclose(q.ins)\nwait(t)" % (k, self.ty(ask.params[0][1], "main"), self.ty(ask.ret, "main"), k, call)
            tables = ", ".join(["%d" % c] + [self.q("main", p, n) for p, n, t in self.consts if t[0] == "list"])
            defs.append(St(blocks=[(["fn case%d() {" % c], [St([call]), St(["println(%s)" % tables])])]))
        self.files["main"] += defs
        self.cases = [St(["case%d()" % c]) for c in range(cases)]


def sources(gen):
    """The files of a program: name -> text."""
    out = {}
    calls = []
    render(gen.cases, 1, calls)
    for name, defs in gen.files.items():
        up = "" if name in ("kit", "main") else "../"
        lines = ['import "%s"' % u for u in sorted(gen.uses.get(name, ()))]
        lines += ['import "%skit.lych"' % up] if name != "kit" else []
        for other in ["left", "right"] if name == "main" else ["left"] if name == "right" and gen.right_left else []:
            a = gen.alias.get((name, other))
            lines.append('import "%s%s"' % (up, other) + (" as " + a if a else ""))
        if (name, "kit") in gen.alias:
            lines.append('import "%skit.lych" as %s' % (up, gen.alias[name, "kit"]))
        lines.append("")
        # A package may be two files, which know each other's names.
        for file, part in [(name, defs[::2]), ("more", defs[1::2])] if name in gen.halves else [(name, defs)]:
            text = lines[:]
            render(part, 0, text)
            if name == "main":
                text += ["fn main() {"] + calls + ["}", 'test "all" {'] + calls + ["}"]
            out[name + ".lych" if name in ("kit", "main") else "%s/%s.lych" % (name, file)] = "\n".join(text) + "\n"
    return out
