"""Second set of tasks, of other kinds than the first five. They were written after the first
five had been studied and before anything was measured on them, as a check that changes made
for the first set help in general. run.py loads them; each `judge_NAME` returns what failed."""
import http.server
import json
import subprocess
import threading

TASKS = {
    "config": """Write a program that reads a configuration file from standard input and prints it flattened.
- A line `[a.b]` starts a section; lines before the first section belong to no section. Section names are one or more words of letters, digits, `_` and `-`, joined by dots.
- A line `key = value` sets a key, a single such word. Spaces and tabs around the key, the value and the whole line do not count. The value may be empty.
- A value in double quotes keeps what is between them exactly, with the escapes `\\n`, `\\t`, `\\"` and `\\\\`; print it with those four escapes put back, without the quotes. After the closing quote only a comment may follow. Any other escape is an error.
- `#` starts a comment, except inside quotes. Empty lines are ignored.
- In a value, quoted or not, `${name}` stands for the value of a key set earlier, given by its full name (`a.b.key`); an unknown name is an error.
- Setting a key again replaces the value and keeps the place of the first one.
Print one line `full.name=value` for each key, in order. At the first line with an error print only `error on line N` on standard error (nothing on standard output) and exit with code 1.""",
    "mines": """Write a Minesweeper referee that reads a game from standard input.
The first line is `W H`, the width and height. Then come H lines of W characters, `*` for a mine and `.` for a free cell. Then one move per line: `open X Y` or `flag X Y`, with X counted from 0 at the left and Y from 0 at the top.
- `flag` puts a flag on a closed cell, or takes it away. On an open cell it does nothing.
- `open` on a flagged or already open cell does nothing. On a mine, the game is lost. Otherwise the cell opens; when none of its up to eight neighbours is a mine, all neighbours that are closed and have no flag open too, and so on.
- When every cell without a mine is open, the game is won. Moves after the end are ignored.
- A move outside the board, or a line that is not a move, prints `bad move` and changes nothing (also after the end). Ignore empty lines.
After the last line print the board, H lines of W characters: `F` for a flag, `#` for a closed cell, a digit for an open cell with that many mines around it, `.` for an open cell with none, and, when the game is lost, `*` for every mine, flagged or not. Then a last line: `won`, `lost` or `playing`.
Boards may be as large as 500 by 500.""",
    "expenses": """Write a program that reads expenses as CSV from standard input and prints a report by month.
The first line is a header with the columns date, category, amount and note in any order, perhaps with others among them. Fields may be in double quotes, and then may contain commas, line breaks and doubled quotes. Dates are YYYY-MM-DD and must exist in the calendar. Amounts have a dot and at most two decimals (`12`, `12.5`, `-3.25`); a negative one is a refund.
A row with a bad date, a bad amount, or a wrong number of fields is skipped and counted.
For each month that has a valid row, in order, print:
- `YYYY-MM TOTAL`, the total with two decimals;
- for each category of the month, two spaces, `CATEGORY TOTAL PERCENT%`, highest total first and ties by name; the percentage is of the month's total, with one decimal (print `-` instead of the number and the sign % when the total of the month is not above zero);
- two spaces and `weekend TOTAL`, the part spent on Saturdays and Sundays.
At the end print `skipped N`, and `busiest YYYY-MM-DD TOTAL`, the day with the highest total (the earliest on a tie); leave this line out when there are no valid rows. Totals must be exact, to the cent.""",
    "client": """Write a program that collects data from an HTTP server. Its address, such as http://127.0.0.1:5000, is the first command-line argument.
- `GET /users?page=1` answers {"users": [{"id": 1, "name": "Ann", "team": "red"}, ...], "next": 2}. `next` is the number of the following page, or null on the last one. `team` may be null or missing.
- `GET /users/ID/points` answers a JSON array of whole numbers, or status 404 for a user without points, which counts as an empty array.
- Any request may answer with status 503. Then send it again, up to 5 times in all, waiting 50 ms between tries.
Compute for each team the number of users and the sum of all their points; users without a team count under the name `none`. Send the result with `POST /report`, content type application/json, as {"teams": [{"name": "red", "users": 2, "points": 30}, ...]}, most points first, ties by name. The server answers {"id": "..."}.
Print one line `NAME USERS POINTS` per team, in the same order, then `report ID` with the id of the answer.
When a request fails for good (still 503 after 5 tries, or any other unexpected status, or no connection), print a message on standard error and exit with code 1.""",
    "fix": """The program in the current directory keeps a warehouse. It reads one command per line and prints an answer for each. It is meant to do this:
- `new SKU PRICE NAME...` adds a product, price in cents. `in SKU QTY` and `out SKU QTY` move stock; `out` may only take what is free, that is, in stock and not reserved.
- `reserve ORDER SKU QTY` sets stock aside for an order, creating the order when it is new. `cancel ORDER` gives the reserved stock back. `ship ORDER` takes the goods out of the stock and the reservation, and prints the value of the order.
- `day` starts the next day. `stock` lists stock, free quantity and name of every product, and the value of all stock. `history SKU` lists the movements of a product. Money is printed like `12.05`.
Users complain of three things: amounts of money sometimes look wrong, `out` sometimes takes goods that are reserved, and after orders are shipped the free quantity is too low. Find the causes and fix them.
Then add two commands. `top N` prints the N products with the most units shipped in orders (not by `out`), as `SKU UNITS`, most units first and ties by SKU, leaving out products that never shipped; it prints `nothing` when there are none. `rename SKU NAME...` changes the name of a product and prints `ok`. Errors are reported in the way of the other commands. Do not change anything else in what the program does.""",
    "vm": """Write an interpreter for a small stack language. The program to run is read from the file named by the first command-line argument, and its input from standard input.
A source is words separated by spaces and line breaks; `#` starts a comment to the end of the line.
- A whole number (`12`, `-3`) pushes itself. A text in double quotes on one line (which may contain spaces and `#`, no escapes) pushes a text.
- `+ - * / %` take two numbers (the first pushed is on the left); division rounds down, and the remainder has the sign of the divisor. `+` on two texts joins them. `=` compares two values of any kind, `<` and `>` two numbers; they push 1 or 0.
- `dup` `drop` `swap` `over` work on the top of the stack as in Forth.
- `NAME!` takes a value and stores it in the variable NAME (letters only); `NAME@` pushes it.
- `if ... else ... end` (the `else` part may be missing) takes a number, and 0 is false. `while COND do ... end` runs COND, takes a number, and repeats while it is not 0. They nest.
- `def NAME ... end` defines a word at the outermost level; using NAME runs it. It may call itself and words defined later in the file. Definitions share the variables and the stack.
- `print` takes a value and prints it on a line. `read` pushes the next line of the input as a number when it looks like one and as a text otherwise; at the end of the input it pushes the text `eof`.
On an error print `error: MESSAGE` on standard error, after everything printed before it, and exit with code 1. The messages are `stack empty`, `type mismatch`, `division by zero`, `unknown word WORD`, `unset variable NAME`, and `syntax` for a wrong structure (a missing or extra `end`, `else` or `do`, a text that is not closed), which is reported before anything runs. An unknown word is an error only when it is reached. A loop of a million steps should take less than a few seconds.""",
}


def run(cmd, stdin="", cwd=None):
    p = subprocess.run(cmd, input=stdin.encode(), capture_output=True, timeout=20, cwd=cwd)
    return p.returncode, p.stdout.decode("utf-8", "replace").replace("\r\n", "\n"), p.stderr.decode("utf-8", "replace").replace("\r\n", "\n")


def check(cmd, d, cases):
    """Cases are (name, input, code, output); the last lines may miss their line ending."""
    bad = []
    for name, text, code, want in cases:
        try:
            c, out, err = run(cmd, text, d)
        except subprocess.TimeoutExpired:
            bad.append(name + " (time)")
            continue
        if c != code or out.rstrip("\n") != want.rstrip("\n") or (code and not err.strip()):
            bad.append(name)
    return bad


def judge_config(cmd, d):
    def err(name, text, n):
        try:
            c, out, e = run(cmd, text, d)
        except subprocess.TimeoutExpired:
            return [name + " (time)"]
        return [] if (c, out, e.strip()) == (1, "", f"error on line {n}") else [name]
    return check(cmd, d, [
        ("plain", "a = 1\n\n# note\n[s]\nb=two words  # c\n  [ s.t-1 ]  \n\tc_1\t=\t\n".replace("[ s.t-1 ]", "[s.t-1]"), 0, "a=1\ns.b=two words\ns.t-1.c_1=\n"),
        ("quotes", 'a = "  x # y  " # c\nb = "l\\n\\t\\"q\\" \\\\"\nc = "é, ç"\n', 0, 'a=  x # y  \nb=l\\n\\t\\"q\\" \\\\\nc=é, ç\n'),
        ("references", 'a = 1\n[s]\nb = x${a}y${a}\nc = "<${s.b}>"\n[t]\nd = ${s.c}${s.b}\n', 0, "a=1\ns.b=x1y1\ns.c=<x1y1>\nt.d=<x1y1>x1y1\n"),
        ("again", "a = 1\nb = ${a}\na = 2\nc = ${a}\n[s]\na = 3\n[s]\na = 4", 0, "a=2\nb=1\nc=2\ns.a=4\n"),
        ("empty", "", 0, ""),
        ("equals in value", "a = b = c\n", 0, "a=b = c\n"),
    ]) + err("no equals", "a = 1\nhello\n", 2) + err("bad section", "[a\nb = 1\n", 1) + err("bad section name", "\n[a..b]\n", 2) + err("bad key", "a b = 1\n", 1) + err("empty key", " = 1\n", 1) + err("unknown name", "a = ${b}\nb = 1\n", 1) \
        + err("open quote", 'a = "x\n', 1) + err("after quote", 'x = 1\n\na = "x" y\n', 3) + err("bad escape", 'a = "\\q"\n', 1) + err("short name", "[s]\na = 1\nb = ${a}\n", 3)


def judge_mines(cmd, d):
    n = 500
    big = f"{n} {n}\n" + ("." * n + "\n") * (n - 1) + "." * (n - 1) + "*\n"
    bigout = ("." * n + "\n") * (n - 2) + "." * (n - 2) + "11\n" + "." * (n - 2) + "1#\n"
    b = "4 3\n*...\n....\n...*\n"
    return check(cmd, d, [
        ("none", b, 0, "####\n####\n####\nplaying\n"),
        ("one", b + "open 1 0\n", 0, "#1##\n####\n####\nplaying\n"),
        ("flood", b + "open 3 0\n", 0, "#1..\n#111\n####\nplaying\n".replace("#1..\n#111", "#1..\n#111")),
        ("won", b + "open 3 0\nopen 0 2\nopen 0 0\n", 0, "#1..\n1111\n..1#\nwon\n"),
        ("lost", b + "flag 0 0\nopen 0 0\nopen 3 2\nopen 1 0\n", 0, "*###\n####\n###*\nlost\n"),
        ("flags", b + "flag 2 0\nopen 3 0\nopen 2 0\nflag 3 0\nflag 1 1\nflag 1 1\n", 0, "##F.\n##11\n####\nplaying\n"),
        ("bad", b + "open 4 0\nopen -1 0\n\nflag 0\nhop 1 1\nopen a b\nopen 3 2\nopen 0 9\n", 0, "bad move\n" * 6 + "*###\n####\n###*\nlost\n"),
        ("wrong flag", "3 1\n..*\nflag 0 0\nflag 2 0\nopen 1 0\nflag 0 0\nopen 0 0\n", 0, ".1F\nwon\n"),
        ("big", big + "open 0 0\n", 0, bigout + "won\n"),
    ])


def judge_expenses(cmd, d):
    head = "date,category,amount,note\n"
    many = head + "".join(f"2025-{1 + i % 12:02d}-{1 + i % 28:02d},c{i % 3},0.10,x\n" for i in range(30000))
    c, want = {}, []
    import datetime
    for i in range(30000):
        m, day, k = 1 + i % 12, 1 + i % 28, i % 3
        x = c.setdefault(m, [{}, 0])
        x[0][k] = x[0].get(k, 0) + 10
        x[1] += 10 * (datetime.date(2025, m, day).weekday() > 4)
    days = {}
    for i in range(30000):
        k = f"2025-{1 + i % 12:02d}-{1 + i % 28:02d}"
        days[k] = days.get(k, 0) + 10
    for m in sorted(c):
        t = sum(c[m][0].values())
        want += [f"2025-{m:02d} {t / 100:.2f}"] + [f"  c{k} {v / 100:.2f} {100 * v / t:.1f}%" for k, v in sorted(c[m][0].items(), key=lambda x: (-x[1], x[0]))] + [f"  weekend {c[m][1] / 100:.2f}"]
    top = min(days, key=lambda k: (-days[k], k))
    want += ["skipped 0", f"busiest {top} {days[top] / 100:.2f}"]
    return check(cmd, d, [
        ("example", head + '2026-02-07,food,12.5,"a, ""b""\nc"\n2026-02-06,rent,100,\n2026-01-31,food,0.05,\n2026-02-08,food,7.50,x\n', 0,
         "2026-01 0.05\n  food 0.05 100.0%\n  weekend 0.05\n2026-02 120.00\n  rent 100.00 83.3%\n  food 20.00 16.7%\n  weekend 20.00\nskipped 0\nbusiest 2026-02-06 100.00\n"),
        ("columns", 'note,"amount",who,date,category\nx,3,me,2024-02-29,"a, b"\n', 0, "2024-02 3.00\n  a, b 3.00 100.0%\n  weekend 0.00\nskipped 0\nbusiest 2024-02-29 3.00\n"),
        ("skipped", head + "2026-02-29,a,1,\n2026-13-01,a,1,\n2026-1-01,a,1,\n2026-01-01,a,1.234,\n2026-01-01,a,x,\n2026-01-01,a,1\n2026-01-01,a,,\n2026-01-01,b,1.5,\n", 0, "2026-01 1.50\n  b 1.50 100.0%\n  weekend 0.00\nskipped 7\nbusiest 2026-01-01 1.50\n"),
        ("refund", head + "2026-03-01,a,-3.25,\n2026-03-02,b,3.25,\n2026-03-03,b,-0.05,\n", 0, "2026-03 -0.05\n  b 3.20 -\n  a -3.25 -\n  weekend -3.25\nskipped 0\nbusiest 2026-03-02 3.25\n"),
        ("nothing", head, 0, "skipped 0\n"),
        ("many", many, 0, "\n".join(want)),
    ])


def judge_client(cmd, d):
    def play(users, points, busy=0, dead=None, size=2):
        """Serves the data; every request answers 503 `busy` times first. Returns code, output, report."""
        seen, got = {}, []

        class H(http.server.BaseHTTPRequestHandler):
            def answer(self, status, body):
                data = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def handle_one(self, body=None):
                key = self.command + self.path
                seen[key] = seen.get(key, 0) + 1
                if seen[key] <= busy:
                    return self.answer(503, {"error": "busy"})
                if dead and dead in self.path:
                    return self.answer(500, {"error": "broken"})
                if self.command == "POST" and self.path == "/report":
                    got.append((self.headers.get("Content-Type", ""), body))
                    return self.answer(201, {"id": "r-77"})
                if self.path.startswith("/users?page="):
                    p = int(self.path.split("=")[1])
                    return self.answer(200, {"users": users[(p - 1) * size:p * size], "next": p + 1 if p * size < len(users) else None})
                parts = self.path.split("/")
                if len(parts) == 4 and parts[1] == "users" and parts[3] == "points" and int(parts[2]) in points:
                    return self.answer(200, points[int(parts[2])])
                self.answer(404, {"error": "not found"})

            def do_GET(self):
                self.handle_one()

            def do_POST(self):
                self.handle_one(self.rfile.read(int(self.headers.get("Content-Length") or 0)))

            def log_message(self, *a):
                pass
        s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        try:
            c, out, err = run(cmd + [f"http://127.0.0.1:{s.server_port}"], "", d)
        except subprocess.TimeoutExpired:
            c, out, err = "time", "", ""
        s.shutdown()
        s.server_close()
        return c, out, err, got
    users = [{"id": 1, "name": "Ann", "team": "red"}, {"id": 2, "name": "Zoë", "team": None}, {"id": 5, "name": "Cy", "team": "blue"}, {"id": 6, "name": "Di"}, {"id": 9, "name": "Ed", "team": "red"}]
    points = {1: [10, 5], 2: [3], 5: [], 9: [1, 1, 1]}
    bad = []
    for name, u, p, busy, text in [
        ("example", users, points, 0, "red 2 18\nnone 2 3\nblue 1 0\n"),
        ("busy", users, points, 4, "red 2 18\nnone 2 3\nblue 1 0\n"),
        ("ties", [{"id": 1, "name": "x", "team": "b"}, {"id": 2, "name": "y", "team": "a"}], {1: [4], 2: [4]}, 1, "a 1 4\nb 1 4\n"),
        ("nobody", [], {}, 0, ""),
    ]:
        c, out, err, got = play(u, p, busy)
        want = {"teams": [{"name": l.split()[0], "users": int(l.split()[1]), "points": int(l.split()[2])} for l in text.splitlines()]}
        try:
            ok = c == 0 and out.rstrip("\n") == text + "report r-77" and len(got) == 1 and got[0][0].startswith("application/json") and json.loads(got[0][1]) == want
        except ValueError:
            ok = False
        if not ok:
            bad.append(name)
    for name, k in [("always busy", {"busy": 5}), ("status 500", {"dead": "/users/5"}), ("report refused", {"dead": "/report"})]:
        c, out, err, got = play(users, points, **k)
        if c != 1 or got or not err.strip():
            bad.append(name)
    c, out, err = run(cmd + ["http://127.0.0.1:9"], "", d)
    if c != 1 or not err.strip():
        bad.append("no connection")
    return bad


def judge_fix(cmd, d):
    return check(cmd, d, [
        ("money", "new a 105 Big nut\nin a 1\nstock\nnew b 1000 Bolt\nin b 3\nstock\nreserve o a 1\nship o\n", 0, "ok\nstock 1\na 1 1 Big nut\nvalue 1.05\nok\nstock 3\na 1 1 Big nut\nb 3 3 Bolt\nvalue 31.05\nreserved 1\nshipped o 1.05\n"),
        ("out", "new a 1 A\nin a 10\nreserve o a 4\nout a 7\nout a 6\nout a 1\ncancel o\nout a 4\n", 0, "ok\nstock 10\nreserved 4\nerror: only 6 free\nstock 4\nerror: only 0 free\ncancelled o\nstock 0\n"),
        ("ship", "new a 1 A\nin a 10\nreserve o a 4\nreserve o a 2\nship o\nstock\nout a 4\nship o\ncancel o\n", 0, "ok\nstock 10\nreserved 4\nreserved 2\nshipped o 0.06\na 4 4 A\nvalue 0.04\nstock 0\nerror: order o is shipped\nerror: order o is shipped\n"),
        ("top", "top 3\nnew c 1 C\nnew a 1 A\nnew b 1 B\nnew d 1 D\nin a 50\nin b 50\nin c 50\nin d 50\nout d 40\ntop 2\nreserve o a 5\nreserve o c 5\nreserve o b 9\ntop 5\nship o\nreserve p a 1\nreserve p c 1\nship p\nreserve q a 30\ncancel q\ntop 5\ntop 2\ntop\ntop x\ntop 0\n", 0,
         "nothing\nok\nok\nok\nok\nstock 50\nstock 50\nstock 50\nstock 50\nstock 10\nnothing\nreserved 5\nreserved 5\nreserved 9\nnothing\nshipped o 0.19\nreserved 1\nreserved 1\nshipped p 0.02\nreserved 30\ncancelled q\nb 9\na 6\nc 6\nb 9\na 6\nerror: bad command\nerror: bad number x\nnothing\n"),
        ("rename", "new a 1 A\nrename a Big new name\nstock\nrename a\nrename z Z\n", 0, "ok\nok\na 0 0 Big new name\nvalue 0.00\nerror: bad command\nerror: no product z\n"),
        ("the rest", "new a 5 A\nin a 5\nday\nout a 2\nreserve o a 1\nday\nship o\nhistory a\nhistory z\nfoo\nin a -1\nin a\nreserve o a 1\nnew a 1 A\n", 0, "ok\nstock 5\nday 2\nstock 3\nreserved 1\nday 3\nshipped o 0.05\n1 5 5 in\n2 -2 3 out\n3 -1 2 order o\nerror: no product z\nerror: bad command\nerror: bad number -1\nerror: bad command\nerror: order o is shipped\nerror: product a exists\n"),
    ])


def judge_vm(cmd, d):
    import os
    bad = []
    for i, (name, source, text, code, want, message) in enumerate([
        ("numbers", "1 2 + print 7 2 - print -7 2 / print -7 2 % print 7 -2 % print 6 3 * print", "", 0, "3\n5\n-4\n1\n-1\n18\n", ""),
        ("texts", '"a # b" " c" + print # note "x\n"a" "a" = print "1" 1 = print', "", 0, "a # b c\n1\n0\n", ""),
        ("stack", "1 2 swap print print 5 dup print print 1 2 over print print print 1 drop", "", 0, "1\n2\n5\n5\n1\n2\n1\n", ""),
        ("control", "3 n! while n@ 0 > do n@ 2 = if \"two\" print else n@ print end n@ 1 - n! end 0 if 1 print end", "", 0, "3\ntwo\n1\n", ""),
        ("def", "5 fact print def fact dup 2 < if drop 1 else dup 1 - fact * end end def x 9 end x print", "", 0, "120\n9\n", ""),
        ("read", "0 s! read x! while x@ \"eof\" = 0 = do x@ s@ + s! read x! end s@ print read print", "10\n-3\n5\n", 0, "12\neof\n", ""),
        ("speed", "0 s! 1000000 n! while n@ do s@ n@ + s! n@ 1 - n! end s@ print", "", 0, "500000500000\n", ""),
        ("empty", "1 print +", "", 1, "1\n", "stack empty"),
        ("type", '1 "a" +', "", 1, "", "type mismatch"),
        ("if text", '"a" if 1 print end', "", 1, "", "type mismatch"),
        ("zero", "1 0 /", "", 1, "", "division by zero"),
        ("unknown", "0 if nope end 2 print nope", "", 1, "2\n", "unknown word nope"),
        ("unset", "ab@", "", 1, "", "unset variable ab"),
        ("no end", "1 print 1 if 2 print", "", 1, "", "syntax"),
        ("extra end", "1 print end", "", 1, "", "syntax"),
        ("no do", "while 1 end", "", 1, "", "syntax"),
        ("stray else", "1 print else", "", 1, "", "syntax"),
        ("open text", '1 print "abc', "", 1, "", "syntax"),
        ("inner def", "1 if def a 1 end end", "", 1, "", "syntax"),
    ]):
        path = os.path.join(d, f"p{i}.txt")
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(source)
        try:
            c, out, err = run(cmd + [path], text, d)
        except subprocess.TimeoutExpired:
            bad.append(name + " (time)")
            continue
        if c != code or out.rstrip("\n") != want.rstrip("\n") or (message and err.strip() != "error: " + message):
            bad.append(name)
    return bad
