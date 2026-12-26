# std/big

Whole numbers of any size, and exact fractions. Operators work on int and float only, so these are functions.

```
struct Big { neg bool, limbs []int }    30 bits in each limb, the lowest first
big(x) Big                              from an int or the text of a whole number; anything else stops the program
big_parse(s str) !Big                   the same for text from outside: digits, perhaps after a -
big_text(x) str    big_int(x) !int      big_int fails when the number needs more than 64 bits
big_float(x) float                      the nearest float, infinity above the largest

big_add(a, b)  big_sub(a, b)  big_mul(a, b)  big_neg(x)  big_abs(x)
big_div(a, b)  big_rem(a, b)            rounded toward zero and what is left, as / and % on ints
big_divmod(a, b) BigDivmod              both at once: .quo .rem
big_mod(a, m)                           from 0 to m - 1 for m > 0, as mod() of std/math
big_pow(x, n int)  big_isqrt(x)         n >= 0; the largest whole number whose square is not above x
big_pow_mod(b, e, m)  big_inv_mod(a, m) e >= 0, m > 0; big_inv_mod is 0 when there is no inverse
big_gcd(a, b)                           never below 0
big_cmp(a, b) int  big_less(a, b) bool  big_sign(x) int      -1, 0 or 1; big_less is for sort
big_bits(x) int  big_shl(x, n)  big_shr(x, n)                size in bits; times 2^n, and divided by it, rounded down

struct Frac { num Big, den Big }        in lowest terms, den above 0
frac(num int, den int) Frac             frac_of(num Big, den Big) from two Bigs
frac_parse(s str) !Frac                 "3/4", "3" or "0.75"
frac_text(x) str  frac_float(x) float   "3/4", or "3" for a whole number
frac_add(a, b)  frac_sub(a, b)  frac_mul(a, b)  frac_div(a, b)  frac_neg(x)  frac_pow(x, n int)      n may be below 0
frac_cmp(a, b) int  frac_less(a, b) bool  frac_floor(x) Big
```

```
import "std/big"

fn main() {
	a := big(0)
	b := big(1)
	for i in 0..1000 {
		t := big_add(a, b)
		a = b
		b = t
	}
	println(big_text(a))
	xs := [frac(1, 2), frac(1, 3), frac(1, 6)]
	println(frac_text(fold(xs, frac(0, 1), frac_add)))
}
```

- **`==` and `!=` compare Bigs and Fracs**, since equal numbers have equal fields. `println(x)` and `"${x}"` give the number, as `big_text(x)` and `frac_text(x)` do.
- No function changes the numbers it is given. Division by zero, a denominator of 0 and a power below 0 (of a Big) stop the program.
- As a map key use `big_text(x)`.
- **Not for secret keys:** the time depends on the numbers. std/crypto is made for that.
- Methods: products by rows up to 48 limbs, by Karatsuba up to a few thousand, and by number-theoretic transforms modulo three primes from there on, which are exact. Division from 80 limbs on by Burnikel and Ziegler, text in halves, gcd by Lehmer, `big_pow_mod` of an odd modulus in Montgomery's form with windows. No raw memory anywhere.
- Speed against Python's int is in [the measurements](../measurements/exact-numbers.md).

`tests/tools/diff_big.py` compares everything with Python's int and `fractions`, at the sizes where the methods change.
