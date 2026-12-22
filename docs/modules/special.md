# std/special

The error function, gamma and beta, with the names, arguments and definitions of `scipy.special`. std/stats, which is built on them, has these names too, and so do they have those of std/math.

```
erf(x)   erfc(x)                      2 / sqrt(pi) times the integral of exp(-t*t) from 0 to x; erfc is 1 - erf
erfinv(y)                             the x with erf(x) = y
gamma(x)   lgamma(x)                  gamma(n + 1) is n!; lgamma is ln |gamma(x)|, which does not overflow
beta(a, b)   betaln(a, b)             gamma(a) gamma(b) / gamma(a + b), and its logarithm
gammainc(a, x)   gammaincc(a, x)      the incomplete gamma function P(a, x), from 0 to 1, and Q = 1 - P
betainc(a, b, x)                      the incomplete beta function I(a, b, x), from 0 to 1; 1 - I is betainc(b, a, 1 - x)
gammaincinv(a, p)                     the x with gammainc(a, x) = p
betaincinv(a, b, p)                   the x with betainc(a, b, x) = p
```

All arguments and results are floats. Outside the domain (a or b not above 0, x below 0) the result is `nan`, as in std/math; `gamma` overflows to `inf` above 171.6.

**Accuracy**, as relative errors against mpmath on random inputs over the whole range, results down to 1e-290 included (`tests/tools/special_accuracy.py`):

| Function | Largest | Median |
|---|---|---|
| `erf` `erfc` | 3e-16 | 6e-17 |
| `erfinv` | 6e-16 | 1e-16 |
| `gamma` `lgamma` `betaln` | 8e-16 | 1e-16 |
| `beta` | 3e-14 | 3e-16 |
| `gammainc` `gammaincc`, a up to 1e7 | 7e-14 | 2e-16, for a above 1e4 5e-15 |
| `betainc`, a and b up to 1e4 | 7e-14 | 3e-16 |
| `gammaincinv` `betaincinv` | 8e-14 | 3e-16 |

The large errors are those of results as small as 1e-250, where the exponent holds the digits. `lgamma` of a negative number loses digits near its zeros. The time of `betainc` grows with the square root of the larger parameter: 0.4 us for 1,000 and about 1 ms for 1e10.
