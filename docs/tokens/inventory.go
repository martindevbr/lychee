package main

import (
	"fmt"
	"os"
	"strconv"
	"strings"
	"testing"
)

const Limit = 3

type Item struct {
	Name string
	Qty  int
}

func total(items []Item) int {
	sum := 0
	for _, it := range items {
		sum += it.Qty
	}
	return sum
}

func findItem(items []Item, name string) *Item {
	for i := range items {
		if items[i].Name == name {
			return &items[i]
		}
	}
	return nil
}

func parseItem(line string) (Item, error) {
	parts := strings.Split(line, "=")
	if len(parts) != 2 {
		return Item{}, fmt.Errorf("bad line: %s", line)
	}
	qty, err := strconv.Atoi(strings.TrimSpace(parts[1]))
	if err != nil {
		return Item{}, err
	}
	return Item{Name: strings.TrimSpace(parts[0]), Qty: qty}, nil
}

func main() {
	data := "nuts=4\nbolts=9"
	if raw, err := os.ReadFile("stock.txt"); err == nil {
		data = string(raw)
	}
	var items []Item
	for _, line := range strings.Split(data, "\n") {
		it, err := parseItem(line)
		if err != nil {
			fmt.Printf("skipped: %v\n", err)
			continue
		}
		items = append(items, it)
	}
	if b := findItem(items, "bolts"); b != nil {
		fmt.Printf("bolts: %d\n", b.Qty)
	}
	fmt.Printf("total=%d over_limit=%t\n", total(items), total(items) > Limit)
}

func TestTotal(t *testing.T) {
	if total([]Item{{Name: "a", Qty: 2}, {Name: "b", Qty: 3}}) != 5 {
		t.Fatal("total")
	}
	it, err := parseItem("x = 7")
	if err != nil || it.Qty != 7 {
		t.Fatal("parse")
	}
}
