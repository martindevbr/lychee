// File access. import "std/fs"
// The __os_ functions come from std/os_windows.ly or std/os_linux.ly, by target.

fn read_file(path str) !str {
	h := __os_open(path, 0)
	if h == -1 { fail "cannot open ${path}" }
	n := __os_size(h)
	buf := make([]byte, n)
	done := 0
	while done < n {
		got := __os_read(h, __buf(__addr(buf)) + done, n - done)
		if got <= 0 { break }
		done += got
	}
	__os_close(h)
	if done < n { fail "cannot read ${path}" }
	return __as_str(buf)
}

fn write_file(path str, data str) ! {
	h := __os_open(path, 1)
	if h == -1 { fail "cannot create ${path}" }
	put := __os_put(h, __buf(__addr(data)), len(data))
	__os_close(h)
	if put != len(data) { fail "cannot write ${path}" }
}

fn file_exists(path str) bool {
	return __os_exists(path)
}

fn delete_file(path str) ! {
	if !__os_delete(path) { fail "cannot delete ${path}" }
}

// Adds data to the end of a file, creating it when missing.
fn append_file(path str, data str) ! {
	h := __os_open(path, 2)
	if h == -1 { fail "cannot open ${path}" }
	put := __os_put(h, __buf(__addr(data)), len(data))
	__os_close(h)
	if put != len(data) { fail "cannot write ${path}" }
}

fn make_dir(path str) ! {
	if !__os_mkdir(path) { fail "cannot create directory ${path}" }
}

// Names of the entries of a directory, sorted.
fn list_dir(path str) ![]str {
	if out := __os_dir(path) {
		sort_strs(out)
		return out
	}
	fail "cannot list ${path}"
}
