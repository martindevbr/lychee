// Operating system layer for Windows. Compiled into every program built for this target.
// std/os_linux.ly defines the same __os_ functions with the same signatures.

extern "kernel32.dll" fn GetStdHandle(n int) int
extern "kernel32.dll" fn WriteFile(h int, buf ptr, n int, written ptr, ov int) int
extern "kernel32.dll" fn ExitProcess(code int)
extern "kernel32.dll" fn VirtualAlloc(addr int, size int, kind int, prot int) int
extern "kernel32.dll" fn GetFileType(h int) int
extern "kernel32.dll" "GetCommandLineA" fn __cmdline() int
extern "kernel32.dll" "ReadFile" fn __read_std(h int, buf ptr, n int, got ptr, ov int) int
extern "kernel32.dll" "GetTickCount64" fn __ticks() int
extern "kernel32.dll" "GetSystemTimeAsFileTime" fn __filetime(out ptr)
extern "kernel32.dll" "Sleep" fn __sleep(ms int)
extern "kernel32.dll" "GetEnvironmentVariableA" fn __getenv(name ptr, buf ptr, n int) int

global __scr int

// Address of a small block that receives the byte counts of ReadFile and WriteFile.
fn __scratch() int {
	if __scr == 0 { __scr = __chunk(16) }
	return __scr
}

// ---- process ----

// Zeroed pages from the system, or 0.
fn __os_pages(size int) int {
	return VirtualAlloc(0, size, 12288, 4)
}

// Writes to standard output (fd 1) or standard error (fd 2).
fn __os_write(fd int, p int, n int) {
	WriteFile(GetStdHandle(-10 - fd), p, n, __scratch(), 0)
}

fn __os_exit(code int) {
	ExitProcess(code)
}

// True when standard output is a console.
fn __os_tty() bool {
	return GetFileType(GetStdHandle(-11)) == 2
}

// Command line arguments, without the program name.
fn __os_args() []str {
	p := __cmdline()
	out := make([]str, 0)
	cur := make([]byte, 0)
	quoted := false
	started := false
	i := 0
	while true {
		c := __ldb(p + i)
		if c == 0 { break }
		if c == 34 {
			quoted = !quoted
			started = true
		} else if (c == 32 || c == 9) && !quoted {
			if started {
				append(out, str(cur))
				cur = make([]byte, 0)
				started = false
			}
		} else {
			append(cur, byte(c))
			started = true
		}
		i += 1
	}
	if started { append(out, str(cur)) }
	if len(out) > 0 { remove(out, 0) }
	return out
}

// Reads up to n bytes from standard input. Returns the count, 0 at the end of input.
fn __os_stdin(p int, n int) int {
	got := __scratch()
	if __read_std(GetStdHandle(-10), p, n, got, 0) == 0 { return 0 }
	return __ld(got)
}

extern "kernel32.dll" "QueryPerformanceCounter" fn __perf_count(out ptr) int
extern "kernel32.dll" "QueryPerformanceFrequency" fn __perf_freq(out ptr) int

// Milliseconds on a clock that never goes back, with sub-millisecond source resolution.
fn __os_ticks() int {
	buf := make([]int, 2)
	if __perf_freq(buf) == 0 || buf[0] == 0 { return __ticks() }
	freq := buf[0]
	__perf_count(buf)
	return buf[0] / freq * 1000 + buf[0] % freq * 1000 / freq
}

// Seconds since 1970-01-01 UTC.
fn __os_unix_time() int {
	ft := make([]int, 1)
	__filetime(ft)
	return ft[0] / 10000000 - 11644473600
}

fn __os_sleep(ms int) {
	__sleep(ms)
}

fn __os_env(name str) ?str {
	buf := make([]byte, 4096)
	n := __getenv(name, buf, 4096)
	if n == 0 || n >= 4096 { return none }
	return str(buf)[..n]
}

// ---- files, used by std/fs ----

extern "kernel32.dll" "CreateFileA" fn __create_file(name ptr, access int, share int, sec int, disp int, flags int, tmpl int) int
extern "kernel32.dll" "ReadFile" fn __read_file(h int, buf int, n int, got ptr, ov int) int
extern "kernel32.dll" "GetFileSizeEx" fn __file_size(h int, size ptr) int
extern "kernel32.dll" "CloseHandle" fn __close_handle(h int) int
extern "kernel32.dll" "DeleteFileA" fn __delete_file(name ptr) int
extern "kernel32.dll" "CreateDirectoryA" fn __create_dir(name ptr, sec int) int
extern "kernel32.dll" "FindFirstFileA" fn __find_first(pattern ptr, data ptr) int
extern "kernel32.dll" "FindNextFileA" fn __find_next(h int, data ptr) int
extern "kernel32.dll" "FindClose" fn __find_close(h int) int
extern "kernel32.dll" "SetFilePointer" fn __seek(h int, lo int, hi int, method int) int

// Opens a file and returns its handle, or -1. Mode 0 reads, 1 creates or truncates
// for writing, 2 writes at the end and creates the file when missing.
fn __os_open(path str, mode int) int {
	if mode == 0 { return __create_file(path, 0x80000000, 1, 0, 3, 128, 0) }
	if mode == 1 { return __create_file(path, 0x40000000, 0, 0, 2, 128, 0) }
	h := __create_file(path, 0x40000000, 0, 0, 4, 128, 0)
	if h != -1 { __seek(h, 0, 0, 2) }
	return h
}

fn __os_size(h int) int {
	size := make([]int, 1)
	__file_size(h, size)
	return size[0]
}

// Reads up to n bytes. Returns the count, 0 at the end of the file or on failure.
fn __os_read(h int, p int, n int) int {
	got := __scratch()
	if __read_file(h, p, n, got, 0) == 0 { return 0 }
	return __ld(got)
}

// Writes n bytes. Returns the count written, or -1.
fn __os_put(h int, p int, n int) int {
	got := __scratch()
	if WriteFile(h, p, n, got, 0) == 0 { return -1 }
	return __ld(got)
}

fn __os_close(h int) {
	__close_handle(h)
}

// True when path is a file that can be opened for reading.
fn __os_exists(path str) bool {
	h := __create_file(path, 0x80000000, 3, 0, 3, 128, 0)
	if h == -1 { return false }
	__close_handle(h)
	return true
}

fn __os_delete(path str) bool {
	return __delete_file(path) != 0
}

fn __os_mkdir(path str) bool {
	return __create_dir(path, 0) != 0
}

// Names of the entries of a directory in system order, or none when it cannot be listed.
fn __os_dir(path str) ?[]str {
	data := make([]byte, 320)
	h := __find_first("${path}/*", data)
	if h == -1 { return none }
	out := make([]str, 0)
	while true {
		name := make([]byte, 0)
		i := 44
		while data[i] != 0 {
			append(name, data[i])
			i += 1
		}
		s := str(name)
		if s != "." && s != ".." { append(out, s) }
		if __find_next(h, data) == 0 { break }
	}
	__find_close(h)
	return out
}

// ---- sockets, used by std/http ----

extern "ws2_32.dll" "WSAStartup" fn __wsa_startup(ver int, data ptr) i32
extern "ws2_32.dll" "socket" fn __socket(af int, kind int, proto int) int
extern "ws2_32.dll" "bind" fn __bind(s int, addr ptr, n int) i32
extern "ws2_32.dll" "listen" fn __listen(s int, backlog int) i32
extern "ws2_32.dll" "accept" fn __accept(s int, addr int, n int) int
extern "ws2_32.dll" "recv" fn __recv(s int, buf int, n int, flags int) i32
extern "ws2_32.dll" "send" fn __send(s int, buf int, n int, flags int) i32
extern "ws2_32.dll" "shutdown" fn __shutdown(s int, how int) i32
extern "ws2_32.dll" "closesocket" fn __closesocket(s int) i32

// Prepares the network library. Returns false on failure.
fn __os_net_start() bool {
	wsa := make([]byte, 512)
	return __wsa_startup(0x202, wsa) == 0
}

// A TCP socket, or -1.
fn __os_socket() int {
	return __socket(2, 1, 6)
}

// Binds to a 16-byte IPv4 address.
fn __os_bind(s int, addr []byte) bool {
	return __bind(s, addr, 16) == 0
}

fn __os_listen(s int) bool {
	return __listen(s, 64) == 0
}

// The next connection, or -1.
fn __os_accept(s int) int {
	return __accept(s, 0, 0)
}

// Receives up to n bytes. Returns the count, 0 when the peer closed, negative on failure.
fn __os_recv(s int, p int, n int) int {
	return __recv(s, p, n, 0)
}

// Sends up to n bytes. Returns the count sent, or a negative value.
fn __os_send(s int, p int, n int) int {
	return __send(s, p, n, 0)
}

// Ends the sending side of a connection.
fn __os_shutdown(s int) {
	__shutdown(s, 1)
}

fn __os_sock_close(s int) {
	__closesocket(s)
}
