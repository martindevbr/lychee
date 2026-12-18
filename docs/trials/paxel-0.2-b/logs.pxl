// Log line parser and report

struct Entry {
	date str
	level str
	component str
	ms int
}

struct Stat {
	name str
	count int
	total int
}

struct Report {
	info int
	warn int
	err int
	malformed int
	stats []Stat
}

fn parse_line(line str) !Entry {
	parts := split(trim(line), " ")
	if len(parts) != 4 { fail "expected 4 fields, got ${len(parts)}: ${line}" }
	level := parts[1]
	if level != "INFO" && level != "WARN" && level != "ERROR" { fail "unknown level ${level}" }
	ms := parse_int(parts[3]) catch e { fail "duration is not a number: ${parts[3]}" }
	if ms < 0 { fail "negative duration: ${ms}" }
	return Entry{date: parts[0], level: level, component: parts[2], ms: ms}
}

fn find_stat(stats []Stat, name str) int {
	for i in 0..len(stats) {
		if stats[i].name == name { return i }
	}
	return -1
}

fn analyze(lines []str) Report {
	r := Report{info: 0, warn: 0, err: 0, malformed: 0, stats: make([]Stat, 0)}
	for line in lines {
		e := parse_line(line) catch problem {
			r.malformed += 1
			continue
		}
		if e.level == "INFO" { r.info += 1 }
		if e.level == "WARN" { r.warn += 1 }
		if e.level == "ERROR" { r.err += 1 }
		idx := find_stat(r.stats, e.component)
		if idx < 0 {
			r.stats = append(r.stats, Stat{name: e.component, count: 1, total: e.ms})
		} else {
			r.stats[idx].count += 1
			r.stats[idx].total += e.ms
		}
	}
	return r
}

fn format_report(r Report) str {
	out := make([]byte, 0)
	out = push(out, "levels: INFO=${r.info} WARN=${r.warn} ERROR=${r.err}\n")
	out = push(out, "malformed: ${r.malformed}\n")
	for s in r.stats {
		out = push(out, "${s.name}: count=${s.count} total=${s.total} avg=${s.total / s.count}\n")
	}
	return str(out)
}

// true when a ranks before b: higher average first, then name ascending
fn ranks_before(a Stat, b Stat) bool {
	aa := a.total / a.count
	ba := b.total / b.count
	if aa != ba { return aa > ba }
	return a.name < b.name
}

fn top3(r Report) []str {
	rest := make([]Stat, 0)
	for s in r.stats { rest = append(rest, s) }
	out := make([]str, 0)
	for k in 0..3 {
		if len(rest) == 0 { break }
		best := 0
		for i in 0..len(rest) {
			if ranks_before(rest[i], rest[best]) { best = i }
		}
		out = append(out, rest[best].name)
		rest = remove(rest, best)
	}
	return out
}

fn main() {
	lines := [
		"2026-01-05 INFO db 350",
		"2026-01-05 WARN api 120",
		"2026-01-05 ERROR db 500",
		"2026-01-05 INFO cache 10",
		"bad line here",
		"2026-01-06 INFO api 80",
		"2026-01-06 ERROR auth x9",
		"2026-01-06 INFO cache 30",
	]
	r := analyze(lines)
	println(format_report(r))
	println("top: ${top3(r)}")
}

test "parse valid line" {
	e := parse_line("2026-01-05 WARN api 120")?
	assert e.level == "WARN"
	assert e.component == "api"
	assert e.ms == 120
}

test "parse wrong field count" {
	msg := ""
	parse_line("2026-01-05 INFO db") catch e { msg = e }
	assert msg == "expected 4 fields, got 3: 2026-01-05 INFO db"
}

test "parse non-numeric duration" {
	msg := ""
	parse_line("2026-01-05 INFO db abc") catch e { msg = e }
	assert msg == "duration is not a number: abc"
}

test "parse bad level" {
	msg := ""
	parse_line("2026-01-05 DEBUG db 5") catch e { msg = e }
	assert msg == "unknown level DEBUG"
}

test "analyze counts and skips malformed" {
	lines := ["2026-01-05 INFO db 10", "junk", "2026-01-05 ERROR db 30", "2026-01-05 INFO x y"]
	r := analyze(lines)
	assert r.info == 1
	assert r.err == 1
	assert r.warn == 0
	assert r.malformed == 2
	assert len(r.stats) == 1
	assert r.stats[0].total == 40
	assert r.stats[0].count == 2
}

test "top3 ordering and ties" {
	lines := [
		"2026-01-05 INFO db 350",
		"2026-01-05 ERROR db 500",
		"2026-01-05 WARN api 100",
		"2026-01-05 INFO bbb 50",
		"2026-01-05 INFO aaa 50",
		"2026-01-05 INFO cache 20",
	]
	top := top3(analyze(lines))
	assert len(top) == 3
	assert top[0] == "db"
	assert top[1] == "api"
	assert top[2] == "aaa"
}

test "top3 with fewer components" {
	top := top3(analyze(["2026-01-05 INFO db 9"]))
	assert len(top) == 1
	assert top[0] == "db"
}
