// Tests for enums, match, maps and floats. Run with: lychee test tests/types.ly

enum Color {
	Red
	Green
	Blue
}

enum Shape {
	Circle(float)
	Rect(float, float)
	Label(str)
	Empty
}

enum Json {
	JNull
	JBool(bool)
	JNum(int)
	JText(str)
	JList([]Json)
	JObject(map[str]Json)
}

struct Stock {
	name str
	price float
	color Color
}

fn area(s Shape) float {
	match s {
		Circle(r) { return 3.14159 * r * r }
		Rect(w, h) { return w * h }
		else { return 0.0 }
	}
}

fn describe(s Shape) str {
	match s {
		Circle(r) { return "circle ${r}" }
		Rect(w, _) { return "rect ${w}" }
		Label(t) { return "label ${t}" }
		Empty { return "empty" }
	}
}

fn color_name(c Color) str {
	if c == Red { return "red" }
	if c == Green { return "green" }
	return "blue"
}

fn render(j Json) str {
	match j {
		JNull { return "null" }
		JBool(b) { return str(b) }
		JNum(n) { return str(n) }
		JText(s) { return "\"${s}\"" }
		JList(items) {
			parts := make([]str, 0)
			for it in items { parts = append(parts, render(it)) }
			return "[${join(parts, ",")}]"
		}
		JObject(fields) {
			parts := make([]str, 0)
			for k, v in fields { parts = append(parts, "\"${k}\":${render(v)}") }
			return "{${join(parts, ",")}}"
		}
	}
}

fn word_counts(text str) map[str]int {
	counts := make(map[str]int)
	for w in split(text, " ") {
		if w == "" { continue }
		counts[w] = (counts[w] or 0) + 1
	}
	return counts
}

test "simple enums" {
	c := Green
	assert c == Green
	assert c != Red
	assert color_name(c) == "green"
	assert color_name(Blue) == "blue"
	var d Color = Red
	d = Blue
	assert d == Blue
	names := make([]str, 0)
	for x in [Red, Green, Blue] {
		match x {
			Red { names = append(names, "r") }
			Green { names = append(names, "g") }
			Blue { names = append(names, "b") }
		}
	}
	assert join(names, "") == "rgb"
}

test "enums with values" {
	assert area(Rect(2.0, 3.5)) == 7.0
	assert area(Rect(2, 3)) == 6.0
	assert area(Empty) == 0.0
	assert area(Circle(1.0)) > 3.14 && area(Circle(1.0)) < 3.15
	assert describe(Label("hi")) == "label hi"
	assert describe(Empty) == "empty"
	assert describe(Rect(1.5, 9.0)) == "rect 1.5"
	shapes := [Circle(1.0), Rect(1.0, 1.0), Empty]
	count := 0
	for s in shapes {
		match s {
			Empty { continue }
			else { count += 1 }
		}
	}
	assert count == 2
	var maybe ?Shape = none
	assert maybe == none
	maybe = Label("x")
	if s := maybe { assert describe(s) == "label x" } else { fail "expected a shape" }
}

test "recursive enum" {
	obj := make(map[str]Json)
	obj["name"] = JText("pax")
	obj["tags"] = JList([JNum(1), JBool(true), JNull])
	obj["n"] = JNum(-7)
	assert render(JObject(obj)) == "{\"name\":\"pax\",\"tags\":[1,true,null],\"n\":-7}"
}

test "maps with str keys" {
	m := make(map[str]int)
	assert len(m) == 0
	m["a"] = 1
	m["b"] = 2
	m["a"] = 10
	assert len(m) == 2
	assert m["a"] == 10 && m["b"] == 2
	assert has(m, "a") && !has(m, "zz")
	assert (m["zz"] or -1) == -1
	assert (m["b"] or -1) == 2
	m["b"] += 5
	assert m["b"] == 7
	ks := keys(m)
	assert len(ks) == 2 && ks[0] == "a" && ks[1] == "b"
	delete(m, "a")
	assert len(m) == 1 && !has(m, "a") && m["b"] == 7
	delete(m, "missing")
	assert len(m) == 1
	built := "k" + "ey"
	m[built] = 3
	assert m["key"] == 3
}

test "maps grow and keep order" {
	m := make(map[int]int)
	for i in 0..5000 { m[i * 7] = i }
	assert len(m) == 5000
	assert m[0] == 0 && m[7 * 4999] == 4999 && m[700] == 100
	assert !has(m, 1)
	for i in 0..2500 { delete(m, i * 14) }
	assert len(m) == 2500
	assert !has(m, 14) && m[7] == 1 && m[21] == 3
	total := 0
	for k, v in m { total += v - k / 7 }
	assert total == 0
	first := keys(m)[0]
	assert first == 7
}

test "maps of structs and lists" {
	stocks := make(map[str]Stock)
	stocks["nut"] = Stock{name: "nut", price: 0.25, color: Red}
	stocks["bolt"] = Stock{name: "bolt", price: 1, color: Blue}
	stocks["nut"].price = 0.5
	assert stocks["nut"].price == 0.5
	assert stocks["bolt"].price == 1.0
	groups := make(map[int][]str)
	for w in ["a", "bb", "cc", "d"] {
		groups[len(w)] = append(groups[len(w)] or make([]str, 0), w)
	}
	assert join(groups[1], "") == "ad" && join(groups[2], "") == "bbcc"
	counts := word_counts("to be or not to be")
	assert counts["to"] == 2 && counts["be"] == 2 && counts["not"] == 1
	seen := make([]str, 0)
	for w in counts { seen = append(seen, w) }
	assert join(seen, " ") == "to be or not"
}

test "floats" {
	x := 1.5
	y := x * 2.0 + 0.25
	assert y == 3.25
	assert y > x && x < y && y >= 3.25 && x <= 1.5 && x != y
	assert x * 2 == 3.0
	assert 10.0 / 4.0 == 2.5
	assert -x == 0.0 - 1.5
	assert int(3.99) == 3 && int(-3.99) == -3
	assert float(7) / 2.0 == 3.5
	assert sqrt(81.0) == 9.0 && sqrt(2) > 1.414 && sqrt(2) < 1.415
	assert 1e3 == 1000.0 && 2.5e-1 == 0.25
	total := 0.0
	for v in [0.5, 1.5, 2.0] { total += v }
	assert total == 4.0
	var z float = 3
	assert z == 3.0
	nan := 0.0 / 0.0
	assert nan != nan && !(nan == nan) && !(nan < 1.0)
}

test "float text" {
	assert str(1.5) == "1.5"
	assert str(3.0) == "3.0"
	assert str(-0.25) == "-0.25"
	assert str(0.1 + 0.2) == "0.3"
	assert "${2.75}" == "2.75"
	assert str(1.0 / 3.0) == "0.333333"
	assert str(1234567.0) == "1234567.0"
	assert str(2.5e20) == "2.5e20"
	assert str(0.0000125) == "1.25e-5"
	assert str(1.0 / 0.0) == "inf"
	assert parse_float("3.25")? == 3.25
	assert parse_float("-0.5")? == -0.5
	assert parse_float("42")? == 42.0
	assert parse_float("1.5e3")? == 1500.0
	assert (parse_float("abc") or -1.0) == -1.0
	assert (parse_float("1.2.3") or -1.0) == -1.0
}
