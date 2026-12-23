"""Compares the programs of this directory with others that do the same, written in Python.

    python tests/apps/check_apps.py [--seed N] [--cases N] target/release/lychee
"""
import argparse
import os
import subprocess
import sys
import tempfile

import calc_model
import script_model
import search_model

HERE = os.path.dirname(os.path.abspath(__file__))
ENV = {**os.environ, "LYCHEE_HOST": "127.0.0.1"}


def build(lychee, name, d):
    out = os.path.join(d, name + (".exe" if os.name == "nt" else ""))
    r = subprocess.run([lychee, "build", os.path.join(HERE, name + ".lych"), "-o", out], capture_output=True, text=True)
    if r.returncode:
        sys.exit(r.stdout + r.stderr)
    return out


def run(exe, text, *args):
    r = subprocess.run([exe, *args], input=text.encode(), capture_output=True, timeout=60, env=ENV)
    if r.returncode:
        sys.exit(f"exit code {r.returncode}: {r.stderr.decode('utf-8', 'replace')[-800:]}")
    return r.stdout.decode().replace("\r\n", "\n")


def calc(lychee, d, seeds):
    exe, answers = build(lychee, "calc", d), 0
    for seed in seeds:
        lines, want = calc_model.script(seed)
        got = run(exe, "\n".join(lines) + "\n").split("\n")[:-1]
        for (ask, w), g in zip(want, got):
            if not calc_model.same(w, g):
                sys.exit(f"calc, seed {seed}: {ask} DIFFERENT: {g!r}, the model says {w!r}\n" + "\n".join(lines))
        if len(want) != len(got):
            sys.exit(f"calc, seed {seed}: {len(got)} answers DIFFERENT from {len(want)}\n" + "\n".join(lines))
        answers += len(got)
    print(f"calc: {answers} answers the same as those of the model")


def script(lychee, d, seeds):
    exe, lines, stops = build(lychee, "script", d), 0, 0
    for seed in seeds:
        mini, py = script_model.Gen(seed).program()
        want = script_model.expected(py)
        got = run(exe, mini).split("\n")[:-1]
        if got and got[-1].startswith("error: "):
            got[-1] = got[-1].rsplit(" at ", 1)[0]
            stops += 1
        if got != want:
            k = next((k for k, (a, b) in enumerate(zip(got, want)) if a != b), min(len(got), len(want)))
            sys.exit(f"script, seed {seed}: line {k + 1} DIFFERENT: {got[k:k + 1]}, Python says {want[k:k + 1]}\n{mini}")
        lines += len(got)
    print(f"script: {len(seeds)} programs print the same as in Python ({lines} lines, {stops} end with an error)")


def search(lychee, d, seeds):
    exe, answers = build(lychee, "search", d), 0
    for seed in seeds:
        text, want = search_model.case(seed)
        got = run(exe, text, "batch").split("\n")[:-1]
        for (q, w), g in zip(want, got):
            if not search_model.same(g, w):
                sys.exit(f"search, seed {seed}: {q} DIFFERENT: {g!r}, the model says {w[:5]}\n{text}")
        if len(got) != len(want):
            sys.exit(f"search, seed {seed}: {len(got)} answers DIFFERENT from {len(want)}")
        answers += len(got)
    print(f"search: {answers} questions with the same answers as the model")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--cases", type=int, default=100)
    ap.add_argument("lychee")
    a = ap.parse_args()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        for check in (calc, script, search):
            check(os.path.abspath(a.lychee), d, range(a.seed, a.seed + a.cases))


if __name__ == "__main__":
    main()
