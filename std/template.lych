// A small text template engine for HTML. import "std/template"
//
// {{name}} inserts a value with &, <, >, " and ' escaped. {{{name}}} inserts it as it is.
// {{#items}}...{{/items}} repeats its body for each element of a list, and
// {{^items}}...{{/items}} renders its body when the list is empty or missing.
// A template is split into pieces first, so every error is found before any output.

// One piece of a template. kind: 0 text, 1 escaped value, 2 raw value, 3 section,
// 4 inverted section, 5 end of a section. For a section, `end` is the index of its
// closing piece. `pos` is the byte offset in the source.
struct TplPiece {
	kind int
	text str
	pos int
	end int
}

fn __tpl_err(pos int, what str) str {
	return "template: ${what} at position ${pos}"
}

// Splits the source into pieces and pairs each section with its end.
fn __tpl_scan(src str) ![]TplPiece {
	out := make([]TplPiece, 0)
	open := make([]int, 0)
	n := len(src)
	i := 0
	while i < n {
		at := find_from(src, "{{", i)
		if at < 0 {
			out = append(out, TplPiece{kind: 0, text: src[i..], pos: i, end: 0})
			break
		}
		if at > i { out = append(out, TplPiece{kind: 0, text: src[i..at], pos: i, end: 0}) }
		raw := at + 2 < n && src[at + 2] == '{'
		inner := at + 2
		closer := "}}"
		if raw {
			inner = at + 3
			closer = "}}}"
		}
		stop := find_from(src, closer, inner)
		if stop < 0 { fail __tpl_err(at, "unclosed tag") }
		body := trim(src[inner..stop])
		next := stop + len(closer)
		kind := 1
		if raw {
			kind = 2
		} else if len(body) > 0 && (body[0] == '#' || body[0] == '^' || body[0] == '/') {
			if body[0] == '#' {
				kind = 3
			} else if body[0] == '^' {
				kind = 4
			} else {
				kind = 5
			}
			body = trim(body[1..])
		}
		if len(body) == 0 { fail __tpl_err(at, "empty name") }
		if contains(body, "{") || contains(body, "}") { fail __tpl_err(at, "bad tag") }
		if kind == 3 || kind == 4 {
			open = append(open, len(out))
		} else if kind == 5 {
			if len(open) == 0 { fail __tpl_err(at, "section {{/${body}}} was never opened") }
			start := open[len(open) - 1]
			open = remove(open, len(open) - 1)
			if out[start].text != body {
				fail __tpl_err(at, "section {{/${body}}} closes {{#${out[start].text}}} opened at position ${out[start].pos}")
			}
			out[start].end = len(out)
		}
		out = append(out, TplPiece{kind: kind, text: body, pos: at, end: 0})
		i = next
	}
	if len(open) > 0 {
		start := open[len(open) - 1]
		fail __tpl_err(out[start].pos, "section {{#${out[start].text}}} is never closed")
	}
	return out
}

fn __tpl_escape(buf []byte, s str) []byte {
	for c in s {
		if c == '&' {
			buf = push(buf, "&amp;")
		} else if c == '<' {
			buf = push(buf, "&lt;")
		} else if c == '>' {
			buf = push(buf, "&gt;")
		} else if c == '"' {
			buf = push(buf, "&quot;")
		} else if c == 39 {
			buf = push(buf, "&#39;")
		} else {
			buf = append(buf, c)
		}
	}
	return buf
}

// The value of a name: the innermost scope that has it wins.
fn __tpl_lookup(scopes []map[str]str, name str) ?str {
	i := len(scopes) - 1
	while i >= 0 {
		if has(scopes[i], name) { return scopes[i][name] }
		i -= 1
	}
	return none
}

// Renders the pieces from..to (exclusive) and returns the buffer.
fn __tpl_run(pieces []TplPiece, from int, to int, scopes []map[str]str, lists map[str][]map[str]str, buf []byte) ![]byte {
	i := from
	while i < to {
		pc := pieces[i]
		if pc.kind == 0 {
			buf = push(buf, pc.text)
		} else if pc.kind == 1 || pc.kind == 2 {
			if v := __tpl_lookup(scopes, pc.text) {
				if pc.kind == 1 {
					buf = __tpl_escape(buf, v)
				} else {
					buf = push(buf, v)
				}
			} else {
				fail __tpl_err(pc.pos, "unknown name '${pc.text}'")
			}
		} else if pc.kind == 3 || pc.kind == 4 {
			items := lists[pc.text] or []
			if pc.kind == 3 {
				for item in items {
					scopes = append(scopes, item)
					buf = __tpl_run(pieces, i + 1, pc.end, scopes, lists, buf)?
					scopes = remove(scopes, len(scopes) - 1)
				}
			} else if len(items) == 0 {
				buf = __tpl_run(pieces, i + 1, pc.end, scopes, lists, buf)?
			}
			i = pc.end
		}
		i += 1
	}
	return buf
}

// Renders a template with lists. Fails with the position of the problem: an unclosed tag,
// an empty name, a section that is closed by another name or never closed, or a name that
// is in none of the visible scopes. Inside a section the element's values are searched
// first, then the values of the enclosing sections, then `values`.
fn template_render_list(source str, values map[str]str, lists map[str][]map[str]str) !str {
	pieces := __tpl_scan(source)?
	scopes := [values]
	buf := __tpl_run(pieces, 0, len(pieces), scopes, lists, make([]byte, 0))?
	return str(buf)
}

// Renders a template that has no sections over lists.
fn template_render(source str, values map[str]str) !str {
	return template_render_list(source, values, make(map[str][]map[str]str))
}
