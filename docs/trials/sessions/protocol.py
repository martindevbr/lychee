"""What context by budget and edits by name would have cost in recorded sessions. No model is started.

    python docs/trials/sessions/protocol.py target/sessions/*lychee*.jsonl

First where the price of the sessions lies, then each recorded edit in the forms that are compared.
Prices are in tokens written: 1 written, 0.4 read new, 0.02 read again from the cache in each later
message. A text that enters the conversation at message k of n is therefore paid once and then
0.02 for each message that follows; a message of its own costs 0.02 of all that stands before it.
"""
import collections
import glob
import json
import os
import re
import sys

import tiktoken

from replay import given_files, names
from replay_report import CACHED, NEW, messages, price

ENC = tiktoken.get_encoding("o200k_base")
n = lambda s: len(ENC.encode(s, disallowed_special=()))
PROJECT = ("damage", "bugs", "currency", "seasons")
HEAD = re.compile(r'^(?:pub )?(fn|struct|enum|test|const|type|extern)\b ?("[^"]*"|\w+)?')


def items(text):
    """[(kind, name, first line, end line)] of a file in canonical form, with the comment above."""
    lines, out, k = text.split("\n"), [], 0
    while k < len(lines):
        m = HEAD.match(lines[k])
        if not m:
            k += 1
            continue
        a, b = k, k + 1
        while a > 0 and lines[a - 1].startswith("//"):
            a -= 1
        if lines[k].rstrip().endswith("{"):
            while b < len(lines) and not lines[b].startswith("}"):
                b += 1
            b += 1
        out.append((m[1], m[2] or "", a, b))
        k = b
    return out


def kind(tool, i):
    c = str(i.get("command", "")) + str(i.get("file_path", ""))
    if tool in ("Edit", "Write"):
        return "edits" if tool == "Edit" else "whole files"
    if re.search(r"lychee(\.exe)? (spec|doc)|skills/lychee", c):
        return "specification"
    if re.search(r"lychee(\.exe)? (run|test|check|build)", c):
        return "compiler, runs"
    if "lychee summary" in c:
        return "summary"
    if tool == "Read" or re.search(r"\b(cat|sed -n|head|grep|rg|ls)\b", c):
        return "source read"
    return "other commands"


def walk(path):
    """(message number, tool, input, answer) in order, and the messages with their usage."""
    ms = messages(path)
    order = {k: j for j, k in enumerate(ms)}
    calls, back, seq = {}, {}, []
    for line in open(path, encoding="utf-8"):
        m = json.loads(line)
        content = m["message"].get("content") if isinstance(m.get("message"), dict) else None
        for x in content if isinstance(content, list) else []:
            if x["type"] == "tool_use":
                calls[x["id"]] = (order[m["message"]["id"]], x["name"], x["input"])
                seq.append(x["id"])
            elif x["type"] == "tool_result":
                r = x.get("content")
                back[x["tool_use_id"]] = r if isinstance(r, str) else "".join(y.get("text", "") for y in r or [])
    return [(*calls[i], back.get(i, "")) for i in seq], list(ms.values())


def life(k, count):
    """What a token costs after it was written or read in message k of `count`."""
    return NEW + CACHED * max(count - k - 2, 0)


def where(files):
    total = collections.defaultdict(collections.Counter)
    for f in files:
        _, task = names(f)
        c = total["project" if task in PROJECT else "fix" if task == "fix" else "new"]
        seq, ms = walk(f)
        c["sessions"] += 1
        c["messages"] += len(ms)
        c["calls"] += len(seq)
        c["price"] += sum(map(price, ms))
        c["written"] += sum(m[0] for m in ms)
        c["context at the end"] += ms[-1][1] + ms[-1][2]
        for k, tool, i, said in seq:
            what = kind(tool, i)
            c[what + ", sent"] += n(json.dumps(i, ensure_ascii=False)) * (1 + life(k, len(ms)))
            c[what + ", answer"] += n(said) * life(k, len(ms))
            c[what + " #"] += 1
    return total


def main():
    files = sorted({f for a in sys.argv[1:] for f in glob.glob(a)})
    for g, c in where(files).items():
        s = c["sessions"]
        print(f"\n{g}: {s} sessions, {c['messages'] / s:.1f} messages, {c['calls'] / s:.1f} calls, {c['written'] / s:,.0f} written, context {c['context at the end'] / s:,.0f}, price {c['price'] / s:,.0f}")
        for k, v in sorted(c.items(), key=lambda x: -x[1]):
            if "," in k and not k.endswith("#"):
                w = k.rsplit(", ", 1)[0]
                print(f"  {k:28} {v / s:8,.0f}  {100 * v / c['price']:5.1f}%   {c[w + ' #'] / s:.1f} calls")


if __name__ == "__main__":
    main()
