# 5. Concurrency

## 5.4 Waiting for the stop without polling (P3, S)

**In short:** `stopping()` says that the program was asked to stop, and `http_serve` ends its requests by itself. A program that waits for something else has to ask again and again. A channel fed by a watcher thread would let `select` wait for the stop.

## 5.5 Sharing large read-only data between threads (P3, M)

**In short:** values cross threads only as copies, which is safe but costs time for big data. A frozen value could be shared, with an atomic count used only for frozen values. Large matrix work on many cores (item 18.2) would need it.

## 5.7 Memory of parallel loops (P2, S)

**In short:** a turn that sets its own element many times keeps every value until the loop ends: 2,000 turns that each set `xs[i]` 500 times to a text of 4 KB took 7,240 MB, a plain `for` 11. Only the value from before the loop has to wait. And one `xs[i] = ...` per turn takes more than old and new together: 646 MB against 199 for 100,000 texts of 2 KB.

## 5.8 Threads of others that have ended, on a chip (P3, S)

**In short:** when memory runs short on an ESP32-S3, a thread gives back those of its own threads that have ended. Those that another thread started, which still runs, keep their 16 KB until that one asks.

## 5.9 A slice kept in a `parallel for` is taken for the value itself (P3, S)

**In short:** `ms[k] = accs[k].xs[..]` in an inner loop and then `ms[0][0] = 4` is refused as if `ms[0]` were part of `accs`, but a slice is a copy; `append(ms, accs[k].xs[..])` is refused in the same way.

## 5.10 A question to a thread that owns state (P3, S)

**In short:** `ask(inbox, reply => List(reply))` makes the channel for the answer, sends and receives, and says so when the thread fails instead of answering. One program of 355,000 tokens does that by hand at 19 places (581 tokens, and 342 more for the functions that answer after an error) and would lose about 650.
