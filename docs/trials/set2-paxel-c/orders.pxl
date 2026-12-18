import "std/json"

struct Order {
	customer str
	total float
}

struct Summary {
	customer str
	orders int
	total float
}

fn ten(t float) float {
	return t * 0.9
}

fn fiveoff(t float) float {
	if t - 5.0 < 0.0 { return 0.0 }
	return t - 5.0
}

fn coupon_table() map[str]fn(float) float {
	table := make(map[str]fn(float) float)
	table["TEN"] = ten
	table["FIVEOFF"] = fiveoff
	return table
}

fn as_str(j Json, label str) !str {
	match j {
		JStr(s) { return s }
		else { fail "${label} must be a string" }
	}
}

fn as_num(j Json, label str) !float {
	match j {
		JNum(n) { return n }
		else { fail "${label} must be a number" }
	}
}

fn as_list(j Json, label str) ![]Json {
	match j {
		JList(xs) { return xs }
		else { fail "${label} must be a list" }
	}
}

fn as_obj(j Json, label str) !map[str]Json {
	match j {
		JObj(m) { return m }
		else { fail "${label} must be an object" }
	}
}

fn field(m map[str]Json, key str, label str) !Json {
	if !has(m, key) { fail "${label} lacks field ${key}" }
	return m[key]
}

fn read_order(o Json, n int) !Order {
	label := "order ${n}"
	m := as_obj(o, label)?
	customer := as_str(field(m, "customer", label)?, "${label} customer")?
	items := as_list(field(m, "items", label)?, "${label} items")?
	total := 0.0
	for it in items {
		im := as_obj(it, "${label} item")?
		qty := as_num(field(im, "qty", label)?, "${label} qty")?
		price := as_num(field(im, "price", label)?, "${label} price")?
		total += qty * price
	}
	if has(m, "coupon") {
		code := as_str(m["coupon"], "${label} coupon")?
		table := coupon_table()
		if !has(table, code) { fail "${label} has unknown coupon ${code}" }
		f := table[code]
		total = f(total)
	}
	return Order{customer: customer, total: total}
}

fn before(a Summary, b Summary) bool {
	if a.total != b.total { return a.total > b.total }
	return a.customer < b.customer
}

fn summarize(text str) !str {
	doc := json_parse(text) catch e { fail "invalid JSON: ${e}" }
	orders := as_list(doc, "top level")?
	counts := make(map[str]int)
	totals := make(map[str]float)
	for i, o in orders {
		ord := read_order(o, i + 1)?
		counts[ord.customer] = (counts[ord.customer] or 0) + 1
		totals[ord.customer] = (totals[ord.customer] or 0.0) + ord.total
	}
	rows := make([]Summary, 0)
	for name in keys(counts) {
		append(rows, Summary{customer: name, orders: counts[name], total: totals[name]})
	}
	sort(rows, before)
	out := "["
	for i, r in rows {
		if i > 0 { out += ", " }
		out += "{\"customer\": " + json_quote(r.customer) + ", \"orders\": " + str(r.orders) + ", \"total\": " + fmt(r.total, 2) + "}"
	}
	return out + "]"
}

fn err_of(text str) str {
	summarize(text) catch e { return e }
	return ""
}

fn main() ! {
	sample := "[{\"customer\": \"ana\", \"items\": [{\"sku\": \"A1\", \"qty\": 2, \"price\": 9.5}], \"coupon\": \"TEN\"}, {\"customer\": \"bob\", \"items\": [{\"sku\": \"B2\", \"qty\": 1, \"price\": 20.0}]}, {\"customer\": \"ana\", \"items\": [{\"sku\": \"C3\", \"qty\": 3, \"price\": 4.0}], \"coupon\": \"FIVEOFF\"}, {\"customer\": \"cy\", \"items\": [{\"sku\": \"D4\", \"qty\": 4, \"price\": 5.0}]}]"
	println(summarize(sample)?)
}

test "happy path with two customers" {
	t := "[{\"customer\": \"ana\", \"items\": [{\"sku\": \"A1\", \"qty\": 2, \"price\": 9.5}]}, {\"customer\": \"bob\", \"items\": [{\"sku\": \"B\", \"qty\": 1, \"price\": 5.0}, {\"sku\": \"C\", \"qty\": 2, \"price\": 1.5}]}, {\"customer\": \"ana\", \"items\": [{\"sku\": \"A2\", \"qty\": 1, \"price\": 1.0}]}]"
	assert summarize(t)? == "[{\"customer\": \"ana\", \"orders\": 2, \"total\": 20.00}, {\"customer\": \"bob\", \"orders\": 1, \"total\": 8.00}]"
}

test "coupon TEN takes 10 percent" {
	t := "[{\"customer\": \"x\", \"items\": [{\"sku\": \"a\", \"qty\": 1, \"price\": 10.0}], \"coupon\": \"TEN\"}]"
	assert summarize(t)? == "[{\"customer\": \"x\", \"orders\": 1, \"total\": 9.00}]"
}

test "coupon FIVEOFF subtracts 5" {
	t := "[{\"customer\": \"x\", \"items\": [{\"sku\": \"a\", \"qty\": 1, \"price\": 12.0}], \"coupon\": \"FIVEOFF\"}, {\"customer\": \"y\", \"items\": [{\"sku\": \"a\", \"qty\": 1, \"price\": 3.0}], \"coupon\": \"FIVEOFF\"}]"
	assert summarize(t)? == "[{\"customer\": \"x\", \"orders\": 1, \"total\": 7.00}, {\"customer\": \"y\", \"orders\": 1, \"total\": 0.00}]"
}

test "ties sorted by customer name" {
	t := "[{\"customer\": \"zed\", \"items\": [{\"sku\": \"a\", \"qty\": 1, \"price\": 4.0}]}, {\"customer\": \"al\", \"items\": [{\"sku\": \"a\", \"qty\": 1, \"price\": 4.0}]}]"
	assert summarize(t)? == "[{\"customer\": \"al\", \"orders\": 1, \"total\": 4.00}, {\"customer\": \"zed\", \"orders\": 1, \"total\": 4.00}]"
}

test "invalid JSON is an error" {
	assert contains(err_of("[{\"customer\": "), "invalid JSON")
}

test "missing field is an error" {
	assert contains(err_of("[{\"customer\": \"x\"}]"), "lacks field items")
}

test "wrong type is an error" {
	assert contains(err_of("[{\"customer\": 5, \"items\": []}]"), "customer must be a string")
}

test "unknown coupon is an error" {
	assert contains(err_of("[{\"customer\": \"x\", \"items\": [], \"coupon\": \"NOPE\"}]"), "unknown coupon NOPE")
}
