enum Tree {
	Leaf
	Node(Tree, Tree)
}

fn make_tree(d int) Tree {
	if d == 0 { return Leaf }
	return Node(make_tree(d - 1), make_tree(d - 1))
}

fn count(t Tree) int {
	match t {
		Leaf { return 1 }
		Node(a, b) { return 1 + count(a) + count(b) }
	}
}

fn main() {
	total := 0
	for i in 0..40 {
		t := make_tree(16)
		total += count(t)
	}
	println(total)
}
