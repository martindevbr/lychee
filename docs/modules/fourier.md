# std/fourier

The Fourier transform of real and complex numbers of any length, convolution, power spectra and small filters, with the names and definitions of `numpy.fft`, NumPy and `scipy.signal`. The names of std/math come with it.

```
struct Spectrum { re []float  im []float }      complex numbers: number k is re[k] + i im[k]

rfft(xs []float) Spectrum          the waves in real numbers: numbers 0 to n / 2
irfft(s Spectrum, n int) []float   the way back; n is needed since n and n + 1 give the same count
fft(z Spectrum) Spectrum           for complex numbers: out[k] = sum of z[j] exp(-2 pi i j k / n)
ifft(z Spectrum) Spectrum          the way back, divided by n
magnitude(s Spectrum) []float      the absolute value of each number
rfftfreq(n, d)   fftfreq(n, d)     the frequency of each number of rfft and fft, for samples d apart

convolve(a, b []float) []float     len(a) + len(b) - 1 numbers, as numpy.convolve
correlate(a, b []float) []float    as numpy.correlate with mode "full": no shift is at len(b) - 1

welch(xs, fs, nperseg int) !Psd    .freqs .power: mean over pieces that overlap by half, window of Hann
periodogram(xs, fs) !Psd           all of xs at once, no window
hann(n)  hamming(n)  blackman(n)   windows, the same from both ends
firwin(numtaps int, cutoff, fs) ![]float     weights that let frequencies below cutoff pass
lfilter(b, a, xs []float) ![]float           a filter from its coefficients; a = [1] for the weights of firwin
```

```
import "std/fourier"

fn main() ! {
	fs := 1000.0
	xs := make([]float, 4000)
	for i in 0..4000 { xs[i] = sin(2 * PI * 50 * float(i) / fs) + random_float() }
	p := welch(xs, fs, 1000)?
	top := 0
	for k, x in p.power { if x > p.power[top] { top = k } }
	println("strongest at ${p.freqs[top]} Hz")
}
```

- **Any length is fast**, also a prime: a length with a large prime factor becomes a convolution (Bluestein), about 5 times the time of a length near it. Lengths of 2, 3 and 5 only are the fastest.
- `rfft` of an odd length takes twice the time, since only even ones are halved.
- Both parts of a `Spectrum` need the same length, and `irfft` needs n / 2 + 1 numbers: anything else stops the program. An empty list gives an empty result.
- `welch` and `periodogram` are those of SciPy: the mean of each piece is taken away, and `power` is per unit of frequency, one-sided, so that its sum times the step of `freqs` is about the variance. SciPy's default for `nperseg` is 256.
- `convolve` multiplies directly up to 200 weights, which is exact for whole numbers, and by the transform above; then the error is about 1e-16 of the largest possible result, and whole numbers need `round`.
- `rfft` keeps its own copy of the numbers; there is no form that works in place, because the result has another type.

**Accuracy.** The root of the mean square error is below 1e-15 of the result for every length from 1 to 2,000 and for primes up to 100,003, against NumPy with long doubles (`tests/tools/diff_fourier.py`); NumPy's own is the same.

**Speed**, in microseconds, on a Ryzen 5 5600GT while other programs ran (`docs/bench/fourier.lych`, `fourier.py`):

| | std/fourier | NumPy, SciPy |
|---|---|---|
| `fft`, `rfft` of 64 | 2.0, 2.5 | 8.8, 8.6 |
| of 1,024 | 23, 18 | 28, 19 |
| of 1,009, a prime | 142, 136 | 125, 123 |
| of 44,100 | 1,460, 1,030 | 1,150, 660 |
| of 65,536 | 1,530, 1,070 | 2,800, 750 |
| of 1,000,000 | 46,500, 28,000 | 42,900, 22,500 |
| of 1,000,003, a prime | 335,000, 315,000 | 275,000, 283,000 |
| `convolve` 100,000 with 9, with 5,000 | 280, 6,200 | 350, 6,160 |
| `welch` 100,000 by 1,024 | 2,650 | 12,400 |
| `lfilter` 100,000, order 4 | 800 | 930 |
