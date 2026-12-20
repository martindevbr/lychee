struct Entry {
	level str
	component str
	ms int
}

struct Report {
	info int
	warn int
	errors int
	skipped int
	names []str
	counts map[str]int
	totals map[str]int
}

fn parse_line(line str) !Entry {
	parts := split(trim(line), " ")
	if len(parts) != 4 { fail "wrong field count ${len(parts)} in: ${line}" }
	level := parts[1]
	if level != "INFO" && level != "WARN" && level != "ERROR" { fail "unknown level ${level}" }
	ms := parse_int(parts[3]) catch e { fail "duration is not a number: ${parts[3]}" }
	return Entry{level: level, component: parts[2], ms: ms}
}

fn avg(r Report, name str) int {
	return r.totals[name] / r.counts[name]
}

fn build_report(lines []str) Report {
	r := Report{info: 0, warn: 0, errors: 0, skipped: 0, names: make([]str, 0), counts: make(map[str]int), totals: make(map[str]int)}
	for line in lines {
		if trim(line) == "" { continue }
		e := parse_line(line) catch msg {
			r.skipped = r.skipped + 1
			continue
		}
		if e.level == "INFO" {
			r.info = r.info + 1
		} else if e.level == "WARN" {
			r.warn = r.warn + 1
		} else {
			r.errors = r.errors + 1
		}
		if !has(r.counts, e.component) {
			r.names = append(r.names, e.component)
			r.counts[e.component] = 0
			r.totals[e.component] = 0
		}
		r.counts[e.component] = r.counts[e.component] + 1
		r.totals[e.component] = r.totals[e.component] + e.ms
	}
	return r
}

fn format_report(r Report) str {
	out := "levels: INFO=${r.info} WARN=${r.warn} ERROR=${r.errors} skipped=${r.skipped}\n"
	for name in r.names {
		out = out + "${name}: count=${r.counts[name]} total=${r.totals[name]} avg=${avg(r, name)}\n"
	}
	return out
}

fn top3(r Report) []str {
	used := make([]bool, len(r.names))
	out := make([]str, 0)
	for round in 0..3 {
		best := -1
		for i, name in r.names {
			if used[i] { continue }
			if best < 0 {
				best = i
			} else {
				a := avg(r, name)
				b := avg(r, r.names[best])
				if a > b || (a == b && name < r.names[best]) { best = i }
			}
		}
		if best < 0 { break }
		used[best] = true
		out = append(out, r.names[best])
	}
	return out
}

fn err_of(line str) str {
	msg := ""
	parse_line(line) catch e { msg = e }
	return msg
}

fn main() {
	sample := "2026-01-05 ERROR db 350\n2026-01-05 INFO api 20\n2026-01-05 WARN api 40\n2026-01-05 INFO db 110\n2026-01-06 INFO cache 5\nbogus line\n2026-01-06 FATAL api 9\n2026-01-06 ERROR cache x1"
	r := build_report(split(sample, "\n"))
	print(format_report(r))
	println("top3: ${join(top3(r), ", ")}")
}

test "parse valid line" {
	e := parse_line("2026-01-05 WARN api 40")?
	assert e.level == "WARN"
	assert e.component == "api"
	assert e.ms == 40
}

test "parse wrong field count" {
	assert find(err_of("2026-01-05 INFO api"), "field count") >= 0
}

test "parse non-numeric duration" {
	assert find(err_of("2026-01-05 INFO api abc"), "not a number") >= 0
}

test "parse bad level" {
	assert find(err_of("2026-01-05 FATAL api 5"), "unknown level FATAL") >= 0
}

test "parse valid line has no error" {
	assert err_of("2026-01-05 INFO api 5") == ""
}

test "report counts and skips" {
	r := build_report(split("2026-01-05 INFO api 10\n\nbad\n2026-01-05 ERROR db 3", "\n"))
	assert r.info == 1
	assert r.errors == 1
	assert r.warn == 0
	assert r.skipped == 1
	assert r.counts["api"] == 1
	assert r.totals["db"] == 3
}

test "average uses integer division" {
	r := build_report(split("2026-01-05 INFO api 10\n2026-01-05 INFO api 10\n2026-01-05 INFO api 11", "\n"))
	assert avg(r, "api") == 10
}

test "top3 ties by name" {
	r := build_report(split("2026-01-05 INFO b 10\n2026-01-05 INFO a 10\n2026-01-05 INFO c 1\n2026-01-05 INFO d 5", "\n"))
	assert join(top3(r), ",") == "a,b,d"
}
