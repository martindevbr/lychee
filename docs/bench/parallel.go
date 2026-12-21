// The same as parallel.lych: primes below 10 million by trial division, split over goroutines.
// go build -o parallel parallel.go; parallel [threads]
package main

import (
	"fmt"
	"os"
	"runtime"
	"strconv"
)

const limit = 10000000
const slices = 64

func isPrime(n int) bool {
	if n < 2 {
		return false
	}
	if n%2 == 0 {
		return n == 2
	}
	for d := 3; d*d <= n; d += 2 {
		if n%d == 0 {
			return false
		}
	}
	return true
}

func work(first, step int, out chan<- int) {
	count := 0
	for s := first; s < slices; s += step {
		for n := s * limit / slices; n < (s+1)*limit/slices; n++ {
			if isPrime(n) {
				count++
			}
		}
	}
	out <- count
}

func main() {
	threads := runtime.NumCPU()
	if len(os.Args) > 1 {
		threads, _ = strconv.Atoi(os.Args[1])
	}
	out := make(chan int)
	for t := 0; t < threads; t++ {
		go work(t, threads, out)
	}
	total := 0
	for t := 0; t < threads; t++ {
		total += <-out
	}
	fmt.Println(total)
}
