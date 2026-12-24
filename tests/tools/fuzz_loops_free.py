"""Free loops: functions with the loops that a person might write, made from the language
downwards and not from what the vector passes expect, run on many inputs under several settings
of the optimizer. Everything is compared: every variable after the loop (all of them, and one
alone, so that the others are unread), every list, also as a stop left it, and every message.

    python tests/tools/fuzz_loops_free.py LYCHEE [--seeds 40] [--start 1] [--functions 12]
           [--cases 150] [--jobs 2] [--minutes M] [--settings NAME,NAME] [--dir target/free]
           [--stop] [--no-reduce] [--source SEED]

Settings: base (as released), bytes (+bytes), sse (avx,+bytes), plain (no vectors at all), and raw,
rawsse and rawbase, the same without the check of each loop in the compiler (compiler/proof); each is
compared with none (LYCHEE_OPT=0). Six times as many functions are made as asked for, and those kept
in which a vector pass took a loop, with a tenth of the others. A difference is made smaller, and
written to a file with the lists before the call and what came out. Lists do not end where memory
does: a read behind their end is for fuzz_bytes.py to find.
"""
import argparse
import concurrent.futures
import os
import random
import re
import subprocess
import sys
import time

LITB = ["'a'", "' '", "'\\n'", "0", "1", "2", "3", "127", "128", "255", "10", "'z'", "'0'", "'9'", "200", "254", "129"]
LITI = ["0", "1", "2", "3", "-1", "5", "7", "8", "16", "31", "32", "63", "100", "127", "128", "255", "256", "257", "-128", "300", "1000", "65535", "65536",
        "0x7FFFFFFF", "0x80000000", "0xFFFFFFFF", "0x7FFFFFFFFFFFFFFF", "0x8000000000000000", "-256", "-7"]
LITF = ["0.0", "1.0", "0.5", "-1.0", "2.0", "0.1", "1.0e300", "-0.0", "100.0", "1.0e-300"]
CMP = ['==', '!=', '<', '<=', '>', '>=']
SETTINGS = {'none': '0', 'base': '', 'bytes': '+bytes', 'sse': 'avx,+bytes', 'plain': 'vectors,bytes',
            'raw': '+bytes,proof', 'rawsse': 'avx,+bytes,proof', 'rawbase': 'proof'}

HELPERS = '''
fn h_digit(b byte) bool { return b >= '0' && b <= '9' }
fn h_low(b byte) byte {
	if b >= 'A' && b <= 'Z' { return byte(b + 32) }
	return b
}
fn h_at(p []byte, i int) byte { return p[i] }
fn h_word(b byte) bool { return is_letter(b) || h_digit(b) || b == '_' }
fn h_pick(c bool, a int, b int) int {
	if c { return a }
	return b
}
fn h_clip(a int) int {
	if a < 0 { return 0 }
	if a > 255 { return 255 }
	return a
}
fn h_put(p []byte, i int, b byte) { p[i] = b }
fn h_add(a int, b int) int { return a + b }
fn h_sq(a float) float { return a * a }
fn h_class(b byte) int {
	if b == ' ' || b == '\\n' { return 0 }
	if b < 128 { return 1 }
	return 2
}
'''

FIELDS = ['xs', 'ys', 's', 'fs', 'gs', 'ns', 'ms', 'ds', 'es', 'r', 'st', 'a', 'n', 'k', 'c', 'd', 'z', 'q', 'out', 'ob']
LISTS = ['ys', 's', 'fs', 'gs', 'ns', 'ms', 'ds', 'es', 'r', 'st']


class Fn:
    """One function. A statement is ('s', text), ('if', condition, body, else or None),
    ('loop', head, body) or ('seq', statements)."""

    def __init__(self, rng, name):
        self.R = rng
        self.name = name
        self.uid = 0
        self.limit = rng.random() < 0.06
        self.simple = rng.random() < 0.8
        # The loops that most programs have: one or two statements on element i.
        self.plain = self.simple and rng.random() < 0.8
        self.busy = self.plain and rng.random() < 0.25      # the same with much in a turn
        self.chain = rng.random() < 0.12
        self.vars = {'int': [], 'byte': [], 'bool': [], 'float': []}
        self.loc = []           # names that can be read: (name, type)
        self.beside = ''        # a second counter that goes along
        self.idx = []           # counters of the loops around
        self.depth = 0
        self.decl = []
        self.after = []
        self.second = False
        self.stepc = ''         # what a `continue` has to do first in a `while`
        self.flav = rng.choice(['byte', 'byte', 'byte', 'byte', 'bool', 'int', 'int', 'float', 'float', 'mix'])
        self.lists = self.pick_lists()
        self.local_lists = []
        # Numbers that a function uses again and again: states, limits, the byte that it looks for.
        self.often = [rng.choice(['0', '1', '1', '2', '3', '5', '32', '97', '255', '256', '300', '1000']) for _ in range(3)]
        self.build()

    def ch(self, *a):
        return self.R.choice(a)

    def p(self, x):
        return self.R.random() < x

    def new(self, pre='t'):
        self.uid += 1
        return f"{pre}{self.uid}"

    def pick_lists(self):
        R, f = self.R, self.flav
        if f == 'byte':
            c = ['xs'] + R.sample(['ys', 's', 'st.xs', 'xs', 'fs', 'r'], R.choice([0, 1, 1, 2]))
        elif f == 'bool':
            c = ['fs'] + R.sample(['gs', 'xs', 'fs'], R.choice([0, 1]))
        elif f == 'int':
            c = ['ns'] + R.sample(['ms', 'xs', 'ns', 'ds'], R.choice([0, 1, 1]))
        elif f == 'float':
            c = ['ds'] + R.sample(['es', 'ns', 'xs', 'ds'], R.choice([0, 1, 1]))
        else:
            c = R.sample(['xs', 'ys', 's', 'fs', 'gs', 'ns', 'ms', 'ds', 'es', 'st.xs', 'r', 'st.fs'], R.choice([2, 3]))
        return list(dict.fromkeys(c))

    def lt(self, l):
        if l in ('fs', 'gs', 'st.fs'):
            return 'bool'
        if l in ('ns', 'ms'):
            return 'int'
        return 'float' if l in ('ds', 'es') else 'byte'

    def all_lists(self, ty=None, store=False):
        out = []
        for l in self.lists + self.local_lists:
            if l == 'r':
                l = 'r[' + self.ch('0', '1', self.idx[0] + ' % 3' if self.idx and self.p(.5) else '2') + ']'
            if (not ty or self.lt(l) == ty) and not (store and l == 's'):
                out.append(l)
        return out

    # ---- expressions
    def index(self):
        i = self.idx[-1] if self.idx else self.ch('a', 'k', '0')
        if self.beside and self.idx and self.p(.4): return self.beside
        if self.p(0.95 if self.plain else 0.75):
            return i + (' - a' if self.limit else '')
        if len(self.idx) > 1 and self.p(.4):
            return self.ch(self.idx[0], f"{self.idx[0]} + {i}")
        c = self.R.random()
        if c < .25: return f"{i} + 1"
        if c < .40: return f"{i} - 1"
        if c < .50: return f"{i} + {self.ch('2', '3', 'k', 'a', '16', '31', '32')}"
        if c < .56: return f"n - 1 - {i}"
        if c < .62: return f"{i} - {self.ch('k', '2', 'a')}"
        if c < .68: return f"{i} / 2"
        if c < .74: return f"{i} % {self.ch('4', '7', '16')}"
        if c < .80: return f"{i} & 7"
        if c < .86: return self.ch('0', 'a', 'k', '3')
        if c < .90: return f"{i} * 2"
        if c < .95 and self.vars['int']: return self.R.choice(self.vars['int'])
        return self.ex('int', 1)

    def elem(self, ty):
        l = self.all_lists(ty)
        return f"{self.R.choice(l)}[{self.index()}]" if l else None

    def usual(self, ty):
        return self.R.choice([x for x in self.often if ty == 'int' or int(x) < 256] or ['0'])

    def lit(self, ty):
        if ty in ('byte', 'int') and self.p(.5): return self.usual(ty)
        if ty == 'byte': return self.R.choice(LITB)
        if ty == 'int': return self.R.choice(LITI) if self.p(.4) else str(self.ch(0, 1, 2, 3, 5, 10, 32, 97, 127, 128, 255, 256, -1))
        if ty == 'float': return self.R.choice(LITF)
        return self.ch('true', 'false')

    def leaf(self, ty):
        for _ in range(4):
            c = self.R.random()
            if self.plain and ty == 'bool' and .55 <= c and self.p(.9): continue
            if self.plain and ty == 'byte': c *= .85
            nm = [x for x, t in self.loc if t == ty]
            if c < .35 and nm:
                return self.R.choice(nm[-3:] if self.p(.6) else nm)
            if c < .55:
                e = self.elem(ty)
                if e: return e
            elif c < .70 and self.vars[ty]:
                return self.R.choice(self.vars[ty])
            elif c < .82:
                return {'byte': self.ch('c', 'd', 'c', 'st.b'), 'int': self.ch('k', 'a', 'n', 'st.k', self.idx[-1] if self.idx else 'k'), 'float': 'z', 'bool': 'q'}[ty]
            elif c < .95:
                return self.lit(ty)
        return self.lit(ty)

    def num(self, dep):
        """An int or a byte."""
        if self.p(.62 if self.flav in ('byte', 'mix') else .2):
            return self.leaf('byte')
        return self.ex('int', dep)

    def ex(self, ty, dep):
        if dep <= 0 or self.p(.25):
            return self.leaf(ty)
        return {'int': self.ex_int, 'byte': self.ex_byte, 'float': self.ex_float, 'bool': self.ex_bool}[ty](dep - 1)

    def ex_int(self, dep):
        c, num = self.R.random(), self.num
        if self.plain and c > .1:
            if c < .7: return f"({num(dep)} {self.ch('+', '-', '&', '|', '^')} {num(dep)})"
            if c < .8: return f"{self.ch('min', 'max')}(int({num(dep)}), {num(dep)})"
            if c < .9: return f"h_pick({self.ex('bool', dep)}, {self.lit('int')}, {self.lit('int')})"
        if c < .20: return self.leaf('byte') if self.p(.6) else self.leaf('int')
        if c < .52: return f"({num(dep)} {self.ch('+', '-', '+', '-', '&', '|', '^')} {num(dep)})"
        if c < .57: return f"({num(dep)} * {self.ch('2', '3', '10', '31', '257', self.leaf('byte'), self.leaf('int'))})"
        if c < .62: return f"({num(dep)} >> {self.ch('1', '2', '4', '7', '8', '63', 'k')})"
        if c < .66: return f"({num(dep)} << {self.ch('1', '2', '4', '7', '8', '24', '63', 'k')})"
        if c < .71: return f"({num(dep)} {self.ch('/', '%')} {self.ch('2', '3', '10', '16', '256', 'k', self.leaf('byte'))})"
        if c < .79: return f"{self.ch('min', 'max')}(int({num(dep)}), {num(dep)})"
        if c < .82: return f"abs(int({num(dep)}))"
        if c < .85: return f"(0 - {self.leaf('int') if self.p(.5) else self.leaf('byte')})"
        if c < .88: return f"{self.ch('wrapping_add', 'wrapping_mul', 'wrapping_sub')}({num(dep)}, {num(dep)})"
        if c < .92: return f"h_pick({self.ex('bool', dep)}, {num(dep)}, {num(dep)})"
        if c < .94: return f"h_class({self.leaf('byte')})"
        if c < .96: return f"h_clip({num(dep)})"
        if c < .98: return f"h_add({num(dep)}, {num(dep)})"
        l = self.all_lists()
        return f"len({self.R.choice(l)})" if l else 'k'

    def ex_byte(self, dep):
        c = self.R.random()
        if c < .35: return self.leaf('byte')
        if c < .85: return f"byte({self.num(dep)} {self.ch('+', '-', '^', '&', '|', '+', '-', '*')} {self.num(dep)})"
        if c < .90: return f"byte({self.ex('int', dep + 1)})"
        if c < .93: return f"h_low({self.leaf('byte')})"
        if c < .97: return f"{self.ch('min', 'max')}(byte({self.leaf('byte')}), byte({self.leaf('byte')}))"
        l = [x for x in self.all_lists('byte') if x != 's']
        return f"h_at({self.R.choice(l)}, {self.index()})" if l else self.leaf('byte')

    def ex_float(self, dep):
        c, f = self.R.random(), lambda: self.ex('float', dep)
        if c < .25: return self.leaf('float')
        if c < .75: return f"({f()} {self.ch('+', '-', '*', '/', '*', '+')} {f()})"
        if c < .82: return f"{self.ch('min', 'max')}({f()}, {f()})"
        if c < .87: return f"abs({f()})"
        if c < .91: return f"sqrt({f()})"
        if c < .97: return f"float({self.num(dep)})"
        return f"h_sq({f()})"

    def ex_bool(self, dep):
        c = self.R.random()
        if c < (.03 if self.plain and self.flav != 'bool' else .12): return self.leaf('bool')
        if c < .50 or (self.simple and c < .7):
            kind = self.flav if self.flav != 'mix' and self.flav != 'bool' else self.ch('byte', 'int', 'float')
            if kind == 'float' and self.p(.8): return f"{self.ex('float', dep)} {self.R.choice(CMP)} {self.ex('float', 0)}"
            if kind == 'int' and self.p(.8): return f"{self.ex('int', dep)} {self.R.choice(CMP)} {self.ex('int', 0)}"
            if self.p(.7): return f"{self.leaf('byte')} {self.ch('==', '==', '!=', '<', '<=', '>', '>=')} {self.ch(self.lit('byte'), self.leaf('byte'), 'c')}"
            return f"{self.num(dep)} {self.R.choice(CMP)} {self.num(dep)}"
        if c < .80: return f"({self.ex('bool', dep)} {self.ch('&&', '||')} {self.ex('bool', dep)})"
        if c < .85: return f"!({self.ex('bool', dep)})"
        if c < .95: return f"{self.ch('is_digit', 'is_letter', 'is_space', 'h_digit', 'h_word')}({self.leaf('byte')})"
        return f"({self.leaf('bool')} {self.ch('==', '!=')} {self.leaf('bool')})"

    # ---- statements
    def edep(self):
        if self.busy: return self.ch(1, 2, 2)
        return self.ch(0, 1, 1) if self.simple else self.ch(0, 1, 1, 2, 2, 3)

    def ty(self):
        return self.R.choice({'byte': ['int', 'int', 'byte', 'bool'], 'bool': ['int', 'bool', 'bool', 'byte'], 'int': ['int', 'int', 'int', 'bool'],
                              'float': ['float', 'float', 'int', 'bool'], 'mix': ['int', 'byte', 'bool', 'float']}[self.flav])

    def var(self, ty):
        if self.vars[ty] and self.p(.75):
            return self.R.choice(self.vars[ty])
        v = self.new({'int': 'v', 'byte': 'b', 'bool': 'f', 'float': 'x'}[ty])
        init = {'int': self.ch('0', '0', '0', '1', '-1', 'k', 'a', 'len(xs)'), 'byte': self.ch('byte(0)', 'c', 'byte(255)', "byte(' ')"),
                'bool': self.ch('false', 'true', 'q'), 'float': self.ch('0.0', 'z', '1.0', '-0.0')}[ty]
        self.decl.append(('s', f"{v} := {init}"))
        self.vars[ty].append(v)
        return v

    def bump(self):
        t = self.ty()
        if self.plain and self.p(.4): t = 'int'
        v, c, e = self.var(t), self.R.random(), lambda: self.ex(t, self.edep())
        if t == 'int':
            if self.plain and c < .6: r = f"{v} += {self.ch('1', '1', '1', self.leaf('byte'), self.ex('int', 1))}"
            elif c < .32: r = f"{v} += {self.ch('1', '1', '1', '2', e(), self.leaf('byte'))}"
            elif c < .37: r = f"{v} -= {self.ch('1', e())}"
            elif c < .50: r = f"{v} += {self.num(self.edep())}"
            elif c < .58: r = f"{v} = {v} {self.ch('^', '|', '&')} {self.num(self.edep())}"
            elif c < .68: r = f"{v} = {self.ch('min', 'max')}({v}, int({self.num(self.edep())}))"
            elif c < .75: r = f"{v} = {self.idx[-1] if self.idx else 'k'}"
            elif c < .80: r = f"{v} = wrapping_add(wrapping_mul({v}, 31), {self.num(0)})"
            else: r = f"{v} = {self.num(self.edep())}"
        elif t == 'byte':
            if c < .25: r = f"{v} = byte({v} {self.ch('+', '-', '^', '|', '&')} {self.num(self.edep())})"
            elif c < .45: r = f"{v} = {self.ch('min', 'max')}({v}, byte({self.leaf('byte')}))"
            else: r = f"{v} = {e()}"
        elif t == 'bool':
            if c < .2: r = f"{v} = {v} {self.ch('&&', '||', '==', '!=')} ({e()})"
            elif c < .3: r = f"{v} = ({e()}) {self.ch('&&', '||')} {v}"
            elif c < .5: r = f"{v} = {self.ch('true', 'false', '!' + v)}"
            else: r = f"{v} = {e()}"
        elif c < .4: r = f"{v} {self.ch('+=', '-=', '+=', '*=')} {e()}"
        elif c < .6: r = f"{v} = {self.ch('min', 'max')}({v}, {e()})"
        else: r = f"{v} = {e()}"
        return ('s', r)

    def store(self):
        l = self.all_lists(store=True)
        if not l:
            return self.bump()
        l = self.R.choice(l)
        ty, i, c = self.lt(l), self.index(), self.R.random()
        if self.plain and self.idx and self.p(.15):      # moves to a place not far away
            far = self.ch('+ 1', '- 1', '+ 2', '- 2', '+ 3', '+ 4', '- 4', '+ 7', '+ 15', '- 16', '+ 17', '+ 31', '- 31', '+ 32')
            return ('s', f"{l}[{self.idx[-1]} {far}] = {self.R.choice(self.all_lists(ty))}[{self.idx[-1]}]")
        if ty == 'byte' and c < .08: return ('s', f"h_put({l}, {i}, byte({self.ex('byte', self.edep())}))")
        if ty == 'int' and c < .3: return ('s', f"{l}[{i}] {self.ch('+=', '-=')} {self.num(self.edep())}")
        if ty == 'float' and c < .3: return ('s', f"{l}[{i}] {self.ch('+=', '-=', '*=')} {self.ex('float', self.edep())}")
        return ('s', f"{l}[{i}] = {self.ex(ty, self.edep())}")

    def state(self):
        """A number that says where the loop is, and moves on from one value to another."""
        t = self.ch('int', 'int', 'byte')
        v = self.var(t)
        if self.p(.4): self.decl.append(('s', f"{v} = {self.ch('k', 'a', 'n', 'st.k') if t == 'int' else self.ch('c', 'd')}"))
        cond = f"{v} {self.ch('==', '==', '==', '!=', '<')} {self.R.choice(self.often)}"
        if self.p(.6): cond = self.ch(f"{cond} && {self.ex('bool', 1)}", f"{self.ex('bool', 1)} && {cond}")
        other = [('s', f"{v} = {self.usual(t)}")] if self.p(.2) else None
        return ('if', cond, [('s', f"{v} = {self.usual(t)}")] + ([self.bump()] if self.p(.3) else []), other)

    def count(self):
        """How many elements there are of some kind, or the smallest or largest of them."""
        t = self.flav if self.flav not in ('mix', 'bool') else self.ch('byte', 'int', 'float')
        x = self.elem(t) or self.leaf(t)
        if self.p(.25) and t != 'byte':
            v = self.var(t)
            return ('s', f"{v} = {self.ch('min', 'max')}({self.ch(v + ', ' + x, x + ', ' + v)})")
        y = self.ch(*{'byte': ['c', 'd', 'k'], 'int': ['k', 'st.k', 'a'], 'float': ['z']}[t], self.lit(t), self.elem(t) or 'k')
        return ('if', f"{x} {self.R.choice(CMP)} {y}", [('s', f"{self.var('int')} += {self.ch('1', '1', '1', '2')}")], None)

    def capped(self):
        """A number that grows for as long as it is below some other one."""
        v = self.var('int')
        far = self.ch('k', '200', '255', '256', '257', '300', '1000', self.R.choice(self.often))
        cond = f"{v} {self.ch('<', '<', '<=', '!=')} {far}"
        if self.p(.5): cond = f"{self.ex('bool', 1)} && {cond}"
        return ('if', cond, [('s', f"{v} += {self.ch('1', '1', self.leaf('byte'))}")], None)

    def machine(self):
        """A state of several values, each of which leads on to others."""
        v = self.var(self.ch('int', 'int', 'byte'))
        some = self.R.sample(['0', '1', '2', '3', '4', '5'], self.ch(2, 3, 4))
        chain = None
        for k in reversed(range(len(some))):
            to = self.ch(some[(k + 1) % len(some)], self.R.choice(some))
            go = ('if', self.ex('bool', 1), [('s', f"{v} = {to}")] + ([self.bump()] if self.p(.2) else []), [self.bump()] if self.p(.2) else None)
            chain = [('if', f"{v} == {some[k]}", [go], chain)]
        return chain[0]

    def web(self):
        """Two or three values that go from turn to turn and depend on each other."""
        t = self.ch('int', 'byte', 'bool', 'int')
        a, b = self.var(t), self.var(self.ch(t, t, 'int', 'bool'))
        ta, tb = [next(x for x in self.vars if v in self.vars[x]) for v in (a, b)]
        lines = []
        cast = {'int': 'int({})', 'byte': 'byte({})', 'bool': '{}', 'float': 'float({})'}
        num = lambda v, w: f"int({v})" if w != 'bool' else f"h_pick({v}, {self.usual('int')}, {self.usual('int')})"
        for x, tx, y, ty in ((a, ta, b, tb), (b, tb, a, ta)):
            c = self.R.random()
            if tx == 'bool':
                e = y if ty == 'bool' else f"{num(y, ty)} {self.R.choice(CMP)} {self.usual('int')}"
                e = self.ch(e, f"{e} && {self.ex('bool', 1)}", f"{self.ex('bool', 1)} || {e}", self.ex('bool', 1), f"{e} != {x}")
            elif c < .35: e = cast[tx].format(num(y, ty))
            elif c < .55: e = self.ex(tx, 1)
            elif c < .75: e = cast[tx].format(f"{self.ch('min', 'max')}({num(x, tx)}, {num(y, ty)})")
            else: e = cast[tx].format(f"{num(x, tx)} {self.ch('+', '^', '|', '&', '-')} {num(y, ty)}")
            one = ('s', f"{x} = {e}")
            if self.p(.45): one = ('if', self.ch(self.ex('bool', 1), f"{num(y, ty)} {self.R.choice(CMP)} {self.usual('int')}"), [one], None)
            lines.append(one)
        if self.p(.3): self.R.shuffle(lines)
        return ('seq', lines)

    def leave(self):
        c = self.R.random()
        return ('s', 'break' if c < .55 else self.stepc + 'continue' if c < .85 else 'RETURN')

    def stmt(self, inner=0):
        c = self.R.random()
        if c < (.12 if self.plain else .05): return self.state()
        if c < (.125 if self.plain else .055): return self.machine() if self.p(.5) else self.web()
        if c < (.15 if self.plain else .06): return self.capped()
        if c < (.25 if self.plain else .08): return self.count()
        if c < .30: return self.bump()
        if c < .45: return self.store()
        if c < .55:
            t = self.ty()
            e = self.ex(t, self.edep())
            v = self.new()
            s = ('s', f"{v} := {t}({e})" if t in ('int', 'byte') else f"{v} := {e}")
            self.loc.append((v, t))
            return s
        if c < .88 and inner < 3:
            cond = self.ex('bool', max(1, self.edep()))
            sv = list(self.loc)
            b = [self.leave()] if self.p(.3) else self.block(inner + 1, self.ch(1, 1, 1, 2, 2))
            if self.p(.1) and b and b[-1][0] == 's' and b[-1][1].split('\n')[-1] not in ('break', 'continue', 'RETURN'): b.append(self.leave())
            self.loc = list(sv)
            el = self.block(inner + 1, self.ch(1, 1, 2)) if self.p(.25) else None
            self.loc = sv
            return ('if', cond, b, el)
        if self.plain and c >= .88: return self.bump() if self.p(.6) else self.store()
        if .90 <= c < .92:
            return ('s', f"append(out, {self.num(self.edep())})" if self.p(.5) else f"push(ob, chr({self.leaf('byte')}))")
        if .92 <= c < .95 and self.depth < 2 and not self.plain and inner < 2:
            return self.loop()
        l = self.all_lists(store=True)
        if .95 <= c < .97 and l:
            return ('s', f"swap({self.R.choice(l)}, {self.index()}, {self.index()})")
        return self.bump()

    def block(self, inner, n):
        if inner == 0 and self.chain:
            made = [self.machine() if self.p(.25) else self.web()] + [self.stmt(1) for _ in range(n - 1)]
            if self.p(.5): made.append(made.pop(0))
            return made
        if self.busy and inner == 0 and self.flav in ('int', 'float') and self.p(.6):
            # Several values gathered beside a store.
            made = [self.count(), self.count(), self.store()]
            self.R.shuffle(made)
            return made[:n]
        return [self.stmt(inner) for _ in range(n)]

    def bound(self):
        l = self.all_lists()
        L, M = (f"len({self.R.choice(l)})", f"len({self.R.choice(l)})") if l else ('n', 'len(xs)')
        return self.ch('n', L, L, L, f"{L} - 1", f"min(n, {L})", f"min({L}, {M})", str(self.ch(16, 31, 32, 33, 40, 64, 65, 100)), 'n + 1', f"{L} / 2")

    def scan(self):
        """Loops in a loop that all move the same counter, as in a reader of words."""
        l, i, v = self.R.choice(self.all_lists() or ['xs']), self.new('i'), self.var('int')
        saved = list(self.loc), list(self.idx), self.stepc
        self.idx.append(i)
        self.loc.append((i, 'int'))
        self.stepc = f"{i} += 1\n"
        more, body = f"{i} < len({l})", []
        for _ in range(self.ch(1, 2, 2)):
            outer, cond = list(self.loc), self.ex('bool', 1)
            inside = self.block(2, self.ch(0, 0, 1)) + [('s', f"{i} += 1")]
            body.append(('loop', f"while {more} && {cond}", inside))
            self.loc = outer
            body.append(('s', self.ch(f"{v} += 1", f"append(out, {i})", f"{v} = {i} - {v}", f"{v} = max({v}, {i})")))
        body.append(('s', f"{i} += 1"))
        self.loc, self.idx, self.stepc = saved
        self.decl.append(('s', f"{i} := 0"))
        self.after.append((i, 'int'))
        return ('loop', f"while {more}", body)

    def loop(self):
        if self.depth == 0 and not self.limit and self.p(.06): return self.scan()
        if self.depth == 0 and self.p(.07) and not self.beside:
            j = self.new('j')
            self.decl.append(('s', f"{j} := {self.ch('0', '0', 'a', 'k', '1', '-1', '16')}"))
            self.beside = j
            s = self.loop()
            self.beside = ''
            lp = s[1][-1] if s[0] == 'seq' else s
            if lp[0] == 'loop': lp[2].insert(self.ch(0, len(lp[2])), ('s', f"{j} += 1"))
            self.vars['int'].append(j)
            return s
        self.depth += 1
        saved = list(self.loc), list(self.idx), self.stepc
        nst = self.ch(3, 4, 5) if self.busy else self.ch(1, 1, 1, 2, 2, 3) if self.plain else self.ch(1, 1, 2, 2, 3) if self.simple else self.ch(1, 2, 3, 4, 5, 7)
        c, i, pre = self.R.random(), self.new('i'), []
        lo, hi = ('a', 'n') if self.limit else (self.ch('0', '0', '0', '0', 'a', 'a', '1', '3'), self.bound())
        if self.limit and c < .35: c = .5
        self.stepc = ''
        if c < .35:
            l, e = self.R.choice(self.all_lists() or ['xs']), self.new('e')
            if self.p(.55) or not self.idx:
                self.idx.append(i)
                self.loc.append((i, 'int'))
                h = f"for {i}, {e} in {l}"
            else:
                h = f"for {e} in {l}"
            self.loc.append((e, self.lt(l)))
            body = self.block(0, nst)
        else:
            self.idx.append(i)
            self.loc.append((i, 'int'))
            if c < .68:
                h = f"for {i} in {lo}..{hi}"
                body = self.block(0, nst)
            else:
                pre, h, body = self.while_loop(i, lo, hi, nst)
                if self.depth == 1:
                    if self.second:         # a `return` before this loop may name it
                        self.decl.append(('s', f"{i} := 0"))
                        pre = [('s', pre[0][1].replace(':=', '=', 1))]
                    self.after.append((i, 'int'))
        self.loc, self.idx, self.stepc = saved
        self.depth -= 1
        return ('seq', pre + [('loop', h, body)]) if pre else ('loop', h, body)

    def while_loop(self, i, lo, hi, nst):
        step = self.ch(f"{i} += 1", f"{i} += 1", f"{i} += 1", f"{i} = {i} + 1", f"{i} = 1 + {i}", f"{i} -= -1", f"{i} += one", f"{i} = {i} - -1", f"{i} += 2", f"{i} -= 1")
        if 'one' in step and ('s', 'one := 1') not in self.decl:
            self.decl.append(('s', 'one := 1'))
        if self.plain and step.endswith(('+= 2', '-= 1')) and '--' not in step and '-= -' not in step: step = f"{i} += 1"
        if step == f"{i} -= 1":
            pre = [('s', f"{i} := {hi} - 1")]
            cnd = self.ch(f"{i} >= {lo}", f"{i} > {lo}", f"{lo} <= {i}")
        else:
            pre = [('s', f"{i} := {lo}")]
            exact = lo == '0' and re.fullmatch(r"len\([^()]*\)", hi) and '2' not in step.replace(i, '')
            cnd = self.ch(f"{i} < {hi}", f"{i} < {hi}", f"{i} < {hi}", f"{i} <= {hi}", f"{hi} > {i}", f"{i} + 1 < {hi}", f"{i} + 1 <= {hi}", f"!({i} >= {hi})",
                          f"{i} - {hi} < 0", f"{i} != {hi}" if exact else f"{i} < {hi}")
        if self.p(.12 if self.plain else .25):
            x = self.ex('bool', 1)
            cnd = f"({cnd}) && ({x})" if self.p(.85) else f"({x}) && ({cnd})"
        w, last = self.R.random(), [('s', step)]
        self.stepc = step + '\n'
        if w < .12:
            return pre, 'while true', [('if', f"!({cnd})", [('s', 'break')], None)] + self.block(0, nst) + last
        if w < .75:
            return pre, f"while {cnd}", self.block(0, nst) + last
        if w < .87:
            self.stepc = ''
            return pre, f"while {cnd}", last + self.block(0, nst)
        first = self.block(0, nst)
        self.stepc = ''
        return pre, f"while {cnd}", first + last + self.block(0, self.ch(1, 1, 2))

    def build(self):
        if self.p(.07):
            made = self.ch('xs[..]', 'make([]byte, 64, 3)', 'make([]byte, len(xs), 0)', 'bytes(s)', 'make([]byte, len(ys), 7)')
            self.decl.append(('s', f"lb1 := {made}"))
            self.local_lists.append('lb1')
        if self.p(.1):
            self.decl.append(('s', self.ch('n = 40', 'k = 1', 'c = 97', 'a = 0', 'n = len(xs)', 'k = -1', "d = ' '", 'n = 200', 'a = 3', 'st.k = 7')))
            self.limit = False
        body = []
        for _ in range(self.ch(1, 1, 1, 1, 2, 2, 3)):
            self.second = bool(body)
            body.append(self.loop())
            self.loc += [a for a in self.after if a not in self.loc]
            if self.p(.2): body.append(self.bump())
        self.body = self.decl + body
        self.rets = [(v, t) for t in self.vars for v in self.vars[t]] + self.after


def returns(rng, f):
    """Ways to return: (value, value of a `return` in the loop, type). All variables, and one alone."""
    other = {'int': '-77', 'byte': 'byte(77)', 'bool': 'true', 'float': '-7.5'}
    if not f.rets:
        return [('1', '2', 'int')]
    every = '"' + ' '.join('${' + v + '}' for v, _ in f.rets) + '"'
    w = [(every, '"ret"' if rng.random() < .3 else every, 'str')]
    for v, t in rng.sample(f.rets, min(len(f.rets), 2)):
        w.append((v, other[t] if rng.random() < .5 else v, t))
    return w


def function(name, body, ret):
    src = []

    def go(b, ind):
        t = '\t' * ind
        for s in b:
            if s[0] == 's':
                src.extend(t + (f"return {ret[1]}" if ln == 'RETURN' else ln) for ln in s[1].split('\n'))
            elif s[0] == 'seq':
                go(s[1], ind)
            else:
                src.append(t + (f"if {s[1]} {{" if s[0] == 'if' else f"{s[1]} {{"))
                go(s[2], ind + 1)
                if s[0] == 'if' and s[3]:
                    src.append(t + "} else {")
                    go(s[3], ind + 1)
                src.append(t + "}")
    go(body, 1)
    used = '\n'.join(src + [ret[0]])
    head = [f"\t{f} := e.{f}" for f in FIELDS if re.search(r"(?<!\w)(?<!(?<!\.)\.)" + f + r"(?!\w)", used)]
    return '\n'.join([f"fn {name}(e Env) {ret[2]} {{"] + head + src + [f"\treturn {ret[0]}", "}"])


DRIVER = '''
struct St { xs []byte  fs []bool  k int  b byte }
struct Env { xs []byte  ys []byte  s str  fs []bool  gs []bool  ns []int  ms []int  ds []float  es []float  r [][]byte  st St  a int  n int  k int  c byte  d byte  z float  q bool  out []int  ob []byte  res str }
struct Rng { s int }

fn rnd(r Rng, n int) int {
	x := r.s
	x = x ^ (x << 13)
	x = x ^ ((x >> 7) & 0x01FFFFFFFFFFFFFF)
	x = x ^ (x << 17)
	r.s = x
	return ((x >> 8) & 0xFFFFFFFFFFFF) % n
}
fn mkb(r Rng, n int, mode int, c byte) []byte {
	xs := make([]byte, 0)
	rare := rnd(r, n + 1)
	while len(xs) < n {
		v := 255
		if mode == 0 { v = rnd(r, 256) }
		if mode == 1 { v = rnd(r, 3) }
		if mode == 2 { v = c }
		if mode == 3 { v = text_byte(r) }
		if mode == 4 { v = [0, 1, 127, 128, 254, 255][rnd(r, 6)] }
		if mode == 5 { v = 98 }
		if mode == 6 { v = c + 1 }
		if mode == 7 { v = 0 }
		if mode == 5 && len(xs) == rare { v = c }
		if mode == 6 && len(xs) != rare { v = c }
		append(xs, byte(v))
	}
	return xs
}
fn text_byte(r Rng) int {
	if rnd(r, 6) == 0 { return 32 }
	if rnd(r, 9) == 0 { return 48 + rnd(r, 10) }
	if rnd(r, 11) == 0 { return 65 + rnd(r, 26) }
	if rnd(r, 30) == 0 { return 10 }
	return 97 + rnd(r, 26)
}
fn mkf(r Rng, n int, mode int) []bool {
	xs := make([]bool, 0)
	rare := rnd(r, n + 1)
	while len(xs) < n { append(xs, (mode == 0 && rnd(r, 2) == 0) || mode == 1 || (mode == 2 && len(xs) == rare) || (mode == 3 && len(xs) != rare)) }
	return xs
}
fn mki(r Rng, n int, mode int) []int {
	xs := make([]int, 0)
	while len(xs) < n {
		v := rnd(r, 21) - 10
		if mode == 1 { v = rnd(r, 256) }
		if mode == 3 || (mode == 2 && rnd(r, 40) == 0) { v = pick_int(r) }
		if mode == 4 { v = 0 }
		append(xs, v)
	}
	return xs
}
fn pick_int(r Rng) int {
	return [0x7FFFFFFFFFFFFFFF, 0x8000000000000000, 0x7FFFFFFF, 0x80000000, -0x80000000, 0xFFFFFFFF, 0x100000000, 0x4000000000000000, -1, 0, 1, 255, 256, 65535, 65536, 0x7FFFFFFFFFFFFFFE, 0x8000000000000001, 0x20000000000001][rnd(r, 18)]
}
fn pick_f(r Rng) float {
	zero := float(rnd(r, 1))
	return [0.0, zero * -1.0, 1.0, -1.0, 0.1, 1.0e308, -1.0e308, 5.0e-324, 1.0 / zero, -1.0 / zero, zero / zero, 9007199254740993.0, 0.5, 3.75][rnd(r, 14)]
}
fn mkd(r Rng, n int, mode int) []float {
	xs := make([]float, 0)
	zero := float(rnd(r, 1))
	while len(xs) < n {
		v := float(rnd(r, 41) - 20) / 4
		if mode == 1 { v = float(rnd(r, 1000000)) / 1000 }
		if mode == 3 || (mode == 2 && rnd(r, 30) == 0) { v = pick_f(r) }
		if mode == 4 { v = 0.0 }
		// Zeros of both signs, with nothing below them, or nothing above, and at times a NaN.
		if mode == 5 || mode == 6 { v = [0.0, zero * -1.0, zero * -1.0, 3.0, 1.0, 0.5][rnd(r, 6)] }
		if mode == 6 { v = 0.0 - v }
		if mode > 4 && rnd(r, 50) == 0 { v = zero / zero }
		append(xs, v)
	}
	return xs
}
fn near(r Rng, n int) int { return max(0, n + [0, 0, 0, 0, 0, -1, 1, 5, -7, 40][rnd(r, 10)]) }
// `uses` has a bit for each list that the function names; the others stay empty.
fn make_env(seed int, limit bool, uses int) Env {
	r := Rng{s: seed * 7919 + 88172645463325252}
	for _ in 0..4 { rnd(r, 9) }
	n := rnd(r, 201)
	w := rnd(r, 8)
	if w < 3 { n = rnd(r, 70) }
	if w == 3 { n = [0, 1, 15, 16, 17, 31, 32, 33, 47, 48, 49, 63, 64, 65, 95, 96, 97, 128][rnd(r, 18)] }
	// Counts that leave what a byte holds.
	if w == 4 && rnd(r, 3) == 0 { n = 250 + rnd(r, 500) }
	// Bit 10: no loop in a loop, so that a long list does not take long.
	if uses >> 10 & 1 == 1 && rnd(r, 120) == 0 { n = 65000 + rnd(r, 3000) }
	c := byte([97, 32, 0, 1, 255, 128, 127, 98, 48, 2][rnd(r, 10)])
	xs := mkb(r, n, rnd(r, 9), c)
	ys := mkb(r, near(r, n) * (uses & 1), rnd(r, 9), c)
	u := rnd(r, 12)
	if uses & 1 == 0 { u = 1 }
	if u == 0 { ys = xs }
	if u > 8 { ys = xs[..] }
	if u > 9 && n > 0 { ys[rnd(r, n)] = c }
	t := mkb(r, near(r, n) * (uses >> 1 & 1) + 40, [3, 3, 0, 5, 2, 1, 6][rnd(r, 7)], c)
	off := rnd(r, 40)
	s := str(t)[off..len(t) - 40 + off]
	fs := mkf(r, near(r, n) * (uses >> 2 & 1), rnd(r, 6))
	gs := mkf(r, near(r, n) * (uses >> 3 & 1), rnd(r, 6))
	if rnd(r, 10) == 0 { gs = fs }
	ns := mki(r, near(r, n) * (uses >> 4 & 1), [0, 0, 1, 1, 2, 2, 3, 4][rnd(r, 8)])
	ms := mki(r, near(r, n) * (uses >> 5 & 1), [0, 0, 1, 1, 2, 2, 3, 4][rnd(r, 8)])
	if rnd(r, 10) == 0 { ms = ns }
	ds := mkd(r, near(r, n) * (uses >> 6 & 1), [0, 0, 1, 2, 2, 3, 4, 5, 5, 6, 6][rnd(r, 11)])
	es := mkd(r, near(r, n) * (uses >> 7 & 1), [0, 0, 1, 2, 2, 3, 4, 5, 5, 6, 6][rnd(r, 11)])
	if rnd(r, 10) == 0 { es = ds }
	in_rows := uses >> 8 & 1
	rows := [mkb(r, near(r, n) * in_rows, rnd(r, 9), c), mkb(r, near(r, n) * in_rows, rnd(r, 9), c), mkb(r, near(r, n) * in_rows, rnd(r, 9), c)]
	if in_rows == 1 && rnd(r, 6) == 0 { rows[1] = xs }
	if rnd(r, 6) == 0 { rows[2] = rows[0] }
	in_st := uses >> 9 & 1
	st := St{xs: mkb(r, near(r, n) * in_st, rnd(r, 9), c), fs: fs, k: rnd(r, 40), b: byte(rnd(r, 256))}
	if in_st == 1 && rnd(r, 6) == 0 { st.xs = xs }
	a := [0, 0, 0, 1, 2, 5, 17, 33, -1, n, n - 1, rnd(r, n + 1)][rnd(r, 12)]
	e := [n, n, n, n, n - 1, n + 1, 0, -3, 40, n - 16, rnd(r, n + 1), n + 3][rnd(r, 12)]
	k := [0, 1, 1, 2, 3, 7, 16, 32, 63, 64, -1, 97, 200, 255, 256, 300, n, n - 1][rnd(r, 18)]
	if rnd(r, 12) == 0 { k = pick_int(r) }
	// Counts and sums that go over one of these on the way.
	if rnd(r, 12) == 0 { k = [65025, 65280, 65535, 0xFFFFFFFF, 0x7FFFFFFF, 1 << 53, 0x7FFFFFFFFFFFFFFF, 1 << 62][rnd(r, 8)] - rnd(r, 400) }
	if limit {
		if rnd(r, 2) == 0 {
			e = 0x7FFFFFFFFFFFFFFF - [0, 0, 1, 2, 15, 16, 31, 32][rnd(r, 8)]
			a = e - rnd(r, 120)
		} else {
			a = 0x8000000000000000 + [0, 0, 1, 2, 15, 16, 31, 32][rnd(r, 8)]
			e = a + rnd(r, 120)
		}
	}
	z := float(rnd(r, 9)) / 2
	if rnd(r, 4) == 0 { z = pick_f(r) }
	return Env{xs: xs, ys: ys, s: s, fs: fs, gs: gs, ns: ns, ms: ms, ds: ds, es: es, r: rows, st: st, a: a, n: e, k: k, c: c, d: byte([0, 255, 128, 98, 10, 65, 122, 57][rnd(r, 8)]), z: z, q: rnd(r, 2) == 0}
}
struct Hash { h int }
fn mix(h Hash, v int) { h.h = wrapping_mul(h.h ^ v, 0x100000001B3) ^ (h.h >> 29) }
fn mix_s(h Hash, s str) {
	i := 0
	while i < len(s) {
		mix(h, s[i])
		i += 1
	}
	mix(h, -5)
}
fn finish(h Hash, e Env, why str, loud bool) {
	t := "${e.res} | ${why}"
	mix_s(h, t)
	mix_s(h, str(e.xs))
	mix_s(h, str(e.ys))
	mix_s(h, str(e.st.xs))
	for row in e.r { mix_s(h, str(row)) }
	for v in e.fs { mix(h, int_of(v)) }
	for v in e.gs { mix(h, int_of(v)) }
	for v in e.ns { mix(h, v) }
	for v in e.ms { mix(h, v) }
	for v in e.ds { mix(h, bits(v)) }
	for v in e.es { mix(h, bits(v)) }
	for v in e.out { mix(h, v) }
	mix_s(h, str(e.ob))
	if loud {
		println(t)
		println("xs", ints(e.xs), "\\nys", ints(e.ys), "\\nst.xs", ints(e.st.xs))
		println("r", ints(e.r[0]), ints(e.r[1]), ints(e.r[2]), "\\ns", ints(bytes(e.s)))
		println("fs", e.fs, "\\ngs", e.gs, "\\nns", e.ns, "\\nms", e.ms, "\\nds", e.ds, "\\nes", e.es)
		println("out", e.out, ints(e.ob), "\\na", e.a, "n", e.n, "k", e.k, "c", int(e.c), "d", int(e.d), "z", e.z, "q", e.q, "st.k", e.st.k, "st.b", int(e.st.b))
	}
}
fn bits(v float) int {
	if v != v { return 1 }
	return float_bits(v)
}
fn ints(b []byte) []int { return map(b, x => int(x)) }
fn int_of(b bool) int {
	if b { return 1 }
	return 0
}
fn drive(name str, f fn(Env) int, limit bool, cases int, base int, uses int) {
	a := args()
	if len(a) > 0 && a[0] != name { return }
	h := Hash{h: 17}
	stops := 0
	for i in 0..cases {
		if len(a) > 1 && a[1] != "all" && a[1] != str(i) { continue }
		e := make_env(base + i, limit, uses)
		if len(a) > 2 { finish(h, e, "before", true) }
		why := __try(f, e)
		if why != "" { stops += 1 }
		finish(h, e, why, len(a) > 1 && a[1] != "all")
		if len(a) > 1 && a[1] == "all" { println(i, h.h) }
	}
	println(name, h.h, stops)
}
'''


def nested(b, inside=False):
    for s in b:
        if s[0] == 'loop' and (inside or nested(s[2], True)): return True
        if s[0] == 'seq' and nested(s[1], inside): return True
        if s[0] == 'if' and (nested(s[2], inside) or nested(s[3] or [], inside)): return True
    return False


def source(fs, cases):
    """fs: (name, body, limit, base, returns)"""
    o, m = ['import "std/math"\n' + HELPERS], []
    for name, body, limit, base, rets in fs:
        for j, ret in rets:
            nm = f"{name}_{j}"
            o.append(function(nm, body, ret))
            o.append(f"fn r{nm}(e Env) int {{\n\te.res = str({nm}(e))\n\treturn 0\n}}")
            uses = sum(1 << k for k, l in enumerate(LISTS) if f"\t{l} := e.{l.split('.')[0]}\n" in o[-2])
            if 'st.fs' in o[-2]: uses |= 4
            if not nested(body): uses |= 1024
            m.append(f"\tdrive(\"{nm}\", r{nm}, {'true' if limit else 'false'}, {cases}, {base}, {uses})")
    return '\n'.join(o) + DRIVER + "\nfn main() {\n" + '\n'.join(m) + "\n}\n"


def program(seed, nfun):
    rng, fs = random.Random(seed), []
    for i in range(nfun):
        f = Fn(rng, f"f{i}")
        fs.append((f.name, f.body, f.limit, rng.randrange(1 << 30), list(enumerate(returns(rng, f)))))
    return fs


class Runner:
    def __init__(self, lychee, folder, settings, cases):
        self.lychee, self.dir, self.settings, self.cases = os.path.abspath(lychee), folder, settings, cases
        self.stops = self.calls = self.took = 0

    def build(self, src, tag, setting):
        """The program, or None with the message of the compiler."""
        path = os.path.join(self.dir, f"{tag}.lych")
        with open(path, 'w', newline='\n') as f:
            f.write(src)
        exe = os.path.join(self.dir, f"{tag}_{setting}.exe")
        env = dict(os.environ, LYCHEE_OPT=SETTINGS[setting])
        r = subprocess.run([self.lychee, 'build', path, '-o', exe], capture_output=True, text=True, env=env, timeout=120)
        return (exe, '') if r.returncode == 0 else (None, r.stdout + r.stderr)

    def run(self, exe, args=(), limit=60):
        try:
            r = subprocess.run([exe, *args], capture_output=True, text=True, timeout=limit)
            return r.stdout + r.stderr + ('' if r.returncode == 0 else f"exit {r.returncode}")
        except subprocess.TimeoutExpired:
            return None

    def differs(self, fs, tag, setting):
        """The lines that differ between LYCHEE_OPT=0 and a setting for a program; None when it cannot run."""
        src = source(fs, self.cases)
        a, why = self.build(src, tag, 'none')
        b, why2 = self.build(src, tag, setting)
        if not a or not b:
            return None if not a else [why2]
        x, y = self.run(a, limit=20), self.run(b, limit=40)
        if x is None:
            return None
        if y is None:
            return ['timeout']
        return [p for p, q in zip(x.split('\n'), y.split('\n')) if p != q] or ([y[-300:]] if x != y else [])

    def choose(self, fs, tag):
        """The functions with a loop that a vector pass took, whether or not the check in the compiler left it
        its vectors, and a tenth of the others."""
        path = os.path.join(self.dir, f"{tag}.lych")
        with open(path, 'w', newline='\n') as f:
            f.write(source(fs, self.cases))
        r = subprocess.run([self.lychee, 'opt', path], capture_output=True, text=True, errors='replace', env=dict(os.environ, LYCHEE_OPT='+bytes,proof'), timeout=120)
        took = {x.group(1) for x in re.finditer(r"^fn r?(f\d+)_\d+\(.*?^}", r.stdout, re.M | re.S) if '\n    vectors 0:' in x.group(0)}
        self.took += len(took)
        return [f for k, f in enumerate(fs) if f[0] in took or k % 10 == 0]

    def seed(self, seed, nfun):
        """(number of functions run, found: list of (setting, function name))"""
        tag = f"s{seed}"
        fs = self.choose(program(seed, nfun * 6), tag)
        good, refs = fs, None
        src = source(good, self.cases)
        exe, why = self.build(src, tag, 'none')
        if not exe:
            return 0, [('compile', why[:2000])]
        out = self.run(exe)
        if out is None:         # a function that never ends: leave it out
            good = [f for f in fs if self.run(exe, [f"{f[0]}_0"], 5) is not None]
            src = source(good, self.cases)
            exe, why = self.build(src, tag, 'none')
            out = self.run(exe)
            if out is None:
                return 0, []
        refs = out.split('\n')
        for ln in refs:
            w = ln.split(' ')
            if len(w) == 3:
                self.calls += self.cases
                self.stops += int(w[2])
        found = []
        for st in self.settings:
            b, why = self.build(src, tag, st)
            if not b:
                found.append((st, 'compile: ' + why[:500]))
                continue
            o = self.run(b, limit=120)
            if o is None:
                found.append((st, 'timeout'))
                continue
            if o != out:
                bad = [p.split(' ')[0] for p, q in zip(refs, o.split('\n')) if p != q]
                found += [(st, x) for x in bad] or [(st, 'crash ' + o[-300:])]
            os.remove(b)
        os.remove(exe)
        return len(good), found

    # ---- making it smaller
    def reduce(self, seed, nfun, setting, name):
        fn, j = name.split('_')
        f = [x for x in program(seed, nfun * 6) if x[0] == fn][0]
        f = f[:4] + ([r for r in f[4] if r[0] == int(j)],)
        tag, best = f"r{seed}_{name}_{setting}", f

        def still(body):
            d = self.differs([(fn, body, f[2], f[3], f[4])], tag, setting)
            return bool(d) and d != ['timeout']
        if not still(f[1]):
            return None
        body, again = f[1], True
        while again:
            again = False
            for cand in smaller(body):
                if still(cand):
                    body, again = cand, True
                    break
        best = [(fn, body, f[2], f[3], f[4])]
        src = source(best, self.cases)
        a, _ = self.build(src, tag, 'none')
        b, _ = self.build(src, tag, setting)
        x, y = self.run(a, [name, 'all']).split('\n'), self.run(b, [name, 'all']).split('\n')
        case = next((p.split(' ')[0] for p, q in zip(x, y) if p != q), '0')
        note = f"{setting} seed {seed} {name} case {case}\n" + function(name, body, f[4][0][1])
        p, q, r = self.run(a, [name, case]), self.run(b, [name, case]), self.run(a, [name, case, 'before'])
        note += "\n-- before\n" + r[:len(r) - len(p)] + "\n"
        for u, v in zip(p.split('\n'), q.split('\n')):
            if u != v: note += f"-- wanted {u}\n-- got    {v}\n"
        return note


def smaller(b):
    """Every body with one statement less, or with an `if` replaced by what is in it."""
    for i, s in enumerate(b):
        yield b[:i] + b[i + 1:]
        if s[0] == 'if':
            yield b[:i] + s[2] + b[i + 1:]
            if s[3]:
                yield b[:i] + s[3] + b[i + 1:]
                yield b[:i] + [('if', s[1], s[2], None)] + b[i + 1:]
                for x in smaller(s[3]): yield b[:i] + [('if', s[1], s[2], x or None)] + b[i + 1:]
        if s[0] in ('if', 'loop'):
            for x in smaller(s[2]): yield b[:i] + [s[:2] + (x,) + s[3:]] + b[i + 1:]
        if s[0] == 'seq':
            for x in smaller(s[1]): yield b[:i] + [('seq', x)] + b[i + 1:]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('lychee')
    ap.add_argument('--seeds', type=int, default=40)
    ap.add_argument('--start', type=int, default=1)
    ap.add_argument('--functions', type=int, default=12)
    ap.add_argument('--cases', type=int, default=150)
    ap.add_argument('--jobs', type=int, default=2)
    ap.add_argument('--minutes', type=float, default=0)
    ap.add_argument('--settings', default='base,bytes,sse')
    ap.add_argument('--dir', default=os.path.join('target', 'free'))
    ap.add_argument('--stop', action='store_true', help='stop at the first difference')
    ap.add_argument('--no-reduce', action='store_true')
    ap.add_argument('--source', type=int, help='print the program of this seed')
    o = ap.parse_args()
    if o.source:
        print(source(program(o.source, o.functions * 6), o.cases))
        return 0
    os.makedirs(o.dir, exist_ok=True)
    run, began = Runner(o.lychee, o.dir, o.settings.split(','), o.cases), time.time()
    funs = done = bad = 0

    def one(seed):
        if o.minutes and time.time() - began > o.minutes * 60:
            return seed, None, []
        return (seed, *run.seed(seed, o.functions))

    with concurrent.futures.ThreadPoolExecutor(o.jobs) as ex:
        waiting, nxt, stop = set(), o.start, False
        while waiting or (nxt < o.start + o.seeds and not stop):
            while len(waiting) < o.jobs * 2 and nxt < o.start + o.seeds and not stop:
                waiting.add(ex.submit(one, nxt))
                nxt += 1
            fin, waiting = concurrent.futures.wait(waiting, return_when=concurrent.futures.FIRST_COMPLETED)
            for f in fin:
                seed, n, found = f.result()
                if n is None:
                    stop = True
                    continue
                done += 1
                funs += n
                seen = set()
                for st, name in found:
                    bad += 1
                    print(f"seed {seed} {st}: {name}  ({time.time() - began:.0f} s, {done} programs)", flush=True)
                    if o.stop: stop = True
                    if not o.no_reduce and re.fullmatch(r"f\d+_\d+", name) and name.split('_')[0] not in seen:
                        seen.add(name.split('_')[0])
                        note = run.reduce(seed, o.functions, st, name)
                        if note:
                            with open(os.path.join(o.dir, f"found_{seed}_{name}_{st}.txt"), 'w') as g:
                                g.write(note)
                            print(note, flush=True)
                if done % 50 == 0:
                    print(f"{done} programs, {funs} functions, {run.calls} calls, {run.stops} stops, {run.took} functions with vectors, {time.time() - began:.0f} s", flush=True)
    print(f"{done} programs, {funs} functions, {run.calls} calls, {run.stops} stops, {run.took} functions with vectors, {time.time() - began:.0f} s; {bad} differences")
    if not run.took:
        print('no loop was taken by a vector pass: nothing was tested')
    return 1 if bad or not run.took else 0


if __name__ == '__main__':
    sys.exit(main())
