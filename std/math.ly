// Floating point math in pure Lychee. import "std/math"
// Range reduction plus series. Absolute error is below 1e-12 on ordinary inputs.
// Domain errors give nan, overflow gives inf, like the hardware does.


// The ratio of a circle's circumference to its diameter.
const PI = 3.141592653589793

// Euler's number, the base of the natural logarithm.
const E = 2.718281828459045

fn __m_ln2_hi() float { return 0.6931471803691238 }
fn __m_ln2_lo() float { return 1.9082149292705877e-10 }
fn __m_ln2() float { return 0.6931471805599453 }
fn __m_ln10() float { return 2.302585092994046 }
fn __m_pio2_1() float { return 1.5707963267341256 }
fn __m_pio2_2() float { return 6.077100506303966e-11 }
fn __m_pio2_3() float { return 2.0222662487959506e-21 }
fn __m_two_over_pi() float { return 0.6366197723675814 }

fn __m_nan() float {
	z := 0.0
	return z / z
}

fn __m_inf() float {
	z := 0.0
	return 1.0 / z
}

fn __m_abs(x float) float {
	if x < 0.0 { return -x }
	return x
}

fn __m_is_nan(x float) bool {
	return x != x
}

// x * 2^k without overflowing in the middle.
fn __m_scale2(x float, k int) float {
	h := k / 2
	return x * __m_ipow(2.0, h) * __m_ipow(2.0, k - h)
}

// x to a whole power by repeated squaring.
fn __m_ipow(x float, n int) float {
	if n < 0 { return 1.0 / __m_ipow(x, -n) }
	result := 1.0
	base := x
	e := n
	while e > 0 {
		if e & 1 == 1 { result = result * base }
		base = base * base
		e = e >> 1
	}
	return result
}

// e raised to x.
fn exp(x float) float {
	if __m_is_nan(x) { return x }
	if x > 709.782712893384 { return __m_inf() }
	if x < -745.2 { return 0.0 }
	k := round(x / __m_ln2())
	fk := float(k)
	r := (x - fk * __m_ln2_hi()) - fk * __m_ln2_lo()
	term := 1.0
	sum := 1.0
	for n in 1..18 {
		term = term * r / float(n)
		sum = sum + term
	}
	return __m_scale2(sum, k)
}

// Natural logarithm. 0 gives -inf, negative numbers give nan.
fn ln(x float) float {
	if __m_is_nan(x) { return x }
	if x < 0.0 { return __m_nan() }
	if x == 0.0 { return -__m_inf() }
	if x > 1.7e308 { return __m_inf() }
	m := x
	k := 0
	while m >= 4294967296.0 {
		m = m / 4294967296.0
		k += 32
	}
	while m < 2.3283064365386963e-10 {
		m = m * 4294967296.0
		k -= 32
	}
	while m >= 1.4142135623730951 {
		m = m * 0.5
		k += 1
	}
	while m < 0.7071067811865476 {
		m = m * 2.0
		k -= 1
	}
	s := (m - 1.0) / (m + 1.0)
	s2 := s * s
	term := s
	sum := 0.0
	for n in 0..16 {
		sum = sum + term / float(2 * n + 1)
		term = term * s2
	}
	fk := float(k)
	return (fk * __m_ln2_hi() + 2.0 * sum) + fk * __m_ln2_lo()
}

// Base 10 logarithm. Exact powers of ten give whole numbers.
fn log10(x float) float {
	r := ln(x) / __m_ln10()
	if __m_is_nan(r) || r > 400.0 || r < -400.0 { return r }
	n := round(r)
	if n >= -22 && n <= 22 && __m_ipow(10.0, n) == x { return float(n) }
	return r
}

// x to the power y. A negative x needs a whole y, otherwise the result is nan.
fn pow(x float, y float) float {
	if y == 0.0 { return 1.0 }
	if __m_is_nan(x) || __m_is_nan(y) { return __m_nan() }
	whole := y > -1000000000.0 && y < 1000000000.0 && y == float(int(y))
	if x == 0.0 {
		if y > 0.0 { return 0.0 }
		return __m_inf()
	}
	if whole && y >= -1024.0 && y <= 1024.0 { return __m_ipow(x, int(y)) }
	if x < 0.0 {
		if !whole { return __m_nan() }
		r := exp(y * ln(-x))
		if int(y) % 2 != 0 { return -r }
		return r
	}
	return exp(y * ln(x))
}

// The remainder of x after removing whole quarter turns, in [-pi/4, pi/4].
fn __m_reduce(x float, k int) float {
	fk := float(k)
	t := x - fk * __m_pio2_1()
	t = t - fk * __m_pio2_2()
	return t - fk * __m_pio2_3()
}

fn __m_sin_poly(r float) float {
	r2 := r * r
	term := r
	sum := r
	for n in 1..11 {
		term = -term * r2 / float((2 * n) * (2 * n + 1))
		sum = sum + term
	}
	return sum
}

fn __m_cos_poly(r float) float {
	r2 := r * r
	term := 1.0
	sum := 1.0
	for n in 1..11 {
		term = -term * r2 / float((2 * n - 1) * (2 * n))
		sum = sum + term
	}
	return sum
}

fn __m_quadrant(k int) int {
	return ((k % 4) + 4) % 4
}

// Sine of x in radians. Accurate for |x| up to about a million; infinities give nan.
fn sin(x float) float {
	if __m_is_nan(x) || x > 1e15 || x < -1e15 { return __m_nan() }
	k := round(x * __m_two_over_pi())
	r := __m_reduce(x, k)
	q := __m_quadrant(k)
	if q == 0 { return __m_sin_poly(r) }
	if q == 1 { return __m_cos_poly(r) }
	if q == 2 { return -__m_sin_poly(r) }
	return -__m_cos_poly(r)
}

// Cosine of x in radians.
fn cos(x float) float {
	if __m_is_nan(x) || x > 1e15 || x < -1e15 { return __m_nan() }
	k := round(x * __m_two_over_pi())
	r := __m_reduce(x, k)
	q := __m_quadrant(k)
	if q == 0 { return __m_cos_poly(r) }
	if q == 1 { return -__m_sin_poly(r) }
	if q == 2 { return -__m_cos_poly(r) }
	return __m_sin_poly(r)
}

// Tangent of x in radians.
fn tan(x float) float {
	if __m_is_nan(x) || x > 1e15 || x < -1e15 { return __m_nan() }
	k := round(x * __m_two_over_pi())
	r := __m_reduce(x, k)
	s := __m_sin_poly(r)
	c := __m_cos_poly(r)
	if __m_quadrant(k) % 2 == 0 { return s / c }
	return -c / s
}

// Arc tangent, in (-pi/2, pi/2).
fn atan(x float) float {
	if __m_is_nan(x) { return x }
	a := __m_abs(x)
	inverted := a > 1.0
	if inverted { a = 1.0 / a }
	a = a / (1.0 + sqrt(1.0 + a * a))
	a = a / (1.0 + sqrt(1.0 + a * a))
	a2 := a * a
	term := a
	sum := 0.0
	sign := 1.0
	for n in 0..16 {
		sum = sum + sign * term / float(2 * n + 1)
		term = term * a2
		sign = -sign
	}
	r := 4.0 * sum
	if inverted { r = PI / 2.0 - r }
	if x < 0.0 { return -r }
	return r
}

// The angle of the point (x, y) in (-pi, pi]. Note the order: y first.
fn atan2(y float, x float) float {
	if __m_is_nan(x) || __m_is_nan(y) { return __m_nan() }
	if x == 0.0 {
		if y > 0.0 { return PI / 2.0 }
		if y < 0.0 { return -PI / 2.0 }
		return 0.0
	}
	if y == 0.0 {
		if x > 0.0 { return 0.0 }
		return PI
	}
	a := atan(y / x)
	if x > 0.0 { return a }
	if y > 0.0 { return a + PI }
	return a - PI
}

// Greatest common divisor of two ints. The result is never negative; gcd(0, 0) is 0.
fn gcd(a int, b int) int {
	x := abs(a)
	y := abs(b)
	while y != 0 {
		t := x % y
		x = y
		y = t
	}
	return x
}

// x limited to the range lo..hi. Expects lo <= hi.
fn clamp(x int, lo int, hi int) int {
	if x < lo { return lo }
	if x > hi { return hi }
	return x
}

// Same as clamp for floats.
fn clamp_float(x float, lo float, hi float) float {
	if x < lo { return lo }
	if x > hi { return hi }
	return x
}
