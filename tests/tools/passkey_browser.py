"""examples/signin.lych in Chrome or Edge with a virtual authenticator, the browser's own.

    python tests/tools/passkey_browser.py [--site PATH] [path to lychee]

The browser signs in at the false provider of oauth_check.py, adds a passkey through the button
of the page and passkey_script(), signs out, and signs in with the passkey: the keys, the
signatures and the data come from the browser's code, not from ours. BROWSER names another one.
Without a browser it says so and ends well.
"""
import argparse
import base64
import ctypes
import json
import os
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oauth_check as O  # noqa: E402

NAMES = [os.environ.get("BROWSER", ""), "google-chrome", "chromium", "chromium-browser", r"C:\Program Files\Google\Chrome\Application\chrome.exe", r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"]


def ends_with_us():
    """In the child, before the browser: the system ends it when this program is gone."""
    ctypes.CDLL(None).prctl(1, signal.SIGKILL)


class DevTools:
    """The one page of a browser, driven over its WebSocket."""

    def __init__(self, port):
        pages = json.load(urllib.request.urlopen("http://127.0.0.1:%d/json" % port, timeout=10))
        path = next(p for p in pages if p["type"] == "page")["webSocketDebuggerUrl"].split(str(port), 1)[1]
        self.s = socket.create_connection(("127.0.0.1", port), 30)
        self.s.sendall(("GET %s HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n" % (path, port, base64.b64encode(os.urandom(16)).decode())).encode())
        self.f = self.s.makefile("rb")
        while self.f.readline() != b"\r\n":
            pass
        self.n = 0

    def call(self, method, **params):
        self.n += 1
        data = json.dumps({"id": self.n, "method": method, "params": params}).encode()
        head = bytes([0x81, 0xFE]) + struct.pack(">H", len(data)) if len(data) > 125 else bytes([0x81, 0x80 | len(data)])
        # A mask of zeros is one too.
        self.s.sendall(head + bytes(4) + data)
        while True:
            a, n = self.f.read(2)
            n = struct.unpack(">H", self.f.read(2))[0] if n == 126 else struct.unpack(">Q", self.f.read(8))[0] if n == 127 else n
            m = json.loads(self.f.read(n))
            if m.get("id") == self.n:
                if "error" in m:
                    raise RuntimeError("%s: %s" % (method, m["error"]))
                return m["result"]

    def run(self, js):
        return self.call("Runtime.evaluate", expression=js, returnByValue=True, userGesture=True)["result"].get("value")

    def wait(self, text, seconds=15):
        """The text of the page once it has `text` in it, or after some seconds."""
        end = time.time() + seconds
        while True:
            try:
                got = self.run("document.readyState == 'complete' ? document.body.innerText : ''") or ""
            except RuntimeError:
                got = ""
            if text in got or time.time() > end:
                return got
            time.sleep(0.1)


def walk(d, s, key):
    """One round with a device that has keys of one kind."""
    d.call("Page.navigate", url=s.base + "/login")
    got = d.wait("Hello")
    O.check("the browser signs in at the provider", "Hello Ann <b>" in got, got)
    d.run("document.querySelector('#add').click()")
    got = d.wait("1 passkeys")
    O.check("a passkey of the browser is added", "1 passkeys" in got, got)
    kept = d.call("WebAuthn.getCredentials", authenticatorId=key)["credentials"]
    O.check("the browser keeps it for this site", len(kept) == 1 and kept[0]["rpId"] == "localhost" and kept[0]["isResidentCredential"], kept)
    # Signed out here, without the page of the provider, which has none.
    d.call("Network.clearBrowserCookies")
    d.call("Page.navigate", url=s.base + "/")
    got = d.wait("Welcome")
    O.check("signed out", "Welcome" in got, got)
    for _ in range(2):
        d.run("document.querySelector('#use').click()")
        got = d.wait("Hello")
        O.check("the passkey signs in", "Hello Ann <b>" in got, got)
        d.call("Network.clearBrowserCookies")
        d.call("Page.navigate", url=s.base + "/")
        d.wait("Welcome")
    d.call("WebAuthn.setUserVerified", authenticatorId=key, isUserVerified=False)
    d.run("document.querySelector('#use').click()")
    time.sleep(1)
    O.check("not when the device does not know who is there", "Hello" not in d.wait("Hello", 1))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--site")
    p.add_argument("lychee", nargs="?", default=os.path.join(O.ROOT, "target", "release", "lychee" + O.EXE))
    a = p.parse_args()
    exe = next((x for x in (shutil.which(n) for n in NAMES if n) if x), None)
    if not exe:
        print("no browser here: nothing was checked")
        return 0
    O.ENV = dict(os.environ, LYCHEE_HOST="127.0.0.1")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as O.TMP:
        O.SITE = [os.path.abspath(a.site or os.path.join(O.TMP, "signin" + O.EXE))]
        if not a.site:
            subprocess.run([os.path.abspath(a.lychee), "build", os.path.join(O.ROOT, "examples", "signin.lych"), "-o", O.SITE[0]], check=True, stdout=subprocess.DEVNULL)
        provider = O.Provider()
        site = O.Site(provider)
        folder = os.path.join(O.TMP, "browser")
        own = {"start_new_session": True, "preexec_fn": ends_with_us} if sys.platform.startswith("linux") else {}
        b = subprocess.Popen([exe, "--headless=new", "--disable-gpu", "--no-first-run", "--no-sandbox", "--remote-debugging-port=0", "--user-data-dir=" + folder, "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **own)
        d = None
        try:
            said = os.path.join(folder, "DevToolsActivePort")
            port = 0
            for _ in range(300):
                # On Windows it cannot be opened while the browser writes it.
                try:
                    with open(said) as f:
                        port = int(f.readline())
                    break
                except (OSError, ValueError):
                    time.sleep(0.1)
            if not port:
                raise RuntimeError("the browser did not say its port within 30 s; it %s" % ("runs" if b.poll() is None else "ended with %d" % b.returncode))
            d = DevTools(port)
            for what in ("Page.enable", "Network.enable", "WebAuthn.enable"):
                d.call(what)
            device = d.call("WebAuthn.addVirtualAuthenticator", options={"protocol": "ctap2", "transport": "internal", "hasResidentKey": True, "hasUserVerification": True, "isUserVerified": True, "automaticPresenceSimulation": True})["authenticatorId"]
            walk(d, site, device)
            print(d.call("Browser.getVersion")["product"])
        finally:
            if d:
                try:
                    d.call("Browser.close")
                except (OSError, RuntimeError, ValueError, TypeError):
                    pass
            b.kill()
            b.wait()
            O.check("no error of the program", "error" not in site.said() and "trap" not in site.said(), site.said()[-800:])
            site.close()
            provider.close()
    print("%d checks, %d failed" % (O.checks, O.failures))
    return 1 if O.failures else 0


if __name__ == "__main__":
    sys.exit(main())
