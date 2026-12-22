# 5. Concurrency

## 5.2 Non-blocking handlers (P2, L)

**In short:** on Linux, a slow request handler delays the other connections served by the same worker. This will be felt as soon as handlers ask another database or a model over the network, which `std/net` makes possible.

**Underneath:** each worker runs an epoll loop, and a handler that blocks stops the whole loop. There are two options:
- **(a)** Move slow handlers to a pool of threads. The first to try: the runtime has threads and a queue already.
- **(b)** Green threads: many lightweight threads with their own small stacks, switched by the runtime when they would block. The cleaner model, but a large change to the runtime.

## 5.4 Waiting for the stop without polling (P3, S)

**In short:** `stopping()` says that the program was asked to stop, and `http_serve` ends its requests by itself. A program that waits for something else has to ask again and again. A channel fed by a watcher thread would let `select` wait for the stop.

## 5.5 Sharing large read-only data between threads (P3, M)

**In short:** values cross threads only as copies, which is safe but costs time for big data. A frozen value could be shared, with an atomic count used only for frozen values. Large matrix work on many cores (item 18.2) would need it.
