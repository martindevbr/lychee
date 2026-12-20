// std/url. Run with: lychee test tests/url.ly
import "std/url"

fn parse_error(s str) str {
	msg := ""
	url_parse(s) catch e { msg = e }
	return msg
}

fn same(a map[str]str, b map[str]str) bool {
	if len(a) != len(b) { return false }
	for k, v in a {
		if (b[k] or "\0missing") != v { return false }
	}
	return true
}

fn pairs(q str) []str {
	out := make([]str, 0)
	m := query_parse(q)
	for k, v in m { out = append(out, "${k}=${v}") }
	return out
}

test "parse a full url" {
	u := url_parse("https://example.com:8080/a/b.html?x=1&y=2#top")?
	assert u.scheme == "https"
	assert u.host == "example.com"
	assert u.port == 8080
	assert u.path == "/a/b.html"
	assert u.query == "x=1&y=2"
	assert u.fragment == "top"
}

test "parts that are absent" {
	u := url_parse("http://example.com")?
	assert u.scheme == "http" && u.host == "example.com" && u.port == 0
	assert u.path == "" && u.query == "" && u.fragment == ""
	u = url_parse("http://example.com/")?
	assert u.path == "/"
	u = url_parse("http://example.com?q=1")?
	assert u.path == "" && u.query == "q=1"
	u = url_parse("http://example.com#frag")?
	assert u.path == "" && u.query == "" && u.fragment == "frag"
	u = url_parse("http://example.com/p#f?not=query")?
	assert u.path == "/p" && u.query == "" && u.fragment == "f?not=query"
	u = url_parse("http://example.com/p?a=b?c#d#e")?
	assert u.query == "a=b?c" && u.fragment == "d#e"
	u = url_parse("http://example.com/p?#")?
	assert u.path == "/p" && u.query == "" && u.fragment == ""
	u = url_parse("http://example.com:/p")?
	assert u.port == 0 && u.host == "example.com" && u.path == "/p"
	u = url_parse("http://h:0/")?
	assert u.port == 0
	u = url_parse("http://h:65535/")?
	assert u.port == 65535
}

test "scheme handling" {
	assert url_parse("HTTP://Example.COM/Path")?.scheme == "http"
	assert url_parse("HTTP://Example.COM/Path")?.host == "Example.COM"
	assert url_parse("HTTP://Example.COM/Path")?.path == "/Path"
	assert url_parse("git+ssh://host/repo.git")?.scheme == "git+ssh"
	assert url_parse("a1-b.c://h")?.scheme == "a1-b.c"
	u := url_parse("mailto:ann@example.com")?
	assert u.scheme == "mailto" && u.host == "" && u.path == "ann@example.com"
	u = url_parse("tel:+5551234")?
	assert u.scheme == "tel" && u.path == "+5551234"
	u = url_parse("file:///etc/hosts")?
	assert u.scheme == "file" && u.host == "" && u.path == "/etc/hosts"
	u = url_parse("urn:isbn:0451450523")?
	assert u.scheme == "urn" && u.path == "isbn:0451450523"
	u = url_parse("http:relative/path?q")?
	assert u.host == "" && u.path == "relative/path" && u.query == "q"
}

test "hosts and ports" {
	u := url_parse("http://[::1]:8080/x")?
	assert u.host == "[::1]" && u.port == 8080 && u.path == "/x"
	u = url_parse("http://[2001:db8::1]/")?
	assert u.host == "[2001:db8::1]" && u.port == 0
	u = url_parse("http://192.168.0.1:3000")?
	assert u.host == "192.168.0.1" && u.port == 3000
	u = url_parse("http://localhost:80/a:b")?
	assert u.host == "localhost" && u.port == 80 && u.path == "/a:b"
	u = url_parse("ftp://files.example.org/pub/")?
	assert u.scheme == "ftp" && u.port == 0
	u = url_parse("http://h/p@q")?
	assert u.host == "h" && u.path == "/p@q"
	u = url_parse("http://h/?u=a@b")?
	assert u.query == "u=a@b"
}

test "path, query and fragment are kept as written" {
	u := url_parse("http://h/a%20b/%7Euser?q=a%26b&r=c+d#sec%201")?
	assert u.path == "/a%20b/%7Euser"
	assert u.query == "q=a%26b&r=c+d"
	assert u.fragment == "sec%201"
	u = url_parse("http://h//double//slash")?
	assert u.path == "//double//slash"
	u = url_parse("http://h/café")?
	assert u.path == "/café"
}

test "parse errors name the position" {
	assert parse_error("") == "url: missing scheme at position 0"
	assert parse_error("example.com/path") == "url: missing scheme at position 11"
	assert parse_error("/just/a/path") == "url: missing scheme at position 0"
	assert parse_error("?q=1") == "url: missing scheme at position 0"
	assert parse_error("1http://h") == "url: missing scheme at position 0"
	assert parse_error("ht tp://h") == "url: invalid character at position 2"
	assert parse_error("http://h/a b") == "url: invalid character at position 10"
	assert parse_error("http://h/a\nb") == "url: invalid character at position 10"
	assert parse_error("://h") == "url: empty scheme at position 0"
	assert parse_error("http://") == "url: empty host at position 7"
	assert parse_error("http:///path") == "url: empty host at position 7"
	assert parse_error("http://:80/") == "url: empty host at position 7"
	assert parse_error("http://h:abc/") == "url: invalid port at position 9"
	assert parse_error("http://h:80x") == "url: invalid port at position 9"
	assert parse_error("http://h:123456/") == "url: invalid port at position 9"
	assert parse_error("http://h:65536/") == "url: port out of range at position 9"
	assert parse_error("http://h:-1/") == "url: invalid port at position 9"
	assert parse_error("http://h:80:90/") == "url: invalid port at position 9"
	assert parse_error("http://user@h/") == "url: user information is not supported at position 11"
	assert parse_error("http://user:pw@h:80/") == "url: user information is not supported at position 14"
	assert parse_error("http://[::1/") == "url: missing ] after the host at position 7"
	assert parse_error("http://[::1]x/") == "url: unexpected text after the host at position 12"
	assert parse_error("http://[]/") == "url: empty host at position 7"
	assert parse_error("http://h]t/") == "url: invalid host at position 7"
	assert parse_error("http://a<b>/") == "url: invalid host at position 7"
	assert parse_error("http://h/ok") == ""
	assert parse_error("file:///x") == ""
}

test "url text" {
	u := Url{scheme: "https", host: "example.com", port: 8443, path: "/a", query: "x=1", fragment: "f"}
	assert url_text(u) == "https://example.com:8443/a?x=1#f"
	assert url_text(Url{scheme: "http", host: "h", port: 0, path: "", query: "", fragment: ""}) == "http://h"
	assert url_text(Url{scheme: "http", host: "h", port: 0, path: "/", query: "", fragment: "top"}) == "http://h/#top"
	assert url_text(Url{scheme: "mailto", host: "", port: 0, path: "a@b.c", query: "", fragment: ""}) == "mailto:a@b.c"
	assert url_text(Url{scheme: "file", host: "", port: 0, path: "/etc/hosts", query: "", fragment: ""}) == "file:///etc/hosts"
	assert url_text(Url{scheme: "http", host: "[::1]", port: 80, path: "/", query: "", fragment: ""}) == "http://[::1]:80/"
	assert url_text(Url{scheme: "x", host: "", port: 0, path: "", query: "", fragment: ""}) == "x:"
}

test "round trips" {
	cases := ["http://example.com", "https://example.com/", "https://example.com:8080/a/b?x=1&y=2#frag",
		"http://[::1]:3000/x", "mailto:ann@example.com", "file:///etc/hosts", "urn:isbn:0451450523",
		"http://h/a%20b?q=%26#s%20t", "ftp://f.org/pub/file.tar.gz", "http://h?only=query", "http://h#only"]
	for c in cases {
		assert url_text(url_parse(c)?) == c
	}
	assert url_text(url_parse("HTTP://H/x")?) == "http://H/x"
	assert url_text(url_parse("http://h:/x")?) == "http://h/x"
	assert url_text(url_parse("http://h/x?#")?) == "http://h/x"
}

test "percent encoding" {
	assert url_encode("") == ""
	assert url_encode("abcXYZ019-_.~") == "abcXYZ019-_.~"
	assert url_encode("a b") == "a%20b"
	assert url_encode("a+b") == "a%2Bb"
	assert url_encode("100%") == "100%25"
	assert url_encode("a/b?c=d&e#f") == "a%2Fb%3Fc%3Dd%26e%23f"
	assert url_encode("<>\"'()[]{}") == "%3C%3E%22%27%28%29%5B%5D%7B%7D"
	assert url_encode("café") == "caf%C3%A9"
	assert url_encode("\n\t\0") == "%0A%09%00"
	assert url_encode("!*;:@$,") == "%21%2A%3B%3A%40%24%2C"
	assert url_encode(chr(255)) == "%FF"
	all := make([]byte, 0)
	for i in 0..256 { all = append(all, byte(i)) }
	enc := url_encode(str(all))
	assert len(enc) == 66 + 190 * 3
	assert !contains(enc, " ")
}

test "query parsing" {
	assert pairs("a=1&b=2") == ["a=1", "b=2"]
	assert pairs("?a=1&b=2") == ["a=1", "b=2"]
	assert pairs("") == []
	assert pairs("&&") == []
	assert pairs("a=1&&b=2&") == ["a=1", "b=2"]
	assert pairs("flag") == ["flag="]
	assert pairs("flag&x=1") == ["flag=", "x=1"]
	assert pairs("a=") == ["a="]
	assert pairs("=v") == ["=v"]
	assert pairs("a=b=c") == ["a=b=c"]
	assert pairs("name=Ana+Lima&city=S%C3%A3o%20Paulo") == ["name=Ana Lima", "city=São Paulo"]
	assert pairs("a%20b=c%26d") == ["a b=c&d"]
	assert pairs("k=1&k=2") == ["k=1"]
	assert pairs("bad=%zz&half=%4&end=%") == ["bad=%zz", "half=%4", "end=%"]
	assert pairs("x=%41%42%43") == ["x=ABC"]
	assert query_parse("x=%e9")["x"] == chr(233)
	q := query_parse("a=1&b=2")
	assert q["a"] == "1" && q["b"] == "2" && len(q) == 2
	assert (q["c"] or "none") == "none"
}

test "query text" {
	m := make(map[str]str)
	assert query_text(m) == ""
	m["a"] = "1"
	assert query_text(m) == "a=1"
	m["b c"] = "d&e"
	m["empty"] = ""
	assert query_text(m) == "a=1&b%20c=d%26e&empty="
	m2 := make(map[str]str)
	m2["q"] = "café + tea"
	assert query_text(m2) == "q=caf%C3%A9%20%2B%20tea"
	m3 := make(map[str]str)
	m3["k=v"] = "x=y"
	assert query_text(m3) == "k%3Dv=x%3Dy"
}

test "query round trip" {
	m := make(map[str]str)
	m["name"] = "Ana & Bia"
	m["sym"] = "100% = 1/1?"
	m["u"] = "café ✓"
	m["sp"] = "  lead and trail  "
	m["plus"] = "1+1=2"
	m["empty"] = ""
	back := query_parse(query_text(m))
	assert same(m, back)
	assert same(query_parse(query_text(back)), m)
	u := url_parse("http://h/search?" + query_text(m))?
	assert same(query_parse(u.query), m)
}

test "all bytes survive encoding" {
	all := make([]byte, 0)
	for i in 1..256 { all = append(all, byte(i)) }
	s := str(all)
	m := make(map[str]str)
	m[s] = s
	back := query_parse(query_text(m))
	assert len(back) == 1
	assert (back[s] or "lost") == s
}

test "url functions free their memory" {
	before := live_objects()
	for i in 0..200 {
		u := url_parse("https://example.com:${8000 + i}/p/${i}?a=${i}&b=x%20y#f")?
		assert u.port == 8000 + i
		q := query_parse(u.query)
		assert q["b"] == "x y"
		text := url_text(u)
		assert starts_with(text, "https://example.com:")
		assert url_encode("a b&c") == "a%20b%26c"
		m := make(map[str]str)
		m["k"] = "v ${i}"
		assert query_text(m) == "k=v%20${i}"
		bad := url_parse("nope") or Url{scheme: "", host: "", port: 0, path: "", query: "", fragment: ""}
		assert bad.scheme == ""
	}
	assert live_objects() == before
}
