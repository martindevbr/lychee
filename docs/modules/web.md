# std/web

Websites on top of std/http, with the safe choice as the default and the shortest one. It imports std/http, std/crypto, std/template, std/url, std/encoding, std/fs, std/db, std/json and std/time, so their functions are available too. A complete app with accounts, sessions, uploads, static files and a database is [examples/app.lych](../../examples/app.lych).

```
fn handle(req Request, w Web) !Response {
	c := web(req, w)
	if r := c.stop { return r }
	if route(c, "GET", "/") { return web_page(c, PAGE, db_fields(["user", c.session["user"] or ""])) }
	if route(c, "GET", "/notes/:id") { return web_text(c, 200, "note ${c.params["id"]}") }
	if route(c, "POST", "/login") {
		if web_limit(c, "login", 10, 600) { return web_text(c, 429, "too many attempts; wait ten minutes") }
		if password_check(c.form["password"] or "", stored_hash) { web_login(c, c.form["name"] or "") }
		return web_redirect(c, "/")
	}
	return web_text(c, 404, "not found")
}

fn main() ! {
	w := web_setup()?
	w.files = "public"
	http_serve(8080, handle, w)?
}
```

## Settings

```
web_setup() !Web           the key from WEB_KEY (32 characters or more), else from the file web.key,
                           made with 32 random bytes on the first run (mode 600 on Linux)
web_csp() str              the default Content-Security-Policy

struct Web {
	key []byte             encrypts session cookies and signs CSRF tokens; web() stops the program without one
	https bool             Secure cookies, the __Host-session name, HSTS; set by http_tls, set it yourself behind a TLS proxy
	files str              directory of static files served at their path, "" for none
	cache int              max-age of static files in seconds; 0 sends no-cache (checked each time by ETag)
	max_body int           largest request body; 0 is 1 MB, 16 MB the most (see Large uploads)
	max_age int            session lifetime in seconds; 0 is 7 days
	csp str                Content-Security-Policy of HTML answers; "" is web_csp()
	headers map[str]str    added to every answer, replacing the defaults; a value "" removes one
	no_csrf []str          path prefixes whose unsafe requests skip the CSRF check, such as "/api/"
	rate int               most requests a minute from one client address, more get 429; 0 is no limit
	store ?Db              keep sessions in this database instead of in the cookie (web_serve only)
}
```

Fields not given are zero, so `Web{key: k, files: "public"}` is enough. A new key logs everyone out. Keep `web.key` out of version control (this repository's `.gitignore` has it).

## The request

```
web(req Request, w Web) Ctx

struct Ctx {
	req Request    method str    path str
	ip str                     address of the client, also behind a proxy (see Limits)
	query map[str]str          the query string, decoded
	form map[str]str           fields of a urlencoded or multipart body
	files map[str]Upload       files of a multipart body, by field name
	cookies map[str]str
	session map[str]str        the visitor's data; changes go out with the answer
	params map[str]str         parts of the path matched by route
	csrf str                   the session's CSRF token
	stop ?Response             an answer web() already decided
	...                        sid, saved, exp, old_sid, out_cookies: internal
}
struct Upload { name str, type str, size int, data str, path str, field str, is_file bool }
```

`web` reads the cookies, checks the session cookie, parses the query and the form and checks the request. It sets `c.stop`, which the handler returns first, when:

- the request is a GET or HEAD for a file under `w.files` (the file, or 304);
- the client address has sent more than `rate` requests in a minute: 429;
- the body is larger than `max_body`, or than what `http_max_body` allows on that path: 413;
- a multipart body is malformed: 400 with the reason;
- the method is not GET, HEAD, OPTIONS or TRACE and the path does not start with one of `no_csrf`, and the request comes from another site (`Sec-Fetch-Site: cross-site`, or an `Origin` that is `null` or not the `Host` or `X-Forwarded-Host`), or it lacks the session's CSRF token in the form field `csrf` or the header `X-CSRF-Token`: 403.

```
web_form[T](c Ctx) !T      the form fields, or a JSON body, as a struct: s := web_form[Signup](c)?
```

What does not fit answers 400 with `{"error": "field \"age\": expected int, found \"x\""}`, or the same as plain text to a browser that opens a page; `http_query[T](c.req)?` does it for the query, and `fail http_error(404, "no such note")` answers any status from any function below the handler.

`web_form` follows the rules of `form_decode` in std/json: numbers and bools are read from the text (`on`, `1`, `yes` and `true` are true), fields left out are zero, and fields that the struct does not have, such as `csrf`, are skipped. An empty input for a number gives 0 in an `int` field and `none` in a `?int` field, so `age ?int` tells "not filled in" from 0; the same holds for `?float`, `?byte` and `?bool`.

A form or file field that appears twice keeps its first value. An `Upload` keeps the browser's file name without folders, control characters, leading dots and spaces and the characters Windows forbids, cut to 200 bytes; still, store files under names of your own. The data is the bytes as sent.

## Large uploads

```
http_max_body(path str, bytes int)      largest body on this path and those below it; "/" is every path
web_save(f Upload, path str) !          keeps an uploaded file, in memory or on disk, under a path of yours
```

```
fn handle(req Request, w Web) !Response {
	c := web(req, w)
	if r := c.stop { return r }
	if route(c, "POST", "/videos") {
		if !has(c.files, "video") { return web_text(c, 400, "no file") }
		web_save(c.files["video"], "videos/${unix_time()}") catch e { return web_text(c, 500, "cannot save") }
		return web_redirect(c, "/")
	}
	...
}

fn main() ! {
	http_max_body("/videos", 2000 * 1048576)
	http_serve(8080, handle, web_setup()?)?
}
```

The limit has to be known before the body is read, which is before the handler runs, so it is not set in the handler but by path, before the server starts. The most specific path wins, and a limit may also be lower than the usual one. `/videos` covers `/videos` and `/videos/x`, not `/videos2`. `http_max_body` replaces `max_body` on its paths, and works with `http_serve` alone.

On these paths each file of a multipart form is written to disk while it arrives: `f.path` names the temporary file, `f.size` its size, and `f.data` is empty. An upload takes 128 KB of memory, whatever its size. Text fields stay in memory (1 MB in all), and so do bodies that are a urlencoded form, JSON or text, up to 16 MB. Any other body, such as `curl -T movie.mp4`, becomes one file: `req.parts[0].path`. Without std/web, `req.parts` has every part of a form, with its `field`.

The temporary files are in `.uploads` below the current directory, so that `web_save` renames instead of copying; the directory is open to its owner only (Linux) and std/web serves no name that starts with a dot. They have random names, and are deleted when the handler returns or fails, when the client goes away, and when the server stops. What a killed server leaves is deleted when the next one starts. So a handler that gives the work to another thread moves the file first, with `web_save` or `move_file` of std/fs.

A body over the limit gets 413 before it is read, and a client that asks first (`Expect: 100-continue`, as curl does) never sends it. An upload may take as long as it needs at 1,000 bytes per second or more. When the disk is full the answer is 507. The files arrive before the handler, or `web()`, can look at the session: anyone may fill the disk up to the limit times the number of connections, for as long as the uploads last, so keep the limit near what the page needs.

## Routes

```
route(c Ctx, method str, pattern str) bool
```

True when the method and path match. `:name` matches one non-empty segment and `*name` at the end matches the rest of the path, even empty; both land in `c.params`, percent-decoded. A GET route also answers HEAD (the server sends the headers without the body). One trailing slash on the path is ignored. Measured with [docs/tokens/count.py](https://github.com/martindevbr/lychee-comparisons/blob/main/docs/tokens/count.py), a handler with six routes, three of them with parameters, takes 206 tokens with `route` and 319 with the same tests written by hand ([routes.lych](../tokens/routes.lych), [routes-if.lych](../tokens/routes-if.lych)).

## Answers

```
web_html(c, html str) Response                          200, text/html
web_page(c, template str, values T) Response            a std/template page from a struct or a map; {{csrf}} is there too
web_page_list(c, template str, values, lists) Response  the same with the lists in a map of their own
web_json(c, status int, body str) Response
web_text(c, status int, text str) Response              text/plain; also for errors
web_redirect(c, path str) Response                      303 to a path of this site
web_file(c, path str) Response                          a file of any size with its content type; 404 when unreadable
web_done(c, r Response) Response                        the same headers and cookies on an answer made by hand
csrf_field(c) str                                       <input type="hidden" name="csrf" value="...">
content_type(path str) str                              by extension; text types say charset=utf-8
```

Every answer made by these functions gets:

- `X-Content-Type-Options: nosniff`;
- for HTML, `Content-Security-Policy` (`web_csp()` or `w.csp`), `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin` and `Cross-Origin-Opener-Policy: same-origin`;
- with `w.https`, `Strict-Transport-Security: max-age=31536000`;
- `Cache-Control: no-store`, except static files;
- the session cookie when the session is new or changed, or less than half of its life is left, and the cookies set with `set_cookie`.

A header already in the answer is kept, and `w.headers` replaces the defaults for the whole site; to change one answer, change `r.headers` after the call, with the names written as above. An HTML answer adds the hidden `csrf` field right after every `<form>` tag whose method is post and that can only send to the site, unless the page has a field named `csrf` already, so forms need nothing written for it. A form inside a `<script type="text/template">` or in a text of JavaScript is not part of the page and gets none: write `csrf_field(c)` into it. That is a form whose action is a path, without a scheme or a host; a button in it with a `formaction` elsewhere, or a `<base>` of another host, leaves it without the field, and so does what cannot be told for certain. A `<base>` with a whole address counts as the site when its host is the `Host` of the request. Behind a proxy that changes `Host` it is not, and the forms of the page would be answered with 403: let the proxy pass `Host` on, write `<base href="/">`, or put the field of `csrf_field(c)` into the forms yourself. `web_page` renders with std/template, so values are escaped by their place in the HTML; a template error answers 500 and is printed on standard error.

`web_redirect` sends only to paths that start with one `/`: `//evil.example`, `/\evil.example`, `https://...`, `javascript:...` and anything with a line break or a tab go to `/`, so a `?next=` value cannot send visitors to another site.

## Sessions

The session cookie is `session` (`__Host-session` with `w.https`), HttpOnly, SameSite=Lax, Path=/, with Max-Age of the session lifetime. Its value is the session data, its end time and a random 144-bit id, encrypted with ChaCha20-Poly1305: 16 random bytes, from which and from the key the cookie gets a key of its own, then the sealed text, in base64url. The visitor can neither read nor change it. A cookie that was changed, made with another key, cut or past its end gives a new, empty session, without an error. The CSRF token is an HMAC of the session id, so it is tied to the session and needs no storage.

```
web_login(c Ctx, user str)     new session id and CSRF token, then session["user"] = user
web_logout(c Ctx)              drops the data and starts a new session
```

Call `web_login` after checking a password: the new id means that an id known before the login (session fixation) is worth nothing. Session data lives in the cookie by default, and a browser keeps at most about 4 KB per cookie. Keep ids and small values there. The visitor can keep an old cookie and send it again until it ends, so nothing that may be spent once, such as a credit, belongs in it. With `w.store` set to a Db, the cookie carries only the id and the end time and the data is kept under the key `session:<id>`; `web_logout` then deletes it, so an old cookie is refused even though it opens. Rows of sessions that expire without a logout stay in the database..

## Limits

```
web_limit(c Ctx, what str, most int, seconds int) bool
```

Counts one more `what` from the address of this client and is true when that makes more than `most` within `seconds`, which start at the first one. Call it before the expensive or guessable part:

```
if web_limit(c, "login", 10, 600) { return web_text(c, 429, "too many attempts; wait ten minutes") }
```

`w.rate` does the same for every request, 429 included in `c.stop`. The counts are in memory shared by the threads of the program, 65,536 of them in 1.5 MB made at the first use; they start again when the program does, and several programs each have their own.

The address is `c.ip`. It is that of the connection, unless the connection comes from this machine or a private network (127, 10, 172.16 to 172.31, 192.168): then a proxy is taken to be in front, and the client is the last address of `X-Forwarded-For` that is not private. What a client writes there itself comes before it and is ignored. A proxy that does not send the header makes all clients one. A server that is reached from outside through address translation that hides the client, as some container setups do, sees a private address too, and there a client could name any address. IPv6 clients are counted by their first 64 bits. The limit is per address: it slows down guessing from one place, not from thousands at once, and people behind one address share it, so leave room.

## Cookies

```
set_cookie(c, name str, value str)       HttpOnly, SameSite=Lax, Path=/, Secure with w.https, until the browser closes
set_cookie_with(c, k Cookie)
delete_cookie(c, name str)
web_cookies(header str) map[str]str      the cookies of a Cookie header

struct Cookie { name str, value str, max_age int, script bool, same_site str, path str, domain str }
```

The zero values are the safe ones: `script: true` leaves out HttpOnly, `same_site` is `"Strict"`, `"None"` (which adds Secure) or Lax when empty, `max_age` 0 lasts for the browser session and -1 deletes. A value is written with every byte a cookie may not hold (control bytes, space, `"`, `,`, `;`, `\` and `%`) as `%XX`, and `web()` decodes it again, so a value cannot end the cookie or the header. A name keeps only the bytes a cookie name may have.

## Static files

With `w.files` set, a GET or HEAD whose path names a file below that directory is answered by `web()`. The file is sent in pieces of 128 KB, so its size does not matter, and `Range` requests get their part (see [Files in answers](#files-in-answers)). The answer has the content type from the extension, `ETag` (size and time of the last change), `Last-Modified`, `Cache-Control` (`no-cache`, or `public, max-age=N` with `w.cache`) and 304 when `If-None-Match` or `If-Modified-Since` shows the browser's copy is current. Other paths reach the handler, so a missing file becomes its 404.

```
web_safe_path(dir str, url_path str) ?str      the file a path names, or none
```

The path is percent-decoded once and then refused when any part is empty, `.` or `..` or starts with a dot (`.env`, `.git`), ends with a dot or a space, or holds a backslash, a colon (drive letters and alternate streams), a control byte, `* ? " < > |`, or a `%` (double encoding such as `%252e`); and when a part is a Windows device name (CON, PRN, AUX, NUL, COM1 to COM9, LPT1 to LPT9, with any extension). On Windows a part with `~` before a digit, such as `a~1.txt`, is refused too: the system gives many files a second name of that form. Directories are never listed: a path to one opens nothing and goes to the handler. Symbolic links inside the directory are followed, so do not put links to other places there.

## Files in answers

```
Response{status: 200, file: "videos/intro.mp4"}
```

A `Response` with `file` sends that file instead of `body`, from any handler of `http_serve` or `web_serve`; `web_file` and the static files of std/web use it. The worker reads and sends 128 KB at a time and holds no more than that of the file. The content type comes from the extension unless `type` is set. A file that cannot be opened answers 404. The path is opened as given: for a path that comes from a request, use `web_safe_path` or `w.files`.

A GET with a `Range` header gets `206 Partial Content` for one range (`bytes=0-99`, `bytes=100-`, `bytes=-100`), and `416` with `Content-Range: bytes */SIZE` when the range starts after the end. Several ranges, other units and malformed headers get the whole file, which the standard allows. `If-Range` is compared with the `ETag` (exactly; a weak one never matches) and the `Last-Modified` of the answer, so a download interrupted before the file changed starts again; `web_file` and static files set both. On Windows a file being sent cannot be deleted, renamed or opened by `write_file` until the client has it. A handler called directly, as in a test, returns `file` and an empty `body`.

Text files up to 4 MB go out packed with gzip to browsers that take it. Pages do not: they carry the CSRF token of the session beside text from the request, and packing the two together gives the token away (BREACH). `r.gzip = true` packs an answer that has no such secret; see [REFERENCE.md](../REFERENCE.md#packed-answers).

## Requests beside each other

```
web_serve(port int, handler fn(Request, T) !Response, state T) !
```

`web_serve` answers as if the handler ran for one request after the other: what one request changes, the next one sees, and `state` may hold a `Db`. It returns after Ctrl+C or SIGTERM, as `http_serve` does: close the database after it. It fails when the port cannot be opened.

```
struct App {
	web Web
	db Db
}

fn main() ! {
	app := App{web: web_setup()?, db: db_open("app.db")?}
	web_serve(8080, handle, app)?
}
```

When the compiler can see that nobody can tell the difference, the requests run beside each other on all processors, each thread with a copy of the state. Nothing has to be written for it.

**What is guaranteed.** The answers and the database are those of some order of the requests, one after the other, and a request that begins after another one was answered comes after it. A handler that reads a number, decides and writes needs no `db_transaction` for this. Several databases in one state are included. A request reads one state of the database from its first read on, without waiting; from its first write to its end it has the turn, and other requests that write wait for it. `db_done(db)` ends that early: what follows it is like a second request. Threads of the program that are no requests take part with each transaction for itself, as ever.

**When a handler runs twice.** When another request changed a page that this one had read before its first write, it starts again from the beginning, once at most, with the turn from the start; the first run leaves no trace in the database, and `web_limit` counts it once. It starts again only while it has done nothing outside: sent to a channel, or written to the database. After that the answer is 500, what it had sent or committed stays, a line on stderr names the route, and from then on requests of that route take the turn at their start. So write to the database first and send afterwards. What a handler prints or logs in its first run is there twice.

**What keeps a site on one thread**, silently and with the same answers. One of these in any `web_serve` of the program is enough:

- the handler is a function literal that captures values, or a variable;
- the state holds a list, a map, a function, a struct inside one of its own type, or a value of the library other than `Web` and `Db`, such as a Postgres connection. Numbers, text, optionals, channels, and structs and enums of these are fine;
- a function that the handler can reach sets a field of a struct that the state is made of, also of another value of that type, or changes the `Web` or the `Request`;
- it calls something of the library that asks for or changes a state outside of the database: `recv`, `select`, `close`, `spawn`, everything that writes files (`write_file`, `web_save`), other programs, connections (`http_get`, `pg_query`, `mail_send`, `ws_accept`, `ws_broadcast`, `oauth_*`), `log_count`, `random_seed`, `db_open`, `db_close`, `db_compact`; or an `extern` function. The full list of what it may call is `BESIDE` in [compiler/check/beside.lych](../../compiler/check/beside.lych).

A mail or a payment therefore goes over a channel to a thread of its own (`send` is fine), as in [examples/reset.lych](../../examples/reset.lych). On one thread a slow handler holds up all others, but no client that is slow to read or write does.

**Errors.** With several threads a runtime error in the handler answers 500 and drops what the request had not committed; on one thread it ends the program, since the state may be half changed. When the system refuses to write or to read, std/db closes the database. A site with several threads opens it again before its next request, once nobody uses the old one, with a `db_open` that brings in the log; stderr says so. Until then requests get 503. When it does not work, or it happens again soon, the next try waits for one second, then for two, up to a minute, for each database by itself. A database with a damaged page stays closed. A request whose commit an error broke off in the middle gets 500, and may have been saved: the server does not run it again, and who asked has to look before asking again. A request runs a second time by itself only when nothing of the first run can be in the database. So for who asks, 503 means that nothing of the request was done, and it may be repeated; 500 means to look first.

## Limits of the server

std/http enforces these for every server, and std/web adds the body limit of `max_body`:

| | `http_serve` | `http_accept` and `http_read` |
|---|---|---|
| Request head (request line and headers) | 64 KB | 64 KB |
| Header lines | 100 | 100 |
| Body | 16 MB, or `http_max_body` | 16 MB |
| `Transfer-Encoding` in a request | 411 | refused |
| Two different `Content-Length` | 400 | refused |
| Time a client may stay silent | 30 s (60 s for a WebSocket, which gets a ping first) | 30 s per wait |
| Time for a whole request | 30 s, and 1 s more per 1,000 bytes received: then 408 | none |
| Open connections, WebSockets included | 10,000 on Linux, 2,000 on Windows: then 503 | none |

`http_serve` answers a request over a limit (431 for the head and the header lines, 413 for the body) before it reads the rest, and closes the connection. `http_max_conns(n)`, before the server starts, changes the number of open connections. One client address gets at most a quarter of them (at least 8); addresses of a private network or of the machine itself, where a proxy is, are not counted. On Linux the server raises its own limit of open files as far as the system lets it, and never accepts more connections than fit; on Windows each connection takes a thread.

Memory follows what a client sends, not the length it announces. A client that sends requests and takes no answers has its next requests wait after 1 MB of answers, and is closed when it sends more than 1 MB on top. The buffers of large requests, and on Windows the threads of a wave of connections, are given back after a second in which nothing happens: a small server then takes about 3 MB.

Answer headers cannot carry line breaks: a value with `\n` is sent as several header lines with the same name (that is how several `Set-Cookie` go out), CR and NUL are dropped, and characters that may not appear in a header name are removed from it. A HEAD request gets the headers of the GET answer without its body.

What one address asks for is limited with `web_limit` and `w.rate`; nothing stops an attack from many addresses. With `web_serve` on one thread a runtime error in the handler ends the program (see [Requests beside each other](#requests-beside-each-other)).

## A visitor for tests

`guest(handle, state, w)` is a visitor who calls the handler directly, without a server or a port. `w` is the `Web` that the handler gives to `web()`. Two guests are two people.

```
test "ann writes a note" {
	ann := guest(handle, app, app.web)
	assert contains(guest_post(ann, "/login", {"name": "ann", "password": "secret"}).body, "Hello ann")
	assert ann.at == "/"                                                // where the redirect led
	guest_files(ann, "/notes", {"title": "x"}, {"photo": Upload{name: "a.png", type: "image/png", data: d}})
	assert guest_send(ann, Request{method: "POST", path: "/notes"}).status == 403      // without the token
}
```

| | |
|---|---|
| `guest_get(g, path)` | opens a page; the path may have a query |
| `guest_post(g, path, form)` | sends a form with the CSRF token of the session |
| `guest_files(g, path, form, files)` | the same as multipart, with `Upload`s by the names of their fields |
| `guest_send(g, request)` | sends one request with only the cookies added: no token, and a redirect is the answer. For 403 tests, other methods and JSON |
| `guest_token(g)` | the token, for the header `X-CSRF-Token` of `guest_send` |

- Cookies are kept in `g.cookies` and sent back, `__Host-session` with `w.https` too; one with `Max-Age` of 0 or less is dropped. Path, domain and `Expires` are not looked at.
- `guest_get`, `guest_post` and `guest_files` follow up to 20 redirects of this site: 301, 302 and 303 with GET, 307 and 308 with the same method and form. A redirect to another site is given as the answer.
- A handler that fails gives a 500, as in the server, and its error goes to stderr.
- The limits of the server itself (`http_max_body`, header sizes, time) do not apply, and files arrive in memory. To test those, start the server.
- A program that does not call `guest` does not contain it.

## Tests

[tests/web_guest.lych](../../tests/web_guest.lych) tests the visitor above.

[tests/web.lych](../../tests/web.lych) starts the test program again as a server and talks to it with the HTTP client: escaping of an XSS payload in each place of a page, the security headers, CSRF with the token missing, wrong, empty, from another session, without the cookie, and with a foreign `Origin` or `Sec-Fetch-Site`; sessions with one byte changed, another key, a forged payload, an expired cookie, login and logout, and the database store with a replayed cookie after logout; uploads, a body over `max_body` and one over 16 MB; static files with content types, ETag, 304 and HEAD, and sixteen paths over the network that try to list a directory, read a dot file or leave the directory (with more cases tested on `web_safe_path` directly); CR and LF in a header, a cookie value and a redirect; 120 header lines and a chunked request. [tests/tools/http_limits.py](../../tests/tools/http_limits.py) works from raw sockets: uploads cut at every kind of place, temporary files after each way an upload can end, the memory of large uploads, and each limit of the table. [tests/template_ctx.lych](../../tests/template_ctx.lych) has the escaping of each context and [tests/password.lych](../../tests/password.lych) the RFC 7914 vectors.
