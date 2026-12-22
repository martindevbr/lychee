# Servers: JSON services, shared state, WebSockets

Which one:

| Need | Use |
|---|---|
| State in memory or a database, moderate traffic | `web_serve(port, handle, state)` of std/web: one thread runs the handler, so `state` is an ordinary shared struct and may hold a `Db` |
| No state, or much computation per request | `http_serve(port, handle)`: the handler runs on every processor |
| Both | `http_serve`, and one thread that has the state and is asked through a channel |

With `http_serve(port, handle, state)` every worker gets its own copy of `state`: a map changed in the handler is changed for that worker only. This is the usual silent bug.

A page with forms or sessions: [websites.md](websites.md).

`LYCHEE_HOST=127.0.0.1` in the environment makes a server listen on this machine only; set it while you try one, or the Windows firewall asks the user.

## JSON service

`handle` takes a `Request` and gives a `Response`, so tests call it without a network. A handler that never calls `web(req, w)` has no CSRF check, which is right here.

```lychee
import "std/web"

struct NewLink {
	url str
}

struct Links {
	urls []str
}

fn error(status int, msg str) Response {
	return Response{status: status, type: "application/json", body: "{\"error\":${json_quote(msg)}}"}
}

fn handle(req Request, s Links) Response {
	if req.method == "POST" && req.path == "/links" {
		link := json_decode[NewLink](req.body) catch e { return error(400, e) }
		append(s.urls, link.url)
		return Response{status: 201, type: "application/json", body: "{\"code\":${len(s.urls)}}"}
	}
	code := parse_int(req.path[1..]) or 0
	if code < 1 || code > len(s.urls) { return error(404, "not found") }
	h := make(map[str]str)
	h["Location"] = s.urls[code - 1]
	return Response{status: 302, headers: h}
}

fn main() ! {
	web_serve(8080, handle, Links{})?
}

test "links" {
	s := Links{}
	assert handle(Request{method: "POST", path: "/links", body: "{\"url\":\"https://a.example\"}"}, s).status == 201
	assert handle(Request{method: "GET", path: "/1"}, s).headers["Location"] == "https://a.example"
	assert handle(Request{method: "POST", path: "/links", body: "{}"}, s).status == 400
}
```

One round of real requests, in one command: `LYCHEE_HOST=127.0.0.1 lychee run main.lych & p=$!; sleep 2; curl -s -i localhost:8080/1; kill $p`. Killing `lychee run` ends the server too. If the answers look foreign, another program has the port: take another one.

## A database behind `http_serve`

```lychee
import "std/http"
import "std/db"
import "std/fs"

struct Ask {
	id int               // 0 adds text, another number reads it
	text str
	reply chan Response
}

fn answer(db Db, a Ask) !Response {
	if a.id == 0 { return Response{status: 201, body: str(db_insert(db, "notes", db_fields(["text", a.text]))?)} }
	if row := db_row(db, "notes", a.id) { return Response{status: 200, body: row["text"]} }
	return Response{status: 404, body: "not found"}
}

fn store(asks chan Ask) {        // the one thread that has the database
	db := db_open("notes.db") catch e {
		eprintln(e)
		exit(1)
	}
	for a in asks { send(a.reply, answer(db, a) catch e { Response{status: 500, body: e} }) }
	db_close(db)
}

fn handle(req Request, asks chan Ask) Response {
	a := Ask{id: parse_int(req.path[1..]) or 0, text: req.body, reply: make(chan Response)}
	send(asks, a)
	return recv(a.reply) or Response{status: 503}
}

fn main() ! {
	asks := make(chan Ask)
	t := spawn(store, asks)
	http_serve(8080, handle, asks)?
	close(asks)                  // after Ctrl+C: finish the writes
	wait(t)
}

test "store" {
	asks := make(chan Ask)
	t := spawn(store, asks)
	assert handle(Request{path: "/", body: "hi"}, asks).body == "1"
	assert handle(Request{path: "/1"}, asks).body == "hi"
	close(asks)
	wait(t)
	delete_file("notes.db")?
}
```

`db_update` with a struct writes every field, the empty ones too: to change one field, pass `db_fields(["done", "1"])`. Many writes at once go between `db_begin(db)` and `db_commit(db)?`, or each waits for the disk.

## WebSockets

```lychee
import "std/ws"

fn chat(ws Ws, name str) ! {
	ws_join(ws, "all")
	while true { ws_broadcast("all", "${name}: ${ws_read(ws)?}") }
}

fn handle(req Request) Response {
	if req.path == "/ws" { return ws_accept(req, chat, query_get(req.query, "name") or "guest") }
	return Response{status: 404, body: "not found"}
}

fn serve(port int) { http_serve(port, handle) catch e { eprintln(e) } }

fn main() ! { http_serve(8080, handle)? }

test "chat" {
	spawn(serve, 18473)
	sleep(200)
	ws := ws_connect("ws://127.0.0.1:18473/ws?name=ann")?
	ws_send(ws, "hi")?
	assert ws_read(ws)? == "ann: hi"
	ws_close(ws, 1000, "")
}
```

To do something when a client leaves, catch the error of `ws_read` instead of using `?`.
