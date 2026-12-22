# std/ws

WebSockets (RFC 6455) on the port of `http_serve` or `web_serve`. It imports std/http. A chat with its page is [examples/chat.lych](../../examples/chat.lych).

```
import "std/ws"

fn chat(ws Ws, name str) ! {
	ws_join(ws, "chat")
	while true { ws_broadcast("chat", "${name}: ${ws_read(ws)?}") }
}

fn handle(req Request) !Response {
	if req.path == "/ws" { return ws_accept(req, chat, query_get(req.query, "name") or "guest") }
	return Response{status: 200, type: "text/html", body: PAGE}
}

fn main() ! {
	http_serve(8080, handle)?
}
```

```
ws_accept(req Request, handler fn(Ws, T) !, state T) Response    return it from the request handler
ws_read(ws Ws) !str                  the next message; fails when the connection is over
ws_send(ws Ws, text str) !           fails when the connection is over
ws_send_binary(ws Ws, data str) !    the bytes of data, as read_file returns them
ws_close(ws Ws, code int, reason str)
ws_join(ws Ws, room str)             a room is a name; it exists while a connection is in it
ws_leave(ws Ws, room str)            a connection that ends leaves its rooms
ws_broadcast(room str, text str)     to every connection in the room, from any thread
ws_broadcast_binary(room str, data str)
ws_count(room str) int               connections in the room
ws_messages(ws Ws) chan str          the messages as a channel, to wait for other channels too
ws_connect(url str) !Ws              a client for ws:// and wss:// addresses

struct Ws {
	req Request      the request that opened it: ws.req.query, ws.req.headers
	binary bool      whether the last message read was binary
	max int          largest message in bytes; 0 is 1 MB
	timeout int      ms that ws_read waits for a message; 0 waits for ever
	...              link: internal
}
```

## The life of a connection

`ws_accept` checks the handshake and returns the answer: 101; 426 when the request is not a WebSocket handshake of version 13; 400 for a bad key; 403 for another site (below). Once the 101 is sent the connection leaves the workers of `http_serve`, and `handler(ws, state)` runs on a new thread with a copy of `state`, like `spawn`. `state` can be a name, a struct, a channel to the thread that owns the database; pass `0` when there is nothing to pass.

The connection closes when the handler returns (code 1000) or fails. `ws_read` and `ws_send` fail once the connection is over, so `?` on them ends the handler, and that error is not printed. To do something at the end, catch it: `text := ws_read(ws) catch e { break }`. The error text has the close code and reason, `websocket closed (1001 going away)`; 1006 means the connection was lost, 1005 a close without a code. Any other error, and a runtime error, is printed to stderr with the path and closes with 1011; the server goes on.

`ws_read` and `ws_send` do the rest by themselves: fragments are joined, pings answered, a close frame answered with its code. A client silent for 30 seconds gets a ping, and after 60 seconds of silence it is dropped. A handler that only sends sees pings and the close when it sends. With `ws.timeout` set, `ws_read` fails with exactly `websocket: no message` when none comes in time and the connection stays open, for a handler that has something to do in between.

When the program is asked to stop, every connection gets a close frame with code 1001, and `http_serve` waits for the handlers as it does for requests, 10 seconds at most.

## Other threads

A `Ws` can be passed to `spawn` or sent on a channel. Any thread may use `ws_send` and `ws_close` on it; only the thread of the connection reads. `ws_broadcast` needs no `Ws` at all, so a thread that watches something can tell every visitor: `ws_broadcast("prices", json_encode(p))`. All members of a room get its messages in the same order.

A handler that answers its client and also passes on what another thread sends waits for both with `select`:

```
fn board(ws Ws, news chan str) ! {
	msgs := ws_messages(ws)
	while true {
		i := select(msgs, news, 30000)
		if i == 0 { answer(ws, recv(msgs)?)? }
		if i == 1 { ws_send(ws, recv(news)?)? }
	}
}
```

`ws_messages` starts a second thread that reads; `ws_read` may not be used after it. The channel holds 16 messages, then the client waits, and it closes when the connection is over, which ends the handler through `recv(msgs)?`. When a room is enough, `ws_broadcast` is simpler and needs no channel and no second thread.

A slow client holds up only itself. From its own thread `ws_send` waits for it when more than 1 MB is waiting, up to 30 seconds without progress. From other threads, and in a broadcast, nothing ever waits: a client that has more than 4 MB waiting is dropped. A broadcast message is stored once for the whole room.

## The client

`ws_connect("wss://example.com/feed")?` gives a `Ws` like that of a server, with `ws_read`, `ws_send`, `ws_messages` and, at the end, `ws_close`. The certificate is checked as for `https://`; `net_trust` of [std/net](net.md) names an authority of your own for a host. Other threads may send on it while this one reads. `http_timeout` limits the time for connecting and for the handshake. Redirects are not followed, and headers of your own cannot be sent yet.

## Safety

- **Other sites.** Browsers let any page open a WebSocket to any server, with the visitor's cookies, and CSRF tokens do not cover it. `ws_accept` answers 403 when `Origin` is not the `Host` (or the `X-Forwarded-Host` of a proxy). Programs that are not browsers send no `Origin` and pass. To allow another site, check `req.headers["origin"]` yourself and `delete(req.headers, "origin")` before `ws_accept`.
- **Who it is.** With std/web, call `web(req, w)` first and pass `c.session["user"]` as the state; refuse before `ws_accept` when nobody is logged in.
- **Broken input** closes the connection: 1002 for frames without a mask, reserved bits, unknown opcodes, control frames over 125 bytes or in fragments, a continuation of nothing, a message inside a message, lengths not in the shortest form, bad close codes; 1007 for text that is not UTF-8; 1009 for a message over `ws.max`, refused from its length before the data is read. Memory grows with the bytes that arrive, not with the length announced.
- **Text.** Messages come from strangers: show them with `textContent`, not `innerHTML`. `ws_send` refuses text that is not UTF-8, because the browser would close the connection.

## Limits

One thread per connection. 1,000 open connections took 28 MB of memory on Windows (208 MB reserved) and 17 MB on Linux, and 3 to 6% of one core while idle; they count among the open connections of the server, which `http_max_conns` limits. No compression (`permessage-deflate`) and no HTTP/2. A connection that `ws_connect` opened stays open until `ws_close`. Servers speak `wss://` after `http_tls`, or get it from a proxy that passes `ws://` on. For a subprotocol, set it on the answer: `r := ws_accept(...)`, `r.headers["Sec-WebSocket-Protocol"] = "x"`.

## Tests

[tests/ws.lych](../../tests/ws.lych) runs a server on a thread and talks to it with `ws_connect`, which is also the way to test your own handlers. [tests/tools/net_check.py](../../tests/tools/net_check.py) puts the client in front of a server in Python, over TLS too, that sends the first message with the answer, 20 MB, session tickets in pieces, new keys, records that are not allowed and damaged ones. [tests/tools/ws_frames.py](../../tests/tools/ws_frames.py) sends raw bytes with Python's `socket`: 13 handshakes, every illegal frame above, ill-formed UTF-8, a character cut across fragments, 60 random splits of a message, bytes one by one, 200 connections of random bytes, a chat of 20 clients checked for order, a member that does not read, 200 MB to one client, the stop with a connection open, and Range requests with pipelining and stuck downloads.
