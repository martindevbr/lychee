from __future__ import annotations

import json
import threading
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

PORT = 8124
STORE: dict[str, str] = {}
LOCK = threading.Lock()


class KVHandler(BaseHTTPRequestHandler):
    def _send(self, status: int, body: str, ctype: str = "text/plain; charset=utf-8") -> None:
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _query_value(self, name: str) -> str:
        qs = parse_qs(urlparse(self.path).query, keep_blank_values=True)
        return qs.get(name, [""])[0]

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/get":
            key = self._query_value("key")
            with LOCK:
                value = STORE.get(key)
            if value is None:
                self._send(404, "missing")
            else:
                self._send(200, value)
        elif path == "/keys":
            with LOCK:
                keys = sorted(STORE)
            self._send(200, json.dumps(keys), "application/json")
        else:
            self._send(404, "not found")

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        length = int(self.headers.get("Content-Length", 0))
        form = parse_qs(self.rfile.read(length).decode("utf-8"), keep_blank_values=True)
        if path == "/set":
            key = form.get("key", [""])[0]
            value = form.get("value", [""])[0]
            with LOCK:
                STORE[key] = value
            self._send(200, "ok")
        elif path == "/delete":
            key = self._query_value("key")
            with LOCK:
                existed = STORE.pop(key, None) is not None
            if existed:
                self._send(200, "ok")
            else:
                self._send(404, "missing")
        else:
            self._send(404, "not found")

    def log_message(self, format: str, *args: object) -> None:
        pass


def make_server(port: int) -> HTTPServer:
    return HTTPServer(("127.0.0.1", port), KVHandler)


def request(port: int, method: str, path: str, data: bytes | None = None) -> tuple[int, str]:
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data, method=method)
    try:
        with urllib.request.urlopen(req) as resp:
            return resp.status, resp.read().decode("utf-8")
    except urllib.error.HTTPError as err:
        return err.code, err.read().decode("utf-8")


class KVTests(unittest.TestCase):
    def setUp(self) -> None:
        STORE.clear()
        self.server = make_server(0)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def test_set_then_get(self) -> None:
        self.assertEqual(request(self.port, "POST", "/set", b"key=a&value=1"), (200, "ok"))
        self.assertEqual(request(self.port, "GET", "/get?key=a"), (200, "1"))

    def test_get_missing(self) -> None:
        self.assertEqual(request(self.port, "GET", "/get?key=nope"), (404, "missing"))

    def test_delete(self) -> None:
        request(self.port, "POST", "/set", b"key=a&value=1")
        self.assertEqual(request(self.port, "POST", "/delete?key=a"), (200, "ok"))
        self.assertEqual(request(self.port, "GET", "/get?key=a"), (404, "missing"))
        self.assertEqual(request(self.port, "POST", "/delete?key=a"), (404, "missing"))

    def test_keys_sorted(self) -> None:
        for k in ("c", "a", "b"):
            request(self.port, "POST", "/set", f"key={k}&value=x".encode())
        self.assertEqual(request(self.port, "GET", "/keys"), (200, '["a", "b", "c"]'))

    def test_unknown_route(self) -> None:
        self.assertEqual(request(self.port, "GET", "/nothing")[0], 404)
        self.assertEqual(request(self.port, "POST", "/other", b"")[0], 404)


def main() -> None:
    server = HTTPServer(("127.0.0.1", PORT), KVHandler)
    print(f"kv listening on http://127.0.0.1:{PORT}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
