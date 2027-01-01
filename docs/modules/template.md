# std/template

A small text template engine, meant for HTML.

```
template_render[T](source str, values T) !str        T is a struct, or a map
template_render_list(source, values, lists) !str     the lists in a map of their own: map[str][]map[str]str
```

```
struct Column { name str, cards []Card }
struct Page { title str, error ?str, columns []Column }

html := template_render("<h1>{{title}}</h1>{{#error}}<p>{{error}}</p>{{/error}}
{{#columns}}<h2>{{name}}</h2>{{#cards}}<p>{{title}}</p>{{/cards}}{{^cards}}<p>Empty.</p>{{/cards}}{{/columns}}", page)?
```

The names of a template are the fields of the struct: texts, numbers, bools and optionals, structs, and lists of structs, inside lists as deep as you like. Rows of std/db work too, alone or in a list.

```
{{name}}                 the value, escaped for the place where it stands (below)
{{{name}}}               the value as it is
{{#items}}...{{/items}}  the body once for each element of the list `items`
{{^items}}...{{/items}}  the body when the list is empty or not in `lists`
{{#error}}...{{/error}}  with another value: the body once when it is something, not none, "", false or 0
{{^error}}...{{/error}}  the body when it is nothing
{{.}}                    the element itself, in a list of texts or numbers
{{user.name}}            a field of a field
{{url:name}} {{js:name}} {{attr:name}} {{css:name}} {{enc:name}} {{html:name}}   escaping chosen by hand
```

**Wrong templates.** When the template of a call is a constant, a text in quotes, a `const` or `embed("page.html")`, the compiler reads it: a tag or a section that is not closed is an error with its place, and so is a name that is nowhere in the values when these are a struct without maps, enums or `Json` in it. Any other template is read when the program renders it, and fails there.

**Read once.** Each thread keeps the constants that it has rendered as they were read, and of other templates the last 16 that came at least twice, up to 64 KB each, so rendering does not read them again.

**Escaping by context.** Before rendering, the template's own text is read as HTML to know where each `{{name}}` stands, and the value is escaped for that place:

| Where | Example | Escaping |
|---|---|---|
| Text, quoted attribute value | `<p>{{x}}</p>`, `title="{{x}}"` | `& < > " '` become entities |
| Start of a URL attribute (`href`, `src`, `action`, `formaction`, `poster`, `cite`, `data`, `srcset`...) | `href="{{x}}"` | as text, and a scheme other than http, https, mailto or tel (`javascript:`, `data:`, `vbscript:`) gives `#blocked`; tabs and line breaks inside the scheme do not hide it. A value further on is looked at together with what is there before it, which is nothing when a value or a section gave nothing |
| Inside a JavaScript string in a `<script>` element | `var s = "{{x}}";` | letters, digits, `_`, `.`, `,` and the signs of other languages stay; all else, spaces too, becomes `\u00HH`, which JavaScript and JSON read alike |
| JavaScript outside a string | `var n = {{x}};` | the same, inside double quotes, so the value is always a string |
| Event attribute (`onclick`...) | `onclick="go('{{x}}')"` | JavaScript escaping, then every sign as an entity |
| `<style>` element or `style` attribute | `color: {{x}}` | every sign as `\HH ` |
| Unquoted attribute value, or inside a tag | `value={{x}}`, `<div {{x}}>` | every sign as `&#N;`, so a space cannot start another attribute |

The prefixes choose by hand: `url` (the scheme check), `js` (inside a string), `attr` (every sign), `css`, `html` (the text escaping) and `enc` (percent-encoding, for a part of a URL: `href="/find?q={{enc:q}}"`). Text before a colon that is not one of these is part of the name, as before. The same functions are public: `escape_attr(s)`, `escape_js(s)` and `safe_url(s)`.

The HTML is read by the rules of the standard: tags, attribute names, quotes, comments, entities where they matter, `<script>`, `<style>`, `<textarea>` and the like. In scripts, strings, comments, regular expressions and `${ }` are followed, and nothing depends on that alone: what is written has no sign and no space, so in a wrong place it is a wrong value and never code. A script whose `type` says that it is HTML, such as `text/x-template` or `text/html`, gets every sign as an entity; of any other type, also `text/plain`, it is read as JavaScript, since tools for consent run such scripts later. An attribute value without quotes that turns out empty is written `""`.

A section may be left out or repeated, and the text behind it is read both ways, so `href="{{#mail}}mailto:{{mail}}{{/mail}}{{^mail}}/contact{{/mail}}"` is right: each way has its own scheme. Where a value would stand in a place that is not certain, or where no escaping helps, the template is refused: by the compiler when it is a constant, and when it is rendered otherwise.

| Refused | Write |
|---|---|
| `<{{tag}}>`, `<my-{{x}}>` | the tags, each in a section. `<h{{level}}>` is right, and fails when the level is not 1 to 6 |
| `{{name}}="{{x}}"`, `on{{x}}="{{y}}"` | the name of the attribute. `data-{{name}}="{{x}}"` is right, and so is `{{x}}` alone in a tag |
| `<s{{#a}}cript{{/a}}>`, `<{{{x}}}script>` and a value behind it | `<script>` in one piece |
| `href="{{scheme}}://{{host}}/"`, `"{{base}}:{{port}}"` | the scheme, `https://{{host}}:{{port}}/`, or the whole address as one value |
| `href="javascript:f('{{x}}')"`, `data:text/html,{{x}}`, `data:{{type}};base64,{{x}}` | `onclick="f('{{x}}')"`, and the type in the template: `data:image/png;base64,{{x}}`. `image/`, `audio/`, `video/` and `font/` are right, but `image/svg+xml` not in a frame |
| `src="{{#a}}{{a}}{{/a}}{{^a}}https://host/b.png{{/a}}"` | the part without the value first: `src="{{^a}}https://host/b.png{{/a}}{{#a}}{{a}}{{/a}}"`, or a section around each whole `src="..."` |
| `srcdoc="{{x}}"` | `srcdoc="{{attr:x}}"` when the HTML is your own |
| a value behind `{{#a}}href="{{/a}}{{^a}}title="{{/a}}`, `{{#a}}<!--{{/a}}` or `class={{#a}}"b"{{/a}}` | sections around whole tags, whole attributes, or a part of one value, with the quotes outside |
| an address that begins with an entity for a letter, a space or `:` | the sign itself |

`{{{x}}}` and, but for the name of a tag and a scheme, the prefixes are not refused: what they write is your decision. Two things are looked at when the page is written, since the values behind depend on them: a `{{{x}}}` in the name of a tag may not make it `script`, `style`, `textarea` or another element without tags in it, and behind a `{{{x}}}` that gives an address the scheme `javascript:`, values are `#blocked`.

Spaces inside the braces are ignored: `{{ name }}`, `{{ url: name }}`. Inside a section the element's values are searched first, then those of the enclosing sections, then `values`. Sections can be nested and the same list can be used at several levels. A section whose list is missing renders nothing. Inserted values are never searched for tags. There is no way to write a literal `{{`.

The whole template is checked before anything is rendered. A name that is in no scope is found while rendering, so one inside a section that is not rendered is not reported. Errors give the byte position of the tag: `template: unknown name 'x' at position 12`, `unclosed tag`, `empty name`, `bad tag` (a brace inside the name), `section {{/b}} closes {{#a}} opened at position 0`, `section {{/a}} was never opened` and `section {{#a}} is never closed`. A name that stands for a list or a struct cannot be printed: the error says to write a section.
