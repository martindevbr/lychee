// The same work as numbers.lych. go build -o numbers numbers.go
package main

import "fmt"

func fib(n int) int {
	if n < 2 {
		return n
	}
	return fib(n-1) + fib(n-2)
}

func main() {
	fmt.Println(fib(38))
	xs := make([]int, 5000000)
	for i := range xs {
		xs[i] = i * 7 % 1000
	}
	total := 0
	for r := 0; r < 20; r++ {
		for _, x := range xs {
			total += x
		}
	}
	fmt.Println(total)
}
