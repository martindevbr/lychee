"""A PostgreSQL server of our own for tests: a new cluster in a folder of its own, on 127.0.0.1
and a free port, run by the user who runs this, and stopped by its own pg_ctl. Linux only.

    python3 tests/tools/pg_server.py            starts one, prints its URLs, stops at the end of the input

It never touches the clusters or the service of the system. Each way of signing in has a user:
app (SCRAM), old (MD5), plain (clear password), open (none), and `tls` may connect over TLS only.
"""
import base64
import glob
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import minitls as M  # noqa: E402

PASSWORD = "s3cret p@ss/word"
QUOTED = "s3cret%20p%40ss%2Fword"

HBA = """local all all trust
host all postgres 127.0.0.1/32 trust
host all open 127.0.0.1/32 trust
host all old 127.0.0.1/32 md5
host all plain 127.0.0.1/32 password
hostssl all tls 127.0.0.1/32 scram-sha-256
host all app 127.0.0.1/32 scram-sha-256
"""


def programs():
    """The folder with initdb and pg_ctl, or None."""
    found = sorted(glob.glob("/usr/lib/postgresql/*/bin/initdb"), key=lambda p: int(p.split("/")[4]))
    if found:
        return os.path.dirname(found[-1])
    p = shutil.which("initdb")
    return p and os.path.dirname(os.path.realpath(p))


def key_pem(key):
    der = M.seq(M.integer(1), M.tlv(4, key.d.to_bytes(32, "big")), M.tlv(0xA0, M.oid("1.2.840.10045.3.1.7")))
    return "-----BEGIN EC PRIVATE KEY-----\n%s\n-----END EC PRIVATE KEY-----\n" % base64.encodebytes(der).decode().strip()


def stopped(*_):
    # `timeout` sends the signal twice, and the second one would end the cleaning up.
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    sys.exit(1)


class Server:
    def __init__(self, tls=True, settings=""):
        # Stopped by a time limit, this program still stops its server.
        if threading.current_thread() is threading.main_thread():
            signal.signal(signal.SIGTERM, stopped)
        self.bin = programs()
        self.folder = tempfile.mkdtemp(prefix=".lychee-pg-", dir=os.path.expanduser("~"))
        self.data = os.path.join(self.folder, "data")
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.starting = False
        try:
            self.prepare(tls, settings)
            self.start()
            self.fill()
        except BaseException:
            self.close()
            raise

    def prepare(self, tls, settings):
        self.run("initdb", "-D", self.data, "-U", "postgres", "-A", "trust", "--no-sync", "-E", "UTF8", "--locale=C.UTF-8")
        with open(os.path.join(self.data, "pg_hba.conf"), "w") as f:
            f.write(HBA)
        with open(os.path.join(self.data, "postgresql.conf"), "a") as f:
            f.write("listen_addresses = '127.0.0.1'\nport = %d\nunix_socket_directories = '%s'\nfsync = off\nmax_connections = 60\nshared_buffers = 64MB\nmax_wal_size = 200MB\nlogging_collector = off\n" % (self.port, self.folder))
            if tls:
                f.write("ssl = on\nssl_cert_file = 'server.pem'\nssl_key_file = 'server.key'\n")
            f.write(settings)
        root_key, key = M.EcKey("pg root"), M.EcKey("pg server")
        root = M.name("Postgres Test Root")
        self.write("root.pem", M.pem(M.cert(root, root, root_key, root_key, [M.basic(), M.usage(0x06)])))
        exts = [M.basic(False), M.usage(0x80), M.ext_usage(M.SERVER_AUTH), M.san("localhost")]
        self.write("data/server.pem", M.pem(M.cert(M.name("localhost"), root, key, root_key, exts)))
        self.write("data/server.key", key_pem(key))
        self.root = os.path.join(self.folder, "root.pem")

    def fill(self):
        self.sql("create user app password '%s'; create user tls password '%s'; create user plain password '%s'; create user open; set password_encryption = md5; create user old password '%s';" % ((PASSWORD,) * 4))
        self.sql("create database shop owner app")
        self.sql("grant all on schema public to public", "shop")

    def write(self, name, text):
        path = os.path.join(self.folder, name)
        with open(path, "w", newline="\n") as f:
            f.write(text)
        os.chmod(path, 0o600)

    def run(self, program, *args, **kw):
        r = subprocess.run([os.path.join(self.bin, program), *args], capture_output=True, text=True, cwd=self.folder, **kw)
        if r.returncode:
            raise RuntimeError("%s: %s%s" % (program, r.stdout[-2000:], r.stderr[-2000:]))
        return r.stdout

    def start(self):
        self.starting = True
        # The server keeps its output open, so it must not be a pipe of ours.
        with open(os.path.join(self.folder, "start"), "w") as f:
            subprocess.run([os.path.join(self.bin, "pg_ctl"), "-D", self.data, "-w", "-l", os.path.join(self.folder, "log"), "start"], stdout=f, stderr=f, check=True)
        self.starting = False

    def stop(self, mode="fast"):
        self.run("pg_ctl", "-D", self.data, "-w", "-m", mode, "stop")

    def sql(self, text, database="postgres"):
        return self.run("psql", "-X", "-q", "-A", "-t", "-v", "ON_ERROR_STOP=1", "-h", self.folder, "-p", str(self.port), "-U", "postgres", "-d", database, "-c", text)

    def sql_long(self, text, database="postgres"):
        """The same for a text that is too long for an argument."""
        path = os.path.join(self.folder, "long.sql")
        with open(path, "w", newline="\n", encoding="utf-8") as f:
            f.write(text + ";")
        r = subprocess.run([os.path.join(self.bin, "psql"), "-X", "-q", "-A", "-t", "-v", "ON_ERROR_STOP=1", "-h", self.folder, "-p", str(self.port), "-U", "postgres", "-d", database, "-f", path], capture_output=True)
        if r.returncode:
            raise RuntimeError(r.stderr.decode()[-2000:])
        return r.stdout.decode()

    def url(self, user="app", more="", host="127.0.0.1", password=QUOTED):
        who = user + (":" + password if password else "")
        return "postgres://%s@%s:%d/shop%s" % (who, host, self.port, more and "?" + more)

    def close(self):
        if self.starting:
            # Interrupted: it cannot be stopped before it has written its number down.
            time.sleep(2)
        try:
            self.stop("immediate")
        except RuntimeError:
            pass
        shutil.rmtree(self.folder, ignore_errors=True)

    def __enter__(self):
        return self

    def __exit__(self, *e):
        self.close()


if __name__ == "__main__":
    with Server() as s:
        print(s.url())
        print(s.url("tls", "sslmode=verify-full&sslrootcert=" + s.root, "localhost"))
        print(s.root, flush=True)
        sys.stdin.read()
