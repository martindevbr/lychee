# Debugging and speed

## Messages whose repair is not obvious

An error ends with `fix:`, which is right to apply as written, also for what comes from other languages: `c ? 1 : 2`, `xs + ys`, list comprehensions, methods with a receiver, `#` comments, functions of a module that is not imported. `lychee mcp` applies those that are mechanical. These three have a `fix:` that does not say enough:

| The compiler says | You wrote | Write |
|---|---|---|
| `the name 'Add' is already used` | a variant called like a struct or another variant | another name for one of them |
| `'?' needs a fallible function around it` | `f()?` where the return type has no `!` | `!T`, or `f() or ...` |
| `cannot infer U for 'map'` | `map(xs, x => println(x))` | a loop: `map` needs a value |

## A program that stops

Exit code 2 is a runtime error, 1 an error that `main` did not handle. Both name the line and the calls that led there:

```lychee
fn total(prices map[str]int, names []str) int {
	sum := 0
	for n in names { sum += prices[n] }
	return sum
}

fn main() {
	prices := {"nut": 5}
	println(total(prices, ["nut", "bolt"]))
}
```

```text
trap: key not found in map at main.lych:3
  at total (main.lych:3)
  at main (main.lych:9)
```

The message does not show the key or the index: put `eprintln(names, prices)` before that line. Every value prints itself, structs and maps too. Under `http_serve` the trace goes to standard error and the client gets 500.

## A wrong result

- `FAIL total: assert failed at main.lych:13: 5 == 6` shows both sides, left as in the source. See first whether the expected value of the test is the wrong one.
- A number where a letter should be: `s[i]` is a byte, `chr(s[i])` its text.
- `x or 0 + 5` gives `x` or 5: write `(x or 0) + 5`.
- A value that changes by itself is shared: assigning a struct, list or map does not copy it. `xs[..]` copies a list, but not the structs in it.
- All rows of a grid change together: they are one row, appended n times. `map(make([]int, n), _ => make([]int, m, 0))` has n of them.
- `split(s, " ")` keeps empty pieces, and `split("", ",")` has one, `""`. `parse_int(" 5")` fails: `trim` first.
- `leaked: N objects` in a test means values that refer to each other in a circle: keep an index into a list instead.
- An error that comes and goes, or whose cause is far from its line: `lychee run --record bug.rec main.lych` (also `test`; Linux x86-64, on Windows with `--target linux`), then ask that run without editing anything: `lychee replay bug.rec --why`, `--at 40 x len(xs)`, `--changes 40 xs`, `--lines`. The file holds what the program read.
- Tests run in the current directory: give them files of their own and delete those at the end.

## Speed

- `lychee profile main.lych args` names the lines that take the time, `--memory` those that make objects, `--for 10` stops a server after 10 s (Windows, macOS, Linux x86-64); `--target wasm` names the functions. There is no release mode: `run` and `build` make the same code.
- Text built with `s += part` in a loop is copied each time: `b := make([]byte, 0)`, `push(b, part)`, `str(b)`; or `join(parts, "")`.
- `s[i] == 'a'` is free, `s[i..i + 1] == "a"` makes a text.
- `remove(xs, 0)` moves the whole list: std/deque for a queue, std/heap for priorities.
- `sort_by` with a key is several times faster than `sort` with a comparison.
- `if v := m[k] { }` looks a key up once, `has(m, k)` and `m[k]` twice.
