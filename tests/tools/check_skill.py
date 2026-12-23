"""Checks the skill in SKILLS/lychee: python tests/tools/check_skill.py [target/release/lychee]

- Every block marked `lychee` compiles. One with `test` blocks passes them; one followed by a
  block marked `text` is run and must print that text (standard output and standard error).
  A block marked `chip` is run in the simulator of the ESP32-S3.
- Every `lychee <command>` named in the text exists, and so does every module of `lychee spec`
  and `lychee summary`. Every function that the text names with its arguments, `name(...)`,
  exists: in the library, in a program of the same file, or in NAMED below.
- Relative links lead to files inside the folder and to headings in them, and every file is reachable from SKILL.md.
- The frontmatter follows the Agent Skills format.
- With tiktoken installed, no file is larger than its limit in tokens (o200k_base).
"""
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
SKILL = os.path.join(ROOT, "SKILLS", "lychee")
EXE = ".exe" if os.name == "nt" else ""
# SKILL.md is in the context of every session that uses the skill, in place of the specification
# (2,650 tokens); the others are read on demand.
LIMITS = {"SKILL.md": 2300, None: 1900}
# Names in the text that are examples, or built into the compiler without a page of `lychee doc`.
NAMED = set("f g p d fn name main A B P Dot take contains make spawn wait send recv close select rgb_led".split())

# Servers started by the tests listen on this machine only.
os.environ["LYCHEE_HOST"] = "127.0.0.1"
failures = []


def fail(where, what):
    failures.append(where)
    print(f"{where}: {what}")


def run(lychee, args, cwd):
    p = subprocess.run([lychee] + args, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
    return p.returncode, p.stdout.decode("utf-8", "replace").replace("\r\n", "\n")


def check_blocks(lychee, name, text):
    blocks = [(text[:m.start()].count("\n") + 1, m.group(1).strip(), m.group(2)) for m in re.finditer(r"^```([^\n]*)\n(.*?)^```$", text, re.M | re.S)]
    n = 0
    for i, (line, lang, code) in enumerate(blocks):
        where = f"{name}:{line}"
        if lang == "text":
            if i == 0 or blocks[i - 1][1] != "lychee":
                fail(where, "a `text` block must follow the program that prints it")
            continue
        if lang == "layout":  # files side by side, not a program; examples/shop is the real one
            continue
        if lang == "chip":
            n += 1
            with tempfile.TemporaryDirectory() as d:
                with open(os.path.join(d, "main.lych"), "w", encoding="utf-8", newline="\n") as f:
                    f.write(code)
                code1, out = run(lychee, ["run", "--target", "esp32s3", "main.lych"], d)
                if code1 != 0 or not out.strip().endswith("done"):
                    fail(where, "does not run in the simulator\n" + out)
            continue
        if lang != "lychee":
            fail(where, f"unexpected block marked '{lang}'")
            continue
        n += 1
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "main.lych"), "w", encoding="utf-8", newline="\n") as f:
                f.write(code)
            code1, out = run(lychee, ["check", "main.lych"], d)
            if code1 != 0:
                fail(where, "does not compile\n" + out)
                continue
            if re.search(r'^test "', code, re.M):
                code1, out = run(lychee, ["test", "main.lych"], d)
                if code1 != 0 or "leaked" in out:
                    fail(where, "tests fail\n" + out)
                left = [x for x in os.listdir(d) if x != "main.lych" and not x.startswith("main")]
                if left:
                    fail(where, f"the tests leave files behind: {left}")
            if i + 1 < len(blocks) and blocks[i + 1][1] == "text":
                _, out = run(lychee, ["run", "main.lych"], d)
                if out.strip() != blocks[i + 1][2].strip():
                    fail(where, "prints something else than the text says\n" + out)
    return n


def check_commands(lychee, name, text, usage):
    prose = re.sub(r"^```.*?^```$", "", text, flags=re.M | re.S)
    known = set(re.findall(r"^  ([a-z]+)", usage, re.M))
    for code in re.findall(r"`([^`\n]+)`", prose):
        for m in re.finditer(r"\blychee ([a-z]+)((?: [\w./-]+)*)", code):
            command, args = m.group(1), m.group(2).split()
            if command not in known:
                fail(name, f"no command `lychee {command}`")
            elif "NAME" in m.group(0):
                continue
            elif command == "spec" or command == "doc" or command == "summary" and args[0].startswith("std/"):
                if run(lychee, [command] + args, SKILL)[0] != 0:
                    fail(name, f"`{m.group(0)}` fails")


def check_names(lychee, name, text, public):
    """The functions named in the prose, without the first column of a table (code of other languages)."""
    prose = re.sub(r"^```.*?^```$", "", text, flags=re.M | re.S)
    here = set(re.findall(r"^fn (\w+)", text, re.M))
    prose = re.sub(r"^\|(?:[^|`]|`[^`]*`)*\|", "", prose, flags=re.M)
    if name == "debugging.md":  # its second column has the mistakes
        prose = re.sub(r"^(?:[^|`\n]|`[^`\n]*`)*\|", "", prose, flags=re.M)
    for code in re.findall(r"`([^`\n]+)`", prose):
        code = re.sub(r'"[^"]*"', '""', code)
        for f in re.findall(r"(?<![\w.])([a-zA-Z_]\w*)(?:\[[\w\[\]]*\])?\(", code):
            if f not in public | here | NAMED:
                public.add(f)  # once is enough
                if run(lychee, ["doc", f], SKILL)[0] != 0:
                    fail(name, f"no function `{f}` in the library")


def headings(text):
    text = re.sub(r"^```.*?^```$", "", text, flags=re.M | re.S)
    return {re.sub(r"[^\w\- ]", "", h.lower()).replace(" ", "-") for h in re.findall(r"^#+ (.+)$", text, re.M)}


def main():
    lychee = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "target", "release", "lychee" + EXE))
    usage = run(lychee, [], SKILL)[1]
    files = {}
    for name in sorted(os.listdir(SKILL)):
        with open(os.path.join(SKILL, name), encoding="utf-8") as f:
            files[name] = f.read()
    try:
        import tiktoken
        tokens = lambda s: len(tiktoken.get_encoding("o200k_base").encode(s))
    except ImportError:
        tokens = None
        print("tiktoken is not installed: sizes not checked")

    head = re.match(r"---\nname: ([^\n]+)\ndescription: ([^\n]+)\n---\n", files["SKILL.md"])
    if not head:
        fail("SKILL.md", "the frontmatter must be `name` and `description`, one line each")
    else:
        if head.group(1) != os.path.basename(SKILL):
            fail("SKILL.md", "the name must be the name of the folder")
        if len(head.group(2)) > 1024 or ": " in head.group(2):
            fail("SKILL.md", "the description must have at most 1024 characters and no ': ', which plain YAML does not allow")

    public = set()
    linked = {"SKILL.md"}
    for name, text in files.items():
        prose = re.sub(r"^```.*?^```$|`[^`\n]*`", "", text, flags=re.M | re.S)
        for link in re.findall(r"\]\(([^)]+)\)", prose):
            if "://" in link:
                continue
            link, _, section = link.partition("#")
            link = link or name
            linked.add(link)
            if link not in files:
                fail(name, f"broken link {link}")
            elif section and section not in headings(files[link]):
                fail(name, f"no section #{section} in {link}")
        blocks = check_blocks(lychee, name, text)
        check_commands(lychee, name, text, usage)
        check_names(lychee, name, text, public)
        size = ""
        if tokens:
            n = tokens(text)
            limit = LIMITS.get(name, LIMITS[None])
            size = f", {n} tokens"
            if n > limit:
                fail(name, f"{n} tokens, the limit is {limit}")
        print(f"{name}: {blocks} programs{size}")
    for name in set(files) - linked:
        fail(name, "no file links to it")
    print(f"{len(failures)} failures" if failures else "ok")
    sys.exit(1 if failures else 0)


main()
