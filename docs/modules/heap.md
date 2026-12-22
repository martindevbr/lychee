# std/heap

A priority queue: items come out smallest key first. Keys are ints, floats or texts, items are anything.

```
h := Heap[int, str]{}               key type, then item type
heap_push(h, key, item)
heap_pop(h) T                       takes out the item with the smallest key and returns it
heap_key(h) K                       the smallest key          heap_peek(h) T   its item, left in place
heap_len(h) int
```

`heap_pop`, `heap_key` and `heap_peek` need a heap that is not empty (an empty one stops the program with `index out of bounds`): test `heap_len(h) > 0` first. Push and pop take a number of steps that grows with the logarithm of the size. Items with equal keys come out in no particular order. For the largest first, push the negated key.

```
import "std/heap"

fn shortest(adj [][]Edge, from int) []int {
	dist := make([]int, len(adj))
	for i in 0..len(adj) { dist[i] = -1 }
	h := Heap[int, int]{}
	heap_push(h, 0, from)
	while heap_len(h) > 0 {
		d := heap_key(h)
		u := heap_pop(h)
		if dist[u] >= 0 { continue }
		dist[u] = d
		for e in adj[u] {
			if dist[e.to] < 0 { heap_push(h, d + e.cost, e.to) }
		}
	}
	return dist
}
```
