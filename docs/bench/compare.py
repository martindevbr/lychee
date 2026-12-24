"""Builds the CPU benchmarks in every language found on this machine, checks that they print
the same thing, times them and writes the results as JSON.

    python docs/bench/compare.py                  all benchmarks, 15 runs each
    python docs/bench/compare.py --runs 21 --only numbers,trees
    python docs/bench/compare.py --skip-parallel --langs Lychee,Rust,Go

Run it from the repository root on Windows or Linux. It writes
docs/bench/results/<windows|linux>.json, which docs/charts/make_charts.py reads.

What is timed: the whole process, from start to exit, including the start-up of the runtime
(the JVM, Node, the Python interpreter) and its JIT warm-up. `hello` shows that start-up cost
alone. Each run is confined to one logical processor before the program starts (Windows: the
process is created suspended, given an affinity mask and high priority, then resumed; Linux:
sched_setaffinity before exec), so runtimes size their thread pools for one core. Runs of the
languages are interleaved, so that a change in the laptop's clock speed hits all of them alike.
The median of the runs is the figure reported. `parallel` is timed separately with 1 to 12
threads, as docs/bench/par_time.py does.

Toolchains are found on PATH, or given with environment variables: LYCHEE, RUSTC, GO, GCC,
CLANG, NODE, JAVA, JAVAC, PYTHON. Nothing is installed by this script.
"""
import argparse
import datetime
import json
import os
import pathlib
import platform
import shutil
import statistics
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
BENCH = ROOT / "docs" / "bench"
WINDOWS = os.name == "nt"
EXE = ".exe" if WINDOWS else ""
BENCHES = ["hello", "numbers", "trees", "words", "pipeline"]
THREADS = [1, 2, 4, 8, 12]


def find(env, *names, extra=()):
    if os.environ.get(env):
        return os.environ[env]
    for n in names:
        p = shutil.which(n)
        if p:
            return p
    for p in extra:
        p = pathlib.Path(os.path.expanduser(str(p)))
        if p.exists():
            return str(p)
    return None


def tools():
    home = pathlib.Path.home()
    return {
        "lychee": find("LYCHEE", extra=[ROOT / "target" / "release" / f"lychee{EXE}"]) or find("LYCHEE", "lychee"),
        "rustc": find("RUSTC", "rustc", extra=[home / "lychee-bench" / "cargo" / "bin" / "rustc"]),
        "go": find("GO", "go", extra=[ROOT / "target" / "tools" / "gowin" / "go" / "bin" / "go.exe", home / "lychee-bench" / "go" / "bin" / "go"]),
        "gcc": find("GCC", "gcc"),
        "clang": find("CLANG", "clang"),
        "node": find("NODE", "node"),
        "java": find("JAVA", "java"),
        "javac": find("JAVAC", "javac"),
        "python": os.environ.get("PYTHON") or sys.executable,
    }


def version(cmd):
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        text = (out.stdout or out.stderr).strip().splitlines()
        return text[0] if text else "?"
    except OSError:
        return "?"


def python_source(b):
    # numbers.py would hide the standard module `numbers` from the scripts in this folder.
    p = BENCH / f"{b}.py"
    return p if p.exists() else BENCH / f"{b}_bench.py"


def languages(t):
    """name -> (version, source pattern, build(src, out) -> command or None, run(out, bench) -> argv)"""
    langs = {}
    if t["lychee"]:
        langs["Lychee"] = (version([t["lychee"], "version"]), "{b}.lych", lambda s, o: [t["lychee"], "build", s, "-o", o + EXE], lambda o, b: [o + EXE])
    if t["gcc"]:
        langs["C (gcc)"] = (version([t["gcc"], "--version"]), "{b}.c", lambda s, o: [t["gcc"], "-O2", "-pthread", s, "-o", o + EXE], lambda o, b: [o + EXE])
    if t["clang"]:
        langs["C (clang)"] = (version([t["clang"], "--version"]), "{b}.c", lambda s, o: [t["clang"], "-O2", "-pthread", s, "-o", o + EXE], lambda o, b: [o + EXE])
    if t["rustc"]:
        langs["Rust"] = (version([t["rustc"], "--version"]), "{b}.rs", lambda s, o: [t["rustc"], "-C", "opt-level=3", s, "-o", o + EXE], lambda o, b: [o + EXE])
    if t["go"]:
        langs["Go"] = (version([t["go"], "version"]), "{b}.go", lambda s, o: [t["go"], "build", "-o", o + EXE, s], lambda o, b: [o + EXE])
    if t["java"] and t["javac"]:
        langs["Java"] = (version([t["java"], "--version"]), "{B}.java", lambda s, o: [t["javac"], "-d", o, s], lambda o, b: [t["java"], "-cp", o, b.capitalize()])
    if t["node"]:
        langs["JavaScript"] = (version([t["node"], "--version"]), "{b}.js", None, lambda o, b: [t["node"], o + ".js"])
    langs["Python"] = (version([t["python"], "--version"]), "{b}.py", None, lambda o, b: [t["python"], o + ".py"])
    return langs


# ---- starting a process on one core -------------------------------------------------------

if WINDOWS:
    import ctypes

    k32 = ctypes.windll.kernel32
    ntdll = ctypes.windll.ntdll
    CREATE_SUSPENDED = 0x4
    HIGH_PRIORITY_CLASS = 0x80

    def start(argv, mask, stdout):
        p = subprocess.Popen(argv, stdout=stdout, creationflags=CREATE_SUSPENDED | HIGH_PRIORITY_CLASS)
        k32.SetProcessAffinityMask(int(p._handle), mask)
        ntdll.NtResumeProcess(int(p._handle))
        return p
else:
    def start(argv, mask, stdout):
        cpus = {i for i in range(64) if mask >> i & 1}
        return subprocess.Popen(argv, stdout=stdout, preexec_fn=lambda: os.sched_setaffinity(0, cpus))


def timed(argv, mask, capture=False):
    t0 = time.perf_counter()
    p = start(argv, mask, subprocess.PIPE if capture else subprocess.DEVNULL)
    out = p.communicate()[0]
    elapsed = time.perf_counter() - t0
    if p.returncode != 0:
        raise RuntimeError(f"{argv} exited with {p.returncode}")
    return elapsed, (out.decode().replace("\r\n", "\n").strip() if capture else None)


# ---- machine description ------------------------------------------------------------------

def machine():
    cpu = platform.processor()
    if WINDOWS:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
            cpu = winreg.QueryValueEx(k, "ProcessorNameString")[0].strip()
        osname = f"Windows {platform.release()} (build {platform.version()})"
    else:
        for line in open("/proc/cpuinfo"):
            if line.startswith("model name"):
                cpu = line.split(":", 1)[1].strip()
                break
        distro = ""
        if os.path.exists("/etc/os-release"):
            for line in open("/etc/os-release"):
                if line.startswith("PRETTY_NAME="):
                    distro = line.split("=", 1)[1].strip().strip('"')
        wsl = "WSL 2, " if "microsoft" in platform.release().lower() else ""
        osname = f"Linux ({wsl}{distro}, kernel {platform.release()})"
    return {"cpu": cpu, "os": osname, "logical_processors": os.cpu_count()}


# ---- main ---------------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=15)
    ap.add_argument("--par-runs", type=int, default=15)
    ap.add_argument("--only", default=",".join(BENCHES + ["parallel"]))
    ap.add_argument("--langs", default="")
    ap.add_argument("--skip-parallel", action="store_true")
    ap.add_argument("--build-dir", default=str(ROOT / "target" / "bench" / ("windows" if WINDOWS else "linux")))
    ap.add_argument("--out", default=str(BENCH / "results" / ("windows.json" if WINDOWS else "linux.json")))
    ap.add_argument("--pause", type=float, default=0, help="seconds without work before each single-core run: under WSL 2 memory costs more then")
    ap.add_argument("--core", type=int, default=2, help="logical processor for single-core runs")
    a = ap.parse_args()

    only = a.only.split(",")
    if a.skip_parallel and "parallel" in only:
        only.remove("parallel")
    langs = languages(tools())
    if a.langs:
        langs = {k: v for k, v in langs.items() if k in a.langs.split(",")}
    build = pathlib.Path(a.build_dir)
    build.mkdir(parents=True, exist_ok=True)

    out_path = pathlib.Path(a.out)
    result = json.loads(out_path.read_text()) if out_path.exists() else {}
    result.update({
        "machine": machine(),
        "date": datetime.date.today().isoformat(),
        "runs": a.runs,
        "core": a.core,
        "pause_s": a.pause,
    })
    result.setdefault("versions", {}).update({k: v[0] for k, v in langs.items()})
    result.setdefault("bench", {})
    result.setdefault("parallel", {})
    print(result["machine"], flush=True)
    for k, v in langs.items():
        print(f"  {k:11} {v[0]}", flush=True)

    # Build every program and check that each one prints what the Lychee one prints.
    programs = {}
    for b in only:
        programs[b] = {}
        for name, (_, pattern, compile_, run) in langs.items():
            src = BENCH / pattern.format(b=b, B=b.capitalize())
            if name == "Python":
                src = python_source(b)
            if not src.exists():
                continue
            tag = name.split(" ")[-1].strip("()").lower()
            target = str(build / f"{b}_{tag}")
            if not compile_:
                # Interpreted: copy the source next to the built programs, so that every
                # language starts from the same disk.
                shutil.copy(src, target + src.suffix)
            else:
                c = subprocess.run(compile_(str(src), target), capture_output=True, text=True)
                if c.returncode != 0:
                    print(f"build failed: {b} {name}\n{c.stdout}{c.stderr}", flush=True)
                    continue
            programs[b][name] = run(target, b)
    mask1 = 1 << a.core
    for b in [x for x in only if x != "parallel"]:
        outputs = {}
        for name, argv in programs[b].items():
            outputs[name] = timed(argv, mask1, capture=True)[1]
        expected = outputs.get("Lychee", next(iter(outputs.values()), None))
        for name, o in outputs.items():
            if o != expected:
                print(f"OUTPUT DIFFERS: {b} {name}: {o!r} expected {expected!r}", flush=True)
                del programs[b][name]
        times = {name: [] for name in programs[b]}
        for r in range(a.runs):
            for name, argv in programs[b].items():
                time.sleep(a.pause)
                times[name].append(timed(argv, mask1)[0] * 1000)
        row = {}
        for name, ts in times.items():
            row[name] = {"median_ms": round(statistics.median(ts), 2), "best_ms": round(min(ts), 2), "runs": len(ts)}
            print(f"{b:9} {name:11} median {statistics.median(ts):9.1f} ms   best {min(ts):9.1f} ms", flush=True)
        result["bench"][b] = {"output": expected, "results": row}
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(result, indent=1) + "\n", newline="\n")

    if "parallel" in only:
        expected = None
        # In turns as well: with 4 threads on the 4 cores of the first 8 processors, whatever else
        # runs puts two threads on one core, and a run takes up to half as long again.
        rows = {name: {t: [] for t in (THREADS if name != "Python" else [12])} for name in programs["parallel"]}
        for t in THREADS:
            mask = 0xFF if t <= 8 else 0xFFF
            for k in range(a.par_runs):
                names = [n for n in rows if t in rows[n]]
                for name in names[k % len(names):] + names[:k % len(names)]:
                    s, o = timed(programs["parallel"][name] + [str(t)], mask, capture=True)
                    expected = expected or o
                    if o != expected:
                        raise RuntimeError(f"parallel {name}: {o} != {expected}")
                    rows[name][t].append(s)
        for name, row in rows.items():
            for t, ts in row.items():
                print(f"parallel  {name:11} {t:2} threads  median {statistics.median(ts):7.3f} s   best {min(ts):7.3f} s", flush=True)
            result["parallel"][name] = {str(t): round(statistics.median(ts), 4) for t, ts in row.items()}
        result["parallel_output"] = expected
        result["parallel_runs"] = a.par_runs
        out_path.write_text(json.dumps(result, indent=1) + "\n", newline="\n")
    print(f"wrote {out_path}")


if __name__ == "__main__":
    main()
