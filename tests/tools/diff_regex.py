"""Differential test of std/regex against Python's re.

    python tests/tools/diff_regex.py [--seed N] [--cases N]

Random patterns are built two ways: from a grammar of the supported syntax
(always valid), and as a soup of tokens (mostly invalid, to compare which
patterns are accepted). Each pattern runs on a few short texts over a small
alphabet through regex_match, regex_find, regex_find_all, regex_replace and
regex_split. Python compiles the same pattern as bytes.

What is compared with what:
  - regex_match and regex_find with re.search: start, end and every group.
  - regex_find_all with re.search repeated the way docs/MODULES.md says (after
    an empty match the search moves on by one byte). Python's own finditer
    differs there: after an empty match it looks for a non-empty one at the
    same place. The number of patterns where that shows is reported.
  - regex_replace and regex_split with the documented rules applied to those
    matches.

Differences by design, counted apart and not failures:
  - groups inside a loop whose body can match nothing, such as (a*)*: std/regex
    cuts the empty iteration off and may leave the group unset or holding an
    earlier iteration;
  - patterns Python accepts and std/regex rejects: possessive quantifiers
    (a*+), {,n};
  - patterns std/regex accepts and Python rejects: a class escape at the low
    end of a range ([\\d-a], where the - is then a literal).
Texts never end in a line break, because Python's $ also matches before a
final one and std/regex's does not.
"""
import random
import re
import warnings

import lychdiff

try:
    import re._parser as sre_parse
except ImportError:  # Python before 3.11
    import sre_parse

PROGRAM = r'''
import "std/fs"
import "std/regex"
''' + lychdiff.HEX_HELPERS + r'''
fn show(m Match) str {
	gs := make([]str, 0)
	for g in m.groups { append(gs, tohex(g)) }
	return "${m.start}:${m.end}:${join(gs, ",")}"
}

fn main() ! {
	re := regex_compile("")?
	repl := ""
	ok := false
	for line in split(read_file(args()[0])?, "\n") {
		p := split(line, " ")
		if p[0] == "P" {
			repl = unhex(p[2])
			ok = true
			re = regex_compile(unhex(p[1])) catch e {
				ok = false
				println("E " + e)
				continue
			}
			println("ok ${re.groups}")
		} else if ok {
			text := unhex(p[1])
			found := "-"
			if m := regex_find(re, text) { found = show(m) }
			all := make([]str, 0)
			for m in regex_find_all(re, text) { append(all, show(m)) }
			pieces := make([]str, 0)
			for s in regex_split(re, text) { append(pieces, tohex(s)) }
			println("${regex_match(re, text)} ${found} [${join(all, ";")}] r${tohex(regex_replace(re, text, repl))} s${join(pieces, ",")}")
		} else {
			println("E")
		}
	}
}
'''

LITS = ["a", "a", "a", "b", "b", "c", "ab", "x", "-", " ", "\\.", "\\n", "\\x61", "\\\\", "_", "1"]
CLASSES = ["[abc]", "[^a]", "[a-c]", "[^b-c]", "[ab-]", "[-a]", "[]a]", "[^]a]", "[\\d_]", "[a\\s]", "[\\x61-\\x62]", "[^\\Wa]", "[a-b0-9]", "[.]", "[*+?]", "[a|b]"]
ESCAPES = ["\\d", "\\w", "\\s", "\\D", "\\W", "\\S"]
QUANTS = ["*", "+", "?", "*?", "+?", "??", "{0}", "{1}", "{2}", "{0,1}", "{1,2}", "{0,2}", "{2,3}", "{1,}", "{0,}", "{2,}", "{1,2}?", "{0,}?", "{2}?", "{1,}?", "{0,3}?"]


def gen(rng, depth):
    """A random valid pattern."""
    def atom(d):
        k = rng.random()
        if d > 0 and k < 0.30:
            inner = alt(d - 1)
            return ("(" if rng.random() < 0.7 else "(?:") + inner + ")"
        if k < 0.40:
            return "."
        if k < 0.52:
            return rng.choice(CLASSES)
        if k < 0.58:
            return rng.choice(ESCAPES)
        return rng.choice(LITS)

    def piece(d):
        a = atom(d)
        if rng.random() < 0.40:
            if len(a) > 1 and a[0] not in "([\\":
                a = "(?:" + a + ")"
            a += rng.choice(QUANTS)
        return a

    def cat(d):
        n = rng.choice([0, 1, 1, 2, 2, 3, 4])
        parts = [piece(d) for _ in range(n)]
        if rng.random() < 0.08:
            parts.insert(0, "^")
        if rng.random() < 0.08:
            parts.append("$")
        if rng.random() < 0.02:
            parts.insert(rng.randint(0, len(parts)), rng.choice(["^", "$"]))
        return "".join(parts)

    def alt(d):
        n = rng.choice([1, 1, 1, 2, 2, 3])
        return "|".join(cat(d) for _ in range(n))

    return alt(depth)


SOUP = ["a", "a", "b", "c", ".", "(", "(", ")", ")", "(?:", "|", "*", "+", "?", "*?", "+?", "??", "{2}", "{1,2}", "{0,}", "{2,}?", "{", "}", ",", "1", "[", "]", "^", "$", "-", "\\d", "\\w", "\\s", "\\W", "\\.", "\\\\", "[a-c]", "[^b]", "\\", "\\b", "\\1", "\\x6", "\\x62", "(?", "{,2}", "{2,1}", "[b-a]", "[\\d-a]", "*+", "{1001}"]


def soup(rng):
    return "".join(rng.choice(SOUP) for _ in range(rng.randint(1, 7)))


def text_of(rng):
    n = rng.choice([0, 1, 2, 3, 4, 5, 6, 8, 12])
    alphabet = "aaaabbbc" if rng.random() < 0.7 else "aabbc x-_1.\n\\"
    t = "".join(rng.choice(alphabet) for _ in range(n))
    while t.endswith("\n"):
        t = t[:-1] + "a"
    return t


REPLS = ["", "-", "<$0>", "$1", "[$1|$2]", "$$", "$", "x$9y", "$a", "$0$0", "\\1", "$1$", "a$$b$0"]


def nullable_loop(pattern):
    """True when the pattern has a loop whose body can match the empty text."""
    def walk(items):
        for op, av in items:
            name = str(op)
            if name in ("MAX_REPEAT", "MIN_REPEAT", "POSSESSIVE_REPEAT"):
                lo, hi, sub = av
                if int(hi) > 1 and sub.getwidth()[0] == 0:
                    return True
                if walk(sub):
                    return True
            elif name == "SUBPATTERN":
                if walk(av[3]):
                    return True
            elif name == "BRANCH":
                if any(walk(b) for b in av[1]):
                    return True
            elif name == "ATOMIC_GROUP":
                if walk(av):
                    return True
        return False
    return walk(sre_parse.parse(pattern))


def show(m):
    gs = ",".join("" if g is None else g.hex() for g in m.groups())
    return "%d:%d:%s" % (m.start(), m.end(), gs)


def spans_only(line):
    """A result line without the group texts and what depends on them."""
    parts = line.split(" ")
    cut = lambda s: ":".join(s.split(":")[:2])
    found = cut(parts[1])
    allm = ";".join(cut(x) for x in parts[2][1:-1].split(";"))
    return "%s %s [%s] %s" % (parts[0], found, allm, parts[4])


def all_matches(rx, text):
    out = []
    pos = 0
    while pos <= len(text):
        m = rx.search(text, pos)
        if m is None:
            break
        out.append(m)
        pos = m.end() if m.end() > m.start() else m.end() + 1
    return out


def expand(m, repl):
    out = bytearray()
    i = 0
    n = len(repl)
    while i < n:
        c = repl[i]
        if c == 0x24 and i + 1 < n:
            d = repl[i + 1]
            if 0x30 <= d <= 0x39:
                g = d - 0x30
                if g == 0:
                    out += m.group(0)
                elif g <= m.re.groups:
                    out += m.group(g) or b""
                i += 2
                continue
            if d == 0x24:
                out.append(0x24)
                i += 2
                continue
        out.append(c)
        i += 1
    return bytes(out)


def want_line(rx, text, repl):
    first = rx.search(text)
    ms = all_matches(rx, text)
    res = bytearray()
    pieces = []
    last = 0
    slast = 0
    for m in ms:
        res += text[last:m.start()] + expand(m, repl)
        last = m.end()
        if m.end() > m.start():
            pieces.append(text[slast:m.start()])
            slast = m.end()
    res += text[last:]
    pieces.append(text[slast:])
    return "%s %s [%s] r%s s%s" % ("true" if first else "false", show(first) if first else "-", ";".join(show(m) for m in ms), bytes(res).hex(), ",".join(p.hex() for p in pieces))


POSSESSIVE = re.compile(r"(?:[*+?]|\{\d+(?:,\d*)?\})\+")


def by_design(pattern, lychee_ok, python_ok):
    """The name of the documented difference that explains a disagreement on validity, or None."""
    if python_ok and not lychee_ok:
        if POSSESSIVE.search(pattern):
            return "possessive quantifier"
        if "{," in pattern:
            return "{,n}"
        if "\\b" in pattern or "\\1" in pattern:
            return "\\b or back reference"
    if lychee_ok and not python_ok:
        if "[\\d-" in pattern:
            return "class escape at the low end of a range"
    return None


def main():
    args = lychdiff.parser(__doc__.split("\n")[0], 30000).parse_args()
    rng = random.Random(args.seed)
    rep = lychdiff.Report("std/regex")
    warnings.simplefilter("ignore")

    pats = ["", "a", "a*", "(a*)*", "(a*)+", "(a|aa)+$", "(a+)+$", "(.*)*x", "a?a?a?aaa", "(a|ab)(c|bcd)(d*)", "^$", "$^", "a|", "|a", "()", "(|a)+", "(a)|b", "(?:(a)|b)*", "a{2}{3}", "{2}", "a{,2}", "x*{2}", "[a", "a)", "(a", "\\", "a**", "a{2,1}", "a{1001}", "^*", "$+", "(?i)a", "[b-a]"]
    kinds = ["fixed"] * len(pats)
    for _ in range(args.cases):
        pats.append(gen(rng, rng.choice([0, 1, 1, 2, 2, 3])))
        kinds.append("grammar")
    for _ in range(args.cases // 2):
        pats.append(soup(rng))
        kinds.append("soup")

    lines = []
    cases = []
    for pat in pats:
        repl = rng.choice(REPLS)
        texts = [text_of(rng) for _ in range(4)]
        lines.append("P %s %s" % (lychdiff.hx(pat), lychdiff.hx(repl)))
        cases.append((pat, repl, None))
        for t in texts:
            lines.append("T " + lychdiff.hx(t))
            cases.append((pat, repl, t))
    got = lychdiff.run_lychee(args.lychee, "regex", PROGRAM, lines)
    assert len(got) == len(lines), "result lines"

    design = {}
    errors = {}
    group_only = 0
    finditer_differs = 0
    compared = 0
    rx = None
    lychee_ok = False
    loop = False
    for (pat, repl, text), g in zip(cases, got):
        if text is None:
            try:
                rx = re.compile(pat.encode("latin-1"))
                loop = nullable_loop(pat.encode("latin-1"))
            except (re.error, RecursionError, OverflowError):
                rx = None
            lychee_ok = g.startswith("ok")
            if not lychee_ok:
                msg = g[2:].split(" at position")[0]
                errors[msg] = errors.get(msg, 0) + 1
            if lychee_ok != (rx is not None):
                why = by_design(pat, lychee_ok, rx is not None)
                if why:
                    design[why] = design.get(why, 0) + 1
                else:
                    rep.check("which patterns compile", repr(pat), g, "ok" if rx else "an error")
            elif lychee_ok:
                rep.check("number of groups", repr(pat), g, "ok %d" % rx.groups)
            continue
        if rx is None or not lychee_ok:
            continue
        if "{," in pat:
            continue
        tb = text.encode("latin-1")
        w = want_line(rx, tb, repl.encode("latin-1"))
        compared += 1
        if g != w and loop and spans_only(g) == spans_only(w):
            group_only += 1
            rep.total += 1
            continue
        rep.check("match, find, find_all, replace, split", "pattern %r text %r replacement %r" % (pat, text, repl), g, w)
        native = [(m.start(), m.end()) for m in rx.finditer(tb)]
        if native != [(m.start(), m.end()) for m in all_matches(rx, tb)]:
            finditer_differs += 1
    rep.note("%d patterns (%d from the grammar, %d token soups), %d pattern and text pairs compared" % (len(pats), kinds.count("grammar"), kinds.count("soup"), compared))
    rep.note("%d pairs differ only in the groups of a loop that can match nothing (by design)" % group_only)
    rep.note("%d pairs where Python's finditer gives other matches after an empty match (by design)" % finditer_differs)
    for why, c in sorted(design.items()):
        rep.note("%d patterns accepted by one side only, by design: %s" % (c, why))
    rep.note("compile errors seen: " + ", ".join("%s (%d)" % kv for kv in sorted(errors.items())))
    rep.finish()


if __name__ == "__main__":
    main()
