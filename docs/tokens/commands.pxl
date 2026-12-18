import "std/fs"

const LIMIT = 3

struct Item {
	name str
	qty int
}

enum Cmd {
	Add(str, int)
	Drop(str)
	Clear
}

fn parse(line str) !Cmd {
	p := split(trim(line), " ")
	if p[0] == "add" && len(p) == 3 { return Add(p[1], parse_int(p[2])?) }
	if p[0] == "drop" && len(p) == 2 { return Drop(p[1]) }
	if p[0] == "clear" { return Clear }
	fail "bad command: ${line}"
}

fn lookup(items []Item, name str) ?Item {
	for it in items {
		if it.name == name { return it }
	}
	return none
}

fn apply(items []Item, c Cmd) []Item {
	match c {
		Add(name, n) {
			if it := lookup(items, name) { it.qty += n } else { append(items, Item{name: name, qty: n}) }
		}
		Drop(name) {
			for i, it in items {
				if it.name == name { remove(items, i); break }
			}
		}
		Clear { return [] }
	}
	return items
}

fn main() ! {
	items := make([]Item, 0)
	totals := make(map[str]int)
	for line in split(read_file("cmds.txt") or "add nuts 4\nadd bolts 9\noops", "\n") {
		c := parse(line) catch e {
			println("skipped: ${e}")
			continue
		}
		items = apply(items, c)
	}
	for it in items { totals[it.name] = (totals[it.name] or 0) + it.qty }
	println(items, totals, len(items) > LIMIT)
}

test "apply" {
	items := apply([], parse("add nuts 4")?)
	assert items == [Item{name: "nuts", qty: 4}]
	assert (parse("jump") or Clear) == Clear
}
