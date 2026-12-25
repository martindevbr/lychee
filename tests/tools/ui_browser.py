"""Uses a page of std/ui in a browser without a window: fields, focus, events, requests, timers, lists that change
by chance against the same view made anew, all under a strict Content-Security-Policy.

    python tests/tools/ui_browser.py

Uses the browser that wasm_browser.py finds. Without one it says so and succeeds.
"""
import functools
import http.server
import json
import os
import queue
import shutil
import sys
import tempfile
import threading

import wasm
import wasm_browser


def main():
    exe = wasm_browser.browser()
    if not exe:
        print("no browser found: nothing tested")
        return 0
    with tempfile.TemporaryDirectory(dir=os.path.join(wasm.ROOT, "target"), ignore_cleanup_errors=True) as d:
        site = os.path.join(d, "site")
        shutil.copytree(os.path.join(wasm.ROOT, "tests", "ui"), site)
        err = wasm.build("tests/ui/page.lych", os.path.join(site, "page.wasm"))
        if err:
            sys.exit(err)
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(wasm_browser.Handler, directory=site))
        server.result = queue.Queue()
        threading.Thread(target=server.serve_forever, daemon=True).start()
        got = json.loads(wasm_browser.page(exe, server, "index.html", os.path.join(d, "profile")))
        server.shutdown()
    for f in got["failures"]:
        print(f)
    if not got["failures"]:
        print(f"the page works; milliseconds: {got['times']}")
    return 1 if got["failures"] else 0


if __name__ == "__main__":
    sys.exit(main())
