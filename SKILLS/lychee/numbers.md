# Numbers: matrices, statistics, equations, exact values

- Names and arguments are those of NumPy and SciPy, but only what `lychee summary std/linalg` lists exists (also `solve`, `stats`, `fourier`, `sparse`, `special`). `lychee doc curve_fit` says what one returns.
- A vector is a `[]float`; a matrix is `mat([[2.0, 1.0], [1.0, 3.0]])`, read with `a.get(i, j)`. They have no operators and no slices: `matmul(a, b)`, `matvec(a, x)`, `map(xs, x => 2 * x)`, or a loop, which costs nothing extra here.
- A `[]int` is no `[]float`: write the first number as `1.0`, or `map(xs, x => float(x))`.
- Money: std/decimal, see [data.md](data.md). Ints over 64 bits and fractions: `lychee spec big`. Print them with `dec_text(x)`, `big_text(x)`; `${x}` shows what is inside.
- `sin`, `exp`, `ln`, `pow(x, y)`, `PI` and, on ints, `gcd`, `is_prime`, `mod(a, m)` are in std/math. `sqrt`, `abs`, `round` need no import.
- `random_seed(n)` makes `random` repeat itself.

```lychee
import "std/linalg"
import "std/solve"
import "std/stats"

test "numbers" {
	a := mat([[2.0, 1.0], [1.0, 3.0]])
	assert norm([1.0, 2.0]) == sqrt(5) && a.get(1, 0) == 1
	x := solve(a, [4.0, 7.0])?
	assert abs(x[0] - 1) < 1e-12 && abs(x[1] - 2) < 1e-12
	xs := [0.0, 1.0, 2.0, 3.0]
	ys := map(xs, x => 1 + 2 * x)
	line := linregress(xs, ys)?
	assert abs(line.slope - 2) < 1e-9 && abs(line.intercept - 1) < 1e-9
	fit := curve_fit((x, p) => p[0] + p[1] * x, xs, ys, [0.0, 0.0])?.popt
	assert abs(fit[1] - 2) < 1e-6
	decay := solve_ivp((t, y) => [-y[0]], [0.0, 1.0], [1.0], 1e-9)?    // y at each time
	assert abs(decay[1][0] - 0.36787944) < 1e-6
	assert abs(brentq(x => x * x - 2, 0, 2)? - sqrt(2)) < 1e-9
	assert mean(xs)? == 1.5 && fmt(percentile(xs, 95)?, 2) == "2.85"
}
```
