"""Builds the compiler from a compiler, without Rust.

    python tools/build.py                  for this system, to target/release/lychee
    python tools/build.py --target linux   for the other one, from here (or windows, or both)
    python tools/build.py --seed PATH      starts from this lychee

The seed is a lychee that exists already. It builds compiler/lyc.lych, the result builds it
again, and again, until two builds in a row are the same file: that one was written by itself,
and nothing of the seed is left in it but its trust. Without --seed these are tried in order:
$LYCHEE_SEED, `lychee` on the PATH, and target/release/lychee, which may be the one that
`cargo build --release` made. A seed that cannot build the compiler, because it is older than
something compiler/ uses, first builds it with the files of tools/seed/ in place of the parts
that are new, and is passed over when that fails too.

    --download   also try the release pinned in tools/seed.json, whose archive must have the
                 SHA-256 written there. Nothing is downloaded without this option
    --out PATH   somewhere else than target/release/lychee
    --keep       leave the steps in target/build
"""
import argparse
import glob
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.request
import zipfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
HOST = "windows" if os.name == "nt" else "linux"
WORK = os.path.join(ROOT, "target", "build")
RELEASE = os.path.join(ROOT, "target", "release")
SOURCE = "compiler/lyc.lych"


def name(target):
    return "lychee.exe" if target == "windows" else "lychee"


def step(text):
    print(text, flush=True)


def digest(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def build(compiler, target, out, cwd=ROOT):
    """Why `compiler` cannot build the compiler, or None."""
    env = dict(os.environ)
    # What changes the output of a build has no place here.
    for k in ["LYCHEE_OPT", "LYCHEE_OVF", "LYCHEE_STD", "LYCHEE_IR", "LYCHEE_IR_ONLY"]:
        env.pop(k, None)
    started = time.perf_counter()
    try:
        r = subprocess.run([compiler, "build", "--target", target, SOURCE, "-o", out], cwd=cwd, env=env, capture_output=True)
    except OSError as e:
        return str(e)
    if r.returncode != 0 or not os.path.exists(out):
        lines = (r.stderr + r.stdout).decode("utf-8", "replace").strip().split("\n")
        return "\n".join(lines[:3] + (["..."] if len(lines) > 3 else []))
    step("  %s, %s, %d bytes, %.1f s" % (os.path.basename(out), digest(out)[:16], os.path.getsize(out), time.perf_counter() - started))
    return None


def candidates(a):
    if a.seed:
        yield os.path.abspath(a.seed)
        return
    for path in [os.environ.get("LYCHEE_SEED"), shutil.which("lychee"), os.path.join(RELEASE, name(HOST))]:
        if path and os.path.exists(path):
            yield os.path.abspath(path)
    if a.download:
        yield download()


def download():
    """The pinned release, unpacked to target/build."""
    with open(os.path.join(ROOT, "tools", "seed.json"), encoding="utf-8") as f:
        pin = json.load(f)
    asset = pin["assets"][HOST]
    if len(asset["sha256"]) != 64:
        sys.exit("tools/seed.json has no SHA-256 for %s: write the version and the sums of SHA256SUMS of that release there" % asset["file"])
    # The variable is for tests against a server on this machine; the sum is checked all the same.
    base = os.environ.get("LYCHEE_RELEASE_URL") or pin["url"].replace("{version}", pin["version"])
    url = base.rstrip("/") + "/" + asset["file"]
    step("downloading %s" % url)
    with urllib.request.urlopen(url, timeout=60) as r:
        data = r.read()
    if hashlib.sha256(data).hexdigest() != asset["sha256"].lower():
        sys.exit("%s does not have the SHA-256 of tools/seed.json: %s" % (url, hashlib.sha256(data).hexdigest()))
    out = os.path.join(WORK, "seed-" + name(HOST))
    if asset["file"].endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            program = z.read(name(HOST))
    else:
        with tarfile.open(fileobj=io.BytesIO(data)) as t:
            program = t.extractfile(name(HOST)).read()
    with open(out, "wb") as f:
        f.write(program)
    os.chmod(out, 0o755)
    return out


def first_step(seed):
    """A compiler built by a seed that cannot build compiler/ as it is, because a part of it uses
    something newer: from a copy where the files of tools/seed/ take the place of those parts.
    Its path, or None. It only has to build the real compiler."""
    parts = sorted(glob.glob(os.path.join(ROOT, "tools", "seed", "*.lych")))
    if not parts:
        return None
    copy = os.path.join(WORK, "first")
    # The compiler embeds files of the other directories.
    for d in ["compiler", "std", "templates"]:
        shutil.copytree(os.path.join(ROOT, d), os.path.join(copy, d))
    os.makedirs(os.path.join(copy, "docs"))
    for f in ["VERSION", "SPEC.md", os.path.join("docs", "REFERENCE.md")]:
        shutil.copyfile(os.path.join(ROOT, f), os.path.join(copy, f))
    for p in parts:
        shutil.copyfile(p, os.path.join(copy, "compiler", os.path.basename(p)))
    step("  first without what it does not know yet: " + ", ".join(os.path.basename(p) for p in parts))
    out = os.path.join(WORK, "lyc0" + (".exe" if HOST == "windows" else ""))
    why = build(seed, HOST, out, copy)
    shutil.rmtree(copy, ignore_errors=True)
    if why:
        step("  it cannot build that either: " + why)
        return None
    return out


def fixed_point(seed):
    """Builds the compiler until it is written by itself. Its path, or None."""
    step("seed: " + seed)
    ext = ".exe" if HOST == "windows" else ""
    before, compiler = None, seed
    for k in range(1, 5):
        out = os.path.join(WORK, "lyc%d%s" % (k, ext))
        why = build(compiler, HOST, out)
        if why and k == 1:
            first = first_step(seed)
            if first:
                compiler = first
                why = build(compiler, HOST, out)
        if why:
            if k == 1:
                step("  it cannot build the compiler: " + why)
                return None
            sys.exit("lyc%d cannot build the compiler: %s" % (k - 1, why))
        if before == digest(out):
            step("lyc%d and lyc%d are the same file" % (k - 1, k))
            return out
        before, compiler = digest(out), out
    sys.exit("the compiler does not come out the same twice in a row; the steps are in target/build")


def install(built, out):
    """Puts an executable in its place. What is there is taken away first and not written over:
    cargo keeps target/release/lychee and its own copy as two names of one file."""
    os.makedirs(os.path.dirname(out), exist_ok=True)
    old = out + ".old"
    if os.path.exists(old):
        try:
            os.remove(old)
        except OSError:
            old = "%s.%d" % (old, os.getpid())
    if os.path.exists(out):
        # On Windows a running executable cannot be removed, but it can be renamed.
        os.replace(out, old)
    shutil.copyfile(built, out)
    os.chmod(out, 0o755)
    if os.path.exists(old):
        try:
            os.remove(old)
        except OSError:
            step("note: %s is still running; its file is now %s" % (os.path.basename(out), old))
    step("written " + os.path.relpath(out, ROOT) if out.startswith(ROOT) else "written " + out)


def same_version():
    """The compiler in Rust has its version in Cargo.toml: while it is here, that is VERSION too."""
    cargo = os.path.join(ROOT, "Cargo.toml")
    if not os.path.exists(cargo):
        return
    with open(cargo, encoding="utf-8") as f, open(os.path.join(ROOT, "VERSION"), encoding="utf-8") as g:
        version = g.read().strip()
        if '\nversion = "%s"\n' % version not in f.read():
            sys.exit("VERSION says %s and Cargo.toml says something else" % version)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seed")
    ap.add_argument("--target", choices=["windows", "linux", "both"], default=HOST)
    ap.add_argument("--out")
    ap.add_argument("--download", action="store_true")
    ap.add_argument("--keep", action="store_true")
    a = ap.parse_args()
    same_version()
    targets = ["windows", "linux"] if a.target == "both" else [a.target]
    if a.out and len(targets) > 1:
        sys.exit("--out takes one target")
    shutil.rmtree(WORK, ignore_errors=True)
    os.makedirs(WORK)
    compiler = None
    for seed in candidates(a):
        compiler = fixed_point(seed)
        if compiler:
            break
    if not compiler:
        sys.exit("no lychee here can build the compiler. Install one (docs/INSTALL.md) and give it with --seed" + ("" if a.download else ", or see --download"))
    for t in targets:
        built = compiler
        if t != HOST:
            built = os.path.join(WORK, "for-" + name(t))
            why = build(compiler, t, built)
            if why:
                sys.exit("cannot build for %s: %s" % (t, why))
        install(built, os.path.abspath(a.out) if a.out else os.path.join(RELEASE, name(t)))
    if not a.keep:
        shutil.rmtree(WORK, ignore_errors=True)


if __name__ == "__main__":
    main()
