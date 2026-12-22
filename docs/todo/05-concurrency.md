# 5. Concurrency

## 5.2 Non-blocking handlers (P2, L)

**In short:** on Linux, a slow request handler delays the other connections served by the same worker.

**Underneath:** each worker runs an epoll loop, and a handler that blocks stops the whole loop. There are two options:
- **(a)** Move slow handlers to a pool of threads.
- **(b)** Green threads: many lightweight threads with their own small stacks, switched by the runtime when they would block. Go does this. It is the cleaner model for a programmer and for a model, but it is a large change to the runtime.

## 5.3 A recover point for the blocking server (P3, S)

**In short:** a runtime error in a handler of `http_serve` answers 500 and the server goes on. A program that answers with `http_accept` and `http_read` still stops.

How `http_serve` does it: [research notes](../research/08-a-runtime-error-inside-a-server.md).

## 5.4 Waiting for the stop without polling (P3, S)

**In short:** `stopping()` says that the program was asked to stop, and `http_serve` ends its requests by itself. A program that waits for something else has to ask again and again.

**Underneath:** a signal handler cannot allocate or take a lock, so it only sets a word. A channel fed by a watcher thread would let `select` wait for the stop.

## 5.5 Sharing large read-only data between threads (P3, M)

**In short:** values cross threads only as copies, which is safe but costs time for big data.

**Underneath:** a frozen value could be shared without copying, because nobody can change it. It would need an atomic count, used only for frozen values, so normal code stays fast.
