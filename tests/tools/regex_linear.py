"""Times std/regex on patterns that make backtracking engines blow up.

    python tests/tools/regex_linear.py [--sizes 1000,10000,100000] [--lychee PATH]

Each pattern runs on inputs of growing size and the time must grow about in
step with the size. The script prints the timings and exits with status 1
when a run on ten times the text takes more than 40 times as long (times
under 60 ms are too small to judge), or when an answer is wrong.

One row is expected to grow with the square and is only reported: a?{n}a{n}
on a^n, where the pattern grows with the text. The time is the text length
times the program size, and past 100000 instructions the pattern is refused.
"""
import argparse
import sys

import lychdiff

PROGRAM = r'''
import "std/fs"
import "std/regex"
''' + lychdiff.HEX_HELPERS + r'''
fn main() ! {
	for line in split(read_file(args()[0])?, "\n") {
		p := split(line, " ")
		text := repeat(unhex(p[2]), parse_int(p[3])?) + unhex(p[4])
		t0 := time_ms()
		re := regex_compile(unhex(p[1])) catch e {
			println("0 error")
			continue
		}
		res := ""
		best := 1000000000
		for round in 0..3 {
			t0 = time_ms()
			if p[0] == "match" {
				res = str(regex_match(re, text))
			} else if p[0] == "find" {
				res = "none"
				if m := regex_find(re, text) { res = "${m.start}:${m.end}" }
			} else if p[0] == "all" {
				res = str(len(regex_find_all(re, text)))
			} else if p[0] == "replace" {
				res = str(len(regex_replace(re, text, "<$0>")))
			} else {
				res = str(len(regex_split(re, text)))
			}
			best = min(best, time_ms() - t0)
			if best > 2000 { break }
		}
		println("${best} ${res}")
	}
}
'''

# (label, operation, pattern(n), unit, tail, expected(n), must be linear)
CASES = [
    ("(a*)*b", "match", lambda n: "(a*)*b", "a", "", lambda n: "false", True),
    ("(a*)*b, b at the end", "find", lambda n: "(a*)*b", "a", "b", lambda n: "0:%d" % (n + 1), True),
    ("(a|aa)+$", "match", lambda n: "(a|aa)+$", "a", "b", lambda n: "false", True),
    ("^(a|aa)+$", "find", lambda n: "^(a|aa)+$", "a", "", lambda n: "0:%d" % n, True),
    ("(a+)+$", "match", lambda n: "(a+)+$", "a", "!", lambda n: "false", True),
    ("^(a+)+$", "match", lambda n: "^(a+)+$", "a", "!", lambda n: "false", True),
    ("(.*)*x", "match", lambda n: "(.*)*x", "a", "", lambda n: "false", True),
    ("(x+x+)+y", "match", lambda n: "(x+x+)+y", "x", "", lambda n: "false", True),
    ("(a|a)*b", "match", lambda n: "(a|a)*b", "a", "", lambda n: "false", True),
    ("(a?|b??)*c", "match", lambda n: "(a?|b??)*c", "ab", "", lambda n: "false", True),
    ("(.*a){12}", "match", lambda n: "(.*a){12}", "b", "aaaaaaaaaaa", lambda n: "false", True),
    (".*.*.*=.*", "match", lambda n: ".*.*.*=.*", "a", "", lambda n: "false", True),
    ("\\w+@\\w+\\.com", "match", lambda n: "\\w+@\\w+\\.com", "a", "", lambda n: "false", True),
    ("(\\w+\\s*)*$", "match", lambda n: "(\\w+\\s*)*$", "ab ", "!", lambda n: "true", True),
    (".*?x", "find", lambda n: ".*?x", "a", "x", lambda n: "0:%d" % (n + 1), True),
    ("[a-z]+\\d", "find", lambda n: "[a-z]+\\d", "a", "", lambda n: "none", True),
    ("find_all \\w+", "all", lambda n: "\\w+", "word ", "", lambda n: str(n), True),
    ("find_all a (n matches)", "all", lambda n: "a", "a", "", lambda n: str(n), True),
    ("replace a|b", "replace", lambda n: "a|b", "ab", "", lambda n: str(6 * n), True),
    ("replace of nothing: z", "replace", lambda n: "z", "ab", "", lambda n: str(2 * n), True),
    ("split ,", "split", lambda n: ",", "ab,", "", lambda n: str(n + 1), True),
    ("replace x* (empty matches)", "replace", lambda n: "x*", "ab", "", lambda n: str(2 * n + 2 * (2 * n + 1)), True),
    ("a?{n}a{n} written out", "match", lambda n: "a?" * n + "a" * n, "a", "", lambda n: "true" if 3 * n < 100000 else "error", False, [100, 1000, 3000, 40000]),
    # Each match is settled only at the end of the text.
    ("find_all a*b|a", "all", lambda n: "a*b|a", "a", "", lambda n: str(n), True),
    ("find_all a*b|a, b at the end", "all", lambda n: "a*b|a", "a", "b", lambda n: "1", True),
    ("find_all (a|b)*c|(a)|b", "all", lambda n: "(a|b)*c|(a)|b", "ab", "", lambda n: str(2 * n), True),
    ("find_all (.*)*x|", "all", lambda n: "(.*)*x|", "a", "", lambda n: str(n + 1), True),
    ("replace a*b|(a)", "replace", lambda n: "a*b|(a)", "a", "", lambda n: str(3 * n), True),
    ("split a*b|a", "split", lambda n: "a*b|a", "a", "", lambda n: str(n + 1), True),
    # One match over the whole text, its groups found block by block.
    ("find ((a)|(b))*", "find", lambda n: "((a)|(b))*", "ab", "", lambda n: "0:%d" % (2 * n), True),
    ("300 groups, every byte", "all", lambda n: "(a?)" * 300, "a", "", lambda n: str((n + 299) // 300 + 1), True, [300, 3000, 30000]),
]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--sizes", default="1000,10000,100000")
    ap.add_argument("--lychee", default=lychdiff.default_lychee())
    ap.add_argument("--seed", type=int, default=1, help="unused: the inputs are fixed")
    args = ap.parse_args()
    sizes = [int(x) for x in args.sizes.split(",")]
    lines = []
    for case in CASES:
        op, pat, unit, tail = case[1:5]
        for n in (case[7] if len(case) > 7 else sizes):
            lines.append("%s %s %s %d %s" % (op, lychdiff.hx(pat(n)), lychdiff.hx(unit), n, lychdiff.hx(tail)))
    got = lychdiff.run_lychee(args.lychee, "regex_linear", PROGRAM, lines, timeout=3600)
    it = iter(got)
    bad = 0
    for case in CASES:
        label, want, linear = case[0], case[5], case[6]
        ns = case[7] if len(case) > 7 else sizes
        times = []
        for n in ns:
            ms, res = next(it).split(" ")
            times.append(int(ms))
            if res != want(n):
                print("WRONG ANSWER %s n=%d: %s, expected %s" % (label, n, res, want(n)))
                bad += 1
        for i in range(1, len(ns)):
            a, b, step = times[i - 1], times[i], ns[i] / ns[i - 1]
            if linear and b >= 60 and b > 4 * step * max(a, 1):
                bad += 1
                print("NOT LINEAR %s: %d ms at n=%d, %d ms at n=%d" % (label, a, ns[i - 1], b, ns[i]))
        cells = "  ".join("n=%d: %s" % (n, "refused" if want(n) == "error" else "%d ms" % t) for t, n in zip(times, ns))
        note = "" if linear else "  (grows with the square by nature)"
        print("%-28s %s%s" % (label, cells, note))
    print("std/regex linear time: %d rows, %d problems" % (len(CASES), bad))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
