// Sieve of Eratosthenes with a test block.
fn primes_up_to(n int) []int {
	composite := make([]bool, n + 1)
	out := make([]int, 0)
	for i in 2..n + 1 {
		if composite[i] { continue }
		out = append(out, i)
		j := i * i
		while j <= n {
			composite[j] = true
			j += i
		}
	}
	return out
}

fn main() {
	ps := primes_up_to(100)
	println("${len(ps)} primes below 100, the last one is ${ps[len(ps) - 1]}")
}

test "primes" {
	ps := primes_up_to(30)
	assert len(ps) == 10
	assert ps[0] == 2 && ps[9] == 29
}
