# std/deque

A queue with two ends. `remove(xs, 0)` on a list moves every element; these take a constant number of steps on average.

```
d := Deque[int]{}
push_back(d, x)    push_front(d, x)
pop_back(d) T      pop_front(d) T      the deque must not be empty
deque_len(d) int   deque_get(d, i) T   the element at position i from the front
```
