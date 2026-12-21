"""In-memory item store served over HTTP. Standard library only.

Usage: python main.py PORT
"""

import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs

ITEMS = {}          # id -> {"id", "name", "qty"}
NEXT_ID = 1
LOCK = threading.Lock()


class BadRequest(Exception):
    pass


def parse_item_body(raw):
    """Validate a JSON body for create/replace. Returns (name, qty)."""
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise BadRequest("body must be valid JSON")
    if not isinstance(data, dict):
        raise BadRequest("body must be a JSON object")
    name = data.get("name")
    qty = data.get("qty")
    if not isinstance(name, str) or name == "":
        raise BadRequest("name must be a non-empty string")
    if isinstance(qty, bool) or not isinstance(qty, int) or qty < 0:
        raise BadRequest("qty must be a whole number of 0 or more")
    return name, qty


class Handler(BaseHTTPRequestHandler):
    server_version = "ItemStore/1.0"
    protocol_version = "HTTP/1.1"

    # ---- helpers -------------------------------------------------------
    def _send(self, status, payload=None):
        if payload is None:
            body = b""
        else:
            body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        if payload is not None:
            self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body:
            self.wfile.write(body)

    def _error(self, status, message):
        self._send(status, {"error": message})

    def _read_body(self):
        length = self.headers.get("Content-Length")
        if length is None:
            return b""
        try:
            n = int(length)
        except ValueError:
            return b""
        return self.rfile.read(n) if n > 0 else b""

    def _route(self):
        """Return (kind, item_id) for the path, or None if unknown."""
        path = urlsplit(self.path).path
        if path == "/items":
            return ("collection", None)
        if path.startswith("/items/"):
            raw_id = path[len("/items/"):]
            if raw_id.isascii() and raw_id.isdigit():
                return ("item", int(raw_id))
        return None

    def _not_found(self):
        self._error(404, "not found")

    # ---- verbs ---------------------------------------------------------
    def do_GET(self):
        route = self._route()
        if route is None:
            return self._not_found()
        kind, item_id = route
        if kind == "collection":
            query = parse_qs(urlsplit(self.path).query)
            min_qty = None
            if "min" in query:
                try:
                    min_qty = int(query["min"][-1])
                except ValueError:
                    return self._error(400, "min must be a whole number")
            with LOCK:
                items = [ITEMS[i] for i in sorted(ITEMS)
                         if min_qty is None or ITEMS[i]["qty"] >= min_qty]
                items = [dict(it) for it in items]
            return self._send(200, items)
        with LOCK:
            item = ITEMS.get(item_id)
            item = dict(item) if item else None
        if item is None:
            return self._error(404, "not found")
        self._send(200, item)

    def do_POST(self):
        global NEXT_ID
        if self._route() != ("collection", None):
            return self._not_found()
        raw = self._read_body()
        try:
            name, qty = parse_item_body(raw)
        except BadRequest as e:
            return self._error(400, str(e))
        with LOCK:
            item = {"id": NEXT_ID, "name": name, "qty": qty}
            ITEMS[NEXT_ID] = item
            NEXT_ID += 1
        self._send(201, item)

    def do_PUT(self):
        route = self._route()
        if route is None or route[0] != "item":
            return self._not_found()
        raw = self._read_body()
        try:
            name, qty = parse_item_body(raw)
        except BadRequest as e:
            return self._error(400, str(e))
        item_id = route[1]
        with LOCK:
            item = ITEMS.get(item_id)
            if item is None:
                found = False
            else:
                found = True
                item["name"] = name
                item["qty"] = qty
                item = dict(item)
        if not found:
            return self._error(404, "not found")
        self._send(200, item)

    def do_DELETE(self):
        route = self._route()
        if route is None or route[0] != "item":
            return self._not_found()
        with LOCK:
            existed = ITEMS.pop(route[1], None) is not None
        if not existed:
            return self._error(404, "not found")
        self._send(204)

    def log_message(self, fmt, *args):
        pass  # keep stdout quiet


def main():
    if len(sys.argv) < 2:
        print("usage: python main.py PORT", file=sys.stderr)
        sys.exit(2)
    try:
        port = int(sys.argv[1])
    except ValueError:
        print("PORT must be an integer", file=sys.stderr)
        sys.exit(2)
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
