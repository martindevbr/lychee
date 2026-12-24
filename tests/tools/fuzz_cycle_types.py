"""Random programs whose types may form cycles: does the compiler know which can?

    python tests/tools/fuzz_cycle_types.py [--programs N] [--seed N] [--planted] [--lychee PATH] [--keep DIR]

A program pays for freeing cycles only when compiler/lower/cycles.lych finds a type that can be part
of one, so a type that it misses is a leak without a word. The programs here have structs, enums and
generic types that hold each other and function values in fields, optionals, lists, maps and lists
of lists, and store them in each other directly, through functions that call functions, as captured
values, and through structs of the library. Each runs as a test, which counts what is left:

  as it is              nothing may be left
  in another order      its types and functions shuffled: the same types are named, nothing is left
  LYCHEE_OPT=cycles:all the collector looks at every type: nothing is left, the same output. What it
                        frees and the run before it does not would be a type that was missed
  LYCHEE_OPT=cycles     without the collector: says whether the program made cycles at all

--planted breaks the analysis in several ways and wants each to be found; it builds a compiler for
each.
"""
import argparse
import os
import random
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
LYCHEE = os.path.join(ROOT, "target", "release", "lychee.exe" if os.name == "nt" else "lychee")
ANALYSIS = os.path.join("compiler", "lower", "cycles.lych")
PLANTED = [
    ("a function type holds what was seen so far", "if x.cx.counts[to] != PLAIN && to != tree.TY_STR {", "if x.cx.counts[to] != PLAIN && to != tree.TY_STR && len(x.kids[to]) > 0 {"),
    ("a value given to a function is still nobody else's", "				_seen_all(w, args)\n			}\n		}\n		TeCallValue", "				for a in args { _look(w, a) }\n			}\n		}\n		TeCallValue"),
    ("captured values are not seen", "			if n >= 0 && n < len(x.env) { _link(x, e.ty, x.env[n]) }\n", ""),
    ("maps are not written to", "	if name == \"__map_set\" { return 2 }\n", ""),
    ("only the first variant of an enum counts", "	for tys in x.cx.prog.enums[id - ns].vtys {\n", "	for tys in x.cx.prog.enums[id - ns].vtys[..1] {\n"),
    ("a loop is walked once", "	for _ in 0..3 {\n", "	for _ in 0..1 {\n"),
]


class Program:
    def __init__(self, seed):
        self.r = random.Random(seed)
        r = self.r
        self.ns = r.randint(2, 5)
        self.ne = r.randint(0, 2)
        self.structs = [f"S{i}" for i in range(self.ns)]
        self.enums = [f"E{i}" for i in range(self.ne)]
        self.items = ["fn zero() int { return 0 }", "fn one(x int) int { return x }", "fn same[T](x T) T { return x }",
                      "struct Pair[T] {\n\ta T\n\tb ?T\n}", "struct Hub[T] {\n\titems []T\n\tcalls []fn() int\n}",
                      "fn join_hub[T](h Hub[T], x T, f fn() int) {\n\tappend(h.items, x)\n\tappend(h.calls, f)\n}"]
        # A few types that never hold anything of the others.
        self.items.append("struct Plain {\n\tid int\n\tnames []str\n\tnext ?Plain\n}")
        self.fields = {s: [(f"f{k}", self.kind(s)) for k in range(r.randint(1, 5))] for s in self.structs}
        self.variants = {e: [self.payload() for _ in range(r.randint(1, 6))] for e in self.enums}
        for s in self.structs:
            lines = "".join(f"\t{n} {t}\n" for n, t in self.fields[s])
            self.items.append(f"struct {s} {{\n\tid int\n{lines}}}")
            given = "".join(f", {n}: {self.empty(t)}" for n, t in self.fields[s])
            self.items.append(f"fn new_{s}(id int) {s} {{ return {s}{{id: id{given}}} }}")
            self.items.append(f"fn read_{s}(x {s}) fn() int {{ return () => x.id }}")
            for n, t in self.fields[s]:
                self.setter(s, n, t)
        for e in self.enums:
            vs = "".join(f"\t{e}v{k}({', '.join(p)})\n" for k, p in enumerate(self.variants[e]))
            self.items.append(f"enum {e} {{\n\t{e}none\n{vs}}}")
        self.items.append(self.rounds())
        self.test = 'test "rounds" {\n\ttotal := 0\n\tfor i in 0..40 { total += rounds(i) }\n\tprintln(total)\n}'

    def any_type(self):
        return self.r.choice(self.structs + self.structs + self.enums)

    def kind(self, s):
        r = self.r
        t = self.any_type()
        forms = [f"?{t}", f"?{t}", f"[]{t}", f"[]{t}", f"map[str]{t}", f"map[int]{t}", f"[][]{t}", f"map[int][]{t}", f"?[]{t}", "fn() int", "fn() int", "fn(int) int",
                 "[]fn() int", "[]fn() int", "map[str]fn() int", "map[int]fn(int) int", f"?Pair[{t}]", f"[]Pair[{t}]", f"?Hub[{t}]", "?Plain", "[]Plain", "[]str", "map[str]int"]
        if t in self.enums:
            forms.append(t)
        return r.choice(forms)

    def payload(self):
        r = self.r
        return [r.choice([self.any_type(), f"[]{self.any_type()}", "fn() int", "int", "str", f"map[str]{self.any_type()}", f"?{r.choice(self.structs)}", "[]fn() int"]) for _ in range(r.randint(1, 3))]

    def empty(self, t):
        if t.startswith("?"):
            return "none"
        if t.startswith("[]"):
            return "[]"
        if t.startswith("map["):
            return f"make({t})"
        if t == "fn() int":
            return "zero"
        if t == "fn(int) int":
            return "one"
        return f"{t}none"

    def setter(self, s, n, t):
        self.items.append(f"fn set_{s}_{n}(x {s}, v {t}) {{ x.{n} = v }}")
        self.items.append(f"fn pass_{s}_{n}(x {s}, v {t}) {{ set_{s}_{n}(same(x), v) }}")
        inner = self.element(t)
        if inner and t.startswith("[]"):
            self.items.append(f"fn add_{s}_{n}(x {s}, v {inner}) {{ append(x.{n}, v) }}")
            self.items.append(f"fn addto_{s}_{n}(xs {t}, v {inner}) {{ append(xs, v) }}")
        elif inner and t.startswith("map["):
            self.items.append(f"fn add_{s}_{n}(x {s}, k {t[4:7]}, v {inner}) {{ x.{n}[k] = v }}")

    def element(self, t):
        if t.startswith("[]"):
            return t[2:]
        if t.startswith("map["):
            return t[t.index("]") + 1:]
        return None

    def value(self, t, depth=0):
        """An expression of type t made of the locals."""
        r = self.r
        if t in self.structs:
            v = f"{t.lower()}{r.randint(0, 1)}"
            return r.choice([v, v, v, f"same({v})", f"new_{t}(i)"])
        if t in self.enums:
            if depth > 2 or r.random() < 0.1:
                return f"{t}none"
            k = r.randrange(len(self.variants[t]))
            return f"{t}v{k}({', '.join(self.value(p, depth + 1) for p in self.variants[t][k])})"
        if t == "int":
            return "i"
        if t == "str":
            return '"s${i}"'
        if t == "Plain":
            return 'Plain{id: i, names: ["n${i}"]}'
        if t.startswith("?"):
            return "none" if r.random() < 0.1 else self.value(t[1:], depth)
        if t.startswith("[]"):
            if depth > 2:
                return f"make({t}, 0)"
            return f"[{', '.join(self.value(t[2:], depth + 1) for _ in range(r.randint(1, 2)))}]"
        if t.startswith("map["):
            if depth > 2:
                return f"make({t})"
            key = '"k${i}"' if t[4:7] == "str" else "i"
            return f"{{{key}: {self.value(self.element(t), depth + 1)}}}"
        if t.startswith("Pair["):
            e = t[5:-1]
            return f"Pair[{e}]{{a: {self.value(e, depth + 1)}, b: {self.value('?' + e, depth + 1)}}}"
        if t.startswith("Hub["):
            e = t[4:-1]
            return f"Hub[{e}]{{items: [{self.value(e, depth + 1)}], calls: [{self.value('fn() int', depth + 1)}]}}"
        s = r.choice(self.structs)
        v = f"{s.lower()}{r.randint(0, 1)}"
        if t == "fn() int":
            return r.choice([f"() => {v}.id", f"() => {v}.id + len(all)", f"read_{s}({v})", f"same(read_{s}({v}))", "zero"])
        if t == "fn(int) int":
            return r.choice([f"(n int) => n + {v}.id", "one"])
        raise ValueError(t)

    def rounds(self):
        r = self.r
        out = ["fn rounds(i int) int {", "\tall := make([]fn() int, 0)", "\ttotal := 0"]
        for s in self.structs:
            for k in range(2):
                # As a literal it is nobody else's until it is given away.
                given = "".join(f", {n}: {self.empty(t)}" for n, t in self.fields[s])
                out.append(f"\t{s.lower()}{k} := " + r.choice([f"new_{s}({k + 1})", f"{s}{{id: {k + 1}{given}}}"]))
        for _ in range(r.randint(3, 14)):
            s = r.choice(self.structs)
            v = f"{s.lower()}{r.randint(0, 1)}"
            n, t = r.choice(self.fields[s])
            way = r.random()
            inner = self.element(t)
            if inner and way < 0.65:
                x = self.value(inner)
                if t.startswith("[]"):
                    line = r.choice([f"append({v}.{n}, {x})", f"add_{s}_{n}({v}, {x})", f"addto_{s}_{n}({v}.{n}, {x})"])
                else:
                    key = f'"k{r.randint(0, 3)}"' if t[4:7] == "str" else str(r.randint(0, 3))
                    line = r.choice([f"{v}.{n}[{key}] = {x}", f"add_{s}_{n}({v}, {key}, {x})"])
            elif t.startswith("?Hub[") and way < 0.8:
                e = t[5:-1]
                line = f"if h := {v}.{n} {{ join_hub(h, {self.value(e)}, {self.value('fn() int')}) }}"
            else:
                x = self.value(t)
                line = r.choice([f"{v}.{n} = {x}", f"set_{s}_{n}({v}, {x})", f"pass_{s}_{n}({v}, {x})"])
            if r.random() < 0.15:
                line = f"for _ in 0..2 {{ {line} }}"
            elif r.random() < 0.1:
                line = f"if i % 2 == 0 {{ {line} }}"
            out.append("\t" + line)
            if r.random() < 0.15:
                out.append(f"\tappend(all, {self.value('fn() int')})")
            if t == "fn() int":
                out.append(f"\ttotal += {v}.{n}()")
        # A local that is new in each turn, or not: what the last turn left behind counts.
        s = r.choice(self.structs)
        for other in self.structs:
            if any(t == f"?{other}" for _, t in self.fields[other]):
                s = other
        recursive = [(n, t) for n, t in self.fields[s] if t == f"?{s}"]
        if recursive:
            n = recursive[0][0]
            out += [f"\tlast := new_{s}(5)", f"\tfor k in 0..3 {{", f"\t\tx := new_{s}(k)", f"\t\tlast.{n} = x", f"\t\tif k == 2 {{ x.{n} = {s.lower()}0 }}", "\t\tlast = x", "\t}", f"\t{s.lower()}0.{n} = last"]
            out += [f"\tturn := {s}{{id: 6{''.join(f', {n}: {self.empty(t)}' for n, t in self.fields[s])}}}", "\tfor k in 0..3 {", f"\t\tif k == 1 {{ turn.{n} = {s.lower()}1 }}", f"\t\tif k == 0 {{ {s.lower()}1.{n} = turn }}", "\t}"]
        # The same where nothing but the last write shows it: the other way goes through a literal, here or
        # in a function that builds one.
        if recursive and r.random() < 0.6:
            n = recursive[0][0]

            def literal(k, v):
                return f"{s}{{id: {k}{''.join(f', {m}: {v if m == n else self.empty(t)}' for m, t in self.fields[s])}}}"
            self.items.append(f"fn wrap_{s}(x {s}) {s} {{ return {literal(8, 'x')} }}")
            only = r.choice([0, 1, 1, 2])
            if only == 0:
                out = out[:3] + [f"\tm := {literal(7, 'none')}", f"\tw := wrap_{s}(m)", f"\tm.{n} = w"]
            elif only == 1:
                out = out[:3] + [f"\tm := {literal(7, 'none')}", f"\tvar o ?{s} = none", "\tfor k in 0..3 {", f"\t\tif k == 1 {{ m.{n} = o }}", f"\t\to = {literal(9, 'm')}", "\t}"]
            else:
                out += [f"\tm := {literal(7, 'none')}", f"\tw := wrap_{s}(m)", f"\tm.{n} = w"]
        out += ["\tfor f in all { total += f() }", "\treturn total", "}"]
        return "\n".join(out)

    def text(self, order=None):
        items = self.items[:]
        if order is not None:
            random.Random(order).shuffle(items)
        return "\n\n".join(items + [self.test]) + "\n"


def run(lychee, path, **env):
    e = dict(os.environ, LYCHEE_CYCLES="1", **env)
    r = subprocess.run([lychee, "test", path], capture_output=True, text=True, env=e, timeout=120)
    lines = (r.stdout + r.stderr).splitlines()
    types = sorted(l for l in lines if l.startswith("cyclic "))
    rest = [l for l in lines if not l.startswith(("cyclic ", "write "))]
    return r.returncode, types, rest


def check(lychee, seed, base, keep):
    """What is wrong with the program of a seed, or "", and whether it made cycles."""
    p = Program(seed)
    a = os.path.join(base, "a.lych")
    b = os.path.join(base, "b.lych")
    for path, text in ((a, p.text()), (b, p.text(seed + 1))):
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    if keep:
        shutil.copy(a, os.path.join(keep, f"{seed}a.lych"))
        shutil.copy(b, os.path.join(keep, f"{seed}b.lych"))
    code, types, out = run(lychee, a)
    if code != 0 or not any(" 0 failed" in l for l in out):
        return "does not run: " + " | ".join(out[:3]), False
    _, _, off = run(lychee, a, LYCHEE_OPT="cycles")
    made = any(l.startswith("leaked") for l in off)
    if any(l.startswith("leaked") for l in out):
        return f"left behind: {out}, types {types}", made
    code, types2, out2 = run(lychee, b)
    if types2 != types:
        return f"another order, other types: {types} and {types2}", made
    if out2 != out:
        return f"another order: {out} and {out2}", made
    _, _, forced = run(lychee, a, LYCHEE_OPT="cycles:all")
    if forced != out:
        return f"with every type: {out} and {forced}", made
    return "", made


def series(lychee, seed, programs, base, keep, first=False):
    bad = made = 0
    for s in range(seed, seed + programs):
        why, cycles = check(lychee, s, base, keep)
        made += cycles
        if why:
            bad += 1
            if first:
                return f"seed {s}: {why}"
            print(f"seed {s}: {why[:600]}", flush=True)
    if first:
        return ""
    print(f"{programs} programs, {made} of them made cycles, faults: {bad}")
    return bad


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--programs", type=int, default=100)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--planted", action="store_true")
    p.add_argument("--keep")
    p.add_argument("--lychee", default=LYCHEE)
    a = p.parse_args()
    lychee = os.path.abspath(a.lychee)
    if a.keep:
        os.makedirs(a.keep, exist_ok=True)
    with tempfile.TemporaryDirectory() as base:
        if not a.planted:
            sys.exit(1 if series(lychee, a.seed, a.programs, base, a.keep) else 0)
        bad = 0
        for k, (what, old, new) in enumerate(PLANTED):
            tree = os.path.join(base, f"t{k}")
            for d in ("compiler", "std", "docs", "templates", "editors"):
                if os.path.isdir(os.path.join(ROOT, d)):
                    shutil.copytree(os.path.join(ROOT, d), os.path.join(tree, d))
            for f in os.listdir(ROOT):
                if os.path.isfile(os.path.join(ROOT, f)) and not f.startswith("."):
                    shutil.copy(os.path.join(ROOT, f), tree)
            path = os.path.join(tree, ANALYSIS)
            with open(path, encoding="utf-8", newline="") as f:
                text = f.read()
            if text.count(old) != 1:
                sys.exit(f"{ANALYSIS} has {text.count(old)} places with: {old}")
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(text.replace(old, new))
            broken = os.path.join(base, f"broken{k}" + (".exe" if os.name == "nt" else ""))
            r = subprocess.run([lychee, "build", os.path.join(tree, "compiler", "lyc.lych"), "-o", broken], capture_output=True, text=True, cwd=tree)
            if r.returncode != 0:
                sys.exit(f"{what}: does not build: {(r.stdout + r.stderr)[:400]}")
            found = series(broken, a.seed, a.programs, base, None, first=True)
            print(f"{what}: {'found, ' + found[:110] if found else 'NOT FOUND'}", flush=True)
            bad += not found
        print("faults:", bad)
        sys.exit(1 if bad else 0)


main()
