// Operating system layer for Linux x86-64. Compiled into every program built for this target.
// std/os_windows.ly defines the same __os_ functions with the same signatures.
// Everything goes through raw system calls: __syscall(number, six arguments) returns the
// result of the kernel, which is a negative error number on failure.

// Stack pointer at process start, saved by the entry code: argc, argv, 0, envp, 0.
global __sp0 int
global __scr int

// Address of a small block that receives structures filled by the kernel.
fn __scratch() int {
	if __scr == 0 { __scr = __chunk(256) }
	return __scr
}

// Copies a zero-terminated string of the system into a str.
fn __cstr(p int) str {
	n := 0
	while __ldb(p + n) != 0 { n += 1 }
	r := make([]byte, n)
	__copy(__addr(r) + 24, p, n)
	return __as_str(r)
}

// Writes n bytes to a descriptor. Returns the count written, or -1.
fn __write_all(fd int, p int, n int) int {
	done := 0
	while done < n {
		k := __syscall(1, fd, p + done, n - done, 0, 0, 0)
		if k == -4 { continue }
		if k <= 0 { return -1 }
		done += k
	}
	return done
}

// ---- process ----

// Zeroed pages from the system, or 0. mmap: read and write, private, anonymous.
fn __os_pages(size int) int {
	p := __syscall(9, 0, size, 3, 34, -1, 0)
	if p < 0 { return 0 }
	return p
}

// Writes to standard output (fd 1) or standard error (fd 2).
fn __os_write(fd int, p int, n int) {
	__write_all(fd, p, n)
}

fn __os_exit(code int) {
	__syscall(231, code, 0, 0, 0, 0, 0)
}

// True when standard output is a terminal: the TCGETS ioctl works only on one.
fn __os_tty() bool {
	return __syscall(16, 1, 21505, __scratch(), 0, 0, 0) == 0
}

// Command line arguments, without the program name.
fn __os_args() []str {
	out := make([]str, 0)
	for i in 1..__ld(__sp0) { out = append(out, __cstr(__ld(__sp0 + 8 + i * 8))) }
	return out
}

// Reads up to n bytes from standard input. Returns the count, 0 at the end of input.
fn __os_stdin(p int, n int) int {
	return __os_read(0, p, n)
}

// Milliseconds on a clock that never goes back.
fn __os_ticks() int {
	ts := __scratch()
	__syscall(228, 1, ts, 0, 0, 0, 0)
	return __ld(ts) * 1000 + __ld(ts + 8) / 1000000
}

// Seconds since 1970-01-01 UTC.
fn __os_unix_time() int {
	ts := __scratch()
	__syscall(228, 0, ts, 0, 0, 0, 0)
	return __ld(ts)
}

fn __os_sleep(ms int) {
	if ms <= 0 { return }
	ts := __scratch()
	__st(ts, ms / 1000)
	__st(ts + 8, ms % 1000 * 1000000)
	// An interrupted sleep leaves the remaining time in the same block.
	while __syscall(35, ts, ts, 0, 0, 0, 0) == -4 { }
}

fn __os_env(name str) ?str {
	n := len(name)
	p := __sp0 + 16 + __ld(__sp0) * 8
	while true {
		e := __ld(p)
		if e == 0 { return none }
		i := 0
		while i < n && __ldb(e + i) == name[i] { i += 1 }
		if i == n && __ldb(e + n) == 61 { return __cstr(e + n + 1) }
		p += 8
	}
}

// ---- files, used by std/fs ----

// True when the descriptor is a directory (fstat, st_mode).
fn __is_dir(fd int) bool {
	st := __scratch()
	if __syscall(5, fd, st, 0, 0, 0, 0) != 0 { return false }
	return __ld(st + 24) & 61440 == 16384
}

// Opens a file and returns its descriptor, or -1. Mode 0 reads, 1 creates or truncates
// for writing, 2 writes at the end and creates the file when missing.
fn __os_open(path str, mode int) int {
	flags := 0
	if mode == 1 { flags = 577 }
	if mode == 2 { flags = 1089 }
	fd := __syscall(2, __buf(__addr(path)), flags, 420, 0, 0, 0)
	if fd < 0 { return -1 }
	if mode == 0 && __is_dir(fd) {
		__os_close(fd)
		return -1
	}
	// O_APPEND already writes at the end; the seek keeps the position visible too.
	if mode == 2 { __syscall(8, fd, 0, 2, 0, 0, 0) }
	return fd
}

fn __os_size(h int) int {
	st := __scratch()
	if __syscall(5, h, st, 0, 0, 0, 0) != 0 { return 0 }
	return __ld(st + 48)
}

// Reads up to n bytes. Returns the count, 0 at the end of the file or on failure.
fn __os_read(h int, p int, n int) int {
	while true {
		k := __syscall(0, h, p, n, 0, 0, 0)
		if k == -4 { continue }
		if k < 0 { return 0 }
		return k
	}
}

// Writes n bytes. Returns the count written, or -1.
fn __os_put(h int, p int, n int) int {
	return __write_all(h, p, n)
}

fn __os_close(h int) {
	__syscall(3, h, 0, 0, 0, 0, 0)
}

// True when path is a file that can be opened for reading.
fn __os_exists(path str) bool {
	fd := __os_open(path, 0)
	if fd == -1 { return false }
	__os_close(fd)
	return true
}

fn __os_delete(path str) bool {
	return __syscall(87, __buf(__addr(path)), 0, 0, 0, 0, 0) == 0
}

fn __os_mkdir(path str) bool {
	return __syscall(83, __buf(__addr(path)), 493, 0, 0, 0, 0) == 0
}

// Names of the entries of a directory in system order, or none when it cannot be listed.
fn __os_dir(path str) ?[]str {
	// O_RDONLY | O_DIRECTORY
	fd := __syscall(2, __buf(__addr(path)), 65536, 0, 0, 0, 0)
	if fd < 0 { return none }
	out := make([]str, 0)
	buf := make([]byte, 8192)
	b := __buf(__addr(buf))
	while true {
		n := __syscall(217, fd, b, 8192, 0, 0, 0)
		if n <= 0 { break }
		// Each record: inode, offset, record length (2 bytes at 16), type, name from byte 19.
		at := 0
		while at < n {
			s := __cstr(b + at + 19)
			if s != "." && s != ".." { out = append(out, s) }
			at += __ldb(b + at + 16) + __ldb(b + at + 17) * 256
		}
	}
	__os_close(fd)
	return out
}

// ---- sockets, used by std/http ----

// Nothing to prepare on Linux.
fn __os_net_start() bool {
	return true
}

// A TCP socket, or -1. SO_REUSEADDR lets a restarted server bind its port again at once.
fn __os_socket() int {
	s := __syscall(41, 2, 1, 6, 0, 0, 0)
	if s < 0 { return -1 }
	one := __scratch()
	__st(one, 1)
	__syscall(54, s, 1, 2, one, 4, 0)
	return s
}

// Binds to a 16-byte IPv4 address.
fn __os_bind(s int, addr []byte) bool {
	return __syscall(49, s, __buf(__addr(addr)), 16, 0, 0, 0) == 0
}

fn __os_listen(s int) bool {
	return __syscall(50, s, 64, 0, 0, 0, 0) == 0
}

// The next connection, or -1.
fn __os_accept(s int) int {
	while true {
		c := __syscall(43, s, 0, 0, 0, 0, 0)
		if c == -4 { continue }
		if c < 0 { return -1 }
		return c
	}
}

// Receives up to n bytes. Returns the count, 0 when the peer closed, negative on failure.
fn __os_recv(s int, p int, n int) int {
	while true {
		k := __syscall(45, s, p, n, 0, 0, 0)
		if k != -4 { return k }
	}
}

// Sends up to n bytes. Returns the count sent, or a negative value.
// MSG_NOSIGNAL: a peer that went away is an error, not a signal that ends the program.
fn __os_send(s int, p int, n int) int {
	while true {
		k := __syscall(44, s, p, n, 16384, 0, 0)
		if k != -4 { return k }
	}
}

// Ends the sending side of a connection.
fn __os_shutdown(s int) {
	__syscall(48, s, 1, 0, 0, 0, 0)
}

fn __os_sock_close(s int) {
	__syscall(3, s, 0, 0, 0, 0, 0)
}
