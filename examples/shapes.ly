// Enums, match, maps and floats in one small program.
// Run: lychee run examples/shapes.ly

enum Shape {
	Circle(float)
	Rect(float, float)
	Triangle(float, float, float)
}

fn area(s Shape) float {
	match s {
		Circle(r) { return 3.141592653589793 * r * r }
		Rect(w, h) { return w * h }
		Triangle(a, b, c) {
			p := (a + b + c) / 2
			return sqrt(p * (p - a) * (p - b) * (p - c))
		}
	}
}

fn kind(s Shape) str {
	match s {
		Circle(_) { return "circle" }
		Rect(_, _) { return "rect" }
		Triangle(_, _, _) { return "triangle" }
	}
}

fn main() {
	shapes := [Circle(1.0), Rect(2, 3.5), Triangle(3, 4, 5), Circle(0.5), Rect(1, 1)]
	total := make(map[str]float)
	count := make(map[str]int)
	for s in shapes {
		k := kind(s)
		total[k] = (total[k] or 0.0) + area(s)
		count[k] = (count[k] or 0) + 1
	}
	for k, n in count {
		println("${k}: ${n} shapes, total area ${total[k]}")
	}
}

test "areas" {
	assert area(Rect(2, 3.5)) == 7.0
	assert area(Triangle(3, 4, 5)) == 6.0
	assert kind(Circle(2.0)) == "circle"
}
