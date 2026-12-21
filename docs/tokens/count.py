"""Counts tokens of the equivalent programs in this folder.

Uses the open o200k_base tokenizer as a reference. Other models split text
differently, so read the numbers as relative sizes, not exact costs.
Run: pip install tiktoken && python count.py
"""
import pathlib

import tiktoken

enc = tiktoken.get_encoding("o200k_base")
here = pathlib.Path(__file__).parent
names = {"lych": "Lychee", "0.9.lych": "Lychee 0.9", "0.10.lych": "Lychee 0.10", "py": "Python", "go": "Go", "ts": "TypeScript", "rs": "Rust"}
# blog_sql.txt is the blog backend written against a SQL interface that std/db does not
# have, to weigh the cost of SQL against plain function calls.
# routes-if.lych is routes.lych with the paths tested by hand instead of with route.
extra = {"blog": [("blog_sql.txt", "Lychee+SQL")], "routes": [("routes-if.lych", "Lychee if")]}
for task in ("inventory", "server", "report", "blog", "api", "app", "routes"):
    rows = []
    files = [(f"{task}-{ext}" if ext.startswith("0.") else f"{task}.{ext}", lang) for ext, lang in names.items()] + extra.get(task, [])
    for name, lang in files:
        f = here / name
        if f.exists():
            text = f.read_text(encoding="utf-8")
            rows.append((len(enc.encode(text)), lang, len(text), text.count("\n")))
    base = next(r[0] for r in rows if r[1] == "Lychee")
    print(task)
    for tokens, lang, chars, lines in sorted(rows):
        print(f"  {lang:<11} {tokens:>5} tokens  {chars:>5} chars  {lines:>3} lines  {tokens / base:.2f}x")
spec = (here / ".." / ".." / "SPEC.md").read_text(encoding="utf-8")
print(f"SPEC.md: {len(enc.encode(spec))} tokens")
