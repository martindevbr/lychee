def main():
    words = ["alpha", "beta", "gamma", "delta", "epsilon", "zeta", "eta", "theta"]
    counts = {}
    total = 0
    for i in range(300000):
        line = f"{words[i % 8]} {words[(i * 7) % 8]} {i % 100} {words[(i // 3) % 8]}"
        for w in line.split(" "):
            counts[w] = counts.get(w, 0) + 1
            total += len(w.upper())
    print(total, len(counts), counts["alpha"])
main()
