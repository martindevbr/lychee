// std/math. Run with: lychee test tests/math.ly
import "std/math"

// True when a and b agree to 1e-9, relative for values above 1.
fn near(a float, b float) bool {
	d := a - b
	if d < 0.0 { d = -d }
	scale := b
	if scale < 0.0 { scale = -scale }
	if scale < 1.0 { scale = 1.0 }
	return d <= 1e-9 * scale
}

fn is_nan(x float) bool {
	return x != x
}

test "constants" {
	assert near(PI, 3.141592653589793)
	assert near(E, 2.718281828459045)
	assert near(exp(1.0), E)
	assert near(atan(1.0) * 4.0, PI)
}

test "exp" {
	assert exp(0.0) == 1.0
	assert near(exp(0.5), 1.6487212707001282)
	assert near(exp(2.0), 7.38905609893065)
	assert near(exp(10.0), 22026.465794806718)
	assert near(exp(-1.0), 0.36787944117144233)
	assert near(exp(20.0), 485165195.4097903)
	assert near(exp(1e-5), 1.00001000005)
	assert exp(-800.0) == 0.0
	assert exp(710.0) > 1e308
	assert exp(1000.0) > 1e308
	assert near(exp(709.0) / 8.218407461554972e307, 1.0)
	assert is_nan(exp(0.0 / 0.0))
}

test "ln and log10" {
	assert ln(1.0) == 0.0
	assert near(ln(2.0), 0.6931471805599453)
	assert near(ln(0.5), -0.6931471805599453)
	assert near(ln(10.0), 2.302585092994046)
	assert near(ln(12345.678), 9.421061321291832)
	assert near(ln(1e-10), -23.025850929940457)
	assert near(ln(1e100), 230.25850929940458)
	assert near(ln(1e300), 690.7755278982137)
	assert near(ln(5e-324), -744.4400719213812)
	assert ln(0.0) < -1e308
	assert is_nan(ln(-1.0))
	assert near(log10(1000.0), 3.0)
	assert log10(1000.0) == 3.0
	assert log10(0.001) == -3.0
	assert log10(1.0) == 0.0
	assert near(log10(12345.678), 4.091514945509202)
	assert near(log10(2.0), 0.3010299956639812)
	assert near(log10(1e100), 100.0)
	assert is_nan(log10(-5.0))
	assert near(ln(exp(3.3)), 3.3)
	assert near(exp(ln(77.0)), 77.0)
}

test "pow" {
	assert pow(2.0, 10.0) == 1024.0
	assert pow(2.0, 0.0) == 1.0
	assert pow(0.0, 0.0) == 1.0
	assert near(pow(2.0, 0.5), 1.4142135623730951)
	assert near(pow(9.0, 0.5), 3.0)
	assert near(pow(2.0, -3.0), 0.125)
	assert near(pow(-2.0, 3.0), -8.0)
	assert near(pow(-8.0, 3.0), -512.0)
	assert near(pow(-2.0, 2.0), 4.0)
	assert near(pow(10.0, -2.0), 0.01)
	assert near(pow(1.5, 2.5), 2.7556759606310752)
	assert near(pow(7.0, 1.0 / 3.0), 1.912931182772389)
	assert near(pow(0.5, 100.0), 7.888609052210118e-31)
	assert pow(0.0, 3.0) == 0.0
	assert pow(0.0, -1.0) > 1e308
	assert is_nan(pow(-2.0, 0.5))
	assert pow(2.0, 1100.0) > 1e308
	assert near(pow(2.0, 1000.0) / pow(2.0, 999.0), 2.0)
	assert near(pow(1.0001, 2000.0), 1.2213905450078306)
}

test "sin cos tan" {
	assert sin(0.0) == 0.0
	assert cos(0.0) == 1.0
	assert near(sin(1.0), 0.8414709848078965)
	assert near(cos(1.0), 0.5403023058681398)
	assert near(sin(2.0), 0.9092974268256817)
	assert near(cos(2.0), -0.4161468365471424)
	assert near(sin(10.0), -0.5440211108893698)
	assert near(cos(10.0), -0.8390715290764524)
	assert near(sin(-1.0), -0.8414709848078965)
	assert near(cos(-2.2), -0.5885011172553458)
	assert near(sin(100.0), -0.5063656411097588)
	assert near(cos(100.0), 0.8623188722876839)
	assert near(sin(1e-5), 9.999999999833334e-06)
	assert near(sin(1000.0), 0.8268795405320025)
	assert near(sin(100000.0), 0.03574879797201651)
	assert near(cos(123456.789), 0.05167253271870138)
	assert near(sin(-98765.4), -0.010156269463366752)
	assert near(sin(PI), 0.0)
	assert near(cos(PI), -1.0)
	assert near(sin(PI / 2.0), 1.0)
	assert near(cos(PI / 2.0), 0.0)
	assert near(tan(0.5), 0.5463024898437905)
	assert near(tan(1.0), 1.5574077246549023)
	assert near(tan(2.0), -2.185039863261519)
	assert near(tan(-2.2), 1.3738230567687948)
	assert near(tan(PI / 4.0), 1.0)
	assert near(tan(100.0), -0.5872139151569291)
	assert is_nan(sin(0.0 / 0.0))
	assert is_nan(cos(1.0 / 0.0))
	for i in 0..200 {
		x := float(i) * 0.37 - 30.0
		s := sin(x)
		c := cos(x)
		assert near(s * s + c * c, 1.0)
	}
}

test "atan and atan2" {
	assert atan(0.0) == 0.0
	assert near(atan(1.0), 0.7853981633974483)
	assert near(atan(-1.0), -0.7853981633974483)
	assert near(atan(0.5), 0.4636476090008061)
	assert near(atan(2.0), 1.1071487177940904)
	assert near(atan(10.0), 1.4711276743037347)
	assert near(atan(100.0), 1.5607966601082315)
	assert near(atan(1e-5), 9.999999999666668e-06)
	assert near(atan(1e20), 1.5707963267948966)
	assert near(atan(-1e20), -1.5707963267948966)
	assert near(atan(1.0 / 0.0), 1.5707963267948966)
	assert near(atan2(1.0, 1.0), 0.7853981633974483)
	assert near(atan2(1.0, -1.0), 2.356194490192345)
	assert near(atan2(-1.0, -1.0), -2.356194490192345)
	assert near(atan2(-1.0, 1.0), -0.7853981633974483)
	assert near(atan2(3.0, 4.0), 0.6435011087932844)
	assert near(atan2(0.5, -2.0), 2.896613990462929)
	assert near(atan2(1.0, 0.0), PI / 2.0)
	assert near(atan2(-1.0, 0.0), -PI / 2.0)
	assert atan2(0.0, 1.0) == 0.0
	assert near(atan2(0.0, -1.0), PI)
	assert atan2(0.0, 0.0) == 0.0
	assert is_nan(atan2(0.0 / 0.0, 1.0))
}

test "gcd" {
	assert gcd(12, 18) == 6
	assert gcd(18, 12) == 6
	assert gcd(-12, 18) == 6
	assert gcd(12, -18) == 6
	assert gcd(-12, -18) == 6
	assert gcd(0, 5) == 5
	assert gcd(5, 0) == 5
	assert gcd(0, 0) == 0
	assert gcd(17, 13) == 1
	assert gcd(7, 7) == 7
	assert gcd(1071, 462) == 21
	assert gcd(1000000007 * 6, 1000000007 * 4) == 2000000014
}

test "clamp" {
	assert clamp(5, 0, 10) == 5
	assert clamp(-5, 0, 10) == 0
	assert clamp(15, 0, 10) == 10
	assert clamp(0, 0, 10) == 0
	assert clamp(10, 0, 10) == 10
	assert clamp(3, 3, 3) == 3
	assert clamp(-7, -10, -5) == -7
	assert clamp_float(0.5, 0.0, 1.0) == 0.5
	assert clamp_float(-0.5, 0.0, 1.0) == 0.0
	assert clamp_float(1.5, 0.0, 1.0) == 1.0
	assert clamp_float(2.5, 2.5, 2.5) == 2.5
}

test "math frees its memory" {
	before := live_objects()
	total := 0.0
	for i in 1..300 {
		x := float(i) * 0.1
		total = total + exp(ln(x)) - x + sin(x) * sin(x) + cos(x) * cos(x) - 1.0 + pow(x, 2.0) - x * x
		total = total + atan2(x, 1.0) - atan(x) + float(gcd(i, 12) - clamp(gcd(i, 12), 1, 12))
	}
	assert near(total, 0.0)
	assert live_objects() == before
}
