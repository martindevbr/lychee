import json
import sqlite3
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs

db = sqlite3.connect("blog.db")
db.row_factory = sqlite3.Row
db.execute("create table if not exists posts (id integer primary key, title text, body text, author text)")
db.execute("create table if not exists comments (id integer primary key, post integer, text text)")
db.execute("create index if not exists posts_author on posts (author)")
db.execute("create index if not exists comments_post on comments (post)")


def rows(sql, *args):
    return [dict(r) for r in db.execute(sql, args)]


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, value):
        data = json.dumps(value).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def form(self):
        size = int(self.headers.get("Content-Length", 0))
        q = parse_qs(self.rfile.read(size).decode())
        return lambda k: q.get(k, [""])[0]

    def do_GET(self):
        p = self.path.split("/")
        if self.path == "/posts":
            self.reply(200, rows("select * from posts order by id desc limit 20"))
        elif len(p) == 3 and p[1] == "posts":
            post = rows("select * from posts where id = ?", p[2])
            if post:
                self.reply(200, {"post": post, "comments": rows("select * from comments where post = ? order by id", p[2])})
            else:
                self.reply(404, {"error": "no such post"})
        elif len(p) == 3 and p[1] == "authors":
            self.reply(200, rows("select * from posts where author = ? order by id desc", p[2]))
        else:
            self.reply(404, {"error": "not found"})

    def do_POST(self):
        f = self.form()
        p = self.path.split("/")
        if self.path == "/posts":
            with db:
                cur = db.execute("insert into posts (title, body, author) values (?, ?, ?)", (f("title"), f("body"), f("author")))
            self.reply(201, {"id": cur.lastrowid})
        elif len(p) == 4 and p[3] == "comments":
            with db:
                db.execute("insert into comments (post, text) values (?, ?)", (p[2], f("text")))
            self.reply(201, {"ok": True})
        elif len(p) == 4 and p[3] == "delete":
            with db:
                db.execute("delete from posts where id = ?", (p[2],))
                db.execute("delete from comments where post = ?", (p[2],))
            self.reply(200, {"ok": True})
        else:
            self.reply(404, {"error": "not found"})


HTTPServer(("", 8080), Handler).serve_forever()
