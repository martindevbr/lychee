// A small web app: a guestbook with a form, stored in a text file.
// Run: lychee run examples/site.ly   then open http://localhost:8080
import "std/http"
import "std/fs"

const DB = "guestbook.txt"

struct Entry {
	name str
	text str
}

fn load() []Entry {
	out := make([]Entry, 0)
	data := read_file(DB) or ""
	for line in split(data, "\n") {
		tab := find(line, "\t")
		if tab > 0 { out = append(out, Entry{name: line[..tab], text: line[tab + 1..]}) }
	}
	return out
}

fn save(entries []Entry) ! {
	buf := make([]byte, 0)
	for e in entries { buf = push(buf, "${e.name}\t${e.text}\n") }
	write_file(DB, str(buf))?
}

fn page(entries []Entry) str {
	items := make([]byte, 0)
	for e in entries {
		items = push(items, "<li><b>${html_escape(e.name)}</b>: ${html_escape(e.text)}</li>")
	}
	return "<!doctype html>
<html><head><meta charset=\"utf-8\"><title>Guestbook</title>
<style>
body { font-family: system-ui; max-width: 40rem; margin: 2rem auto; padding: 0 1rem }
input, button { font: inherit; padding: .4rem; margin: .2rem 0 }
li { margin: .3rem 0 }
</style></head><body>
<h1>Guestbook</h1>
<p>${len(entries)} messages. Served by a ${"Lychee"} program.</p>
<form method=\"post\" action=\"/sign\">
<input name=\"name\" placeholder=\"your name\" required>
<input name=\"text\" placeholder=\"message\" required size=\"40\">
<button>Sign</button>
</form>
<ul>${str(items)}</ul>
</body></html>"
}

fn clean(s str) str {
	return trim(replace(replace(s, "\t", " "), "\n", " "))
}

fn main() ! {
	entries := load()
	server := http_listen(8080)?
	println("listening on http://localhost:8080")
	while true {
		conn := http_accept(server)?
		req := http_read(conn) catch e { continue }
		if req.method == "POST" && req.path == "/sign" {
			name := clean(query_get(req.body, "name") or "")
			text := clean(query_get(req.body, "text") or "")
			if len(name) > 0 && len(text) > 0 {
				entries = append(entries, Entry{name: name, text: text})
				save(entries) catch e { println("save failed: ${e}") }
			}
			http_redirect(conn, "/")
		} else if req.path == "/" {
			http_send(conn, 200, "text/html; charset=utf-8", page(entries))
		} else if req.path == "/api/count" {
			http_send(conn, 200, "application/json", "{\"count\":${len(entries)}}")
		} else {
			http_send(conn, 404, "text/plain", "not found")
		}
	}
}
