"""Splits the long files of the repository by the table in tools/restructure_rules.py, and
fixes everything that names them: imports, the lists of embedded files, links, the map in
docs/ARCHITECTURE.md.

    python tools/restructure.py --plan      say what would be written, and write nothing
    python tools/restructure.py             do it, in the tree this file is in
    python tools/restructure.py --root DIR  in another copy of the repository
    python tools/restructure.py --join COMMIT   for a branch from before the split: brings it
                                            over it (see join below)
    options: --only code|docs   one half
             --accept-neighbours   a declaration the table does not list, in a section that is
                                   split by name, goes with the declaration before it

Nothing is written unless every heading and every declaration has a destination and every name
of the table exists: the script prints the lines to add to the table and stops. The code itself
is moved as it is: the script checks that the declarations of the new files are those of the
old ones, byte by byte. It can run again on a tree that is split already: files that are gone or
have no section left to move are skipped.

Afterwards:
    cargo build --release && python tests/tools/record_std_checks.py && cargo build --release
    python tests/tools/compare_ir.py && python tests/tools/bootstrap.py --suite
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter, OrderedDict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import repo_map  # noqa: E402
import restructure_rules as rules  # noqa: E402

DECL = re.compile(r'(?:extern\s+"[^"]*"\s+(?:"[^"]*"\s+)?)?(fn|struct|enum|const|global|import|test)\s+("[^"]*"|[A-Za-z_][A-Za-z_0-9]*)')
HEADING = re.compile(r"// -{4} (.*?)(?: -{4})?$")
problems = []


def problem(text):
    problems.append(text)


# ---- reading a .lych file ----


class Item:
    """A top-level declaration with the comment above it."""

    def __init__(self, kind, name, text, section, note, glued):
        self.kind, self.name, self.text = kind, name, text
        self.section = section  # heading it stands under
        self.note = note  # comment paragraphs that stand alone before it
        self.glued = glued  # no empty line between it and the one before


class Source:
    def __init__(self, text):
        self.header, self.items, self.about = [], [], OrderedDict()
        lines = text.split("\n")
        while lines and lines[-1] == "":
            lines.pop()
        section, note, i, first = "", [], 0, True
        self.about[""] = ["", []]
        blank = True
        while i < len(lines):
            line = lines[i]
            if line == "":
                blank, i = True, i + 1
                continue
            start = i
            if line.startswith("//"):
                while i < len(lines) and lines[i].startswith("//"):
                    i += 1
                block = lines[start:i]
                m = HEADING.match(block[0])
                if m:
                    # A heading may go on, on the lines after it.
                    section, note = m.group(1).strip(), []
                    if section in self.about:
                        problem("two sections have the heading '%s'" % section)
                    attached = i < len(lines) and lines[i] != ""
                    self.about[section] = [block[0], [] if attached else block[1:]]
                    if attached and len(block) > 1:
                        start += 1
                    elif attached:
                        blank = True
                        continue
                    else:
                        first = False
                        continue
                elif i >= len(lines) or lines[i] == "":
                    if first:
                        self.header = block
                    else:
                        note.append(block)
                    first = False
                    continue
            first = False
            m = DECL.match(lines[i])
            if not m:
                raise SystemExit("line %d is no declaration: %s" % (i + 1, lines[i]))
            kind, name = m.group(1), m.group(2).strip('"')
            if kind == "import" and not self.items and not self.header:
                self.header, start = lines[start:i], i
            head = lines[i]
            i += 1
            # A body ends at the first line that starts with a closing bracket.
            if re.search(r"[{\[(]$", head):
                while not re.match(r"[}\])]", lines[i]):
                    i += 1
                i += 1
            elif head.count('"') % 2 == 1 or head.endswith("`"):
                raise SystemExit("line %d: a text over several lines" % i)
            self.items.append(Item(kind, name, "\n".join(lines[start:i]), section, note, not blank))
            note, blank = [], False
        if note:
            problem("a comment stands alone at the end of a file: %s" % note[0][0])


# ---- the plan ----


def split_code(root, src, rule, accept):
    """The new files of one source: path to list of (item, source)."""
    source = Source((root / src).read_text(encoding="utf-8"))
    by_name = {}
    for dest, names in rule["names"].items():
        for n in names.split():
            if n in by_name:
                problem("%s: the table lists '%s' twice" % (src, n))
            by_name[n] = dest
    known = set(rule["files"]) | {src}
    present = {it.section for it in source.items}
    if not (present & {s for s, d in rule["sections"].items() if d != src} or any(d != src for d in by_name.values())):
        return None
    seen, out, before, unknown = set(), OrderedDict(), None, OrderedDict()
    for it in source.items:
        if it.kind == "import":
            continue
        if it.section not in rule["sections"]:
            unknown.setdefault(it.section, []).append(it.name)
            continue
        dest = by_name.get(it.name) if it.kind != "test" else None
        if dest:
            seen.add(it.name)
        else:
            dest = rule["sections"][it.section]
        if dest is None:
            if accept and before:
                print("note: %s: '%s' goes with its neighbour to %s" % (src, it.name, before))
                dest = before
            else:
                problem("%s: unknown declaration '%s' in a section that is split by name: list it under %s?" % (src, it.name, before))
                continue
        if dest not in known:
            problem("%s: '%s' goes to %s, which has no description in \"files\"" % (src, it.name, dest))
        before = dest
        out.setdefault(dest, []).append(it)
    for section, names in unknown.items():
        problem('%s: unknown section: add  "%s": <file>  to "sections"; it has %s' % (src, section, " ".join(names)))
    for n in by_name:
        if n not in seen and not unknown:
            # Gone, or already in its own file after an earlier run.
            print("note: %s has no declaration '%s'" % (src, n))
    return source, out


def write_file_text(path, about, items, source, header, imports):
    # A header of None is that of a new file; an empty one stands above the first declaration.
    out = ["// " + line for line in wrap(about)] if header is None else list(header)
    sections = list(OrderedDict.fromkeys(it.section for it in items))
    if imports:
        out.append("")
        out += ['import "%s"' % i for i in imports]
    last, order = None, {id(it): k for k, it in enumerate(source.items)}
    prev = None
    for it in items:
        glued = it.glued and prev is not None and order[id(it)] == order[id(prev)] + 1
        if it.section != last:
            line, more = source.about[it.section]
            block = ([line] if len(sections) > 1 and line else []) + more
            if block:
                out += [""] + block
            glued, last = False, it.section
        for n in it.note:
            out += [""] + n
        if not glued:
            out.append("")
        out.append(it.text)
        prev = it
    return "\n".join(out).lstrip("\n") + "\n"


def wrap(text, width=94):
    lines, cur = [], ""
    for w in text.split(" "):
        if cur and len(cur) + 1 + len(w) > width:
            lines.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    return lines + [cur]


# ---- names and imports ----


def words(text):
    """The identifiers of a source text, outside comments and the plain part of texts."""
    found = set()

    def code(i, depth):
        while i < len(text):
            c = text[i]
            if c == "/" and text.startswith("//", i):
                while i < len(text) and text[i] != "\n":
                    i += 1
            elif c == '"':
                i = string(i + 1)
            elif c == "'":
                i = text.index("'", i + (3 if text[i + 1] == "\\" else 2)) + 1
            elif c.isalpha() or c == "_":
                j = i
                while j < len(text) and (text[j].isalnum() or text[j] == "_"):
                    j += 1
                found.add(text[i:j])
                i = j
            elif c.isdigit():
                while i < len(text) and (text[i].isalnum() or text[i] == "_"):
                    i += 1
            else:
                if depth and c == "{":
                    depth += 1
                elif depth and c == "}":
                    depth -= 1
                    if depth == 0:
                        return i + 1
                i += 1
        return i

    def string(i):
        while text[i] != '"':
            if text[i] == "\\":
                i += 2
            elif text.startswith("${", i):
                i = code(i + 2, 1)
            else:
                i += 1
        return i + 1

    code(0, 0)
    return found


def defined(text):
    """The names a file gives to others: declarations and the variants of enums."""
    names = set()
    for m in re.finditer(r"^" + DECL.pattern, text, re.M):
        if m.group(1) not in ("import", "test"):
            names.add(m.group(2))
    for m in re.finditer(r"^enum [^\n]*\{\n(.*?)^\}", text, re.M | re.S):
        names |= set(re.findall(r"^\t([A-Z]\w*)", m.group(1), re.M))
    return names


def imports_of(text):
    return re.findall(r'^import "([^"]+)"', text, re.M)


def fix_compiler_imports(root, new):
    """Gives every new file of compiler/ an import for each file whose names it uses, and any
    other file an import of what it no longer reaches."""
    texts = {p.relative_to(root).as_posix(): p.read_text(encoding="utf-8") for p in sorted((root / "compiler").glob("*.lych"))}
    old = dict(texts)
    texts.update({k: v for k, v in new.items() if k.startswith("compiler/")})
    home = {}
    for path, text in texts.items():
        for n in defined(text):
            if n.startswith("_") or n == "main":
                continue
            if n in home:
                problem("'%s' is defined in %s and in %s" % (n, home[n], path))
            home[n] = path
    std = {}
    for p in sorted((root / "std").glob("*.lych")):
        std["std/" + p.stem] = {n for n in defined(p.read_text(encoding="utf-8")) if not n.startswith("_")}
    uses = {path: words(text) for path, text in texts.items()}
    links = {}
    for path in texts:
        if path in new:
            origin = next(s for s, r in rules.CODE.items() if path == s or path in r["files"])
            mods = [m for m in imports_of(old[origin]) if m.startswith("std/") and std.get(m, set()) & (uses[path] - set(home))]
            links[path] = mods + sorted({home[n][9:] for n in uses[path] if n in home and home[n] != path})
        else:
            links[path] = imports_of(texts[path])

    def reach(path):
        seen, work = set(), [path]
        while work:
            p = work.pop()
            if p not in seen and p in links:
                seen.add(p)
                work += ["compiler/" + i for i in links[p] if i.endswith(".lych")]
        return seen

    for path in texts:
        if path in new:
            continue
        missing = sorted({home[n] for n in uses[path] if n in home} - reach(path))
        # A name of a local variable or field may be the name of something elsewhere: only
        # what the file could see before counts.
        before = reach_before(old, path)
        missing = [m for m in missing if any(m == s or m in r["files"] for s, r in rules.CODE.items() if s in before)]
        if missing:
            links[path] += [m[9:] for m in missing]
            text = texts[path]
            at = [m.end() for m in re.finditer(r'^import "[^"]+"\n', text, re.M)][-1]
            new[path] = text[:at] + "".join('import "%s"\n' % m[9:] for m in missing) + text[at:]
    return links


def reach_before(old, path):
    seen, work = set(), [path]
    while work:
        p = work.pop()
        if p not in seen and p in old:
            seen.add(p)
            work += ["compiler/" + i for i in imports_of(old[p]) if i.endswith(".lych")]
    return seen


# ---- code ----


def run_code(root, accept):
    new, moved, plans = {}, {}, []
    for src, rule in rules.CODE.items():
        if not (root / src).exists():
            print("note: %s does not exist" % src)
            continue
        got = split_code(root, src, rule, accept)
        if got is None:
            print("note: %s has nothing to move" % src)
            continue
        plans.append((src, rule, *got))
    if problems:
        return new
    # Twice: the first text of each file is what the imports are computed from.
    for src, rule, source, out in plans:
        if src not in out:
            problem("%s: nothing stays in it" % src)
            continue
        for dest, items in out.items():
            if dest != src and (root / dest).exists():
                problem("%s exists already" % dest)
            new[dest] = write_file_text(dest, rule["files"].get(dest), items, source, source.header if dest == src else None, [])
    if problems:
        return new
    links = fix_compiler_imports(root, new)
    for src, rule, source, out in plans:
        own = [i.name for i in source.items if i.kind == "import"]
        notes = {i.name: i.text for i in source.items if i.kind == "import"}
        for dest, items in out.items():
            if src.startswith("compiler/"):
                imports = links[dest]
            elif dest == src and not is_base(src):
                # The parts first, then what the module already imported.
                imports = own + [d[:-5] for d in out if d != src and d[:-5] not in own]
            else:
                imports = []
            new[dest] = write_file_text(dest, rule["files"].get(dest), items, source, source.header if dest == src else None, imports)
        check_same(src, source, [new[d] for d in out])
        lost = [t for t in notes.values() if t.startswith("//")]
        if lost and src in new:
            print("note: %s: the comment above an import was dropped: %s" % (src, lost[0].split("\n")[0]))
    for path in [p for p in new if p.startswith("compiler/") and p.count("/") == 1]:
        if len(new[path].split("\n")) > 640:
            print("note: %s has %d lines" % (path, len(new[path].split("\n"))))
    embed(root, new)
    surroundings(root, new)
    return new


def is_base(src):
    return src.startswith(("std/prelude", "std/os_"))


def check_same(src, source, texts):
    """The declarations of the parts are those of the source, no more, no less."""
    had = Counter(i.text for i in source.items if i.kind != "import")
    has = Counter(i.text for t in texts for i in Source(t).items if i.kind != "import")
    if had != has:
        problem("%s: the parts do not hold the same declarations: %s" % (src, list((had - has) + (has - had))[:2]))


def replace_once(text, pattern, to, what):
    out, n = re.subn(pattern, lambda m: to(m) if callable(to) else to, text, count=1, flags=re.S | re.M)
    if n != 1:
        problem("cannot find %s" % what)
    return out


def embed(root, new):
    """The lists that name the files of std/: in both compilers, in the unit test that keeps raw
    memory in known files, and in the security review."""
    std = sorted({p.name for p in (root / "std").glob("*.lych")} | {p[4:] for p in new if p.startswith("std/")})
    names = [n[:-5] for n in std]

    def first(base):
        return [base] + [n for n in names if n.startswith(base + "_")]

    def edit(path, pattern, to, what):
        text = new.get(path) or (root / path).read_text(encoding="utf-8")
        new[path] = replace_once(text, pattern, to, "%s in %s" % (what, path))

    prelude, win, lin = first("prelude"), first("os_windows"), first("os_linux")
    if len(win) != len(lin):
        problem("the system layers have %d and %d files: src/main.rs needs the same number" % (len(win), len(lin)))
    parts = [p[4:-5] for p in new if p.startswith("std/") and not is_base(p) and any(p in r["files"] for r in rules.CODE.values())]
    quoted = lambda xs: ", ".join('"%s"' % x for x in xs)

    rust, row = "src/main.rs", '    ("std/%s", include_str!("../std/%s.lych")),\n'
    if (root / rust).exists():
        for const, files in [("PRELUDE", prelude), ("OS_WINDOWS", win), ("OS_LINUX", lin)]:
            edit(rust, r"^const %s: &\[\(&str, &str\)\] = &\[\n.*?^\];" % const, "const %s: &[(&str, &str)] = &[\n%s];" % (const, "".join(row % (f, f) for f in files)), "the list " + const)
        edit(rust, r"^const HIDDEN: &\[\(&str, &str\)\] = &\[\n(.*?)^\];", lambda m: "const HIDDEN: &[(&str, &str)] = &[\n%s%s];" % (m.group(1), "".join(row % (f, f) for f in parts if '"std/%s"' % f not in m.group(1))), "the list HIDDEN")

    load = "compiler/load.lych"
    edit(load, r"^const LD_MAIN_FILE = \d+", "const LD_MAIN_FILE = %d" % (len(prelude) + len(win)), "LD_MAIN_FILE")
    edit(load, r"(^fn ld_base\(t PxTarget\) \[\]str \{\n\tfiles := )\[[^\]]*\]", lambda m: m.group(1) + "[%s]" % quoted(prelude), "the prelude in ld_base")
    edit(load, r"^fn ld_std_hidden\(\) \[\]str \{\n\treturn \[(.*?)\]", lambda m: "fn ld_std_hidden() []str {\n\treturn [%s%s]" % (m.group(1), "".join(', "std/%s"' % p for p in parts if '"std/%s"' % p not in m.group(1))), "ld_std_hidden")
    for base, files in [("os_linux", lin), ("os_windows", win)]:
        edit("compiler/target.lych", r'layer: \["%s"[^\]]*\]' % base, "layer: [%s]" % quoted(files), "the layer " + base)
    text = (root / "compiler/std_files.lych").read_text(encoding="utf-8")
    rows = "".join('\tif name == "%s" { return embed("../std/%s.lych") }\n' % (n, n) for n in names if 'embed("../std/%s.lych")' % n not in text)
    edit("compiler/std_files.lych", r'^\treturn ""\n\}', rows + '\treturn ""\n}', "the end of px_std_source")

    # The files that use raw memory: those of a file that was split and still do.
    if not (root / rust).exists():
        return
    text = new[rust]
    m = re.search(r"const RAW: &\[&str\] = &\[(.*?)\];", text, re.S)
    n = re.search(r"const NAMES: &\[&str\] = &\[(.*?)\];", text, re.S)
    if not m or not n:
        problem("cannot find RAW and NAMES in raw_memory_stays_in_known_files in src/main.rs")
        return
    known, raw_names = re.findall(r'"(\w+)"', m.group(1)), set(re.findall(r'"(\w+)"', n.group(1)))

    def raw(name):
        path = "std/%s.lych" % name
        lines = [x.split("//")[0] for x in (new.get(path) or (root / path).read_text(encoding="utf-8")).split("\n")]
        return any(x.startswith("extern ") or raw_names & set(re.findall(r"[A-Za-z0-9_]+", x)) for x in lines)

    split = {src[4:-5]: [f[4:-5] for f in r["files"] if f in new] for src, r in rules.CODE.items() if src.startswith("std/") and src in new}
    after = {k: [f for f in [k] + split.get(k, []) if raw(f)] for k in known}
    for k, files in split.items():
        if k not in known and any(raw(f) for f in [k] + files):
            problem("std/%s.lych uses raw memory and RAW in src/main.rs does not name it" % k)
    new[rust] = text[: m.start(1)] + quoted(sorted({f for fs in after.values() for f in fs})) + text[m.end(1) :]
    review = "docs/SECURITY-REVIEW.md"
    if (root / review).exists():
        text = (root / review).read_text(encoding="utf-8")
        i = text.find("These files of `std/` use raw memory")
        j = text.find("A unit test", i)
        if i < 0 or j < 0:
            problem("cannot find the list of files that use raw memory in " + review)
            return
        words_of = lambda t: re.sub(r"\b(%s)\b" % "|".join(sorted(map(re.escape, split), key=len, reverse=True)), lambda m: ", ".join(after.get(m.group(1)) or [m.group(1)]), t)
        if split:
            new[review] = text[:i] + words_of(text[i:j]) + text[j:]


def surroundings(root, new):
    """What else names the files: the note in the map, the table in SELFHOST.md, CI."""
    path = "docs/ARCHITECTURE.md"
    text = (root / path).read_text(encoding="utf-8")
    new[path] = re.sub(r"\n<!-- before the split -->\n.*?<!-- end -->\n", "", text, flags=re.S)

    path = "docs/SELFHOST.md"
    text = (root / path).read_text(encoding="utf-8")
    if "| File | Lines | Contents |" in text:
        new[path] = replace_once(text, r"^\| File \| Lines \| Contents \|\n(?:\|[^\n]*\n)+", "Every file, its length and what it is for: [ARCHITECTURE.md](ARCHITECTURE.md#files).\n", "the table of files in SELFHOST.md")

    path = ".github/workflows/ci.yml"
    text = (root / path).read_text(encoding="utf-8")
    if "repo_map.py" not in text:
        step = "      - name: Map of the files and their length\n        run: python tools/repo_map.py --check\n"
        new[path] = replace_once(text, r"^      - name: Compiler unit tests\n", lambda m: step + m.group(0), "the step 'Compiler unit tests' in ci.yml")


# ---- documents ----


def slug(text):
    # GitHub's anchors: lower case, punctuation dropped, spaces to dashes.
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text).strip().lower()
    return re.sub(r"[^\w\- ]", "", text).replace(" ", "-")


def file_slug(heading):
    m = re.match(r"(\d+)\. (.*)", heading)
    if m:
        return "%02d-%s" % (int(m.group(1)), file_slug(m.group(2)))
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", re.sub(r"^std/", "", heading.lower()))).strip("-")


def cut(text, level):
    """The text before the first heading of a level, then (heading, body) pairs."""
    parts, cur, fence = [("", [])], None, False
    for line in text.split("\n"):
        if line.startswith("```"):
            fence = not fence
        m = None if fence else re.match(r"#{%d} (.*)$" % level, line)
        if m:
            parts.append((m.group(1).strip(), []))
        else:
            parts[-1][1].append(line)
    return [(h, "\n".join(b)) for h, b in parts]


def headings(text):
    out, fence = [], False
    for line in text.split("\n"):
        if line.startswith("```"):
            fence = not fence
        m = None if fence else re.match(r"(#+) (.*)$", line)
        if m:
            out.append((len(m.group(1)), m.group(2).strip()))
    return out


LINK = re.compile(r"(\]\()([^)\s]+)(\))")


def run_docs(root):
    new, anchors, files = {}, {}, {}
    for src, rule in rules.DOCS.items():
        if not (root / src).exists():
            print("note: %s does not exist" % src)
            continue
        text = (root / src).read_text(encoding="utf-8")
        if (root / rule["dir"]).exists():
            print("note: %s is split already" % src)
            continue
        parts = cut(text, 2)
        for h in list(rule["stay"]) + list(rule["names"]):
            if h not in [p[0] for p in parts]:
                problem("%s has no heading '%s'" % (src, h))
        dests, index, seen = OrderedDict(), [], Counter()
        for h, body in parts[1:]:
            if h in rule["stay"]:
                for _, name in [(2, h)] + headings(body):
                    seen[slug(name)] += 1
                continue
            path = "%s/%s.md" % (rule["dir"], rule["names"].get(h) or file_slug(h))
            inner = Counter()
            alone = path not in dests
            for level, name in [(2, h)] + headings(body):
                s = slug(name)
                old = s if not seen[s] else "%s-%d" % (s, seen[s])
                seen[s] += 1
                anchors.setdefault(src, {})[old] = (path, s)
            dests.setdefault(path, []).append((h, body))
            index.append((h, path, body, alone))
        for path, sections in dests.items():
            out = []
            for k, (h, body) in enumerate(sections):
                one = len(sections) == 1
                if one:
                    body = "\n".join(re.sub(r"^#(#+ )", r"\1", x) if not f else x for x, f in fenced(body))
                out.append("%s %s\n%s" % ("#" if one else "##", h, body.rstrip()))
            title = "" if len(sections) == 1 else "# %s\n\n" % Path(path).stem.replace("-", " ").capitalize()
            new[path] = title + "\n\n".join(out) + "\n"
            files[path] = src
        new[src] = document_index(root, src, rule, parts, index)
        files[src] = src
    if problems:
        return new
    # Links: from a moved text they start in another directory, and to one they change.
    paths = sorted({p.relative_to(root).as_posix() for p in root.rglob("*.md") if not re.search(r"(^|/)(target|node_modules|_site|\.git)/", p.relative_to(root).as_posix())} | set(new))
    for path in paths:
        text = new.get(path) or (root / path).read_text(encoding="utf-8")
        origin = files.get(path, path)

        def fix(m):
            url = m.group(2)
            if re.match(r"[a-z]+:|//", url):
                return m.group(0)
            target, _, frag = url.partition("#")
            full = os.path.normpath(os.path.join(os.path.dirname(origin), target)).replace("\\", "/") if target else origin
            if path in new and "/%s" % Path(path).name in url and full not in anchors and (root / os.path.dirname(path) / target).exists():
                return m.group(0)
            if full in anchors and frag:
                if frag in anchors[full]:
                    full, frag = anchors[full][frag]
                    if new[full].startswith("# ") and slug(new[full].split("\n")[0][2:]) == frag:
                        frag = ""
                elif frag not in {slug(h) for _, h in headings(new[full])}:
                    problem("%s links to %s#%s, which no heading has" % (path, full, frag))
            elif path == origin and path not in new:
                return m.group(0)
            if full == path:
                return m.group(1) + ("#" + frag if frag else Path(path).name) + m.group(3)
            rel = os.path.relpath(full, os.path.dirname(path) or ".").replace("\\", "/")
            return m.group(1) + rel + ("/" if target.endswith("/") else "") + ("#" + frag if frag else "") + m.group(3)

        out = "\n".join(line if f else LINK.sub(fix, line) for line, f in fenced(text))
        if out != text or path in new:
            new[path] = out
    # A part in the index is written with its final link already.
    return new


def fenced(text):
    out, fence = [], False
    for line in text.split("\n"):
        if line.startswith("```"):
            fence = not fence
            out.append((line, True))
        else:
            out.append((line, fence))
    return out


def document_index(root, src, rule, parts, index):
    """What stays of a document: its introduction, the sections that stay, and the list of parts."""
    here = os.path.dirname(src) or "."
    out = [parts[0][1].rstrip()]
    stay = [(h, b) for h, b in parts[1:] if h in rule["stay"] and h != "Contents"]
    rows, last = [], None
    for h, path, body, _ in index:
        # Relative to the origin, as every link of the text at this point.
        link = "%s#%s" % (Path(src).name, slug(h))
        if rule.get("index_level") == 3:
            rows.append("\n### [%s](%s)\n" % (h, link))
            for level, name in headings(body):
                if level == 3:
                    rows.append("- %s" % name)
            continue
        first = next((x for x, code in fenced(body) if x and not code and not re.match(r"[`|#!>\-]", x)), "")
        first = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", re.split(r"(?<=[.:]) ", first)[0]).rstrip(":")
        module = root / (h + ".lych")
        if h.startswith("std/") and module.exists():
            first = repo_map.describe(module.read_text(encoding="utf-8")) + "."
        rows.append("| [%s](%s) | %s |" % (h, link, first.replace("|", "\\|")))
    table = "\n".join(rows) if rule.get("index_level") == 3 else "| Section | |\n|---|---|\n" + "\n".join(rows)
    listing = "## Parts\n\nEach part is a file of `%s/`; open only the one you need.\n\n%s" % (rule["dir"], table.strip())
    for h, b in stay:
        if h != "Sources":
            out.append("## %s\n%s" % (h, b.rstrip()))
    out.append(listing)
    for h, b in stay:
        if h == "Sources":
            out.append("## %s\n%s" % (h, b.rstrip()))
    return "\n\n".join(out) + "\n"


# ---- branches from before the split ----


def join(root, split, accept):
    """Brings the branch checked out here over the commit of the split, whose parent P is the
    last one with the long files. P is merged first, as any merge; its conflicts are the real
    ones, in the files the branch knows: solve them, commit, and run this again. Then the long
    files of the result are split by the same table, which is what the branch would be had it
    been written after the split, and that is committed as the merge of the split."""

    def git(*args, ok=True):
        r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, encoding="utf-8")
        if ok and r.returncode != 0:
            sys.exit("git %s: %s" % (" ".join(args), (r.stdout + r.stderr).strip()))
        return r

    if git("status", "--porcelain", "--untracked-files=no").stdout.strip():
        sys.exit("commit what is changed here first")
    split = git("rev-parse", split + "^{commit}").stdout.strip()
    before = git("rev-parse", split + "^").stdout.strip()
    if git("merge-base", "--is-ancestor", split, "HEAD", ok=False).returncode == 0:
        sys.exit("this branch has the split already")
    if git("merge-base", "--is-ancestor", before, "HEAD", ok=False).returncode != 0:
        r = git("merge", "--no-edit", before, ok=False)
        if r.returncode != 0:
            sys.exit("solve these conflicts, commit, and run this again:\n" + r.stdout)
    # The table of today, and the list of files written as the split wrote it: what differs
    # from the split is then only the work of the branch.
    with tempfile.TemporaryDirectory() as tmp:
        here = Path(__file__).resolve()
        for name in [here.name, "restructure_rules.py"]:
            shutil.copyfile(here.parent / name, Path(tmp) / name)
        (Path(tmp) / "repo_map.py").write_text(git("show", split + ":tools/repo_map.py").stdout, encoding="utf-8")
        r = subprocess.run([sys.executable, str(Path(tmp) / here.name), "--root", str(root)] + (["--accept-neighbours"] if accept else []))
    if r.returncode != 0:
        sys.exit("nothing was committed: add the new declarations to tools/restructure_rules.py, commit, and run this again")
    if git("diff", "--quiet", before, "HEAD", "--", "docs/ARCHITECTURE.md", ok=False).returncode == 0:
        # Only lengths of files would differ, and repo_map.py writes them again.
        git("checkout", split, "--", "docs/ARCHITECTURE.md")
    git("add", "-A")
    tree = git("write-tree").stdout.strip()
    commit = git("commit-tree", tree, "-p", "HEAD", "-p", split, "-m", "Merge the split of the long files").stdout.strip()
    git("reset", "--hard", commit)
    print("the split is merged. Build, record again what names lines (tools/restructure.py says how),\nand merge this branch as any other")
    return 0


# ---- the command ----


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=str(Path(__file__).resolve().parent.parent))
    ap.add_argument("--join", metavar="COMMIT")
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--only", choices=["code", "docs"])
    ap.add_argument("--accept-neighbours", action="store_true")
    a = ap.parse_args()
    root = Path(a.root).resolve()
    if a.join:
        return join(root, a.join, a.accept_neighbours)
    new = {}
    if a.only != "docs":
        new.update(run_code(root, a.accept_neighbours))
    if a.only != "code" and not problems:
        new.update(run_docs(root))
    if problems:
        print("\nnothing was written: %d problems" % len(problems), file=sys.stderr)
        for p in problems:
            print("  " + p, file=sys.stderr)
        return 1
    written = 0
    for path in sorted(new):
        old = (root / path).read_text(encoding="utf-8") if (root / path).exists() else None
        if old == new[path]:
            continue
        written += 1
        if a.plan:
            print("%-36s %5d lines%s" % (path, new[path].count("\n"), "" if old is None else ", was %d" % old.count("\n")))
        else:
            (root / path).parent.mkdir(parents=True, exist_ok=True)
            (root / path).write_text(new[path], encoding="utf-8", newline="\n")
    if not a.plan:
        if a.only != "docs":
            repo_map.write(root)
        print("%d files written; next: the commands at the top of tools/restructure.py" % written)
    return 0


if __name__ == "__main__":
    sys.exit(main())
