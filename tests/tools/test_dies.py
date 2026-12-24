"""`lychee test` names the test that ran when the program ended, whatever ended it.

    python tests/tools/test_dies.py [target/release/lychee]
"""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
EXE = ".exe" if os.name == "nt" else ""
PROGRAM = r'''
import "std/proc"

test "before" { println("printed before") }

test "a \"bad\" one" {
	BODY
}

test "never" { println("never") }
'''
# How the program ends: the code, and what stands in the message.
WAYS = {
    'exit(7)': (7, "code 7"),
    'exit(0)': (1, "code 0"),
    'xs := [1]\n\tprintln(xs[len(args()) + 1])': (2, "code 2"),
    'println(run(["taskkill", "/f", "/pid", "${proc_id()}"])?)\n\tsleep(5000)' if os.name == "nt" else 'println(run(["kill", "-9", "${proc_id()}"])?)\n\tsleep(5000)': (1, "code "),
}


def main():
    lychee = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "target", "release", "lychee" + EXE))
    bad = 0
    with tempfile.TemporaryDirectory() as d:
        for body, (code, words) in WAYS.items():
            with open(os.path.join(d, "t.lych"), "w", encoding="utf-8", newline="\n") as f:
                f.write(PROGRAM.replace("BODY", body))
            r = subprocess.run([lychee, "test", "t.lych"], cwd=d, capture_output=True, text=True, timeout=60)
            want = f'the program ended with {words}'
            if r.returncode != code or "printed before" not in r.stdout or want not in r.stderr or 'in the test "a "bad" one"' not in r.stderr or "never" in r.stdout:
                bad += 1
                print(f"FAIL {body!r}: code {r.returncode}, output {r.stdout!r}, errors {r.stderr!r}")
        with open(os.path.join(d, "t.lych"), "w", encoding="utf-8", newline="\n") as f:
            f.write('test "fails" { assert 1 == 2 }\ntest "passes" { }\n')
        r = subprocess.run([lychee, "test", "t.lych"], cwd=d, capture_output=True, text=True, timeout=60)
        if r.returncode != 1 or r.stderr or "1 passed, 1 failed" not in r.stdout:
            bad += 1
            print(f"FAIL a test that fails: {r}")
        with open(os.path.join(d, "t.lych"), "w", encoding="utf-8", newline="\n") as f:
            f.write('test "" { exit(0) }\n')
        r = subprocess.run([lychee, "test", "t.lych"], cwd=d, capture_output=True, text=True, timeout=60)
        if r.returncode == 0:
            bad += 1
            print("FAIL a test without a name that ends the program with code 0 counts as passed")
        # Where no file tells which test ran, the program itself says it.
        with open(os.path.join(d, "t.lych"), "w", encoding="utf-8", newline="\n") as f:
            f.write('test "leaves" { exit(0) }\ntest "never" { println("never") }\n')
        ways = [(["test", "--target", "wasm", "t.lych"], {}), (["test", "t.lych"], {"LYCHEE_INTERP": "1"})]
        for line, more in ways:
            if "wasm" in line and not shutil.which("node"):
                continue
            r = subprocess.run([lychee, *line], cwd=d, capture_output=True, text=True, timeout=60, env=dict(os.environ, **more))
            if r.returncode != 1 or 'ended with code 0 in the test "leaves"' not in r.stderr or "never" in r.stdout:
                bad += 1
                print(f"FAIL {line} {more}: {r}")
    print(f"tests that die: {len(WAYS) + 2 - bad} of {len(WAYS) + 2} as they should")
    return bad != 0


if __name__ == "__main__":
    sys.exit(main())
