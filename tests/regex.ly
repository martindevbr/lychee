// std/regex. Run with: lychee test tests/regex.ly
import "std/regex"

fn re(p str) Regex {
	return regex_compile(p) catch e {
		println("BAD PATTERN ${p}: ${e}")
		Regex{pattern: "", ops: [], xs: [], ys: [], classes: [], groups: 0}
	}
}

// The first match, or a match with start -1 when there is none.
fn fm(r Regex, text str) Match {
	return regex_find(r, text) or Match{start: -1, end: -1, text: "", groups: []}
}

fn found(p str, text str) str {
	r := regex_compile(p) catch e { return "BAD PATTERN: ${e}" }
	if m := regex_find(r, text) { return m.text }
	return "<none>"
}

fn groups_of(p str, text str) []str {
	r := regex_compile(p) catch e { return ["BAD PATTERN: ${e}"] }
	if m := regex_find(r, text) { return m.groups }
	return ["<none>"]
}

fn compile_error(p str) str {
	msg := ""
	regex_compile(p) catch e { msg = e }
	return msg
}

fn all_texts(p str, text str) []str {
	out := make([]str, 0)
	r := regex_compile(p) catch e { return ["BAD PATTERN: ${e}"] }
	for m in regex_find_all(r, text) { append(out, m.text) }
	return out
}

fn replaced(p str, text str, repl str) str {
	r := regex_compile(p) catch e { return "BAD PATTERN: ${e}" }
	return regex_replace(r, text, repl)
}

fn pieces(p str, text str) []str {
	r := regex_compile(p) catch e { return ["BAD PATTERN: ${e}"] }
	return regex_split(r, text)
}

test "literals and dot" {
	assert found("abc", "xxabcxx") == "abc"
	assert found("abc", "ab") == "<none>"
	assert found("a.c", "abc") == "abc"
	assert found("a.c", "a\nc") == "<none>"
	assert found("", "abc") == ""
	assert found("a", "") == "<none>"
	assert regex_match(re("needle"), "haystack with a needle inside")
	assert !regex_match(re("needle"), "haystack")
	m := regex_find(re("b+"), "aabbbcc") or Match{start: -1, end: -1, text: "", groups: []}
	assert m.start == 2 && m.end == 5 && m.text == "bbb"
	assert len(m.groups) == 0
}

test "character classes" {
	assert found("[a-c]+", "xxabcabcxx") == "abcabc"
	assert found("[abc]", "xxbxx") == "b"
	assert found("[^a-c]+", "abcxyzabc") == "xyz"
	assert found("[0-9a-f]+", "zz1f3gz") == "1f3"
	assert found("[a-]+", "x-a-a-x") == "-a-a-"
	assert found("[-a]+", "x-a-a-x") == "-a-a-"
	assert found("[]a]+", "x]a]x") == "]a]"
	assert found("[^]a]+", "]ax]") == "x"
	assert found("[\\]]", "a]b") == "]"
	assert found("[\\\\]", "a\\b") == "\\"
	assert found("[\\d_]+", "ab12_3cd") == "12_3"
	assert found("[\\w.]+", "-- a_b.c --") == "a_b.c"
	assert found("[\\s]+", "a \t b") == " \t "
	assert found("[^\\d]+", "12ab34") == "ab"
	assert found("[\\D]+", "12ab34") == "ab"
	assert found("[a-z\\d]+", "ABc1dEF") == "c1d"
	assert found("[^a]", "\n") == "\n"
	assert found("[.]", "a.b") == "."
	assert found("[*+?]+", "a*+?b") == "*+?"
	assert found("[\\n]", "a\nb") == "\n"
	assert found("[\\x41-\\x43]+", "zABCD") == "ABC"
}

test "escapes" {
	assert found("\\d+", "abc 123 def") == "123"
	assert found("\\D+", "123abc456") == "abc"
	assert found("\\w+", "  hello_1 world") == "hello_1"
	assert found("\\W+", "ab, cd") == ", "
	assert found("\\s+", "a \t\n b") == " \t\n "
	assert found("\\S+", "  tok  ") == "tok"
	assert found("a\\nb", "a\nb") == "a\nb"
	assert found("a\\tb", "a\tb") == "a\tb"
	assert found("a\\\\b", "a\\b") == "a\\b"
	assert found("a\\.b", "axb a.b") == "a.b"
	assert found("\\(x\\)", "f(x)") == "(x)"
	assert found("\\[x\\]", "a[x]") == "[x]"
	assert found("\\*\\+\\?", "a*+?") == "*+?"
	assert found("\\^\\$", "a^$") == "^$"
	assert found("\\|", "a|b") == "|"
	assert found("\\{2\\}", "a{2}") == "{2}"
	assert found("\\/", "a/b") == "/"
	assert found("\\x41\\x62", "zAbz") == "Ab"
	assert found("a\\rb", "a\rb") == "a\rb"
}

test "anchors" {
	assert found("^abc", "abcabc") == "abc"
	assert found("^abc", "xabc") == "<none>"
	assert found("abc$", "abcabc") == "abc"
	assert found("abc$", "abcx") == "<none>"
	assert found("^$", "") == ""
	assert found("^$", "a") == "<none>"
	assert found("^a*$", "aaaa") == "aaaa"
	assert found("^a*$", "aaab") == "<none>"
	assert found("^", "abc") == ""
	assert found("$", "abc") == ""
	assert fm(re("$"), "abc").start == 3
	assert found("a|^b", "xb") == "<none>"
	assert found("a|^b", "bx") == "b"
	assert found("(^a|b$)", "xxb") == "b"
	assert found("^abc$", "abc\n") == "<none>"
	assert all_texts("^a", "aaa") == ["a"]
}

test "greedy quantifiers" {
	assert found("a*", "aaab") == "aaa"
	assert found("a+", "baaab") == "aaa"
	assert found("a?", "aaa") == "a"
	assert found("ab*c", "xabbbcx") == "abbbc"
	assert found("ab*c", "xacx") == "ac"
	assert found("ab+c", "xacx") == "<none>"
	assert found("colou?r", "color colour") == "color"
	assert found("<.*>", "<a><b>") == "<a><b>"
	assert found("a{3}", "aaaaa") == "aaa"
	assert found("a{3}", "aa") == "<none>"
	assert found("a{2,}", "aaaaa") == "aaaaa"
	assert found("a{2,}", "a") == "<none>"
	assert found("a{2,3}", "aaaaa") == "aaa"
	assert found("a{0,2}", "aaaaa") == "aa"
	assert found("a{0}b", "aab") == "b"
	assert found("a{1}", "aa") == "a"
	assert found("a{0,}", "aaa") == "aaa"
	assert found("(ab){2}", "ababab") == "abab"
	assert found("(ab){2,}", "abababx") == "ababab"
	assert found("x{2}y{1,2}z", "xxyyz") == "xxyyz"
	assert found("[ab]{2,3}c", "ababc") == "babc"
	assert found("(?:ab)+", "xababab") == "ababab"
}

test "lazy quantifiers" {
	assert found("a*?", "aaa") == ""
	assert found("a+?", "aaa") == "a"
	assert found("a??", "aaa") == ""
	assert found("<.*?>", "<a><b>") == "<a>"
	assert found("<.+?>", "<a><b>") == "<a>"
	assert found("a{2,4}?", "aaaaa") == "aa"
	assert found("a{2,}?", "aaaaa") == "aa"
	assert found("a{2}?", "aaaaa") == "aa"
	assert found("a*?b", "aaab") == "aaab"
	assert found("a+?$", "aaa") == "aaa"
	assert found("(a+?)(a*)", "aaa") == "aaa"
	assert groups_of("(a+?)(a*)", "aaa") == ["a", "aa"]
	assert groups_of("(a+)(a*)", "aaa") == ["aaa", ""]
	assert groups_of("(a*?)(a*)", "aaa") == ["", "aaa"]
	assert groups_of("(a??)(a?)", "a") == ["", "a"]
	assert groups_of("(a?)(a??)", "a") == ["a", ""]
	assert found("\".*?\"", "say \"a\" and \"b\"") == "\"a\""
}

test "alternation order" {
	assert found("a|b", "xb") == "b"
	assert found("cat|dog", "hotdog") == "dog"
	assert found("a|ab", "ab") == "a"
	assert found("ab|a", "ab") == "ab"
	assert found("(a|ab)(c|bcd)", "abcd") == "abcd"
	assert groups_of("(a|ab)(c|bcd)", "abcd") == ["a", "bcd"]
	assert found("a|b|c", "c") == "c"
	assert found("|a", "a") == ""
	assert found("a|", "b") == ""
	assert found("(a|)b", "ab") == "ab"
	assert found("(|a)b", "ab") == "ab"
	assert found("(?:x|y)+z", "xyxz") == "xyxz"
	assert found("a(b|c)*d", "abcbd") == "abcbd"
	assert found("(foo|foobar)$", "foobar") == "foobar"
	assert found("(foo|foobar)", "foobar") == "foo"
	assert found("(x|xx)+$", "xxx") == "xxx"
}

test "leftmost beats longest" {
	assert found("b|abc", "abcb") == "abc"
	assert found("a+|b+", "bbaa") == "bb"
	assert fm(re("a+"), "bbaaa").start == 2
	assert found("x*", "abc") == ""
	assert found("(a|b)*c", "ababc") == "ababc"
	assert found("a*b", "aaac aab") == "aab"
}

test "captures" {
	assert groups_of("(a)(b)(c)", "abc") == ["a", "b", "c"]
	assert groups_of("(a(b)(c))", "abc") == ["abc", "b", "c"]
	assert groups_of("(\\d+)-(\\d+)", "tel 555-1234") == ["555", "1234"]
	assert groups_of("(a)|(b)", "b") == ["", "b"]
	assert groups_of("(a)|(b)", "a") == ["a", ""]
	assert groups_of("(a)?b", "b") == [""]
	assert groups_of("(a)?b", "ab") == ["a"]
	assert groups_of("(?:a)(b)", "ab") == ["b"]
	assert groups_of("(?:(a)|b)+", "ab") == ["a"]
	assert groups_of("(a)*", "aaa") == ["a"]
	assert groups_of("(a|b)*", "abab") == ["b"]
	assert groups_of("(a*)", "") == [""]
	assert groups_of("(\\w+)@(\\w+)\\.com", "mail bob@example.com now") == ["bob", "example"]
	assert groups_of("abc", "abc") == []
	assert groups_of("((a)|b)+", "ab") == ["b", "a"]
	m := fm(re("(\\d+)-(\\d+)"), "tel 555-1234")
	assert m.start == 4 && m.end == 12 && m.text == "555-1234"
}

test "find all" {
	assert all_texts("\\d+", "a1 b22 c333") == ["1", "22", "333"]
	assert all_texts("a", "banana") == ["a", "a", "a"]
	assert all_texts("ana", "banana") == ["ana"]
	assert all_texts("x", "abc") == []
	assert all_texts("a*", "baac") == ["", "aa", "", ""]
	assert all_texts("", "ab") == ["", "", ""]
	assert all_texts("\\w+", "one two  three") == ["one", "two", "three"]
	assert all_texts("[a-z]+@[a-z]+", "x a@b, c@d.") == ["a@b", "c@d"]
	r := re("(\\w)(\\d)")
	ms := regex_find_all(r, "a1 b2 c3")
	assert len(ms) == 3
	assert ms[1].start == 3 && ms[1].end == 5
	assert ms[2].groups == ["c", "3"]
	assert len(regex_find_all(re("a"), "")) == 0
	assert len(regex_find_all(re("a*"), "")) == 1
}

test "replace" {
	assert replaced("a", "banana", "o") == "bonono"
	assert replaced("a", "banana", "") == "bnn"
	assert replaced("x", "banana", "o") == "banana"
	assert replaced("(\\w+) (\\w+)", "hello world", "$2 $1") == "world hello"
	assert replaced("\\d+", "a1b22", "<$0>") == "a<1>b<22>"
	assert replaced("\\d+", "a1b22", "[$1]") == "a[]b[]"
	assert replaced("(a)(b)?", "a ab", "$2$1") == "a ba"
	assert replaced("a", "a", "$$") == "$"
	assert replaced("a", "a", "$") == "$"
	assert replaced("a", "a", "$x") == "$x"
	assert replaced("a", "a", "$9") == ""
	assert replaced("a*", "baac", "-") == "-b--c-"
	assert replaced("", "ab", "-") == "-a-b-"
	assert replaced("^", "ab", ">") == ">ab"
	assert replaced("$", "ab", "<") == "ab<"
	assert replaced("\\s+", "a   b \t c", " ") == "a b c"
	assert replaced("(\\d)(\\d)(\\d)(\\d)(\\d)(\\d)(\\d)(\\d)(\\d)", "123456789", "$9$8$7$6$5$4$3$2$1$0") == "987654321123456789"
	assert replaced("[aeiou]", "education", "*") == "*d*c*t**n"
	assert replaced("b", "abc", "$0$0") == "abbc"
}

test "split" {
	assert pieces(",", "a,b,c") == ["a", "b", "c"]
	assert pieces(",", "a,,c") == ["a", "", "c"]
	assert pieces(",", ",a,") == ["", "a", ""]
	assert pieces(",", "abc") == ["abc"]
	assert pieces(",", "") == [""]
	assert pieces("\\s+", "  a  b c ") == ["", "a", "b", "c", ""]
	assert pieces("\\s*,\\s*", "a , b,c ,d") == ["a", "b", "c", "d"]
	assert pieces("x*", "axxb") == ["a", "b"]
	assert pieces("", "abc") == ["abc"]
	assert pieces("[;,]", "a;b,c") == ["a", "b", "c"]
}

test "pathological patterns finish at once" {
	thirty := repeat("a", 30)
	assert !regex_match(re("(a*)*b"), thirty)
	assert regex_match(re("(a*)*b"), thirty + "b")
	assert !regex_match(re("^(a+)+$"), thirty + "!")
	assert regex_match(re("^(a+)+$"), thirty)
	assert regex_match(re("(a|aa)+$"), thirty)
	assert !regex_match(re("^(a|aa)+$"), thirty + "b")
	assert !regex_match(re("(a|a)*b"), thirty)
	assert !regex_match(re("(x+x+)+y"), repeat("x", 40))
	assert !regex_match(re("(.*a){12}"), repeat("a", 11))
	assert regex_match(re("(.*a){12}"), repeat("a", 12))
	assert found("(a*)*", thirty) == thirty
	assert found("(a|aa)+", thirty) == thirty
	assert !regex_match(re("(a?){30}a{30}b"), thirty)
	big := repeat("ab", 5000)
	assert regex_match(re("^(ab)*$"), big)
	assert !regex_match(re("(?:a|b)*c"), big)
	assert fm(re("(a+)+c"), repeat("a", 2000) + "c").end == 2001
}

test "longer inputs" {
	text := repeat("lorem ipsum dolor sit amet ", 400)
	assert len(regex_find_all(re("\\w+"), text)) == 2000
	assert len(regex_find_all(re("o"), text)) == 1200
	assert len(regex_split(re(" "), text)) == 2001
	out := regex_replace(re("m+"), text, "M")
	assert starts_with(out, "loreM ipsuM dolor sit aMet ")
}

test "compile errors name the position" {
	assert compile_error("abc(") == "regex: missing ) for the group opened at position 3"
	assert compile_error("a(b") == "regex: missing ) for the group opened at position 1"
	assert compile_error("(a(b)") == "regex: missing ) for the group opened at position 0"
	assert compile_error("abc)") == "regex: unmatched ) at position 3"
	assert compile_error(")") == "regex: unmatched ) at position 0"
	assert compile_error("*a") == "regex: nothing to repeat at position 0"
	assert compile_error("a|*") == "regex: nothing to repeat at position 2"
	assert compile_error("+") == "regex: nothing to repeat at position 0"
	assert compile_error("a**") == "regex: nothing to repeat at position 2"
	assert compile_error("a+*") == "regex: nothing to repeat at position 2"
	assert compile_error("a*??") == "regex: nothing to repeat at position 3"
	assert compile_error("(?=a)") == "regex: unsupported group syntax at position 1"
	assert compile_error("^*") == "regex: nothing to repeat at position 1"
	assert compile_error("$+") == "regex: nothing to repeat at position 1"
	assert compile_error("[abc") == "regex: missing ] at position 0"
	assert compile_error("x[") == "regex: missing ] at position 1"
	assert compile_error("[^") == "regex: missing ] at position 0"
	assert compile_error("[]") == "regex: missing ] at position 0"
	assert compile_error("[z-a]") == "regex: range out of order at position 2"
	assert compile_error("[a-\\d]") == "regex: bad range at position 2"
	assert compile_error("ab\\") == "regex: trailing backslash at position 2"
	assert compile_error("[a\\") == "regex: trailing backslash at position 2"
	assert compile_error("a\\q") == "regex: unknown escape \\q at position 1"
	assert compile_error("[\\q]") == "regex: unknown escape \\q at position 1"
	assert compile_error("\\1") == "regex: unknown escape \\1 at position 0"
	assert compile_error("\\x4") == "regex: \\x needs two hex digits at position 2"
	assert compile_error("\\xZZ") == "regex: \\x needs two hex digits at position 2"
	assert compile_error("a{3,2}") == "regex: repeat range out of order at position 1"
	assert compile_error("a{1001}") == "regex: repeat count too large (limit 1000) at position 1"
	assert compile_error("a{1,5000}") == "regex: repeat count too large (limit 1000) at position 1"
	assert compile_error("a{99999999999999999999}") == "regex: repeat count too large (limit 1000) at position 1"
	assert compile_error("abc") == ""
	assert compile_error("") == ""
}

test "braces that are not quantifiers are literals" {
	assert found("a{", "a{") == "a{"
	assert found("a{x}", "a{x}") == "a{x}"
	assert found("a{,3}", "a{,3}") == "a{,3}"
	assert found("a{1", "a{1") == "a{1"
	assert found("}", "a}") == "}"
	assert found("a{2}}", "aa}") == "aa}"
}

test "nesting and program size limits" {
	deep := repeat("(", 300) + "a" + repeat(")", 300)
	assert starts_with(compile_error(deep), "regex: groups nested too deeply at position 200")
	ok := repeat("(", 100) + "a" + repeat(")", 100)
	assert regex_match(re(ok), "a")
	assert starts_with(compile_error("((a{1000}){1000}){1000}"), "regex: pattern too large")
	assert starts_with(compile_error("(((a{100}){100}){100})"), "regex: pattern too large")
	assert regex_match(re("^a{1000}$"), repeat("a", 1000))
	assert !regex_match(re("^a{1000}$"), repeat("a", 999))
	assert regex_match(re("(?:a{10}){10}"), repeat("a", 100))
}

test "bytes and non-ASCII text" {
	assert found("é+", "caféé!") == "é"
	assert found("(é)+", "caféé!") == "éé"
	assert found("caf.", "café") == "caf" + chr(195)
	assert found("[a-z]+", "añb") == "a"
	assert found("\\w+", "año") == "a"
	assert replaced("é", "été", "e") == "ete"
	assert found("a\\x00b", "a\0b") == "a\0b"
	assert found("[\\x80-\\xff]+", "ab" + chr(195) + chr(169) + "cd") == chr(195) + chr(169)
}

test "a compiled pattern can be reused" {
	r := re("(\\d+)")
	assert groups_of("(\\d+)", "x7") == ["7"]
	for i in 0..20 {
		m := fm(r, "n=${i * 7}!")
		assert m.text == str(i * 7)
	}
	assert regex_match(r, "9")
	assert !regex_match(r, "none")
}

test "regex frees its memory" {
	r := re("(\\w+)@(\\w+)\\.(?:com|org)")
	before := live_objects()
	for i in 0..100 {
		text := "mail bob${i}@example.com and amy@site.org, nobody@nowhere.net"
		ms := regex_find_all(r, text)
		assert len(ms) == 2
		assert regex_match(r, text)
		out := regex_replace(r, text, "<$2:$1>")
		assert contains(out, "<example:bob${i}>")
		parts := regex_split(r, text)
		assert len(parts) == 3
		c := regex_compile("(a|b)*c{2,3}[^x]") or r
		assert regex_match(c, "abcc!")
		bad := regex_compile("(((") or r
		assert bad.groups == 2
		p := regex_compile("(a*)*b")?
		assert !regex_match(p, repeat("a", 30))
	}
	assert live_objects() == before
}
