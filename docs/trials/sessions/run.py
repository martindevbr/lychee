"""Whole sessions of a coding agent, the same tasks in Lychee and in Python.

    python docs/trials/sessions/run.py --reps 3 [--model haiku] [--tasks report,calc] [--langs lychee,python]

Each session is `claude -p` in an empty directory, with the tools Bash, Read, Write and Edit,
a short system prompt that is the same for both languages, and none of the user's settings,
memory, skills or servers. The Lychee sessions are told to run `lychee spec`, since no model
was trained on the language; nothing else is given to them.

The finished program is judged by hidden tests here, which the task text describes but the
model does not see. Everything counts: tokens written, tokens read (new, and again from the
cache), the price at the list prices, and the turns. One JSON line per session goes to
docs/trials/sessions/results.jsonl, or to the file given with --out; --keep copies the programs to
the folder `programs` beside that file and leaves the transcripts in target/trials.

--skill gives the Lychee sessions the skill of SKILLS/lychee, copied to skills/lychee in the
working directory: `prompt` also puts the text of SKILL.md in the prompt, as an agent does once it
has loaded the skill, and `folder` only names the file in one line. The instruction to run
`lychee spec` is then left out of the prompt, since the skill has to give it.
"""
import argparse
import concurrent.futures
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
EXE = ".exe" if os.name == "nt" else ""
# Sessions and judges start servers: on every interface, each new program would make the
# Windows firewall ask the person at the computer for permission.
os.environ["LYCHEE_HOST"] = "127.0.0.1"
LYCHEE = os.environ.get("TRIAL_LYCHEE") or os.path.join(ROOT, "target", "release", "lychee" + EXE)

SETUP = ""
SKILL = ""
PROGRAMS = os.path.join(HERE, "programs")
SKILL_DIR = os.path.join(ROOT, "SKILLS", "lychee")
# The directory is named because Git Bash shows a folder under TEMP as /tmp/..., which the Write
# tool takes for another place: sessions lost several turns looking for the file they had written.
SYSTEM = "You are a programmer. Work in the current directory, {dir}, with the tools you have. Do the task, check that it works, and stop. Stop any server you start, by its own process id and never by name: other programs run here. End with one short sentence."
LANGS = {
    "lychee": "Write it in Lychee, in the file main.lych. Lychee is a small compiled language that you have not seen before: run `lychee spec` first and read it. The command is `lychee run main.lych [args]`.",
    "python": "Write it in Python 3 with the standard library only, in the file main.py. The command is `python main.py [args]`.",
}

TASKS = {
    "report": """Write a program that reads log lines from standard input and prints a report.
A valid line has exactly four fields separated by single spaces: a date like 2026-01-05, a level (DEBUG, INFO, WARN or ERROR), a component name, and a duration in milliseconds, a whole number that is not negative. Ignore empty lines. Any other line is invalid.
Output, in this order:
- `invalid N`, the number of invalid lines;
- for each level that occurs, in the order DEBUG, INFO, WARN, ERROR, a line `LEVEL COUNT`;
- for each component, a line `NAME COUNT TOTAL AVERAGE`, the average with two decimals; highest average first, ties by name.""",
    "calc": """Write a calculator that reads lines from standard input and prints one line for each line that is not empty.
A line is an expression, or `name = expression`, which stores the value and prints it. Expressions have numbers (`12`, `0.5`), names of variables, `+ - * /`, unary minus, and parentheses, with the usual precedence and left association; spaces may appear anywhere between them.
Print the value with exactly four decimals. For errors print, instead of a value: `error: division by zero`, `error: unknown variable NAME`, or `error: syntax`. A failed line does not change any variable, and the program goes on.""",
    "orders": """Write a program that reads a JSON array of orders from standard input and prints a JSON object.
An order is {"id": 7, "customer": {"name": "Ann", "email": "a@x.io"}, "items": [{"sku": "p1", "qty": 2, "price": 1250}], "coupon": "TEN"}. Prices are whole cents. `email` and `coupon` may be missing or null.
An order is invalid when it has no items, or an item whose qty is less than 1. The value of a valid order is the sum of qty * price; coupon TEN takes off a tenth of it, the discount rounded down to whole cents; coupon FIVE takes off 500 cents, but never below 0; any other coupon is ignored.
Print {"total": sum of all valid orders, "customers": [{"name": ..., "orders": number of valid orders, "spent": cents}], "invalid": [ids of invalid orders in input order]}. Customers with at least one valid order, highest spent first, ties by name.
If the input is not such an array, print nothing on standard output, a message on standard error, and exit with code 1.""",
    "todo": """Write a command-line to-do list that keeps its data in a file in the current directory between runs.
- `add TEXT` stores a task and prints its number. Numbers start at 1 and are never used again, even after a task is removed.
- `list` prints one line per task, in order of number: `[ ] 1 buy milk`, or `[x] 1 buy milk` when it is done. It prints nothing when there are none.
- `done N` marks a task as done, `rm N` removes it; both print nothing.
- `find WORD` prints, in the format of list, the tasks whose text contains WORD, ignoring upper and lower case.
For a number that does not exist print `error: no task N` on standard error and exit with code 1. For a missing or unknown command, or a missing or malformed argument, print a line starting with `usage:` on standard error and exit with code 2. The text may contain any characters, such as quotes, commas, tabs and accents.""",
    "api": """Write an HTTP server that keeps items in memory. The port is the first command-line argument; listen on 127.0.0.1 or on all addresses.
An item is {"id": 1, "name": "bolt", "qty": 3}. All answers with a body are JSON with content type application/json.
- `POST /items` with {"name": ..., "qty": ...} creates an item, with ids from 1 up, and answers 201 with it. The name must be a string that is not empty, qty a whole number of 0 or more; otherwise, or when the body is not JSON, answer 400 with {"error": some message}.
- `GET /items` answers 200 with an array of all items in order of id. `GET /items?min=5` gives only those with a qty of at least 5.
- `GET /items/ID` answers 200 with the item, `PUT /items/ID` with a body as for POST replaces its name and qty and answers 200 with it, `DELETE /items/ID` removes it and answers 204 without a body. For an id that does not exist answer 404 with {"error": "not found"}.
- Any other path answers 404 with {"error": "not found"}.""",
}


import more
import tries
FIRST = list(TASKS)
TASKS.update(more.TASKS)
# Tasks that begin with a program: a folder here with main.lych and main.py.
GIVEN = {"fix"}


# ---- hidden tests: each returns the list of what failed ----

def run(cmd, stdin="", cwd=None):
    p = subprocess.run(cmd, input=stdin.encode(), capture_output=True, timeout=20, cwd=cwd)
    return p.returncode, p.stdout.decode("utf-8", "replace").replace("\r\n", "\n"), p.stderr.decode("utf-8", "replace")


def judge_report(cmd, d):
    bad = []
    big = "".join(f"2026-01-05 INFO c{i % 7} {i}\n" for i in range(20000))
    stats = {}
    for i in range(20000):
        a = stats.setdefault(f"c{i % 7}", [0, 0])
        a[0] += 1
        a[1] += i
    bigout = "invalid 0\nINFO 20000\n" + "".join(f"{n} {c} {t} {t / c:.2f}\n" for n, (c, t) in sorted(stats.items(), key=lambda x: (-x[1][1] / x[1][0], x[0])))
    for name, text, want in [
        ("example", "2026-01-05 ERROR db 350\n2026-01-05 INFO web 20\n\n2026-01-06 INFO db 51\nhello\n", "invalid 1\nINFO 2\nERROR 1\ndb 2 401 200.50\nweb 1 20 20.00\n"),
        ("empty", "", "invalid 0\n"),
        ("ties", "2026-01-05 WARN b 10\n2026-01-05 WARN a 10\n2026-01-05 DEBUG c 10", "invalid 0\nDEBUG 1\nWARN 2\na 1 10 10.00\nb 1 10 10.00\nc 1 10 10.00\n"),
        ("invalid", "2026-01-05 FATAL db 1\n2026-01-05 INFO db -1\n2026-01-05 INFO db x\n2026-01-05 INFO db\n2026-01-05 INFO db 1 2\n2026-01-05  INFO db 1\n2026-01-05 INFO db 1.5\n2026-01-05 INFO db 0\n", "invalid 7\nINFO 1\ndb 1 0 0.00\n"),
        ("big", big, bigout),
    ]:
        try:
            code, out, _ = run(cmd, text, d)
            if code != 0 or out.rstrip() != want.rstrip():
                bad.append(name)
        except subprocess.TimeoutExpired:
            bad.append(name + " (time)")
    return bad


def judge_calc(cmd, d):
    cases = [("1 + 2 * 3", "7.0000"), ("(1+2)*3", "9.0000"), ("10 / 4", "2.5000"), ("8 / 4 / 2", "1.0000"), ("7 - 2 - 1", "4.0000"), ("-3 + 5", "2.0000"), ("2 * -3", "-6.0000"), ("--4", "4.0000"), ("-(2 + 3)", "-5.0000"),
             ("0.5 * 3", "1.5000"), ("x = 4", "4.0000"), ("x * x", "16.0000"), ("  y=x+1  ", "5.0000"), ("y", "5.0000"), ("1 / 0", "error: division by zero"), ("x = 1 / 0", "error: division by zero"), ("x", "4.0000"), ("z + 1", "error: unknown variable z"),
             ("1 +", "error: syntax"), ("(1", "error: syntax"), ("1 2", "error: syntax"), (")", "error: syntax"), ("3 = 4", "error: syntax"), ("1 $ 2", "error: syntax"), ("abc = 2", "2.0000"), ("abc*abc", "4.0000"), ("5 / (x - 4)", "error: division by zero"), ("1/3", "0.3333")]
    code, out, _ = run(cmd, "\n".join(c[0] for c in cases) + "\n\n", d)
    got = out.rstrip("\n").split("\n")
    bad = [] if code == 0 else ["exit code"]
    if len(got) != len(cases):
        return bad + [f"{len(got)} lines"]
    return bad + [c for (c, want), g in zip(cases, got) if g != want]


def judge_orders(cmd, d):
    def o(i, name, items, **k):
        return {"id": i, "customer": {"name": name}, "items": [{"sku": "s", "qty": q, "price": p} for q, p in items], **k}
    cases = {
        "example": ([o(1, "Ann", [(2, 1250)], coupon="TEN"), o(2, "Bob", [(1, 300)], coupon="FIVE"), o(3, "Ann", [(1, 999)]), o(4, "Cy", []), o(5, "Bob", [(0, 5), (1, 5)])],
                    {"total": 3249, "customers": [{"name": "Ann", "orders": 2, "spent": 3249}, {"name": "Bob", "orders": 1, "spent": 0}], "invalid": [4, 5]}),
        "empty": ([], {"total": 0, "customers": [], "invalid": []}),
        "rounding and ties": ([o(1, "b", [(1, 1005)], coupon="TEN"), o(2, "a", [(1, 905)], coupon=None), o(3, "Zoë \"Z\"", [(3, 700)], coupon="X")],
                              {"total": 3910, "customers": [{"name": "Zoë \"Z\"", "orders": 1, "spent": 2100}, {"name": "a", "orders": 1, "spent": 905}, {"name": "b", "orders": 1, "spent": 905}], "invalid": []}),
    }
    bad = []
    for name, (data, want) in cases.items():
        for k, x in enumerate(data):
            if k % 2:
                x["customer"]["email"] = None if k % 3 else "x@y.z"
        code, out, _ = run(cmd, json.dumps(data, ensure_ascii=name != "example"), d)
        try:
            if code != 0 or json.loads(out) != want:
                bad.append(name)
        except ValueError:
            bad.append(name + " (not JSON)")
    for text in ("{\"id\": 1}", "[1, 2]", "nope", ""):
        code, out, err = run(cmd, text, d)
        if code != 1 or out.strip() or not err.strip():
            bad.append("error for " + repr(text))
    return bad


def judge_todo(cmd, d):
    bad = []
    d = tempfile.mkdtemp(dir=d)

    def t(args, code, out, err=None):
        c, o, e = run(cmd + args, "", d)
        if c != code or o.rstrip("\n") != out or (err is not None and not e.startswith(err)):
            bad.append(" ".join(args) or "(no command)")
    t(["list"], 0, "")
    t(["add", "buy milk"], 0, "1")
    t(["add", 'say "hi", then\tgo, ação'], 0, "2")
    t(["add", "Milk the cow"], 0, "3")
    t(["done", "2"], 0, "")
    t(["list"], 0, '[ ] 1 buy milk\n[x] 2 say "hi", then\tgo, ação\n[ ] 3 Milk the cow')
    t(["find", "MILK"], 0, "[ ] 1 buy milk\n[ ] 3 Milk the cow")
    t(["rm", "3"], 0, "")
    t(["add", "last"], 0, "4")
    t(["done", "3"], 1, "", "error: no task 3")
    t(["rm", "99"], 1, "", "error: no task 99")
    t(["done", "x"], 2, "", "usage:")
    t(["done"], 2, "", "usage:")
    t([], 2, "", "usage:")
    t(["fly"], 2, "", "usage:")
    t(["find", "zzz"], 0, "")
    t(["list"], 0, '[ ] 1 buy milk\n[x] 2 say "hi", then\tgo, ação\n[ ] 4 last')
    return bad


def judge_api(cmd, d):
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    p = subprocess.Popen(cmd + [str(port)], cwd=d, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    bad = []

    def t(method, path, body, status, want=None):
        data = body if isinstance(body, bytes) else None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data, method=method, headers={"Content-Type": "application/json"} if data else {})
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                code, text, kind = r.status, r.read(), r.headers.get("Content-Type", "")
        except urllib.error.HTTPError as e:
            code, text, kind = e.code, e.read(), e.headers.get("Content-Type", "")
        except OSError as e:
            bad.append(f"{method} {path}: {type(e).__name__}")
            return
        ok = code == status
        if ok and want is not None:
            try:
                got = json.loads(text)
                ok = ("error" in got if want == "error" else got == want) and kind.startswith("application/json")
            except (ValueError, TypeError):
                ok = False
        if ok and status == 204:
            ok = text == b""
        if not ok:
            bad.append(f"{method} {path} {str(body)[:30]}: {code}")
    try:
        for _ in range(100):
            try:
                socket.create_connection(("127.0.0.1", port), 0.2).close()
                break
            except OSError:
                time.sleep(0.05)
        nf = {"error": "not found"}
        t("GET", "/items", None, 200, [])
        t("POST", "/items", {"name": "bolt", "qty": 3}, 201, {"id": 1, "name": "bolt", "qty": 3})
        t("POST", "/items", {"name": "porca é", "qty": 0}, 201, {"id": 2, "name": "porca é", "qty": 0})
        t("POST", "/items", {"name": "nut", "qty": 9}, 201, {"id": 3, "name": "nut", "qty": 9})
        for b in ({"name": "", "qty": 1}, {"name": "x"}, {"qty": 1}, {"name": "x", "qty": -1}, {"name": "x", "qty": "1"}, {"name": 5, "qty": 1}, [1], b"{oops"):
            t("POST", "/items", b, 400, "error")
        t("GET", "/items?min=3", None, 200, [{"id": 1, "name": "bolt", "qty": 3}, {"id": 3, "name": "nut", "qty": 9}])
        t("GET", "/items/2", None, 200, {"id": 2, "name": "porca é", "qty": 0})
        t("PUT", "/items/2", {"name": "washer", "qty": 7}, 200, {"id": 2, "name": "washer", "qty": 7})
        t("PUT", "/items/2", {"name": "washer"}, 400, "error")
        t("PUT", "/items/9", {"name": "a", "qty": 1}, 404, nf)
        t("DELETE", "/items/1", None, 204)
        t("DELETE", "/items/1", None, 404, nf)
        t("GET", "/items/1", None, 404, nf)
        t("GET", "/items/abc", None, 404, nf)
        t("GET", "/nothing", None, 404, nf)
        t("POST", "/items", {"name": "new", "qty": 1}, 201, {"id": 4, "name": "new", "qty": 1})
        t("GET", "/items", None, 200, [{"id": 2, "name": "washer", "qty": 7}, {"id": 3, "name": "nut", "qty": 9}, {"id": 4, "name": "new", "qty": 1}])
    finally:
        p.kill()
        p.wait()
    return bad


def instructions(lang, work):
    if lang != "lychee" or not SKILL:
        return LANGS[lang]
    shutil.copytree(SKILL_DIR, os.path.join(work, "skills", "lychee"))
    task = "Write it in Lychee, in the file main.lych."
    if SKILL == "folder":
        return task + " For this language there is a skill: read skills/lychee/SKILL.md first and follow it."
    with open(os.path.join(SKILL_DIR, "SKILL.md"), encoding="utf-8") as f:
        text = f.read().split("---\n", 2)[2].strip()
    return task + " This skill applies; its files are in skills/lychee.\n\n<skill name=\"lychee\">\n" + text + "\n</skill>"


def run_all(cmd, cwd, env, limit):
    """Runs a session and then ends whatever it started and left running, such as a server
    on a port that the next session would want."""
    if os.name != "nt":
        p = subprocess.Popen(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
        end = lambda: os.killpg(p.pid, signal.SIGKILL)
    else:
        import ctypes
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateJobObjectW.restype = ctypes.c_void_p
        job = ctypes.c_void_p(k.CreateJobObjectW(None, None))
        p = subprocess.Popen(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        # What the session starts from now on belongs to the job too.
        if not k.AssignProcessToJobObject(job, ctypes.c_void_p(int(p._handle))):
            print("cannot watch the processes of this session:", ctypes.get_last_error(), file=sys.stderr)

        def end():
            k.TerminateJobObject(job, 1)
            k.CloseHandle(job)
    out, err = [], []
    # A server left behind holds the pipes open, so they are read apart from the wait.
    readers = [threading.Thread(target=lambda f=f, b=b: b.append(f.read()), daemon=True) for f, b in ((p.stdout, out), (p.stderr, err))]
    for t in readers:
        t.start()
    try:
        p.wait(limit)
    finally:
        try:
            end()
        except ProcessLookupError:
            pass
        for t in readers:
            t.join(10)
    return subprocess.CompletedProcess(cmd, p.returncode, b"".join(out), b"".join(err))


def session(lang, task, rep, model, keep):
    d = tempfile.mkdtemp(prefix=f"trial-{lang}-{task}-")
    tools = os.path.join(d, "bin")
    os.mkdir(tools)
    shutil.copy(LYCHEE, os.path.join(tools, "lychee" + EXE))
    work = os.path.join(d, "work")
    os.mkdir(work)
    ext = "lych" if lang == "lychee" else "py"
    if task in GIVEN:
        shutil.copy(os.path.join(HERE, task, "main." + ext), work)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "LYCHEE", "ZAPHEXOR"))}
    env["LYCHEE_HOST"] = os.environ["LYCHEE_HOST"]
    env["PATH"] = tools + os.pathsep + env["PATH"]
    env["PYTHONUTF8"] = "1"
    cmd = [shutil.which("claude"), "-p", TASKS[task] + "\n\n" + (instructions(lang, work).replace("Write it", "It is written", 1) if task in GIVEN else instructions(lang, work)), "--model", model, "--system-prompt", SYSTEM.replace("{dir}", work.replace(os.sep, "/")), "--setting-sources", "project", "--strict-mcp-config", "--disable-slash-commands",
           "--tools", "Bash,Read,Write,Edit", "--allowedTools", "Bash,Read,Write,Edit",
           # A session once stopped every python on the machine, this script included.
           "--disallowedTools", "Bash(taskkill *),Bash(pkill *),Bash(killall *),Bash(*Stop-Process*),Bash(*taskkill*),Bash(*pkill*),Bash(*killall*)", "--no-session-persistence", "--output-format", "stream-json", "--verbose"]
    t0 = time.time()
    row = {"setup": SETUP, "lang": lang, "task": task, "rep": rep, "model": model, "lychee": subprocess.run([LYCHEE, "version"], capture_output=True, text=True).stdout.split()[-1]}
    try:
        p = run_all(cmd, work, env, 900)
    except subprocess.TimeoutExpired:
        return {**row, "error": "time"}
    if keep:
        raw = os.path.join(ROOT, "target", "trials")
        os.makedirs(raw, exist_ok=True)
        with open(os.path.join(raw, "-".join([x for x in (SETUP, lang) if x] + [task, f"{rep}.jsonl"])), "wb") as f:
            f.write(p.stdout)
    calls = failed = 0
    end = None
    for line in p.stdout.decode("utf-8", "replace").splitlines():
        try:
            m = json.loads(line)
        except ValueError:
            continue
        # Some system events carry a plain text as their message.
        content = m["message"].get("content") if isinstance(m.get("message"), dict) else None
        for c in content if isinstance(content, list) else []:
            calls += c.get("type") == "tool_use"
            failed += c.get("type") == "tool_result" and bool(c.get("is_error"))
        if m.get("type") == "result":
            end = m
    if not end:
        return {**row, "error": (p.stderr or p.stdout).decode("utf-8", "replace")[-300:]}
    # The totals of every model: `usage` counts only the last turn when a command that went on in
    # the background woke the session again.
    u = lambda k: sum(m.get(k) or 0 for m in end["modelUsage"].values())
    row.update(turns=end["num_turns"], calls=calls, failed_calls=failed, seconds=round(time.time() - t0), out=u("outputTokens"), think=u("thinkingTokens"), new=u("inputTokens") + u("cacheCreationInputTokens"), cached=u("cacheReadInputTokens"), usd=round(end["total_cost_usd"], 5), result=end.get("subtype"))
    row["errors"] = tries.errors(p.stdout.decode("utf-8", "replace"))
    main = os.path.join(work, "main." + ext)
    row["bad"] = ["no program"]
    if os.path.exists(main):
        with open(main, encoding="utf-8", errors="replace") as f:
            text = f.read()
        try:
            import tiktoken
            row["program"] = len(tiktoken.get_encoding("o200k_base").encode(text))
        except ImportError:
            row["program"] = len(text) // 4
        clean = os.path.join(d, "judge")
        os.mkdir(clean)
        if lang == "lychee":
            exe = os.path.join(d, "main" + EXE)
            b = subprocess.run([LYCHEE, "build", main, "-o", exe], capture_output=True)
            prog = [exe] if b.returncode == 0 else None
        else:
            prog = [sys.executable, main]
        if prog:
            try:
                row["bad"] = (globals().get("judge_" + task) or getattr(more, "judge_" + task))(prog, clean)
            except (OSError, subprocess.TimeoutExpired) as e:
                row["bad"] = [type(e).__name__]
        else:
            row["bad"] = ["does not compile"]
        if keep:
            os.makedirs(PROGRAMS, exist_ok=True)
            shutil.copy(main, os.path.join(PROGRAMS, f"{SETUP + '-' if SETUP else ''}{task}-{rep}{os.path.splitext(main)[1]}"))
    shutil.rmtree(d, ignore_errors=True)
    return row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=1)
    ap.add_argument("--first", type=int, default=1, help="number of the first repetition")
    ap.add_argument("--model", default="haiku")
    ap.add_argument("--tasks", default=",".join(FIRST), help="names of tasks; those of more.py are " + ",".join(more.TASKS))
    ap.add_argument("--langs", default=",".join(LANGS))
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--out", default=os.path.join(HERE, "results.jsonl"))
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--setup", default="", help="a name for what is being tried, kept in every row")
    ap.add_argument("--skill", default="", choices=["", "prompt", "folder"], help="give the Lychee sessions the skill of SKILLS/lychee")
    a = ap.parse_args()
    global SETUP, SKILL, PROGRAMS
    SETUP = a.setup or ("skill " + a.skill if a.skill else "")
    SKILL = a.skill
    PROGRAMS = os.path.join(os.path.dirname(os.path.abspath(a.out)), "programs")
    jobs = [(l, t, r, a.model, a.keep) for r in range(a.first, a.first + a.reps) for t in a.tasks.split(",") for l in a.langs.split(",")]
    with concurrent.futures.ThreadPoolExecutor(a.jobs) as ex, open(a.out, "a", encoding="utf-8", newline="\n") as f:
        for row in ex.map(lambda j: session(*j), jobs):
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            f.flush()
            print(json.dumps(row, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
