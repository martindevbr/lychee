# A server for the trial in .github/workflows/ios.yml: server.py CERTIFICATE KEY writes the path of each request, and a line for each
# connection and for each datagram. Everybody may read its answers.
import http.server
import socket
import ssl
import sys
import threading
import time


def now():
    return time.strftime("%H:%M:%S") + ".%03d" % (time.time() % 1 * 1000)


class Answer(http.server.BaseHTTPRequestHandler):
    # Seconds for a connection on which nothing comes. A busy simulator has needed more than 5 to look at the certificate.
    timeout = 60

    def do_GET(self):
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        print("asked", self.path, now(), self.headers.get("User-Agent"), flush=True)
        self.send_response(200)
        for name, value in {"Content-Type": "text/html", "Content-Length": "2", "Access-Control-Allow-Origin": "*"}.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(b"ok")

    do_POST = do_GET

    def log_message(self, *all):
        pass

    def log_error(self, *all):
        print("gave up", now(), *all, flush=True)


class Server(http.server.ThreadingHTTPServer):
    def get_request(self):
        s, who = self.socket.accept()
        print("connected", now(), flush=True)
        return lock.wrap_socket(s, server_side=True, do_handshake_on_connect=False), who

    def handle_error(self, request, who):
        print("broke off", now(), repr(sys.exc_info()[1]), flush=True)


def datagrams():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 8444))
    while True:
        print("datagram", len(s.recv(4096)), now(), flush=True)


threading.Thread(target=datagrams, daemon=True).start()
lock = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
lock.load_cert_chain(sys.argv[1], sys.argv[2])
Server(("127.0.0.1", 8444), Answer).serve_forever()
