// Formats a Lychee file: lychee run compiler/fmt.ly file.ly
// Prints the canonical source, which also rewrites the accepted foreign forms
// (`let`, `->`, `x.f(a)`, `for cond { }`, `x++`, `nil`, ...) into canonical Lychee.
// On a syntax error it prints the diagnostics and exits with code 1.

import "std/fs"
import "parser.ly"
import "printer.ly"

fn main() {
	a := args()
	if len(a) != 1 {
		println("usage: lychee run compiler/fmt.ly <file.ly>")
		exit(2)
	}
	path := replace(a[0], "\\", "/")
	src := read_file(path) catch e {
		println("${path}:1:1 E002 cannot read file | fix: check the path")
		exit(1)
	}
	r := px_parse(src, path)
	if len(r.diags) > 0 {
		for d in r.diags { println(px_diag_text(d)) }
		exit(1)
	}
	print(px_print(r.unit))
}
