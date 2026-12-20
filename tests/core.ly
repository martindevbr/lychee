// Language test suite. Run with: lychee test tests/core.ly
import "std/fs"
import "std/http"

const LIMIT = 10
const NAME = "lychee"

struct Point {
	x int
	y int
}

struct Node {
	value int
	next ?Node
}

struct User {
	name str
	tags []str
	home Point
}

fn add(a int, b int) int {
	return a + b
}

fn fact(n int) int {
	if n <= 1 { return 1 }
	return n * fact(n - 1)
}

fn six(a int, b int, c int, d int, e int, f int) int {
	return a + b * 10 + c * 100 + d * 1000 + e * 10000 + f * 100000
}

fn half(n int) !int {
	if n % 2 != 0 { fail "odd: ${n}" }
	return n / 2
}

fn quarter(n int) !int {
	h := half(n)?
	return half(h)?
}

fn check_even(n int) ! {
	if n % 2 != 0 { fail "odd" }
}

fn first_big(xs []int, min_value int) ?Point {
	for i, x in xs {
		if x >= min_value { return Point{x: i, y: x} }
	}
	return none
}

fn sum_list(n ?Node) int {
	total := 0
	var cur ?Node = n
	while true {
		if node := cur {
			total += node.value
			cur = node.next
		} else {
			break
		}
	}
	return total
}

fn classify(n int) str {
	if n < 0 {
		return "neg"
	} else if n == 0 {
		return "zero"
	}
	return "pos"
}

test "arithmetic" {
	assert add(2, 3) == 5
	assert 7 / 2 == 3
	assert 7 % 2 == 1
	assert -7 / 2 == -3
	assert -7 % 2 == -1
	assert 2 + 3 * 4 == 14
	assert (2 + 3) * 4 == 20
	assert 1 << 10 == 1024
	assert 1024 >> 3 == 128
	assert (6 & 3) == 2
	assert (6 | 3) == 7
	assert (6 ^ 3) == 5
	assert 0xFF == 255
	assert 1_000_000 == 1000000
	assert fact(20) == 2432902008176640000
	assert 9223372036854775807 + 1 < 0
	assert six(1, 2, 3, 4, 5, 6) == 654321
}

test "booleans and comparison" {
	assert true && !false
	assert false || true
	assert 1 < 2 && 2 <= 2 && 3 > 2 && 3 >= 3 && 1 != 2
	t := 3 > 2
	assert t == true
	assert int(t) == 1
}

test "strings" {
	s := "hello"
	assert len(s) == 5
	assert s[0] == 'h'
	assert s[1..3] == "el"
	assert s[3..] == "lo"
	assert s[..2] == "he"
	assert s + " world" == "hello world"
	assert s != "hellO"
	n := 42
	assert "n=${n}!" == "n=42!"
	assert "${s} ${n + 1} ${n > 1}" == "hello 43 true"
	assert str(-15) == "-15"
	assert str(0) == "0"
	assert "tab\there" != "tab here"
	assert len("a\nb") == 3
	assert "price: \$5" == "price: " + chr(36) + "5"
	assert "${upper("abc")}${lower("DEF")}" == "ABCdef"
}

test "string library" {
	assert find("hello world", "world") == 6
	assert find("hello", "xyz") == -1
	assert starts_with("lychee", "lyc")
	assert !starts_with("ly", "lyc")
	assert ends_with("lychee", "hee")
	assert trim("  hi \r\n") == "hi"
	assert replace("a-b-c", "-", "+") == "a+b+c"
	parts := split("a,b,,c", ",")
	assert len(parts) == 4
	assert parts[2] == ""
	assert join(parts, "|") == "a|b||c"
	assert parse_int("123")? == 123
	assert parse_int("-9")? == -9
	assert (parse_int("12x") or -1) == -1
	assert (parse_int("") or 7) == 7
	assert min(3, 9) == 3 && max(3, 9) == 9 && abs(-4) == 4
}

test "slices" {
	xs := [10, 20, 30]
	assert len(xs) == 3
	assert xs[1] == 20
	xs[1] = 25
	assert xs[1] == 25
	xs = append(xs, 40)
	assert len(xs) == 4 && xs[3] == 40
	total := 0
	for x in xs { total += x }
	assert total == 105
	ys := xs[1..3]
	assert len(ys) == 2 && ys[0] == 25 && ys[1] == 30
	zs := make([]int, 5)
	assert len(zs) == 5 && zs[4] == 0
	big := make([]int, 0)
	for i in 0..1000 { big = append(big, i * i) }
	assert len(big) == 1000 && big[999] == 998001
	names := ["b", "a"]
	names = append(names, "c")
	assert join(names, "") == "bac"
	flags := make([]bool, 3)
	flags[1] = true
	assert flags[1] && !flags[0]
}

test "bytes" {
	b := make([]byte, 0)
	b = append(b, 'h')
	b = append(b, 105)
	b = push(b, " there")
	assert str(b) == "hi there"
	raw := bytes("abc")
	raw[0] = 'x'
	assert str(raw) == "xbc"
	sum := 0
	for c in "abc" { sum += c }
	assert sum == 294
	assert byte(300) == 44
	assert chr(65) == "A"
}

test "structs" {
	p := Point{x: 1, y: 2}
	p.x += 10
	assert p.x == 11 && p.y == 2
	u := User{name: "ana", tags: ["a", "b"], home: p}
	u.home.y = 9
	assert p.y == 9
	assert len(u.tags) == 2 && u.tags[1] == "b"
	u.tags = append(u.tags, "c")
	assert len(u.tags) == 3
	ps := make([]Point, 0)
	for i in 0..3 { ps = append(ps, Point{x: i, y: i * 2}) }
	assert ps[2].y == 4
}

test "optionals" {
	xs := [1, 5, 9]
	if p := first_big(xs, 4) {
		assert p.x == 1 && p.y == 5
	} else {
		fail "expected a match"
	}
	assert first_big(xs, 100) == none
	assert first_big(xs, 1) != none
	d := first_big(xs, 100) or Point{x: -1, y: -1}
	assert d.x == -1
	var list ?Node = none
	for i in 1..5 { list = Node{value: i, next: list} }
	assert sum_list(list) == 10
	assert sum_list(none) == 0
}

test "errors" {
	assert half(10)? == 5
	assert quarter(20)? == 5
	assert (quarter(10) or -1) == -1
	msg := ""
	half(3) catch e { msg = e }
	assert msg == "odd: 3"
	check_even(4)?
	seen := false
	check_even(5) catch e { seen = true }
	assert seen
	count := 0
	for i in 0..6 {
		v := half(i) catch e { continue }
		count += v
	}
	assert count == 3
}

test "control flow" {
	n := 0
	i := 0
	while true {
		i += 1
		if i > 100 { break }
		if i % 2 == 0 { continue }
		n += i
	}
	assert n == 2500
	assert classify(-3) == "neg" && classify(0) == "zero" && classify(8) == "pos"
	total := 0
	for a in 0..LIMIT {
		for b in 0..LIMIT {
			if b > a { break }
			total += 1
		}
	}
	assert total == 55
	assert NAME == "lychee"
}

test "files" {
	path := "lychee_test_tmp.txt"
	write_file(path, "line one\nline two")?
	assert file_exists(path)
	text := read_file(path)?
	assert len(split(text, "\n")) == 2
	delete_file(path)?
	assert !file_exists(path)
	assert (read_file("does/not/exist.txt") or "none") == "none"
}

test "http helpers" {
	assert url_decode("a%20b+c%2F") == "a b c/"
	assert (query_get("name=ana+maria&age=30", "name") or "") == "ana maria"
	assert query_get("a=1", "b") == none
	assert html_escape("<b>\"x\" & y</b>") == "&lt;b&gt;&quot;x&quot; &amp; y&lt;/b&gt;"
}

test "remove and sort" {
	xs := [5, 3, 9, 1]
	xs = remove(xs, 1)
	assert len(xs) == 3 && xs[0] == 5 && xs[1] == 9 && xs[2] == 1
	xs = remove(xs, 2)
	assert len(xs) == 2 && xs[1] == 9
	nums := [9, -2, 7, 0, 7, 3]
	sort_ints(nums)
	assert nums[0] == -2 && nums[1] == 0 && nums[4] == 7 && nums[5] == 9
	names := ["pear", "apple", "fig", "apples"]
	sort_strs(names)
	assert join(names, ",") == "apple,apples,fig,pear"
	b := bytes("abcd")
	b = remove(b, 0)
	assert str(b) == "bcd"
}

test "string ordering" {
	assert "apple" < "banana"
	assert "apple" < "apples"
	assert "b" > "a" && "a" <= "a" && "a" >= "a"
	assert !("b" < "a")
}

test "catch with a value" {
	a := half(7) catch e { 0 - len(e) }
	assert a == -6
	b := half(8) catch e { -1 }
	assert b == 4
}

test "character literals" {
	assert 'a' == 97 && '\n' == 10 && '\\' == 92 && '\'' == 39 && '\t' == 9
	assert "\\"[0] == 92
	assert len("a\\n") == 3 && len("a\n") == 2
}
