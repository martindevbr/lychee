// Tests of the type checker written in Lychee. Run from the repository root:
//   lychee test compiler/check_tests.ly
// The expected texts of the erroneous programs (check_cases.ly) are the output of
// `lychee check t.ly` from the Rust compiler, recorded once.

import "std/fs"
import "load.ly"
import "check_cases.ly"

struct CktWalk {
	files []str
}

fn ckt_walk(dir str, w CktWalk) {
	names := list_dir(dir) catch e { return }
	for n in names {
		path := "${dir}/${n}"
		// Listing a file fails, so any other name is tried as a directory.
		if ends_with(n, ".ly") {
			append(w.files, path)
		} else {
			ckt_walk(path, w)
		}
	}
}

// The diagnostics of a loaded program, one per line, or "ok".
fn ckt_text(r PxLoaded) str {
	lines := make([]str, 0)
	for d in r.diags { append(lines, px_diag_text(d)) }
	if len(lines) == 0 {
		for d in px_check(r.prog).diags { append(lines, px_diag_text(d)) }
	}
	if len(lines) == 0 { return "ok" }
	return join(lines, "\n")
}

fn ckt_check_file(path str) str {
	return ckt_text(px_load(path, LD_CHECK, "std"))
}

test "every file that lychee check accepts checks clean" {
	w := CktWalk{files: make([]str, 0)}
	for d in ["examples", "tests", "docs", "compiler"] { ckt_walk(d, w) }
	assert len(w.files) >= 55
	for f in w.files {
		text := ckt_check_file(f)
		if text != "ok" { println("${f}: ${text}") }
		assert text == "ok"
	}
}

test "standard modules checked as user files give the Rust diagnostics" {
	// As a user file a standard module may not use `__` names or globals.
	want := ckt_std_expected()
	assert len(want) >= 14
	for f, text in want {
		got := ckt_check_file(f)
		if got != text { println("${f}:\n${got}") }
		assert got == text
	}
}

test "erroneous programs give the diagnostics of the Rust checker" {
	srcs := ckt_cases()
	want := ckt_expected()
	assert len(srcs) == len(want)
	assert len(srcs) >= 120
	failed := 0
	for k, src in srcs {
		got := ckt_text(px_load_source("t.ly", src, LD_CHECK, "std"))
		if got != want[k] {
			println("case ${k}:\n${src}--- want\n${want[k]}\n--- got\n${got}")
			failed += 1
		}
	}
	assert failed == 0
}

test "every diagnostic code is covered" {
	seen := make(map[str]bool)
	for t in ckt_expected() {
		for line in split(t, "\n") {
			p := split(line, " ")
			if len(p) > 1 { seen[p[1]] = true }
		}
	}
	for c in split("E002 E010 E011 E012 E013 E014 E015 E016 E017 E018 E019 E020 E021 E022 E023 E024 E030 E040 E050", " ") {
		if !has(seen, c) { println("not covered: ${c}") }
		assert has(seen, c)
	}
}

test "the typed tree of a small program" {
	src := "fn main() {\n\txs := [1, 2]\n\tappend(xs, 3)\n\tm := make(map[str]int)\n\tm[\"a\"] = len(xs)\n\tprintln(\"n=\${m[\"a\"] or 0}\", 2.5 * 2)\n}\n"
	r := px_load_source("t.ly", src, LD_CHECK, "std")
	out := px_check(r.prog)
	assert len(out.diags) == 0
	text := ""
	for f in out.prog.funcs {
		if f.name == "main" { text = px_dump_func(out.prog.types, f) }
	}
	want := "fn main()  slots[[]int, map[str]int] assigned[0]\n\tlet xs=$0 (list 1:int 2:int):[]int  @2:2\n\tset $0:[]int (__append8 $0:[]int 3:int):[]int  @3:2\n\tlet m=$1 (__map_new 1:int 0:int):map[str]int  @4:2\n\t(__map_set $1:map[str]int \"a\":str (len $0:[]int):int):nothing  @5:2\n\t(__println (__concat (__concat (__concat \"n=\":str (__itoa (mapor (__map_slot $1:map[str]int \"a\":str):int 0:int):int):str):str \" \":str):str (__ftoa (* 2.5f:float 2f:float):float):str):str):nothing  @6:2\n"
	if text != want { println(text) }
	assert text == want
}

test "checking a large file frees its memory" {
	before := live_objects()
	for k in 0..2 {
		text := ckt_check_file("compiler/parser.ly")
		assert text == "ok"
	}
	assert ckt_text(px_load_source("t.ly", "fn f() int {\n\tx := q\n}\n", LD_CHECK, "std")) != "ok"
	assert live_objects() == before
}

test "speed of checking" {
	t0 := time_ms()
	rounds := 5
	for k in 0..rounds { ckt_check_file("compiler/parser.ly") }
	t1 := time_ms()
	println("check of std/prelude.ly, std/os_windows.ly and compiler/parser.ly with its imports: ${(t1 - t0) / rounds} ms per run")
}
