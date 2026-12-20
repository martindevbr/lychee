import "std/fs"

const LIMIT = 3

struct Item {
	name str
	qty int
}

fn total(items []Item) int {
	sum := 0
	for it in items { sum += it.qty }
	return sum
}

fn find_item(items []Item, name str) ?Item {
	for it in items {
		if it.name == name { return it }
	}
	return none
}

fn parse_item(line str) !Item {
	parts := split(line, "=")
	if len(parts) != 2 { fail "bad line: ${line}" }
	return Item{name: trim(parts[0]), qty: parse_int(trim(parts[1]))?}
}

fn main() ! {
	items := make([]Item, 0)
	for line in split(read_file("stock.txt") or "nuts=4\nbolts=9", "\n") {
		it := parse_item(line) catch e {
			println("skipped: ${e}")
			continue
		}
		items = append(items, it)
	}
	if b := find_item(items, "bolts") { println("bolts: ${b.qty}") }
	println("total=${total(items)} over_limit=${total(items) > LIMIT}")
}

test "total" {
	assert total([Item{name: "a", qty: 2}, Item{name: "b", qty: 3}]) == 5
	assert parse_item("x = 7")?.qty == 7
}
