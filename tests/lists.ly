// A list is one object for all its holders: appending, removing and sorting act on the
// list itself, wherever the list was received from or stored.
// Run with: lychee test tests/lists.ly

struct Bag {
	name str
	items []int
}

struct Node {
	label str
	kids []Node
}

fn add(xs []int, v int) {
	append(xs, v)
}

fn add_many(xs []int, n int) {
	for i in 0..n { append(xs, i) }
}

fn add_names(xs []str, n int) {
	for i in 0..n { append(xs, "name ${i}") }
}

fn drop_first(xs []int) {
	remove(xs, 0)
}

fn write_row(buf []byte, cells []str) {
	for i, c in cells {
		if i > 0 { push(buf, ",") }
		push(buf, c)
	}
	append(buf, '\n')
}

fn fill_bag(b Bag, n int) {
	for i in 0..n { append(b.items, i * i) }
}

fn grow_tree(n Node, depth int) {
	if depth == 0 { return }
	for i in 0..3 {
		kid := Node{label: "${n.label}.${i}", kids: []}
		append(n.kids, kid)
		grow_tree(kid, depth - 1)
	}
}

fn count_nodes(n Node) int {
	total := 1
	for k in n.kids { total += count_nodes(k) }
	return total
}

fn sum(xs []int) int {
	total := 0
	for x in xs { total += x }
	return total
}

fn longer(a str, b str) bool {
	return len(a) > len(b)
}

test "a function appends to the list of its caller" {
	xs := make([]int, 0)
	add(xs, 7)
	assert xs == [7]
	add_many(xs, 5000)
	assert len(xs) == 5001
	assert xs[0] == 7 && xs[1] == 0 && xs[5000] == 4999
	assert sum(xs) == 7 + 4999 * 5000 / 2
	drop_first(xs)
	assert len(xs) == 5000 && xs[0] == 0
	// A literal has no spare room at all: the first append already moves its elements.
	ys := [1, 2, 3]
	add_many(ys, 100)
	assert len(ys) == 103 && ys[2] == 3 && ys[102] == 99
	names := ["first"]
	add_names(names, 300)
	assert len(names) == 301 && names[0] == "first" && names[300] == "name 299"
}

test "every holder sees appends and removes" {
	xs := [1, 2, 3]
	ys := xs
	bag := Bag{name: "b", items: xs}
	for i in 0..100 { append(xs, i) }
	assert len(ys) == 103 && len(bag.items) == 103
	for i in 0..100 { append(ys, i) }
	assert len(xs) == 203 && len(bag.items) == 203
	for i in 0..100 { append(bag.items, i) }
	assert len(xs) == 303 && len(ys) == 303
	assert xs[302] == 99 && ys[302] == 99 && bag.items[302] == 99
	remove(bag.items, 0)
	assert xs[0] == 2 && ys[0] == 2 && len(xs) == 302
	remove(ys, 0)
	assert xs[0] == 3 && bag.items[0] == 3 && len(bag.items) == 301
	xs[0] = 42
	assert ys[0] == 42 && bag.items[0] == 42
	fill_bag(bag, 10)
	assert len(xs) == 311 && xs[310] == 81
	// The assignment form still works and names the same list.
	zs := append(xs, -1)
	xs = append(xs, -2)
	assert len(zs) == 313 && len(ys) == 313 && zs[311] == -1 && ys[312] == -2
	sort_ints(ys)
	assert xs[0] == -2 && zs[1] == -1
}

test "a list inside a map or another list grows in place" {
	groups := make(map[str][]int)
	groups["even"] = []
	groups["odd"] = []
	for i in 0..1000 {
		if i % 2 == 0 { append(groups["even"], i) } else { append(groups["odd"], i) }
	}
	assert len(groups["even"]) == 500 && len(groups["odd"]) == 500
	assert groups["odd"][499] == 999
	held := groups["even"]
	append(held, -1)
	assert len(groups["even"]) == 501
	remove(groups["even"], 500)
	assert len(held) == 500

	rows := make([][]str, 0)
	for r in 0..3 { append(rows, make([]str, 0)) }
	for i in 0..300 { append(rows[i % 3], "cell ${i}") }
	assert len(rows[0]) == 100 && len(rows[1]) == 100 && len(rows[2]) == 100
	assert rows[2][99] == "cell 299"
	first := rows[0]
	for row in rows { append(row, "end") }
	assert len(first) == 101 && rows[1][100] == "end"

	root := Node{label: "r", kids: []}
	grow_tree(root, 4)
	assert count_nodes(root) == 1 + 3 + 9 + 27 + 81
	assert root.kids[2].kids[1].label == "r.2.1"
}

test "a byte buffer grows inside the function that receives it" {
	buf := make([]byte, 0)
	for r in 0..200 { write_row(buf, ["row", "${r}", "some longer text to make the buffer grow"]) }
	text := str(buf)
	lines := split(text, "\n")
	assert len(lines) == 201
	assert lines[0] == "row,0,some longer text to make the buffer grow"
	assert lines[199] == "row,199,some longer text to make the buffer grow"
	assert lines[200] == ""
	// The value form returns the same buffer.
	other := push(buf, "tail")
	assert len(other) == len(buf) && ends_with(str(buf), "tail")
	// A buffer may be pushed onto itself.
	small := bytes("ab")
	for i in 0..6 { push(small, str(small)) }
	assert len(small) == 128 && str(small)[126..] == "ab"
	remove(small, 0)
	assert len(small) == 127 && small[0] == 'b'
}

test "a for loop walks the elements the list had when it began" {
	xs := [1, 2, 3]
	seen := 0
	for x in xs {
		append(xs, x * 10)
		seen += 1
	}
	assert seen == 3
	assert xs == [1, 2, 3, 10, 20, 30]
	// With many appends the elements move while the loop runs.
	total := 0
	for x in xs {
		for k in 0..100 { append(xs, k) }
		total += x
	}
	assert total == 66 && len(xs) == 606
	// Through another holder of the same list.
	ys := [1, 2, 3]
	bag := Bag{name: "b", items: ys}
	seen = 0
	for y in bag.items {
		add_many(ys, 50)
		seen += y
	}
	assert seen == 6 && len(bag.items) == 153
	// A loop stops when the list has become shorter than the position it reached.
	zs := [1, 2, 3, 4, 5, 6]
	seen = 0
	for i, z in zs {
		seen += z
		remove(zs, len(zs) - 1)
	}
	assert seen == 6 && zs == [1, 2, 3]
	// Removing the current element moves the next one into its place, and it is skipped.
	ws := [1, 2, 3, 4, 5, 6]
	kept := make([]int, 0)
	for i, w in ws {
		append(kept, w)
		remove(ws, i)
	}
	assert kept == [1, 3, 5] && ws == [2, 4, 6]
	// Elements changed in place are seen.
	vs := [1, 2, 3]
	total = 0
	for i, v in vs {
		if i + 1 < len(vs) { vs[i + 1] = v * 2 }
		total += v
	}
	assert total == 1 + 2 + 4
}

test "sort acts on the list of every holder" {
	words := ["pear", "fig", "banana", "kiwi"]
	same := words
	sort(words, longer)
	assert same == ["banana", "pear", "kiwi", "fig"]
	sort_strs(same)
	assert words == ["banana", "fig", "kiwi", "pear"]
}

test "strings keep their content" {
	s := "abc"
	buf := bytes(s)
	push(buf, "def")
	buf[0] = 'x'
	assert s == "abc" && str(buf) == "xbcdef"
	t := str(buf)
	append(buf, '!')
	assert t == "xbcdef" && len(buf) == 7
	parts := split("a,b,c", ",")
	append(parts, "d")
	assert join(parts, "") == "abcd"
	assert s[1..] == "bc" && upper(s) == "ABC" && s + s == "abcabc"
}

test "memory: lists that grow in functions are freed" {
	before := live_objects()
	for round in 0..200 {
		xs := make([]int, 0)
		add_many(xs, 300)
		drop_first(xs)
		ys := [round]
		add_many(ys, 40)
		names := make([]str, 0)
		add_names(names, 60)
		remove(names, 10)
		lit := ["a${round}", "b"]
		add_names(lit, 20)
		assert len(xs) + len(ys) + len(names) + len(lit) == 299 + 41 + 59 + 22
	}
	assert live_objects() == before
}

test "memory: shared lists are freed" {
	before := live_objects()
	for round in 0..200 {
		xs := ["x${round}"]
		ys := xs
		keep := make(map[str][]str)
		keep["k"] = xs
		rows := [xs, ["other ${round}"]]
		for i in 0..40 { append(ys, "y${i}") }
		for i in 0..40 { append(keep["k"], "k${i}") }
		for i in 0..40 { append(rows[0], "r${i}") }
		for i in 0..40 { append(rows[1], "s${i}") }
		remove(rows[0], 3)
		remove(xs, 0)
		assert len(xs) == 119 && len(rows[1]) == 41
		root := Node{label: "r${round}", kids: []}
		grow_tree(root, 3)
		assert count_nodes(root) == 40
	}
	assert live_objects() == before
}

test "memory: buffers and loops that grow their list are freed" {
	before := live_objects()
	for round in 0..200 {
		buf := make([]byte, 0)
		for r in 0..20 { write_row(buf, ["a${r}", "bb", "ccc"]) }
		text := str(buf)
		assert len(text) == len(buf)
		words := split(text, "\n")
		for w in words {
			append(words, upper(w))
		}
		assert len(words) == 42
		groups := make(map[int][]str)
		for i, w in words {
			if !has(groups, i % 5) { groups[i % 5] = [] }
			append(groups[i % 5], w)
		}
		assert len(groups[0]) == 9
		sort(words, longer)
		slice := words[2..10]
		append(slice, "more")
		assert len(slice) == 9 && len(words) == 42
	}
	assert live_objects() == before
}
