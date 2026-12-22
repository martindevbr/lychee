"""Counts tokens of the equivalent programs in this folder.

Uses the open o200k_base tokenizer as a reference. Other models split text
differently, so read the numbers as relative sizes, not exact costs.
Run: pip install tiktoken && python count.py
It also writes counts.json, which docs/charts/make_charts.py reads.
"""
import json
import pathlib

import tiktoken

enc = tiktoken.get_encoding("o200k_base")
here = pathlib.Path(__file__).parent
# extension -> language; Java files are named after their class (Inventory.java).
names = {"lych": "Lychee", "0.9.lych": "Lychee 0.9", "0.10.lych": "Lychee 0.10", "py": "Python", "ts": "TypeScript", "js": "JavaScript", "go": "Go", "rs": "Rust", "java": "Java", "c": "C"}
# blog_sql.txt is the blog backend written against a SQL interface that std/db does not
# have, to weigh the cost of SQL against plain function calls.
# routes-if.lych is routes.lych with the paths tested by hand instead of with route.
extra = {"blog": [("blog_sql.txt", "Lychee+SQL")], "routes": [("routes-if.lych", "Lychee if")]}
result = {"tokenizer": "o200k_base", "tasks": {}}
for task in ("inventory", "server", "report", "blog", "api", "app", "routes"):
    rows = []
    files = []
    for ext, lang in names.items():
        if ext.startswith("0."):
            files.append((f"{task}-{ext}", lang))
        elif ext == "java":
            files.append((f"{task.capitalize()}.java", lang))
        else:
            files.append((f"{task}.{ext}", lang))
    for name, lang in files + extra.get(task, []):
        f = here / name
        if f.exists():
            text = f.read_text(encoding="utf-8")
            rows.append((len(enc.encode(text)), lang, len(text), text.count("\n")))
    base = next(r[0] for r in rows if r[1] == "Lychee")
    print(task)
    for tokens, lang, chars, lines in sorted(rows):
        print(f"  {lang:<11} {tokens:>5} tokens  {chars:>5} chars  {lines:>3} lines  {tokens / base:.2f}x")
    result["tasks"][task] = {lang: tokens for tokens, lang, chars, lines in rows}
# What `lychee spec` prints: the sections of the modules are read only when needed.
spec = (here / ".." / ".." / "SPEC.md").read_text(encoding="utf-8").split("\n## Modules in detail\n")[0]
result["spec_tokens"] = len(enc.encode(spec))
print(f"SPEC.md: {result['spec_tokens']} tokens")
(here / "counts.json").write_text(json.dumps(result, indent=1) + "\n", newline="\n")
