"""In-memory HTTP key-value store on port 8125 (standard library only)."""

from __future__ import annotations

import json
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Optional

PORT: int = 8125


class KVServer(HTTPServer):
    def __init__(self, address: tuple[str, int]) -> None:
        super().__init__(address, KVHandler)
        self.store: dict[str, str] = {}
        self.lock = threading.Lock()


class KVHandler(BaseHTTPRequestHandler):
    server: KVServer

    def _send(self, status: int, body: str, content_type: str = "text/plain; charset=utf-8") -> None:
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _query_key(self, url: urllib.parse.ParseResult) -> Optional[str]:
        values = urllib.parse.parse_qs(url.query).get("key")
        return values[0] if values else None

    def do_GET(self) -> None:
        url = urllib.parse.urlparse(self.path)
        if url.path == "/get":
            key = self._query_key(url)
            with self.server.lock:
                value = self.server.store.get(key) if key is not None else None
            if value is None:
                self._send(404, "missing")
            else:
                self._send(200, value)
        elif url.path == "/keys":
            with self.server.lock:
                keys = sorted(self.server.store)
            self._send(200, json.dumps(keys), "application/json")
        else:
            self._send(404, "not found")

    def do_POST(self) -> None:
        url = urllib.parse.urlparse(self.path)
        if url.path == "/set":
            length = int(self.headers.get("Content-Length", "0"))
            form = urllib.parse.parse_qs(self.rfile.read(length).decode("utf-8"), keep_blank_values=True)
            key = form.get("key", [None])[0]
            value = form.get("value", [None])[0]
            if key is None or value is None:
                self._send(400, "missing key or value")
                return
            with self.server.lock:
                self.server.store[key] = value
            self._send(200, "ok")
        elif url.path == "/delete":
            key = self._query_key(url)
            with self.server.lock:
                removed = key is not None and self.server.store.pop(key, None) is not None
            self._send(200, "ok") if removed else self._send(404, "missing")
        else:
            self._send(404, "not found")

    def do_PUT(self) -> None:
        self._send(404, "not found")

    do_DELETE = do_PUT
    do_PATCH = do_PUT

    def log_message(self, format: str, *args: object) -> None:
        return


def make_server(port: int) -> KVServer:
    return KVServer(("127.0.0.1", port))


def main() -> None:
    print(f"listening on port {PORT}")
    make_server(PORT).serve_forever()


def _request(base: str, method: str, path: str, data: Optional[bytes] = None) -> tuple[int, str]:
    request = urllib.request.Request(base + path, data=data, method=method)
    try:
        with urllib.request.urlopen(request) as response:
            return response.status, response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode("utf-8")


class KVTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = make_server(0)
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self) -> None:
        with self.server.lock:
            self.server.store.clear()

    def _set(self, key: str, value: str) -> tuple[int, str]:
        body = urllib.parse.urlencode({"key": key, "value": value}).encode("utf-8")
        return _request(self.base, "POST", "/set", body)

    def test_set_then_get(self) -> None:
        self.assertEqual(self._set("a", "1"), (200, "ok"))
        self.assertEqual(_request(self.base, "GET", "/get?key=a"), (200, "1"))

    def test_get_missing_key(self) -> None:
        self.assertEqual(_request(self.base, "GET", "/get?key=nope"), (404, "missing"))

    def test_overwrite_value(self) -> None:
        self._set("a", "1")
        self._set("a", "2")
        self.assertEqual(_request(self.base, "GET", "/get?key=a"), (200, "2"))

    def test_delete_existing_and_missing(self) -> None:
        self._set("a", "1")
        self.assertEqual(_request(self.base, "POST", "/delete?key=a"), (200, "ok"))
        self.assertEqual(_request(self.base, "GET", "/get?key=a"), (404, "missing"))
        self.assertEqual(_request(self.base, "POST", "/delete?key=a"), (404, "missing"))

    def test_keys_sorted_as_json(self) -> None:
        self._set("banana", "1")
        self._set("apple", "2")
        self._set("cherry", "3")
        status, body = _request(self.base, "GET", "/keys")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), ["apple", "banana", "cherry"])

    def test_keys_empty(self) -> None:
        self.assertEqual(_request(self.base, "GET", "/keys"), (200, "[]"))

    def test_unknown_route_is_404(self) -> None:
        self.assertEqual(_request(self.base, "GET", "/nothing")[0], 404)
        self.assertEqual(_request(self.base, "PUT", "/set")[0], 404)

    def test_set_missing_fields_is_400(self) -> None:
        self.assertEqual(_request(self.base, "POST", "/set", b"key=only")[0], 400)


if __name__ == "__main__":
    main()
