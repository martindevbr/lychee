# std/ui

Interactive pages without JavaScript, for programs built with `lychee build --target wasm`; see [WASM.md](../WASM.md).

```
import "std/ui"

struct State { names []str  name str }

fn view(s State) Html {
	return html("<form onsubmit=${() => add(s)}><input placeholder='Name' bind=${s.name}><button>Add</button></form>
		${when(len(s.names) == 0, html("<p>Nobody yet</p>"))}
		<ul>${map(s.names, n => html("<li key=${n}>${n}</li>"))}</ul>")
}

fn add(s State) {
	append(s.names, s.name)
	s.name = ""
}

fn main() {
	s := State{}
	mount("#app", () => view(s))
}
```

`<div id="app"></div><script src="app.js"></script>` in a page runs it, and `lychee dev` with this file, or with its server, builds it anew and loads the page again after each change ([DEV.md](../DEV.md)). `lychee build --target android` makes an app of it ([ANDROID.md](../ANDROID.md)). A view is a function of the state. After each event, reply and timer every mounted view runs again, and only the values that changed go into the page. So a handler changes the state and nothing else. The elements stay the same ones, with their focus, cursor and scrolling. [examples/ui](../../examples/ui) has a list, a form and a dialog, with their server.

## html

```
html("...") Html                          a piece of a page; the text stands in the call itself
raw_html(text) Html                       HTML from elsewhere, as it is: whoever wrote it can run code in the page
when(cond, value) ?T                      `when(open, "less") or "more"`; the value is worked out only when cond holds
given(optional, x => ...) ?R              what the function makes of a value that is there
html_text(h) str                          a view as text, for tests and servers; this works in native programs too
```

The compiler reads the text: a tag that is not closed, a value in a wrong place and a handler that is no function are errors with their line. What a value may be depends on its place:

| Place | Example | Values |
|---|---|---|
| between tags | `<b>${x}</b>` | text and numbers, which are escaped; `Html`, `[]Html`; optionals of text and these, where `none` shows nothing |
| an attribute | `class=${x}`, `class='row ${x}'` | text, numbers, `?str`; without quotes `none` leaves the attribute out, and a bool says whether it is there: `disabled=${busy}`. `aria-` and `data-` attributes, `draggable`, `contenteditable` and `spellcheck` get `true` or `false` |
| an address | `href=${x}`, `src=${x}` | text; any scheme but http, https, mailto and tel gives `#blocked`. `src`, `srcset` and `poster` also take `data:image/` and `blob:`, but not on `<iframe>` and `<embed>`. The same holds for `action`, `data` of `<object>`, and `values`, `to`, `from`, `by` of an SVG animation. The page looks at the attribute that really gets the value |
| a handler | `onclick=${() => save(s)}`, `oninput=${v => { s.q = v }}` | a function without a parameter, or with one text |
| `bind=${s.name}` | on `input`, `textarea`, `select` | a place of type str, int, float or bool (a checkbox): shows it and writes what is typed back into it. On `type=radio` the button whose `value` is the state is chosen |
| `key=${x.id}` | on the first element | which element of a list this is; without keys, elements that move are made anew and lose what was typed |

- The text for a handler is the value of the field, `"true"` or `""` for a checkbox, for `onsubmit` the fields of the form (`form_decode[T](v)?` of std/json reads them), and for keys the name: `"a"`, `"Enter"`, `"Ctrl+s"`, `"Shift+Tab"`. A form is never sent by the browser, and a link with `onclick` is not followed. `prevent()` in a handler does the same for other events.
- A field with `value=`, `checked=` or `bind=` shows what the view says: a letter that the handler does not take disappears, and a `<select>` keeps its value when its options come later or change. `<select value=''>` always goes back to that option.
- A number that is typed into a field with `bind`, such as `-` or `1.`, stays as it is until the field is left; the state changes when it is a number, and is 0 for an empty field.
- HTML that a browser would rearrange is an error with its repair: an `<a>` directly in a `<table>`, a `<div>` in a `<p>`, a `<form>` in a `<form>`, a `<tr>` without its table inside another tag.
- `autofocus` works each time its element appears.
- Lines and indents between tags count as one space, as in any page. Tags without content may be written `<div/>`.
- An `<svg>` stands in the same `html` as its shapes: a `<path>` alone would be an element of HTML.

## The page

```
mount(selector, view fn() Html)           shows the view in that element, in place of what it held; again starts anew
unmount(selector)                         redraw(): draws now, which is seldom needed
request(method, url, body, f fn(Reply)) int              Reply{ok bool, status int, body str}; without an answer status 0
reply_as[T](reply) !T                                    its JSON; fails with the body when the reply is not ok
request_with(Ask{method: , url: , body: , headers: map, pieces: s => ...}, f) int     pieces gets a stream as it comes
every(ms, f fn()) int   after(ms, f fn()) int            timers
stop(id)                                                 ends a request or a timer; its function is not called
place_now() str   set_place(place)                       the part of the address behind #; views are drawn again when it changes
```

`<a href='#/task/${t.id}'>` with `split(place_now(), "/")` in the view is a site of several pages.

## Beside JavaScript

```
js_call(name, args []str) str             a function of the page, `js_call("app.toast", [text])`; an object comes back as JSON.
                                          The name of a value, without arguments, gives the value
js_ask(name, args, f fn(Reply)) int       the same for one that gives a promise
js_give(name, f fn(str) str)              gives the page a function: `js_give("app.open", id => ...)`, then app.open("7") there
```

A program takes one element of a page and leaves the rest alone, so it can live beside any other code. Functions of the page get texts, and a function given to it gets one: an object arrives as JSON.

Nothing of this uses `eval`: a page needs `script-src 'self' 'wasm-unsafe-eval'` in its Content-Security-Policy, and `require-trusted-types-for 'script'` works (the policy is named `lychee`). `style=${...}` works under `style-src 'self'`; a `style='...'` without a value in it does not.

## What it costs

A program with one button is 55 KB (23 KB compressed), and its loader 31 KB (10 KB), of which 10 KB (4 KB) are for std/ui. That is far more than a small script: for one button on a page, write the script. In Edge, a list of 1,000 rows is compared in 0.9 ms when nothing or one text changed, and made anew in 22 ms. Programs that do not import it are the same bytes as before.

It is not always less code either. A list with a filter, a form and a dialog took 605 tokens in place of 797 of plain JavaScript; a large screen of an editor, already written with JavaScript templates, took 7,950 in place of 7,360, because its JSON needs structs. Choose std/ui for checked types and markup, tests without a browser and quick updates.

For a program whose logic is JavaScript already, or for one call of the browser, there is [std/js](js.md).
