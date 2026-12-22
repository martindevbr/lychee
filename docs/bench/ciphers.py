"""ChaCha20-Poly1305 and AES-128-GCM of std/crypto against OpenSSL's, on messages of 16 KB.

    python docs/bench/ciphers.py [NAME=LYCHEE ...] [--rounds 25] [--openssl libcrypto-3-x64.dll]

Builds ciphers.lych with each compiler given (target/release/lychee alone, without any) and the
same loop over OpenSSL: ciphers.c with gcc on Linux, ciphers.rs with rustc on Windows, where
the library is by default the one beside the openssl of the PATH. They run in turns, each on
one processor, another one every round. Prints MB/s (10^6 bytes): the median of all turns of
25 ms, what the best tenth reached, and the best.
"""
import argparse
import os
import shutil
import statistics
import subprocess
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
WINDOWS = os.name == "nt"
EXE = ".exe" if WINDOWS else ""


def run(cmd, cpu):
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, text=True)
    if WINDOWS:
        import ctypes
        ctypes.windll.kernel32.SetProcessAffinityMask(int(p._handle), 1 << cpu)
    else:
        os.sched_setaffinity(p.pid, {cpu})
    out = p.communicate()[0]
    if p.returncode != 0:
        raise SystemExit("%s: exit code %d" % (cmd[0], p.returncode))
    return [int(x) for x in out.split()]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("compilers", nargs="*", default=["lychee=" + os.path.join(ROOT, "target", "release", "lychee" + EXE)])
    ap.add_argument("--rounds", type=int, default=25)
    ap.add_argument("--openssl")
    a = ap.parse_args()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        programs = {}
        for spec in a.compilers:
            name, path = spec.split("=", 1)
            out = os.path.join(tmp, name + EXE)
            subprocess.run([os.path.abspath(path), "build", os.path.join(HERE, "ciphers.lych"), "-o", out], check=True, stdout=subprocess.DEVNULL)
            programs[name] = [out], []
        out = os.path.join(tmp, "openssl-loop" + EXE)
        if WINDOWS:
            dll = a.openssl or os.path.join(os.path.dirname(shutil.which("openssl") or ""), "libcrypto-3-x64.dll")
            subprocess.run(["rustc", "-C", "opt-level=3", os.path.join(HERE, "ciphers.rs"), "-o", out], check=True)
            programs["openssl"] = [out], [dll]
        else:
            subprocess.run(["gcc", "-O2", os.path.join(HERE, "ciphers.c"), "-o", out, "-l:libcrypto.so.3"], check=True)
            programs["openssl"] = [out], []
        for what, title in (("chacha", "ChaCha20-Poly1305"), ("aes", "AES-128-GCM")):
            got = {name: [] for name in programs}
            for i in range(a.rounds):
                for name, (cmd, more) in programs.items():
                    got[name] += run(cmd + [what] + more, 2 * i % os.cpu_count())
            for name, v in got.items():
                v.sort()
                print("%-18s %-10s median %5.0f, best tenth %5d, best %5d MB/s" % (title, name, statistics.median(v), v[len(v) * 9 // 10], v[-1]))


if __name__ == "__main__":
    main()
