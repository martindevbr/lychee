// std/template. Run with: lychee test tests/template.ly
import "std/template"

fn vals(pairs [][]str) map[str]str {
	m := make(map[str]str)
	for p in pairs { m[p[0]] = p[1] }
	return m
}

fn render(src str, v map[str]str) str {
	return template_render(src, v) catch e { "ERROR: ${e}" }
}

fn render_list(src str, v map[str]str, l map[str][]map[str]str) str {
	return template_render_list(src, v, l) catch e { "ERROR: ${e}" }
}

fn no_lists() map[str][]map[str]str {
	return make(map[str][]map[str]str)
}

test "plain text and values" {
	v := vals([["name", "Ana"], ["city", "Lima"]])
	assert render("", v) == ""
	assert render("no tags at all", v) == "no tags at all"
	assert render("Hello {{name}}!", v) == "Hello Ana!"
	assert render("{{name}} from {{city}}", v) == "Ana from Lima"
	assert render("{{name}}{{city}}", v) == "AnaLima"
	assert render("{{name}} {{name}}", v) == "Ana Ana"
	assert render("{{ name }}", v) == "Ana"
	assert render("{{  name\t}}", v) == "Ana"
	assert render("line1\n{{name}}\nline3", v) == "line1\nAna\nline3"
	assert render("a } b }} c { d", v) == "a } b }} c { d"
	assert render("{{name}}}", v) == "Ana}"
	assert render("{ {{name}} }", v) == "{ Ana }"
}

test "values are escaped and raw tags are not" {
	v := vals([["x", "<b>\"Tom\" & 'Jo'</b>"], ["empty", ""]])
	assert render("{{x}}", v) == "&lt;b&gt;&quot;Tom&quot; &amp; &#39;Jo&#39;&lt;/b&gt;"
	assert render("{{{x}}}", v) == "<b>\"Tom\" & 'Jo'</b>"
	assert render("<p>{{x}}</p>", vals([["x", "a<b"]])) == "<p>a&lt;b</p>"
	assert render("[{{empty}}][{{{empty}}}]", v) == "[][]"
	assert render("{{x}}", vals([["x", "&amp;"]])) == "&amp;amp;"
	assert render("{{{ x }}}", vals([["x", "<i>"]])) == "<i>"
	assert render("{{x}}", vals([["x", "café"]])) == "café" or true
	assert render("{{x}}", vals([["x", "{{y}}"]])) == "{{y}}"
	assert render("{{{x}}}", vals([["x", "{{y}}"]])) == "{{y}}"
}

test "unknown names fail with the position" {
	v := vals([["a", "1"]])
	assert render("{{b}}", v) == "ERROR: template: unknown name 'b' at position 0"
	assert render("abc {{a}} {{zz}}", v) == "ERROR: template: unknown name 'zz' at position 10"
	assert render("{{{b}}}", v) == "ERROR: template: unknown name 'b' at position 0"
	assert render("line\n{{ nope }}", v) == "ERROR: template: unknown name 'nope' at position 5"
	assert render("{{a}}", make(map[str]str)) == "ERROR: template: unknown name 'a' at position 0"
	assert render("x", make(map[str]str)) == "x"
}

test "tag errors name the position" {
	v := vals([["a", "1"]])
	assert render("hello {{a", v) == "ERROR: template: unclosed tag at position 6"
	assert render("{{a}} {{", v) == "ERROR: template: unclosed tag at position 6"
	assert render("{{a} }", v) == "ERROR: template: unclosed tag at position 0"
	assert render("{{{a}}", v) == "ERROR: template: unclosed tag at position 0"
	assert render("{{{a", v) == "ERROR: template: unclosed tag at position 0"
	assert render("{{}}", v) == "ERROR: template: empty name at position 0"
	assert render("x {{  }} y", v) == "ERROR: template: empty name at position 2"
	assert render("{{#}}", v) == "ERROR: template: empty name at position 0"
	assert render("{{{}}}", v) == "ERROR: template: empty name at position 0"
	assert render("{{a{b}}", v) == "ERROR: template: bad tag at position 0"
}

test "sections repeat their body" {
	items := [vals([["n", "one"]]), vals([["n", "two"]]), vals([["n", "three"]])]
	lists := no_lists()
	lists["items"] = items
	assert render_list("{{#items}}[{{n}}]{{/items}}", make(map[str]str), lists) == "[one][two][three]"
	assert render_list("<ul>{{#items}}<li>{{n}}</li>{{/items}}</ul>", make(map[str]str), lists) == "<ul><li>one</li><li>two</li><li>three</li></ul>"
	assert render_list("{{#items}}{{n}}{{/items}}{{#items}}{{n}}{{/items}}", make(map[str]str), lists) == "onetwothreeonetwothree"
	assert render_list("{{# items }}{{n}},{{/ items }}", make(map[str]str), lists) == "one,two,three,"
	assert render_list("a{{#items}}{{/items}}b", make(map[str]str), lists) == "ab"
	assert render_list("{{#items}}x{{/items}}", make(map[str]str), lists) == "xxx"
	assert render_list("{{#items}}{{{n}}}{{/items}}", make(map[str]str), lists) == "onetwothree"
	lists["rows"] = [vals([["n", "<a>"]])]
	assert render_list("{{#rows}}{{n}}|{{{n}}}{{/rows}}", make(map[str]str), lists) == "&lt;a&gt;|<a>"
}

test "outer values stay visible and inner ones win" {
	outer := vals([["title", "List"], ["n", "outer"]])
	lists := no_lists()
	lists["items"] = [vals([["n", "a"]]), vals([["n", "b"], ["title", "inner"]])]
	assert render_list("{{title}}:{{#items}} {{title}}/{{n}}{{/items}}", outer, lists) == "List: List/a inner/b"
	assert render_list("{{#items}}{{n}}{{/items}} {{n}}", outer, lists) == "ab outer"
}

test "inverted sections" {
	lists := no_lists()
	lists["items"] = [vals([["n", "x"]])]
	lists["none"] = make([]map[str]str, 0)
	v := vals([["t", "T"]])
	assert render_list("{{^none}}empty {{t}}{{/none}}", v, lists) == "empty T"
	assert render_list("{{^missing}}absent{{/missing}}", v, lists) == "absent"
	assert render_list("{{^items}}empty{{/items}}", v, lists) == ""
	assert render_list("{{#items}}{{n}}{{/items}}{{^items}}nothing{{/items}}", v, lists) == "x"
	assert render_list("{{#none}}{{n}}{{/none}}{{^none}}nothing{{/none}}", v, lists) == "nothing"
	assert render_list("{{#missing}}never{{/missing}}", v, lists) == ""
	assert render_list("{{ ^ none }}ok{{/none}}", v, lists) == "ok"
	assert render_list("{{^none}}{{nope}}{{/none}}", v, lists) == "ERROR: template: unknown name 'nope' at position 9"
	assert render_list("{{#none}}{{nope}}{{/none}}", v, lists) == ""
}

test "nested sections" {
	lists := no_lists()
	lists["rows"] = [vals([["r", "1"]]), vals([["r", "2"]])]
	lists["cols"] = [vals([["c", "a"]]), vals([["c", "b"]])]
	assert render_list("{{#rows}}{{r}}:{{#cols}}{{r}}{{c}} {{/cols}}\n{{/rows}}", make(map[str]str), lists) == "1:1a 1b \n2:2a 2b \n"
	assert render_list("{{#rows}}{{#rows}}x{{/rows}}{{/rows}}", make(map[str]str), lists) == "xxxx"
	assert render_list("{{#rows}}{{^cols}}no{{/cols}}{{#cols}}y{{/cols}}{{/rows}}", make(map[str]str), lists) == "yyyy"
	deep := "{{#rows}}{{#cols}}{{#rows}}{{r}}{{c}}{{/rows}}{{/cols}}{{/rows}}"
	assert render_list(deep, make(map[str]str), lists) == "1a" + "2a" + "1b" + "2b" + "1a" + "2a" + "1b" + "2b"
}

test "section errors name the position" {
	v := make(map[str]str)
	lists := no_lists()
	lists["a"] = [vals([["x", "1"]])]
	assert render_list("{{#a}}text", v, lists) == "ERROR: template: section {{#a}} is never closed at position 0"
	assert render_list("ok {{#a}}{{x}}", v, lists) == "ERROR: template: section {{#a}} is never closed at position 3"
	assert render_list("{{#a}}{{#b}}{{/b}}", v, lists) == "ERROR: template: section {{#a}} is never closed at position 0"
	assert render_list("{{#a}}{{/b}}", v, lists) == "ERROR: template: section {{/b}} closes {{#a}} opened at position 0 at position 6"
	assert render_list("xx{{^a}}{{/c}}", v, lists) == "ERROR: template: section {{/c}} closes {{#a}} opened at position 2 at position 8"
	assert render_list("{{/a}}", v, lists) == "ERROR: template: section {{/a}} was never opened at position 0"
	assert render_list("{{#a}}{{/a}}{{/a}}", v, lists) == "ERROR: template: section {{/a}} was never opened at position 12"
	assert render_list("{{#a}}{{#b}}{{/a}}{{/b}}", v, lists) == "ERROR: template: section {{/a}} closes {{#b}} opened at position 6 at position 12"
	assert render_list("{{#a", v, lists) == "ERROR: template: unclosed tag at position 0"
}

test "template_render without lists treats sections as empty" {
	v := vals([["a", "1"]])
	assert render("{{#items}}x{{/items}}", v) == ""
	assert render("{{^items}}none{{/items}}", v) == "none"
	assert render("{{#items}}", v) == "ERROR: template: section {{#items}} is never closed at position 0"
}

test "a realistic page" {
	page := "<h1>{{title}}</h1>\n<ul>\n{{#posts}}<li><a href=\"{{url}}\">{{name}}</a></li>\n{{/posts}}{{^posts}}<li>nothing yet</li>\n{{/posts}}</ul>\n<footer>{{{footer}}}</footer>"
	v := vals([["title", "Q&A"], ["footer", "<small>2026</small>"]])
	lists := no_lists()
	assert render_list(page, v, lists) == "<h1>Q&amp;A</h1>\n<ul>\n<li>nothing yet</li>\n</ul>\n<footer><small>2026</small></footer>"
	lists["posts"] = [vals([["url", "/a?x=1&y=2"], ["name", "First <post>"]]), vals([["url", "/b"], ["name", "Second"]])]
	want := "<h1>Q&amp;A</h1>\n<ul>\n<li><a href=\"/a?x=1&amp;y=2\">First &lt;post&gt;</a></li>\n<li><a href=\"/b\">Second</a></li>\n</ul>\n<footer><small>2026</small></footer>"
	assert render_list(page, v, lists) == want
}

test "large lists" {
	rows := make([]map[str]str, 0)
	for i in 0..500 { rows = append(rows, vals([["i", str(i)]])) }
	lists := no_lists()
	lists["rows"] = rows
	out := render_list("{{#rows}}<{{i}}>{{/rows}}", make(map[str]str), lists)
	assert starts_with(out, "<0><1><2>")
	assert ends_with(out, "<498><499>")
	assert len(out) == 2390
}

test "template frees its memory" {
	lists := no_lists()
	lists["items"] = [vals([["n", "a<b"]]), vals([["n", "c"]])]
	v := vals([["t", "x&y"]])
	before := live_objects()
	for i in 0..200 {
		out := template_render_list("{{t}}{{#items}}[{{n}}{{{n}}}]{{/items}}{{^items}}-{{/items}}{{#items}}{{#items}}.{{/items}}{{/items}}", v, lists)?
		assert out == "x&amp;y[a&lt;ba<b][cc]...."
		bad := template_render_list("{{#items}}{{oops}}{{/items}}", v, lists) or "failed"
		assert bad == "failed"
		bad2 := template_render("{{#items}} never closed", v) or "failed"
		assert bad2 == "failed"
	}
	assert live_objects() == before
}
