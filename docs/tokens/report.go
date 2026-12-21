package main

import (
	"fmt"
	"slices"
	"strconv"
	"strings"
)

type Order struct {
	Name   string
	City   string
	Amount int
}

func parse(line string) (Order, error) {
	p := strings.Split(line, ",")
	if len(p) != 3 {
		return Order{}, fmt.Errorf("bad line: %s", line)
	}
	amount, err := strconv.Atoi(p[2])
	if err != nil {
		return Order{}, err
	}
	return Order{Name: p[0], City: p[1], Amount: amount}, nil
}

func main() {
	text := "ann,paris,120\nbob,rome,80\ncid,paris,30\ndan,oslo,200\nbad line"
	var orders []Order
	for _, line := range strings.Split(text, "\n") {
		if o, err := parse(line); err == nil {
			orders = append(orders, o)
		}
	}
	byCity := map[string]int{}
	var cities []string
	for _, o := range orders {
		if _, ok := byCity[o.City]; !ok {
			cities = append(cities, o.City)
		}
		byCity[o.City] += o.Amount
	}
	slices.SortStableFunc(cities, func(a, b string) int { return byCity[b] - byCity[a] })
	slices.SortStableFunc(orders, func(a, b Order) int { return b.Amount - a.Amount })
	var top []string
	for _, o := range orders[:3] {
		top = append(top, o.Name)
	}
	big, sum := 0, 0
	for _, o := range orders {
		if o.Amount > 100 {
			big++
		}
		sum += o.Amount
	}
	fmt.Println(cities, top, big, sum/len(orders))
}
