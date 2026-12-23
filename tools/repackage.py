"""Moves the files of compiler/ into packages and shortens their names, once; and brings a
branch from before that move over it.

    python tools/repackage.py --plan [-v]      packages, what uses what, names that change or stay
    python tools/repackage.py --move           two commits: the files in directories, the names
    python tools/repackage.py --bring          on a branch from before the move: see below

--move writes tools/repackage.json, the table of the files and names, which --bring reads. A
branch is brought over in three steps, each with git alone when nothing conflicts:

    git merge MOVE~2                           the last commit before the move; settle conflicts
    python tools/repackage.py --bring MOVE     commits the same move of this tree as a merge
    git merge main

MOVE is the second of the two commits.
Names are found as words: every global name of the compiler was unique when this was written, and
--move stops when one is not. Delete this file and its table when no branch from before is left.
"""
import argparse
import collections
import glob
import json
import os
import re
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
TABLE = "tools/repackage.json"

# Package: its files, and the prefixes that its name replaces: of functions, types, constants.
# From the bottom up: a package uses only those above it here. The files that are not named stay
# in compiler/: the programs, the commands and the tests.
PACKAGES = {
    "paths": ("paths", "px_", "", ""),
    "syntax": ("lexer ast parser parser_expr parser_literal parser_stmt parser_tokens printer printer_items fixes", "px_ fx_", "Px Fx", "PX_"),
    "tree": ("tast tast_walk", "px_ lw_", "Px", ""),
    "check": ("check check_assign check_call check_expr check_generic check_json check_match check_names check_ops check_record check_schema check_scope check_state check_stmt check_threads check_tree check_types check_values", "ck_ px_ cv_ cs_", "Px Ck", "CK_"),
    "load": ("load load_dir load_names load_parse std_files pkg target", "ld_ px_ pk_ tg_", "Px Ld Pk", "LD_"),
    "ir": ("ir opt_vec_ops", "ir_ ov_", "Ir Op Ov", ""),
    "lower": ("lower lower_call lower_emit lower_expr lower_facts lower_fields lower_keep lower_missing lower_state lower_stmt lower_table borrow", "lw_ bw_ lf_ tg_ xm_ bp_", "Lw Bw Lf Tg", "LW_ XM_"),
    "opt": ("opt opt_flow opt_fold opt_guards opt_guards_copy opt_hold opt_inline opt_ranges opt_rc opt_reuse opt_select opt_strength opt_sums opt_values opt_vec", "op_ og_ os_ oh_", "Op", "OP_"),
    "back": ("back back_parts back_texts regalloc regalloc_live", "bk_ bp_ ra_", "Bk Bp Ra", "BK_ BP_"),
    "native": ("native native_bytes native_func native_trace pe elf", "xm_ pe_ el_", "Xm Pe", "XM_ XF_"),
    "x64": ("x64 x64_arith x64_asm x64_func x64_inst x64_operands x64_vec crypto_code", "xm_ xe_ xv_", "Xm Xv", "XM_"),
    "arm64": ("arm arm_asm arm_chacha arm_crypto arm_emit arm_func arm_inst arm_numbers arm_stubs arm_sys arm_vec arm_x25519", "am_ ae_ an_ as_ aq_ au_ ay_ ak_", "Am Ae An", "AM_"),
    "arm64_sim": ("arm_decode arm_host arm_memory arm_sim arm_start arm_vector", "ad_ ax_ ah_ av_", "Ad Ax Ah Av", ""),
    "wasm": ("wasm wasm_cfg wasm_code wasm_emit wasm_func wasm_inst wasm_loops wasm_waits", "wm_ wx_ wc_ wl_ ww_", "Wm Wc Wl Ww", ""),
    "riscv": ("rv rv_alloc rv_arith rv_elf rv_emit rv_enc rv_flow rv_lir rv_range rv_select rv_stubs rv_trace", "rv_ rs_ rr_ rl_ ru_ rt_ re_ rw_", "Rv Rr", "RV_"),
    "xtensa": ("xt xt_emit xt_enc xt_image xt_legal xt_stubs", "xt_ xa_ xl_ xs_ xi_", "Xt Xa Xl Xs Xi", "XT_"),
    "chip_sim": ("rv_decode rv_sim rv_sim_bus xt_decode xt_sim", "rm_ rd_ xd_ xr_", "Rv Rm Rd Xd Xr", ""),
    "interp": ("interp interp_call interp_check interp_code interp_files interp_host interp_run interp_secret interp_shadow interp_state", "vm_ vs_", "Vm", "VM_"),
    "server": ("lsp lsp_check lsp_complete lsp_names lsp_refs lsp_show lsp_text json mcp doc summary", "ls_ js_ mc_ do_ sm_", "Ls Mc Do Sm", "LS_"),
    "commands": ("commands lyc_chip lyc_run lyc_test lyc_wasm cover_report fmt new size_map test_options upgrade", "lyc_ fm_ nw_ mp_ to_ up_", "Lyc Fm To", ""),
}
# A file loses the first part of its name when that is the package. These have another prefix than
# their package, or another name after it.
FILES = {"rv": "riscv", "arm": "arm64", "xt": "xtensa", "opt_vec_ops": "vectors", "rv_sim": "riscv", "rv_sim_bus": "riscv_bus", "rv_decode": "riscv_decode", "xt_sim": "xtensa", "xt_decode": "xtensa_decode"}
SHORT = {"riscv": "rv_", "arm64": "arm_", "arm64_sim": "arm_", "xtensa": "xt_", "commands": "lyc_"}
KEEP_FILES = {"syntax", "server", "chip_sim"}
# Files that one of a package embeds from beside itself.
TEXTS = {"test_cover.txt": "commands", "test_depth.txt": "commands", "test_run.txt": "commands"}
# commands/cover_report keeps its prefix cr_: its text goes into the programs of `test --coverage`.
# Words that no function may be called after.
WORDS = set("main embed error_of add push_back length size count to_string toString to_str string includes contains_key has_key fn struct enum const import if else for while return match in true false none break continue fail catch or extern test global spawn select as and not null nil let var val auto assert sqrt eprintln int float byte bool str map chan make len append print println has remove push delete keys sort copy min max abs close send recv".split())
# What names files and definitions of the compiler, and in it the records of what was, which stay.
PLACES = ["docs", "tests", "tools", "site", "std", "examples", "editors", ".github", "check.json", "AGENTS.md", "README.md", "SKILLS"]
RECORDS = ("tools/repackage", "tools/check/", "tests/recorded", "docs/trials", "docs/bench", "docs/PORT.md", "docs/PACKAGES.md", "docs/FILES.md", "docs/MEASUREMENTS.md", "docs/measurements", "docs/RESEARCH.md", "docs/research", "docs/problems", "docs/todo")
# Tools with tables of errors that they plant in the source.
PLANTED = ("tests/tools/wasm.py", "tests/tools/chip.py", "tests/tools/arm.py")
WORD = re.compile(r"[A-Za-z_]\w*")


def tokens(s, i=0, inside=False, notes=None):
    """(kind, start, end) of each token, those inside ${ } of a text too; comments go to `notes`."""
    out, n, depth = [], len(s), 0
    while i < n:
        c = s[i]
        if s.startswith("//", i):
            at, i = i, s.find("\n", i) if "\n" in s[i:] else n
            if notes is not None:
                notes.append((at, i))
        elif c == '"':
            at, i = i, i + 1
            while s[i] != '"':
                if s[i] == "\\":
                    i += 2
                elif s.startswith("${", i):
                    out.append(("text", at, i + 2))
                    sub, i = tokens(s, i + 2, True, notes)
                    out += sub
                    at, i = i, i + 1
                else:
                    i += 1
            i += 1
            out.append(("text", at, i))
        elif c == "'":
            j = i + 1
            while s[j] != "'":
                j += 2 if s[j] == "\\" else 1
            i = j + 1
        elif WORD.match(s, i):
            m = WORD.match(s, i)
            out.append(("word", i, m.end()))
            i = m.end()
        elif c.isdigit():
            i = re.compile(r"\w+(\.\d\w*)?").match(s, i).end()
        elif c in " \t\r":
            i += 1
        else:
            if inside and c == "{":
                depth += 1
            if inside and c == "}":
                if depth == 0:
                    return out, i
                depth -= 1
            out.append(("sign", i, i + 1))
            i += 1
    return (out, i) if inside else out


def definitions(s):
    """The global names of a file and what each is."""
    out = {}
    for m in re.finditer(r'^(?:extern "[^"]*" )?(fn|struct|enum|const) (\w+)', s, re.M):
        out[m[2]] = m[1]
    for m in re.finditer(r"^enum \w+(?:\[[^\]]*\])? \{\n(.*?)^\}", s, re.M | re.S):
        for v in re.finditer(r"^\t(\w+)", m[1], re.M):
            out[v[1]] = "variant"
    return out


def read(path):
    with open(os.path.join(ROOT, path), encoding="utf-8", newline="") as f:
        return f.read()


def write(path, text):
    os.makedirs(os.path.dirname(os.path.join(ROOT, path)), exist_ok=True)
    with open(os.path.join(ROOT, path), "w", encoding="utf-8", newline="") as f:
        f.write(text)


class Plan:
    def __init__(p, table=None):
        """The plan for the tree; `table` has the names and files that are settled already."""
        table = table or {"names": {}, "files": {}}
        p.src = {os.path.basename(f)[:-5]: read(f) for f in glob.glob("compiler/*.lych", root_dir=ROOT)}
        # Files elsewhere that import those of compiler/, by their path.
        p.outside = [f for f in git("ls-files", "*.lych").split("\n") if not f.startswith("compiler/") and re.search(r'^import "[^"]*compiler/', read(f), re.M)]
        p.src.update({f: read(f) for f in p.outside})
        p.notes = {f: [] for f in p.src}
        p.toks = {f: tokens(s, notes=p.notes[f]) for f, s in p.src.items()}
        p.defs = {f: definitions(s) for f, s in p.src.items()}
        p.package = {f: "" for f in p.src}
        for name, (files, *_) in PACKAGES.items():
            for f in files.split():
                if f in p.src:
                    p.package[f] = name
        for f, (name, _) in table["files"].items():
            if f in p.src:
                p.package[f] = name
        p.new_file = {f: tuple(table["files"].get(f) or p.file_name(f)) for f in p.src if f not in p.outside}
        p.errors = []
        p.private = collections.defaultdict(dict)
        p.home = {}
        for f, d in p.defs.items():
            for n in d:
                if f in p.outside or n.startswith("_") or n == "main" or (f.endswith("_tests") and p.package[f] == ""):
                    continue
                if n in p.home:
                    p.errors.append("%s is defined in %s and in %s" % (n, p.home[n], f))
                p.home[n] = f
        p.items = {f: p.words_of_items(f) for f in p.src}
        p.kept = collections.defaultdict(list)
        p.names = p.new_names(table["names"])
        p.private_twice()

    def file_name(p, f):
        name = p.package[f]
        start = SHORT.get(name, name + "_")
        if name and name not in KEEP_FILES and f.startswith(start):
            return name, f[len(start):]
        return name, FILES.get(f, f) if name else f

    def words_of_items(p, f):
        """For each definition of a file, the global names in it and the other words."""
        s, ts = p.src[f], p.toks[f]
        starts = [m.start() for m in re.finditer(r"^(?=(?:fn|test|struct|enum|const|extern) )", s, re.M)] + [len(s)]
        out = [(set(), set()) for _ in starts]
        k = -1
        for i, (kind, a, b) in enumerate(ts):
            while k + 1 < len(starts) and a >= starts[k + 1]:
                k += 1
            if kind != "word":
                continue
            sign = lambda j: s[ts[j][1]:ts[j][2]] if 0 <= j < len(ts) else ""
            if s[a:b] in p.home:
                out[k][0].add(s[a:b])
            elif not (sign(i - 1) == "." and sign(i - 2) != ".") and not (sign(i + 1) == ":" and s[ts[i + 1][2]] != "="):
                out[k][1].add(s[a:b])
        return out

    def new_names(p, settled):
        library = set()
        for f in glob.glob("std/*.lych", root_dir=ROOT):
            library |= {n for n in definitions(read(f)) if not n.startswith("_")}
        out = {}
        for name in [""] + list(PACKAGES):
            _, fns, types, consts = PACKAGES.get(name, ("", "", "", ""))
            prefixes = {"fn": fns.split(), "struct": types.split(), "enum": types.split(), "const": consts.split()}
            mine = [n for n in p.home if p.package[p.home[n]] == name]
            want = {}
            for n in mine:
                want[n] = settled.get(n, n)
                if n not in settled:
                    for x in prefixes.get(p.defs[p.home[n]][n], []):
                        if n.startswith(x) and len(n) > len(x):
                            want[n] = n[len(x):]
                            break
            # A name that a branch adds gives way to one that moved already.
            count = collections.Counter(want.values())
            moved = {want[n] for n in mine if n in settled}
            for n, short in want.items():
                why = ""
                if count[short] > 1 and not (n in settled and [want[k] for k in mine if k in settled].count(short) == 1) or n not in settled and short in moved:
                    why = "two names would be the same"
                elif short != n and (short in library or short in WORDS or not short[0].isalpha()):
                    why = "a word of the language or the library"
                elif short != n and any(n in g and short in l for f in p.src if p.package[f] == name for g, l in p.items[f]):
                    why = "a local variable has that name"
                if why and n in settled and short != n:
                    print("%s became %s in the move and keeps its name here: %s" % (n, short, why))
                    short = n
                elif why and n not in settled:
                    p.kept[why].append(n)
                    short = n
                out[n] = short
        return out

    def private_twice(p):
        """Files of one package that have a private name each: one of them gets the file's name."""
        seen = {}
        for f in sorted(p.defs):
            for n in p.defs[f]:
                if n.startswith("_") and p.package[f]:
                    if (p.package[f], n) in seen:
                        p.private[f][n] = "_%s%s" % (re.sub(r"^lsp_", "", p.new_file[f][1]), n)
                    seen[p.package[f], n] = f

    def written(p, n, package):
        """How a file of the package writes a global name after the move."""
        there = p.package[p.home[n]]
        return p.names[n] if there in ("", package) else there + "." + p.names[n]

    def note(p, text, package, own={}):
        """A comment or a document with the names of now: those of files and of definitions."""
        def file(w):
            name, short = p.new_file[w]
            return short if name == package else name + "/" + short
        moved = lambda w: w in p.new_file and p.new_file[w][0]
        text = re.sub(r"(?<!\w)(?<!\w/)compiler/(\w+)\b(?![\w*])", lambda m: "compiler/%s/%s" % p.new_file[m[1]] if moved(m[1]) else m[0], text)
        text = re.sub(r"(?<![\w/.])(\w+)\.lych\b", lambda m: file(m[1]) + ".lych" if moved(m[1]) else m[0], text)
        def word(m):
            w = m[0]
            if w in own:
                return own[w]
            if w in p.home and (p.names[w] != w or p.package[p.home[w]] != package and "_" in w):
                return p.written(w, package)
            return file(w) if moved(w) and "_" in w else w
        return re.sub(r"(?<![\w/.$])[A-Za-z_]\w*(?![\w/]|\.lych)", word, text)

    def paths_in(p, text):
        return re.sub(r"compiler/(\w+)\.lych", lambda w: p.path(w[1]) if w[1] in p.src else w[0], text)

    def rewrite(p, f):
        s, ts, package = p.src[f], p.toks[f], p.package[f]
        edits, uses = [], set()
        text = lambda j: s[ts[j][1]:ts[j][2]] if 0 <= j < len(ts) else ""
        for i, (kind, a, b) in enumerate(ts):
            n = s[a:b]
            if kind == "text" and package and text(i - 2) == "embed":
                edits.append((a, b, n.replace('"../', '"../../', 1)))
            elif kind == "text" and "compiler/" in n and text(i - 1) != "import":
                edits.append((a, b, p.paths_in(n)))
            if kind == "word" and n in p.private[f]:
                edits.append((a, b, p.private[f][n]))
            if kind != "word" or n not in p.home:
                continue
            there = p.package[p.home[n]]
            if there != package or not there:
                uses.add((there, "" if there else p.home[n]))
            new = p.written(n, package)
            # A match arm needs no package: the subject decides.
            line = s[s.rfind("\n", 0, a) + 1:s.find("\n", a)]
            if p.defs[p.home[n]][n] == "variant" and re.match(r"\t+%s(\([\w, ]*\))? \{" % n, line) and s[:a].endswith("\t"):
                new = p.names[n]
            edits.append((a, b, new))
        uses.discard(("", f))
        for there in {u[0] for u in uses if u[0]}:
            if any(there in l and any(n in p.home and p.package[p.home[n]] == there and p.defs[p.home[n]][n] != "variant" for n in g) for g, l in p.items[f]) and there != "lower":
                p.errors.append("%s has a variable called %s beside names of that package" % (f, there))
        for a, b in p.notes[f]:
            new = p.note(s[a:b], package, p.private[f])
            if new != s[a:b]:
                edits.append((a, b, new))
        old = r'^import "[^"]*compiler/[^"]*"\n' if f in p.outside else r'^import "(?!std/)[^"]*"\n'
        for m in re.finditer(old, s, re.M):
            edits.append((m.start(), m.end(), ""))
        out, at = [], 0
        for a, b, new in sorted(edits):
            out += [s[at:a], new]
            at = b
        body = "".join(out) + s[at:]
        up = "../" if package else ""
        if f in p.outside:
            up = os.path.relpath("compiler", os.path.dirname(f)).replace("\\", "/") + "/"
        lines = "".join('import "%s%s"\n' % (up, there or name + ".lych") for there, name in sorted(uses))
        std = list(re.finditer(r'^import "std/[^"]*"\n', body, re.M))
        if std:
            j = std[-1].end()
        else:
            j = 0
            while body.startswith("//", j):
                j = body.index("\n", j) + 1
            lines = lines and ("\n" if j else "") + lines + "\n"
        return re.sub(r"\n\n\n+", "\n\n", body[:j] + lines + body[j:]).lstrip("\n")

    def path(p, f):
        if f in p.outside:
            return f
        name, file = p.new_file[f]
        return "compiler/%s%s.lych" % (name + "/" if name else "", file)

    def relative(p, f):
        """The file as it is, in its new place: imports and embedded files by the paths from there."""
        here = os.path.dirname(p.path(f))
        up = lambda path: os.path.relpath(path, here).replace("\\", "/")
        s = re.sub(r'^import "(?:[^"]*compiler/)?(\w+)\.lych"', lambda m: 'import "%s"' % up(p.path(m[1])) if m[1] in p.package else m[0], p.src[f], flags=re.M)
        return s if f in p.outside or not p.package[f] else s.replace('embed("../', 'embed("../../')

    def move(p, commit=False):
        """With `commit` in two steps, so that git sees each file move: first the places, with
        nothing changed but paths, which builds, and then the names."""
        new = {p.path(f): p.rewrite(f) for f in p.src}
        if p.errors:
            sys.exit("\n".join(p.errors))
        for f in p.src:
            text = p.relative(f)
            if f not in p.outside:
                os.makedirs(os.path.dirname(os.path.join(ROOT, p.path(f))), exist_ok=True)
                git("mv", "-k", "compiler/%s.lych" % f, p.path(f))
            write(p.path(f), text)
        for x in TEXTS:
            if os.path.exists(os.path.join(ROOT, "compiler", x)):
                git("mv", "compiler/" + x, "compiler/%s/%s" % (TEXTS[x], x))
        if commit:
            git("commit", "-q", "-a", "-m", "The files of compiler/ in directories, by what they are for\n\nNothing changes but places and the paths of imports. Written by tools/repackage.py.")
        for path, text in new.items():
            write(path, text)
        p.mentions()

    def mentions(p):
        """Files outside compiler/ that name its files and definitions; in the tools that plant
        errors in the source, the text on the line is source and gets the new names too."""
        for path in git("ls-files", *PLACES).split("\n"):
            if path.startswith(RECORDS) or path in p.outside or path.endswith((".png", ".ico", ".bin", ".gz", ".zip", ".json", ".svg")) and path != "check.json":
                continue
            try:
                s = read(path)
            except (UnicodeDecodeError, FileNotFoundError):
                continue
            if path.endswith(".md"):
                new = p.note(s, "")
            elif path.endswith(".lych"):
                notes = []
                try:
                    tokens(s, notes=notes)
                except IndexError:
                    continue
                new = s
                for a, b in reversed(notes):
                    new = new[:a] + p.note(s[a:b], "") + new[b:]
                new = "\n".join(p.line(path, line) for line in new.split("\n"))
            else:
                new = "\n".join(p.line(path, line) for line in s.split("\n"))
            if new != s:
                write(path, new)

    def line(p, path, line):
        m = re.search(r"compiler/(\w+)\.lych", line)
        if m and m[1] in p.src:
            if path in PLANTED and line.startswith("    (\""):
                cut = line.index(m[0])
                line = line[:cut] + re.sub(r"\\.|" + WORD.pattern, lambda w: p.private[m[1]].get(w[0]) or (p.written(w[0], p.package[m[1]]) if w[0] in p.home else w[0]), line[cut:])
            line = p.paths_in(line)
        # In Python the parts of a path may stand alone: "compiler", "ir.lych".
        return re.sub(r'"compiler"( / |, )"(\w+)\.lych"', lambda w: w[1].join('"%s"' % x for x in p.path(w[2]).split("/")) if w[2] in p.src else w[0], line)

    def report(p, verbose):
        order = list(PACKAGES)
        for name in order:
            files = sorted(p.new_file[f][1] for f in p.src if p.package[f] == name)
            uses = collections.Counter()
            for f in p.src:
                if p.package[f] == name:
                    for n in {n for g, _ in p.items[f] for n in g}:
                        uses[p.package[p.home[n]] or p.home[n]] += 1
            uses.pop(name, None)
            wrong = [u for u in uses if u not in order or order.index(u) > order.index(name)]
            print("%s: %s\n    uses %s%s" % (name, " ".join(files), " ".join(uses) or "nothing", "   NOT BELOW IT: %s" % wrong if wrong else ""))
        print("compiler/: %s" % " ".join(sorted(f for f in p.src if not p.package[f])))
        print("%d names, %d shorter" % (len(p.names), sum(k != v for k, v in p.names.items())))
        for why, names in p.kept.items():
            print("%d keep the prefix, %s%s" % (len(names), why, ": " + " ".join(names) if verbose else ""))


def git(*args):
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    if r.returncode != 0:
        sys.exit("git %s: %s" % (" ".join(args), r.stderr))
    return r.stdout.strip()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--move", action="store_true")
    ap.add_argument("--bring", metavar="MOVE", help="the commit that gave the new names")
    ap.add_argument("-v", action="store_true", help="with --plan: the names that stay")
    a = ap.parse_args()
    if a.plan:
        p = Plan()
        p.report(a.v)
        for f in p.src:
            p.rewrite(f)
        print("\n".join(p.errors))
    if (a.move or a.bring) and git("status", "--porcelain", "--untracked-files=no"):
        sys.exit("commit first")
    if a.move:
        p = Plan()
        p.move(commit=True)
        write(TABLE, json.dumps({"files": p.new_file, "names": p.names}, indent=0) + "\n")
        git("add", "-A", "compiler", *PLACES)
        git("commit", "-q", "-m", "The directories of compiler/ are packages, and names lose the prefixes that say so\n\nWritten by tools/repackage.py; tools/repackage.json has the names of before.")
    if a.bring:
        if subprocess.run(["git", "merge-base", "--is-ancestor", a.bring + "~2", "HEAD"], cwd=ROOT).returncode != 0:
            sys.exit("merge %s~2 first" % a.bring)
        p = Plan(json.loads(git("show", a.bring + ":" + TABLE)))
        p.move()
        git("add", "-A", "compiler", *PLACES)
        # A merge whose tree is this one: the move itself is done on both sides.
        git("checkout", "-q", a.bring, "--", TABLE)
        tree = git("write-tree")
        commit = git("commit-tree", tree, "-p", "HEAD", "-p", a.bring, "-m", "The files of compiler/ in packages, on this branch too")
        git("reset", "-q", "--hard", commit)
        print("now: git merge main")


if __name__ == "__main__":
    main()
