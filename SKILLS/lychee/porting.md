# From Python, Go, Rust or TypeScript

Translate what the program does, not line by line. Take over its tests, or record its output for a few inputs, and compare.

| There | In Lychee |
|---|---|
| `xs[-1]`, `s[:9]`, `xs[::-1]` | `xs[len(xs) - 1]`, `s[..min(9, len(s))]`, `reverse(xs)` in place |
| `[f(x) for x in xs if p(x)]` | `map(filter(xs, x => p(x)), x => f(x))`, or a loop |
| `s.split()` | `filter(split(s, " "), w => w != "")` |
| `ord(c)`, `chr(n)`, digit to number | `int(c)` of a byte, `chr(n)`, `int(c - '0')`; beyond ASCII std/encoding: `code_points(s)`, `from_code_points([n])` |
| `f"{x:.2f}"`, `f"{n:>5}"`, `f"{n:03}"` | `fmt(x, 2)`, `pad_left(str(n), 5)`, `repeat("0", 3 - len(str(n))) + n` |
| `d.get(k, 0)`, `defaultdict(list)`, `Counter` | `d[k] or 0`; `if !has(d, k) { d[k] = [] }`; `d[k] = (d[k] or 0) + 1` |
| `x in xs`, `k in d`, a set | `contains(xs, x)`, `has(d, k)`, a `map[str]bool` |
| `sorted(xs, key=lambda x: (-x.n, x.s))` | `sort_by(xs, x => x.s)`, then `sort_by(xs, x => -x.n)`: sorting is stable. A list as key has one type: `[-x.n, x.id]` |
| `return a, b`; a tuple as a key | a struct; a key `"${x},${y}"` or `y * width + x` |
| `None`, `null`, `undefined`, `Option<T>` | `?T`, `none`, `if v := x { }`, `x or default` |
| `try`, `throw`, `if err != nil`, `Result` | `fn f() !T`, `fail "..."`, `f()?`, `f() catch e { }`. An error is a text; where the caller must tell kinds apart, return an enum |
| `with`, `defer`, `finally` | mostly nothing: files are read and written whole. Else `defer close(h)`, at the end of its block, not of the function; `errdefer` only after an error |
| `-7 // 2`, `-7 % 3` of Python: -4, 2 | `-7 / 2` is -3, `-7 % 3` is -1; `mod(a, m)` of std/math is never negative |
| ints that grow or wrap, `Decimal` | overflow stops the program: std/big, std/decimal; to wrap on purpose `wrapping_mul(a, b)` |
| classes, methods, `impl` | a struct and functions; `x.f(1)` calls `f(x, 1)` |
| interfaces, traits, subclasses | an enum and `match`, or a struct with a field `run fn(int) str` |
| union types, `switch` | `enum E { A, B(int) }`, `match e { A { } B(n) { } }`, `match n { 1 \| 2 { } else { } }` |
| globals, module state | a struct that `main` makes and passes on; `const` for numbers, texts and lists of them |
| closures that change a variable | the variable in a struct or list |
| `async`, `Promise.all`, goroutines, mutexes | calls that wait, `spawn` and channels: [threads.md](threads.md) |
| `range(a, b, 2)`, `..=`, counting down | `while i < b { ... i += 2 }`, `a..b + 1`, `for k in 0..n { i := n - 1 - k }` |
| `&x`, `*x`, `clone()` | nothing: lists, maps and structs are references; `xs[..]` copies a list |
| `[[0] * w for _ in range(h)]` | append a new `make([]int, w, 0)` for each row |
| `argparse`, `clap`, `cobra` | std/args: [cli.md](cli.md) |
| `re`, `requests`, `flask`, `sqlite3` | std/regex, std/http, std/web, std/db |
| `heapq`, `deque` | std/heap, std/deque: `lychee spec heap deque` |

```lychee
struct Handler { name str  run fn(int) str }

fn word_counts(text str) []str {
	n := make(map[str]int)
	for w in filter(split(replace(lower(text), "\n", " "), " "), w => w != "") { n[w] = (n[w] or 0) + 1 }
	words := keys(n)
	sort_strs(words)
	sort_by(words, w => -n[w])
	return map(words, w => "${w}=${n[w]}")
}

test "habits" {
	assert word_counts("b a\nB") == ["b=2", "a=1"]
	h := Handler{name: "double", run: x => str(2 * x)}
	assert h.run(4) == "8"
	grid := make([][]int, 0)
	for y in 0..2 { append(grid, make([]int, 3, 0)) }
	grid[0][1] = 5
	assert grid == [[0, 5, 0], [0, 0, 0]]
	assert -7 / 2 == -3 && -7 % 3 == -1 && int('7' - '0') == 7
	assert repeat("0", 3 - len(str(7))) + 7 == "007"
}
```
