"""Runs WebAssembly programs in a browser without a window: the page of examples/browser, with a
task added as a user would, and a program that stops on an error.

    python tests/tools/wasm_browser.py

Uses Chrome, Chromium or Edge, whichever is found (BROWSER names another), with a profile of
its own, and a server on 127.0.0.1 only. Without a browser it says so and succeeds.
"""
import functools
import html
import http.server
import os
import queue
import re
import shutil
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


def page(exe, server, path, d):
    """The text of a page some seconds after it was loaded."""
    p = subprocess.Popen([exe, "--headless=new", "--disable-gpu", "--no-first-run", "--no-sandbox", f"--user-data-dir={d}", f"http://127.0.0.1:{server.server_address[1]}/{path}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        return server.result.get(timeout=90)
    finally:
        p.kill()
        p.wait()


def main():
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
        if err:
            sys.exit(err)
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
        server.shutdown()
    print("\n".join(bad) or f"the page works and the error reads as in the native program, in {os.path.basename(exe)}")
    sys.exit(1 if bad else 0)


main()
