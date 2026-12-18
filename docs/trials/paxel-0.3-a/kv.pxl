import "std/http"

fn json_keys(store map[str]str) str {
	ks := keys(store)
	sort_strs(ks)
	quoted := make([]str, 0)
	sep := ","
	for k in ks {
		quoted = append(quoted, "\"${k}\"")
	}
	return "[${join(quoted, sep)}]"
}

fn handle(conn int, req Request, store map[str]str) {
	if req.method == "POST" && req.path == "/set" {
		key := query_get(req.body, "key") or ""
		value := query_get(req.body, "value") or ""
		if key == "" {
			http_send(conn, 400, "text/plain", "missing key")
			return
		}
		store[key] = value
		http_send(conn, 200, "text/plain", "ok")
		return
	}
	if req.method == "GET" && req.path == "/get" {
		key := query_get(req.query, "key") or ""
		if key != "" && has(store, key) {
			http_send(conn, 200, "text/plain", store[key])
		} else {
			http_send(conn, 404, "text/plain", "missing")
		}
		return
	}
	if req.method == "POST" && req.path == "/delete" {
		key := query_get(req.query, "key") or ""
		if key != "" && has(store, key) {
			delete(store, key)
			http_send(conn, 200, "text/plain", "ok")
		} else {
			http_send(conn, 404, "text/plain", "missing")
		}
		return
	}
	if req.method == "GET" && req.path == "/keys" {
		http_send(conn, 200, "application/json", json_keys(store))
		return
	}
	http_send(conn, 404, "text/plain", "not found")
}

fn main() ! {
	server := http_listen(8121)?
	store := make(map[str]str)
	while true {
		conn := http_accept(server)?
		req := http_read(conn) catch e {
			continue
		}
		handle(conn, req, store)
	}
}
