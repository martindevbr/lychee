// The same work as pipeline.lych, in the usual Rust style: iterators, closures, a stable
// sort by key and a generic function. Build: rustc -C opt-level=3 pipeline.rs

#[derive(Clone)]
struct Order {
    id: i64,
    price: i64,
    qty: i64,
}

struct Pair<A, B> {
    a: A,
    b: B,
}

fn best<T: Clone>(xs: &[T], better: impl Fn(&T, &T) -> bool) -> T {
    let mut b = &xs[0];
    for x in xs {
        if better(x, b) {
            b = x;
        }
    }
    b.clone()
}

fn main() {
    let n = 2_000_000;
    let mut orders = Vec::new();
    let mut seed: i64 = 7;
    for i in 0..n {
        seed = (seed * 1103515245 + 12345) % 2147483648;
        orders.push(Order { id: i, price: seed % 1000, qty: seed / 1000 % 10 });
    }
    let limit = 500;
    let mut big: Vec<Order> = orders.iter().filter(|o| o.price > limit).cloned().collect();
    let totals: Vec<i64> = big.iter().map(|o| o.price * o.qty).collect();
    let total: i64 = totals.iter().fold(0, |acc, t| acc + t);
    big.sort_by_key(|o| o.price);
    let top = best(&big, |x, y| x.qty * x.price > y.qty * y.price);
    let p = Pair { a: big.len(), b: total };
    println!("{} {} {} {} {}", p.a, p.b, big[0].price, big[big.len() - 1].price, top.id);
}
