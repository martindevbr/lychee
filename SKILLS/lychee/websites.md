# Websites with std/web

std/web brings std/http, std/json, std/db, std/template and std/crypto. Templates escape every `{{value}}`.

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
