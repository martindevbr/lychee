// The Lychee compiler written in Lychee, so far up to type checking. Run from the
// repository root, which holds the std/ directory (or set LYCHEE_STD to it):
//   lychee run compiler/lyc.ly check <file.ly>    prints ok, or the diagnostics on standard error and exits with 1
//   lychee run compiler/lyc.ly dump <file.ly>     prints the typed tree of the file's own functions

import "load.ly"

// The directory of the standard library: $LYCHEE_STD, or std/ under the current directory.
fn lyc_std() str {
	return env("LYCHEE_STD") or "std"
}

// The diagnostics of `lychee check` for a file, one per line, or "ok".
fn lyc_check_text(path str, mode int) str {
	r := px_load(path, mode, lyc_std())
	lines := make([]str, 0)
	for d in r.diags { append(lines, px_diag_text(d)) }
	if len(r.diags) == 0 {
		out := px_check(r.prog)
		for d in out.diags { append(lines, px_diag_text(d)) }
	}
	if len(lines) == 0 { return "ok" }
	return join(lines, "\n")
}

fn lyc_dump_text(path str) str {
	r := px_load(path, LD_CHECK, lyc_std())
	lines := make([]str, 0)
	for d in r.diags { append(lines, px_diag_text(d)) }
	if len(lines) > 0 { return join(lines, "\n") }
	out := px_check(r.prog)
	for d in out.diags { append(lines, px_diag_text(d)) }
	p := out.prog
	for f in p.funcs {
		if !p.trusted[f.file] { append(lines, px_dump_func(p.types, f)) }
	}
	return join(lines, "\n")
}

// Writes a line to standard error, as `lychee check` does with diagnostics. It calls the
// Windows functions that std/os_windows.ly declares, so lyc is a Windows program.
fn lyc_eprintln(text str) {
	line := "${text}\n"
	written := make([]byte, 8)
	WriteFile(GetStdHandle(-12), line, len(line), written, 0)
}

fn main() {
	a := args()
	if len(a) != 2 || (a[0] != "check" && a[0] != "dump") {
		println("usage: lychee run compiler/lyc.ly check|dump <file.ly>")
		exit(2)
	}
	path := a[1]
	if a[0] == "dump" {
		print(lyc_dump_text(path))
		return
	}
	text := lyc_check_text(path, LD_CHECK)
	if text == "ok" {
		println(text)
	} else {
		lyc_eprintln(text)
		exit(1)
	}
}
