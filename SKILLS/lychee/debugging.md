# Debugging and speed

## A program that stops

Exit code 2 is a runtime error (index, missing key, division by zero, overflow, `assert`), 1 an error that `main` did not handle. Both name the line and the calls that led there:

```lychee
fn total(prices map[str]int, names []str) int {
	sum := 0
	for n in names { sum += prices[n] }
	return sum
}

fn main() {
	prices := make(map[str]int)
	prices["nut"] = 5
	println(total(prices, ["nut", "bolt"]))
}
```

```text
trap: key not found in map at main.lych:3
  at total (main.lych:3)
  at main (main.lych:10)
```

The first line is where it stopped; the cause is usually the value, so go up the calls until you see who made it. The message does not show the key or the index: add `println(names, prices)` before that line. Every value prints itself, structs and maps too. Inside `http_serve` the same trace goes to standard error and the client gets 500.

## A test that fails

`FAIL total: assert failed at main.lych:13: 5 == 6` shows both sides, left as in the source. Check first whether the expected value in the test is the wrong one. `assert (parse_int(s) or 0) == 0` needs the parentheses: `or` binds less tightly than `==`. Tests run in the current directory, so give them files of their own and delete those at the end.

`leaked: N objects` means that values refer to each other in a cycle: keep an index into a list instead of the reference.

A value that changes by itself is shared: assigning a struct, list or map does not copy it. `xs[..]` copies a list, but not the structs in it.

## Speed

- Text built with `s += part` in a loop copies it all each time; 300,000 parts took seconds. Use a buffer, which takes milliseconds: `b := make([]byte, 0)`, `push(b, part)`, at the end `str(b)`. Or `join(parts, "")`.
- `s[i] == 'a'` is free, `s[i..i + 1] == "a"` allocates a string.
- `remove(xs, 0)` moves the whole list: use `std/deque` for a queue and `std/heap` for priorities.
- `sort_by(xs, x => x.key)` is several times faster than `sort` with a comparison.
- `lychee profile main.lych args` names the lines that take the time, `--memory` those that make the objects, `--for 10` stops a server (Windows, Linux x86-64). `lychee build` and `lychee run` make the same code, there is no release mode.
