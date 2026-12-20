// Forms carried over from other languages that the compiler accepts, plus equality by content.
// Run with: lychee test tests/habits.ly

enum Shape {
	Circle(float)
	Square(float)
	Dot
}

struct Point {
	x int
	y int
}

struct Bag {
	items: []str
	owner: ?Point
}

fn add(a: int, b: int) -> int {
	return a + b
}

fn half(n: int) -> !int {
	if n % 2 != 0 { fail "odd" }
	return n / 2
}

fn label(n i64, name string, ok boolean) string {
	return name + " " + n + " " + ok
}

test "declarations from other languages" {
	let a = 1
	let mut b: int = 2
	var c = 3
	const d = 4
	b++
	c--
	b += a
	assert a + b + c + d == 11
	assert add(2, 3) == 5
	assert half(8)? == 4
	assert label(7, "n", true) == "n 7 true"
}

test "loops written as for" {
	n := 0
	for n < 5 {
		n += 1
	}
	assert n == 5
	k := 0
	for {
		k += 1
		if k == 3 { break }
	}
	assert k == 3
}

test "method call syntax" {
	xs := [3, 1, 2]
	assert xs.len() == 3
	xs.push(9)
	xs.append(4)
	assert xs.len() == 5 && xs[3] == 9 && xs[4] == 4
	xs.remove(0)
	assert xs == [1, 2, 9, 4]
	s := "  Hello World  "
	assert s.trim().lower() == "hello world"
	assert s.trim().split(" ").len() == 2
	assert "a,b".split(",").join("-") == "a-b"
	assert s.contains("World") && !s.contains("xyz")
	assert xs.contains(9) && !xs.contains(100)
	assert 42.to_string() == "42"
	names := ["b", "a"]
	names.sort_strs()
	assert names == ["a", "b"]
}

test "append as a statement modifies the list" {
	xs := make([]int, 0)
	append(xs, 1)
	append(xs, 2)
	for i in 0..100 { append(xs, i) }
	assert len(xs) == 102 && xs[101] == 99
	remove(xs, 0)
	assert xs[0] == 2
	bag := Bag{items: [], owner: none}
	append(bag.items, "x")
	bag.items.push("y")
	assert bag.items == ["x", "y"]
	groups := make(map[str][]int)
	groups["a"] = []
	append(groups["a"], 5)
	assert groups["a"] == [5]
	buf := make([]byte, 0)
	push(buf, "ab")
	buf.push("cd")
	assert str(buf) == "abcd"
}

test "words for logic and empty values" {
	t := true
	f := false
	assert t and not f
	assert f or t
	assert not (t and f)
	var p ?Point = nil
	assert p == none
	p = null
	assert p == nil
}

test "enum written with its type name" {
	s := Shape.Circle(2.0)
	d := Shape.Dot
	assert s == Circle(2.0)
	assert d == Dot
	assert s != Shape.Square(2.0)
}

test "equality by content" {
	assert [1, 2, 3] == [1, 2, 3]
	assert [1, 2, 3] != [1, 2, 4]
	assert [1, 2] != [1, 2, 3]
	assert ["a", "b"] == ["a", "b"]
	assert [[1], [2, 3]] == [[1], [2, 3]]
	assert Point{x: 1, y: 2} == Point{x: 1, y: 2}
	assert Point{x: 1, y: 2} != Point{x: 1, y: 3}
	assert Circle(1.5) == Circle(1.5)
	assert Circle(1.5) != Square(1.5)
	assert [Dot, Circle(1.0)] == [Dot, Circle(1.0)]
	a := make(map[str]int)
	b := make(map[str]int)
	a["x"] = 1
	a["y"] = 2
	b["y"] = 2
	b["x"] = 1
	assert a == b
	b["y"] = 3
	assert a != b
	var p ?Point = Point{x: 1, y: 2}
	assert p == Point{x: 1, y: 2}
	bag1 := Bag{items: ["a"], owner: p}
	bag2 := Bag{items: ["a"], owner: Point{x: 1, y: 2}}
	assert bag1 == bag2
	empty := make([]int, 0)
	assert empty == []
	assert [1] != []
}

test "printing several values and joining text" {
	n := 3
	assert "n=" + n == "n=3"
	assert 1.5 + "x" == "1.5x"
	assert "p=" + Point{x: 1, y: 2} == "p=Point{x: 1, y: 2}"
	println("values:", n, true, [1, 2])
	println()
}

struct Node {
	kind str
	value int
	ratio float
	done bool
	name str
	items []int
	tags map[str]int
	next ?Node
}

test "struct fields left out take zero or empty values" {
	n := Node{kind: "num", value: 7}
	assert n.kind == "num" && n.value == 7
	assert n.ratio == 0.0 && !n.done && n.name == "" && len(n.items) == 0 && len(n.tags) == 0 && n.next == none
	append(n.items, 3)
	n.tags["a"] = 1
	m := Node{kind: "wrap", next: n}
	assert m.value == 0
	if inner := m.next { assert inner.items == [3] && inner.tags["a"] == 1 } else { fail "missing" }
	assert Node{kind: "x"} == Node{kind: "x", value: 0}
}
