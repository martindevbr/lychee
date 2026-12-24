"""Differential test of std/regex against Python's re.

    python tests/tools/diff_regex.py [--seed N] [--cases N]

Random patterns are built two ways: from a grammar of the supported syntax
(always valid), and as a soup of tokens (mostly invalid, to compare which
patterns are accepted). Each pattern runs on a few short texts over a small
alphabet through regex_match, regex_find, regex_find_all, regex_replace and
regex_split. Python compiles the same pattern as bytes; in every second case as a
text, with letters beyond ASCII in pattern and text, and the flags i, m and s.
Its \\w, \\d and \\s are written out there, since those of std/regex are ASCII.

What is compared with what:
  - regex_match and regex_find with re.search: start, end and every group.
  - regex_find_all with re.search repeated the way docs/MODULES.md says (after
    an empty match the search moves on by one byte). Python's own finditer
    differs there: after an empty match it looks for a non-empty one at the
    same place. The number of patterns where that shows is reported.
  - regex_replace and regex_split with the documented rules applied to those
    matches.

Loops whose body can match nothing, such as (a*)* or (?:a??|b)+, are where
engines disagree on which of the possible matches to take (Python leaves the
loop after an iteration that used no text, JavaScript refuses that iteration).
std/regex promises a leftmost match there, not the same one. So for those
patterns, where Python's answer differs, a weaker thing is checked: each match
starts where Python's search finds the leftmost start, and the matched text is
one of the ways the pattern can match at that place. The count is reported.

Other differences by design, counted apart and not failures:
  - patterns Python accepts and std/regex rejects: possessive quantifiers
    (a*+), a{1001} (the limit is 1000), the escape \\a and back references;
  - {,n}, a literal in std/regex and in JavaScript, a quantifier in Python;
  - patterns std/regex accepts and Python rejects: a class escape at the low
    end of a range ([\\d-a], where the - is then a literal, as in JavaScript).
Texts never end in a line break, because Python's $ also matches before a
final one and std/regex's does not.
"""
import multiprocessing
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


# The letters of the second kind of case. Not k and s, whose other cases in Python (the signs for kelvin and
# long s) std/regex does not know.
LETTERS = ["\u00e9", "\u00c9", "\u00e8", "\u00e3", "A", "\u00df", "\u0436", "\u0416", "\u03c3", "\u03a3", "\u03c2", "\u6f22", "\U0001f600", "\u2014", "\u0178", "\u00ff", "\\u{e9}", "\\u{C9}"]
LETTER_CLASSES = ["[\u00e9]", "[^\u00e9]", "[\u00e0-\u00ff]", "[\u00c0-\u00d6x]", "[^\u00e0-\u00ff]", "[a-\u00e9]", "[\u0430-\u044f]", "[\u6f22\U0001f600]", "[^\u0416a]", "[\\u{e0}-\\u{ff}]", "[\\W\u00e9]", "[^\\W\u00e9]", "[\\w\u00e9]", "[\\D]", "[A-C]"]
FLAGS = ["", "", "", "(?i)", "(?i)", "(?m)", "(?s)", "(?im)", "(?ims)", "(?i)(?m)"]
LETTER_SOUP = LETTERS + LETTER_CLASSES + ["\\b", "\\B", "(?i:", "(?m:", "(?s:", "(?ms:", "(?i)", ")", ")"]


def written_out(pattern):
    """The pattern for Python: \\w, \\d and \\s as ranges of ASCII."""
    sets = {"d": "0-9", "w": "0-9A-Z_a-z", "s": "\\t-\\r ", "D": "\\x00-/:-\U0010ffff", "W": "\\x00-/:-@\\[-\\^`{-\U0010ffff", "S": "\\x00-\\x08\\x0e-\\x1f!-\U0010ffff"}
    out = ""
    inside = False
    i = 0
    first = -1
    while i < len(pattern):
        c = pattern[i]
        if c == "\\" and i + 1 < len(pattern):
            e = pattern[i + 1]
            if e == "u" and pattern[i + 2:i + 3] == "{" and "}" in pattern[i:]:
                end = pattern.index("}", i)
                out += "\\U%08x" % int(pattern[i + 3:end], 16)
                i = end + 1
                continue
            if e in sets:
                out += sets[e] if inside else "[" + sets[e] + "]"
            else:
                out += c + e
            i += 2
            continue
        if not inside and c == "[":
            inside = True
            first = i + 1
            if pattern[first:first + 1] == "^":
                out += c
                i += 1
                c = "^"
                first += 1
        elif inside and c == "]" and i != first:
            inside = False
        elif inside and c == "[":
            c = "\\["
        out += c
        i += 1
    return out


def gen(rng, depth, letters=False):
    """A random valid pattern."""
    def atom(d):
        if letters and rng.random() < 0.45:
            k = rng.random()
            if d > 0 and k < 0.12:
                return rng.choice(["(?i:", "(?m:", "(?s:", "(?is:"]) + alt(d - 1) + ")"
            return rng.choice(LETTERS if k < 0.6 else LETTER_CLASSES)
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
        if letters and rng.random() < 0.2:
            parts.insert(rng.randint(0, len(parts)), rng.choice(["^", "$", "\\b", "\\b", "\\B"]))
        return "".join(parts)

    def alt(d):
        n = rng.choice([1, 1, 1, 2, 2, 3])
        return "|".join(cat(d) for _ in range(n))

    if letters:
        return rng.choice(FLAGS) + alt(depth)
    return alt(depth)


SOUP = ["a", "a", "b", "c", ".", "(", "(", ")", ")", "(?:", "|", "*", "+", "?", "*?", "+?", "??", "{2}", "{1,2}", "{0,}", "{2,}?", "{", "}", ",", "1", "[", "]", "^", "$", "-", "\\d", "\\w", "\\s", "\\W", "\\.", "\\\\", "[a-c]", "[^b]", "\\", "\\b", "\\1", "\\x6", "\\x62", "(?", "{,2}", "{2,1}", "[b-a]", "[\\d-a]", "*+", "{1001}"]


def soup(rng, letters=False):
    if letters:
        return rng.choice(FLAGS) + "".join(rng.choice(rng.choice([SOUP, LETTER_SOUP])) for _ in range(rng.randint(1, 7)))
    return "".join(rng.choice(SOUP) for _ in range(rng.randint(1, 7)))


def text_of(rng, letters=False):
    n = rng.choice([0, 1, 2, 3, 4, 5, 6, 8, 12])
    if letters:
        few = rng.sample("\u00e9\u00c9\u00e8\u00e3\u00c3A\u00df\u0436\u0416\u03c3\u03a3\u03c2\u6f22\U0001f600\u2014\u0178\u00ff", 4)
        t = "".join(rng.choice("aabcxB- _1\n" + "".join(few) * 2) for _ in range(n))
        return t.rstrip("\n")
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


def raw(s):
    """A piece of a text as bytes."""
    return s if isinstance(s, bytes) else s.encode("utf-8")


def show(m):
    gs = ",".join("" if g is None else raw(g).hex() for g in m.groups())
    return "%d:%d:%s" % (len(raw(m.string[:m.start()])), len(raw(m.string[:m.end()])), gs)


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
                    out += raw(m.group(0))
                elif g <= m.re.groups:
                    out += raw(m.group(g) or b"")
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
        res += raw(text[last:m.start()]) + expand(m, repl)
        last = m.end()
        if m.end() > m.start():
            pieces.append(raw(text[slast:m.start()]))
            slast = m.end()
    res += raw(text[last:])
    pieces.append(raw(text[slast:]))
    return "%s %s [%s] r%s s%s" % ("true" if first else "false", show(first) if first else "-", ";".join(show(m) for m in ms), bytes(res).hex(), ",".join(p.hex() for p in pieces))


POSSESSIVE = re.compile(r"(?:[*+?]|\{\d+(?:,\d*)?\})\+")


def by_design(pattern, lychee_ok, python_ok):
    """The name of the documented difference that explains a disagreement on validity, or None."""
    if python_ok and not lychee_ok:
        if POSSESSIVE.search(pattern):
            return "possessive quantifier"
        if re.search(r"\(\?[imsaLux-]*[aLux-]", pattern):
            return "other inline flags"
        if "{," in pattern:
            return "{,n}"
        if re.search(r"\{\d{4,}", pattern):
            return "repeat count over 1000"
        if re.search(r"\\[A-Za-z0-9]", pattern):
            return "an escape std/regex does not have (\\b, \\1, \\a)"
    if lychee_ok and not python_ok:
        if "{," in pattern:
            return "{,n}"
        if "[\\d-" in pattern:
            return "class escape at the low end of a range"
    return None


def valid_matches(pat, rx, tb, line):
    """True when the matches std/regex lists are leftmost and possible for the pattern."""
    spans = [tuple(int(v) for v in x.split(":")[:2]) for x in line.split(" ")[2][1:-1].split(";") if x]
    first = line.split(" ")[1]
    letters = isinstance(tb, str)
    if letters:
        # Places in letters, not in bytes.
        at = {len(tb[:i].encode("utf-8")): i for i in range(len(tb) + 1)}
        if any(v not in at for x in spans for v in x):
            return False
        if first != "-" and first.split(":")[:2] == [str(v) for v in (spans or [(-1, -1)])[0]]:
            first = "%d:%d" % tuple(at[v] for v in spans[0])
        spans = [(at[a], at[b]) for a, b in spans]
    if (first == "-") != (not spans) or (spans and first.split(":")[:2] != [str(spans[0][0]), str(spans[0][1])]):
        return False
    if (line.split(" ")[0] == "true") != bool(spans):
        return False
    pos = 0
    for start, end in spans:
        m = rx.search(tb, pos)
        if m is None or m.start() != start:
            return False
        rest = "(?=[\\s\\S]{%d}\\Z)" % (len(tb) - end)
        if letters:
            flags = re.match(r"(?:\(\?[ims]+\))*", pat).group(0)
            exact = re.compile(flags + "(?:" + pat[len(flags):] + ")" + rest)
        else:
            exact = re.compile(b"(?:" + pat + b")" + rest.encode())
        if exact.match(tb, start) is None:
            return False
        pos = end if end > start else end + 1
    return pos > len(tb) or rx.search(tb, pos) is None


def oracle(items):
    """What Python says for each (pattern, replacement, texts, result lines): None when the
    pattern does not compile, else (groups, [(expected line, finditer differs, verdict)])."""
    warnings.simplefilter("ignore")
    out = []
    for pat, repl, texts, lines, letters in items:
        enc = (lambda t: t) if letters else (lambda t: t.encode("latin-1"))
        src = written_out(pat) if letters else pat.encode("latin-1")
        try:
            rx = re.compile(src)
            loop = nullable_loop(src)
        except (re.error, RecursionError, OverflowError):
            out.append(None)
            continue
        rows = []
        for t, line in zip(texts, lines):
            tb = enc(t)
            native = [(m.start(), m.end()) for m in rx.finditer(tb)]
            want = want_line(rx, tb, repl.encode("latin-1"))
            verdict = "same"
            if line != want:
                verdict = "other"
                if loop and line.startswith(("true ", "false ")):
                    verdict = "valid" if valid_matches(src, rx, tb, line) else "invalid"
            rows.append((want, native != [(m.start(), m.end()) for m in all_matches(rx, tb)], verdict))
        out.append((rx.groups, rows))
    return out


class Oracle:
    """Runs `oracle` in another process, so that a pattern on which Python's backtracking
    takes forever can be given up on."""

    def __init__(self):
        self.pool = multiprocessing.Pool(1)
        self.slow = 0

    def ask(self, items, timeout):
        try:
            return self.pool.apply_async(oracle, (items,)).get(timeout)
        except multiprocessing.TimeoutError:
            self.pool.terminate()
            self.pool = multiprocessing.Pool(1)
            return None

    def run(self, items):
        out = []
        for i in range(0, len(items), 500):
            chunk = items[i:i + 500]
            res = self.ask(chunk, 30)
            if res is None:
                res = []
                for it in chunk:
                    one = self.ask([it], 3)
                    if one is None:
                        self.slow += 1
                        res.append("slow")
                    else:
                        res.append(one[0])
            out += res
        self.pool.terminate()
        return out


def main():
    args = lychdiff.parser(__doc__.split("\n")[0], 30000).parse_args()
    rng = random.Random(args.seed)
    rep = lychdiff.Report("std/regex")
    warnings.simplefilter("ignore")

    pats = ["", "a", "a*", "(a*)*", "(a*)+", "(a|aa)+$", "(a+)+$", "(.*)*x", "a?a?a?aaa", "(a|ab)(c|bcd)(d*)", "^$", "$^", "a|", "|a", "()", "(|a)+", "(a)|b", "(?:(a)|b)*", "a{2}{3}", "{2}", "a{,2}", "x*{2}", "[a", "a)", "(a", "\\", "a**", "a{2,1}", "a{1001}", "^*", "$+", "(?i)a", "[b-a]"]
    kinds = ["fixed"] * len(pats)
    letters = [False] * len(pats)
    for _ in range(args.cases):
        pats.append(gen(rng, rng.choice([0, 1, 1, 2, 2, 3])))
        kinds.append("grammar")
        letters.append(False)
        pats.append(gen(rng, rng.choice([0, 1, 1, 2, 2, 3]), True))
        kinds.append("grammar")
        letters.append(True)
    for _ in range(args.cases // 2):
        pats.append(soup(rng))
        kinds.append("soup")
        letters.append(False)
        pats.append(soup(rng, True))
        kinds.append("soup")
        letters.append(True)

    lines = []
    items = []
    for pat, wide in zip(pats, letters):
        repl = rng.choice(REPLS)
        texts = [text_of(rng, wide) for _ in range(4)]
        items.append((pat, repl, texts))
        hx = (lambda t: lychdiff.hx(t.encode("utf-8").decode("latin-1"))) if wide else lychdiff.hx
        lines.append("P %s %s" % (hx(pat), hx(repl)))
        for t in texts:
            lines.append("T " + hx(t))
    got = lychdiff.run_lychee(args.lychee, "regex", PROGRAM, lines)
    assert len(got) == len(lines), "result lines"
    judge = Oracle()
    it = iter(got)
    asked = []
    heads = []
    for (pat, repl, texts), wide in zip(items, letters):
        heads.append(next(it))
        asked.append((pat, repl, texts, [next(it) for _ in texts], wide))
    answers = judge.run(asked)

    design = {}
    errors = {}
    loops = 0
    finditer_differs = 0
    compared = 0
    for (pat, repl, texts, rows, _), g, ans in zip(asked, heads, answers):
        lychee_ok = g.startswith("ok")
        if not lychee_ok:
            msg = g[2:].split(" at position")[0]
            errors[msg] = errors.get(msg, 0) + 1
        if ans == "slow":
            continue
        if lychee_ok != (ans is not None):
            why = by_design(pat, lychee_ok, ans is not None)
            if why:
                design[why] = design.get(why, 0) + 1
            else:
                rep.check("which patterns compile", repr(pat), g, "ok" if ans else "an error")
            continue
        if not lychee_ok or "{," in pat:
            continue
        groups, wants = ans
        rep.check("number of groups", repr(pat), g, "ok %d" % groups)
        for text, g, (w, differs, verdict) in zip(texts, rows, wants):
            if text == "" and "\\B" in pat:
                # Python before 3.14 finds no \B in an empty text; Go, Rust and JavaScript do.
                continue
            compared += 1
            case = "pattern %r text %r replacement %r" % (pat, text, repl)
            if verdict == "valid":
                loops += 1
                rep.total += 1
            elif verdict == "invalid":
                rep.check("a loop that can match nothing: leftmost and possible matches", case, g, "another match is fine, this one is not: Python gives " + w)
            else:
                rep.check("match, find, find_all, replace, split", case, g, w)
            if differs:
                finditer_differs += 1
    if judge.slow:
        rep.note("%d patterns skipped: Python's backtracking did not finish them in 3 seconds" % judge.slow)
    rep.note("%d patterns (%d from the grammar, %d token soups), %d pattern and text pairs compared" % (len(pats), kinds.count("grammar"), kinds.count("soup"), compared))
    rep.note("%d pairs with a loop that can match nothing where Python takes another match: checked to be leftmost and possible (by design)" % loops)
    rep.note("%d pairs where Python's finditer gives other matches after an empty match (by design)" % finditer_differs)
    for why, c in sorted(design.items()):
        rep.note("%d patterns accepted by one side only, by design: %s" % (c, why))
    rep.note("compile errors seen: " + ", ".join("%s (%d)" % kv for kv in sorted(errors.items())))
    rep.finish()


if __name__ == "__main__":
    main()
