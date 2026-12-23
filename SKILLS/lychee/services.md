# Services: HTTP APIs, clients, WebSockets, sockets, work for later

`fn handle(req Request, state T) !Response` answers each request; tests call it without a network. Which server runs it:

| State | Use |
|---|---|
| none, a `Db` or a Postgres pool | `http_serve(port, handle, state)?`: on all processors |
| lists or maps in memory | `import "std/web"`, `web_serve(port, handle, state)?`: as if one request came after the other |

`http_serve` gives every worker its own copy of the state, so a map changed there is changed for one worker only: the usual silent bug. A `Db` is shared by all. Pages with forms or login: [websites.md](websites.md).

```lychee
import "std/http"
import "std/db"
import "std/json"
import "std/fs"

struct Note { id int  text str  done bool }

struct Input { text str }                             // a missing or wrong field is an error with its name

struct Change { text ?str  done ?bool }

fn reply(status int, v str) Response { return Response{status: status, type: "application/json", body: v} }

fn bad(status int, msg str) Response { return reply(status, json_encode({"error": msg})) }

fn handle(req Request, db Db) !Response {
	if req.path == "/notes" && req.method == "GET" {
		word := query_get(req.query, "word") or ""
		notes := db_select_as[Note](db, Query{table: "notes", desc: true, limit: 100})?
		return reply(200, json_encode(filter(notes, n => contains(n.text, word))))
	}
	if req.path == "/notes" && req.method == "POST" {
		got := json_decode[Input](req.body) catch e { return bad(400, e) }
		note := Note{text: got.text}
		note.id = db_insert(db, "notes", note)?
		return reply(201, json_encode(note))
	}
	if starts_with(req.path, "/notes/") {
		id := parse_int(req.path[7..]) or return bad(404, "not found")
		note := db_row_as[Note](db, "notes", id)? or return bad(404, "not found")
		if req.method == "GET" { return reply(200, json_encode(note)) }
		if req.method == "PATCH" {
			c := json_decode[Change](req.body) catch e { return bad(400, e) }
			note.text = c.text or note.text
			note.done = c.done or note.done
			db_update(db, "notes", id, note)?
			return reply(200, json_encode(note))
		}
		if req.method == "DELETE" {
			db_remove(db, "notes", id)?
			return Response{status: 204}
		}
		return bad(405, "method not allowed")
	}
	return bad(404, "not found")
}

fn main() ! {
	db := db_open("notes.db")?
	http_serve(parse_int(env("PORT") or "8080")?, handle, db)?    // returns after Ctrl+C or SIGTERM
	db_close(db)
}

test "notes" {
	db := db_open("skill-notes.db")?
	assert handle(Request{method: "POST", path: "/notes", body: "{\"text\":\"hi\"}"}, db)?.status == 201
	assert handle(Request{method: "PATCH", path: "/notes/1", body: "{\"done\":true}"}, db)?.body == "{\"id\":1,\"text\":\"hi\",\"done\":true}"
	assert handle(Request{method: "POST", path: "/notes", body: "{}"}, db)?.status == 400
	db_close(db)
	delete_file("skill-notes.db")?
}
```

- Names in `req.headers` are lower case: `(req.headers["authorization"] or "") == "Bearer ${key}"`.
- An error that leaves the handler answers 500 and goes to standard error; so does a runtime error under `http_serve`.
- https: `http_tls("fullchain.pem", "key.pem")?` before the server, or `http_tls_auto(AutoTls{names: ["example.com"], agree_terms: true})?` for a certificate from Let's Encrypt, once the owner of the site agrees to its terms.

**Trying it.** `LYCHEE_HOST=127.0.0.1` makes a server listen on this machine only, which also keeps the Windows firewall from asking. In one command: `LYCHEE_HOST=127.0.0.1 lychee run main.lych & p=$!; sleep 2; curl -s -i localhost:8080/notes; kill $p`. Killing `lychee run` ends the server too. Answers that look foreign: another program has the port.

## Calling others

```lychee
import "std/http"
import "std/json"
import "std/url"

struct Rate { currency str  value float }

fn rate(base str, key str) !Rate {
	http_timeout(10000)
	r := http_fetch("GET", "${base}/rate?c=${url_encode("EUR")}", {"Authorization": "Bearer ${key}"}, "")?
	if r.status != 200 { fail "rate: status ${r.status}" }    // any status is a result, not an error
	return json_decode[Rate](r.body)?
}

fn fake(req Request) Response { return Response{status: 200, body: "{\"currency\":\"EUR\",\"value\":1.5}"} }

fn serve() { http_serve(0, fake) catch e { eprintln(e) } }

test "rate" {
	spawn(serve)
	assert rate("http://127.0.0.1:${http_port()?}", "k")?.value == 1.5
}
```

`http_get(url)?` and `http_post(url, type, body)?` are the short forms.

## WebSockets

```lychee
import "std/ws"

fn chat(ws Ws, name str) ! {                          // on a thread for each client
	ws_join(ws, "all")
	while true {
		text := ws_read(ws) catch e { break }         // the client left
		ws_broadcast("all", "${name}: ${text}")
	}
	ws_broadcast("all", "${name} left")
}

fn handle(req Request) Response {
	if req.path == "/ws" { return ws_accept(req, chat, query_get(req.query, "name") or "guest") }
	return Response{status: 404, body: "not found"}
}

fn serve() { http_serve(0, handle) catch e { eprintln(e) } }

test "chat" {
	spawn(serve)
	ws := ws_connect("ws://127.0.0.1:${http_port()?}/ws?name=ann")?
	ws_send(ws, "hi")?
	assert ws_read(ws)? == "ann: hi"
	ws_close(ws, 1000, "")
}
```

## Plain sockets

```lychee
import "std/net"

fn client(c NetConn) {                                // the types are NetConn and NetListener
	while true {
		line := net_read_line(c) catch e { break }    // it left
		net_write(c, "${upper(line)}\n") catch e { break }
	}
	net_close(c)
}

fn serve(l NetListener) {
	while true {
		c := net_accept(l) catch e { break }
		spawn(client, c)
	}
}

test "echo" {
	spawn(serve, net_listen(18479)?)
	c := net_connect("127.0.0.1", 18479)?
	net_write(c, "hi\n")?
	assert net_read_line(c)? == "HI"
	net_close(c)
}
```

## Work for later

What may take long or fail (mail, calls to others) does not belong into a handler. If it may get lost when the program ends, a thread with a channel is enough: [threads.md](threads.md). If not, std/jobs keeps it in the database, tries again, and runs jobs at set times; a job may run twice, so make it safe to repeat: `lychee spec jobs`. Logs with levels, and numbers for Prometheus: `lychee spec log`.
