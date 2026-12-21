"""Differential test of std/url against Python's urllib.parse.

    python tests/tools/diff_url.py [--seed N] [--cases N]

  - url_encode with quote(s, safe=""), on bytes of every value;
  - query_parse with parse_qsl(keep_blank_values=True), keeping the first value
    of a repeated key as documented, and std/http's url_decode with
    unquote_plus;
  - query_text with urlencode(quote_via=quote), and the round trip through
    query_parse;
  - url_parse with urlsplit on URLs built from parts (the parts are the
    expected answer, urlsplit is the second opinion), url_text for the round
    trip, and on damaged URLs the two are compared wherever url_parse accepts.

urlsplit accepts nearly any text. Where url_parse refuses by design (counted,
not failures): a relative URL, user information, spaces and control bytes,
an empty host, a port that is not a number below 65536.
"""
import random
import urllib.parse as up

import lychdiff

PROGRAM = r'''
import "std/fs"
import "std/url"
import "std/http"
''' + lychdiff.HEX_HELPERS + r'''
fn main() ! {
	for line in split(read_file(args()[0])?, "\n") {
		p := split(line, " ")
		if p[0] == "e" {
			println(url_encode(unhex(p[1])))
		} else if p[0] == "q" {
			text := unhex(p[1])
			m := query_parse(text)
			out := make([]str, 0)
			for k, v in m { append(out, "${tohex(k)}=${tohex(v)}") }
			sort_strs(out)
			first := "-"
			if len(p) > 2 {
				if v := query_get(text, unhex(p[2])) { first = "v" + tohex(v) }
			}
			println("${join(out, "&")} ${tohex(url_decode(text))} ${first}")
		} else if p[0] == "t" {
			m := make(map[str]str)
			i := 1
			while i + 1 < len(p) {
				m[unhex(p[i][1..])] = unhex(p[i + 1][1..])
				i += 2
			}
			text := query_text(m)
			println("${text} ${query_parse(text) == m}")
		} else if p[0] == "u" {
			u := url_parse(unhex(p[1])) catch e {
				println("E " + e)
				continue
			}
			println("ok ${tohex(u.scheme)} ${tohex(u.host)} ${u.port} ${tohex(u.path)} ${tohex(u.query)} ${tohex(u.fragment)} ${tohex(url_text(u))}")
		}
	}
}
'''


def hx(s):
    return lychdiff.hx(s)


def main():
    args = lychdiff.parser(__doc__.split("\n")[0], 30000).parse_args()
    rng = random.Random(args.seed)
    rep = lychdiff.Report("std/url")
    n = args.cases

    # url_encode.
    datas = [bytes([b]) for b in range(256)] + [bytes(range(256)), b"", b"a b", b"caf\xc3\xa9", b"-_.~", b"%41", b"+"]
    datas += [rng.randbytes(rng.randint(0, 30)) for _ in range(n // 3)]
    datas += [bytes(rng.choice(b"abcXYZ019-_.~ %+&=/?#") for _ in range(rng.randint(0, 30))) for _ in range(n // 3)]
    got = lychdiff.run_lychee(args.lychee, "url_encode", PROGRAM, ["e " + d.hex() for d in datas])
    lychdiff.compare(rep, "url_encode", [repr(d) for d in datas], got, [up.quote(d, safe="") for d in datas])

    # query_parse, url_decode, query_get.
    pieces = ["a", "b", "c", "k", "=", "=", "&", "&", "+", "%20", "%41", "%4", "%", "%zz", "%2", "%2B", "%26", "%3D", "%00", "%ff", "%C3%A9", "?", " ", "\xe9", ";", "#", "1", "%%41", "%3d"]
    queries = ["", "?", "??", "a", "a=", "=a", "=", "a=1&a=2", "a=1&&b=2", "&", "&&", "a=b=c", "?a=1", "a=1?b", "a=%", "a=%4", "a=%41%", "%=%", "a+b=c+d", "a=1;b=2", "a=1&", "%61=%62", "a=%2", "a=%2g", "a%", "a%4"]
    queries += ["".join(rng.choice(pieces) for _ in range(rng.randint(0, 12))) for _ in range(n)]
    lines = []
    want = []
    get_differs = 0
    get_samples = []
    for q in queries:
        qb = q.encode("latin-1")
        body = qb[1:] if qb.startswith(b"?") else qb
        pairs = up.parse_qsl(body, keep_blank_values=True)
        first = {}
        for k, v in pairs:
            first.setdefault(k, v)
        # query_get of std/http reads req.query or a form body (no leading ?). It compares the
        # key as written, before decoding, and skips pieces without =.
        raw = [piece.split(b"=", 1) for piece in qb.split(b"&") if b"=" in piece]
        key = rng.choice([k for k, _ in raw] + [b"a", b"zz"])
        hit = [up.unquote_to_bytes(v.replace(b"+", b" ")) for k, v in raw if k == key]
        decoded = [v for k, v in up.parse_qsl(qb, keep_blank_values=True) if k == up.unquote_to_bytes(key.replace(b"+", b" "))]
        if decoded[:1] != hit[:1]:
            get_differs += 1
            if len(get_samples) < 3 and key not in (b"a", b"zz"):
                get_samples.append("query_get(%r, %r)" % (q, up.unquote_to_bytes(key.replace(b"+", b" ")).decode("latin-1")))
        lines.append("q %s %s" % (qb.hex(), key.hex()))
        want.append("%s %s %s" % ("&".join(sorted("%s=%s" % (k.hex(), v.hex()) for k, v in first.items())), up.unquote_to_bytes(qb.replace(b"+", b" ")).hex(), "v" + hit[0].hex() if hit else "-"))
    got = lychdiff.run_lychee(args.lychee, "url_query", PROGRAM, lines)
    lychdiff.compare(rep, "query_parse, url_decode, query_get", [repr(q) for q in queries], got, want)
    rep.note("query_get (std/http) compares the key before decoding it and skips keys without =: on %d of %d queries it differs from query_parse for the same key, for example %s" % (get_differs, len(queries), ", ".join(get_samples)))

    # query_text and its round trip.
    lines = []
    want = []
    for _ in range(n // 2):
        m = {}
        for _ in range(rng.choice([0, 1, 1, 2, 3, 6])):
            k = bytes(rng.choice(b"abc =&+%?#/\xe9\x00~-_.") for _ in range(rng.randint(0, 5)))
            m[k] = bytes(rng.choice(b"abc =&+%?#/\xe9\x00~-_.") for _ in range(rng.randint(0, 6)))
        lines.append("t " + " ".join("x%s x%s" % (k.hex(), v.hex()) for k, v in m.items()))
        want.append("%s true" % up.urlencode(m, quote_via=up.quote, safe=""))
    got = lychdiff.run_lychee(args.lychee, "url_text", PROGRAM, lines)
    lychdiff.compare(rep, "query_text and the round trip", lines, got, want)

    # url_parse on URLs built from parts.
    schemes = ["http", "https", "HTTP", "Https", "ftp", "ws", "a+b-c.d", "x1", "file"]
    hosts = ["example.com", "EXAMPLE.com", "127.0.0.1", "[::1]", "[2001:db8::1]", "localhost", "a-b.c", "xn--caf-dma.fr", "a", "1.2.3.4", "h_o~st", "a%20b"]
    safe = "abcXYZ019-._~%!$&'()*+,;=:@/"
    lines = []
    want = []
    urls = []
    for _ in range(n):
        scheme = rng.choice(schemes)
        host = rng.choice(hosts)
        port = rng.choice([0, 0, 1, 80, 443, 8080, 65535])
        path = rng.choice(["", "/", "/a", "/a/b", "/a%20b", "//x", "/:@", "/a;b=c"]) if rng.random() < 0.6 else "/" + "".join(rng.choice(safe) for _ in range(rng.randint(0, 10)))
        query = rng.choice(["", "", "a=1", "a=1&b=2", "?", "a/b?c"]) if rng.random() < 0.6 else "".join(rng.choice(safe + "?") for _ in range(rng.randint(0, 10)))
        frag = rng.choice(["", "", "top", "a?b#c", "/x"]) if rng.random() < 0.6 else "".join(rng.choice(safe + "?#") for _ in range(rng.randint(0, 8)))
        kind = rng.random()
        if kind < 0.08:
            # No authority: everything after the colon is the path.
            host, port = "", 0
            path = rng.choice(["ann@example.com", "a:b", "/a/b", "", "a", "/"])
            if scheme == "file":
                scheme = "mailto"
            text = scheme + ":" + path
        else:
            if scheme == "file" and rng.random() < 0.5:
                host, port = "", 0
            text = scheme + "://" + host + (":%d" % port if port else "") + path
        text += ("?" + query if query or rng.random() < 0.1 else "") + ("#" + frag if frag or rng.random() < 0.1 else "")
        # url_text leaves out an empty query and fragment.
        back = scheme.lower() + ":" + ("//" + host + (":%d" % port if port else "") if host or port or scheme.lower() == "file" else "") + path + ("?" + query if query else "") + ("#" + frag if frag else "")
        urls.append(text)
        lines.append("u " + hx(text))
        want.append("ok %s %s %d %s %s %s %s" % (hx(scheme.lower()), hx(host), port, hx(path), hx(query), hx(frag), hx(back)))
        sp = up.urlsplit(text)
        assert sp.scheme == scheme.lower() and sp.path == path and sp.query == query and sp.fragment == frag and (sp.port or 0) == port, text
        assert sp.netloc == host + (":%d" % port if port else ""), text
    got = lychdiff.run_lychee(args.lychee, "url_parse", PROGRAM, lines)
    lychdiff.compare(rep, "url_parse and url_text on well-formed URLs", urls, got, want)

    # Damaged URLs: where url_parse accepts, it must agree with urlsplit.
    fixed = ["", ":", "a", "a:", ":a", "http:", "http:/", "http://", "http:///", "http:///p", "file://", "file:///etc/hosts", "file:/etc", "http://h", "http://h:", "http://h:/", "http://h:80", "http://h:080", "http://h:65535", "http://h:65536",
             "http://h:99999", "http://h:100000", "http://h:-1", "http://h:8a", "http://h: 80", "http://h:+80", "http://u@h", "http://u:p@h", "http://@h", "http://h@", "http://h/@", "http://h?@", "http://h#@", "http://[::1]", "http://[::1]:80",
             "http://[::1]x", "http://[::1", "http://[]", "http://[]:80", "http://::1", "http://a b", "http://a\tb", "http://a\nb", " http://a", "http://a ", "http://a/ b", "http://a\x7f", "http://a\x00", "http://\xe9", "http://h/\xe9",
             "1http://h", "+http://h", "ht tp://h", "ht_tp://h", "//h/p", "/p", "p", "?q", "#f", "h:80", "h:80/p", "http://h\\p", "http://h/p\\q", "http://h?a#b?c#d", "http://h#a?b", "HTTP://H/P?Q#F", "http://h:0", "http://h:00000", "http://h:000080",
             "a?b:c", "a#b:c", "a/b:c", "http://h?", "http://h#", "http://h?#", "http://<h>", "http://h|", "http://{h}", "http://h^", "http://h`", 'http://h"', "http://%41", "http://h..", "http://.", "http://-", "urn:isbn:0451450523", "tel:+1-816-555-1212", "data:text/plain;base64,SGk="]
    soup = ["http", "a", "h", ":", ":", "/", "/", "//", "?", "#", "@", "[", "]", "80", "65536", ".", "-", "+", " ", "%", "\\", "\t", "\xe9", "x"]
    texts = list(fixed)
    for _ in range(n):
        if rng.random() < 0.5:
            t = rng.choice(urls)
            i = rng.randrange(len(t) + 1)
            t = t[:i] + rng.choice(soup) + t[i + rng.randint(0, 2):]
        else:
            t = "".join(rng.choice(soup) for _ in range(rng.randint(1, 8)))
        texts.append(t)
    got = lychdiff.run_lychee(args.lychee, "url_damaged", PROGRAM, ["u " + hx(t) for t in texts])
    refused = {}
    accepted = 0
    loose_v6 = 0
    rewritten = 0
    for t, g in zip(texts, got):
        if g.startswith("E "):
            msg = g[2:].split(" at position")[0]
            refused[msg] = refused.get(msg, 0) + 1
            rep.total += 1
            continue
        accepted += 1
        f = g.split(" ")
        scheme, host, port, path, query, frag, back = lychdiff.unhx(f[1]).decode("latin-1"), lychdiff.unhx(f[2]).decode("latin-1"), int(f[3]), lychdiff.unhx(f[4]).decode("latin-1"), lychdiff.unhx(f[5]).decode("latin-1"), lychdiff.unhx(f[6]).decode("latin-1"), lychdiff.unhx(f[7]).decode("latin-1")
        try:
            sp = up.urlsplit(t)
            pyport = sp.port or 0
        except ValueError as e:
            inside = host[1:-1] if host.startswith("[") else "?"
            if "IPv6" in str(e) or "IPv4" in str(e):
                inside = inside.split("%")[0]
                if inside and all(c in "0123456789abcdefABCDEF:." for c in inside) and ":" in inside:
                    loose_v6 += 1
                    rep.total += 1
                    continue
            rep.check("url_parse accepts what urlsplit refuses", repr(t), g, "error: %s" % e)
            continue
        # urlsplit keeps host:port together; cut the port the way url_parse does.
        pyhost = sp.netloc
        if pyhost.startswith("["):
            pyhost = pyhost[:pyhost.index("]") + 1]
        elif ":" in pyhost:
            pyhost = pyhost[:pyhost.index(":")]
        rep.check("url_parse against urlsplit", repr(t), repr((scheme, host, port, path, query, frag)), repr((sp.scheme, pyhost, pyport, sp.path, sp.query, sp.fragment)))
        # url_text gives a URL that reads back as the same parts.
        try:
            again = up.urlsplit(back)
        except ValueError as e:
            rep.check("url_text of a parsed URL", repr(t) + " written as " + repr(back), "error: %s" % e, "a URL")
            continue
        ahost = again.netloc
        if ahost.startswith("["):
            ahost = ahost[:ahost.index("]") + 1]
        elif ":" in ahost:
            ahost = ahost[:ahost.index(":")]
        rep.check("url_text of a parsed URL", repr(t) + " written as " + repr(back), repr((again.scheme, ahost, again.port or 0, again.path, again.query, again.fragment)), repr((scheme, host, port, path, query, frag)))
        if back != t:
            rewritten += 1
    rep.note("%d accepted URLs have an IPv6 host of the right characters that is not an address: urlsplit checks the address, url_parse only its characters (by design)" % loose_v6)
    rep.note("%d accepted URLs are written back differently by url_text (scheme case, empty parts, port digits, file:/)" % rewritten)
    rep.note("%d damaged URLs: %d accepted, refused as %s" % (len(texts), accepted, ", ".join("%s (%d)" % kv for kv in sorted(refused.items()))))
    rep.finish()


if __name__ == "__main__":
    main()
