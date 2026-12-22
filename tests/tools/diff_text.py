"""Differential test of the routines for short texts against Python's bytes.

    python tests/tools/diff_text.py [--seed N] [--cases N] [--lychee PATH]

Slices, joined pieces, comparison, hashing, upper and lower, and the search for a byte handle
texts a word at a time and read their last bytes as one masked word. The cases have every
length from 0 to 40, pieces cut at every offset of a text of several pages, so that some end
at the last byte of a page, bytes 0, 0x7F, 0x80 and 0xFF, pairs that differ in one byte, and
a separator before, at and after the end of a piece. Each result is written in hexadecimal.
"""
import random

import lychdiff

PROGRAM = r'''
import "std/fs"
''' + lychdiff.HEX_HELPERS + r'''
fn n(s str) int { return parse_int(s) or -1 }

fn main() ! {
	lines := split(read_file(args()[0])?, "\n")
	big := unhex(lines[0])
	counts := make(map[str]int)
	for line in lines[1..] {
		p := split(line, " ")
		a := big[n(p[0])..n(p[0]) + n(p[1])]
		b := big[n(p[2])..n(p[2]) + n(p[3])]
		c := unhex(p[4])
		sep := unhex(p[5])
		out := make([]str, 0)
		append(out, a)
		append(out, a + b)
		append(out, a + b + c)
		append(out, "${a}${b}${c}${a}")
		append(out, "${a}${n(p[1]) - 20}${c}")
		append(out, upper(a))
		append(out, lower(a))
		append(out, "${a == b} ${a == c} ${c == a[..]} ${a + b == b + a}")
		append(out, "${find(a, sep)} ${find(b, sep)} ${find_from(a + b, sep, 3)}")
		parts := split(a, sep)
		append(out, "${len(parts)}")
		for x in parts { append(out, x) }
		counts[a] = (counts[a] or 0) + 1
		counts[c] = (counts[c] or 0) + 1
		append(out, "${counts[a]} ${counts[c]} ${len(counts)}")
		for i, x in out { out[i] = tohex(x) }
		println(join(out, " "))
	}
}
'''

SPECIAL = [0, 0x7F, 0x80, 0xFF, 0x40, 0x41, 0x5A, 0x5B, 0x60, 0x61, 0x7A, 0x7B, 0x20]


def swap_case(s, first):
    return bytes(c ^ 32 if first <= c < first + 26 else c for c in s)


def main():
    args = lychdiff.parser(__doc__.splitlines()[0], 40000).parse_args()
    rng = random.Random(args.seed)
    rep = lychdiff.Report("short texts")
    # Bytes from 0xF8 on and lone ones from 0x80 to 0xBF are in no letter that upper changes.
    alphabet = [c for c in SPECIAL * 3 + list(range(0x20, 0x7F))]
    big = bytes(rng.choice(alphabet) for _ in range(3 * 4096 + 77))
    lines, want = [big.hex()], []
    counts = {}
    for k in range(args.cases):
        i, m = rng.randrange(len(big) - 40), rng.randrange(41) if k % 2 else k // 2 % 41
        if k % 3 == 0:
            i = k // 3 % (len(big) - 40)
        j, q = rng.randrange(len(big) - 40), rng.randrange(41)
        a, b = big[i:i + m], big[j:j + q]
        c = bytearray(a)
        r = rng.random()
        if r < 0.5 and c:
            c[rng.randrange(len(c))] = rng.choice(alphabet)
        elif r < 0.7:
            c = c[:rng.randrange(len(c) + 1)]
        c = bytes(c)
        sep = bytes([rng.choice(list(a) + [rng.choice(alphabet)])])
        lines.append("%d %d %d %d %s %s" % (i, m, j, q, c.hex(), sep.hex()))
        t = lambda v: b"true" if v else b"false"
        parts = a.split(sep)
        counts[a] = counts.get(a, 0) + 1
        counts[c] = counts.get(c, 0) + 1
        out = [a, a + b, a + b + c, a + b + c + a, a + b"%d" % (m - 20) + c, swap_case(a, 97), swap_case(a, 65),
               b" ".join([t(a == b), t(a == c), t(c == a), t(a + b == b + a)]),
               b"%d %d %d" % (a.find(sep), b.find(sep), (a + b).find(sep, 3)), b"%d" % len(parts)] + parts + [b"%d %d %d" % (counts[a], counts[c], len(counts))]
        want.append(" ".join(x.hex() for x in out))
    got = lychdiff.run_lychee(args.lychee, "text", PROGRAM, lines)
    lychdiff.compare(rep, "text", lines[1:], got, want)
    rep.finish()


main()
