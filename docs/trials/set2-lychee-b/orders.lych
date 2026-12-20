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

fn ten(sub float) float {
	return sub * 0.9
}

fn fiveoff(sub float) float {
	r := sub - 5.0
	if r < 0.0 { return 0.0 }
	return r
}

fn coupons() map[str]fn(float) float {
	t := make(map[str]fn(float) float)
	t["TEN"] = ten
	t["FIVEOFF"] = fiveoff
	return t
}

fn apply_coupon(name str, sub float) !float {
	t := coupons()
	if !has(t, name) { fail "unknown coupon: ${name}" }
	f := t[name]
	return f(sub)
}

fn need(o Json, key str) !Json {
	v := json_get(o, key)
	if v == none { fail "order lacks field: ${key}" }
	return v or JNull
}

fn as_str(j Json, what str) !str {
	match j {
		JStr(s) { return s }
		else { }
	}
	fail "${what} must be a string"
}

fn as_num(j Json, what str) !float {
	match j {
		JNum(n) { return n }
		else { }
	}
	fail "${what} must be a number"
}

fn as_list(j Json, what str) ![]Json {
	match j {
		JList(xs) { return xs }
		else { }
	}
	fail "${what} must be a list"
}

fn order_of(o Json) !Order {
	customer := as_str(need(o, "customer")?, "customer")?
	items := as_list(need(o, "items")?, "items")?
	sum := 0.0
	for it in items {
		as_str(need(it, "sku")?, "sku")?
		qty := as_num(need(it, "qty")?, "qty")?
		price := as_num(need(it, "price")?, "price")?
		sum += qty * price
	}
	coupon := ""
	if c := json_get(o, "coupon") {
		coupon = as_str(c, "coupon")?
	}
	total := sum
	if coupon != "" {
		total = apply_coupon(coupon, sum)?
	}
	return Order{customer: customer, total: total}
}

fn before(a Summary, b Summary) bool {
	if a.total != b.total { return a.total > b.total }
	return a.customer < b.customer
}

fn summarize(text str) !str {
	doc := json_parse(text) catch e { fail "invalid JSON: ${e}" }
	list := as_list(doc, "input")?
	orders := make([]Order, 0)
	for o in list {
		append(orders, order_of(o)?)
	}
	counts := make(map[str]int)
	totals := make(map[str]float)
	for o in orders {
		counts[o.customer] = (counts[o.customer] or 0) + 1
		totals[o.customer] = (totals[o.customer] or 0.0) + o.total
	}
	rows := make([]Summary, 0)
	for name in keys(counts) {
		append(rows, Summary{customer: name, orders: counts[name], total: totals[name]})
	}
	sort(rows, before)
	out := ""
	for i, r in rows {
		if i > 0 { out += ", " }
		out += "{\"customer\": " + json_quote(r.customer) + ", \"orders\": ${r.orders}, \"total\": ${fmt(r.total, 2)}}"
	}
	return "[" + out + "]"
}

fn error_of(text str) str {
	summarize(text) catch e { return e }
	return "none"
}

fn main() ! {
	sample := "[
{\"customer\": \"ana\", \"items\": [{\"sku\": \"A1\", \"qty\": 2, \"price\": 9.5}], \"coupon\": \"TEN\"},
{\"customer\": \"bia\", \"items\": [{\"sku\": \"B2\", \"qty\": 1, \"price\": 20.0}, {\"sku\": \"C3\", \"qty\": 3, \"price\": 1.5}]},
{\"customer\": \"ana\", \"items\": [{\"sku\": \"A1\", \"qty\": 1, \"price\": 4.0}], \"coupon\": \"FIVEOFF\"},
{\"customer\": \"caio\", \"items\": [{\"sku\": \"D4\", \"qty\": 2, \"price\": 7.25}], \"coupon\": \"FIVEOFF\"}
]"
	println(summarize(sample)?)
}

test "happy path without coupon" {
	assert summarize("[{\"customer\": \"x\", \"items\": [{\"sku\": \"A\", \"qty\": 2, \"price\": 1.5}]}]")? == "[{\"customer\": \"x\", \"orders\": 1, \"total\": 3.00}]"
}

test "coupon TEN" {
	assert summarize("[{\"customer\": \"x\", \"items\": [{\"sku\": \"A\", \"qty\": 1, \"price\": 10.0}], \"coupon\": \"TEN\"}]")? == "[{\"customer\": \"x\", \"orders\": 1, \"total\": 9.00}]"
}

test "coupon FIVEOFF and floor at zero" {
	assert summarize("[{\"customer\": \"x\", \"items\": [{\"sku\": \"A\", \"qty\": 1, \"price\": 20.0}], \"coupon\": \"FIVEOFF\"}, {\"customer\": \"y\", \"items\": [{\"sku\": \"A\", \"qty\": 1, \"price\": 3.0}], \"coupon\": \"FIVEOFF\"}]")? == "[{\"customer\": \"x\", \"orders\": 1, \"total\": 15.00}, {\"customer\": \"y\", \"orders\": 1, \"total\": 0.00}]"
}

test "sorting ties by customer name" {
	assert summarize("[{\"customer\": \"bob\", \"items\": [{\"sku\": \"A\", \"qty\": 1, \"price\": 5.0}]}, {\"customer\": \"amy\", \"items\": [{\"sku\": \"A\", \"qty\": 1, \"price\": 5.0}]}]")? == "[{\"customer\": \"amy\", \"orders\": 1, \"total\": 5.00}, {\"customer\": \"bob\", \"orders\": 1, \"total\": 5.00}]"
}

test "unknown coupon is an error" {
	assert starts_with(error_of("[{\"customer\": \"x\", \"items\": [], \"coupon\": \"NOPE\"}]"), "unknown coupon: NOPE")
}

test "invalid JSON is an error" {
	assert starts_with(error_of("[{"), "invalid JSON")
}

test "missing field is an error" {
	assert error_of("[{\"items\": []}]") == "order lacks field: customer"
}

test "wrong type is an error" {
	assert error_of("[{\"customer\": \"x\", \"items\": [{\"sku\": \"A\", \"qty\": \"2\", \"price\": 1.0}]}]") == "qty must be a number"
}
