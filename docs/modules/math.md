# std/math

Float functions and whole-number helpers. Angles are in radians. `sqrt`, `floor`, `ceil`, `round`, `min`, `max` and `abs` are in the core.

```
PI   E                              3.141592653589793 and 2.718281828459045 (constants)
pow(x float, y float) float         x to the power y; pow(x, 0.0) is 1; a negative x needs a whole y, else nan
exp(x float) float                  e to the power x          expm1(x) is exp(x) - 1, accurate near 0
ln(x float) float                   natural logarithm; 0 gives -inf, a negative number gives nan
log2(x float) float                 log10(x float) float      exact for powers of two and of ten
sin(x) cos(x) tan(x)                any size of x: 1e22 is reduced as exactly as 1.0
asin(x) acos(x)                     nan outside -1..1
atan(x float) float                 in (-pi/2, pi/2)
atan2(y float, x float) float       angle of the point (x, y), in [-pi, pi]; y comes first
sinh(x) cosh(x) tanh(x)
hypot(x float, y float) float       sqrt(x*x + y*y) without overflow in the middle
fma(a float, b float, c float) float    a * b + c rounded once, the same bits everywhere
cbrt(x float) float                 cube root, also of negative numbers
is_nan(x float) bool                is_inf(x float) bool
float_bits(x float) int             the 64 bits of the float; float_from_bits(b int) float is the inverse

gcd(a int, b int) int               greatest common divisor, never negative; gcd(0, 0) is 0
lcm(a int, b int) int               least common multiple, never negative
mod(a int, m int) int               remainder with the sign of m: mod(-7, 3) is 2 (-7 % 3 is -1)
ipow(base int, exp int) int         whole power; stops the program on overflow like `*`
isqrt(n int) int                    largest r with r*r <= n; 0 for a negative n
mul_mod(a int, b int, m int) int    (a * b) mod m without overflow, for any ints and m > 0
pow_mod(base int, exp int, m int) int   (base ^ exp) mod m, for exp >= 0 and m > 0
is_prime(n int) bool                exact for every int
choose(n int, k int) int            ways to choose k out of n; stops on overflow
inv_mod(a int, m int) int           the x with a * x mod m == 1; 0 when there is none
clamp(x T, lo T, hi T) T            x limited to lo..hi, ints or floats; clamp_float for floats alone
```

`fma` is one instruction where the processor has it, also four at a time in a loop that `docs/BACKEND.md` calls a loop with vectors, and some thirty times slower where it has not. The compiler never makes one out of `a * b + c`, since the result is another.

**Accuracy.** The float functions follow the methods of FreeBSD's msun (fdlibm). `tests/tools/math_accuracy.py` runs each one on 50,000 random inputs over its whole domain, and on edge inputs, and compares the bits with mpmath:

| Function | Largest error, in units of the last place |
|---|---|
| `sqrt` | 0.50 (correctly rounded) |
| `exp` `expm1` `ln` `log2` `log10` `pow` | 0.82 0.79 0.73 0.62 0.55 0.81 |
| `sin` `cos` `tan` | 0.74 0.75 0.78, including arguments up to 1.8e308 |
| `asin` `acos` `atan` `atan2` | 0.78 0.87 0.74 1.28 |
| `sinh` `cosh` `tanh` | 1.62 1.22 1.95 |
| `hypot` `cbrt` | 0.96 0.66 |

An error of 0.5 is the best possible; below 1.0 the result is one of the two floats around the exact value. Zeros keep their sign (`sin(-0.0)` is `-0.0`), an overflow gives `inf`, a domain error gives `nan`, and `nan` goes through every function except `pow(nan, 0.0)` and `pow(1.0, nan)`, which are 1 as in C and Python.

**Speed.** A call takes about 30 to 60 ns for `exp`, `ln`, `sin`, `cos` and `atan`, and about 150 ns for `pow` (`docs/bench/math_bench.lych`, pinned to one core). That is several times the cost in C: the compiler still moves floats through general registers.

`is_prime` is the Miller-Rabin test with the twelve bases that decide every number below 2^64. For numbers above about 3e9, `mul_mod` works by doubling, 63 steps a product, so one `is_prime` of a large number costs tens of microseconds.
