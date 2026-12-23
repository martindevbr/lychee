# Websites with std/web

std/web brings std/http, std/json, std/db, std/template and std/crypto. Templates escape every `{{value}}` for its place, POST forms get their CSRF token by themselves, and the session is an encrypted cookie.

```lychee
import "std/web"

const HEAD = "<!doctype html><meta charset=\"utf-8\"><title>Notes</title>"
const LOGIN = "<h1>Log in</h1>{{#error}}<p>{{error}}</p>{{/error}}
<form method=\"post\" action=\"/login\"><input name=\"name\"><input name=\"password\" type=\"password\">
<button>Log in</button><button formaction=\"/signup\">Sign up</button></form>"
const HOME = "<h1>Notes of {{user}}</h1>
<form method=\"post\" action=\"/add\"><input name=\"text\"><button>Add</button></form>
<ul>{{#notes}}<li>{{text}}</li>{{/notes}}</ul>{{^notes}}<p>Nothing yet.</p>{{/notes}}
<form method=\"post\" action=\"/logout\"><button>Log out</button></form>"

struct App { web Web  db Db }

struct User { id int  name str  hash str }

struct Note { id int  user int  text str }

struct Account { name str  password str }             // the fields of the form

struct Home { user str  notes []Note }                // the values of the page

fn user_by(db Db, name str) !?User {
	for u in db_select_as[User](db, Query{table: "users", where: "name", eq: name, limit: 1})? { return u }
	return none
}

fn login_page(c Ctx, error str) Response { return web_page(c, HEAD + LOGIN, {"error": error}) }

fn handle(req Request, app App) !Response {
	c := web(req, app.web)
	if r := c.stop { return r }                       // static files, a POST without the token, limits
	db := app.db
	if route(c, "GET", "/login") { return login_page(c, "") }
	if route(c, "POST", "/login") {
		if web_limit(c, "login", 10, 600) { return web_text(c, 429, "wait ten minutes") }
		a := web_form[Account](c)?
		u := user_by(db, a.name)? or return login_page(c, "wrong name or password")
		if !password_check(a.password, u.hash) { return login_page(c, "wrong name or password") }
		web_login(c, str(u.id))
		return web_redirect(c, "/")
	}
	if route(c, "POST", "/signup") {
		a := web_form[Account](c)?
		if a.name == "" || len(a.password) < 8 { return login_page(c, "a name and 8 characters, please") }
		if user_by(db, a.name)? != none { return login_page(c, "this name is taken") }
		web_login(c, str(db_insert(db, "users", User{name: a.name, hash: password_hash(a.password)})?))
		return web_redirect(c, "/")
	}
	// What follows is for those who have logged in.
	me := db_row_as[User](db, "users", parse_int(c.session["user"] or "") or 0)? or return web_redirect(c, "/login")
	if route(c, "GET", "/") {
		notes := db_select_as[Note](db, Query{table: "notes", where: "user", eq: str(me.id), desc: true, limit: 50})?
		return web_page(c, HEAD + HOME, Home{user: me.name, notes: notes})
	}
	if route(c, "POST", "/add") {
		db_insert(db, "notes", Note{user: me.id, text: c.form["text"] or ""})?
		return web_redirect(c, "/")
	}
	if route(c, "GET", "/notes/:id") {
		n := db_row_as[Note](db, "notes", parse_int(c.params["id"]) or 0)? or return web_text(c, 404, "not found")
		if n.user != me.id { return web_text(c, 404, "not found") }    // an id in a path proves nothing
		return web_text(c, 200, n.text)
	}
	if route(c, "POST", "/logout") {
		web_logout(c)
		return web_redirect(c, "/login")
	}
	return web_text(c, 404, "not found")
}

fn main() ! {
	db := db_open("site.db")?
	db_index(db, "users", "name")?
	db_index(db, "notes", "user")?
	w := web_setup()?                                 // writes web.key: keep it out of git
	w.files = "public"                                // the directory of static files
	web_serve(8080, handle, App{web: w, db: db})?
	db_close(db)
}

fn cookie(r Response) str {
	c := r.headers["Set-Cookie"]
	return c[..find(c, ";")]
}

fn post(app App, path str, cookie str, body str) !Response {
	h := {"cookie": cookie, "content-type": "application/x-www-form-urlencoded"}
	token := web(Request{method: "GET", path: "/", headers: h}, app.web).csrf
	return handle(Request{method: "POST", path: path, headers: h, body: "${body}&csrf=${token}"}, app)?
}

test "sign up and write" {
	db := db_open("skill-site.db")?
	app := App{web: Web{key: bytes(repeat("k", 32))}, db: db}
	first := cookie(handle(Request{method: "GET", path: "/login"}, app)?)
	mine := cookie(post(app, "/signup", first, "name=ann&password=long-enough")?)
	assert post(app, "/add", mine, "text=<b>")?.status == 303
	page := handle(Request{method: "GET", path: "/", headers: {"cookie": mine}}, app)?
	assert contains(page.body, "<li>&lt;b&gt;</li>")
	assert contains(post(app, "/login", first, "name=ann&password=bad")?.body, "wrong")
	db_close(db)
	delete_file("skill-site.db")?
}
```

- A POST that answers 403 lacks the token: `curl` and `fetch` send it as the field `csrf` or the header `X-CSRF-Token`. For JSON that other programs send: `w.no_csrf = ["/api/"]`.
- Answer with the `web_` functions, or with `web_done(c, response)`; otherwise the session is not saved.
- `web_serve` answers as if one request came after the other, and uses all processors when nobody can tell the difference. On one thread, with the same answers, stays a site with a list, map or function in its state (`App`), or whose handler changes the state, writes files, calls other servers or uses WebSockets. There slow work holds up everybody: `send` it over a channel to a thread of its own ([services.md](services.md)). Write to the database before you `send`, since a handler may start again.
- Uploads (`http_max_body`, `web_save`) and settings: `lychee spec web`. Mail: `lychee spec mail`. Log in with Google or GitHub: `lychee spec oauth`.
- Behind Caddy or nginx set `w.https = true`. Without a proxy, `http_tls_auto` as in [services.md](services.md).
