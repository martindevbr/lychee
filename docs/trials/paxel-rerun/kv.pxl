// In-memory key-value store over HTTP on port 8113

import "std/http"

fn keys_json(store map[str]str) str {
	ks := keys(store)
	sort_strs(ks)
	parts := make([]str, 0)
	for k in ks {
		parts = append(parts, "\"" + replace(k, "\"", "\\\"") + "\"")
	}
	return "[" + join(parts, ",") + "]"
}

fn handle(conn int, req Request, store map[str]str) {
	if req.method == "POST" && req.path == "/set" {
		if k := query_get(req.body, "key") {
			if v := query_get(req.body, "value") {
				store[k] = v
				http_send(conn, 200, "text/plain", "ok")
				return
			}
		}
		http_send(conn, 400, "text/plain", "missing key or value")
		return
	}
	if req.method == "GET" && req.path == "/get" {
		if k := query_get(req.query, "key") {
			if has(store, k) {
				http_send(conn, 200, "text/plain", store[k])
				return
			}
		}
		http_send(conn, 404, "text/plain", "missing")
		return
	}
	if req.method == "POST" && req.path == "/delete" {
		if k := query_get(req.query, "key") {
			if has(store, k) {
				delete(store, k)
				http_send(conn, 200, "text/plain", "ok")
				return
			}
		}
		http_send(conn, 404, "text/plain", "missing")
		return
	}
	if req.method == "GET" && req.path == "/keys" {
		http_send(conn, 200, "application/json", keys_json(store))
		return
	}
	http_send(conn, 404, "text/plain", "not found")
}

fn main() ! {
	store := make(map[str]str)
	server := http_listen(8113)?
	while true {
		conn := http_accept(server) catch e { continue }
		req := http_read(conn) catch e { continue }
		handle(conn, req, store)
	}
}
