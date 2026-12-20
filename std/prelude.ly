// Lychee runtime and core library. Compiled into every program.
// Names starting with __ are internal; the rest is the public core API.
// The __os_ functions come from std/os_windows.ly or std/os_linux.ly, by target.

global __hp int
global __hend int
global __ob int
global __on int
global __tty int
global __free_lists int
global __live int
global __types int
global __memcheck int

// Raw zeroed pages from the system. They are never returned.
fn __chunk(n int) int {
	n = (n + 7) & -8
	if __hp + n > __hend {
		size := 1048576
		if n > size { size = (n + 65535) & -65536 }
		p := __os_pages(size)
		if p == 0 { __os_exit(4) }
		__hp = p
		__hend = p + size
	}
	r := __hp
	__hp = __hp + n
	return r
}

// Allocates an object with n bytes of payload: zeroed, one reference, type id 0.
// Before the payload sits a header: the block size, then the count and the type id.
// Blocks come in power-of-two sizes and return to a free list per size.
fn __alloc(n int) int {
	size := 32
	c := 0
	while size < n + 16 {
		size = size * 2
		c += 1
	}
	if __free_lists == 0 { __free_lists = __chunk(512) }
	slot := __free_lists + c * 8
	b := __ld(slot)
	if b != 0 {
		__st(slot, __ld(b))
		__fill(b, size, 0)
	} else {
		b = __chunk(size)
	}
	__st(b, size)
	__st(b + 8, 1)
	__live = __live + 1
	return b + 16
}

// Returns a block to the free list of its size.
fn __release(p int) {
	b := p - 16
	size := __ld(b)
	c := 0
	s := 32
	while s < size {
		s = s * 2
		c += 1
	}
	if __memcheck != 0 { __fill(b, size, 221) }
	slot := __free_lists + c * 8
	__st(b, __ld(slot))
	__st(slot, b)
	__live = __live - 1
}

// A raw zeroed block of at least n bytes: the element buffer of a list that grew.
// It is not an object: it has no count and live_objects() does not see it. The block
// size sits 16 bytes before it, as in an object, and the same free lists serve both.
fn __raw(n int) int {
	size := 32
	c := 0
	while size < n + 16 {
		size = size * 2
		c += 1
	}
	if __free_lists == 0 { __free_lists = __chunk(512) }
	slot := __free_lists + c * 8
	b := __ld(slot)
	if b != 0 {
		__st(slot, __ld(b))
		__fill(b, size, 0)
	} else {
		b = __chunk(size)
	}
	__st(b, size)
	return b + 16
}

fn __rawfree(p int) {
	b := p - 16
	size := __ld(b)
	c := 0
	s := 32
	while s < size {
		s = s * 2
		c += 1
	}
	if __memcheck != 0 { __fill(b, size, 221) }
	slot := __free_lists + c * 8
	__st(b, __ld(slot))
	__st(slot, b)
}

// ---- lists and strings ----
// A list or a string is one object of three words: the length, the capacity and the
// address of its elements. The object never moves, so every holder of a list sees what
// any of them appends or removes. The elements start inside the same block, right after
// the three words (at p + 24); a list that outgrows that room moves its elements to a raw
// block, and frees that block when it grows again or dies. Elements are 8 bytes, or 1 byte
// for []byte and str. A byte buffer always has one byte more than its capacity and the
// bytes from the length on are zero, so text can be handed to the system as it is.
// A str and a []byte have the same layout: __as_str and __as_bytes only change the type.
//
// Only __put, __del, __pushs and __grow below change the length or the buffer of a list
// that already exists. The compiler relies on it (`mutator` in src/lower.rs) to keep the
// length and the buffer of a `for` loop in registers when the body can reach none of them.

// Address of the elements of the list or string at p.
fn __buf(p int) int {
	return __ld(p + 16)
}

// Runs when the last reference to an object goes away: drops the references it holds,
// then releases its block. Type ids: 0 is a string or a list of plain values, 1 is a list
// of references, 2 is a map, 3 and above are structs and enums described in the type table.
fn __free(p int) {
	// A static object has no block size. Its count starts very high, but a literal that is
	// bound and dropped a thousand million times can still bring it to zero: start it again.
	if __ld(p - 16) == 0 {
		__st(p - 8, 1073741824)
		return
	}
	t := __tid(p)
	if t < 2 {
		buf := __ld(p + 16)
		if t == 1 {
			for k in 0..__ld(p) { __dec(__ld(buf + k * 8)) }
		}
		if buf != p + 24 { __rawfree(buf) }
	} else if t == 2 {
		keys := __ld(p + 8)
		vals := __ld(p + 16)
		for k in 0..__ld(p) {
			if __ld(p + 48) == 1 { __dec(__ld(keys + k * 8)) }
			if __ld(p + 56) != 0 { __dec(__ld(vals + k * 8)) }
		}
		__release(keys)
		__release(vals)
		__release(__ld(p + 24))
	} else if t >= 3 {
		d := __types + __ld(__types + t * 8) * 8
		mask := __ld(d + 8)
		i := 0
		if __ld(d) == 3 {
			mask = __ld(d + 8 + __ld(p) * 8)
			i = 1
		}
		while mask != 0 {
			if mask & 1 == 1 { __dec(__ld(p + i * 8)) }
			mask = (mask >> 1) & 9223372036854775807
			i += 1
		}
	}
	__release(p)
}

fn flush() {
	if __on > 0 {
		__os_write(1, __ob, __on)
		__on = 0
	}
}

fn __print(s str) {
	n := len(s)
	if __ob == 0 {
		__ob = __chunk(65536)
		__tty = 0
		if __os_tty() { __tty = 1 }
	}
	if n > 32768 {
		flush()
		__os_write(1, __buf(__addr(s)), n)
		return
	}
	if __on + n > 65536 { flush() }
	__copy(__ob + __on, __buf(__addr(s)), n)
	__on = __on + n
}

fn __println(s str) {
	__print(s)
	__print("\n")
	if __tty == 1 { flush() }
}

fn __eprint(s str) {
	flush()
	__os_write(2, __buf(__addr(s)), len(s))
}

fn exit(code int) {
	flush()
	__os_exit(code)
}

fn __trap(msg str, where str) {
	__eprint("trap: ${msg} at ${where}\n")
	__os_exit(2)
}

// A new list of n zero elements of es bytes each, with its elements inside the object.
// The capacity is whatever the block has room for, so a short list never needs a buffer.
fn __mk(n int, es int, where str, tid int) int {
	if n < 0 { __trap("negative length", where) }
	p := __alloc(24 + n * es + 1)
	room := __ld(p - 16) - 40
	if es == 8 { room = room >> 3 } else { room -= 1 }
	__st(p, n)
	__st(p + 8, room)
	__st(p + 16, p + 24)
	__settid(p, tid)
	return p
}

fn __itoa(n int) str {
	if n == 0 { return "0" }
	b := make([]byte, 20)
	i := 20
	neg := n < 0
	while n != 0 {
		d := n % 10
		if d < 0 { d = 0 - d }
		i -= 1
		b[i] = byte(48 + d)
		n = n / 10
	}
	if neg {
		i -= 1
		b[i] = 45
	}
	return __substr(__as_str(b), i, 20, "")
}

fn __btoa(b bool) str {
	if b { return "true" }
	return "false"
}

fn __substr(s str, lo int, hi int, where str) str {
	n := len(s)
	if hi == 9223372036854775807 { hi = n }
	if lo < 0 || hi > n || lo > hi { __trap("slice out of range", where) }
	r := make([]byte, hi - lo)
	__copy(__addr(r) + 24, __buf(__addr(s)) + lo, hi - lo)
	return __as_str(r)
}

fn __subslice(xs int, lo int, hi int, where str) int {
	n := __ld(xs)
	if hi == 9223372036854775807 { hi = n }
	if lo < 0 || hi > n || lo > hi { __trap("slice out of range", where) }
	m := hi - lo
	p := __mk(m, 8, where, 0)
	__copy(p + 24, __ld(xs + 16) + lo * 8, m * 8)
	return p
}

// The same for a list of references: the copy shares the elements.
fn __subslicer(xs int, lo int, hi int, where str) int {
	p := __subslice(xs, lo, hi, where)
	for k in 0..__ld(p) { __inc(__ld(p + 24 + k * 8)) }
	__settid(p, 1)
	return p
}

fn __concat(a str, b str) str {
	n := len(a)
	m := len(b)
	r := make([]byte, n + m)
	__copy(__addr(r) + 24, __buf(__addr(a)), n)
	__copy(__addr(r) + 24 + n, __buf(__addr(b)), m)
	return __as_str(r)
}

fn __streq(a str, b str) bool {
	n := len(a)
	if n != len(b) { return false }
	p := __buf(__addr(a))
	q := __buf(__addr(b))
	for i in 0..n {
		if __ldb(p + i) != __ldb(q + i) { return false }
	}
	return true
}

fn __bstr(b []byte) str {
	return __substr(__as_str(b), 0, len(b), "")
}

// Moves the elements of a full list to a raw block with room for at least `want` of them.
// The list object stays where it is. The first buffer of a list is part of its object and
// is not freed here.
fn __grow(xs int, es int, want int) {
	n := __ld(xs)
	old := __ld(xs + 16)
	nb := __raw(max(want, 4) * es + 1)
	__copy(nb, old, n * es)
	room := __ld(nb - 16) - 16
	if es == 8 { room = room >> 3 } else { room -= 1 }
	__st(xs + 8, room)
	__st(xs + 16, nb)
	if old != xs + 24 { __rawfree(old) }
}

fn __grow8(xs int) {
	__grow(xs, 8, __ld(xs) * 2)
}

fn __grow1(xs int) {
	__grow(xs, 1, __ld(xs) * 2)
}

// append(xs, v) as a statement: the element goes into the list object itself. Each of these
// is small enough for the compiler to copy into the caller; growing stays a call.
fn __put8(xs int, v int) {
	n := __ld(xs)
	if n == __ld(xs + 8) { __grow8(xs) }
	__st(__ld(xs + 16) + n * 8, v)
	__st(xs, n + 1)
}

// Elements are references: the list takes one on the new element.
fn __putr(xs int, v int) {
	n := __ld(xs)
	if n == __ld(xs + 8) { __grow8(xs) }
	__inc(v)
	__st(__ld(xs + 16) + n * 8, v)
	__st(xs, n + 1)
	__settid(xs, 1)
}

fn __put1(xs int, v int) {
	n := __ld(xs)
	if n == __ld(xs + 8) { __grow1(xs) }
	__stb(__ld(xs + 16) + n, v)
	__st(xs, n + 1)
}

// append(xs, v) as a value: the same list, with one more reference for whoever receives it.
fn __append8(xs int, v int) int {
	__put8(xs, v)
	__inc(xs)
	return xs
}

fn __appendr(xs int, v int) int {
	__putr(xs, v)
	__inc(xs)
	return xs
}

fn __append1(xs int, v int) int {
	__put1(xs, v)
	__inc(xs)
	return xs
}

fn __strcmp(a str, b str) int {
	n := min(len(a), len(b))
	p := __buf(__addr(a))
	q := __buf(__addr(b))
	for i in 0..n {
		if __ldb(p + i) != __ldb(q + i) { return __ldb(p + i) - __ldb(q + i) }
	}
	return len(a) - len(b)
}

// remove(xs, i) as a statement.
fn __del8(xs int, i int, where str) {
	n := __ld(xs)
	if i < 0 || i >= n { __trap("index out of bounds", where) }
	b := __ld(xs + 16) + i * 8
	__copy(b, b + 8, (n - i - 1) * 8)
	__st(xs, n - 1)
}

fn __delr(xs int, i int, where str) {
	n := __ld(xs)
	if i < 0 || i >= n { __trap("index out of bounds", where) }
	b := __ld(xs + 16) + i * 8
	old := __ld(b)
	__copy(b, b + 8, (n - i - 1) * 8)
	__st(xs, n - 1)
	__dec(old)
}

fn __del1(xs int, i int, where str) {
	n := __ld(xs)
	if i < 0 || i >= n { __trap("index out of bounds", where) }
	b := __ld(xs + 16)
	__copy(b + i, b + i + 1, n - i - 1)
	__stb(b + n - 1, 0)
	__st(xs, n - 1)
}

// remove(xs, i) as a value.
fn __remove8(xs int, i int, where str) int {
	__del8(xs, i, where)
	__inc(xs)
	return xs
}

fn __remover(xs int, i int, where str) int {
	__delr(xs, i, where)
	__inc(xs)
	return xs
}

fn __remove1(xs int, i int, where str) int {
	__del1(xs, i, where)
	__inc(xs)
	return xs
}

// ---- public core API ----

fn bytes(s str) []byte {
	return __as_bytes(__substr(s, 0, len(s), ""))
}

fn chr(b int) str {
	r := make([]byte, 1)
	r[0] = byte(b)
	return __as_str(r)
}

// push(buf, s) as a statement. The address of the text is read after the buffer has grown,
// because s may be a view of buf itself.
fn __pushs(buf []byte, s str) {
	b := __addr(buf)
	n := __ld(b)
	m := len(s)
	if n + m > __ld(b + 8) { __grow(b, 1, (n + m) * 2) }
	__copy(__ld(b + 16) + n, __buf(__addr(s)), m)
	__st(b, n + m)
}

// Appends all bytes of s to buf, then `str(buf)` gives the text. Returns buf.
fn push(buf []byte, s str) []byte {
	__pushs(buf, s)
	return buf
}

fn min(a int, b int) int {
	if a < b { return a }
	return b
}

fn max(a int, b int) int {
	if a > b { return a }
	return b
}

fn abs(a int) int {
	if a < 0 { return 0 - a }
	return a
}

// Index of the first sub at or after start, or -1.
fn find_from(s str, sub str, start int) int {
	n := len(s)
	m := len(sub)
	i := max(start, 0)
	while i + m <= n {
		j := 0
		while j < m && s[i + j] == sub[j] { j += 1 }
		if j == m { return i }
		i += 1
	}
	return -1
}

fn find(s str, sub str) int {
	return find_from(s, sub, 0)
}

fn starts_with(s str, p str) bool {
	if len(p) > len(s) { return false }
	for i in 0..len(p) {
		if s[i] != p[i] { return false }
	}
	return true
}

fn ends_with(s str, p str) bool {
	d := len(s) - len(p)
	if d < 0 { return false }
	for i in 0..len(p) {
		if s[d + i] != p[i] { return false }
	}
	return true
}

fn split(s str, sep str) []str {
	out := make([]str, 0)
	if len(sep) == 0 { return append(out, s) }
	start := 0
	while true {
		i := find_from(s, sep, start)
		if i < 0 { break }
		out = append(out, s[start..i])
		start = i + len(sep)
	}
	return append(out, s[start..])
}

fn join(xs []str, sep str) str {
	buf := make([]byte, 0)
	for i, x in xs {
		if i > 0 { buf = push(buf, sep) }
		buf = push(buf, x)
	}
	return __as_str(buf)
}

fn __is_space(c int) bool {
	return c == 32 || c == 9 || c == 10 || c == 13
}

fn trim(s str) str {
	a := 0
	b := len(s)
	while a < b && __is_space(s[a]) { a += 1 }
	while b > a && __is_space(s[b - 1]) { b -= 1 }
	return s[a..b]
}

fn replace(s str, old str, new str) str {
	if len(old) == 0 { return s }
	buf := make([]byte, 0)
	start := 0
	while true {
		i := find_from(s, old, start)
		if i < 0 { break }
		buf = push(buf, s[start..i])
		buf = push(buf, new)
		start = i + len(old)
	}
	buf = push(buf, s[start..])
	return __as_str(buf)
}

fn lower(s str) str {
	r := bytes(s)
	for i, c in r {
		if c >= 65 && c <= 90 { r[i] = byte(c + 32) }
	}
	return __as_str(r)
}

fn upper(s str) str {
	r := bytes(s)
	for i, c in r {
		if c >= 97 && c <= 122 { r[i] = byte(c - 32) }
	}
	return __as_str(r)
}

fn parse_int(s str) !int {
	n := len(s)
	i := 0
	neg := false
	if n > 0 && s[0] == 45 {
		neg = true
		i = 1
	}
	if i == n { fail "not a number: '${s}'" }
	v := 0
	while i < n {
		c := s[i]
		if c < 48 || c > 57 { fail "not a number: '${s}'" }
		v = v * 10 + (c - 48)
		i += 1
	}
	if neg { return 0 - v }
	return v
}

// Sorts in place, ascending.
fn sort_ints(xs []int) {
	n := len(xs)
	gap := n / 2
	while gap > 0 {
		for i in gap..n {
			v := xs[i]
			j := i
			while j >= gap && xs[j - gap] > v {
				xs[j] = xs[j - gap]
				j -= gap
			}
			xs[j] = v
		}
		gap = gap / 2
	}
}

// Sorts in place by byte order.
fn sort_strs(xs []str) {
	n := len(xs)
	gap := n / 2
	while gap > 0 {
		for i in gap..n {
			v := xs[i]
			j := i
			while j >= gap && xs[j - gap] > v {
				xs[j] = xs[j - gap]
				j -= gap
			}
			xs[j] = v
		}
		gap = gap / 2
	}
}

// ---- maps: insertion-ordered hash table ----
// Header words: len, keys, vals, table, capacity, table capacity, key kind (0 int, 1 str).

fn __map_new(kind int, valref int) int {
	m := __alloc(64)
	__st(m + 8, __alloc(64))
	__st(m + 16, __alloc(64))
	__st(m + 24, __alloc(128))
	__st(m + 32, 8)
	__st(m + 40, 16)
	__st(m + 48, kind)
	__st(m + 56, valref)
	__settid(m, 2)
	return m
}

fn __map_hash(kind int, k int) int {
	if kind == 0 {
		x := k * -7046029254386353131
		return x ^ (x >> 29)
	}
	h := -3750763034362895579
	for c in __as_str(k) { h = (h ^ c) * 1099511628211 }
	return h ^ (h >> 29)
}

fn __map_keq(kind int, a int, b int) bool {
	if kind == 0 { return a == b }
	return __as_str(a) == __as_str(b)
}

// Address of the value stored for k, or 0 when the key is absent.
fn __map_slot(m int, k int) int {
	kind := __ld(m + 48)
	mask := __ld(m + 40) - 1
	tab := __ld(m + 24)
	keys := __ld(m + 8)
	i := __map_hash(kind, k) & mask
	while true {
		e := __ld(tab + i * 8)
		if e == 0 { return 0 }
		if __map_keq(kind, __ld(keys + (e - 1) * 8), k) { return __ld(m + 16) + (e - 1) * 8 }
		i = (i + 1) & mask
	}
}

fn __map_get(m int, k int, where str) int {
	p := __map_slot(m, k)
	if p == 0 { __trap("key not found in map", where) }
	v := __ld(p)
	if __ld(m + 56) != 0 { __inc(v) }
	return v
}

fn __map_has(m int, k int) bool {
	return __map_slot(m, k) != 0
}

fn __map_rehash(m int, tcap int) {
	old := __ld(m + 24)
	tab := __alloc(tcap * 8)
	kind := __ld(m + 48)
	keys := __ld(m + 8)
	mask := tcap - 1
	for e in 0..__ld(m) {
		i := __map_hash(kind, __ld(keys + e * 8)) & mask
		while __ld(tab + i * 8) != 0 { i = (i + 1) & mask }
		__st(tab + i * 8, e + 1)
	}
	__st(m + 24, tab)
	__st(m + 40, tcap)
	__release(old)
}

// The map takes its own references on the key and the value it stores.
fn __map_set(m int, k int, v int) {
	valref := __ld(m + 56)
	p := __map_slot(m, k)
	if p != 0 {
		old := __ld(p)
		if valref != 0 { __inc(v) }
		__st(p, v)
		if valref != 0 { __dec(old) }
		return
	}
	n := __ld(m)
	room := __ld(m + 32)
	if n == room {
		nk := __alloc(room * 16)
		nv := __alloc(room * 16)
		__copy(nk, __ld(m + 8), n * 8)
		__copy(nv, __ld(m + 16), n * 8)
		__release(__ld(m + 8))
		__release(__ld(m + 16))
		__st(m + 8, nk)
		__st(m + 16, nv)
		__st(m + 32, room * 2)
		__map_rehash(m, room * 4)
	}
	if __ld(m + 48) == 1 { __inc(k) }
	if valref != 0 { __inc(v) }
	__st(__ld(m + 8) + n * 8, k)
	__st(__ld(m + 16) + n * 8, v)
	__st(m, n + 1)
	mask := __ld(m + 40) - 1
	tab := __ld(m + 24)
	i := __map_hash(__ld(m + 48), k) & mask
	while __ld(tab + i * 8) != 0 { i = (i + 1) & mask }
	__st(tab + i * 8, n + 1)
}

fn __map_del(m int, k int) {
	p := __map_slot(m, k)
	if p == 0 { return }
	keys := __ld(m + 8)
	vals := __ld(m + 16)
	e := (p - vals) / 8
	key := __ld(keys + e * 8)
	val := __ld(p)
	n := __ld(m)
	__copy(keys + e * 8, keys + e * 8 + 8, (n - e - 1) * 8)
	__copy(vals + e * 8, vals + e * 8 + 8, (n - e - 1) * 8)
	__st(m, n - 1)
	__map_rehash(m, __ld(m + 40))
	if __ld(m + 48) == 1 { __dec(key) }
	if __ld(m + 56) != 0 { __dec(val) }
}

fn __map_keys(m int) int {
	n := __ld(m)
	p := __mk(n, 8, "", 0)
	__copy(p + 24, __ld(m + 8), n * 8)
	if __ld(m + 48) == 1 {
		for k in 0..n { __inc(__ld(p + 24 + k * 8)) }
		__settid(p, 1)
	}
	return p
}

// ---- floats ----

fn __ftoa(x float) str {
	if x != x { return "nan" }
	sign := ""
	if x < 0.0 {
		sign = "-"
		x = 0.0 - x
	}
	if x - x != 0.0 { return sign + "inf" }
	e := 0
	if x != 0.0 && (x >= 1000000000000000.0 || x < 0.0001) {
		while x >= 10.0 {
			x = x / 10.0
			e += 1
		}
		while x < 1.0 {
			x = x * 10.0
			e -= 1
		}
	}
	whole := int(x)
	frac := int((x - float(whole)) * 1000000.0 + 0.5)
	if frac >= 1000000 {
		whole += 1
		frac -= 1000000
	}
	digits := str(frac)
	while len(digits) < 6 { digits = "0" + digits }
	n := 6
	while n > 1 && digits[n - 1] == '0' { n -= 1 }
	out := "${sign}${whole}.${digits[..n]}"
	if e != 0 { out = "${out}e${e}" }
	return out
}

fn parse_float(s str) !float {
	n := len(s)
	i := 0
	neg := false
	if n > 0 && s[0] == '-' {
		neg = true
		i = 1
	}
	v := 0.0
	digits := 0
	while i < n && s[i] >= '0' && s[i] <= '9' {
		v = v * 10.0 + float(s[i] - 48)
		i += 1
		digits += 1
	}
	if i < n && s[i] == '.' {
		i += 1
		scale := 0.1
		while i < n && s[i] >= '0' && s[i] <= '9' {
			v = v + float(s[i] - 48) * scale
			scale = scale / 10.0
			i += 1
			digits += 1
		}
	}
	if digits == 0 { fail "not a number: '${s}'" }
	if i < n && (s[i] == 'e' || s[i] == 'E') {
		ex := parse_int(s[i + 1..])?
		while ex > 0 {
			v = v * 10.0
			ex -= 1
		}
		while ex < 0 {
			v = v / 10.0
			ex += 1
		}
		i = n
	}
	if i != n { fail "not a number: '${s}'" }
	if neg { return 0.0 - v }
	return v
}

// ---- text form of any value, for print and interpolation ----
// The compiler passes a type descriptor: i int, f float, b bool, y byte, s str,
// [T list, {KV map, ?T optional, @Name; struct or enum. `defs` describes every
// struct ("Name=Sfield:T,...") and enum ("Name=EVariant(T,T)|...") on its own line.

fn __desc_end(d str, i int) int {
	c := d[i]
	if c == '[' || c == '?' { return __desc_end(d, i + 1) }
	if c == '{' { return __desc_end(d, i + 2) }
	if c == '@' { return find_from(d, ";", i) + 1 }
	return i + 1
}

fn __show(v int, d str, i int, defs str) str {
	c := d[i]
	if c == 'i' || c == 'y' { return __itoa(v) }
	if c == 'f' { return __ftoa(__as_float(v)) }
	if c == 'b' { return __btoa(v != 0) }
	if c == 's' { return "\"${__as_str(v)}\"" }
	if c == '?' {
		if v == 0 { return "none" }
		return __show(v, d, i + 1, defs)
	}
	parts := make([]str, 0)
	if c == '[' {
		b := __ld(v + 16)
		for k in 0..__ld(v) {
			if d[i + 1] == 'y' {
				parts = append(parts, __itoa(__ldb(b + k)))
			} else {
				parts = append(parts, __show(__ld(b + k * 8), d, i + 1, defs))
			}
		}
		return "[${join(parts, ", ")}]"
	}
	if c == '{' {
		keys := __ld(v + 8)
		vals := __ld(v + 16)
		for k in 0..__ld(v) {
			key := __show(__ld(keys + k * 8), d, i + 1, defs)
			parts = append(parts, "${key}: ${__show(__ld(vals + k * 8), d, i + 2, defs)}")
		}
		return "{${join(parts, ", ")}}"
	}
	name := d[i + 1..find_from(d, ";", i)]
	p := find(defs, "\n${name}=") + len(name) + 2
	if defs[p] == 'S' {
		p += 1
		idx := 0
		while defs[p] != '\n' {
			colon := find_from(defs, ":", p)
			parts = append(parts, "${defs[p..colon]}: ${__show(__ld(v + idx * 8), defs, colon + 1, defs)}")
			p = __desc_end(defs, colon + 1) + 1
			idx += 1
		}
		return "${name}{${join(parts, ", ")}}"
	}
	p += 1
	for t in 0..__ld(v) { p = find_from(defs, "|", p) + 1 }
	open := find_from(defs, "(", p)
	variant := defs[p..open]
	p = open + 1
	idx := 1
	while defs[p] != ')' {
		parts = append(parts, __show(__ld(v + idx * 8), defs, p, defs))
		p = __desc_end(defs, p)
		if defs[p] == ',' { p += 1 }
		idx += 1
	}
	if len(parts) == 0 { return variant }
	return "${variant}(${join(parts, ", ")})"
}

// ---- equality by content, guided by the same type descriptors as __show ----

fn __eq(a int, b int, d str, i int, defs str) bool {
	c := d[i]
	if c == 'i' || c == 'y' || c == 'b' { return a == b }
	if c == 'f' { return __as_float(a) == __as_float(b) }
	if c == 's' { return __as_str(a) == __as_str(b) }
	if c == '?' {
		if a == 0 || b == 0 { return a == b }
		return __eq(a, b, d, i + 1, defs)
	}
	if a == b { return true }
	if c == '[' {
		n := __ld(a)
		if n != __ld(b) { return false }
		p := __ld(a + 16)
		q := __ld(b + 16)
		for k in 0..n {
			if d[i + 1] == 'y' {
				if __ldb(p + k) != __ldb(q + k) { return false }
			} else if !__eq(__ld(p + k * 8), __ld(q + k * 8), d, i + 1, defs) {
				return false
			}
		}
		return true
	}
	if c == '{' {
		n := __ld(a)
		if n != __ld(b) { return false }
		keys := __ld(a + 8)
		vals := __ld(a + 16)
		for k in 0..n {
			p := __map_slot(b, __ld(keys + k * 8))
			if p == 0 { return false }
			if !__eq(__ld(vals + k * 8), __ld(p), d, i + 2, defs) { return false }
		}
		return true
	}
	name := d[i + 1..find_from(d, ";", i)]
	p := find(defs, "\n${name}=") + len(name) + 2
	if defs[p] == 'S' {
		p += 1
		idx := 0
		while defs[p] != '\n' {
			colon := find_from(defs, ":", p)
			if !__eq(__ld(a + idx * 8), __ld(b + idx * 8), defs, colon + 1, defs) { return false }
			p = __desc_end(defs, colon + 1) + 1
			idx += 1
		}
		return true
	}
	if __ld(a) != __ld(b) { return false }
	p += 1
	for t in 0..__ld(a) { p = find_from(defs, "|", p) + 1 }
	p = find_from(defs, "(", p) + 1
	idx := 1
	while defs[p] != ')' {
		if !__eq(__ld(a + idx * 8), __ld(b + idx * 8), defs, p, defs) { return false }
		p = __desc_end(defs, p)
		if defs[p] == ',' { p += 1 }
		idx += 1
	}
	return true
}

fn __list_has(xs int, v int, d str, defs str) bool {
	p := __ld(xs + 16)
	for k in 0..__ld(xs) {
		if d[1] == 'y' {
			if __ldb(p + k) == v { return true }
		} else if __eq(__ld(p + k * 8), v, d, 1, defs) {
			return true
		}
	}
	return false
}

// Number of heap objects alive right now. Useful to check that a piece of code frees what it allocates.
fn live_objects() int {
	return __live
}

// ---- program environment ----

global __seed int

// Command line arguments, without the program name.
fn args() []str {
	return __os_args()
}

// One line from standard input without the line ending, or none at the end of input.
fn read_line() ?str {
	flush()
	one := make([]byte, 1)
	line := make([]byte, 0)
	any := false
	while true {
		if __os_stdin(__buf(__addr(one)), 1) <= 0 { break }
		any = true
		if one[0] == 10 { break }
		append(line, one[0])
	}
	if !any { return none }
	n := len(line)
	if n > 0 && line[n - 1] == 13 { return str(line)[..n - 1] }
	return str(line)
}

// Milliseconds since the system started. Use differences to measure time.
fn time_ms() int {
	return __os_ticks()
}

// Seconds since 1970-01-01 UTC.
fn unix_time() int {
	return __os_unix_time()
}

fn sleep(ms int) {
	flush()
	__os_sleep(ms)
}

// A pseudo-random int from 0 to n-1. Not for cryptography.
fn random(n int) int {
	if n <= 0 { return 0 }
	if __seed == 0 { __seed = (__os_ticks() + unix_time()) * 6364136223846793005 + 1442695040888963407 }
	x := __seed
	x = x ^ (x << 13)
	x = x ^ ((x >> 7) & 0x01FFFFFFFFFFFFFF)
	x = x ^ (x << 17)
	__seed = x
	r := x % n
	if r < 0 { r += n }
	return r
}

// Value of an environment variable, or none.
fn env(name str) ?str {
	return __os_env(name)
}

// ---- numbers and text formatting ----

fn floor(x float) int {
	i := int(x)
	if float(i) > x { return i - 1 }
	return i
}

fn ceil(x float) int {
	i := int(x)
	if float(i) < x { return i + 1 }
	return i
}

fn round(x float) int {
	return floor(x + 0.5)
}

// A float with a fixed number of decimals: fmt(3.14159, 2) is "3.14".
fn fmt(x float, decimals int) str {
	scale := 1
	for i in 0..decimals { scale = scale * 10 }
	neg := x < 0.0
	if neg { x = 0.0 - x }
	// Too large for fixed decimals in 64 bits: fall back to the general form.
	if x * float(scale) > 9000000000000000000.0 {
		if neg { return "-" + str(x) }
		return str(x)
	}
	v := int(x * float(scale) + 0.5)
	out := str(v / scale)
	if decimals > 0 {
		frac := str(v % scale)
		while len(frac) < decimals { frac = "0" + frac }
		out = "${out}.${frac}"
	}
	if neg && v != 0 { out = "-" + out }
	return out
}

fn repeat(s str, n int) str {
	buf := make([]byte, 0)
	for i in 0..n { push(buf, s) }
	return str(buf)
}

// Pads with spaces on the left up to width.
fn pad_left(s str, width int) str {
	return repeat(" ", width - len(s)) + s
}

// Pads with spaces on the right up to width.
fn pad_right(s str, width int) str {
	return s + repeat(" ", width - len(s))
}

// Stable merge sort of a list, ordered by a function that says whether its first
// argument comes before its second. Elements are moved as raw words, between two blocks
// outside the list, and written back at the end: the function that compares must not
// change the list, and if it changed its length the list is left as that function left it.
fn __sort_by(xs int, less int) {
	n := __ld(xs)
	if n < 2 { return }
	one := __raw(n * 8)
	two := __raw(n * 8)
	__copy(one, __ld(xs + 16), n * 8)
	src := one
	dst := two
	width := 1
	while width < n {
		i := 0
		while i < n {
			mid := min(i + width, n)
			hi := min(i + 2 * width, n)
			a := i
			b := mid
			k := i
			while a < mid && b < hi {
				if __call2(less, __ld(src + b * 8), __ld(src + a * 8)) != 0 {
					__st(dst + k * 8, __ld(src + b * 8))
					b += 1
				} else {
					__st(dst + k * 8, __ld(src + a * 8))
					a += 1
				}
				k += 1
			}
			while a < mid {
				__st(dst + k * 8, __ld(src + a * 8))
				a += 1
				k += 1
			}
			while b < hi {
				__st(dst + k * 8, __ld(src + b * 8))
				b += 1
				k += 1
			}
			i += 2 * width
		}
		t := src
		src = dst
		dst = t
		width = width * 2
	}
	if __ld(xs) == n { __copy(__ld(xs + 16), src, n * 8) }
	__rawfree(one)
	__rawfree(two)
}

// Shortens a long value shown in a failed assertion.
fn __clip(s str) str {
	if len(s) > 300 { return s[..300] + "..." }
	return s
}
