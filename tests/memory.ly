// Memory is freed when the last reference to a value goes away.
// Run with: lychee test tests/memory.ly

struct Item {
	name str
	tags []str
	next ?Item
}

enum Tree {
	Leaf(str)
	Node(Tree, Tree)
}

fn build(n int) []Item {
	out := make([]Item, 0)
	for i in 0..n { append(out, Item{name: "item ${i}", tags: ["a${i}", "b"]}) }
	return out
}

fn depth(t Tree) int {
	match t {
		Leaf(_) { return 1 }
		Node(a, b) { return 1 + max(depth(a), depth(b)) }
	}
}

fn grow(n int) Tree {
	if n == 0 { return Leaf("x${n}") }
	return Node(grow(n - 1), grow(n - 1))
}

fn risky(n int) !str {
	parts := ["a${n}", "b${n}"]
	if n % 2 == 1 { fail "odd ${n}" }
	return join(parts, "-")
}

test "temporaries are freed" {
	before := live_objects()
	total := 0
	for i in 0..20000 {
		s := "value ${i} of ${i * 2}"
		total += len(s) + len(upper(s)) + len(split(s, " "))
	}
	assert total > 0
	assert live_objects() == before
}

test "lists, structs and maps are freed" {
	before := live_objects()
	for round in 0..50 {
		items := build(100)
		index := make(map[str]Item)
		for it in items { index[it.name] = it }
		assert len(index) == 100
		delete(index, "item 3")
		index["item 4"] = items[5]
		copy := items[10..20]
		remove(items, 0)
		assert len(copy) == 10 && len(items) == 99
	}
	assert live_objects() == before
}

test "enums are freed" {
	before := live_objects()
	for round in 0..20 {
		t := grow(8)
		assert depth(t) == 9
	}
	assert live_objects() == before
}

test "error paths release what they held" {
	before := live_objects()
	ok := 0
	for i in 0..1000 {
		v := risky(i) catch e { continue }
		ok += len(v)
		w := risky(i + 1) or "none"
		ok += len(w)
	}
	assert ok > 0
	assert live_objects() == before
}

fn churn(holder Item, m map[str]str, xs []str, n int) {
	for i in 0..n {
		holder.name = "name ${i}"
		holder.tags = ["t${i}"]
		holder.next = Item{name: "n${i}"}
		m["k"] = "v${i}"
		xs[0] = "x${i}"
	}
}

test "overwriting releases the old value" {
	holder := Item{name: "first"}
	m := make(map[str]str)
	xs := ["a"]
	churn(holder, m, xs, 1)
	steady := live_objects()
	churn(holder, m, xs, 1000)
	assert holder.name == "name 999" && m["k"] == "v999" && xs[0] == "x999"
	assert live_objects() == steady
}

test "shared values stay alive" {
	a := Item{name: "shared", tags: ["t"]}
	holders := make([]Item, 0)
	for i in 0..10 { append(holders, Item{name: "h${i}", next: a}) }
	a = Item{name: "other"}
	first := holders[0].next or Item{name: "none"}
	assert first.name == "shared" && first.tags[0] == "t"
	holders = []
	assert first.name == "shared"
}
