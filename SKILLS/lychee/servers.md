# Servers: JSON services, state, websites, WebSockets

Which one:

| Need | Use |
|---|---|
| Items in memory or a database, moderate traffic | `web_serve(port, handle, state)`: one thread runs the handler, so `state` is an ordinary shared struct and may hold a `Db` |
| No state, or much computation per request | `http_serve(port, handle)`: the handler runs on every processor |
| Both | `http_serve`, and one thread that has the state and is asked through a channel |

With `http_serve(port, handle, state)` every worker gets its own copy of `state`: a map changed in the handler is changed for that worker only. This is the usual silent bug.

`LYCHEE_HOST=127.0.0.1` in the environment makes a server listen on this machine only; set it while you try one, or the Windows firewall asks the user.

## JSON service

Keep `handle` a function of a `Request`, and test it without a network.

```lychee
import "std/web"

struct Item {
	id int
	name str
	qty int
}

struct NewItem {
	name str
	qty int
}

struct Shop {
	items map[int]Item
	next int
}

fn reply(status int, body str) Response {
	return Response{status: status, type: "application/json", body: body}
}

fn error(status int, msg str) Response { return reply(status, "{\"error\":${json_quote(msg)}}") }

fn read_item(body str) !NewItem {
	n := json_decode[NewItem](body)?
	if n.name == "" || n.qty < 0 { fail "name must not be empty, qty not negative" }
	return n
}

fn handle(req Request, s Shop) Response {
	p := split(req.path, "/")
	if p[1] != "items" || len(p) > 3 { return error(404, "not found") }
	if len(p) == 2 {
		if req.method == "GET" {
			all := make([]Item, 0)
			for id, it in s.items { append(all, it) }
			return reply(200, json_encode(all))
		}
		if req.method != "POST" { return error(405, "method not allowed") }
		n := read_item(req.body) catch e { return error(400, e) }
		it := Item{id: s.next, name: n.name, qty: n.qty}
		s.items[it.id] = it
		s.next += 1
		return reply(201, json_encode(it))
	}
	id := parse_int(p[2]) or 0
	if !has(s.items, id) { return error(404, "not found") }
	if req.method == "DELETE" {
		delete(s.items, id)
		return Response{status: 204}
	}
	return reply(200, json_encode(s.items[id]))
}

fn main() ! {
	web_serve(8080, handle, Shop{next: 1})?
}

test "items" {
	s := Shop{next: 1}
	assert handle(Request{method: "POST", path: "/items", body: "{\"name\":\"nut\",\"qty\":2}"}, s).status == 201
	assert handle(Request{method: "GET", path: "/items/1"}, s).body == "{\"id\":1,\"name\":\"nut\",\"qty\":2}"
	assert handle(Request{method: "POST", path: "/items", body: "{}"}, s).status == 400
}
```

`std/web` brings std/http, std/json, std/db, std/template and std/crypto. A handler that never calls `web(req, w)` has no CSRF check, which is right for a JSON service.

For one real request, in one command: `LYCHEE_HOST=127.0.0.1 lychee run main.lych & p=$!; sleep 1; curl -s localhost:8080/items; kill $p`.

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

## Website

```lychee
import "std/web"

const PAGE = "<h1>Notes of {{user}}</h1>
<form method=\"post\" action=\"/add\"><input name=\"text\"><button>Add</button></form>
<ul>{{#notes}}<li>{{text}}</li>{{/notes}}</ul>
{{^notes}}<p>Nothing yet.</p>{{/notes}}"

struct App {
	web Web
	db Db
}

fn handle(req Request, app App) Response {
	c := web(req, app.web)
	if r := c.stop { return r }
	user := c.session["user"] or "guest"
	if route(c, "GET", "/") {
		lists := make(map[str][]map[str]str)
		lists["notes"] = db_select(app.db, Query{table: "notes", where: "user", eq: user, desc: true, limit: 50})
		return web_page_list(c, PAGE, db_fields(["user", user]), lists)
	}
	if route(c, "POST", "/add") {
		db_insert(app.db, "notes", db_fields(["user", user, "text", c.form["text"] or ""])) catch e { return web_text(c, 500, "not saved") }
		return web_redirect(c, "/")
	}
	return web_text(c, 404, "not found")
}

fn main() ! {
	db := db_open("site.db")?
	db_index(db, "notes", "user")?
	w := web_setup()?            // writes web.key: keep it out of git
	w.files = "public"
	web_serve(8080, handle, App{web: w, db: db})?
	db_close(db)
}

test "add a note" {
	db := db_open("skill-test.db")?
	app := App{web: Web{key: bytes(repeat("k", 32))}, db: db}
	cookie := handle(Request{method: "GET", path: "/"}, app).headers["Set-Cookie"]
	h := db_fields(["cookie", cookie[..find(cookie, ";")], "content-type", "application/x-www-form-urlencoded"])
	token := web(Request{method: "GET", path: "/", headers: h}, app.web).csrf
	assert handle(Request{method: "POST", path: "/add", headers: h, body: "text=hi"}, app).status == 403
	assert handle(Request{method: "POST", path: "/add", headers: h, body: "text=<b>&csrf=${token}"}, app).status == 303
	assert contains(handle(Request{method: "GET", path: "/", headers: h}, app).body, "<li>&lt;b&gt;</li>")
	db_close(db)
	delete_file("skill-test.db")?
}
```

A POST that answers 403 lacks the CSRF token: `curl` and `fetch` must send it as the field `csrf` or the header `X-CSRF-Token`. Answer with the `web_` functions, or the session is not saved.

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
