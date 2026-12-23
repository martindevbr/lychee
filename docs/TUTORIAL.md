# Tutorial: a shared shopping list

This tutorial builds one small web application from an empty file: a shopping list for the people of a house. They log in, write what is missing, tick what they bought, and every open page changes when somebody else changes something. An item can have a photo, for "this one, not the other one". The finished program is one file of about 250 lines, tests included, and one small script.

You need to know how to program, in any language. You do not need to have seen Lychee. Each step adds one thing, and the program works at the end of each step.

Install Lychee as [Installing](INSTALL.md) says, make an empty directory, and write everything in a file called `main.lych` there. When a block of code below defines something that your file has already, such as `main`, the new one replaces the old one. (The code on this page is taken out of it and run by [a script](../tests/tools/check_tutorial.py), so it works as written.)

## 1. A program

```
fn main() {
	println("nothing to buy")
}
```

<!-- run -->
```
$ lychee run main.lych
nothing to buy
```

`lychee run` compiles the file to a native program and starts it. There is no project file and nothing to configure. Blocks use braces, a line is a statement, and there are no semicolons.

## 2. An item, and text that may be wrong

People will write "2 milk" or just "bread". A struct holds what that means, and a function reads it:

```
struct Item {
	id int
	name str
	count int
	bought bool
}

// Reads "2 milk" as two of milk, and "bread" as one.
fn parse_item(text str) !Item {
	words := split(trim(text), " ")
	count := parse_int(words[0]) or 0
	name := trim(text)
	if count > 0 { name = join(words[1..], " ") } else { count = 1 }
	if name == "" { fail "What should we buy?" }
	return Item{name: name, count: count}
}

fn main() {
	for text in args() {
		item := parse_item(text) catch e {
			println("not added: ${e}")
			continue
		}
		println("${item.count} x ${item.name}")
	}
}
```

<!-- run -->
```
$ lychee run main.lych "2 milk" bread 3
2 x milk
1 x bread
not added: What should we buy?
```

- `:=` declares a variable and takes its type from the value. `=` changes one that exists.
- Fields left out of `Item{...}` are zero, `""` or `false`.
- `!Item` means that the function gives an `Item` or fails with a message. There are no exceptions: whoever calls it has to say what happens on failure. `or 0` gives another value, `catch e { ... }` runs a block, and `?`, which comes next, passes the error up.

Leave that out, and the program does not compile. Try it:

<!-- error -->
```
fn main() {
	item := parse_item("2 milk")
	println(item)
}
```

<!-- output -->
```
main.lych:19:10 E020 the error of 'parse_item' is not handled | fix: add `?` to pass it up, `or default` for a fallback value, or `catch e { ... }`: `parse_item(...)?`
```

Every message says what to write instead.

Tests stand next to the code. In a test, `?` fails the test:

```
test "what people write" {
	assert parse_item("2 milk")? == Item{name: "milk", count: 2}
	assert parse_item("  brown bread ")? == Item{name: "brown bread", count: 1}
	assert parse_item("7up")?.name == "7up"
	for bad in ["", "   ", "3"] {
		message := ""
		parse_item(bad) catch e {
			message = e
			Item{}
		}
		assert message != ""
	}
}
```

<!-- run -->
```
$ lychee test main.lych
tests: 1 passed, 0 failed
```

`==` compares whole structs by their content. The block after `catch` either leaves, as `continue` did above, or ends with a value to use instead, here an empty `Item{}`.

## 3. Keeping it

`std/db` is a database in one file. It needs no server and no schema: a struct goes in as a row, and rows come out as structs.

```
import "std/db"

fn items_of(db Db) ![]Item {
	return db_select_as[Item](db, Query{table: "items"})
}

fn main() ! {
	db := db_open("list.db")?
	text := join(args(), " ")
	if text != "" { db_insert(db, "items", parse_item(text)?)? }
	for item in items_of(db)? { println("${item.id}: ${item.count} x ${item.name}") }
	db_close(db)
}
```

<!-- run -->
```
$ lychee run main.lych 2 milk
1: 2 x milk
$ lychee run main.lych bread
1: 2 x milk
2: 1 x bread
$ lychee run main.lych
1: 2 x milk
2: 1 x bread
```

`main` has a `!` now, so `?` can be used in it: an error that reaches the end of `main` is printed and ends the program with exit code 1. `db_insert` numbers the rows from 1 and that number is the field `id`.

`db_select_as[Item]` says which type the rows should become. The database keeps text, and a field that a row does not have is zero. That is why the struct can get more fields later without a migration.

## 4. A page

`std/web` has what a website needs. It brings `std/db` along, so its import can replace the other one. This step has three parts: the HTML, a function that answers requests, and a `main` that starts the server.

```
import "std/web"

const PAGE = "<!doctype html>
<html lang=\"en\"><head><meta charset=\"utf-8\"><title>Shopping list</title>
<meta name=\"viewport\" content=\"width=device-width\"></head><body>
<h1>Shopping list</h1>
{{#error}}<p role=\"alert\">{{error}}</p>{{/error}}
<div id=\"list\">{{{list}}}</div>
<form method=\"post\" action=\"/add\"><input name=\"text\" aria-label=\"What to buy\" placeholder=\"2 milk\" autofocus> <button>Add</button></form>
</body></html>"

const LIST = "<ul>{{#items}}<li>{{count}} x {{name}}
<form method=\"post\" action=\"/bought/{{id}}\"><button>Bought</button></form></li>
{{/items}}</ul>{{^items}}<p>Nothing to buy.</p>{{/items}}"

struct List {
	items []Item
}

// The part of the page that changes: what is still to buy.
fn list_html(db Db) !str {
	return template_render(LIST, List{items: filter(items_of(db)?, item => !item.bought)})
}

struct Page {
	list str
	error str
}

fn list_page(c Ctx, db Db, error str) !Response {
	return web_page(c, PAGE, Page{list: list_html(db)?, error: error})
}
```

A template gets a struct, and its names are the fields. `{{name}}` puts a value in, escaped for the place where it stands, so an item called `<script>` is only a strange item. `{{{list}}}` puts HTML in as it is; here it comes from the other template. `{{#items}}` repeats its body for each element of a list, where the names are the fields of the element. For a text such as `error` it shows its body when the text is not empty. `{{^items}}` is the opposite.

`filter` keeps the elements for which a function gives `true`; `item => !item.bought` is a function.

```
struct App {
	web Web
	db Db
}

fn handle(req Request, app App) !Response {
	c := web(req, app.web)
	if r := c.stop { return r }
	db := app.db
	if route(c, "GET", "/") { return list_page(c, db, "") }
	if route(c, "POST", "/add") {
		item := parse_item(c.form["text"] or "") catch e { return list_page(c, db, e) }
		db_insert(db, "items", item)?
		return web_redirect(c, "/")
	}
	if route(c, "POST", "/bought/:id") {
		id := parse_int(c.params["id"])?
		db_update(db, "items", id, db_fields(["bought", "true"]))?
		return web_redirect(c, "/")
	}
	return web_text(c, 404, "not found")
}

fn main() ! {
	port := 8080
	if len(args()) > 0 { port = parse_int(args()[0])? }
	app := App{web: web_setup()?, db: db_open("list.db")?}
	println("open http://localhost:${port}")
	web_serve(port, handle, app)?
	db_close(app.db)
}
```

Run `lychee run main.lych` and open http://localhost:8080. The milk and the bread from step 3 are there.

`web(req, app.web)` reads the request: the form is in `c.form`, the query in `c.query`. It may have an answer of its own, for example to a form sent from another site; that is `c.stop`, a `?Response`, which is a `Response` or `none`. `if r := c.stop` runs its block only when there is one. You did not write anything about cross-site requests: the pages get a hidden token in each form, and `web` checks it.

`handle` may fail, so every step in it can use `?`. An error that leaves it is printed on the server, and the visitor gets a page that says no more than "internal server error": a message about a file or a table is not for strangers. What a visitor did wrong is another matter. `parse_item` fails when the text is empty, and there `catch` shows the message on the page.

`web_serve` runs `handle` for one request after the other on this thread, so nothing here has to think of two requests at once. For more traffic, `http_serve` runs the handler on every processor, and its threads share the database. `web_serve` returns when you press Ctrl+C, and the last line closes the database.

`web_setup` made a file `web.key`. It encrypts the session cookies of the next step. Do not put it in version control.

## 5. Who is it?

The list should be for the people of the house. That takes a table of users, a page to log in, and a check before everything else.

```
struct User {
	id int
	name str
	hash str
}

const LOGIN = "<!doctype html>
<html lang=\"en\"><head><meta charset=\"utf-8\"><title>Log in</title>
<meta name=\"viewport\" content=\"width=device-width\"></head><body>
<h1>Shopping list</h1>
{{#error}}<p role=\"alert\">{{error}}</p>{{/error}}
<form method=\"post\" action=\"/login\">
<p><label>Name <input name=\"name\" autocomplete=\"username\" required></label></p>
<p><label>Password <input name=\"password\" type=\"password\" required></label></p>
<button>Log in</button> <button formaction=\"/signup\">Sign up</button>
</form></body></html>"

fn find_user(db Db, name str) !?User {
	users := db_select_as[User](db, Query{table: "users", where: "name", eq: name})?
	if len(users) == 0 { return none }
	return users[0]
}

fn sign_up(db Db, name str, password str) ! {
	if len(name) < 2 { fail "A name has two letters or more." }
	if len(password) < 8 { fail "A password has eight letters or more." }
	if find_user(db, name)? != none { fail "That name is taken." }
	db_insert(db, "users", User{name: name, hash: password_hash(password)})?
}

fn log_in(db Db, name str, password str) ! {
	if user := find_user(db, name)? {
		if password_check(password, user.hash) { return }
	}
	fail "Wrong name or password."
}

// The answers to somebody who is not logged in.
fn visitor(c Ctx, db Db) !Response {
	name := trim(c.form["name"] or "")
	password := c.form["password"] or ""
	if route(c, "POST", "/signup") {
		sign_up(db, name, password) catch e { return login_page(c, e) }
		return enter(c, name)
	}
	if route(c, "POST", "/login") {
		log_in(db, name, password) catch e { return login_page(c, e) }
		return enter(c, name)
	}
	return login_page(c, "")
}

fn login_page(c Ctx, error str) Response {
	return web_page(c, LOGIN, db_fields(["error", error]))
}

fn enter(c Ctx, name str) Response {
	web_login(c, name)
	return web_redirect(c, "/")
}
```

`db_fields` makes a map from names and values in turn, which will do where a struct of its own would be too much.

`password_hash` is slow on purpose and salts every password, so the database never holds the password itself. `web_login` starts a new session with `c.session["user"]` set; the browser keeps it in an encrypted cookie.

`?User` is a `User` or `none`, and `!?User` is that or an error: not finding somebody is no error, a broken database is.

Now `handle` starts with the check, and items remember who wrote them. The struct gets a field, and rows written before have `""` there:

```
struct Item {
	id int
	name str
	count int
	bought bool
	who str
}

const LIST = "<ul>{{#items}}<li>{{count}} x {{name}}{{#who}} <small>({{who}})</small>{{/who}}
<form method=\"post\" action=\"/bought/{{id}}\"><button>Bought</button></form></li>
{{/items}}</ul>{{^items}}<p>Nothing to buy.</p>{{/items}}"

fn handle(req Request, app App) !Response {
	c := web(req, app.web)
	if r := c.stop { return r }
	db := app.db
	user := c.session["user"] or ""
	if user == "" { return visitor(c, db) }
	if route(c, "GET", "/") { return list_page(c, db, "") }
	if route(c, "POST", "/add") {
		item := parse_item(c.form["text"] or "") catch e { return list_page(c, db, e) }
		item.who = user
		db_insert(db, "items", item)?
		return web_redirect(c, "/")
	}
	if route(c, "POST", "/bought/:id") {
		id := parse_int(c.params["id"])?
		db_update(db, "items", id, db_fields(["bought", "true"]))?
		return web_redirect(c, "/")
	}
	if route(c, "POST", "/logout") {
		web_logout(c)
		return web_redirect(c, "/")
	}
	return web_text(c, 404, "not found")
}
```

Anyone who can reach the server can sign up. For a house that is behind its own router this may be enough; otherwise let `sign_up` ask for a word that only the house knows.

## 6. A page that changes by itself

One person is in the shop, another one at home remembers the eggs. The page in the shop should show them without a reload. A WebSocket is a connection that stays open, so that the server can say something first. `std/ws` runs a function for each one, on a thread of its own:

```
import "std/ws"

// Runs for every open page until it is closed.
fn watch(ws Ws, name str) ! {
	ws_join(ws, "list")
	while true { ws_read(ws)? }
}

fn changed(c Ctx) Response {
	ws_broadcast("list", "changed")
	return web_redirect(c, "/")
}
```

`ws_join` puts the connection in a room, which is only a name, and `ws_broadcast` sends a text to everyone in it. The page never says anything, but `ws_read` is what notices that it is gone: then it fails, `?` ends the function, and the connection leaves the room.

Threads in Lychee share nothing in memory. `watch` knows only what it was given, a name. It does not have to know more: the message only says that something changed, and the page asks for the new list with an ordinary request. In `handle`, two routes are new and two end with `changed`:

```
fn handle(req Request, app App) !Response {
	c := web(req, app.web)
	if r := c.stop { return r }
	db := app.db
	user := c.session["user"] or ""
	if user == "" { return visitor(c, db) }
	if route(c, "GET", "/") { return list_page(c, db, "") }
	if route(c, "GET", "/list") { return web_html(c, list_html(db)?) }
	if route(c, "GET", "/live") { return ws_accept(c.req, watch, user) }
	if route(c, "POST", "/add") {
		item := parse_item(c.form["text"] or "") catch e { return list_page(c, db, e) }
		item.who = user
		db_insert(db, "items", item)?
		return changed(c)
	}
	if route(c, "POST", "/bought/:id") {
		id := parse_int(c.params["id"])?
		db_update(db, "items", id, db_fields(["bought", "true"]))?
		return changed(c)
	}
	if route(c, "POST", "/logout") {
		web_logout(c)
		return web_redirect(c, "/")
	}
	return web_text(c, 404, "not found")
}
```

`web_html` answers with HTML made elsewhere, here only a part of a page. It adds the hidden tokens to the forms in it, as `web_page` does.

`ws_accept(c.req, watch, user)` starts `watch(ws, user)`. The third value can be anything the function needs; it gets a copy. The check for the user stands before it, so only the house can listen. `ws_accept` itself refuses pages of other sites.

The browser's side is a script of its own, `public/list.js`. The pages forbid scripts written into the HTML, which stops most attacks that put text into a page.

<!-- file: public/list.js -->
```
const list = document.querySelector('#list');

async function refresh() {
  const answer = await fetch('/list');
  list.innerHTML = await answer.text();
}

function connect() {
  const ws = new WebSocket(location.origin.replace('http', 'ws') + '/live');
  ws.onmessage = refresh;
  ws.onclose = () => setTimeout(() => { connect(); refresh(); }, 2000);
}

connect();
```

The page asks for the script, and `main` says where such files are. Everything below `public` is served at its own path:

```
const PAGE = "<!doctype html>
<html lang=\"en\"><head><meta charset=\"utf-8\"><title>Shopping list</title>
<meta name=\"viewport\" content=\"width=device-width\"><script src=\"/list.js\" defer></script></head><body>
<h1>Shopping list</h1>
{{#error}}<p role=\"alert\">{{error}}</p>{{/error}}
<div id=\"list\">{{{list}}}</div>
<form method=\"post\" action=\"/add\"><input name=\"text\" aria-label=\"What to buy\" placeholder=\"2 milk\" autofocus> <button>Add</button></form>
<form method=\"post\" action=\"/logout\"><button>Log out</button></form>
</body></html>"

fn main() ! {
	port := 8080
	if len(args()) > 0 { port = parse_int(args()[0])? }
	app := App{web: web_setup()?, db: db_open("list.db")?}
	app.web.files = "public"
	println("open http://localhost:${port}")
	web_serve(port, handle, app)?
	db_close(app.db)
}
```

Open the page in two windows and add something in one of them.

## 7. A photo

An item gets a picture, as a file next to the database. The struct gets a field for its type, which is `""` when there is none, and the list a form to send one:

```
struct Item {
	id int
	name str
	count int
	bought bool
	who str
	photo str
}

const LIST = "<ul>{{#items}}<li>{{count}} x {{name}}{{#who}} <small>({{who}})</small>{{/who}}
{{#photo}}<br><img src=\"/photo/{{id}}\" alt=\"{{name}}\" width=\"200\">{{/photo}}
<form method=\"post\" action=\"/bought/{{id}}\"><button>Bought</button></form>
<form method=\"post\" action=\"/photo/{{id}}\" enctype=\"multipart/form-data\"><input type=\"file\" name=\"photo\" accept=\"image/*\" aria-label=\"Photo\" required> <button>Send photo</button></form></li>
{{/items}}</ul>{{^items}}<p>Nothing to buy.</p>{{/items}}"

fn save_photo(c Ctx, db Db, id int) !Response {
	if db_row(db, "items", id) == none { fail "there is no item ${id}" }
	if !has(c.files, "photo") { return list_page(c, db, "Choose a photo first.") }
	photo := c.files["photo"]
	if !contains(["image/jpeg", "image/png", "image/webp"], photo.type) { return list_page(c, db, "That is not a photo.") }
	web_save(photo, "photos/${id}")?
	db_update(db, "items", id, db_fields(["photo", photo.type]))?
	return changed(c)
}

fn send_photo(c Ctx, db Db, id int) !Response {
	item := db_row_as[Item](db, "items", id)? or Item{}
	if item.photo == "" { return web_text(c, 404, "no photo") }
	r := web_file(c, "photos/${id}")
	r.type = item.photo
	return r
}
```

The file is stored under the number of the item. The browser also sends the name it had on the phone, `photo.name`, but a name from outside does not belong in a path. The type comes from outside as well, so only three are accepted. A page disguised as a photo is then sent as a broken photo and never shown as a page.

A photo from a phone is larger than the 1 MB that a request may have. `http_max_body` allows more on one path, and files that come in there go to the disk while they arrive, not into memory. `web_save` moves them to where they stay.

```
fn handle(req Request, app App) !Response {
	c := web(req, app.web)
	if r := c.stop { return r }
	db := app.db
	user := c.session["user"] or ""
	if user == "" { return visitor(c, db) }
	if route(c, "GET", "/") { return list_page(c, db, "") }
	if route(c, "GET", "/list") { return web_html(c, list_html(db)?) }
	if route(c, "GET", "/live") { return ws_accept(c.req, watch, user) }
	if route(c, "GET", "/photo/:id") { return send_photo(c, db, parse_int(c.params["id"])?) }
	if route(c, "POST", "/photo/:id") { return save_photo(c, db, parse_int(c.params["id"])?) }
	if route(c, "POST", "/add") {
		item := parse_item(c.form["text"] or "") catch e { return list_page(c, db, e) }
		item.who = user
		db_insert(db, "items", item)?
		return changed(c)
	}
	if route(c, "POST", "/bought/:id") {
		id := parse_int(c.params["id"])?
		db_update(db, "items", id, db_fields(["bought", "true"]))?
		return changed(c)
	}
	if route(c, "POST", "/logout") {
		web_logout(c)
		return web_redirect(c, "/")
	}
	return web_text(c, 404, "not found")
}

fn main() ! {
	port := 8080
	if len(args()) > 0 { port = parse_int(args()[0])? }
	make_dir("photos") catch e { }
	http_max_body("/photo", 20 * 1048576)
	app := App{web: web_setup()?, db: db_open("list.db")?}
	app.web.files = "public"
	println("open http://localhost:${port}")
	web_serve(port, handle, app)?
	db_close(app.db)
}
```

`make_dir` fails when the directory is there already. That is fine here, and the empty block says so.

## 8. A test for the whole thing

`handle` is a function from a request to an answer, so a test can call it without a network. This one plays two browsers:

```
import "std/fs"

// Sends a form with the token of the session, as a browser would.
fn post(app App, cookie str, path str, body str) !Response {
	h := make(map[str]str)
	h["cookie"] = cookie
	h["content-type"] = "application/x-www-form-urlencoded"
	token := web(Request{method: "GET", path: path, headers: h}, app.web).csrf
	return handle(Request{method: "POST", path: path, headers: h, body: "${body}&csrf=${token}"}, app)?
}

fn get(app App, cookie str, path str) !Response {
	h := make(map[str]str)
	h["cookie"] = cookie
	return handle(Request{method: "GET", path: path, headers: h}, app)?
}

fn cookie_of(r Response) str {
	return split(r.headers["Set-Cookie"] or "", ";")[0]
}

test "two people and a list" {
	delete_file("test.db") catch e { }
	db := db_open("test.db")?
	app := App{web: Web{key: bytes(repeat("k", 32))}, db: db}
	visit := cookie_of(get(app, "", "/")?)
	assert contains(post(app, visit, "/signup", "name=ann&password=short")?.body, "eight letters")
	ann := cookie_of(post(app, visit, "/signup", "name=ann&password=secret123")?)
	bob := cookie_of(post(app, visit, "/signup", "name=bob&password=secret456")?)
	assert contains(post(app, visit, "/login", "name=ann&password=secret456")?.body, "Wrong name")

	assert post(app, ann, "/add", "text=2+%3Cb%3Emilk")?.status == 303
	page := get(app, bob, "/")?.body
	assert contains(page, "2 x &lt;b&gt;milk <small>(ann)</small>")
	assert post(app, bob, "/bought/1", "")?.status == 303
	assert contains(get(app, ann, "/list")?.body, "Nothing to buy.")
	// Without a session there is only the login page.
	assert contains(get(app, visit, "/list")?.body, "Password")
	db_close(db)
	delete_file("test.db")?
}
```

<!-- run -->
```
$ lychee test main.lych
tests: 2 passed, 0 failed
```

## 9. Giving it to somebody

<!-- run -->
```
$ lychee build main.lych -o list.exe
```

`list.exe` is the whole program. It needs no Lychee and no other file on the machine where it runs, only `public` next to it, and it makes `list.db`, `web.key` and `photos` in the directory where it is started. `lychee build --target linux main.lych -o list` makes the same program for a Linux server.

The server speaks HTTP. For a real address, `http_tls_auto` before `web_serve` gets a certificate from Let's Encrypt and serves HTTPS ([Certificates by themselves](REFERENCE.md#certificates-by-themselves)). That code is young and has not been audited. The other way is a program such as Caddy or nginx in front; then set `app.web.https = true`, so that the cookies are only sent over HTTPS.

From here:

- [The specification](../SPEC.md) has the whole language on a few pages. You have seen about half of it.
- [Standard modules](MODULES.md) has the details of `std/web`, `std/db`, `std/ws` and the others.
- [examples/board](../examples/board) is a larger application in the same style: boards with members, comments, files, a history, search and people who see each other, in four files.
- [examples/shop](../examples/shop) shows how a larger program is divided: `import "stock"` with a directory gives its names as `stock.take(...)`, and the files in it share theirs ([Directories as packages](REFERENCE.md#directories-as-packages)).
