"""Real changes sent by name through `lychee edit`, against text edits. No model is started.

    python docs/trials/sessions/by_name.py --lychee PATH --commits 60 [REPOSITORY [BRANCH]]
    python docs/trials/sessions/by_name.py --lychee PATH target/sessions/*lychee*.jsonl

The first form takes random commits that change .lych files, puts the tree before each into an
empty directory, writes the change as one request, runs it, and compares every definition with
the tree after it. The second does the same with each run of text edits of recorded sessions,
and counts what is not text as well: messages of their own for edits and for the test after them.

Counted, with o200k_base: the text edits as small as they can be, by whole lines (a path, an old
text that stands once in the file, a new text; 38 tokens around each call); the same change as
one patch in the format of Codex; the request; the answers. For reading: the whole files (with
the line numbers that a reading tool adds), the changed definitions alone, as somebody would read
them who knew where they are, and what `lychee context` gives for all of them in one call.
"""
import argparse
import collections
import difflib
import glob
import os
import random
import statistics
import subprocess
import tempfile

from protocol import CACHED, PROJECT, items, kind, life, n, walk
from replay import given_files, names
from replay_report import price

CALL, PARAM = 20, 6


def hunks(a, b):
    """Groups of ' ', '-' and '+' lines that turn a into b; the old lines of each stand once in a."""
    out, at = [], collections.defaultdict(list)
    for x, row in enumerate(a):
        at[row].append(x)

    def once(s, e):
        return e > s and sum(a[x:x + e - s] == a[s:e] for x in at[a[s]]) == 1

    for tag, i, j, k, m in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        s, e = i, j
        while s > 0 and not once(s, j):
            s -= 1
        while e < len(a) and not once(s, e):
            e += 1
        ops = [(i, j, k, m)]
        while out and out[-1][1] > s:
            p, q, before = out.pop()
            s, e, ops = min(s, p), max(e, q), before + ops
        out.append((s, e, ops))
    groups = []
    for s, e, ops in out:
        g = []
        for i, j, k, m in ops:
            g += [" " + x for x in a[s:i]] + ["-" + x for x in a[i:j]] + ["+" + x for x in b[k:m]]
            s = j
        groups.append(g + [" " + x for x in a[s:e]])
    return groups


def lines(groups):
    """Groups as lines of a request, with an empty line between them."""
    return "\n\n".join("\n".join(g) for g in groups).split("\n")


def text_edits(old, new, path):
    c = 0
    for h in hunks(old.split("\n"), new.split("\n")):
        c += n("\n".join(x[1:] for x in h if x[0] != "+")) + n("\n".join(x[1:] for x in h if x[0] != "-")) + n(path) + 3 * PARAM + CALL
    return c


def patch(old, new, path):
    return n(f"*** Update File: {path}\n") + sum(n("@@\n" + "\n".join(h) + "\n") for h in hunks(old.split("\n"), new.split("\n")))


def request(old, new, path):
    """The change of a file as a request, each definition in its shorter form."""
    A, B = old.split("\n"), new.split("\n")
    ia, ib = items(old), items(new)
    was = {(t[0], t[1]): A[t[2]:t[3]] for t in ia}
    now = {(t[0], t[1]): B[t[2]:t[3]] for t in ib}
    out = [f"@file {path}"]

    def rest(rows, its):
        gone = {k for t in its for k in range(t[2], t[3])}
        return [x for k, x in enumerate(rows) if k not in gone and x.strip()]

    ra, rb = rest(A, ia), rest(B, ib)
    if len(was) != len(ia) or len(now) != len(ib) or [x for x in ra if x not in rb and not x.startswith("import")] or [x for x in rb if x not in ra and not x.startswith("import")] or [x for x in ra if x not in rb]:
        # Something between the definitions: as lines of the file.
        return "\n".join(out + lines(hunks(A, B)))
    out += [x for x in rb if x not in ra]
    for k in was:
        if k not in now:
            out.append(f"@delete {k[1]}")
    for k, rows in now.items():
        if was.get(k) == rows:
            continue
        whole = "\n".join(rows)
        if k in was:
            part = "\n".join([f"@{k[1]}"] + lines(hunks(was[k], rows)))
            # Comments that went away do not go with a whole definition.
            if n(part) < n(whole) or was[k][0].startswith("//") and not rows[0].startswith("//"):
                whole = part
        out.append(whole)
    return "\n".join(out)


def bag(text):
    """The definitions of a file, and its other lines."""
    rows, its = text.split("\n"), items(text)
    gone = {k for t in its for k in range(t[2], t[3])}
    return collections.Counter("\n".join(rows[t[2]:t[3]]) for t in its) + collections.Counter(x for k, x in enumerate(rows) if k not in gone and x.strip())


def run(lychee, cwd, args, text=""):
    p = subprocess.run([lychee] + args, cwd=cwd, input=text.encode(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return p.stdout.decode("utf-8", "replace").replace("\r\n", "\n")


def commits(a):
    git = lambda *x: subprocess.run(["git", "-C", a.what[0] if a.what else ".", *x], stdout=subprocess.PIPE).stdout
    every = git("log", "--no-merges", "--format=%H", a.what[1] if len(a.what) > 1 else "HEAD", "--", "*.lych").decode().split()
    random.Random(1).shuffle(every)
    rows, wrong = [], 0
    for c in every:
        if len(rows) >= a.commits:
            break
        changed = [x.split("\t") for x in git("diff-tree", "-r", "--no-commit-id", "--no-renames", "--name-status", c).decode().split("\n") if x.endswith(".lych")]
        if not changed or len(changed) > 12 or any(x[0] != "M" for x in changed):
            continue
        r = collections.Counter(files=len(changed))
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            subprocess.run(["tar", "-x", "-C", d], input=git("archive", c + "~1", "--", "*.lych"), cwd=d)
            texts, touched, want = [], [], {}
            for _, path in changed:
                old, new = (git("show", f"{x}:{path}").decode("utf-8", "replace").replace("\r\n", "\n") for x in (c + "~1", c))
                if old == new:
                    continue
                want[path] = new
                texts.append(request(old, new, path))
                r["text edits"] += text_edits(old, new, path)
                r["patch"] += patch(old, new, path)
                r["read: files"] += n(old) + 3 * old.count("\n")
                after = {t[1]: new.split("\n")[t[2]:t[3]] for t in items(new)}
                for t in items(old):
                    body = old.split("\n")[t[2]:t[3]]
                    if after.get(t[1]) != body:
                        touched.append(f"{path[:-5]}.{t[1]}" if t[0] != "test" else t[1])
                        r["read: definitions alone"] += n("\n".join(body)) + 3 * len(body) + CALL + PARAM * 3
            if not texts:
                continue
            r["definitions"] = len(touched)
            r["patch"] += CALL + PARAM
            text = "\n".join(texts)
            r["by name"] = n(text) + CALL + PARAM
            if touched:
                r["read: context"] = n(run(a.lychee, d, ["context", *touched])) + n(" ".join(touched)) + CALL
            said = run(a.lychee, d, ["edit"], text)
            r["answer"] = n(said)
            r["errors"] = "error" in said.split("\n")[0]
            for path, new in want.items():
                got = open(os.path.join(d, path), encoding="utf-8", newline="").read().replace("\r\n", "\n")
                if bag(got) != bag(new):
                    wrong += 1
                    print(f"{c[:9]} {path}: not the same definitions; {said[:200]}")
                    break
        rows.append(r)
    print(f"{len(rows)} commits, {wrong} with another result")
    for k in ("files", "definitions", "read: files", "read: definitions alone", "read: context", "text edits", "patch", "by name", "answer", "errors"):
        v = [r[k] for r in rows]
        print(f"| {k} | {statistics.mean(v):,.0f} | {statistics.median(v):,.0f} |")


def sessions(a):
    total = collections.defaultdict(collections.Counter)
    for f in sorted({f for x in a.what for f in glob.glob(x)}):
        base, task = names(f)
        if task not in PROJECT + ("fix",) or "sonnet" in base:
            continue
        seq, ms = walk(f)
        c, files = total[task], dict(given_files(task))
        c["sessions"] += 1
        c["price"] += sum(map(price, ms))
        group, last = {}, 0
        kinds = collections.defaultdict(list)
        for k, tool, i, said in seq:
            kinds[k].append(kind(tool, i))
        before = False
        for k in range(len(ms)):
            # Messages that have only edits; and one that only runs the program right after.
            only = bool(kinds[k]) and all(x == "edits" for x in kinds[k])
            here = CACHED * (ms[k][1] + ms[k][2])
            c["messages saved: edits together"] += here * (only and before)
            c["messages saved: test with the edit"] += here * (before and bool(kinds[k]) and all(x == "compiler, runs" for x in kinds[k]))
            before = only

        def close():
            parts = [request(o, w, p) for p, (o, w) in group.items() if o != w]
            if parts:
                size = n("\n".join(parts)) + CALL + PARAM
                c["by name"] += size
                c["by name, price"] += size * (1 + life(last, len(ms))) + 12 * life(last, len(ms))
            group.clear()

        for k, tool, i, said in seq:
            path = os.path.basename(str(i.get("file_path", "")).replace("\\", "/"))
            if tool == "Write":
                files[path] = i["content"]
            if tool != "Edit":
                close()
                continue
            if not path.endswith(".lych"):
                continue
            size = n(i["old_string"]) + n(i["new_string"]) + n(i["file_path"]) + 4 * PARAM + CALL
            # The path was a long one of a temporary directory: counted as if it were the name alone.
            fair = size - n(i["file_path"]) + n(path)
            c["edits"] += 1
            c["text edits"] += fair
            c["text edits, price"] += fair * (1 + life(k, len(ms))) + n(said) * life(k, len(ms))
            c["answers"] += n(said)
            if path in files and i["old_string"] in files[path] and "rror" not in said[:20]:
                new = files[path].replace(i["old_string"], i["new_string"], -1 if i.get("replace_all") else 1)
                group[path] = (group[path][0] if path in group else files[path], new)
                files[path], last = new, k
        close()
        c["source read, price"] += sum(n(said) * life(k, len(ms)) + n(str(i)) * (1 + life(k, len(ms))) for k, tool, i, said in seq if kind(tool, i) == "source read")
        # Somebody who knows from the signatures what to change, and reads nothing else.
        start = dict(given_files(task))
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            changed, seen = [], n(start.get("README.md", ""))
            for path, text in start.items():
                with open(os.path.join(d, os.path.basename(path)), "w", encoding="utf-8", newline="\n") as g:
                    g.write(text)
                if path.endswith(".lych"):
                    after = bag(files[path])
                    changed += [t[1] for t in items(text) if t[0] != "test" and "\n".join(text.split("\n")[t[2]:t[3]]) not in after]
            seen += n(run(a.lychee, d, ["summary", "main.lych"]))
            if changed:
                seen += n(run(a.lychee, d, ["context", *changed, "--tokens", str(800 + 200 * len(changed))]))
        c["summary and context, price"] += seen * life(2, len(ms)) + 100
    for task, c in total.items():
        print(f"\n{task}: {c['sessions']} sessions, averages")
        for k, v in c.items():
            if k != "sessions":
                print(f"  {k:36} {v / c['sessions']:9,.0f}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("what", nargs="*")
    ap.add_argument("--lychee", default="target/release/lychee")
    ap.add_argument("--commits", type=int, default=0)
    a = ap.parse_args()
    a.lychee = os.path.abspath(a.lychee)
    commits(a) if a.commits else sessions(a)


if __name__ == "__main__":
    main()
