// Minimal blocking HTTP/1.1 server. import "std/http"
// The __os_ functions come from std/os_windows.ly or std/os_linux.ly, by target.

struct Request {
	method str
	path str
	query str
	body str
	// Header names in lower case.
	headers map[str]str
}

// Opens a listening socket on all interfaces. Returns the server handle.
fn http_listen(port int) !int {
	if !__os_net_start() { fail "network startup failed" }
	s := __os_socket()
	if s == -1 { fail "cannot create socket" }
	addr := make([]byte, 16)
	addr[0] = 2
	addr[2] = byte(port >> 8)
	addr[3] = byte(port)
	if !__os_bind(s, addr) { fail "cannot bind port ${port}" }
	if !__os_listen(s) { fail "cannot listen on port ${port}" }
	return s
}

// Waits for the next connection. Returns the connection handle.
fn http_accept(server int) !int {
	flush()
	c := __os_accept(server)
	if c == -1 { fail "accept failed" }
	return c
}

// Reads one request from the connection.
fn http_read(conn int) !Request {
	buf := make([]byte, 0)
	chunk := make([]byte, 4096)
	head := -1
	while head < 0 {
		n := __os_recv(conn, __buf(__addr(chunk)), 4096)
		if n <= 0 || len(buf) > 1048576 {
			__os_sock_close(conn)
			fail "bad request"
		}
		buf = push(buf, __as_str(chunk[0..n]))
		head = find(__as_str(buf), "\r\n\r\n")
	}
	text := str(buf)
	parts := split(text[0..find(text, "\r\n")], " ")
	if len(parts) < 2 {
		__os_sock_close(conn)
		fail "bad request"
	}
	target := parts[1]
	path := target
	query := ""
	q := find(target, "?")
	if q >= 0 {
		path = target[0..q]
		query = target[q + 1..]
	}
	need := 0
	h := lower(text[0..head])
	i := find(h, "content-length:")
	if i >= 0 {
		e := find_from(h, "\r\n", i)
		if e < 0 { e = len(h) }
		need = parse_int(trim(h[i + 15..e])) or 0
	}
	start := head + 4
	while len(buf) - start < need {
		n := __os_recv(conn, __buf(__addr(chunk)), 4096)
		if n <= 0 || len(buf) > 16777216 {
			__os_sock_close(conn)
			fail "bad request"
		}
		buf = push(buf, __as_str(chunk[0..n]))
	}
	body := ""
	if need > 0 { body = str(buf)[start..start + need] }
	headers := make(map[str]str)
	for line in split(text[0..head], "\r\n") {
		colon := find(line, ":")
		if colon > 0 { headers[lower(trim(line[..colon]))] = trim(line[colon + 1..]) }
	}
	return Request{method: parts[0], path: path, query: query, body: body, headers: headers}
}

fn __send_all(conn int, data str) {
	sent := 0
	n := len(data)
	while sent < n {
		k := __os_send(conn, __buf(__addr(data)) + sent, n - sent)
		if k <= 0 { return }
		sent += k
	}
}

// Sends a complete response and closes the connection.
fn http_send(conn int, status int, ctype str, body str) {
	reason := "OK"
	if status == 201 { reason = "Created" }
	if status == 302 { reason = "Found" }
	if status == 400 { reason = "Bad Request" }
	if status == 404 { reason = "Not Found" }
	if status == 500 { reason = "Internal Server Error" }
	__send_all(conn, "HTTP/1.1 ${status} ${reason}\r\nContent-Type: ${ctype}\r\nContent-Length: ${len(body)}\r\nConnection: close\r\n\r\n")
	__send_all(conn, body)
	__os_shutdown(conn)
	__os_sock_close(conn)
}

// Answers with a redirect (303) to url and closes the connection.
fn http_redirect(conn int, url str) {
	__send_all(conn, "HTTP/1.1 303 See Other\r\nLocation: ${url}\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
	__os_shutdown(conn)
	__os_sock_close(conn)
}

// Closes a connection without answering.
fn http_close(conn int) {
	__os_sock_close(conn)
}

fn __hex(c int) int {
	if c >= 48 && c <= 57 { return c - 48 }
	if c >= 97 && c <= 102 { return c - 87 }
	if c >= 65 && c <= 70 { return c - 55 }
	return -1
}

// Decodes %XX escapes and '+' as space.
fn url_decode(s str) str {
	out := make([]byte, 0)
	n := len(s)
	i := 0
	while i < n {
		c := s[i]
		if c == 37 && i + 2 < n && __hex(s[i + 1]) >= 0 && __hex(s[i + 2]) >= 0 {
			out = append(out, byte(__hex(s[i + 1]) * 16 + __hex(s[i + 2])))
			i += 3
			continue
		}
		if c == 43 { c = 32 }
		out = append(out, c)
		i += 1
	}
	return str(out)
}

// Value of key in "a=1&b=2" (query string or form body), decoded.
fn query_get(query str, key str) ?str {
	for pair in split(query, "&") {
		eq := find(pair, "=")
		if eq >= 0 && pair[0..eq] == key { return url_decode(pair[eq + 1..]) }
	}
	return none
}

// Escapes text for safe inclusion in HTML.
fn html_escape(s str) str {
	out := make([]byte, 0)
	for c in s {
		if c == 38 {
			out = push(out, "&amp;")
		} else if c == 60 {
			out = push(out, "&lt;")
		} else if c == 62 {
			out = push(out, "&gt;")
		} else if c == 34 {
			out = push(out, "&quot;")
		} else {
			out = append(out, c)
		}
	}
	return str(out)
}

// Sends a JSON body and closes the connection.
fn http_json(conn int, status int, body str) {
	http_send(conn, status, "application/json", body)
}
