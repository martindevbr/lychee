// URLs, percent-encoding and query strings. import "std/url"
// `url_decode` and `query_get` are in std/http.

struct Url {
	scheme str
	host str
	port int
	path str
	query str
	fragment str
}

fn __url_err(pos int, what str) str {
	return "url: ${what} at position ${pos}"
}

fn __url_hexval(c int) int {
	if c >= '0' && c <= '9' { return c - '0' }
	if c >= 'a' && c <= 'f' { return c - 'a' + 10 }
	if c >= 'A' && c <= 'F' { return c - 'A' + 10 }
	return -1
}

fn __url_is_unreserved(c int) bool {
	return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '-' || c == '_' || c == '.' || c == '~'
}

fn __url_is_alpha(c int) bool {
	return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z')
}

// Percent-encodes every byte except letters, digits and - _ . ~ as %XX with capital hex
// digits. A space becomes %20. Non-ASCII text is encoded byte by byte.
fn url_encode(s str) str {
	digits := "0123456789ABCDEF"
	out := make([]byte, 0)
	for c in s {
		if __url_is_unreserved(c) {
			out = append(out, c)
		} else {
			out = append(out, '%')
			out = append(out, digits[c >> 4])
			out = append(out, digits[c & 15])
		}
	}
	return str(out)
}

// Decodes %XX and turns + into a space. A % that is not followed by two hex digits stays.
fn __url_unescape(s str) str {
	out := make([]byte, 0)
	n := len(s)
	i := 0
	while i < n {
		c := s[i]
		if c == '%' && i + 2 < n && __url_hexval(s[i + 1]) >= 0 && __url_hexval(s[i + 2]) >= 0 {
			out = append(out, byte(__url_hexval(s[i + 1]) * 16 + __url_hexval(s[i + 2])))
			i += 3
			continue
		}
		if c == '+' { c = ' ' }
		out = append(out, c)
		i += 1
	}
	return str(out)
}

// Parses a query string such as "a=1&b=two%20words" into decoded keys and values. A
// leading ? is ignored, empty pieces are skipped, a key without = has the value "", and
// when a key repeats the first value is kept (as query_get does).
fn query_parse(query str) map[str]str {
	out := make(map[str]str)
	q := query
	if starts_with(q, "?") { q = q[1..] }
	for pair in split(q, "&") {
		if len(pair) == 0 { continue }
		eq := find(pair, "=")
		key := ""
		value := ""
		if eq >= 0 {
			key = __url_unescape(pair[..eq])
			value = __url_unescape(pair[eq + 1..])
		} else {
			key = __url_unescape(pair)
		}
		if !has(out, key) { out[key] = value }
	}
	return out
}

// Builds a query string from keys and values, encoded, in the map's order, without a
// leading ?.
fn query_text(values map[str]str) str {
	out := make([]byte, 0)
	first := true
	for k, v in values {
		if !first { out = append(out, '&') }
		first = false
		out = push(out, url_encode(k))
		out = append(out, '=')
		out = push(out, url_encode(v))
	}
	return str(out)
}

fn __url_host_ok(h str) bool {
	for c in h {
		if c <= 32 || c >= 127 { return false }
		if c == '[' || c == ']' || c == '\\' || c == '<' || c == '>' || c == '"' || c == '{' || c == '}' || c == '|' || c == '^' || c == '`' || c == '@' { return false }
	}
	return true
}

// Parses an absolute URL: scheme:[//host[:port]]path[?query][#fragment]. The scheme is
// made lower case; everything else is kept as written (not decoded). The query and the
// fragment are kept without their ? and #. A missing port is 0. User information
// (name:password@) is rejected. Errors name the position.
fn url_parse(s str) !Url {
	n := len(s)
	for i in 0..n {
		if s[i] <= 32 || s[i] == 127 { fail __url_err(i, "invalid character") }
	}
	// Cut from the right: the fragment first, then the query.
	frag_at := find(s, "#")
	end := n
	fragment := ""
	if frag_at >= 0 {
		fragment = s[frag_at + 1..]
		end = frag_at
	}
	query_at := find(s[..end], "?")
	query := ""
	if query_at >= 0 {
		query = s[query_at + 1..end]
		end = query_at
	}
	// Scheme.
	colon := -1
	for i in 0..end {
		c := s[i]
		if c == ':' {
			colon = i
			break
		}
		ok := __url_is_alpha(c) || (i > 0 && ((c >= '0' && c <= '9') || c == '+' || c == '-' || c == '.'))
		if !ok { fail __url_err(i, "missing scheme") }
	}
	if colon < 0 { fail __url_err(0, "missing scheme") }
	if colon == 0 { fail __url_err(0, "empty scheme") }
	scheme := lower(s[..colon])
	rest_at := colon + 1
	host := ""
	port := 0
	path := ""
	if rest_at + 1 < end && s[rest_at] == '/' && s[rest_at + 1] == '/' {
		auth_at := rest_at + 2
		slash := find_from(s[..end], "/", auth_at)
		auth_end := end
		if slash >= 0 { auth_end = slash }
		auth := s[auth_at..auth_end]
		at_sign := find(auth, "@")
		if at_sign >= 0 { fail __url_err(auth_at + at_sign, "user information is not supported") }
		port_text := ""
		if starts_with(auth, "[") {
			close := find(auth, "]")
			if close < 0 { fail __url_err(auth_at, "missing ] after the host") }
			host = auth[..close + 1]
			after := auth[close + 1..]
			if len(after) > 0 {
				if after[0] != ':' { fail __url_err(auth_at + close + 1, "unexpected text after the host") }
				port_text = after[1..]
			}
			if len(host) == 2 { fail __url_err(auth_at, "empty host") }
		} else {
			colon2 := find(auth, ":")
			host = auth
			if colon2 >= 0 {
				host = auth[..colon2]
				port_text = auth[colon2 + 1..]
			}
			if !__url_host_ok(host) { fail __url_err(auth_at, "invalid host") }
		}
		if len(host) == 0 && scheme != "file" { fail __url_err(auth_at, "empty host") }
		if len(port_text) > 0 {
			port_pos := auth_end - len(port_text)
			if len(port_text) > 5 { fail __url_err(port_pos, "invalid port") }
			for c in port_text {
				if c < '0' || c > '9' { fail __url_err(port_pos, "invalid port") }
				port = port * 10 + c - '0'
			}
			if port > 65535 { fail __url_err(port_pos, "port out of range") }
		}
		path = s[auth_end..end]
	} else {
		path = s[rest_at..end]
	}
	return Url{scheme: scheme, host: host, port: port, path: path, query: query, fragment: fragment}
}

// The URL as text: scheme:, then //host[:port] when there is a host (or the scheme is
// file), the path, ?query when the query is not empty and #fragment when the fragment is
// not empty.
fn url_text(u Url) str {
	out := make([]byte, 0)
	out = push(out, u.scheme)
	out = append(out, ':')
	if len(u.host) > 0 || u.port != 0 || u.scheme == "file" {
		out = push(out, "//")
		out = push(out, u.host)
		if u.port != 0 { out = push(out, ":${u.port}") }
	}
	out = push(out, u.path)
	if len(u.query) > 0 {
		out = append(out, '?')
		out = push(out, u.query)
	}
	if len(u.fragment) > 0 {
		out = append(out, '#')
		out = push(out, u.fragment)
	}
	return str(out)
}
