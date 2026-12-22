# std/js

Only for programs built with `lychee build --target wasm`; see [WASM.md](../WASM.md#javascript).

```
js(code str, args []str) str                  runs JavaScript, the body of a function of `a`, the list of texts; returns its result as text
js_on(code str, args []str, f fn(str)) str    the same, and back(text) in the code, now or later, calls f(text)
```
