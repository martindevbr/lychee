fn fib(n int) int {
	if n < 2 { return n }
	return fib(n - 1) + fib(n - 2)
}
fn main() {
	println(fib(38))
	xs := make([]int, 5000000)
	for i in 0..5000000 { xs[i] = i * 7 % 1000 }
	total := 0
	for r in 0..20 {
		for x in xs { total += x }
	}
	println(total)
}
