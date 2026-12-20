// Tests for the text form of every type and for empty list literals.
// Run with: lychee test tests/text.ly

enum Light {
	Off
	On
}

enum Tree {
	Leaf(int)
	Node(Tree, Tree)
	Tagged(str, []float)
}

struct Point {
	x int
	y int
}

struct Team {
	name str
	members []str
	home ?Point
	scores map[str]int
	light Light
}

fn total(xs []int) int {
	sum := 0
	for x in xs { sum += x }
	return sum
}

fn evens(limit int) []int {
	if limit <= 0 { return [] }
	out := make([]int, 0)
	for i in 0..limit {
		if i % 2 == 0 { out = append(out, i) }
	}
	return out
}

test "lists and maps as text" {
	assert str([1, 2, 3]) == "[1, 2, 3]"
	assert str(["a", "b"]) == "[\"a\", \"b\"]"
	assert str([1.5, 2.0]) == "[1.5, 2.0]"
	assert str([true, false]) == "[true, false]"
	assert str([[1], [2, 3]]) == "[[1], [2, 3]]"
	m := make(map[str]int)
	m["a"] = 1
	m["b"] = 22
	assert "${m}" == "{\"a\": 1, \"b\": 22}"
	byid := make(map[int][]str)
	byid[7] = ["x"]
	assert str(byid) == "{7: [\"x\"]}"
	assert str(make([]int, 0)) == "[]"
}

test "structs and optionals as text" {
	p := Point{x: 1, y: -2}
	assert str(p) == "Point{x: 1, y: -2}"
	assert "at ${p}" == "at Point{x: 1, y: -2}"
	var maybe ?Point = none
	assert str(maybe) == "none"
	maybe = p
	assert str(maybe) == "Point{x: 1, y: -2}"
	scores := make(map[str]int)
	scores["ana"] = 3
	t := Team{name: "red", members: ["ana", "bia"], home: none, scores: scores, light: On}
	assert str(t) == "Team{name: \"red\", members: [\"ana\", \"bia\"], home: none, scores: {\"ana\": 3}, light: On}"
	assert str([p, p]) == "[Point{x: 1, y: -2}, Point{x: 1, y: -2}]"
}

test "enums as text" {
	assert str(Off) == "Off"
	assert str(Leaf(4)) == "Leaf(4)"
	assert str(Node(Leaf(1), Node(Leaf(2), Leaf(3)))) == "Node(Leaf(1), Node(Leaf(2), Leaf(3)))"
	assert str(Tagged("t", [0.5])) == "Tagged(\"t\", [0.5])"
	assert str([On, Off]) == "[On, Off]"
}

test "empty list literal" {
	assert total([]) == 0
	assert len(evens(0)) == 0
	assert str(evens(5)) == "[0, 2, 4]"
	var names []str = []
	names = append(names, "a")
	assert len(names) == 1
	p := Team{name: "x", members: [], home: none, scores: make(map[str]int), light: Off}
	assert len(p.members) == 0
	xs := [1]
	xs = []
	assert len(xs) == 0
	t := Tagged("none", [])
	assert str(t) == "Tagged(\"none\", [])"
}

fn positive(n int) !int {
	if n <= 0 { fail "not positive" }
	return n
}

fn twice_positive(n int) !int {
	if n > 100 { return positive(100) }
	return positive(n * 2)
}

test "returning a fallible call passes the error up" {
	assert twice_positive(4)? == 8
	assert twice_positive(500)? == 100
	assert (twice_positive(-1) or 0) == 0
}

test "hex byte escapes" {
	s := "A\x42\x00\xff"
	assert len(s) == 4 && s[1] == 66 && s[2] == 0 && s[3] == 255
}
