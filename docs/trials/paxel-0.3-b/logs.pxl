struct LogLine {
	date str
	level str
	component str
	ms int
}

struct Stat {
	count int
	total int
}

struct Report {
	levels map[str]int
	comps map[str]Stat
	malformed int
}

fn parse_line(line str) !LogLine {
	p := split(trim(line), " ")
	if len(p) != 4 { fail "wrong field count (${len(p)}): ${line}" }
	if p[1] != "INFO" && p[1] != "WARN" && p[1] != "ERROR" { fail "level not INFO/WARN/ERROR: ${p[1]}" }
	ms := parse_int(p[3]) catch e { fail "non-numeric duration: ${p[3]}" }
	return LogLine{date: p[0], level: p[1], component: p[2], ms: ms}
}

fn err_of(line str) str {
	parse_line(line) catch e { return e }
	return ""
}

fn analyze(lines []str) Report {
	r := Report{levels: make(map[str]int), comps: make(map[str]Stat), malformed: 0}
	for line in lines {
		l := parse_line(line) catch e {
			r.malformed += 1
			continue
		}
		r.levels[l.level] = (r.levels[l.level] or 0) + 1
		if !has(r.comps, l.component) { r.comps[l.component] = Stat{count: 0, total: 0} }
		st := r.comps[l.component]
		st.count += 1
		st.total += l.ms
	}
	return r
}

fn avg(st Stat) int {
	return st.total / st.count
}

fn top3(r Report) []str {
	names := keys(r.comps)
	result := make([]str, 0)
	while len(result) < 3 {
		found := false
		best := ""
		for name in names {
			if contains(result, name) { continue }
			if !found || avg(r.comps[name]) > avg(r.comps[best]) || (avg(r.comps[name]) == avg(r.comps[best]) && name < best) {
				best = name
				found = true
			}
		}
		if !found { break }
		append(result, best)
	}
	return result
}

fn main() {
	text := "2026-01-05 INFO db 120
2026-01-05 WARN api 300
2026-01-05 ERROR db 350
2026-01-06 INFO api 80
2026-01-06 INFO cache 5
bad line here
2026-01-06 ERROR api abc
2026-01-07 INFO cache 15"
	r := analyze(split(text, "\n"))
	for lv in ["INFO", "WARN", "ERROR"] { println(lv, r.levels[lv] or 0) }
	names := keys(r.comps)
	sort_strs(names)
	for name in names {
		st := r.comps[name]
		println(name, "count", st.count, "total", st.total, "avg", avg(st))
	}
	println("malformed", r.malformed)
	println("top3", join(top3(r), ", "))
}

test "parse ok" {
	l := parse_line("2026-01-05 ERROR db 350")?
	assert l.ms == 350
	assert l.component == "db"
	assert l.level == "ERROR"
}

test "wrong field count" {
	assert contains(err_of("2026-01-05 INFO db"), "wrong field count")
}

test "non-numeric duration" {
	assert contains(err_of("2026-01-05 INFO db abc"), "non-numeric duration")
}

test "bad level" {
	assert contains(err_of("2026-01-05 DEBUG db 3"), "level not INFO/WARN/ERROR")
}

test "report counts and malformed" {
	r := analyze(["2026-01-05 INFO db 10", "2026-01-05 INFO db 21", "x", "2026-01-05 ERROR api 5"])
	assert r.malformed == 1
	assert r.levels["INFO"] == 2
	assert r.comps["db"].total == 31
	assert avg(r.comps["db"]) == 15
}

test "top3 order with tie broken by name" {
	r := analyze(["2026-01-05 INFO a 10", "2026-01-05 INFO b 30", "2026-01-05 INFO c 10", "2026-01-05 INFO d 50", "2026-01-05 INFO e 30"])
	assert join(top3(r), ",") == "d,b,e"
}

test "top3 with fewer than three components" {
	r := analyze(["2026-01-05 INFO z 7"])
	assert join(top3(r), ",") == "z"
}
