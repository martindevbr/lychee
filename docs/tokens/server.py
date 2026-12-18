import html
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

hits = 0


class Handler(BaseHTTPRequestHandler):
    def reply(self, status: int, content_type: str, body: str) -> None:
        data = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        global hits
        hits += 1
        url = urlparse(self.path)
        if url.path == "/":
            name = parse_qs(url.query).get("name", ["world"])[0]
            self.reply(200, "text/html", f"<h1>Hello, {html.escape(name)}!</h1>")
        elif url.path == "/api/hits":
            self.reply(200, "application/json", json.dumps({"hits": hits}))
        else:
            self.reply(404, "text/plain", "not found")


if __name__ == "__main__":
    HTTPServer(("", 8080), Handler).serve_forever()
