"""The loops of loops.lych next to C and Rust, in nanoseconds per step.

    python docs/bench/loops.py [--bytes] [name=program ...]    without programs: builds loops.lych and
                                                         loops.rs (and loops.c where gcc is)

--bytes takes bytes.lych and bytes.c, the loops over bytes and flags. The programs take turns, three rounds, on one processor; the best of each loop is shown. "Rust,
checked" is built with -C overflow-checks=on: it stops where Lychee stops.
"""
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).parent
ROOT = HERE.parent.parent
EXE = ".exe" if os.name == "nt" else ""


def build(d, what):
    lychee = os.environ.get("LYCHEE") or str(ROOT / "target" / "release" / ("lychee" + EXE))
    out = [("Lychee", d + "/ly" + EXE)]
    subprocess.run([lychee, "build", str(HERE / (what + ".lych")), "-o", out[0][1]], check=True, stdout=subprocess.DEVNULL)
    if shutil.which("gcc"):
        out.append(("C (gcc -O2)", d + "/c" + EXE))
        subprocess.run(["gcc", "-O2", str(HERE / (what + ".c")), "-lm", "-o", out[-1][1]], check=True)
    rustc = shutil.which("rustc") or os.path.expanduser("~/.cargo/bin/rustc")
    if os.path.exists(rustc) and what == "loops":
        for name, extra in (("Rust", []), ("Rust, checked", ["-C", "overflow-checks=on"])):
            out.append((name, d + "/r%d" % len(out) + EXE))
            subprocess.run([rustc, "-C", "opt-level=3", *extra, str(HERE / "loops.rs"), "-o", out[-1][1]], check=True)
    return out


def pin():
    """The processor that this process and the ones it starts stay on."""
    if os.name == "nt":
        import ctypes
        k = ctypes.windll.kernel32
        k.GetCurrentProcess.restype = ctypes.c_void_p
        k.SetProcessAffinityMask(ctypes.c_void_p(k.GetCurrentProcess()), 4)
    else:
        os.sched_setaffinity(0, {2})


def main():
    with tempfile.TemporaryDirectory() as d:
        named = [a for a in sys.argv[1:] if a != "--bytes"]
        progs = [tuple(a.rsplit("=", 1)) for a in named] or build(d, "bytes" if "--bytes" in sys.argv else "loops")
        pin()
        best, answers = {}, {}
        for r in range(3):
            for name, path in progs if r % 2 else progs[::-1]:
                for line in subprocess.run([os.path.abspath(path)], capture_output=True, text=True, check=True).stdout.splitlines():
                    loop, ns, answer = line.split()
                    best.setdefault(loop, {})[name] = min(float(ns), best.get(loop, {}).get(name, 1e18))
                    if answers.setdefault(loop, answer) != answer:
                        sys.exit("%s: %s gives %s, another one %s" % (loop, name, answer, answers[loop]))
        print("| Loop | " + " | ".join(n for n, _ in progs) + " |\n|---|" + "---|" * len(progs))
        for loop, row in best.items():
            print("| %s | %s |" % (loop, " | ".join(("%.3f" if "--bytes" in sys.argv else "%.2f") % row[n] for n, _ in progs)))


main()
