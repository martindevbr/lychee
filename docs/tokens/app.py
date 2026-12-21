# Notes with accounts, as examples/app.lych, in Python with only the standard library:
# scrypt password hashes, signed session cookies, CSRF tokens, uploads, static files with
# ETag and path checks, security headers and SQLite.
import base64, hashlib, hmac, html, mimetypes, os, re, secrets, sqlite3, sys, time
from email.parser import BytesParser
from email.policy import HTTP
from email.utils import formatdate, parsedate_to_datetime
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

if not os.path.exists("web.key"):
    fd = os.open("web.key", os.O_WRONLY | os.O_CREAT, 0o600)
    os.write(fd, secrets.token_hex(32).encode())
    os.close(fd)
KEY = bytes.fromhex(open("web.key").read().strip())
PUBLIC = os.path.realpath("examples/public")
MAX_BODY = 4 * 1048576
AGE = 7 * 86400
CSP = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
db = sqlite3.connect("app.db", check_same_thread=False)
db.execute("create table if not exists users (id integer primary key, name text unique, hash text)")
db.execute("create table if not exists notes (id integer primary key, user text, title text, body text, file text, data blob)")
db.execute("create index if not exists notes_user on notes (user)")


def hash_password(pw, salt=None, n=32768):
    salt = salt or secrets.token_bytes(16)
    key = hashlib.scrypt(pw.encode(), salt=salt, n=n, r=8, p=1, dklen=32, maxmem=64 * 1048576)
    return "$scrypt$ln=%d,r=8,p=1$%s$%s" % (n.bit_length() - 1, base64.b64encode(salt).decode(), base64.b64encode(key).decode())


def check_password(pw, stored):
    try:
        _, _, params, salt, key = stored.split("$")
        n = 1 << int(params.split(",")[0][3:])
        return hmac.compare_digest(hash_password(pw, base64.b64decode(salt), n), stored)
    except (ValueError, IndexError):
        return False


NO_USER = hash_password("x")


def sign(text):
    return base64.urlsafe_b64encode(hmac.new(KEY, b"session|" + text.encode(), "sha256").digest()).decode().rstrip("=")


def csrf_token(sid):
    return base64.urlsafe_b64encode(hmac.new(KEY, b"csrf|" + sid.encode(), "sha256").digest()).decode().rstrip("=")


def load_session(cookie_header):
    try:
        value = SimpleCookie(cookie_header)["session"].value
        payload, sig = value.split(".")
        if hmac.compare_digest(sign(payload), sig):
            data = {k: v[0] for k, v in parse_qs(base64.urlsafe_b64decode(payload + "==").decode()).items()}
            if int(data.pop("_exp")) > time.time():
                return data
    except (KeyError, ValueError):
        pass
    return {"_sid": secrets.token_urlsafe(18)}


def session_cookie(data):
    text = "&".join("%s=%s" % (k, v) for k, v in sorted(data.items())) + "&_exp=%d" % (time.time() + AGE)
    payload = base64.urlsafe_b64encode(text.encode()).decode().rstrip("=")
    return "session=%s.%s; Path=/; Max-Age=%d; HttpOnly; SameSite=Lax" % (payload, sign(payload), AGE)


PAGE_OUT = """<form method="post" action="/login"><input type="hidden" name="csrf" value="{csrf}">
<input name="name" placeholder="name" required>
<input name="password" type="password" placeholder="password" required>
<button>Log in</button> <button formaction="/signup">Sign up</button>
</form>"""
PAGE_IN = """<p>{user} <form class="inline" method="post" action="/logout"><input type="hidden" name="csrf" value="{csrf}"><button>Log out</button></form></p>
<form method="post" action="/notes" enctype="multipart/form-data"><input type="hidden" name="csrf" value="{csrf}">
<input name="title" placeholder="title" required>
<textarea name="body" rows="3" placeholder="text"></textarea>
<input name="file" type="file">
<button>Add</button>
</form>{notes}"""
NOTE = """<div class="note"><b>{title}</b> <a class="file" href="/files/{id}">{file}</a>
<div>{body}</div>
<form method="post" action="/notes/{id}/delete"><input type="hidden" name="csrf" value="{csrf}"><button>Delete</button></form></div>
"""


class Handler(BaseHTTPRequestHandler):
    def answer(self, status, body=b"", ctype="text/plain; charset=utf-8", headers=None, static=False):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        if ctype.startswith("text/html"):
            self.send_header("Content-Security-Policy", CSP)
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        if not static:
            self.send_header("Cache-Control", "no-store")
            if self.session != self.saved:
                self.send_header("Set-Cookie", session_cookie(self.session))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def text(self, status, msg):
        self.answer(status, msg.encode())

    def redirect(self, to):
        self.answer(303, headers={"Location": to})

    def home(self, error=""):
        user = self.session.get("user", "")
        csrf = csrf_token(self.session["_sid"])
        if user:
            rows = db.execute("select id, title, body, file from notes where user = ? order by id desc limit 100", (user,)).fetchall()
            notes = "".join(NOTE.format(id=r[0], title=html.escape(r[1]), body=html.escape(r[2]), file=html.escape(r[3]), csrf=csrf) for r in rows) or "<p>No notes yet.</p>"
            main = PAGE_IN.format(user=html.escape(user), csrf=csrf, notes=notes)
        else:
            main = PAGE_OUT.format(csrf=csrf)
        page = '<!doctype html>\n<html><head><meta charset="utf-8"><title>Notes</title><link rel="stylesheet" href="/style.css"></head><body>\n<h1>Notes</h1>\n<p class="error">%s</p>\n%s\n</body></html>' % (html.escape(error), main)
        self.answer(200, page.encode(), "text/html; charset=utf-8")

    def start(self):
        self.session = load_session(self.headers.get("Cookie", ""))
        self.saved = dict(self.session) if "user" in self.session or len(self.session) > 1 else {}
        self.path_only = urlsplit(self.path).path

    def static(self):
        rel = self.path_only.lstrip("/")
        parts = rel.split("/")
        if not rel or "%" in self.path_only or any(p.startswith(".") or p == "" or "\\" in p or ":" in p for p in parts):
            return False
        full = os.path.realpath(os.path.join(PUBLIC, rel))
        if not full.startswith(PUBLIC + os.sep) or not os.path.isfile(full):
            return False
        st = os.stat(full)
        etag = '"%d-%d"' % (st.st_size, int(st.st_mtime))
        headers = {"ETag": etag, "Last-Modified": formatdate(st.st_mtime, usegmt=True), "Cache-Control": "no-cache"}
        if self.headers.get("If-None-Match") == etag:
            self.answer(304, headers=headers, static=True)
            return True
        with open(full, "rb") as f:
            self.answer(200, f.read(), mimetypes.guess_type(full)[0] or "application/octet-stream", headers, static=True)
        return True

    def do_GET(self):
        self.start()
        if self.static():
            return
        if self.path_only == "/":
            return self.home()
        m = re.fullmatch(r"/files/(\d+)", self.path_only)
        user = self.session.get("user")
        if m and user:
            row = db.execute("select file, data from notes where id = ? and user = ?", (int(m[1]), user)).fetchone()
            if row:
                name = re.sub(r'[^\w. -]', "", row[0]) or "file"
                return self.answer(200, row[1] or b"", "application/octet-stream", {"Content-Disposition": 'attachment; filename="%s"' % name})
        self.text(404, "not found")

    do_HEAD = do_GET

    def do_POST(self):
        self.start()
        size = int(self.headers.get("Content-Length", "0"))
        if size > MAX_BODY:
            return self.text(413, "request too large")
        raw = self.rfile.read(size)
        ctype = self.headers.get("Content-Type", "")
        form, files = {}, {}
        if ctype.startswith("multipart/form-data"):
            msg = BytesParser(policy=HTTP).parsebytes(b"Content-Type: " + ctype.encode() + b"\r\n\r\n" + raw)
            if not msg.is_multipart():
                return self.text(400, "bad form")
            for part in msg.iter_parts():
                name = part.get_param("name", header="content-disposition")
                filename = part.get_filename()
                if filename is not None:
                    data = part.get_payload(decode=True) or b""
                    if filename or data:
                        files[name] = (os.path.basename(filename.replace("\\", "/")).lstrip(". "), data)
                else:
                    form[name] = part.get_payload(decode=True).decode("utf-8", "replace")
        else:
            form = {k: v[0] for k, v in parse_qs(raw.decode("utf-8", "replace")).items()}
        origin = self.headers.get("Origin")
        if self.headers.get("Sec-Fetch-Site") == "cross-site" or (origin and urlsplit(origin).netloc != self.headers.get("Host")):
            return self.text(403, "cross-site request refused")
        if not hmac.compare_digest(form.get("csrf", ""), csrf_token(self.session["_sid"])):
            return self.text(403, "missing or wrong CSRF token; reload the page")
        name, password, path = form.get("name", "").strip(), form.get("password", ""), self.path_only
        if path == "/signup":
            if len(name) < 2 or len(password) < 8:
                return self.home("Names need 2 letters and passwords 8.")
            try:
                with db:
                    db.execute("insert into users (name, hash) values (?, ?)", (name, hash_password(password)))
            except sqlite3.IntegrityError:
                return self.home("That name is taken.")
            self.session = {"_sid": secrets.token_urlsafe(18), "user": name}
            return self.redirect("/")
        if path == "/login":
            row = db.execute("select hash from users where name = ?", (name,)).fetchone()
            if not check_password(password, row[0] if row else NO_USER) or not row:
                return self.home("Wrong name or password.")
            self.session = {"_sid": secrets.token_urlsafe(18), "user": name}
            return self.redirect("/")
        if path == "/logout":
            self.session = {"_sid": secrets.token_urlsafe(18)}
            return self.redirect("/")
        user = self.session.get("user")
        if not user:
            return self.text(403, "log in first")
        if path == "/notes":
            fname, data = files.get("file", ("", b""))
            with db:
                db.execute("insert into notes (user, title, body, file, data) values (?, ?, ?, ?, ?)", (user, form.get("title", "").strip(), form.get("body", ""), fname, data))
            return self.redirect("/")
        m = re.fullmatch(r"/notes/(\d+)/delete", path)
        if m:
            with db:
                gone = db.execute("delete from notes where id = ? and user = ?", (int(m[1]), user)).rowcount
            if gone:
                return self.redirect("/")
        self.text(404, "not found")


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8090
    print("notes on http://localhost:%d" % port)
    ThreadingHTTPServer(("", port), Handler).serve_forever()
