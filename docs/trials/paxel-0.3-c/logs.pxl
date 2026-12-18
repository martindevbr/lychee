// Log line parser and report: "2026-01-05 ERROR db 350"

const SAMPLE = "2026-01-05 INFO api 120\n2026-01-05 ERROR db 350\n2026-01-05 WARN db 90\n2026-01-06 INFO cache 10\n2026-01-06 ERROR api 500\nbroken line\n2026-01-06 INFO db 40\n2026-01-06 INFO cache x"

struct Entry {
	date str
	level str
	component str
	ms int
}

struct Report {
	bad int
	levels map[str]int
	comp_count map[str]int
	comp_total map[str]int
}

fn parse_line(line str) !Entry {
	f := split(trim(line), " ")
	if len(f) != 4 { fail "wrong field count (want 4): ${line}" }
	if f[1] != "INFO" && f[1] != "WARN" && f[1] != "ERROR" { fail "unknown level ${f[1]}: ${line}" }
	ms := parse_int(f[3]) or -1
	if ms < 0 { fail "bad duration, not a number: ${line}" }
	return Entry{date: f[0], level: f[1], component: f[2], ms: ms}
}

fn err_of(line str) str {
	parse_line(line) catch e { return e }
	return ""
}

fn build_report(lines []str) Report {
	r := Report{bad: 0, levels: make(map[str]int), comp_count: make(map[str]int), comp_total: make(map[str]int)}
	for line in lines {
		e := parse_line(line) catch err {
			r.bad += 1
			continue
		}
		r.levels[e.level] = (r.levels[e.level] or 0) + 1
		r.comp_count[e.component] = (r.comp_count[e.component] or 0) + 1
		r.comp_total[e.component] = (r.comp_total[e.component] or 0) + e.ms
	}
	return r
}

// Top 3 component names by integer average duration, highest first, ties by name ascending.
fn top3(r Report) []str {
	names := keys(r.comp_count)
	sort_strs(names)
	picked := make([]str, 0)
	used := make(map[str]bool)
	for round in 0..3 {
		best := ""
		bestAvg := 0
		for n in names {
			if has(used, n) { continue }
			avg := r.comp_total[n] / r.comp_count[n]
			if best == "" || avg > bestAvg {
				best = n
				bestAvg = avg
			}
		}
		if best == "" { break }
		used[best] = true
		picked = append(picked, best)
	}
	return picked
}

fn main() {
	r := build_report(split(SAMPLE, "\n"))
	println("malformed:", r.bad)
	for lv in ["INFO", "WARN", "ERROR"] {
		println(lv, r.levels[lv] or 0)
	}
	names := keys(r.comp_count)
	sort_strs(names)
	for n in names {
		c := r.comp_count[n]
		t := r.comp_total[n]
		println(n, "count", c, "total", t, "avg", t / c)
	}
	println("top3:", join(top3(r), ", "))
}

test "parse valid line" {
	e := parse_line("2026-01-05 ERROR db 350")?
	assert e.component == "db"
	assert e.level == "ERROR"
	assert e.ms == 350
}

test "wrong field count" {
	assert contains(err_of("2026-01-05 ERROR db"), "field count")
}

test "bad level" {
	assert contains(err_of("2026-01-05 DEBUG db 3"), "unknown level DEBUG")
}

test "non-numeric duration" {
	assert contains(err_of("2026-01-05 INFO db abc"), "bad duration")
}

test "report counts and skips malformed" {
	r := build_report(split(SAMPLE, "\n"))
	assert r.bad == 2
	assert r.levels["ERROR"] == 2
	assert r.comp_count["db"] == 3
	assert r.comp_total["db"] == 480
}

test "average uses integer division" {
	r := build_report(["2026-01-01 INFO x 10", "2026-01-01 INFO x 10", "2026-01-01 INFO x 6"])
	assert r.comp_total["x"] / r.comp_count["x"] == 8
}

test "top3 order and tie break" {
	r := build_report(["d INFO b 10", "d INFO a 10", "d INFO c 5", "d INFO d 1"])
	assert join(top3(r), ",") == "a,b,c"
}

test "top3 on sample" {
	assert join(top3(build_report(split(SAMPLE, "\n"))), ",") == "api,db,cache"
}
