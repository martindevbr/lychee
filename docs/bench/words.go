// The same work as words.lych. go build -o words words.go
package main

import (
	"fmt"
	"strings"
)

func main() {
	words := []string{"alpha", "beta", "gamma", "delta", "epsilon", "zeta", "eta", "theta"}
	counts := map[string]int{}
	total := 0
	for i := 0; i < 300000; i++ {
		line := fmt.Sprintf("%s %s %d %s", words[i%8], words[(i*7)%8], i%100, words[(i/3)%8])
		for _, w := range strings.Split(line, " ") {
			counts[w]++
			total += len(strings.ToUpper(w))
		}
	}
	fmt.Println(total, len(counts), counts["alpha"])
}
