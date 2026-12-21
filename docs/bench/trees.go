// The same work as trees.lych. A leaf is nil. go build -o trees trees.go
package main

import "fmt"

type Tree struct {
	left, right *Tree
}

func makeTree(d int) *Tree {
	if d == 0 {
		return nil
	}
	return &Tree{makeTree(d - 1), makeTree(d - 1)}
}

func count(t *Tree) int {
	if t == nil {
		return 1
	}
	return 1 + count(t.left) + count(t.right)
}

func main() {
	total := 0
	for i := 0; i < 40; i++ {
		t := makeTree(16)
		total += count(t)
	}
	fmt.Println(total)
}
