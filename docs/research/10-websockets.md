# 10. WebSockets

Three shapes were weighed for std/ws:

- **Callbacks** (`on_message`, `on_close`, as in the browser and Node). Every connection's data must live somewhere between calls, which in Lychee means a map in the one thread that runs them, and there is no place to write a conversation in order.
- **A channel per connection.** It fits the language, but channels have no capacity, so a fast client could fill memory, and a chat needs one thread that owns the list of members, with messages to join, leave and speak: about 30 lines that every program would repeat.
- **A function per connection that reads in a loop**, as in Python's `websockets`, FastAPI and Go. Chosen: it is the shape models write, `?` ends it when the client leaves, and the variables of the function are the state of the connection.

The function needs a thread, because Lychee has no green threads (TODO 5.2). With 64 KB heap blocks for these threads, 1,000 idle connections take 17 to 28 MB.

Since threads share nothing, a chat needs help to reach the other connections. Rooms by name (Socket.IO's idea) take no setup and no state passed around, and any thread can broadcast. A `Ws` is also a value that can be sent through a channel, for programs that want their own list.

The chat of docs/MODULES.md with its page in a file is 113 tokens. The same written for FastAPI is 158 and for the `websockets` library 208 (o200k_base; the Python versions were counted, not run).
