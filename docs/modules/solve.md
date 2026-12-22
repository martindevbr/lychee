# std/solve

Equations, integrals, differential equations and minima, with SciPy's names and order of arguments. The names of std/linalg and std/math come with it.

```
brentq(f, a, b) !float                  the x between a and b where f(x) is 0; f(a) and f(b) have different signs
newton(f, x0, df) !float                a root near x0, with the derivative df
fsolve(f, x0 []float) ![]float          f fn([]float) []float: one equation per unknown, all 0 at the result
roots(c []float) ![]Complex             every root of a polynomial, highest power first; struct Complex { re float, im float }
quad(f, a, b) !float                    the integral of f from a to b; a limit may be 1.0 / 0.0 or -1.0 / 0.0
solve_ivp(f, ts []float, y0 []float, tol float) ![][]float      y' = f(t, y) from y0 at ts[0]: y at each time of ts
minimize_scalar(f, a, b) !float         the x between a and b where f is lowest
minimize(f, x0 []float) ![]float        the same for several variables: a low point near x0
```

```
import "std/solve"

fn main() ! {
	println(brentq(x => cos(x) - x, 0, 1)?)
	println(fsolve(v => [v[0] + v[1] - 3, v[0] * v[1] - 2], [0, 1])?)
	// A pendulum: y[0] is the angle and y[1] its speed.
	for y in solve_ivp((t, y) => [y[1], -9.81 * sin(y[0])], [0, 1, 2], [0.5, 0], 1e-8)? { println(y) }
	real := filter(roots([1, -6, 11, -6])?, z => z.im == 0)
	println(map(real, z => z.re))
}
```

- **Every function fails rather than return a number it cannot vouch for**, and the message has the place and the advice: `brentq: f(-1.0) = 2.0 and f(2.0) = 5.0 have the same sign; choose a and b on the two sides of the root`. `brentq` also refuses a pole such as that of 1 / x.
- **There are no options.** Roots are exact to the last digits that f allows. `quad` aims at an error of 1e-10 of the integral; it takes endpoints where f is infinite, such as 1 / sqrt(x) at 0, but not points inside: split the integral there. `minimize` and `minimize_scalar` give about 8 digits of x, half of those of f, as any method that only sees values of f.
- **`solve_ivp`**: `tol` is the error allowed in each step, relative for numbers above 1 and absolute below, so scale variables that are all tiny. An equation with y'' becomes two. The times may go down. The method is explicit (Dormand-Prince 5(4), as SciPy's RK45): equations where one part changes far faster than the rest (chemistry, electronics) take too many steps, and after 500,000 towards one time it stops and says so. There is no method for them yet.
- **`minimize` and `fsolve` take derivatives from f itself**, so f should be smooth, and they find what is near x0: a low point, not always the lowest.
- A root of a polynomial that appears m times has about 16 / m good digits; that is a property of the problem.
