"""Where the tokens of sessions go: python docs/trials/sessions/where.py target/trials/NAME-*.jsonl

Reads transcripts kept with run.py --keep. For each language and task, the average tokens per
session: reasoning (counted by the service, its text is hidden), the program as first written,
later edits, tests and checks (every other command and its text), closing words; then what came
back from tools, split into the specification and the rest. Counts of text use the tokenizer
o200k_base, so they are close to, not equal to, those of the model.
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
COLS = ["written", "reasoning", "program", "tests", "edits", "commands", "words", "back: spec", "back: other", "calls", "sessions"]


def blocks(text):
    """Tokens of the `test` blocks of a Lychee program."""
    return sum(n(b) for b in re.findall(r'(?ms)^test "[^\n]*\{\n.*?^\}', text))


def one(path):
    c = collections.Counter(sessions=1)
    seen, kinds = False, {}
    for line in open(path, encoding="utf-8"):
        m = json.loads(line)
        if m.get("type") == "result":
            u = m["modelUsage"].values()
            c["written"] = sum(x["outputTokens"] for x in u)
            c["reasoning"] = sum(x.get("thinkingTokens") or 0 for x in u)
        content = m["message"].get("content") if isinstance(m.get("message"), dict) else None
        for x in content if isinstance(content, list) else []:
            if x["type"] == "text" and m["type"] == "assistant":
                c["words"] += n(x["text"])
            elif x["type"] == "tool_use":
                i = x["input"]
                c["calls"] += 1
                if x["name"] == "Write" and re.search(r"main\.(lych|py)$", i.get("file_path", "")):
                    t = blocks(i["content"])
                    c["tests"] += t
                    c["edits" if seen else "program"] += n(i["content"]) - t
                    seen = True
                elif x["name"] == "Edit":
                    c["edits"] += n(i.get("old_string", "")) + n(i.get("new_string", ""))
                else:
                    c["commands"] += n(json.dumps(i, ensure_ascii=False))
                kinds[x["id"]] = "back: spec" if re.search(r"lychee(\.exe)? (spec|summary)", str(i.get("command"))) else "back: other"
            elif x["type"] == "tool_result":
                r = x.get("content")
                r = r if isinstance(r, str) else "".join(y.get("text", "") for y in r or [])
                c[kinds.get(x["tool_use_id"], "back: other")] += n(r)
    return c


def main():
    total = collections.defaultdict(collections.Counter)
    for f in sorted(f for a in sys.argv[1:] for f in glob.glob(a)):
        setup, lang, task, _ = os.path.basename(f)[:-6].rsplit("-", 3)
        c = one(f)
        for key in (task, "all"):
            total[key, f"{lang} {setup}"].update(c)
    print("| Task | Language | " + " | ".join(COLS) + " |\n|" + "---|" * (len(COLS) + 2))
    for (task, lang), c in sorted(total.items(), key=lambda x: (x[0][0] == "all", x[0])):
        k = c["sessions"]
        print(f"| {task} | {lang} | " + " | ".join(f"{c[x] / (1 if x == 'sessions' else k):,.{1 if x == 'calls' else 0}f}" for x in COLS) + " |")


main()
