import "std/json"

struct Line {
	sku str
	qty int
	price float
}

struct Order {
	customer str
	lines []Line
	coupon str
}

struct Summary {
	customer str
	orders int
	total float
}

fn ten(sum float) float {
	return sum * 0.9
}

fn five_off(sum float) float {
	if sum > 5.0 { return sum - 5.0 }
	return 0.0
}

fn coupons() map[str]fn(float) float {
	table := make(map[str]fn(float) float)
	table["TEN"] = ten
	table["FIVEOFF"] = five_off
	return table
}

fn field(o Json, key str) !Json {
	if v := json_get(o, key) {
		return v
	}
	fail "order lacks field: ${key}"
}

fn as_str(v Json, what str) !str {
	match v {
		JStr(s) { return s }
		else { fail "${what} must be a string" }
	}
}

fn as_num(v Json, what str) !float {
	match v {
		JNum(n) { return n }
		else { fail "${what} must be a number" }
	}
}

fn as_list(v Json, what str) ![]Json {
	match v {
		JList(xs) { return xs }
		else { fail "${what} must be a list" }
	}
}

fn parse_line(l Json) !Line {
	sv := field(l, "sku")?
	sku := as_str(sv, "sku")?
	qv := field(l, "qty")?
	q := as_num(qv, "qty")?
	pv := field(l, "price")?
	price := as_num(pv, "price")?
	if q < 0.0 || q != float(floor(q)) { fail "qty must be a whole number, got ${q}" }
	return Line{sku: sku, qty: int(q), price: price}
}

fn parse_order(o Json) !Order {
	cv := field(o, "customer")?
	customer := as_str(cv, "customer")?
	iv := field(o, "items")?
	items := as_list(iv, "items")?
	lines := make([]Line, 0)
	for it in items {
		line := parse_line(it)?
		append(lines, line)
	}
	coupon := ""
	if kv := json_get(o, "coupon") {
		coupon = as_str(kv, "coupon")?
	}
	return Order{customer: customer, lines: lines, coupon: coupon}
}

fn order_total(o Order) !float {
	sum := 0.0
	for l in o.lines {
		sum += float(l.qty) * l.price
	}
	if o.coupon == "" {
		return sum
	}
	table := coupons()
	if !has(table, o.coupon) {
		fail "unknown coupon ${o.coupon} in order of ${o.customer}"
	}
	f := table[o.coupon]
	return f(sum)
}

fn by_total(a Summary, b Summary) bool {
	if a.total != b.total {
		return a.total > b.total
	}
	return a.customer < b.customer
}

fn summarize(text str) ![]Summary {
	doc := json_parse(text)?
	orders := as_list(doc, "input")?
	counts := make(map[str]int)
	totals := make(map[str]float)
	for o in orders {
		order := parse_order(o)?
		t := order_total(order)?
		counts[order.customer] = (counts[order.customer] or 0) + 1
		totals[order.customer] = (totals[order.customer] or 0.0) + t
	}
	out := make([]Summary, 0)
	for name in keys(counts) {
		append(out, Summary{customer: name, orders: counts[name], total: totals[name]})
	}
	sort(out, by_total)
	return out
}

fn report_json(text str) !str {
	rows := summarize(text)?
	parts := make([]str, 0)
	for r in rows {
		append(parts, "{\"customer\": ${json_quote(r.customer)}, \"orders\": ${r.orders}, \"total\": ${fmt(r.total, 2)}}")
	}
	return "[" + join(parts, ", ") + "]"
}

fn error_of(text str) str {
	report_json(text) catch e {
		return e
	}
	return ""
}

fn main() ! {
	sample := "[{\"customer\": \"ana\", \"items\": [{\"sku\": \"A1\", \"qty\": 2, \"price\": 9.5}], \"coupon\": \"TEN\"}, {\"customer\": \"bruno\", \"items\": [{\"sku\": \"B2\", \"qty\": 1, \"price\": 20.0}, {\"sku\": \"C3\", \"qty\": 3, \"price\": 1.5}]}, {\"customer\": \"ana\", \"items\": [{\"sku\": \"A1\", \"qty\": 1, \"price\": 4.0}], \"coupon\": \"FIVEOFF\"}, {\"customer\": \"bruno\", \"items\": [{\"sku\": \"D4\", \"qty\": 1, \"price\": 0.5}]}]"
	println(report_json(sample)?)
}

test "happy path" {
	out := report_json("[{\"customer\": \"ana\", \"items\": [{\"sku\": \"A1\", \"qty\": 2, \"price\": 10.0}]}]")?
	assert out == "[{\"customer\": \"ana\", \"orders\": 1, \"total\": 20.00}]"
}

test "ten percent coupon" {
	o := parse_order(json_parse("{\"customer\": \"ana\", \"items\": [{\"sku\": \"A1\", \"qty\": 2, \"price\": 10.0}], \"coupon\": \"TEN\"}")?)?
	assert order_total(o)? == 18.0
}

test "fiveoff coupon never below zero" {
	assert five_off(12.0) == 7.0
	assert five_off(3.0) == 0.0
	o := parse_order(json_parse("{\"customer\": \"ana\", \"items\": [{\"sku\": \"A1\", \"qty\": 1, \"price\": 2.0}], \"coupon\": \"FIVEOFF\"}")?)?
	assert order_total(o)? == 0.0
}

test "sorting ties by customer name" {
	out := report_json("[{\"customer\": \"zoe\", \"items\": [{\"sku\": \"A\", \"qty\": 1, \"price\": 5.0}]}, {\"customer\": \"bob\", \"items\": [{\"sku\": \"A\", \"qty\": 1, \"price\": 5.0}]}, {\"customer\": \"amy\", \"items\": [{\"sku\": \"A\", \"qty\": 2, \"price\": 9.0}]}]")?
	assert out == "[{\"customer\": \"amy\", \"orders\": 1, \"total\": 18.00}, {\"customer\": \"bob\", \"orders\": 1, \"total\": 5.00}, {\"customer\": \"zoe\", \"orders\": 1, \"total\": 5.00}]"
}

test "error invalid json" {
	assert error_of("[{\"customer\": ") != ""
}

test "error missing field" {
	assert contains(error_of("[{\"items\": []}]"), "customer")
}

test "error wrong type" {
	assert contains(error_of("[{\"customer\": \"ana\", \"items\": [{\"sku\": \"A1\", \"qty\": \"two\", \"price\": 1.0}]}]"), "qty must be a number")
}

test "error unknown coupon" {
	assert contains(error_of("[{\"customer\": \"ana\", \"items\": [], \"coupon\": \"NOPE\"}]"), "unknown coupon NOPE")
}
