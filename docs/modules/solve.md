# std/solve

Equations, integrals, differential equations, minima, linear programming, splines and curve fitting, with SciPy's names and order of arguments. The names of std/linalg and std/math come with it.

```
brentq(f, a, b) !float                  the x between a and b where f(x) is 0; f(a) and f(b) have different signs
newton(f, x0, df) !float                a root near x0, with the derivative df
fsolve(f, x0 []float) ![]float          f fn([]float) []float: one equation per unknown, all 0 at the result
roots(c []float) ![]Complex             every root of a polynomial, highest power first; struct Complex { re float, im float }
quad(f, a, b) !float                    the integral of f from a to b; a limit may be 1.0 / 0.0 or -1.0 / 0.0
solve_ivp(f, ts []float, y0 []float, tol float) ![][]float      y' = f(t, y) from y0 at ts[0]: y at each time of ts
solve_ivp_stiff(f, ts, y0, tol) ![][]float      the same for stiff equations
solve_ivp_event(f, t0, t1, y0, tol, event) !Event       until event(t, y) changes its sign: .t .y .found
minimize_scalar(f, a, b) !float         the x between a and b where f is lowest
minimize(f, x0 []float) ![]float        the same for several variables: a low point near x0
minimize_grad(f, x0, df) ![]float       with the derivatives of f, one for each variable
minimize_bounds(f, x0, bounds [][]float) ![]float      with [low, high] for each variable
linprog(c, Limits{a_ub: , b_ub: , a_eq: , b_eq: , bounds: }) !Optimum     the x with the lowest c . x: .x .fun
curve_fit(f, xs []X, ys, p0 []float) !Fit       the p for which f(x, p) is closest to ys: .popt .perr .pcov .rss
curve_fit_sigma(f, xs, ys, p0, sigma) !Fit      where ys[i] is known to about sigma[i]
curve_fit_grad(f, xs, ys, p0, df) !Fit          with the derivatives of f: df(x, p) gives one for each parameter
cubic_spline(xs, ys) !Spline    pchip(xs, ys) !Spline      a smooth curve through points
spline_at(s, x)   spline_slope(s, x)   spline_integral(s, a, b)      its value, slope and area
interp(x, xs, ys) !float                straight lines between points, as numpy.interp
dblquad(f, a, b, low, high) !float      the integral of f(y, x) for x from a to b and y from low(x) to high(x)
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
- **`solve_ivp`**: `tol` is the error allowed in each step, relative for numbers above 1 and absolute below, so scale variables that are all tiny. An equation with y'' becomes two. The times may go down. The method is explicit (Dormand-Prince 5(4), as SciPy's RK45): stiff equations, where one part changes far faster than the rest (chemistry, electronics, heat), take too many steps, and after 500,000 towards one time it stops and names `solve_ivp_stiff`.
- **`solve_ivp_stiff`** is Radau IIA of order 5, as SciPy's `Radau`: it takes the derivatives of f from f and solves a system in each step, so it is the slower one where nothing is stiff, and the time grows with the cube of the number of equations. Robertson's reaction to t = 4e10 with a tolerance of 1e-8 takes 3,600 calls of f and has an error of 1e-8.
- **`solve_ivp_event`** uses the same method, for equations of both kinds. The time of the event is corrected with steps that end there, to about the accuracy of the solution. `event` may be 0 at the start; two changes of sign within an eighth of a step are missed.
- **`linprog`**: what is left out of `Limits` does not limit, but without `bounds` every x is 0 or more, as in SciPy. A bound of `1.0 / 0.0` or `-1.0 / 0.0` is no end. Equal rows and problems that go round in circles by the simple rule are no trouble (Bland's rule takes over); the result is computed again from the equations as given. No solution and no end are errors with different messages. The table is dense: 300 variables with 150 limits take about 10 ms, thousands take long. For the highest value turn the signs of `c` and of `fun`. There are no whole-number variables.
- **`curve_fit`** (Levenberg-Marquardt) needs a first guess of the right size and sign. `perr` are the standard errors, the roots of the diagonal of `pcov`, scaled by how well the curve fits (SciPy's default; `sigma` counts only relative to each other). An x may be a list, so it also does regression on several variables: `curve_fit((x, p) => p[0] + p[1] * x[0] + p[2] * x[1], rows, ys, [1, 1, 1])?`.
- **Splines**: `cubic_spline` has a slope and a bend that never jump and ends as SciPy's (not-a-knot), but may swing beyond the points; `pchip` stays between them. Outside the points the last piece goes on. `xs` must go up.
- **`minimize_grad` and `curve_fit_grad`** take the derivatives from the program, as `newton` does. It is worth it: `minimize_grad` finds 10 to 16 digits of x instead of 8, 2 to 4 times faster. The derivatives are compared with the values of f at the start, so a slip in a formula is an error that names the derivative.
- **`dblquad`**: the inner variable y is the first argument of f, as in SciPy.
- **`minimize_bounds`** never calls f outside the bounds, so f need not have a value there.
- **`minimize` and `fsolve` take derivatives from f itself**, so f should be smooth, and they find what is near x0: a low point, not always the lowest.
- A root of a polynomial that appears m times has about 16 / m good digits; that is a property of the problem.

## Checked against

`tests/tools/diff_linalg.py` and `diff_solve.py` compare the module with SciPy. Of 10,000 random linear programs, many of them degenerate, all agree with HiGHS, except a few that HiGHS calls impossible and that have points but no end. `curve_fit` gives the 9 to 11 digits that NIST certifies for Misra1a, MGH09 and BoxBOD, from the first or second of its guesses. The stiff solver is tested with the published values of Robertson's reaction and van der Pol's oscillator. Times are in [measurements](../measurements/linalg.md).
