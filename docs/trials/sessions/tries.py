"""The compile errors of every failed try in a session, with the line of the program that each one is about.

    python docs/trials/sessions/tries.py [--code E001] [--like TEXT] FILE...

run.py, embedded.py and ../projects/run.py put them under `errors` in the row of each session, so that a question such
as "how often do models write x?" has an answer from the results alone. A FILE is such a file of results, or the
events of one session (target/trials/*.jsonl). Each error is printed, then the number of each code.
"""
import argparse
import collections
import json
import os
import re

ERROR = re.compile(r"^(?:.*[/\\])?([^/\\:\s]+\.lych):(\d+):(\d+) (E\d{3}) (.*)$")


def errors(events):
    """From the events of a session, one line of JSON each: a list of {try, at, code, msg, line}."""
    out, files, tries = [], {}, 0
    for raw in events.splitlines():
        try:
            m = json.loads(raw)
        except ValueError:
            continue
        content = m["message"].get("content") if isinstance(m, dict) and isinstance(m.get("message"), dict) else None
        for c in content if isinstance(content, list) else []:
            if c.get("type") == "tool_use":
                i = c.get("input") or {}
                name = re.split(r"[/\\]", str(i.get("file_path", "")))[-1]
                if c.get("name") == "Write":
                    files[name] = str(i.get("content", ""))
                elif c.get("name") == "Edit" and name in files:
                    files[name] = files[name].replace(str(i.get("old_string", "")), str(i.get("new_string", "")), -1 if i.get("replace_all") else 1)
            elif c.get("type") == "tool_result":
                text = c.get("content")
                if isinstance(text, list):
                    text = "\n".join(str(x.get("text", "")) for x in text if isinstance(x, dict))
                found = [e for e in map(ERROR.match, str(text or "").splitlines()) if e]
                tries += bool(found)
                for e in found:
                    # A file written by a shell command is not known here: its line stays empty.
                    lines = files.get(e[1], "").split("\n")
                    n = int(e[2])
                    out.append({"try": tries, "at": "%s:%s:%s" % e.group(1, 2, 3), "code": e[4], "msg": e[5], "line": lines[n - 1].strip() if n <= len(lines) else ""})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--code", default="")
    ap.add_argument("--like", default="", help="only errors with this text in the message or the line")
    a = ap.parse_args()
    codes, sessions, hit = collections.Counter(), 0, 0
    for path in a.files:
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read()
        rows = [json.loads(x) for x in text.splitlines() if x.startswith("{")]
        if any("type" in r for r in rows):
            rows = [{"errors": errors(text)}]
        for r in rows:
            if "errors" not in r:
                continue
            sessions += 1
            found = [e for e in r["errors"] if a.code in e["code"] and a.like in e["msg"] + "\n" + e["line"]]
            hit += bool(found)
            for e in found:
                codes[e["code"]] += 1
                print("%s %s try %d: %s %s\n    %s" % (os.path.basename(path), r.get("task", ""), e["try"], e["code"], e["msg"], e["line"]))
    print("%d of %d sessions; %s" % (hit, sessions, ", ".join("%s %d" % c for c in codes.most_common()) or "no errors"))


if __name__ == "__main__":
    main()
