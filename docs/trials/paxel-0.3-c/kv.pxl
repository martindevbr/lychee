import "std/http"

// In-memory key-value store on port 8123.
// POST /set (form key, value), GET /get?key=K, POST /delete?key=K, GET /keys

fn main() ! {
	server := http_listen(8123)?
	store := make(map[str]str)
	println("kv listening on 8123")
	while true {
		conn := http_accept(server)?
		req := http_read(conn) catch e { continue }
		if req.method == "POST" && req.path == "/set" {
			k := query_get(req.body, "key") or ""
			v := query_get(req.body, "value") or ""
			if k == "" {
				http_send(conn, 400, "text/plain", "missing key")
			} else {
				store[k] = v
				http_send(conn, 200, "text/plain", "ok")
			}
		} else if req.method == "GET" && req.path == "/get" {
			k := query_get(req.query, "key") or ""
			if has(store, k) {
				http_send(conn, 200, "text/plain", store[k])
			} else {
				http_send(conn, 404, "text/plain", "missing")
			}
		} else if req.method == "POST" && req.path == "/delete" {
			k := query_get(req.query, "key") or ""
			if has(store, k) {
				delete(store, k)
				http_send(conn, 200, "text/plain", "ok")
			} else {
				http_send(conn, 404, "text/plain", "missing")
			}
		} else if req.method == "GET" && req.path == "/keys" {
			ks := keys(store)
			sort_strs(ks)
			quoted := make([]str, 0)
			for k in ks {
				quoted = append(quoted, "\"${k}\"")
			}
			http_send(conn, 200, "application/json", "[" + join(quoted, ",") + "]")
		} else {
			http_send(conn, 404, "text/plain", "not found")
		}
	}
}
