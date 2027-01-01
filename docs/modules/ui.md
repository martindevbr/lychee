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

`<div id="app"></div><script src="app.js"></script>` in a page runs it, and `lychee dev` with this file, or with its server, builds it anew and loads the page again after each change ([DEV.md](../DEV.md)). `lychee build --target android` makes an app of it ([ANDROID.md](../ANDROID.md)), and `--target ios` one for iPhone and iPad ([IOS.md](../IOS.md)). A view is a function of the state. After each event, reply and timer every mounted view runs again, and only the values that changed go into the page. So a handler changes the state and nothing else. The elements stay the same ones, with their focus, cursor and scrolling. [examples/ui](../../examples/ui) has a list, a form and a dialog, with their server.

## html

```
html("...") Html                          a piece of a page; the text stands in the call itself
raw_html(text) Html                       HTML from elsewhere, as it is: whoever wrote it can run code in the page
when(cond, value) ?T                      `when(open, "less") or "more"`, also `when(a, x) or when(b, y)`; the value is worked out only when cond holds
given(optional, x => ...) ?R              what the function makes of a value that is there
html_text(h) str                          a view as text, for tests and servers; this works in native programs too
```

The compiler reads the text: a tag that is not closed, a value in a wrong place and a handler that is no function are errors with their line. What a value may be depends on its place:

| Place | Example | Values |
|---|---|---|
| between tags | `<b>${x}</b>` | text and numbers, which are escaped; a `Dyn` of std/json; `Html`, `[]Html`; optionals of text and these, where `none` shows nothing |
| an attribute | `class=${x}`, `class='row ${x}'` | text, numbers, `?str`; without quotes `none` leaves the attribute out, and a bool says whether it is there: `disabled=${busy}`. `aria-` and `data-` attributes, `draggable`, `contenteditable` and `spellcheck` get `true` or `false` |
| an address | `href=${x}`, `src=${x}` | text; any scheme but http, https, mailto and tel gives `#blocked`. `src`, `srcset` and `poster` also take `data:image/` and `blob:`, but not on `<iframe>` and `<embed>`. The `href` of an `<a>` with `download` before it also takes a file that the page has made, as `data:` with the type `text/plain`, `text/csv`, `application/json` or `application/octet-stream`, which fits all others: the name says what it is. The same holds for `action`, `data` of `<object>`, and `values`, `to`, `from`, `by` of an SVG animation. The page looks at the attribute that really gets the value |
| a handler | `onclick=${() => save(s)}`, `oninput=${v => { s.q = v }}` | a function without a parameter, or with one text |
| `bind=${s.name}` | on `input`, `textarea`, `select` | a place of type str, int, float, `Decimal` or bool (a checkbox), or a field of a `Dyn`, which may be missing: shows it and writes what is typed back into it. On `type=radio` the button whose `value` is the state is chosen |
| `key=${x.id}` | on the first element | which element of a list this is; without keys, elements that move are made anew and lose what was typed |

- The text for a handler is the value of the field, `"true"` or `""` for a checkbox, for `onsubmit` the fields of the form (`form_decode[T](v)?` of std/json reads them), and for keys the name: `"a"`, `"Enter"`, `"Ctrl+s"`, `"Shift+Tab"`. A form is never sent by the browser, and a link with `onclick` is not followed. `prevent()` in a handler does the same for other events.
- A field with `value=`, `checked=` or `bind=` shows what the view says: a letter that the handler does not take disappears, and a `<select>` keeps its value when its options come later or change. `<select value=''>` always goes back to that option.
- A number that is typed into a field with `bind`, such as `-` or `1.`, stays as it is. The state is the number that the text says, and 0 for an empty field and for a text that is no number, `12a`: such a field is invalid, its form is not sent, `onsubmit` does not run, and the browser says why, with the `title` of the field if it has one. Once it is left it has `aria-invalid="true"` for the style. When the program writes the state, `s.price = 0`, such a text goes, also when the value was 0 before.
- A click outside the form still runs its handler, with 0 for a text that is no number. Ask first: `if !ui_valid("#order") { return }` is false while a number field in that element is invalid, marks it and lets the browser say why. A field that is taken out of the page no longer counts, whatever stood in it.
- The options of a `<select>` and the `value` of radio buttons are what the program wrote, never typed text: with a `Decimal`, `7.50` is the option of 7.5, and `1.234` is 1.234 in every language.
- An amount in a `Decimal` place may be typed with a comma or a point, `12,50` or `1.234,56`. Where one sign could be either, as in `1.234`, the `lang` of the page decides. A zero shows the placeholder, if the field has one.
- HTML that a browser would rearrange is an error with its repair: an `<a>` directly in a `<table>`, a `<div>` in a `<p>`, a `<form>` in a `<form>`, a `<tr>` without its table inside another tag.
- `autofocus` works each time its element appears.
- Lines and indents between tags count as one space, as in any page, also in an `html("...")` inside another one. Tags without content may be written `<div/>`.
- An `<svg>` stands in the same `html` as its shapes: a `<path>` alone would be an element of HTML.

## The page

```
mount(selector, view fn() Html)           shows the view in that element, in place of what it held; again starts anew. A handler
                                          that mounts draws at its end, or before its next js_call
unmount(selector)                         redraw(): draws now, which is seldom needed
request(method, url, body, f fn(Reply)) int              Reply{ok bool, status int, body str}; without an answer status 0
reply_as[T](reply) !T                                    its JSON; fails with the body when the reply is not ok
request_with(Ask{method: , url: , body: , headers: map, pieces: s => ...}, f) int     pieces gets a stream as it comes
every(ms, f fn()) int   after(ms, f fn()) int            timers
stop(id)                                                 ends a request or a timer; its function is not called
ui_valid(place) bool                                     whether the number fields in that element hold numbers
place_now() str   set_place(place)                       the part of the address behind #; views are drawn again when it changes
```

`<a href='#/task/${t.id}'>` with `split(place_now(), "/")` in the view is a site of several pages.

Answers of a server need no structs: `s.data = reply_as[Dyn](r) catch e { ... }` gives JSON whose fields are used as they are, `${s.data.user.name}`, and `json_encode({"name": s.name, "tags": s.tags})` makes a body. See `Dyn` in [std/json](../REFERENCE.md).

## Beside JavaScript

```
js_call(name, args []str) str             a function of the page, `js_call("app.toast", [text])`; an object comes back as JSON.
                                          The name of a value, without arguments, gives the value
js_ask(name, args, f fn(Reply)) int       the same for one that gives a promise
js_give(name, f fn(str) str)              gives the page a function: `js_give("app.open", id => ...)`, then app.open("7") there
```

A program takes one element of a page and leaves the rest alone, so it can live beside any other code. Functions of the page get texts, and a function given to it gets one: an object arrives as JSON.

Nothing of this uses `eval`: a page needs `script-src 'self' 'wasm-unsafe-eval'` in its Content-Security-Policy, and `require-trusted-types-for 'script'` works (the policy is named `lychee`). `style=${...}` works under `style-src 'self'`; a `style='...'` without a value in it does not.

## The files

`lychee build --target wasm app.lych` writes three. A visitor loads `app.wasm` and `app.js`; `app.trace.js` has the names and lines of the program and is fetched only after an error, for its report. Serve all three from one directory, compressed.

Several screens belong in one program: each is a view with its own `mount`, or a function given to the page with `js_give("app.vault", ...)`. They share the loader and the library, so a further one costs only its own code.

## What it costs

Compressed with gzip, wasm and loader together:

| | |
|---|---|
| one button | 16 KB |
| a list with filter, form, dialog and server calls | 26 KB; 6 KB of it for `json_decode` into structs, which `Dyn` does without |
| a large screen (6,460 tokens) | 32 KB |
| the list as a further screen of that program | 1.5 KB more |

That is still far more than a small script: for one button on a page, write the script. `lychee map --target wasm app.lych` says which functions take the bytes, and who calls them.

The large screen is the credential vault of an editor, against the JavaScript it has today: 6,960 tokens in place of 7,360 (8.6 KB compressed). In Edge, with 100 entries, a change shows after 7 ms in place of 30, and opening takes 57 in place of 37; with 8 entries it is 2 in place of 8, and 15 in place of 9. So a page made of one such screen loads less with JavaScript, and one that changes often is quicker with std/ui. Choose it for checked markup, tests without a browser and quick updates.

A page is built for few bytes instead of the highest speed: loops are not copied, the search for values that refer to each other happens at once when the heap has doubled above 4 MB (some milliseconds), and JSON is read by the browser, so the words of an error in it are the browser's.

For a program whose logic is JavaScript already, or for one call of the browser, there is [std/js](js.md).
