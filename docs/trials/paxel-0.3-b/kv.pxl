import "std/http"

fn main() ! {
	server := http_listen(8122)?
	store := make(map[str]str)
	while true {
		conn := http_accept(server)?
		req := http_read(conn) catch e { continue }
		if req.method == "POST" && req.path == "/set" {
			key := query_get(req.body, "key") or ""
			value := query_get(req.body, "value") or ""
			store[key] = value
			http_send(conn, 200, "text/plain", "ok")
		} else if req.method == "GET" && req.path == "/get" {
			key := query_get(req.query, "key") or ""
			if has(store, key) {
				http_send(conn, 200, "text/plain", store[key])
			} else {
				http_send(conn, 404, "text/plain", "missing")
			}
		} else if req.method == "POST" && req.path == "/delete" {
			key := query_get(req.query, "key") or ""
			if has(store, key) {
				delete(store, key)
				http_send(conn, 200, "text/plain", "ok")
			} else {
				http_send(conn, 404, "text/plain", "missing")
			}
		} else if req.method == "GET" && req.path == "/keys" {
			ks := keys(store)
			sort_strs(ks)
			parts := make([]str, 0)
			for k in ks { append(parts, "\"" + k + "\"") }
			http_send(conn, 200, "application/json", "[" + join(parts, ",") + "]")
		} else {
			http_send(conn, 404, "text/plain", "not found")
		}
	}
}
