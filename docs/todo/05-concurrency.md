# 5. Concurrency

## 5.4 Waiting for the stop without polling (P3, S)

**In short:** `stopping()` says that the program was asked to stop, and `http_serve` ends its requests by itself. A program that waits for something else has to ask again and again. A channel fed by a watcher thread would let `select` wait for the stop.

## 5.5 Sharing large read-only data between threads (P3, M)

**In short:** values cross threads only as copies, which is safe but costs time for big data. A frozen value could be shared, with an atomic count used only for frozen values. Large matrix work on many cores (item 18.2) would need it.
