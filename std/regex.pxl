// Regular expressions without backtracking blowup. import "std/regex"
//
// A pattern is parsed to a tree, compiled to a small program, and run by a Pike style
// simulation: all threads advance together one byte at a time, kept in priority order, so
// the time is at most (text length * program size) and the result is the one a backtracking
// engine would give (leftmost start, greedy and lazy quantifiers and alternation order
// respected). Byte oriented. See docs/MODULES.md for the syntax.

struct Regex {
	pattern str
	ops []int
	xs []int
	ys []int
	classes [][]bool
	groups int
}

struct Match {
	start int
	end int
	text str
	groups []str
}

// Parse tree. Internal.
enum RxNode {
	RxEmpty
	RxChar(int)
	RxAny
	RxSet(int)
	RxBol
	RxEol
	RxCat([]RxNode)
	RxAlt(RxNode, RxNode)
	RxRep(RxNode, int, int, bool)
	RxGroup(RxNode, int)
}

struct RxParse {
	pat str
	at int
	groups int
	classes [][]bool
}

struct RxThreads {
	pcs []int
	caps [][]int
}

struct RxProg {
	ops []int
	xs []int
	ys []int
}

const __RX_CHAR = 1
const __RX_ANY = 2
const __RX_SET = 3
const __RX_SPLIT = 4
const __RX_JMP = 5
const __RX_SAVE = 6
const __RX_BOL = 7
const __RX_EOL = 8
const __RX_MATCH = 9

const __RX_MAX_REPEAT = 1000
const __RX_MAX_PROG = 100000
const __RX_MAX_DEPTH = 200

fn __rx_err(pos int, what str) str {
	return "regex: ${what} at position ${pos}"
}

fn __rx_hexval(c int) int {
	if c >= '0' && c <= '9' { return c - '0' }
	if c >= 'a' && c <= 'f' { return c - 'a' + 10 }
	if c >= 'A' && c <= 'F' { return c - 'A' + 10 }
	return -1
}

fn __rx_is_alnum(c int) bool {
	return (c >= '0' && c <= '9') || (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z')
}

fn __rx_is_word(c int) bool {
	return __rx_is_alnum(c) || c == '_'
}

fn __rx_set_range(set []bool, lo int, hi int) {
	for c in lo..hi + 1 { set[c] = true }
}

// Adds \d \w \s (lower case) or their complements (upper case) to a set. False when e is
// not one of those letters.
fn __rx_set_escape(set []bool, e int) bool {
	lower := e
	if e >= 'A' && e <= 'Z' { lower = e + 32 }
	if lower != 'd' && lower != 'w' && lower != 's' { return false }
	tmp := make([]bool, 256)
	if lower == 'd' {
		__rx_set_range(tmp, '0', '9')
	} else if lower == 'w' {
		__rx_set_range(tmp, '0', '9')
		__rx_set_range(tmp, 'a', 'z')
		__rx_set_range(tmp, 'A', 'Z')
		tmp['_'] = true
	} else {
		tmp[' '] = true
		__rx_set_range(tmp, 9, 13)
	}
	negate := e != lower
	for c in 0..256 {
		if tmp[c] != negate { set[c] = true }
	}
	return true
}

// The byte for \n \t \r \f \v, or -1.
fn __rx_simple_escape(e int) int {
	if e == 'n' { return 10 }
	if e == 't' { return 9 }
	if e == 'r' { return 13 }
	if e == 'f' { return 12 }
	if e == 'v' { return 11 }
	return -1
}

// After "\x": two hex digits. p.at is at the first digit.
fn __rx_hex_escape(p RxParse) !int {
	if p.at + 2 > len(p.pat) { fail __rx_err(p.at, "\\x needs two hex digits") }
	h := __rx_hexval(p.pat[p.at])
	l := __rx_hexval(p.pat[p.at + 1])
	if h < 0 || l < 0 { fail __rx_err(p.at, "\\x needs two hex digits") }
	p.at += 2
	return h * 16 + l
}

fn __rx_new_set(p RxParse, set []bool) RxNode {
	append(p.classes, set)
	return RxSet(len(p.classes) - 1)
}

// One item of a class: returns the byte, or -1 when it was a \d \w \s style escape that
// was added to the set directly. p.at is at the item.
fn __rx_class_item(p RxParse, set []bool) !int {
	c := p.pat[p.at]
	if c != '\\' {
		p.at += 1
		return c
	}
	pos := p.at
	p.at += 1
	if p.at >= len(p.pat) { fail __rx_err(pos, "trailing backslash") }
	e := p.pat[p.at]
	p.at += 1
	if __rx_set_escape(set, e) { return -1 }
	s := __rx_simple_escape(e)
	if s >= 0 { return s }
	if e == 'x' { return __rx_hex_escape(p) }
	if __rx_is_alnum(e) { fail __rx_err(pos, "unknown escape \\${chr(e)}") }
	return e
}

// p.at is just after the '['.
fn __rx_parse_class(p RxParse, open int) !RxNode {
	n := len(p.pat)
	set := make([]bool, 256)
	negate := false
	if p.at < n && p.pat[p.at] == '^' {
		negate = true
		p.at += 1
	}
	first := true
	while true {
		if p.at >= n { fail __rx_err(open, "missing ]") }
		c := p.pat[p.at]
		if c == ']' && !first { break }
		first = false
		lo := __rx_class_item(p, set)?
		if lo < 0 { continue }
		if p.at + 1 < n && p.pat[p.at] == '-' && p.pat[p.at + 1] != ']' {
			dash := p.at
			p.at += 1
			hi := __rx_class_item(p, set)?
			if hi < 0 { fail __rx_err(dash, "bad range") }
			if hi < lo { fail __rx_err(dash, "range out of order") }
			__rx_set_range(set, lo, hi)
		} else {
			set[lo] = true
		}
	}
	p.at += 1
	if negate {
		for c in 0..256 { set[c] = !set[c] }
	}
	return __rx_new_set(p, set)
}

fn __rx_parse_escape(p RxParse) !RxNode {
	pos := p.at
	p.at += 1
	if p.at >= len(p.pat) { fail __rx_err(pos, "trailing backslash") }
	e := p.pat[p.at]
	p.at += 1
	set := make([]bool, 256)
	if __rx_set_escape(set, e) { return __rx_new_set(p, set) }
	s := __rx_simple_escape(e)
	if s >= 0 { return RxChar(s) }
	if e == 'x' { return RxChar(__rx_hex_escape(p)?) }
	if __rx_is_alnum(e) { fail __rx_err(pos, "unknown escape \\${chr(e)}") }
	return RxChar(e)
}

fn __rx_parse_atom(p RxParse, depth int) !RxNode {
	c := p.pat[p.at]
	pos := p.at
	if c == '(' {
		if depth >= __RX_MAX_DEPTH { fail __rx_err(pos, "groups nested too deeply") }
		p.at += 1
		capture := true
		if p.at + 1 < len(p.pat) && p.pat[p.at] == '?' && p.pat[p.at + 1] == ':' {
			capture = false
			p.at += 2
		} else if p.at < len(p.pat) && p.pat[p.at] == '?' {
			fail __rx_err(p.at, "unsupported group syntax")
		}
		idx := 0
		if capture {
			p.groups += 1
			idx = p.groups
		}
		inner := __rx_parse_alt(p, depth + 1)?
		if p.at >= len(p.pat) || p.pat[p.at] != ')' { fail __rx_err(pos, "missing ) for the group opened") }
		p.at += 1
		if capture { return RxGroup(inner, idx) }
		return inner
	}
	if c == '[' {
		p.at += 1
		return __rx_parse_class(p, pos)
	}
	if c == '.' {
		p.at += 1
		return RxAny
	}
	if c == '^' {
		p.at += 1
		return RxBol
	}
	if c == '$' {
		p.at += 1
		return RxEol
	}
	if c == '\\' { return __rx_parse_escape(p) }
	if c == '*' || c == '+' || c == '?' { fail __rx_err(pos, "nothing to repeat") }
	p.at += 1
	return RxChar(c)
}

// At a '{': the counts of {n}, {n,} or {n,m} as [lo, hi, position after the }], hi being
// -1 when open. An empty list when the text is not a quantifier (then '{' is a literal).
fn __rx_brace(p RxParse) []int {
	n := len(p.pat)
	i := p.at + 1
	lo := 0
	digits := 0
	while i < n && p.pat[i] >= '0' && p.pat[i] <= '9' {
		lo = min(lo * 10 + p.pat[i] - '0', 1000000)
		digits += 1
		i += 1
	}
	if digits == 0 || i >= n { return [] }
	hi := lo
	if p.pat[i] == ',' {
		i += 1
		hi = -1
		d2 := 0
		v := 0
		while i < n && p.pat[i] >= '0' && p.pat[i] <= '9' {
			v = min(v * 10 + p.pat[i] - '0', 1000000)
			d2 += 1
			i += 1
		}
		if d2 > 0 { hi = v }
	}
	if i >= n || p.pat[i] != '}' { return [] }
	return [lo, hi, i + 1]
}

fn __rx_repeatable(node RxNode) bool {
	match node {
		RxBol { return false }
		RxEol { return false }
		else { return true }
	}
}

fn __rx_parse_quant(p RxParse, atom RxNode) !RxNode {
	n := len(p.pat)
	if p.at >= n { return atom }
	pos := p.at
	c := p.pat[p.at]
	lo := 0
	hi := -1
	if c == '*' {
		p.at += 1
	} else if c == '+' {
		lo = 1
		p.at += 1
	} else if c == '?' {
		hi = 1
		p.at += 1
	} else if c == '{' {
		b := __rx_brace(p)
		if len(b) == 0 { return atom }
		lo = b[0]
		hi = b[1]
		p.at = b[2]
		if lo > __RX_MAX_REPEAT || hi > __RX_MAX_REPEAT { fail __rx_err(pos, "repeat count too large (limit ${__RX_MAX_REPEAT})") }
		if hi >= 0 && hi < lo { fail __rx_err(pos, "repeat range out of order") }
	} else {
		return atom
	}
	if !__rx_repeatable(atom) { fail __rx_err(pos, "nothing to repeat") }
	greedy := true
	if p.at < n && p.pat[p.at] == '?' {
		greedy = false
		p.at += 1
	}
	if p.at < n && (p.pat[p.at] == '*' || p.pat[p.at] == '+' || p.pat[p.at] == '?') {
		fail __rx_err(p.at, "nothing to repeat")
	}
	return RxRep(atom, lo, hi, greedy)
}

fn __rx_parse_cat(p RxParse, depth int) !RxNode {
	items := make([]RxNode, 0)
	while p.at < len(p.pat) {
		c := p.pat[p.at]
		if c == '|' || c == ')' { break }
		atom := __rx_parse_atom(p, depth)?
		items = append(items, __rx_parse_quant(p, atom)?)
	}
	if len(items) == 0 { return RxEmpty }
	if len(items) == 1 { return items[0] }
	return RxCat(items)
}

fn __rx_parse_alt(p RxParse, depth int) !RxNode {
	left := __rx_parse_cat(p, depth)?
	while p.at < len(p.pat) && p.pat[p.at] == '|' {
		p.at += 1
		right := __rx_parse_cat(p, depth)?
		left = RxAlt(left, right)
	}
	return left
}

fn __rx_add(pr RxProg, op int, x int, y int) int {
	append(pr.ops, op)
	append(pr.xs, x)
	append(pr.ys, y)
	return len(pr.ops) - 1
}

// Points the two branches of the split at `at`: first = the preferred branch.
fn __rx_split_to(pr RxProg, sp int, greedy bool, body int, after int) {
	if greedy {
		pr.xs[sp] = body
		pr.ys[sp] = after
	} else {
		pr.xs[sp] = after
		pr.ys[sp] = body
	}
}

fn __rx_comp(pr RxProg, node RxNode) ! {
	if len(pr.ops) > __RX_MAX_PROG { fail "regex: pattern too large (more than ${__RX_MAX_PROG} instructions) at position 0" }
	match node {
		RxEmpty { }
		RxChar(c) { __rx_add(pr, __RX_CHAR, c, 0) }
		RxAny { __rx_add(pr, __RX_ANY, 0, 0) }
		RxSet(i) { __rx_add(pr, __RX_SET, i, 0) }
		RxBol { __rx_add(pr, __RX_BOL, 0, 0) }
		RxEol { __rx_add(pr, __RX_EOL, 0, 0) }
		RxCat(items) {
			for it in items { __rx_comp(pr, it)? }
		}
		RxAlt(a, b) {
			sp := __rx_add(pr, __RX_SPLIT, 0, 0)
			pr.xs[sp] = len(pr.ops)
			__rx_comp(pr, a)?
			j := __rx_add(pr, __RX_JMP, 0, 0)
			pr.ys[sp] = len(pr.ops)
			__rx_comp(pr, b)?
			pr.xs[j] = len(pr.ops)
		}
		RxGroup(inner, idx) {
			__rx_add(pr, __RX_SAVE, 2 * idx, 0)
			__rx_comp(pr, inner)?
			__rx_add(pr, __RX_SAVE, 2 * idx + 1, 0)
		}
		RxRep(inner, lo, hi, greedy) {
			if hi < 0 && lo >= 1 {
				// x{n,}: n-1 copies, then a loop that runs the body once and may repeat.
				for i in 0..lo - 1 { __rx_comp(pr, inner)? }
				start := len(pr.ops)
				__rx_comp(pr, inner)?
				sp := __rx_add(pr, __RX_SPLIT, 0, 0)
				__rx_split_to(pr, sp, greedy, start, len(pr.ops))
			} else {
				for i in 0..lo { __rx_comp(pr, inner)? }
				if hi < 0 {
					sp := __rx_add(pr, __RX_SPLIT, 0, 0)
					__rx_comp(pr, inner)?
					__rx_add(pr, __RX_JMP, sp, 0)
					__rx_split_to(pr, sp, greedy, sp + 1, len(pr.ops))
				} else {
					splits := make([]int, 0)
					for i in 0..hi - lo {
						append(splits, __rx_add(pr, __RX_SPLIT, 0, 0))
						__rx_comp(pr, inner)?
					}
					end := len(pr.ops)
					for sp in splits { __rx_split_to(pr, sp, greedy, sp + 1, end) }
				}
			}
		}
	}
}

// Compiles a pattern. Errors name the position in the pattern.
fn regex_compile(pattern str) !Regex {
	p := RxParse{pat: pattern, at: 0, groups: 0, classes: make([][]bool, 0)}
	node := __rx_parse_alt(p, 0)?
	if p.at < len(pattern) { fail __rx_err(p.at, "unmatched )") }
	pr := RxProg{ops: make([]int, 0), xs: make([]int, 0), ys: make([]int, 0)}
	__rx_add(pr, __RX_SAVE, 0, 0)
	__rx_comp(pr, node)?
	__rx_add(pr, __RX_SAVE, 1, 0)
	__rx_add(pr, __RX_MATCH, 0, 0)
	return Regex{pattern: pattern, ops: pr.ops, xs: pr.xs, ys: pr.ys, classes: p.classes, groups: p.groups}
}

// Follows the empty moves from `pc0` at text position `pos`, in priority order, and appends
// the threads that wait for a byte (or for the end) to `pcs` with their capture slots.
// `mark[pc] == gen` means pc was already reached at this position, which also stops
// loops of empty iterations.
fn __rx_follow(re Regex, n int, mark []int, gen int, pos int, out RxThreads, pc0 int, cap0 []int) {
	spc := [pc0]
	scap := [cap0]
	while len(spc) > 0 {
		last := len(spc) - 1
		pc := spc[last]
		cap := scap[last]
		remove(spc, last)
		remove(scap, last)
		if mark[pc] == gen { continue }
		mark[pc] = gen
		op := re.ops[pc]
		if op == __RX_JMP {
			append(spc, re.xs[pc])
			append(scap, cap)
		} else if op == __RX_SPLIT {
			append(spc, re.ys[pc])
			append(scap, cap)
			append(spc, re.xs[pc])
			append(scap, cap)
		} else if op == __RX_SAVE {
			c2 := cap[0..len(cap)]
			c2[re.xs[pc]] = pos
			append(spc, pc + 1)
			append(scap, c2)
		} else if op == __RX_BOL {
			if pos == 0 {
				append(spc, pc + 1)
				append(scap, cap)
			}
		} else if op == __RX_EOL {
			if pos == n {
				append(spc, pc + 1)
				append(scap, cap)
			}
		} else {
			append(out.pcs, pc)
			append(out.caps, cap)
		}
	}
}

// The capture slots of the leftmost match starting at or after `from`, or an empty list.
// With `first` set it returns at the first match found, whichever it is.
fn __rx_search(re Regex, text str, from int, first bool) []int {
	n := len(text)
	nslots := 2 * (re.groups + 1)
	mark := make([]int, len(re.ops))
	cur := RxThreads{pcs: make([]int, 0), caps: make([][]int, 0)}
	best := make([]int, 0)
	matched := false
	p := from
	while true {
		if !matched {
			c0 := make([]int, nslots)
			for i in 0..nslots { c0[i] = -1 }
			__rx_follow(re, n, mark, p + 1, p, cur, 0, c0)
		}
		if len(cur.pcs) == 0 && (matched || p >= n) { break }
		next := RxThreads{pcs: make([]int, 0), caps: make([][]int, 0)}
		for i in 0..len(cur.pcs) {
			pc := cur.pcs[i]
			op := re.ops[pc]
			if op == __RX_MATCH {
				best = cur.caps[i]
				matched = true
				break
			}
			if p < n {
				c := text[p]
				ok := false
				if op == __RX_CHAR {
					ok = c == re.xs[pc]
				} else if op == __RX_ANY {
					ok = c != 10
				} else if op == __RX_SET {
					ok = re.classes[re.xs[pc]][c]
				}
				if ok { __rx_follow(re, n, mark, p + 2, p + 1, next, pc + 1, cur.caps[i]) }
			}
		}
		if matched && first { return best }
		if p >= n { break }
		cur = next
		p += 1
	}
	return best
}

fn __rx_to_match(re Regex, text str, caps []int) Match {
	groups := make([]str, 0)
	for g in 1..re.groups + 1 {
		s := caps[2 * g]
		e := caps[2 * g + 1]
		if s >= 0 && e >= s {
			append(groups, text[s..e])
		} else {
			append(groups, "")
		}
	}
	return Match{start: caps[0], end: caps[1], text: text[caps[0]..caps[1]], groups: groups}
}

// True when the pattern matches anywhere in the text.
fn regex_match(re Regex, text str) bool {
	return len(__rx_search(re, text, 0, true)) > 0
}

// The leftmost match, or none. `groups[0]` is group 1; a group that did not take part is "".
fn regex_find(re Regex, text str) ?Match {
	caps := __rx_search(re, text, 0, false)
	if len(caps) == 0 { return none }
	return __rx_to_match(re, text, caps)
}

// All matches that do not overlap, left to right. After an empty match the search moves
// on by one byte.
fn regex_find_all(re Regex, text str) []Match {
	out := make([]Match, 0)
	pos := 0
	while pos <= len(text) {
		caps := __rx_search(re, text, pos, false)
		if len(caps) == 0 { break }
		append(out, __rx_to_match(re, text, caps))
		if caps[1] > caps[0] {
			pos = caps[1]
		} else {
			pos = caps[1] + 1
		}
	}
	return out
}

fn __rx_expand(buf []byte, m Match, repl str) []byte {
	n := len(repl)
	i := 0
	while i < n {
		c := repl[i]
		if c == '$' && i + 1 < n {
			d := repl[i + 1]
			if d >= '0' && d <= '9' {
				g := d - '0'
				if g == 0 {
					buf = push(buf, m.text)
				} else if g <= len(m.groups) {
					buf = push(buf, m.groups[g - 1])
				}
				i += 2
				continue
			}
			if d == '$' {
				append(buf, '$')
				i += 2
				continue
			}
		}
		buf = append(buf, c)
		i += 1
	}
	return buf
}

// Replaces every match. In `replacement`, $0 is the whole match, $1 to $9 are groups
// (nothing when the group does not exist or did not take part) and $$ is a dollar sign.
fn regex_replace(re Regex, text str, replacement str) str {
	buf := make([]byte, 0)
	last := 0
	for m in regex_find_all(re, text) {
		buf = push(buf, text[last..m.start])
		buf = __rx_expand(buf, m, replacement)
		last = m.end
	}
	buf = push(buf, text[last..])
	return str(buf)
}

// The pieces of the text between matches. Empty matches do not split.
fn regex_split(re Regex, text str) []str {
	out := make([]str, 0)
	last := 0
	for m in regex_find_all(re, text) {
		if m.end == m.start { continue }
		append(out, text[last..m.start])
		last = m.end
	}
	append(out, text[last..])
	return out
}
