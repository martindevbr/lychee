fn fib(n: i64) -> i64 { if n < 2 { return n } fib(n - 1) + fib(n - 2) }
fn main() {
    println!("{}", fib(std::hint::black_box(38)));
    let mut xs = vec![0i64; 5000000];
    for i in 0..5000000 { xs[i] = (i as i64) * 7 % 1000; }
    let mut total = 0i64;
    for _ in 0..20 { for x in &xs { total += *x; } }
    println!("{}", total);
}
