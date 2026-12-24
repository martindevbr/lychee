"""What happens to a program when something goes wrong in a function that the system calls, or in a DLL.

    python tests/tools/callbacks.py [target/release/lychee.exe]

Windows only: `extern` names functions of a DLL. The functions that go right are tested by
tests/windows/callbacks.lych.
"""
import os
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PROGRAM = r'''
import "std/http"

extern "msvcrt.dll" "qsort" fn qsort(p ptr, n int, size int, f fn(int, int) int)
extern "kernel32.dll" "RtlMoveMemory" fn peek(to ptr, from int, n int)
extern "kernel32.dll" "RtlMoveMemory" fn copy_to(to int, from ptr, n int)
extern "kernel32.dll" "CreateThread" fn thread(a int, b int, f fn(int) int, x int, y int, z int) int
extern "kernel32.dll" "WaitForSingleObject" fn wait_for(h int, ms int) int

extern "kernel32.dll" "RaiseException" fn raise(code int, flags int, n int, p int)
extern "kernel32.dll" "lstrlenA" fn length(p int) i32

extern "kernel32.dll" "FlsAlloc" fn local_slot(f fn(int)) i32
extern "kernel32.dll" "FlsSetValue" fn set_local(slot int, v int) i32

fn over(v int) {
	println("over ${v}")
	print("and out")
}

fn down(a int, b int) int {
	qsort([1, 2], 2, 8, down)
	return 0
}

fn at(p int) int {
	b := [0]
	peek(b, p, 8)
	return b[0]
}

fn deep(n int) int {
	if n < 0 { return n }
	return deep(n + 1) + 1
}

fn wrong(a int, b int) int {
	xs := [1, 2]
	return xs[at(a) + 5]
}

fn too_deep(a int, b int) int { return deep(0) }

fn ends(a int, b int) int {
	println("bye")
	exit(7)
}

fn alone(p int) int {
	println("not here")
	return 0
}

fn sort_wrong() {
	xs := [5, 3, 4]
	qsort(xs, 3, 8, wrong)
	println("after")
}

fn handle(req Request) !Response {
	sort_wrong()
	return Response{body: "never"}
}

fn main() ! {
	mode := args()[0]
	if mode == "index" { sort_wrong() }
	if mode == "stack" { qsort([5, 3, 4], 3, 8, too_deep) }
	if mode == "exit" { qsort([5, 3, 4], 3, 8, ends) }
	if mode == "thread" { wait_for(thread(0, 0, alone, 0, 0, 0), -1) }
	if mode == "last words" {
		wait(spawn((slot int) => { set_local(slot, 7) }, local_slot(over)))
		return
	}
	if mode == "through" { qsort([1, 2], 2, 8, down) }
	if mode == "literal" { println("................................") }
	if mode == "read" { println(at(4660)) }
	if mode == "write" { copy_to(4660, [1], 8) }
	if mode == "raise" { raise(0xE0001234, 0, 0, 0) }
	if mode == "spawned" { wait(spawn(() => println(at(4660)))) }
	if mode == "inside" {
		qsort([5, 3, 4], 3, 8, (a, b) => at(4660))
	}
	// The DLL looks after this one itself.
	if mode == "handled" { println(length(4660)) }
	if mode == "server" {
		spawn(() => {
			while true {
				if port := maybe_port() {
					http_get("http://127.0.0.1:${port}/") or return
					return
				}
				sleep(10)
			}
		})
		http_serve(0, handle)?
	}
	println("end")
}

fn maybe_port() ?int {
	return http_port() or return none
}
'''
# Per way: the exit code, what standard output and standard error have to hold.
WAYS = {
    "index": (2, "", ["index out of bounds", "at wrong (main.lych:"]),
    "stack": (2, "", ["stack overflow in deep", "at too_deep (main.lych:"]),
    "exit": (7, "bye", []),
    "thread": (2, "", ["on a thread of its own"]),
    # Faults inside a DLL: where, and the call in the program that led there.
    "read": (2, "", ["reading at 0x1234, in ", ".dll at 0x", "at at (main.lych:", "at main (main.lych:"]),
    "write": (2, "", ["writing at 0x1234, in ", "at main (main.lych:"]),
    "raise": (2, "", ["exception 0xe0001234, in ", "at main (main.lych:"]),
    "spawned": (2, "", ["reading at 0x1234", "at at (main.lych:"]),
    "inside": (2, "", ["reading at 0x1234", "at function literal (main.lych:"]),
    "handled": (0, "0\nend", []),
    # Printed by a callback when its thread is over.
    "last words": (0, "over 7\nand out", []),
    # The stack ends in the DLL or in the program, and the function is named either way.
    "through": (2, "", ["stack overflow in down", "at down"]),
    "literal": (0, "................................\nend", []),
    # No recover point beyond the frames of the system: the program ends, and the server with it.
    "server": (2, "", ["index out of bounds", "at wrong (main.lych:"]),
}


def main():
    lychee = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "target", "release", "lychee.exe"))
    bad = 0
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, "main.lych"), "w", encoding="utf-8", newline="\n") as f:
            f.write(PROGRAM)
        subprocess.run([lychee, "build", "main.lych", "-o", "main.exe"], cwd=d, check=True)
        for way, (code, out, err) in WAYS.items():
            r = subprocess.run([os.path.join(d, "main.exe"), way], cwd=d, capture_output=True, text=True, timeout=60,
                               env=dict(os.environ, LYCHEE_HOST="127.0.0.1"))
            if r.returncode != code or r.stdout.strip() != out or not all(e in r.stderr for e in err):
                bad += 1
                print(f"FAIL {way}: code {r.returncode}, output {r.stdout!r}, errors {r.stderr!r}")
    print(f"callbacks: {len(WAYS) - bad} of {len(WAYS)} ways end as they should")
    return bad != 0


if __name__ == "__main__":
    sys.exit(main())
