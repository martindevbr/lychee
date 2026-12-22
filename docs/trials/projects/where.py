"""Where the tokens of project sessions go: python docs/trials/projects/where.py target/projects/*.jsonl

Averages per session: written (reasoning, edits, commands with their text) and what the tools
gave back (the specification or skill files, summaries, source files, output of runs and tests).
"""
import collections
import glob
import json
import os
import re
import sys

import tiktoken

ENC = tiktoken.get_encoding("o200k_base")
n = lambda s: len(ENC.encode(s, disallowed_special=()))
COLS = ["written", "reasoning", "edits", "commands", "back: spec", "back: summary", "back: source", "back: runs", "calls", "compile errors", "sessions"]


def kind(name, i):
    c = i.get("command", "") + i.get("file_path", "")
    if re.search(r"lychee(\.exe)? spec|skills/lychee", c):
        return "back: spec"
    if "lychee summary" in c:
        return "back: summary"
    if name == "Read" or re.search(r"\b(cat|sed -n|head|grep|rg|ls)\b", c) and not re.search(r"lychee (run|test|check)|python (-m pytest|main)", c):
        return "back: source"
    return "back: runs"


def one(path):
    c, kinds = collections.Counter(sessions=1), {}
    for line in open(path, encoding="utf-8"):
        m = json.loads(line)
        if m.get("type") == "result":
            u = m["modelUsage"].values()
            c["written"] = sum(x["outputTokens"] for x in u)
            c["reasoning"] = sum(x.get("thinkingTokens") or 0 for x in u)
        content = m["message"].get("content") if isinstance(m.get("message"), dict) else None
        for x in content if isinstance(content, list) else []:
            if x["type"] == "tool_use":
                i = x["input"]
                c["calls"] += 1
                c["edits" if x["name"] in ("Edit", "Write") else "commands"] += n(json.dumps(i, ensure_ascii=False))
                kinds[x["id"]] = kind(x["name"], i)
            elif x["type"] == "tool_result":
                r = x.get("content")
                r = r if isinstance(r, str) else "".join(y.get("text", "") for y in r or [])
                k = kinds.get(x["tool_use_id"], "back: runs")
                c[k] += n(r)
                c["compile errors"] += k == "back: runs" and len(re.findall(r"\.lych:\d+:\d+ E\d+", r))
    return c


def main():
    total = collections.defaultdict(collections.Counter)
    for f in sorted(f for a in sys.argv[1:] for f in glob.glob(a)):
        *setup, task, _ = os.path.basename(f)[:-6].split("-")
        for key in (task, "all"):
            total[key, " ".join(setup)].update(one(f))
    print("| Task | Sessions of | " + " | ".join(COLS) + " |\n|" + "---|" * (len(COLS) + 2))
    for (task, who), c in sorted(total.items(), key=lambda x: (x[0][0] == "all", x[0])):
        k = c["sessions"]
        print(f"| {task} | {who} | " + " | ".join(f"{c[x] / (1 if x == 'sessions' else k):,.{1 if x in ('calls', 'compile errors') else 0}f}" for x in COLS) + " |")


main()
