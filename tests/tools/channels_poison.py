"""Makes a wrong count of the holders of a channel visible at once.

    python tests/tools/channels_poison.py [--plant] [TEST...]

Runs tests with a library of its own (LYCHEE_STD) in which a channel that nobody holds any more is filled with a
pattern and never used again, a message that was received too, and in which each operation on a channel looks for
the pattern first: any use after that ends the program with the words USED AFTER ITS END. A count below 0 does so too.
Without names: the tests that use channels most, also inside of the library (servers, WebSockets, jobs, databases,
programs in the background), and then the tools in TOOLS, which build their programs with the same library.
proc_module is left out: it measures that channels give their memory back, which they do not here. --plant puts a mistake in, one reference let go of twice, to show that it is found.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
EXE = ".exe" if os.name == "nt" else ""
LYCHEE = os.path.join(ROOT, "target", "release", "lychee" + EXE)
TESTS = ["channels", "threads", "proc_open", "http_open", "http_serve", "ws", "web", "jobs", "log", "db_threads", "postgres", "attempt", "proc_pty", "acme", "acme_renew", "http_client", "net", "ai", "mail"]
TOOLS = [["web_threads.py"], ["web_beside.py"], ["db_storm.py"], ["db_threads.py"]]
CHECK = r'''
// Ends the program when the core of a channel is over, or was never one.
fn __chan_alive(core int) {
	n := __ld(core + 16)
	if n > 0 && n < 1000000000 { return }
	__eprint("CHANNEL USED AFTER ITS END, holders ${n}\n${__trace(__sp(), __pc(), false)}\n")
	__os_exit(99)
}

fn __chan_poison(core int, n int) {
	for i in 0..n / 8 { __st(core + i * 8, -2459565876494606883) }
}
'''


def patch(path, plant):
    s = open(path, encoding="utf-8").read()

    def sub(a, b, count=1):
        nonlocal s
        assert s.count(a) >= count, (a, s.count(a))
        s = s.replace(a, b)

    # Every way to a core from a channel object, and the list of a select.
    sub("\tcore := __ld(w)\n", "\tcore := __ld(w)\n\t__chan_alive(core)\n", 5)
    sub("\t\t\tcore := __ld(set + 8 + i * 8)\n", "\t\t\tcore := __ld(set + 8 + i * 8)\n\t\t\t__chan_alive(core)\n")
    sub("fn __chan_hold(core int) {\n", "fn __chan_hold(core int) {\n\t__chan_alive(core)\n")
    sub("fn __sel_leave(core int, b int) {\n", "fn __sel_leave(core int, b int) {\n\t__chan_alive(core)\n")
    was = "\tif __xadd(core + 16, -1) != 1 { return }\n"
    now = "\t__chan_alive(core)\n" + was
    if plant:
        # Now and then one more than there was.
        now = "\t__chan_alive(core)\n\tif __ld(core + 16) == 2 && __os_ticks() % 3 == 0 { __xadd(core + 16, -1) }\n" + was
    sub(was, now)
    # The block stays; that of std/ws is larger, and 96 bytes are in both.
    sub("\t\t__sfree(node)\n\t\tnode = next\n\t}\n\t__sfree(core)\n", "\t\t__chan_poison(node, 16)\n\t\tnode = next\n\t}\n\t__chan_poison(core, 96)\n")
    s += CHECK
    open(path, "w", encoding="utf-8", newline="\n").write(s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plant", action="store_true")
    ap.add_argument("--turns", type=int, default=1)
    ap.add_argument("tests", nargs="*")
    a = ap.parse_args()
    bad = 0
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        std = os.path.join(d, "std")
        shutil.copytree(os.path.join(ROOT, "std"), std)
        patch(os.path.join(std, "prelude_channels.lych"), a.plant)
        env = dict(os.environ, LYCHEE_STD=std, LYCHEE_HOST="127.0.0.1")
        found = 0
        for name in a.tests or TESTS:
            exe = os.path.join(d, name + EXE)
            r = subprocess.run([LYCHEE, "test", "tests/%s.lych" % name], cwd=ROOT, env=dict(env, LYCHEE_EXE=exe), capture_output=True, text=True, encoding="utf-8", errors="replace")
            if r.returncode != 0:
                print("FAIL %s does not build: %s" % (name, (r.stdout + r.stderr)[:600]))
                bad += 1
                continue
            if os.name != "nt":
                os.chmod(exe, 0o755)
            for _ in range(a.turns):
                try:
                    r = subprocess.run([exe], cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30 if a.plant else 300)
                    text = r.stdout + r.stderr
                    code = r.returncode
                except subprocess.TimeoutExpired as e:
                    text, code = "stood still", 1
                    # Others were waiting at a channel that is over.
                    found += a.plant
                hit = "USED AFTER ITS END" in text
                found += hit
                last = (re.findall(r"tests: .*", text) or ["no end"])[-1]
                if hit or code != 0:
                    bad += 1
                    at = text.find("CHANNEL USED")
                    print("FAIL %s: code %d, %s\n%s" % (name, code, last, text[at:at + 900] if hit else text[-900:]))
                else:
                    print("ok   %-14s %s" % (name, last))
                sys.stdout.flush()
        for t in [] if a.tests or a.plant else TOOLS:
            r = subprocess.run([sys.executable, os.path.join(ROOT, "tests", "tools", t[0])] + t[1:], cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
            text = r.stdout + r.stderr
            hit = "USED AFTER ITS END" in text
            bad += r.returncode != 0 or hit
            print("%s %s: %s" % ("FAIL" if r.returncode != 0 or hit else "ok  ", t[0], text.strip()[-900:] if r.returncode != 0 or hit else text.strip().split("\n")[-1]))
            sys.stdout.flush()
    if a.plant:
        print("planted: found in %d" % found)
        return found == 0
    print("channels with a pattern: %d failed" % bad)
    return bad != 0


if __name__ == "__main__":
    sys.exit(main())
