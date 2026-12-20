// The loader, following src/main.rs: it reads the main file, the prelude, the operating
// system layer and every import, and combines them into one program with the generated
// entry function. Standard modules are read from the repository's std/ directory.
//
// The files of a program, in order: std/prelude, std/os_windows, the main file, then
// each import when first met (an import is loaded before the rest of the importing
// file), and last "<entry>". The standard files and the entry are trusted: they may use
// the `__` intrinsics and globals.

import "std/fs"
import "check.ly"

const LD_BUILD = 0
const LD_TEST = 1
const LD_CHECK = 2

struct PxLoader {
	prog PxProgram
	// standard modules and imported files already loaded
	seen []str
	// names of the test blocks, in order
	tests []str
	// public names of the standard library loaded so far
	core map[str]bool
	// directory of the standard library files
	std_dir str
	diags []PxDiag
}

struct PxLoaded {
	prog PxProgram
	diags []PxDiag
}

fn ld_std_modules() []str {
	return ["std/http", "std/fs", "std/json", "std/math", "std/time", "std/encoding", "std/hash", "std/csv", "std/regex", "std/template", "std/url"]
}

fn ld_diag(l PxLoader, file str, pos int, code str, msg str, fix str) {
	append(l.diags, PxDiag{file: file, line: px_pos_line(pos), col: px_pos_col(pos), code: code, msg: msg, fix: fix})
}

// Adds one file. False when it, or a file it imports, has errors (then in l.diags).
fn ld_add(l PxLoader, name str, src str, trusted bool, dir str) bool {
	prog := l.prog
	file := len(prog.files)
	append(prog.files, name)
	append(prog.trusted, trusted)
	r := px_parse(src, name)
	append(prog.parses, r)
	if len(r.diags) > 0 {
		l.diags = r.diags
		return false
	}
	has_global := false
	for it in r.unit.items {
		match it.k {
			ItImport(path) {
				pos := px_pos(r.ids.lines[it.id], r.ids.cols[it.id])
				if !ld_import(l, px_unescape(path), name, pos, dir) { return false }
			}
			ItGlobal(n, t) { has_global = true }
			else { }
		}
	}
	if !trusted && has_global {
		ld_diag(l, name, px_pos(1, 1), "E050", "`global` is reserved for the standard library", "pass state through parameters or struct fields")
		return false
	}
	for it in r.unit.items {
		pos := px_pos(r.ids.lines[it.id], r.ids.cols[it.id])
		match it.k {
			ItFn(f) {
				fname := f.name
				if trusted {
					l.core[fname] = true
				} else if has(l.core, fname) {
					// A program may define a function with the name of a library one. Its own
					// code then calls its version; the library keeps calling the original.
					fname = "${fname}'"
				}
				names := make([]str, 0)
				tys := make([]PxType, 0)
				for p in f.params {
					append(names, p.name)
					append(tys, p.ty)
				}
				body := PxBlock{stmts: [], inline: true, open: "", tail: []}
				if b := f.body { body = b }
				sym := f.name
				if f.sym != "" { sym = px_unescape(f.sym) }
				append(prog.funcs, PxPFunc{name: fname, params: names, ptys: tys, ret: f.ret, fallible: f.fallible, body: body, file: file, pos: pos, is_test: false, test_name: "", is_ext: f.is_extern, dll: px_unescape(f.dll), sym: sym})
			}
			ItTest(tname, body) {
				fname := "__test_${len(l.tests)}"
				append(l.tests, px_unescape(tname))
				append(prog.funcs, PxPFunc{name: fname, params: [], ptys: [], ret: TyVoid, fallible: true, body: body, file: file, pos: pos, is_test: true, test_name: px_unescape(tname), is_ext: false, dll: "", sym: ""})
			}
			else { }
		}
	}
	for it in r.unit.items {
		pos := px_pos(r.ids.lines[it.id], r.ids.cols[it.id])
		match it.k {
			ItStruct(sname, ms, tail) {
				names := make([]str, 0)
				tys := make([]PxType, 0)
				for m in ms {
					append(names, m.name)
					append(tys, m.types[0])
				}
				append(prog.structs, PxPStruct{name: sname, fields: names, ftys: tys, file: file, pos: pos})
			}
			else { }
		}
	}
	for it in r.unit.items {
		pos := px_pos(r.ids.lines[it.id], r.ids.cols[it.id])
		match it.k {
			ItEnum(ename, ms, tail) {
				names := make([]str, 0)
				tys := make([][]PxType, 0)
				for m in ms {
					append(names, m.name)
					append(tys, m.types)
				}
				append(prog.enums, PxPEnum{name: ename, variants: names, vtys: tys, file: file, pos: pos})
			}
			else { }
		}
	}
	for it in r.unit.items {
		match it.k {
			ItConst(cname, e) {
				append(prog.const_names, cname)
				append(prog.const_vals, e)
				append(prog.const_files, file)
			}
			else { }
		}
	}
	for it in r.unit.items {
		match it.k {
			ItGlobal(gname, t) {
				append(prog.global_names, gname)
				append(prog.global_tys, t)
			}
			else { }
		}
	}
	return true
}

// The directory part of a path, "" when there is none.
fn ld_dir(path str) str {
	k := len(path) - 1
	while k >= 0 {
		if path[k] == '/' || path[k] == '\\' { return path[..k] }
		k -= 1
	}
	return ""
}

fn ld_absolute(p str) bool {
	if starts_with(p, "/") || starts_with(p, "\\") { return true }
	return len(p) >= 2 && p[1] == ':'
}

// A path without "." and ".." parts, with forward slashes and in lower case, to tell
// whether two import paths name the same file.
fn ld_key(p str) str {
	parts := split(lower(replace(p, "\\", "/")), "/")
	out := make([]str, 0)
	for s in parts {
		if s == "." || (s == "" && len(out) > 0) { continue }
		if s == ".." && len(out) > 0 && out[len(out) - 1] != ".." {
			remove(out, len(out) - 1)
			continue
		}
		append(out, s)
	}
	return join(out, "/")
}

fn ld_import(l PxLoader, path str, from str, pos int, dir str) bool {
	key := path
	while ends_with(key, ".ly") { key = key[..len(key) - 4] }
	mods := ld_std_modules()
	if contains(mods, key) {
		if !contains(l.seen, key) {
			append(l.seen, key)
			src := read_file("${l.std_dir}/${key[4..]}.ly") catch e {
				ld_diag(l, from, pos, "E002", "cannot read the standard module '${key}' from ${l.std_dir}", "run from the repository root")
				return false
			}
			return ld_add(l, key, src, true, "")
		}
		return true
	}
	if starts_with(key, "std/") {
		ld_diag(l, from, pos, "E002", "unknown standard module '${path}'", "available: ${join(mods, ", ")}")
		return false
	}
	// As Rust's Path::join on Windows: a backslash between the directory and the path.
	full := path
	if dir != "" && !ld_absolute(path) { full = "${dir}\\${path}" }
	base := full[len(ld_dir(full))..]
	if find(base, ".") <= 0 { full = "${full}.ly" }
	id := ld_key(full)
	if contains(l.seen, id) { return true }
	append(l.seen, id)
	src := read_file(full) catch e {
		ld_diag(l, from, pos, "E002", "cannot read '${full}'", "import paths are relative to the importing file")
		return false
	}
	return ld_add(l, replace(full, "\\", "/"), src, false, ld_dir(full))
}

fn ld_escape_source(s str) str {
	return replace(replace(replace(replace(s, "\\", "\\\\"), "\"", "\\\""), "$", "\\$"), "\n", " ")
}

// The process entry function as Lychee source; "" with l.diags set on an error.
fn ld_entry(l PxLoader, mode int) str {
	if mode == LD_TEST {
		s := "fn __entry() {\n\t__memcheck = 1\n\tfailed := 0\n"
		for i, name in l.tests { s = "${s}\t__test_${i}() catch e {\n\t\tfailed += 1\n\t\tprintln(\"FAIL ${ld_escape_source(name)}: \${e}\")\n\t}\n" }
		// Objects still alive after every test has returned were never released.
		s = "${s}\tif __live != 0 { println(\"leaked: \${__live} objects\") }\n"
		s = "${s}\tprintln(\"tests: \${${len(l.tests)} - failed} passed, \${failed} failed\")\n"
		return "${s}\tif failed > 0 { exit(1) }\n\texit(0)\n}\n"
	}
	for f in l.prog.funcs {
		if f.name == "main" {
			if len(f.params) > 0 || f.ret != TyVoid {
				ld_diag(l, l.prog.files[f.file], f.pos, "E040", "main takes no parameters and returns nothing", "write `fn main() { ... }` or `fn main() ! { ... }`")
				return ""
			}
			if f.fallible { return "fn __entry() {\n\tmain() catch e {\n\t\t__eprint(\"error: \${e}\\n\")\n\t\texit(1)\n\t}\n\texit(0)\n}\n" }
			return "fn __entry() {\n\tmain()\n\texit(0)\n}\n"
		}
	}
	// A file of functions for other files to import can be checked without a main.
	if mode == LD_CHECK { return "fn __entry() {\n\texit(0)\n}\n" }
	ld_diag(l, l.prog.files[2], px_pos(1, 1), "E040", "missing `fn main()`", "add `fn main() { ... }`, or use `lychee test` to run only the tests")
	return ""
}

// The loader with the prelude and the operating system layer added.
fn ld_start(std_dir str) PxLoader {
	prog := PxProgram{funcs: make([]PxPFunc, 0), structs: make([]PxPStruct, 0), enums: make([]PxPEnum, 0), const_names: make([]str, 0), const_vals: make([]PxExpr, 0), const_files: make([]int, 0), global_names: make([]str, 0), global_tys: make([]PxType, 0), files: make([]str, 0), trusted: make([]bool, 0), parses: make([]PxParsed, 0)}
	l := PxLoader{prog: prog, seen: make([]str, 0), tests: make([]str, 0), core: make(map[str]bool), std_dir: std_dir, diags: make([]PxDiag, 0)}
	for name in ["prelude", "os_windows"] {
		src := read_file("${std_dir}/${name}.ly") catch e {
			ld_diag(l, "std/${name}", px_pos(1, 1), "E002", "cannot read ${std_dir}/${name}.ly", "run from the repository root")
			return l
		}
		if !ld_add(l, "std/${name}", src, true, "") { return l }
	}
	return l
}

// Loads a program for checking or building. std_dir is the directory of the standard
// library sources, normally "std" from the repository root.
fn px_load(path str, mode int, std_dir str) PxLoaded {
	l := ld_start(std_dir)
	prog := l.prog
	if len(l.diags) > 0 { return PxLoaded{prog: prog, diags: l.diags} }
	src := read_file(path) catch e {
		append(prog.files, path)
		msg := "cannot read file: The system cannot find the file specified. (os error 2)"
		if file_exists(path) { msg = "cannot read file: ${e}" }
		ld_diag(l, path, px_pos(1, 1), "E002", msg, "")
		return PxLoaded{prog: prog, diags: l.diags}
	}
	return ld_main(l, path, src, mode)
}

// Loads a program whose main file has the given text, as px_load does.
fn px_load_source(path str, src str, mode int, std_dir str) PxLoaded {
	l := ld_start(std_dir)
	if len(l.diags) > 0 { return PxLoaded{prog: l.prog, diags: l.diags} }
	return ld_main(l, path, src, mode)
}

fn ld_main(l PxLoader, path str, src str, mode int) PxLoaded {
	prog := l.prog
	if !ld_add(l, replace(path, "\\", "/"), src, false, ld_dir(path)) { return PxLoaded{prog: prog, diags: l.diags} }
	entry := ld_entry(l, mode)
	if entry == "" { return PxLoaded{prog: prog, diags: l.diags} }
	if !ld_add(l, "<entry>", entry, true, "") { return PxLoaded{prog: prog, diags: l.diags} }
	return PxLoaded{prog: prog, diags: l.diags}
}
