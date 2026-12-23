"""Differential test of std/template against a reference written from docs/MODULES.md.

    python tests/tools/diff_template.py [--seed N] [--cases N]

Python has no engine with this syntax, so the reference is a second
implementation of the documented rules (tags, sections, scopes, the six
escapes, every error and its position), with html.escape and urllib's quote
as the outside opinion on two of the escapes. Three kinds of cases:
  - random templates made of text, values, raw values, prefixed values and
    nested sections, well formed and damaged, over random values and lists;
  - a value placed in each HTML context of the table in docs/MODULES.md
    (text, quoted and unquoted attributes, URL attributes, script, style,
    event attributes, comments), where the output must be the documented
    escape for that place;
  - the public escape_attr, escape_js and safe_url.
"""
import html
import random
import urllib.parse as up

import lychdiff

PROGRAM = r'''
import "std/fs"
import "std/template"
''' + lychdiff.HEX_HELPERS + r'''
fn scope(text str) map[str]str {
	m := make(map[str]str)
	if text == "-" { return m }
	for kv in split(text, ",") {
		p := split(kv, ":")
		m[unhex(p[0][1..])] = unhex(p[1][1..])
	}
	return m
}

fn main() ! {
	for line in split(read_file(args()[0])?, "\n") {
		p := split(line, " ")
		if p[0] == "r" {
			lists := make(map[str][]map[str]str)
			if p[3] != "-" {
				for entry in split(p[3], ";") {
					q := split(entry, "=")
					items := make([]map[str]str, 0)
					if q[1] != "" {
						for it in split(q[1], "/") { append(items, scope(it)) }
					}
					lists[unhex(q[0][1..])] = items
				}
			}
			out := template_render_list(unhex(p[1]), scope(p[2]), lists) catch e {
				println("E " + tohex(e))
				continue
			}
			println("ok " + tohex(out))
		} else {
			v := unhex(p[1][1..])
			println("${tohex(escape_attr(v))} ${tohex(escape_js(v))} ${tohex(safe_url(v))}")
		}
	}
}
'''


def esc_html(v):
    out = v.replace(b"&", b"&amp;").replace(b"<", b"&lt;").replace(b">", b"&gt;").replace(b'"', b"&quot;").replace(b"'", b"&#39;")
    assert out.replace(b"&#39;", b"&#x27;") == html.escape(v.decode("latin-1"), quote=True).encode("latin-1")
    return out


def alnum(c):
    return 48 <= c <= 57 or 65 <= c <= 90 or 97 <= c <= 122


def esc_attr(v):
    return b"".join(bytes([c]) if alnum(c) or c >= 128 else b"&#%d;" % c for c in v)


def esc_css(v):
    return b"".join(bytes([c]) if alnum(c) or c >= 128 else b"\\%02X " % c for c in v)


def esc_enc(v):
    return up.quote(v, safe="").encode("ascii")


def esc_js(v):
    out = bytearray()
    i = 0
    while i < len(v):
        if v[i:i + 3] in (b"\xe2\x80\xa8", b"\xe2\x80\xa9"):
            out += b"\\u2028" if v[i + 2] == 0xa8 else b"\\u2029"
            i += 3
            continue
        c = v[i]
        if c < 32 or c == 127 or c in b"\"'\\<>&$`/=":
            out += b"\\x%02X" % c
        else:
            out.append(c)
        i += 1
    return bytes(out)


def safe_url(v):
    scheme = bytearray()
    for c in v:
        if c == 0x3a:
            return v if bytes(scheme).lower() in (b"http", b"https", b"mailto", b"tel") else b"#blocked"
        if c in b"/?#":
            return v
        if c > 32:
            scheme.append(c)
    return v


ESCAPES = {b"html": esc_html, b"url": lambda v: esc_html(safe_url(v)), b"js": esc_js, b"attr": esc_attr, b"css": esc_css, b"enc": esc_enc}
SPACE = b" \t\n\r"


class Fail(Exception):
    pass


def err(pos, what):
    raise Fail(b"template: %s at position %d" % (what, pos))


def render(src, values, lists):
    """The documented behaviour, for templates whose values all stand in HTML text."""
    pieces = []
    stack = []
    n = len(src)
    i = 0
    while i < n:
        at = src.find(b"{{", i)
        if at < 0:
            pieces.append(["text", src[i:], i, 0, None])
            break
        if at > i:
            pieces.append(["text", src[i:at], i, 0, None])
        raw = src[at + 2:at + 3] == b"{"
        inner = at + (3 if raw else 2)
        closer = b"}}}" if raw else b"}}"
        stop = src.find(closer, inner)
        if stop < 0:
            err(at, b"unclosed tag")
        body = src[inner:stop].strip(SPACE)
        kind = "value"
        esc = esc_html
        if raw:
            kind = "raw"
        elif body[:1] in (b"#", b"^", b"/"):
            kind = {b"#": "open", b"^": "inverted", b"/": "close"}[body[:1]]
            body = body[1:].strip(SPACE)
        colon = body.find(b":")
        if kind == "value" and colon > 0 and body[:colon].strip(SPACE) in ESCAPES:
            esc = ESCAPES[body[:colon].strip(SPACE)]
            body = body[colon + 1:].strip(SPACE)
        if not body:
            err(at, b"empty name")
        if b"{" in body or b"}" in body:
            err(at, b"bad tag")
        if kind in ("open", "inverted"):
            stack.append(len(pieces))
        elif kind == "close":
            if not stack:
                err(at, b"section {{/%s}} was never opened" % body)
            start = stack.pop()
            if pieces[start][1] != body:
                err(at, b"section {{/%s}} closes {{#%s}} opened at position %d" % (body, pieces[start][1], pieces[start][2]))
            pieces[start][3] = len(pieces)
        pieces.append([kind, body, at, 0, esc])
        i = stop + len(closer)
    if stack:
        err(pieces[stack[-1]][2], b"section {{#%s}} is never closed" % pieces[stack[-1]][1])
    out = bytearray()

    def lookup(scopes, name):
        """A text, a list, or None: the innermost scope that has the name."""
        for sc in reversed(scopes):
            if name in sc:
                return sc[name]
        return None

    def run(lo, hi, scopes):
        i = lo
        while i < hi:
            kind, text, pos, end, esc = pieces[i]
            if kind == "text":
                out.extend(text)
            elif kind in ("value", "raw"):
                v = lookup(scopes, text)
                if v is None:
                    err(pos, b"unknown name '%s'" % text)
                if isinstance(v, list):
                    err(pos, b"'%s' is a list or has fields: write {{#%s}}...{{/%s}}" % (text, text, text))
                out.extend(esc(v) if kind == "value" else v)
            elif kind in ("open", "inverted"):
                v = lookup(scopes, text)
                if kind == "inverted":
                    if not v:
                        run(i + 1, end, scopes)
                elif isinstance(v, list):
                    for it in v:
                        run(i + 1, end, scopes + [it])
                elif v:
                    # A text that is not empty: once, and it has no names in it.
                    run(i + 1, end, scopes + [{}])
                i = end
            i += 1

    # A list hides a value of its name.
    run(0, len(pieces), [{**values, **lists}])
    return bytes(out)


NAMES = [b"a", b"b", b"x", b"name", b"it", b"url", b"js", b"a:b", b"html", b"n 1"]
LISTS = [b"items", b"rows", b"a", b"empty", b"none"]
TEXT = [b"a", b"b ", b"\n", b"{", b"}", b"}}", b":", b"#", b"/", b"^", b" ", b"\xc3\xa9", b"&", b"'", b"\"q\"", b"1 > 0", b"a < b", b"x=1", b"{ {", b"} }"]
VALUE = [b"a", b"<", b">", b"&", b'"', b"'", b" ", b"\\", b"/", b"=", b"$", b"`", b":", b"\n", b"\t", b"\x00", b"\x7f", b"\xc3\xa9", b"\xe2\x80\xa8", b"\xe2\x80\xa9", b"\xe2\x80", b"{{x}}", b"{{", b"}}", b"javascript:", b"http://h/?q=1&r=2", b"%", b"~", b"-", b"_", b".", b"0", b"Z", b";", b"(", b"</script>", b"-->", b"\xff"]
URLS = [b"javascript:alert(1)", b"JaVaScRiPt:x", b"java\tscript:x", b" javascript:x", b"\x01javascript:x", b"data:text/html,x", b"vbscript:x", b"http://a", b"HTTPS://a", b"mailto:a@b", b"tel:1", b"/a:b", b"?a:b", b"#a:b", b"a/b:c", b"//a:b", b"a:b", b":", b"", b"ftp://x", b"x", b"h\nttp://a", b"http\x00:", b"\xc3\xa9:x", b"a b:c"]


def gen_template(rng, depth, well_formed):
    out = []
    for _ in range(rng.choice([1, 2, 3, 4, 6])):
        k = rng.random()
        sp = lambda: rng.choice([b"", b"", b" ", b"\n\t"])
        if k < 0.30:
            out.append(rng.choice(TEXT) if not well_formed else rng.choice([t for t in TEXT if b"{" not in t and b"<" not in t]))
        elif k < 0.50:
            out.append(b"{{" + sp() + rng.choice(NAMES) + sp() + b"}}")
        elif k < 0.58:
            out.append(b"{{{" + sp() + rng.choice(NAMES) + sp() + b"}}}")
        elif k < 0.72:
            out.append(b"{{" + sp() + rng.choice(list(ESCAPES) + [b"raw", b"URL"]) + sp() + b":" + sp() + rng.choice(NAMES) + sp() + b"}}")
        elif k < 0.92 and depth > 0:
            name = rng.choice(LISTS)
            out.append(b"{{" + rng.choice([b"#", b"#", b"^"]) + sp() + name + b"}}" + gen_template(rng, depth - 1, well_formed) + b"{{/" + name + sp() + b"}}")
        else:
            out.append(rng.choice([b"{{}}", b"{{ }}", b"{{#}}", b"{{/}}", b"{{{}}}", b"{{a", b"{{{a}}", b"{{/a}}", b"{{#a}}", b"{{^b}}", b"{{a{b}}", b"{{:a}}", b"{{url:}}", b"{{html: }}", b"{{{{a}}}}", b"{{#a}}{{/b}}", b"{{nope}}", b"{{{nope}}}", b"}}", b"{{{html:a}}}"]) if not well_formed else b"")
    return b"".join(out)


def gen_scope(rng):
    return {k: b"".join(rng.choice(VALUE) for _ in range(rng.choice([0, 1, 1, 2, 4]))) for k in NAMES if rng.random() < 0.8}


def enc_scope(sc):
    return ",".join("k%s:v%s" % (k.hex(), v.hex()) for k, v in sc.items()) or "-"


# A value in each place of the table in docs/MODULES.md: (before, after, what the value becomes).
def js_value(v):
    return b'"' + esc_js(v) + b'"'


CONTEXTS = [
    (b"<p>", b"</p>", esc_html),
    (b"plain ", b" text", esc_html),
    (b'<a title="', b'">t</a>', esc_html),
    (b"<a title='", b"'>t</a>", esc_html),
    (b'<a href="', b'">t</a>', lambda v: esc_html(safe_url(v))),
    (b'<img src="', b'">', lambda v: esc_html(safe_url(v))),
    (b'<form action="', b'">', lambda v: esc_html(safe_url(v))),
    (b'<a href="/find?q=', b'">t</a>', esc_html),
    (b'<a HREF="', b'">t</a>', lambda v: esc_html(safe_url(v))),
    (b'<script>var s = "', b'";</script>', esc_js),
    (b"<script>var s = '", b"';</script>", esc_js),
    (b"<script>var s = `", b"`;</script>", esc_js),
    (b"<script>var n = ", b";</script>", js_value),
    (b"<script>f(\"a\", ", b");</script>", js_value),
    (b"<SCRIPT>var n = ", b";</SCRIPT>", js_value),
    (b"<div onclick=\"go('", b"')\">", lambda v: esc_attr(esc_js(v))),
    (b'<div onclick="go(', b')">', lambda v: esc_attr(js_value(v))),
    (b"<style>a { color: ", b" }</style>", esc_css),
    (b'<p style="color: ', b'">', esc_css),
    (b"<input value=", b">", esc_attr),
    (b"<input value=a", b">", esc_attr),
    (b"<div ", b">", esc_attr),
    (b"<div class=a ", b">", esc_attr),
    (b"<a href=", b">", lambda v: esc_attr(esc_html(safe_url(v)))),
    (b"<p style=color:", b">", lambda v: esc_attr(esc_css(v))),
    (b"<div onclick=", b">", lambda v: esc_attr(js_value(v))),
    (b"<!-- ", b" -->", esc_html),
    (b"<p>a</p><!-- c --><b>", b"</b>", esc_html),
    (b"<script>var a = 1;</script><p>", b"</p>", esc_html),
    (b"<style>a{}</style><p>", b"</p>", esc_html),
    (b"1 < 2 and ", b" > 3", esc_html),
    (b'<a href="x">a</a> <a href="', b'">', lambda v: esc_html(safe_url(v))),
]


def main():
    args = lychdiff.parser(__doc__.split("\n")[0], 30000).parse_args()
    rng = random.Random(args.seed)
    rep = lychdiff.Report("std/template")

    lines = []
    want = []
    shown = []
    fixed = [b"", b"{{", b"}}", b"{{a}}", b"{{ a }}", b"{{{a}}}", b"{{a}}}", b"{{{a}}", b"{{#items}}{{a}}{{/items}}", b"{{^items}}none{{/items}}", b"{{#items}}{{#items}}{{a}}{{/items}}{{/items}}", b"{{#none}}{{nope}}{{/none}}", b"{{^items}}{{nope}}{{/items}}",
             b"{{#a}}", b"{{/a}}", b"{{#a}}{{/b}}", b"{{^a}}{{/b}}", b"{{#a}}{{#b}}{{/a}}{{/b}}", b"{{#a}}{{#b}}", b"{{url:a}}", b"{{url :a}}", b"{{ url : a }}", b"{{nope:a}}", b"{{a:b}}", b"{{:a}}", b"{{js:}}", b"{{#url:a}}{{/url:a}}", b"{{{url:a}}}", b"{{a}}{{b}}{{x}}"]
    for i in range(args.cases + len(fixed)):
        well = rng.random() < 0.6
        src = fixed[i] if i < len(fixed) else gen_template(rng, rng.choice([0, 1, 2, 3]), well)
        values = gen_scope(rng)
        lists = {}
        for name in LISTS[:4]:
            if rng.random() < 0.8:
                lists[name] = [] if name == b"empty" else [gen_scope(rng) for _ in range(rng.choice([0, 1, 2, 3]))]
        lines.append("r %s %s %s" % (src.hex(), enc_scope(values), ";".join("n%s=%s" % (k.hex(), "/".join(enc_scope(it) for it in v)) for k, v in lists.items()) or "-"))
        shown.append(repr(src))
        try:
            want.append("ok " + render(src, values, lists).hex())
        except Fail as e:
            want.append("E " + e.args[0].hex())
    got = lychdiff.run_lychee(args.lychee, "tpl_render", PROGRAM, lines)
    show = lambda s: s[:2] + repr(lychdiff.unhx(s[2:].strip()))
    lychdiff.compare(rep, "template_render_list", shown, [show(g) for g in got], [show(w) for w in want])
    rep.note("%d of these templates are errors, each compared by its message and position" % sum(1 for w in want if w.startswith("E")))

    # A value in each HTML context.
    lines = []
    want = []
    shown = []
    for before, after, f in CONTEXTS:
        vals = list(URLS) + VALUE + [b"".join(rng.choice(VALUE + URLS[:6]) for _ in range(rng.randint(1, 5))) for _ in range(max(20, args.cases // 60))]
        for v in vals:
            lines.append("r %s %s -" % ((before + b"{{x}}" + after).hex(), enc_scope({b"x": v})))
            want.append("ok " + (before + f(v) + after).hex())
            shown.append("%r with x = %r" % (before + b"{{x}}" + after, v))
    got = lychdiff.run_lychee(args.lychee, "tpl_context", PROGRAM, lines)
    lychdiff.compare(rep, "escaping by HTML context", shown, [show(g) for g in got], [show(w) for w in want])

    # The public escapes.
    vals = list(URLS) + VALUE + [bytes([b]) for b in range(256)] + [b"".join(rng.choice(VALUE + URLS) for _ in range(rng.randint(0, 6))) for _ in range(args.cases // 3)]
    got = lychdiff.run_lychee(args.lychee, "tpl_escape", PROGRAM, ["e x" + v.hex() for v in vals])
    lychdiff.compare(rep, "escape_attr, escape_js, safe_url", [repr(v) for v in vals], got, ["%s %s %s" % (esc_attr(v).hex(), esc_js(v).hex(), safe_url(v).hex()) for v in vals])
    rep.finish()


if __name__ == "__main__":
    main()
