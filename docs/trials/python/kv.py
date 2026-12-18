from __future__ import annotations

import json
import threading
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

PORT = 8112


def make_server(port: int) -> HTTPServer:
    store: dict[str, str] = {}
    lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def _send(self, status: int, body: str, ctype: str = "text/plain; charset=utf-8") -> None:
            data = body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:
            url = urlparse(self.path)
            query = parse_qs(url.query, keep_blank_values=True)
            if url.path == "/get":
                key = query.get("key", [""])[0]
                with lock:
                    value = store.get(key)
                if value is None:
                    self._send(404, "missing")
                else:
                    self._send(200, value)
            elif url.path == "/keys":
                with lock:
                    keys = sorted(store)
                self._send(200, json.dumps(keys), "application/json")
            else:
                self._send(404, "not found")

        def do_POST(self) -> None:
            url = urlparse(self.path)
            query = parse_qs(url.query, keep_blank_values=True)
            if url.path == "/set":
                length = int(self.headers.get("Content-Length", "0"))
                form = parse_qs(self.rfile.read(length).decode("utf-8"), keep_blank_values=True)
                if "key" not in form or "value" not in form:
                    self._send(400, "missing key or value")
                    return
                with lock:
                    store[form["key"][0]] = form["value"][0]
                self._send(200, "ok")
            elif url.path == "/delete":
                key = query.get("key", [""])[0]
                with lock:
                    existed = store.pop(key, None) is not None
                if existed:
                    self._send(200, "ok")
                else:
                    self._send(404, "missing")
            else:
                self._send(404, "not found")

        def log_message(self, format: str, *args: object) -> None:
            pass

    return HTTPServer(("127.0.0.1", port), Handler)


def main() -> None:
    make_server(PORT).serve_forever()


def request(port: int, method: str, path: str, data: bytes | None = None) -> tuple[int, str]:
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data, method=method)
    try:
        with urllib.request.urlopen(req) as resp:
            return resp.status, resp.read().decode("utf-8")
    except urllib.error.HTTPError as err:
        return err.code, err.read().decode("utf-8")


class KvServerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.server = make_server(0)
        self.port: int = self.server.server_address[1]
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def test_set_then_get(self) -> None:
        self.assertEqual(request(self.port, "POST", "/set", b"key=a&value=1"), (200, "ok"))
        self.assertEqual(request(self.port, "GET", "/get?key=a"), (200, "1"))

    def test_get_missing_key(self) -> None:
        self.assertEqual(request(self.port, "GET", "/get?key=nope"), (404, "missing"))

    def test_delete_existing_then_missing(self) -> None:
        request(self.port, "POST", "/set", b"key=a&value=1")
        self.assertEqual(request(self.port, "POST", "/delete?key=a"), (200, "ok"))
        self.assertEqual(request(self.port, "GET", "/get?key=a"), (404, "missing"))
        self.assertEqual(request(self.port, "POST", "/delete?key=a"), (404, "missing"))

    def test_keys_sorted_json(self) -> None:
        for key in ("c", "a", "b"):
            request(self.port, "POST", "/set", f"key={key}&value=v".encode())
        self.assertEqual(request(self.port, "GET", "/keys"), (200, '["a", "b", "c"]'))

    def test_unknown_route(self) -> None:
        self.assertEqual(request(self.port, "GET", "/nothing")[0], 404)
        self.assertEqual(request(self.port, "POST", "/nothing", b"")[0], 404)


if __name__ == "__main__":
    main()
