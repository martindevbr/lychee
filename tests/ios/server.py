# A server for the trial in .github/workflows/ios.yml: server.py CERTIFICATE KEY writes the path of each request, and a line for each
# connection. Everybody may read its answers.
import http.server
import ssl
import sys


class Answer(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        print("asked", self.path, self.headers.get("User-Agent"), flush=True)
        self.send_response(200)
        for name, value in {"Content-Type": "text/html", "Content-Length": "2", "Access-Control-Allow-Origin": "*"}.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(b"ok")

    do_POST = do_GET

    def log_message(self, *all):
        pass


class Server(http.server.ThreadingHTTPServer):
    def get_request(self):
        s, who = self.socket.accept()
        print("connected", flush=True)
        return lock.wrap_socket(s, server_side=True, do_handshake_on_connect=False), who

    def handle_error(self, request, who):
        print("broke off", repr(sys.exc_info()[1]), flush=True)


lock = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
lock.load_cert_chain(sys.argv[1], sys.argv[2])
Server(("127.0.0.1", 8444), Answer).serve_forever()
