"""std/fourier against NumPy and SciPy.

    python tests/tools/diff_fourier.py [--seed N] [--cases N]

fft, ifft, rfft and irfft for every length from 1 to 2,000, large primes and other lengths:
the relative error (root of the mean square) against numpy.fft, with long doubles where the
system has them (Linux). Then convolve, correlate, windows, welch, periodogram, lfilter and
firwin on random input.
"""
import json
import math
import os
import random
import struct
import subprocess

import numpy as np
import scipy.signal as sg

import lychdiff

LENGTHS = list(range(1, 2001)) + [4096, 5003, 10007, 30030, 44100, 65536, 65537, 99991, 2 * 49999, 3 ** 10, 7 ** 5, 13 ** 4, 131072, 100003]
PROGRAM = '''import "std/fs"
import "std/json"
import "std/fourier"

struct Case { f str  xs []float  ys []float  n int }

fn put(buf []byte, xs []float) {
	for x in xs {
		b := float_bits(x)
		for i in 0..8 { append(buf, byte((b >> (8 * i)) & 255)) }
	}
}

fn data(n int, k int) []float {
	out := make([]float, n)
	for j in 0..n { out[j] = float(((j % 1000) * (j % 977) * 7919 + k * j) % 1000003) / 1000003 - 0.5 }
	return out
}

fn answer(c Case) ![]float {
	if c.f == "convolve" { return convolve(c.xs, c.ys) }
	if c.f == "correlate" { return correlate(c.xs, c.ys) }
	if c.f == "hann" { return hann(c.n) }
	if c.f == "hamming" { return hamming(c.n) }
	if c.f == "blackman" { return blackman(c.n) }
	if c.f == "rfftfreq" { return rfftfreq(c.n, 0.1) }
	if c.f == "fftfreq" { return fftfreq(c.n, 0.1) }
	if c.f == "welch" { return welch(c.xs, 8, c.n)?.power }
	if c.f == "welch freqs" { return welch(c.xs, 8, c.n)?.freqs }
	if c.f == "periodogram" { return periodogram(c.xs, 8)?.power }
	if c.f == "lfilter" { return lfilter(c.ys[..c.n], c.ys[c.n..], c.xs)? }
	if c.f == "firwin" { return firwin(c.n, c.ys[0], 2)? }
	fail "no function"
}

fn main() ! {
	a := args()
	out := make([]byte, 0)
	for w in split(a[0], ",") {
		n := parse_int(w)?
		z := Spectrum{re: data(n, 3), im: data(n, 5)}
		f := fft(z)
		put(out, f.re)
		put(out, f.im)
		b := ifft(z)
		put(out, b.re)
		put(out, b.im)
		r := rfft(z.re)
		put(out, r.re)
		put(out, r.im)
		put(out, irfft(r, n))
	}
	write_file(a[1], str(out))?
	for line in lines(read_all()) { println(json_encode(answer(json_decode[Case](line)?)?)) }
}
'''


def data(n, k):
    j = np.arange(n, dtype=np.int64)
    return (((j % 1000) * (j % 977) * 7919 + k * j) % 1000003) / 1000003 - 0.5


def main():
    p = lychdiff.parser(__doc__, 400)
    a = p.parse_args()
    r = random.Random(a.seed)
    rep = lychdiff.Report("std/fourier")
    os.makedirs(lychdiff.WORK, exist_ok=True)
    src = os.path.join(lychdiff.WORK, "fourier.lych")
    exe = os.path.join(lychdiff.WORK, "fourier" + (".exe" if os.name == "nt" else ""))
    raw = os.path.join(lychdiff.WORK, "fourier.bin")
    open(src, "w", newline="\n").write(PROGRAM)
    subprocess.run([a.lychee, "build", src, "-o", exe], check=True, stdout=subprocess.DEVNULL)
    cases = []

    def add(f, want, xs=(), ys=(), n=0, scale=1.0):
        cases.append((dict(f=f, xs=[float(x) for x in xs], ys=[float(y) for y in ys], n=n), np.asarray(want, float), scale))

    for i in range(a.cases):
        n, m = r.choice([1, 2, 10, 60, 61, 300, 2000]), r.choice([1, 3, 59, 61, 100, 700])
        x = [r.gauss(0, 1) for _ in range(n)]
        y = [r.gauss(0, 1) for _ in range(m)]
        s = np.linalg.norm(x) * np.linalg.norm(y)
        add("convolve", np.convolve(x, y), x, y, scale=s)
        add("correlate", np.correlate(x, y, "full"), x, y, scale=s)
        n = r.randrange(1, 300)
        add("hann", np.hanning(n), n=n)
        add("hamming", np.hamming(n), n=n)
        add("blackman", np.blackman(n), n=n)
        add("rfftfreq", np.fft.rfftfreq(n, 0.1), n=n, scale=10)
        add("fftfreq", np.fft.fftfreq(n, 0.1), n=n, scale=10)
        x = [r.gauss(3, 1) for _ in range(r.randrange(2, 700))]
        k = r.randrange(2, len(x) + 1)
        f, w = sg.welch(np.array(x), 8, nperseg=k)
        add("welch", w, x, n=k)
        add("welch freqs", f, x, n=k)
        add("periodogram", sg.periodogram(np.array(x), 8)[1], x)
        b, c = sg.butter(r.randrange(1, 5), r.uniform(0.1, 0.9))
        add("lfilter", sg.lfilter(b, c, x), x, list(b) + list(c), n=len(b), scale=10)
        t, u = r.randrange(2, 80), r.uniform(0.02, 0.98)
        add("firwin", sg.firwin(t, u, fs=2), ys=[u], n=t)
    out = subprocess.run([exe, ",".join(map(str, LENGTHS)), raw], input="\n".join(json.dumps(c[0]) for c in cases), capture_output=True, text=True, check=True).stdout.splitlines()
    for (c, want, scale), line in zip(cases, out):
        got = np.array(json.loads(line), float)
        gap = np.max(np.abs(got - want)) if len(got) == len(want) else math.inf
        rep.check(c["f"], str(c)[:200] + " gap %g" % gap, bool(gap <= 2e-13 * scale), True)
    nums = np.fromfile(raw, "<f8")
    at = 0

    def take(n):
        nonlocal at
        at += n
        return nums[at - n:at]

    worst = {}
    exact = np.longdouble
    for n in LENGTHS:
        x, y = data(n, 3), data(n, 5)
        z = x.astype(exact) + 1j * y.astype(exact)
        h = n // 2 + 1
        for kind, got, want, plain in (
            ("fft", take(n) + 1j * take(n), np.fft.fft(z), lambda: np.fft.fft(x + 1j * y)),
            ("ifft", take(n) + 1j * take(n), np.fft.ifft(z), lambda: np.fft.ifft(x + 1j * y)),
            ("rfft", take(h) + 1j * take(h), np.fft.rfft(x.astype(exact)), lambda: np.fft.rfft(x)),
            ("round trip", take(n), x, lambda: np.fft.irfft(np.fft.rfft(x), n))):
            size = np.linalg.norm(want.astype(complex))
            e = float(np.linalg.norm((got - want).astype(complex)) / size)
            o = float(np.linalg.norm((plain() - want).astype(complex)) / size)
            rep.check(kind, "%d: %g" % (n, e), e < 2e-15, True)
            w = worst.setdefault(kind, [0, 0, 0])
            if e > w[0]:
                w[0], w[1] = e, n
            w[2] = max(w[2], o)
    assert at == len(nums)
    for k, (e, n, o) in worst.items():
        rep.note("%s: largest error %.2g at length %d; NumPy's own %.2g" % (k, e, n, o))
    rep.finish()


if __name__ == "__main__":
    main()
