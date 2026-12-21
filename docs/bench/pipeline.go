// The same work as pipeline.lych, with closures, a generic function and a stable sort by key.
// go build -o pipeline pipeline.go
package main

import (
	"cmp"
	"fmt"
	"slices"
)

type Order struct {
	id, price, qty int
}

type Pair[A, B any] struct {
	a A
	b B
}

func best[T any](xs []T, better func(T, T) bool) T {
	b := xs[0]
	for _, x := range xs {
		if better(x, b) {
			b = x
		}
	}
	return b
}

func main() {
	n := 2000000
	orders := []Order{}
	seed := 7
	for i := 0; i < n; i++ {
		seed = (seed*1103515245 + 12345) % 2147483648
		orders = append(orders, Order{id: i, price: seed % 1000, qty: seed / 1000 % 10})
	}
	limit := 500
	big := []Order{}
	for _, o := range orders {
		if o.price > limit {
			big = append(big, o)
		}
	}
	totals := make([]int, 0, len(big))
	for _, o := range big {
		totals = append(totals, o.price*o.qty)
	}
	total := 0
	for _, t := range totals {
		total += t
	}
	slices.SortStableFunc(big, func(x, y Order) int { return cmp.Compare(x.price, y.price) })
	top := best(big, func(x, y Order) bool { return x.qty*x.price > y.qty*y.price })
	p := Pair[int, int]{a: len(big), b: total}
	fmt.Println(p.a, p.b, big[0].price, big[len(big)-1].price, top.id)
}
