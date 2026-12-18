fn main() {
	words := ["alpha", "beta", "gamma", "delta", "epsilon", "zeta", "eta", "theta"]
	counts := make(map[str]int)
	total := 0
	for i in 0..300000 {
		line := "${words[i % 8]} ${words[(i * 7) % 8]} ${i % 100} ${words[(i / 3) % 8]}"
		for w in split(line, " ") {
			counts[w] = (counts[w] or 0) + 1
			total += len(upper(w))
		}
	}
	println(total, len(counts), counts["alpha"])
}
