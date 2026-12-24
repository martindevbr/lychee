"""The seams of loops over bytes with vectors: the copy for the first turns, the vectors, the turns that are left.

    python tests/tools/fuzz_seams.py [LYCHEE]

61 small loops that search, count, carry a flag or a byte or a second place, each with every number of turns
from 0 to 130 and a hit at every place, with other starts, ends beyond the lists, stops, sums that go over and
numbers near the ends of the ints. Written by somebody who had no part in the passes (compiler/opt/bytes*.lych).
The results of the plain compiler (LYCHEE_OPT=0) are those of all others: with vectors, with SSE2 only, with every
loop as the pass made it (`proof` leaves the check out), without vectors.
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
F=[]
def f(body,ret,head='for i in a..n',pre='',): F.append(f"fn t{len(F)}(xs []byte, ys []byte, a int, n int, k int, c byte, q bool) str {{\n{pre}\t{head} {{\n{body}\t}}\n\treturn \"{ret}\"\n}}")
X=['xs[i]','xs[i + 1]','ys[i]']
P={'cnt':'\tv := k\n','fl':'\tg := q\n','w':'\tw := byte(9)\n','at':'\tj := 0\n'}
for x in X:
    f(f"\t\tif {x} == c {{ return \"at ${{i}}\" }}\n","none")
    f(f"\t\tif {x} == c {{ break }}\n\t\tv += 1\n","${v}",pre=P['cnt'])
    f(f"\t\tif {x} == c {{ break }}\n\t\tv += {x}\n","${v}",pre=P['cnt'])
    f(f"\t\tif {x} == c {{ g = !g }}\n\t\tif g {{ v += 1 }}\n","${v} ${g}",pre=P['cnt']+P['fl'])
    f(f"\t\tif {x} == c {{ g = false }} else if !g {{\n\t\t\tg = true\n\t\t\tv += 1\n\t\t}}\n","${v} ${g}",pre=P['cnt']+P['fl'])
    f(f"\t\tif {x} == c {{ g = false }} else if !g {{\n\t\t\tg = true\n\t\t\tv += 1\n\t\t}}\n\t\tif {x} == 77 {{ break }}\n","${v} ${g}",pre=P['cnt']+P['fl'])
    f(f"\t\th := {x} == c\n\t\tif h && !g {{ v += {x} }}\n\t\tg = h\n","${v} ${g}",pre=P['cnt']+P['fl'])
    f(f"\t\tif {x} != w {{ v += 1 }}\n\t\tw = {x}\n","${v} ${w}",pre=P['cnt']+P['w'])
    f(f"\t\tif {x} == w {{ return \"dup ${{i}} ${{v}}\" }}\n\t\tw = {x}\n\t\tv += 1\n","${v} ${w}",pre=P['cnt']+P['w'])
    f(f"\t\tif g && {x} == c {{ return \"pair ${{i}}\" }}\n\t\tg = {x} == 77\n","${g}",pre=P['fl'])
    f(f"\t\tw = {x}\n\t\tif w == c {{ break }}\n","${w}",pre=P['w'])
    f(f"\t\tif {x} == c {{ break }}\n\t\tw = {x}\n\t\tg = w == 77\n","${w} ${g}",pre=P['w']+P['fl'])
    f(f"\t\tif {x} == c {{ g = true }}\n\t\tif {x} == 77 {{ return \"${{g}}\" }}\n","no ${g}",pre=P['fl'])
    f(f"\t\tif {x} == c {{ return \"${{i}} ${{j}}\" }}\n\t\tj += 1\n","${j}",pre=P['at'])
    f(f"\t\tif {x} == c || xs[j] == 77 {{ return \"${{i}} ${{j}} ${{v}}\" }}\n\t\tj += 1\n\t\tv += 1\n","${j} ${v}",pre=P['at']+P['cnt'])
for x in ('xs[i]','ys[i]'):
    f(f"\t\tif {x} == c {{ break }}\n\t\ti += 1\n","${i}",head='while i < n',pre='\ti := a\n')
    f(f"\t\ti += 1\n","${i}",head=f'while i < n && {x} != c',pre='\ti := a\n')
    f(f"\t\ti += 1\n","${i}",head=f'while i < n && ({x} != c || xs[i + 1] != 77)',pre='\ti := a\n')
    f(f"\t\tif {x} == c {{ g = !g }}\n\t\tif {x} == 77 && !g {{ v += 1 }}\n\t\ti += 1\n","${i} ${g} ${v}",head='while i < n',pre='\ti := a\n'+P['cnt']+P['fl'])
    f(f"\t\tif g {{ g = false }} else if {x} == c {{ g = true }} else if {x} == 77 {{ return \"end ${{i}}\" }}\n\t\ti += 1\n","${i} ${g}",head='while i < n',pre='\ti := a\n'+P['fl'])
    f(f"\t\ti += 1\n\t\tif {x} == c {{ break }}\n","${i}",head='while i < n',pre='\ti := a\n')
    f(f"\t\tif {x} == c {{\n\t\t\ti += 1\n\t\t\tcontinue\n\t\t}}\n\t\tif {x} == 77 {{ break }}\n\t\tv += 1\n\t\ti += 1\n","${i} ${v}",head='while i < n',pre='\ti := a\n'+P['cnt'])
    f(f"\t\tif {x} == c {{ break }}\n\t\ti += 2\n","${i}",head='while i < n',pre='\ti := a\n')
N=len(F)
SOURCE = ['import "std/math"\n' + '\n'.join(F)]
SOURCE.append('struct J { t int  xs []byte  ys []byte  a int  n int  k int  c byte  q bool  o str }\nfn go(j J) int {\n\tt := j.t\n'+'\n'.join(f'\tif t == {j} {{ j.o = t{j}(j.xs, j.ys, j.a, j.n, j.k, j.c, j.q) }}' for j in range(N))+'\n\treturn 0\n}')
SOURCE.append('''fn mix(h int, s str) int {
	i := 0
	while i < len(s) {
		h = wrapping_mul(h ^ s[i], 0x100000001B3) ^ (h >> 29)
		i += 1
	}
	return wrapping_add(h, 77)
}
fn main() {
	big := 0x7FFFFFFFFFFFFFFF
	for t in 0..%d {
		h := 7
		stops := 0
		calls := 0
		// every number of turns, every place of a hit and of a second one
		for n in 0..131 {
			places := n + 2
			for at in 0..places {
				r := (n * 31 + at * 7) %% 12
				xs := make([]byte, n + [0, 1, 1, 2, 40, 0][(n + at) %% 6], byte([7, 7, 77, 99, 7, 0][r %% 6]))
				if at < len(xs) { xs[at] = byte([99, 99, 99, 77][(n + at) %% 4]) }
				two := at + [1, 2, 15, 16, 17, 31, 32, 33, 47, 48][at %% 10]
				if two < len(xs) && r > 3 { xs[two] = byte([77, 99][at %% 2]) }
				ys := xs[..]
				if r == 5 { ys = make([]byte, max(n - 1, 0), 7) }
				a := [0, 0, 0, 1, 5, 15, 16, 17, n, n - 1, n + 3, -1][(at + n / 3) %% 12]
				if (at + n) %% 3 != 0 { a = 0 }
				k := [0, 0, 5, big, big - 14, big - 15, big - 16, big - 17, big - 31, big - 48, big - 77 * 16, big - 7 * 20][(at * 5 + n) %% 12]
				j := J{t: t, xs: xs, ys: ys, a: a, n: n + int((at + n) %% 11 == 0), k: k, c: 99, q: (at + n) %% 2 == 0}
				w := __try(go, j)
				if w != "" { stops += 1 }
				calls += 1
				h = mix(mix(h, j.o), w)
			}
		}
		// starts and ends that change nothing, and near the ends of the ints
		xs := make([]byte, 90, 7)
		xs[80] = 99
		for a in [0, 5, 90, 91, 200, -1, -5, -1 << 63, (-1 << 63) + 5, big, big - 1, big - 10, big - 16, big - 40, 0x2000000000000000, 0x1FFFFFFFFFFFFFF0] {
			for n in [0, -1, -1 << 63, (-1 << 63) + 60, 90, 91, 300, big, big - 1, 0x2000000000000001, -90] {
				if a >= 0 && a < n && n > 1000 && a < 1000 && t == -1 { continue }
				j := J{t: t, xs: xs, ys: xs, a: a, n: n, k: 1, c: 99, q: false}
				w := __try(go, j)
				h = mix(mix(h, j.o), w)
			}
		}
		println(t, h, stops, calls)
	}
}''' % N)

WAYS = ["", "avx", "proof", "avx,proof", "bytes", "strides,unroll,states"]


def main():
    exe = ".exe" if os.name == "nt" else ""
    lychee = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "target", "release", "lychee" + exe))
    work = os.path.join(ROOT, "target", "fuzz_seams")
    os.makedirs(work, exist_ok=True)
    path = os.path.join(work, "seams.lych")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(SOURCE) + "\n")

    def run(way, name):
        env = {**os.environ, "LYCHEE_OPT": way}
        out = os.path.join(work, name + exe)
        subprocess.run([lychee, "build", path, "-o", out], check=True, stdout=subprocess.DEVNULL, env=env, timeout=300)
        return subprocess.run([out], check=True, capture_output=True, text=True, timeout=600).stdout.splitlines()

    want = run("0", "plain")
    calls = sum(int(line.split()[3]) for line in want)
    bad = 0
    for k, way in enumerate(WAYS):
        got = run(way, "way%d" % k)
        wrong = [a.split()[0] for a, b in zip(want, got) if a != b]
        if len(got) != len(want) or wrong:
            bad += 1
            print("LYCHEE_OPT=%s: %d lines of %d, wrong in loops %s" % (way, len(got), len(want), " ".join(wrong)))
    print("%d loops, %d calls in %d ways: %s" % (N, calls, len(WAYS), "all the same" if not bad else "%d ways differ" % bad))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
