# The same server in Python, standard library only: python server.py [port]
# ThreadingHTTPServer starts a thread per connection; HTTP/1.1 keeps connections open.
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        path, _, query = self.path.partition("?")
        if path == "/":
            self.reply(200, "text/plain", "hello")
        elif path == "/json":
            self.reply(200, "application/json", '{"method":"GET","query":"%s"}' % query)
        else:
            self.reply(404, "text/plain", "no page %s" % path)

    def reply(self, status, ctype, text):
        body = text.encode()
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


ThreadingHTTPServer.daemon_threads = True
ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1]) if len(sys.argv) > 1 else 8080), Handler).serve_forever()
