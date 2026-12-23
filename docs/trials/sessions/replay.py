"""What today's compiler says to the programs of recorded sessions. No model is started.

    python3 replay.py --lychee PATH --out answers.jsonl target/sessions/*lychee*.jsonl     (Linux only)
    python3 replay.py --report answers.jsonl target/sessions/*lychee*.jsonl                (any system)

A transcript kept with run.py --keep has every file that a session wrote, every command that it
ran and what came back. The first form does all of it again, in order, in an empty place: each
session in namespaces of its own, without network, with an empty /tmp, /home and /mnt, so that
its `kill` and `rm` reach nothing. The C:/.../Temp of the recorded machine is /tmp there. Before
each `lychee run`, `test`, `build` or `check` the compiler given also checks the file, and its
diagnostics are kept: one line of JSON per command that called the compiler.

The report compares them with what was answered then, and gives the price of each error: what the
model wrote and read from that answer to its next call of the compiler. It cannot say what the
model would have done after another answer: from there on the recorded edits are still applied.
"""
import argparse
import collections
import concurrent.futures
import glob
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TRIALS = os.path.dirname(HERE)
DIAG = re.compile(r"(?m)^(?:.*?[\s:(])?([\w./\\:-]*?[\w-]+\.lych):(\d+):(\d+) (E\d+) (.*?)(?: \| fix: (.*))?$")
SHIM = """#!/usr/bin/python3
import json, os, subprocess, sys
a, real = sys.argv[1:], "/tmp/.replay/lychee"
if a and a[0] in ("run", "test", "build", "check"):
    f = next((x for x in a[1:] if x.endswith(".lych")), None)
    if f:
        p = subprocess.run([real, "check", f], capture_output=True, text=True, errors="replace")
        with open("/tmp/.replay/log", "a") as o:
            o.write(json.dumps({"cmd": a[0], "file": f, "ok": p.returncode == 0, "said": p.stdout + p.stderr}) + "\\n")
os.execv(real, ["lychee"] + a)
"""


def diags(text):
    """(file, line, code, message, fix) of every diagnostic in a text."""
    return [(os.path.basename(m[1].replace("\\", "/")), int(m[2]), m[4], m[5].strip(), (m[6] or "").strip()) for m in DIAG.finditer(text.replace("\r", ""))]


def steps(path):
    """The calls of a transcript in order: (tool, input, what came back, id of the message)."""
    calls, back, order = {}, {}, []
    for line in open(path, encoding="utf-8"):
        m = json.loads(line)
        content = m["message"].get("content") if isinstance(m.get("message"), dict) else None
        for x in content if isinstance(content, list) else []:
            if x["type"] == "tool_use":
                calls[x["id"]] = (x["name"], x["input"], m["message"]["id"])
                order.append(x["id"])
            elif x["type"] == "tool_result":
                r = x.get("content")
                back[x["tool_use_id"]] = (r if isinstance(r, str) else "".join(y.get("text", "") for y in r or []), bool(x.get("is_error")))
    return [(*calls[i][:2], *back.get(i, ("", True)), calls[i][2]) for i in order]


def names(path):
    base = os.path.basename(path)[:-6]
    task = next(t for t in reversed(base.split("-")) if not t.isdigit())
    return base, task


# ---- the first form ----

def linux(text):
    """Paths of the recorded machine, in every spelling that its shell and its tools took."""
    return re.sub(r"(?i)(?:/c|c:)[/\\]+users[/\\]+[\w.~-]+[/\\]+appdata[/\\]+local[/\\]+temp", "/tmp", text)


def place(path):
    p = linux(path)
    return p.replace("\\", "/") if "\\" in p else p


def inside(path):
    """Runs in the namespaces of one session."""
    base, task = names(path)
    root = next(m["cwd"] for m in map(json.loads, open(path, encoding="utf-8")) if m.get("type") == "system" and m.get("cwd"))
    work = place(root)
    given = json.load(open("/tmp/.replay/given.json"))
    for name, text in given.items():
        os.makedirs(os.path.dirname(os.path.join(work, name)), exist_ok=True)
        with open(os.path.join(work, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    os.makedirs(work, exist_ok=True)
    tools = os.path.join(os.path.dirname(work), "bin")
    os.makedirs(tools, exist_ok=True)
    # On the recorded machine python3 was only the notice of a shop.
    for name, text in {"lychee": SHIM, "lychee.exe": SHIM, "python": '#!/bin/sh\nexec /usr/bin/python3 "$@"\n', "python3": "#!/bin/sh\nexit 49\n", "taskkill": "#!/bin/sh\n", "sleep": "#!/bin/sh\nexec /usr/bin/sleep 0.3\n", "cygpath": '#!/bin/sh\nfor x; do :; done; echo "$x"\n'}.items():
        with open(os.path.join(tools, name), "w") as f:
            f.write(text)
        os.chmod(os.path.join(tools, name), 0o755)
    env = {"PATH": tools + ":/usr/bin:/bin:/usr/sbin:/sbin", "HOME": "/tmp", "LYCHEE_HOST": "127.0.0.1", "LANG": "C.UTF-8", "TMPDIR": "/tmp", "TEMP": "/tmp", "PYTHONUTF8": "1"}
    subprocess.run(["ip", "link", "set", "lo", "up"], env=env)
    cwd, log = work, "/tmp/.replay/log"
    for k, (tool, i, text, failed, _) in enumerate(steps(path)):
        open(log, "w").close()
        row = {"session": base, "step": k, "tool": tool}
        if tool in ("Write", "Edit"):
            if failed:
                continue
            p = place(i["file_path"])
            try:
                if tool == "Write":
                    new = linux(i["content"])
                    os.makedirs(os.path.dirname(p), exist_ok=True)
                else:
                    with open(p, encoding="utf-8", newline="") as f:
                        old = f.read().replace("\r\n", "\n")
                    a, b = linux(i["old_string"]), linux(i["new_string"])
                    if a not in old:
                        raise ValueError("the text to replace is not there")
                    new = old.replace(a, b) if i.get("replace_all") else old.replace(a, b, 1)
                with open(p, "w", encoding="utf-8", newline="") as f:
                    f.write(new)
            except (OSError, ValueError) as e:
                print(json.dumps({**row, "lost": str(e)}), flush=True)
            continue
        if tool != "Bash":
            continue
        cwd = cwd if os.path.isdir(cwd) else work
        with open("/tmp/.replay/out", "wb") as out:
            p = subprocess.Popen(["bash", "-c", linux(i.get("command", "")) + "\nr=$?; pwd > /tmp/.replay/pwd; exit $r"], cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=out, start_new_session=True)
            try:
                code = p.wait(3 if i.get("run_in_background") else 25)
            except subprocess.TimeoutExpired:
                code = "time"
                if not i.get("run_in_background"):
                    os.killpg(p.pid, 9)
        if code != "time":
            now = open("/tmp/.replay/pwd").read().strip()
            # The shell of a session goes back to the start when a command leaves the directory.
            cwd = now if now == work or now.startswith(work + "/") else work
        said = [json.loads(l) for l in open(log)]
        if said or diags(text):
            with open("/tmp/.replay/out", encoding="utf-8", errors="replace") as f:
                shown = f.read(20000)
            row["at"] = {}
            for name, line, *_ in diags(text):
                p = os.path.join(cwd, name)
                if os.path.isfile(p):
                    row["at"][f"{name}:{line}"] = (open(p, encoding="utf-8", errors="replace").read().split("\n") + [""] * line)[line - 1].strip()
            print(json.dumps({**row, "code": code, "calls": said, "out": shown}, ensure_ascii=False), flush=True)


def given_files(task):
    """The files that a session starts with."""
    if task == "fix":
        return {"main.lych": open(os.path.join(HERE, "fix", "main.lych"), encoding="utf-8").read()}
    projects = os.path.join(TRIALS, "projects")
    sys.path.insert(0, projects)
    import tasks
    if task not in tasks.TASKS:
        return {}
    out, base = {}, os.path.join(projects, "depot", "lychee")
    for d, _, files in os.walk(base):
        for n in files:
            p = os.path.join(d, n)
            out[os.path.relpath(p, base).replace(os.sep, "/")] = open(p, encoding="utf-8").read()
    if task == "bugs":
        for name, right, wrong in tasks.BUGS["lychee"]:
            out[name] = out[name].replace(right, wrong)
    return out


def session(path, lychee):
    _, task = names(path)
    given = json.dumps(given_files(task))
    # What the session needs is copied into the new /tmp; then nothing else can be reached.
    script = """set -e; ulimit -v 6000000
exec 7< "$1"; exec 8< "$2"; exec 9< "$3"
mount -t tmpfs -o size=700m none /tmp
mkdir /tmp/.replay; cat <&7 > /tmp/.replay/transcript; cat <&8 > /tmp/.replay/lychee; cat <&9 > /tmp/.replay/replay.py
cat > /tmp/.replay/given.json; chmod +x /tmp/.replay/lychee
mv /tmp/.replay/transcript "/tmp/.replay/$4"
for d in /mnt /home /media /run; do mount -t tmpfs none $d 2>/dev/null || true; done
cd /tmp; exec python3 /tmp/.replay/replay.py --inside "/tmp/.replay/$4" """
    p = subprocess.run(["unshare", "-Urnmpf", "--mount-proc", "--kill-child", "bash", "-c", script, "replay", path, lychee, os.path.abspath(__file__), os.path.basename(path)], input=given.encode(), capture_output=True)
    if p.returncode:
        print(os.path.basename(path), p.stderr.decode()[-500:], file=sys.stderr)
    return p.stdout.decode()


def replay(files, lychee, out, jobs):
    with concurrent.futures.ThreadPoolExecutor(jobs) as ex, open(out, "w", encoding="utf-8", newline="\n") as f:
        for text in ex.map(lambda p: session(p, lychee), files):
            f.write(text)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--lychee", help="the compiler to test, for Linux")
    ap.add_argument("--out", default="answers.jsonl")
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--report", help="answers to compare with the transcripts")
    ap.add_argument("--inside", action="store_true", help=argparse.SUPPRESS)
    a = ap.parse_args()
    files = sorted(f for x in a.files for f in glob.glob(x))
    if a.inside:
        inside(files[0])
    elif a.report:
        import replay_report
        replay_report.report(files, a.report)
    else:
        replay([os.path.abspath(f) for f in files], os.path.abspath(a.lychee), a.out, a.jobs)


if __name__ == "__main__":
    main()
