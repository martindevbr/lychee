"""The two compilers that the comparison tools compare, for compare_ir, compare_cli, compare_lsp,
fuzz_check and bootstrap.

    --lyc PATH     the compiler that is tested. Without it the tool builds compiler/lyc.lych with
                   the other compiler, to target/lyc-ir (-k keeps the one that is there)
    --other PATH   what it is compared with, any lychee, such as the last release: what the two
                   do differently is then what changed since. Without it that is the compiler in
                   Rust, when `cargo build --release` put it at target/release/lychee, and
                   otherwise the files of tests/recorded
    --other recorded   the files of tests/recorded, for compare_cli, compare_lsp and fuzz_check.
                   They need no other compiler
    --record       writes those files, with what the tested compiler does. Read the diff

What is recorded leaves out what changes for other reasons: the version, paths of this
machine, commits, the wording of errors of the system, and the text of the standard library
and of the specification.
"""
import functools
import os
import re
import subprocess
import sys
import tempfile

# The full name of the temporary directory: on GitHub's Windows machines TEMP has a short one
# (RUNNER~1), while programs answer with the full one, which would not be recognized in their output.
tempfile.tempdir = os.path.realpath(tempfile.gettempdir())

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
EXE = ".exe" if os.name == "nt" else ""
LYCHEE = os.path.join(ROOT, "target", "release", "lychee" + EXE)
LYC = os.path.join(ROOT, "target", "lyc-ir" + EXE)
RECORDED = os.path.join(ROOT, "tests", "recorded")


def options(ap, recorded=True):
    ap.add_argument("--lyc", help="the compiler to test, instead of building compiler/lyc.lych")
    ap.add_argument("--other", help="the compiler to compare with (target/release/lychee)" + (", or `recorded`" if recorded else ""))
    ap.set_defaults(no_record=not recorded)
    if recorded:
        ap.add_argument("--record", action="store_true", help="write tests/recorded with what the tested compiler does")


def choose(a, keep=False):
    """The other compiler, or None for the recorded files, and the tested one."""
    other = os.path.abspath(a.other) if a.other and a.other != "recorded" else LYCHEE
    if a.other == "recorded" or getattr(a, "record", False):
        other = None
    elif not a.other and os.path.exists(LYCHEE) and not is_rust(LYCHEE):
        # What tools/build.py puts there is compiler/ itself: nothing to compare it with.
        if a.no_record:
            sys.exit("name the compiler to compare with, --other PATH: the last release, for example. "
                     "`python tools/build.py --download --keep` leaves the pinned one in target/build")
        other, a.other = None, "recorded"
        print("compared with tests/recorded", flush=True)
    lyc = os.path.abspath(a.lyc) if a.lyc else LYC
    if not a.lyc and not (keep and os.path.exists(LYC)):
        r = subprocess.run([other or LYCHEE, "build", "compiler/lyc.lych", "-o", LYC], cwd=ROOT, capture_output=True)
        if r.returncode != 0:
            sys.exit("the other compiler cannot build compiler/lyc.lych; build it with tools/build.py and give it with --lyc\n" + (r.stdout + r.stderr).decode("utf-8", "replace")[-2000:])
    for exe in filter(None, [other, lyc]):
        if not os.path.exists(exe):
            sys.exit("there is no " + exe)
    if other and content(other) == content(lyc):
        print("note: both sides are the same compiler", flush=True)
    return other, lyc


def content(path):
    with open(path, "rb") as f:
        return f.read()


@functools.lru_cache(None)
def is_rust(exe):
    """The compiler in Rust has no command `ir`."""
    r = subprocess.run([exe, "ir", "tests/ir/calls.lych"], cwd=ROOT, capture_output=True)
    return b"; lowered" not in r.stdout


def side(exe):
    """What a report calls the other compiler."""
    return "recorded" if exe is None else "rust" if is_rust(exe) else "other"


# ---- recorded files ----


def version():
    return open(os.path.join(ROOT, "VERSION"), encoding="utf-8").read().strip()


def tidy(text, places=()):
    """A text without what changes for other reasons. `places` are (path, name) pairs."""
    if isinstance(text, bytes):
        text = text.decode("utf-8", "backslashreplace")
    text = text.replace("\r\n", "\n")
    for path, name in places:
        for form in {path, path.replace("\\", "/"), path.replace("\\", "\\\\")}:
            text = text.replace(form, name)
    # Separators of paths, inside JSON too.
    text = re.sub(r"\((?:work|root|temp)\)[^\s'\":,]*", lambda m: m.group(0).replace("\\\\", "/").replace("\\", "/"), text)
    text = text.replace(version(), "(version)").replace("\ufeff", "")
    text = re.sub(r"\blychee %s\b" % re.escape(version().rpartition(".")[0]), "lychee (version)", text)
    # The words of the system: "No such file or directory (os error 2)" in its language.
    text = re.sub(r"[^:\n\"]*\(os error \d+\)", " (error of the system)", text)
    text = re.sub(r"\bsha256-[0-9a-f]{8,}", "sha256-(hash)", text)
    return re.sub(r"\b[0-9a-f]{40}\b", "(commit)", text)


def write_record(name, text):
    os.makedirs(RECORDED, exist_ok=True)
    with open(os.path.join(RECORDED, name), "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("written tests/recorded/" + name)


def read_record(name):
    path = os.path.join(RECORDED, name)
    if not os.path.exists(path):
        sys.exit("there is no tests/recorded/%s; write it with --record" % name)
    with open(path, encoding="utf-8", newline="") as f:
        return f.read().replace("\r\n", "\n")


def blocks(text):
    """The parts of a record, by their first line: `=== name`."""
    out = {}
    for part in re.split(r"^=== ", text, flags=re.M)[1:]:
        name, _, body = part.partition("\n")
        out[name] = body
    return out
