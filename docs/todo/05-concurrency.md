# 5. Concurrency

## 5.1 `select` and timeouts on channels (P2, M)

**Done** (0.14): `select(a, b, ms)`, `recv(c, ms)`, limits with `make(chan T, n)`, and `ws_messages`. The cost of these to plain `send` and `recv` is not measured yet.

**In short:** a thread can wait on one channel only, and forever.

**Underneath:**
- `select` waits on several channels and takes the first one ready.
- `recv` gets a time limit.
- Channels get a capacity, so a fast sender cannot fill memory.

Under the hood this is a wait list per channel and a condition variable per waiting thread.

## 5.2 Non-blocking handlers (P2, L)

**In short:** on Linux, a slow request handler delays the other connections served by the same worker.

**Underneath:** each worker runs an epoll loop, and a handler that blocks stops the whole loop. There are two options:
- **(a)** Move slow handlers to a pool of threads.
- **(b)** Green threads: many lightweight threads with their own small stacks, switched by the runtime when they would block. Go does this. It is the cleaner model for a programmer and for a model, but it is a large change to the runtime.

## 5.3 A crash in one request must not stop the server (P1, M)

**In short:** if a request handler divides by zero or reads past the end of a list, the whole program stops, and every other user of the site loses the connection.

**Underneath:** a runtime error ends the process today. A server needs that error to end only the request:
- answer 500;
- log the message and the line;
- free or abandon that request's memory;
- keep serving.

Because threads share nothing, a worker thread can be restarted safely. The open question is how to recover the memory the handler held.

**Done** (after 0.10). Each request runs under a recover point: a runtime error answers 500, goes to stderr with the request, the place and the trace, and the worker goes on. The objects the failed handler held are abandoned; a worker whose failures have left more than 100,000 objects behind hands its socket to a new worker and ends, which returns its heap. 100,000 failing requests leave the server at 21 MB instead of 212 MB. Still open: the blocking API (`http_accept`, `http_read`) has no recover point. See [docs/RESEARCH.md](../research/08-a-runtime-error-inside-a-server.md).

## 5.4 Graceful shutdown and signals (P2, S)

**In short:** Ctrl+C or a stop from the system kills the program at once. A server should finish the requests in progress, close the database and then exit.

**Underneath:**
- Catch SIGINT and SIGTERM on Linux and the console control event on Windows.
- Expose them as a channel the program can `recv` from.
- Make `http_serve` stop accepting and drain its connections.

**Done** (after 0.10), as `stopping() bool` rather than a channel: a signal handler cannot allocate or take a lock, and the Windows handler runs on a thread without globals, so both only set a word that `stopping()` reads. The first call takes over Ctrl+C, SIGTERM, SIGHUP and closing the console. `http_serve` stops accepting, answers the requests under way, closes idle connections and returns within 10 seconds; a program closes its database after it. Still open: a way to wait for the stop without polling (a channel fed by a watcher thread would do).

## 5.5 Sharing large read-only data between threads (P3, M)

**In short:** values cross threads only as copies, which is safe but costs time for big data.

**Underneath:** a frozen value could be shared without copying, because nobody can change it. It would need an atomic count, used only for frozen values, so normal code stays fast.

---
