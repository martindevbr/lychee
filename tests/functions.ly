// Functions as values. Run with: lychee test tests/functions.ly

struct User {
	name str
	age int
}

struct Route {
	path str
	handler fn(str) str
}

struct Counter {
	step fn(int) int
	total int
}

fn double(n int) int {
	return n * 2
}

fn square(n int) int {
	return n * n
}

fn apply(f fn(int) int, n int) int {
	return f(n)
}

fn twice(f fn(int) int, n int) int {
	return f(f(n))
}

fn pick(name str) fn(int) int {
	if name == "double" { return double }
	return square
}

fn by_age(a User, b User) bool {
	return a.age < b.age
}

fn by_name_desc(a User, b User) bool {
	return a.name > b.name
}

fn descending(a int, b int) bool {
	return a > b
}

fn shorter(a str, b str) bool {
	return len(a) < len(b)
}

fn hello(who str) str {
	return "hello ${who}"
}

fn shout(text str) str {
	return upper(text) + "!"
}

fn halve(n int) !int {
	if n % 2 != 0 { fail "odd ${n}" }
	return n / 2
}

fn run_checked(f fn(int) !int, n int) str {
	v := f(n) catch e { return "error: ${e}" }
	return "ok ${v}"
}

fn names(users []User) str {
	out := make([]str, 0)
	for u in users { append(out, u.name) }
	return join(out, ",")
}

test "passing and returning functions" {
	assert apply(double, 21) == 42
	assert apply(square, 5) == 25
	assert twice(double, 3) == 12
	f := pick("double")
	assert f(4) == 8
	g := pick("other")
	assert g(4) == 16
	var h fn(int) int = square
	h = double
	assert h(10) == 20
	fs := [double, square, double]
	total := 0
	for fn_value in fs { total += fn_value(3) }
	assert total == 21
	assert f == double && g != double
}

test "functions in structs and maps" {
	routes := [Route{path: "/hi", handler: hello}, Route{path: "/loud", handler: shout}]
	out := make([]str, 0)
	for r in routes { append(out, r.handler("ana")) }
	assert out == ["hello ana", "ANA!"]
	table := make(map[str]fn(str) str)
	table["greet"] = hello
	table["shout"] = shout
	run := table["shout"]
	assert run("x") == "X!"
	c := Counter{step: double, total: 1}
	for i in 0..5 { c.total = c.step(c.total) }
	assert c.total == 32
}

test "fallible function values" {
	assert run_checked(halve, 10) == "ok 5"
	assert run_checked(halve, 7) == "error: odd 7"
	f := halve
	assert f(8)? == 4
	assert (f(9) or -1) == -1
}

test "sort with a function" {
	users := [User{name: "caio", age: 31}, User{name: "ana", age: 25}, User{name: "bia", age: 31}, User{name: "duda", age: 19}]
	sort(users, by_age)
	assert names(users) == "duda,ana,caio,bia"
	sort(users, by_name_desc)
	assert names(users) == "duda,caio,bia,ana"
	nums := [5, 3, 9, 1, 9, 2]
	sort(nums, descending)
	assert nums == [9, 9, 5, 3, 2, 1]
	words := ["ccc", "a", "bb", "dd", "e"]
	sort(words, shorter)
	assert words == ["a", "e", "bb", "dd", "ccc"]
	empty := make([]int, 0)
	sort(empty, descending)
	one := [7]
	sort(one, descending)
	assert one == [7]
}

fn sort_round() {
	xs := make([]int, 0)
	for i in 0..5000 { append(xs, (i * 7919) % 5003) }
	sort(xs, descending)
	for i in 1..len(xs) { assert xs[i - 1] >= xs[i] }
	people := make([]User, 0)
	for i in 0..500 { append(people, User{name: "u${(i * 37) % 500}", age: (i * 13) % 90}) }
	sort(people, by_age)
	for i in 1..len(people) { assert people[i - 1].age <= people[i].age }
}

test "sorting large lists frees its memory" {
	before := live_objects()
	sort_round()
	sort_round()
	assert live_objects() == before
}
