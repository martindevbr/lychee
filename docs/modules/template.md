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
| Inside a JavaScript string in a `<script>` element | `var s = "{{x}}";` | quotes, `\`, `<`, `>`, `&`, `$`, backquote, `/`, `=`, `;`, `+`, brackets and control bytes become `\xHH`, U+2028 and U+2029 become `\u2028` and `\u2029` |
| JavaScript outside a string | `var n = {{x}};` | the same, inside double quotes, so the value is always a string |
| Event attribute (`onclick`...) | `onclick="go('{{x}}')"` | JavaScript escaping, then every sign as an entity |
| `<style>` element or `style` attribute | `color: {{x}}` | every sign as `\HH ` |
| Unquoted attribute value, or inside a tag | `value={{x}}`, `<div {{x}}>` | every sign as `&#N;`, so a space cannot start another attribute |

The prefixes choose by hand: `url` (the scheme check), `js` (inside a string), `attr` (every sign), `css`, `html` (the text escaping) and `enc` (percent-encoding, for a part of a URL: `href="/find?q={{enc:q}}"`). Text before a colon that is not one of these is part of the name, as before. The same functions are public: `escape_attr(s)`, `escape_js(s)` and `safe_url(s)`.

The reading of the HTML is simple: it follows tags, attribute names, quotes, `<script>` and `<style>` elements, comments, and the strings, comments and regular expressions of scripts, not the whole HTML grammar. Templates whose HTML is balanced, with values in the places above, are escaped right. A value in a place the reader does not know, such as a quote written as `&quot;` in an event attribute, gets the escaping of the nearest place it knows. Templates written before 0.10 give the same output, except where a value stood in a script, a style, an event attribute, an unquoted attribute or at the start of a URL attribute, where it is now safe.

Spaces inside the braces are ignored: `{{ name }}`, `{{ url: name }}`. Inside a section the element's values are searched first, then those of the enclosing sections, then `values`. Sections can be nested and the same list can be used at several levels. A section whose list is missing renders nothing. Inserted values are never searched for tags. There is no way to write a literal `{{`.

The whole template is checked before anything is rendered. A name that is in no scope is found while rendering, so one inside a section that is not rendered is not reported. Errors give the byte position of the tag: `template: unknown name 'x' at position 12`, `unclosed tag`, `empty name`, `bad tag` (a brace inside the name), `section {{/b}} closes {{#a}} opened at position 0`, `section {{/a}} was never opened` and `section {{#a}} is never closed`. A name that stands for a list or a struct cannot be printed: the error says to write a section.
