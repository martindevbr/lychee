struct Entry {
	date str
	level str
	comp str
	ms int
}

struct Report {
	info int
	warn int
	error int
	bad int
	comps []str
	counts map[str]int
	totals map[str]int
}

fn parse_line(line str) !Entry {
	p := split(trim(line), " ")
	if len(p) != 4 {
		fail "wrong field count (${len(p)}): ${line}"
	}
	if p[1] != "INFO" && p[1] != "WARN" && p[1] != "ERROR" {
		fail "level not INFO/WARN/ERROR: ${p[1]}"
	}
	ms := parse_int(p[3]) catch e {
		fail "duration is not a number: ${p[3]}"
	}
	return Entry{date: p[0], level: p[1], comp: p[2], ms: ms}
}

fn build_report(lines []str) Report {
	r := Report{info: 0, warn: 0, error: 0, bad: 0, comps: make([]str, 0), counts: make(map[str]int), totals: make(map[str]int)}
	for line in lines {
		e := parse_line(line) catch err {
			r.bad += 1
			continue
		}
		if e.level == "INFO" {
			r.info += 1
		} else if e.level == "WARN" {
			r.warn += 1
		} else {
			r.error += 1
		}
		if !has(r.counts, e.comp) {
			r.comps = append(r.comps, e.comp)
		}
		r.counts[e.comp] = r.counts[e.comp] or 0
		r.counts[e.comp] += 1
		r.totals[e.comp] = (r.totals[e.comp] or 0) + e.ms
	}
	return r
}

fn format_report(r Report) str {
	out := "levels: INFO=${r.info} WARN=${r.warn} ERROR=${r.error} skipped=${r.bad}\n"
	for c in r.comps {
		out += "${c}: count=${r.counts[c]} total=${r.totals[c]} avg=${r.totals[c] / r.counts[c]}\n"
	}
	return out
}

fn top3(lines []str) []str {
	r := build_report(lines)
	names := make([]str, 0)
	avgs := make(map[str]int)
	for c in r.comps {
		names = append(names, c)
		avgs[c] = r.totals[c] / r.counts[c]
	}
	for i in 0..len(names) {
		for j in i + 1..len(names) {
			a := names[j]
			b := names[i]
			if avgs[a] > avgs[b] || (avgs[a] == avgs[b] && a < b) {
				names[i] = a
				names[j] = b
			}
		}
	}
	out := make([]str, 0)
	for i in 0..min(3, len(names)) {
		out = append(out, names[i])
	}
	return out
}

fn err_of(line str) str {
	parse_line(line) catch e {
		return e
	}
	return "no error"
}

fn main() {
	sample := [
		"2026-01-05 INFO web 120",
		"2026-01-05 WARN db 350",
		"2026-01-05 ERROR db 500",
		"2026-01-06 INFO api 80",
		"2026-01-06 ERROR api 90",
		"2026-01-06 INFO web 200",
		"2026-01-06 DEBUG web 5",
		"2026-01-07 INFO cache abc",
	]
	print(format_report(build_report(sample)))
	println("top3: ${join(top3(sample), ", ")}")
}

test "parse valid line" {
	e := parse_line("2026-01-05 INFO web 120")?
	assert e.comp == "web" && e.ms == 120 && e.level == "INFO"
}

test "parse wrong field count" {
	assert contains(err_of("2026-01-05 INFO web"), "wrong field count")
}

test "parse non numeric duration" {
	assert contains(err_of("2026-01-05 INFO web abc"), "not a number")
}

test "parse bad level" {
	assert contains(err_of("2026-01-05 DEBUG web 5"), "level not")
}

test "report counts and skips bad lines" {
	r := build_report(["2026-01-05 INFO web 10", "2026-01-05 ERROR web 30", "bad"])
	assert r.info == 1 && r.error == 1 && r.warn == 0 && r.bad == 1
	assert r.counts["web"] == 2 && r.totals["web"] == 40
}

test "top3 ordering with tie by name" {
	lines := [
		"2026-01-01 INFO y 10",
		"2026-01-01 INFO x 10",
		"2026-01-01 INFO z 5",
		"2026-01-01 INFO w 20",
		"2026-01-01 INFO v 1",
	]
	assert top3(lines) == ["w", "x", "y"]
}
