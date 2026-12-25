"""Runs WebAssembly programs in a browser without a window: the page of examples/browser, with a
task added as a user would, a program that stops on an error, and one with threads.

    python tests/tools/wasm_browser.py

Uses Chrome, Chromium or Edge, whichever is found (BROWSER names another), with a profile of
its own, and a server on 127.0.0.1 only. Without a browser it says so and succeeds.
"""
import ctypes
import functools
import html
import http.server
import os
import queue
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading

import wasm

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"

ERROR = """fn third(xs []int, i int) int {
	if i > 5 { print("far ") }
	print(i, "")
	return xs[i]
}
fn main() {
	println("before", 2.5, args(), time_ms() >= 0, unix_time() > 1700000000, random(5) < 5)
	xs := [1, 2]
	println(third(xs, 1))
	for i in 0..9 {
		println(third(xs, i))
	}
}
"""


# The callback comes while main waits, a thread computes, and the page goes on in the meantime.
THREADS = """import "std/js"
struct Job {
	n chan int
	out chan int
}
fn work(j Job) {
	t := 0
	for i in 0..(recv(j.n) or 0) { t = (t + i * i) % 1000003 }
	send(j.out, t)
}
fn main() {
	c := make(chan int)
	js_on("setTimeout(() => back('x'), 50)", [], _ => { send(c, 7) })
	println("callback:", recv(c) or 0)
	j := Job{n: make(chan int, 1), out: make(chan int)}
	t := spawn(work, j)
	send(j.n, 30000000)
	println("thread:", recv(j.out) or 0)
	wait(t)
	println("the page went on:", (parse_int(js("return frames_", [])) or 0) > 3)
	js_on("setTimeout(() => back('later'), 20)", [], s => {
		spawn((c chan int) => { send(c, 5) }, c)
		println(s, recv(c) or 0)
	})
}
"""


class Handler(http.server.SimpleHTTPRequestHandler):
    """Serves the files, and takes the text that a page sends when it is done."""
    def log_message(self, *a):
        pass

    def do_POST(self):
        self.server.result.put(self.rfile.read(int(self.headers["Content-Length"])).decode())
        self.send_response(204)
        self.end_headers()


# Sends the page 4.5 seconds after it was loaded.
SEND = "<script>setTimeout(() => fetch('/done', {method: 'POST', body: document.documentElement.outerHTML}), 4500)</script>"


def browser():
    names = [os.environ.get("BROWSER", ""), "google-chrome", "chromium", "chromium-browser", CHROME, EDGE]
    return next((p for p in (shutil.which(n) for n in names if n) if p), None)


def _ends_with_us():
    """In the child, before the browser: the system ends it when this program is gone, however
    that happened (PR_SET_PDEATHSIG)."""
    ctypes.CDLL(None).prctl(1, signal.SIGKILL)


def page(exe, server, path, d):
    """The text of a page some seconds after it was loaded."""
    # A group of its own on Linux: a browser is many processes, and none may stay.
    own = {"start_new_session": True, "preexec_fn": _ends_with_us} if sys.platform.startswith("linux") else {}
    p = subprocess.Popen([exe, "--headless=new", "--disable-gpu", "--no-first-run", "--no-sandbox", f"--user-data-dir={d}", f"http://127.0.0.1:{server.server_address[1]}/{path}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **own)
    try:
        return server.result.get(timeout=90)
    except queue.Empty:
        sys.exit(f"the browser sent nothing back from {path} in 90 seconds")
    finally:
        if own:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        p.kill()
        p.wait()


def main():
    # Ended by somebody, as by timeout(1): the way out goes through `finally`.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    exe = browser()
    if not exe:
        print("no browser found: nothing tested")
        return
    bad = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        site = os.path.join(d, "site")
        shutil.copytree(os.path.join(wasm.ROOT, "examples", "browser"), site)
        err = wasm.build("examples/browser/tasks.lych", os.path.join(site, "tasks.wasm"))
        # What a user does, once the list of the server is there.
        with open(os.path.join(site, "index.html"), encoding="utf-8") as f:
            src = f.read()
        user = "<script>setTimeout(() => { const f = document.getElementById('form'); f.task.value = ' buy \u00e7a <b> '; f.requestSubmit() }, 2000)</script>\n"
        with open(os.path.join(site, "index.html"), "w", encoding="utf-8") as f:
            f.write(src.replace("</html>", user + SEND + "</html>"))
        with open(os.path.join(site, "error.lych"), "w", encoding="utf-8", newline="\n") as f:
            f.write(ERROR)
        err += wasm.build(os.path.join(site, "error.lych"), os.path.join(site, "error.wasm"))
        with open(os.path.join(site, "threads.lych"), "w", encoding="utf-8", newline="\n") as f:
            f.write(THREADS)
        err += wasm.build(os.path.join(site, "threads.lych"), os.path.join(site, "threads.wasm"))
        if err:
            sys.exit(err)
        with open(os.path.join(site, "threads.html"), "w", encoding="utf-8") as f:
            f.write("<!doctype html><pre id=output></pre><script>frames_ = 0; setInterval(() => frames_++, 10)</script><script src=threads.js></script>" + SEND)
        with open(os.path.join(site, "error.html"), "w", encoding="utf-8") as f:
            f.write("<!doctype html><pre id=output></pre><script>LYCHEE = {args: ['x']}</script><script src=error.js></script>" + SEND)
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=site))
        server.result = queue.Queue()
        threading.Thread(target=server.serve_forever, daemon=True).start()
        got = page(exe, server, "index.html", os.path.join(d, "profile"))
        items = [html.unescape(x) for x in re.findall(r"<li>(.*?)</li>", got)]
        if items != ["water the plants", "call Ana", "buy \u00e7a <b>"]:
            bad.append(f"the list is {items}")
        if ">3 tasks<" not in got:
            bad.append("the count is wrong")
        if not re.search(r'id="time">[3-5] s<', got):
            bad.append("the timer did not run")
        got = page(exe, server, "error.html", os.path.join(d, "profile"))
        out = html.unescape("".join(re.findall(r"<pre[^>]*>(.*?)</pre>", got, re.S)))
        exe2 = os.path.join(d, "error.exe")
        subprocess.run([wasm.LYCHEE, "build", os.path.join(site, "error.lych"), "-o", exe2], check=True, capture_output=True)
        want = subprocess.run([exe2, "x"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT).stdout.decode()
        if out != want:
            bad.append(f"the program with an error printed\n{out}\ninstead of\n{want}")
        got = page(exe, server, "threads.html", os.path.join(d, "profile"))
        out = html.unescape("".join(re.findall(r"<pre[^>]*>(.*?)</pre>", got, re.S)))
        if out != "callback: 7\nthread: 752938\nthe page went on: true\nlater 5\n":
            bad.append(f"the program with threads printed\n{out}")
        server.shutdown()
    print("\n".join(bad) or f"the page works, the error reads as in the native program, and threads run, in {os.path.basename(exe)}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
