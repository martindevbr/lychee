enum Tree { Leaf, Node(Box<Tree>, Box<Tree>) }
fn make_tree(d: i64) -> Tree { if d == 0 { return Tree::Leaf } Tree::Node(Box::new(make_tree(d - 1)), Box::new(make_tree(d - 1))) }
fn count(t: &Tree) -> i64 { match t { Tree::Leaf => 1, Tree::Node(a, b) => 1 + count(a) + count(b) } }
fn main() {
    let mut total = 0;
    for _ in 0..40 { let t = make_tree(std::hint::black_box(16)); total += count(&t); }
    println!("{}", total);
}
