// Behavior behind checker rules: an int widens to float wherever a float is expected, and
// function values compare in assertions. Run with: lychee test tests/checks.ly

struct Point {
	x float
	y float
}

enum Shape {
	Circle(float)
	Square(float, float)
}

fn half(n int) !float {
	if n < 0 { fail "negative" }
	return float(n) / 2.0
}

fn twice(n int) int {
	return n * 2
}

fn area(s Shape) float {
	match s {
		Circle(r) { return r * r * 3.0 }
		Square(a, b) { return a * b }
	}
}

test "an int widens to float in lists and appends" {
	fs := [1.5, 2]
	fs = append(fs, 3)
	append(fs, 4)
	assert fs == [1.5, 2.0, 3.0, 4.0]
	assert contains(fs, 2) && !contains(fs, 5)
	var gs []float = []
	gs = append(gs, 7)
	assert gs[0] == 7.0
}

test "an int widens to float in defaults" {
	assert (half(-1) or 1) == 1.0
	assert (half(4) or 1) == 2.0
	m := make(map[str]float)
	m["a"] = 2
	assert (m["b"] or 1) == 1.0
	assert (m["a"] or 1) == 2.0
	v := half(-3) catch e { 5 }
	assert v == 5.0
}

test "an int widens to float in fields and payloads" {
	p := Point{x: 1, y: 2.5}
	assert p.x + p.y == 3.5
	assert area(Circle(1)) == 3.0
	assert area(Square(2, 3)) == 6.0
}

test "function values compare in assertions" {
	f := twice
	assert f == twice
	assert f(4) == 8
}
