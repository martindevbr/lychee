"""Checks that built programs are loaded at a random address and still find their data.

    python tests/tools/check_aslr.py [path of lychee]

Linux chooses the address at every start. Windows chooses it once per file until the next
restart, so there several copies of the program are compared.
"""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
LYCHEE = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.join(ROOT, "target", "release", "lychee.exe" if os.name == "nt" else "lychee")
# String literals, function values and a shared enum value are the words to correct.
SOURCE = """enum Color {
	Red
	Blue(int)
}
fn twice(n int) int { return n * 2 }
fn name(c Color) str {
	match c {
		Red { return "red" }
		Blue(n) { return "blue ${n}" }
	}
}
fn main() {
	fs := [twice, twice]
	words := ["alpha", "beta"]
	f := fs[0]
	println(words[1], f(21), name(Red), name(Blue(3)))
	flush()
	read_line()
}
"""


def base_of(p, exe):
    if os.name != "nt":
        with open(f"/proc/{p.pid}/maps") as f:
            return min(int(l.split("-")[0], 16) for l in f if l.rstrip().endswith(os.path.basename(exe)))
    import ctypes
    from ctypes import wintypes as W
    psapi, k = ctypes.WinDLL("psapi"), ctypes.WinDLL("kernel32")
    k.OpenProcess.restype = W.HANDLE
    h = W.HANDLE(k.OpenProcess(0x0410, False, p.pid))
    mods, need = (W.HMODULE * 256)(), W.DWORD()
    assert psapi.EnumProcessModules(h, mods, ctypes.sizeof(mods), ctypes.byref(need))
    k.CloseHandle(h)
    return mods[0]


def main():
    bases = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        src = os.path.join(d, "a.lych")
        with open(src, "w", newline="\n") as f:
            f.write(SOURCE)
        first = os.path.join(d, "p.exe")
        subprocess.run([LYCHEE, "build", src, "-o", first], check=True, stdout=subprocess.DEVNULL)
        for i in range(8):
            exe = os.path.join(d, f"p{i}.exe")
            shutil.copy(first, exe)
            p = subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            line = p.stdout.readline().decode().strip()
            assert line == "beta 42 red blue 3", line
            bases.append(base_of(p, exe))
            p.communicate(b"\n")
            assert p.returncode == 0
    print("loaded at", ", ".join(hex(b) for b in bases[:4]), "...")
    assert len(set(bases)) >= 6, "the address is not random"
    assert max(bases) > 1 << 32, "the address is random in the low 4 GB only"


main()
