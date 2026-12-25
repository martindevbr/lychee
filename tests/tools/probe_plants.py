#!/usr/bin/env python3
"""How many planted mistakes `lychee probe` finds, and how fast.

    python tests/tools/probe_plants.py                 all, 10 seconds each, steered and with random values alone
    python tests/tools/probe_plants.py --only csv      those with this text in the name of their file
    python tests/tools/probe_plants.py --seconds 3 --ways steered
    python tests/tools/probe_plants.py --fresh 20      20 made by a program in files that have none here

The rules of the probe were made with some of the 40 in view; those of --fresh nobody has looked at.

Each mistake is one that people and models make: a bound that is one off, a test left out, a step
forgotten. It is put into a copy of the file, and the probe gets the file, not the function. Found is one
whose test, as it was printed, fails with the mistake and passes without it. The last ones only give wrong results, which nothing
in the program says: the probe is not expected to find those, and they count all the same.
"""
import argparse
import json
import os
import random
import re
import shutil
import subprocess
import sys
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
EXE = os.path.join(ROOT, "target", "release", "lychee" + (".exe" if os.name == "nt" else ""))

# file, text, text with the mistake
PLANTS = [
    ("std/encoding", "	if n % 2 != 0 { fail \"hex: odd length ${n}\" }\n", ""),
    ("std/encoding", "		if lo == 255 { fail \"hex: bad character at position ${i + 1}\" }\n", ""),
    ("std/encoding", "	while i + 2 < n {\n		v := (data[i] << 16)", "	while i + 3 < n {\n		v := (data[i] << 16)"),
    ("std/encoding", "		if s[n - 2] == '=' { body = n - 2 }\n", ""),
    ("std/encoding", "(i + n > len(s) || ", "(i + n > len(s) + 1 || "),
    ("std/url", "if c == '%' && i + 2 < n &&", "if c == '%' && i + 1 < n &&"),
    ("std/url", "	if colon == 0 { fail __url_err(0, \"empty scheme\") }\n", ""),
    ("std/url", "			if len(port_text) > 5 { fail __url_err(port_pos, \"invalid port\") }\n", ""),
    ("std/url", "if rest_at + 1 < end && s[rest_at] == '/'", "if s[rest_at] == '/'"),
    ("std/url", "		if u.port != 0 { out = push(out, \":${u.port}\") }\n", "		if u.port > 80 { out = push(out, \":${u.port}\") }\n"),
    ("std/csv", "					if i >= n { fail __csv_fail(line, \"unterminated quote\") }\n", ""),
    ("std/csv", "if c == ',' || c == '\"' || c == 10 || c == 13", "if c == ',' || c == 10 || c == 13"),
    ("std/csv", "					if c == '\"' { append(out, '\"') }\n", ""),
    ("std/csv", "if i < n && text[i] == ',' {\n				i += 1", "if text[i] == ',' {\n				i += 1"),
    ("std/deque", "	h := (len(from) + 1) / 2", "	h := len(from) / 2"),
    ("std/deque", "	if i < n { return d.front[n - 1 - i] }", "	if i <= n { return d.front[n - 1 - i] }"),
    ("std/heap", "		if c + 1 < n && h.keys", "		if c + 1 <= n && h.keys"),
    ("std/time_text", "			if at >= len(s) || s[at] != '-' { fail bad }\n			at += 1\n		}\n		day := __time_digits(s, at, 1)", "			if s[at] != '-' { fail bad }\n			at += 1\n		}\n		day := __time_digits(s, at, 1)"),
    ("std/time_text", "	if len(s) < at + 3 || (s[at]", "	if (s[at]"),
    ("std/time_text", "	if len(w) != 5 || !is_digits(w[0])", "	if !is_digits(w[0])"),
    ("std/time_text", "		if at == from { fail bad }\n		for i in at - from..3 { ms *= 10 }", "		for i in 0..3 { ms *= 10 }"),
    ("std/decimal", "		if at < len(s) && (s[at] == '-' || s[at] == '+') {", "		if s[at] == '-' || s[at] == '+' {"),
    ("std/decimal", "	if len(s) <= places { s = repeat(\"0\", places + 1 - len(s)) + s }", "	if len(s) < places { s = repeat(\"0\", places - len(s)) + s }"),
    ("std/decimal", "		places = at - start\n", "		places = at - start + 1\n"),
    ("tests/apps/sheet/values.lych", "	if t == \"\" || !(is_digit", "	if !(is_digit"),
    ("tests/apps/sheet/values.lych", "	if s == \"\" { return Empty }\n", ""),
    ("tests/apps/sheet/values.lych", "	while s[n - 1] == '0' { n -= 1 }", "	while s[n] == '0' { n -= 1 }"),
    ("tests/apps/sheet/formula.lych", "	while p.at < len(s) && is_space(s[p.at]) { p.at += 1 }", "	while is_space(s[p.at]) { p.at += 1 }"),
    ("tests/apps/sheet/formula.lych", "			if p.at >= len(s) { fail \"text without its closing quote\" }\n", ""),
    ("tests/apps/sheet/formula.lych", "	if !is_digits(s[i..]) || s[i] == '0'", "	if s[i] == '0'"),
    ("tests/apps/sheet/formula.lych", "		if p.at == start { fail \"unexpected #\" }\n", ""),
    ("tests/apps/find/index.lych", "inside := i < len(s) && (", "inside := ("),
    ("tests/apps/find/index.lych", "		if s.at >= len(s.data) || shift > 42", "		if shift > 42"),
    ("tests/apps/find/index.lych", "		if same > len(last) { fail \"the index is damaged\" }\n", ""),
    ("examples/measurements.lych", "		if len(r) != len(rows[0]) { fail", "		if len(r) > len(rows[0]) { fail"),
    ("docs/problems/08_knapsack.lych", "		for c in w..capacity + 1 {", "		for c in w..capacity + 2 {"),
    ("docs/problems/05_binary_search.lych", "else { lo = mid + 1 }", "else { lo = mid }"),
    ("docs/problems/06_sorting.lych", "		if i > 0 && s == scores[i - 1]", "		if s == scores[i - 1]"),
    # Wrong results only.
    ("docs/problems/06_sorting.lych", "else { append(out, i + 1) }", "else { append(out, i) }"),
    ("examples/shapes.lych", "			p := (a + b + c) / 2", "			p := (a + b + c) / 3"),
]


FRESH = ["std/template", "std/regex_parse", "std/compress_inflate", "std/big_div", "std/stats", "std/time_zone", "std/json", "std/xlsx", "tests/apps/find/query.lych", "tests/apps/sheet/functions.lych", "tests/apps/mini/syntax.lych", "tests/apps/mini/natives.lych"]


def fresh(count, seed):
    """Mistakes made by chance: a line that leaves early is gone, or a bound is one off."""
    draw = random.Random(seed)
    made = []
    while len(made) < count:
        name = draw.choice(FRESH)
        lines = open(os.path.join(ROOT, name + (".lych" if name.startswith("std/") else "")), encoding="utf-8", newline="").read().split("\ntest \"")[0].split("\n")
        k = draw.randrange(1, len(lines) - 1)
        line = lines[k]
        ways = []
        if re.match(r"\s+if [^{]*\{ (fail|return|break|continue)\b[^{}]*\}$", line):
            ways.append(None)
        for a, b in ((" < len(", " <= len("), (" >= len(", " > len("), (" + 1", ""), (" - 1", ""), (" > 0", " >= 0"), (" && ", " || "), (" >= ", " > "), (" <= ", " < ")):
            if a in line and not line.strip().startswith("//"):
                ways.append(line.replace(a, b, 1))
        if not ways:
            continue
        new = draw.choice(ways)
        old = "\n".join(lines[k - 1:k + 2])
        text = "\n".join(lines)
        if text.count(old) == 1:
            made.append((name, old, "\n".join([lines[k - 1]] + ([] if new is None else [new]) + [lines[k + 1]])))
    return made


# With --all a stop that is not shown without it ends with the reason.
DOUBT = r" \((?:only|the|its|an?|none) [^()]*\)$"
FLAGS = {"creationflags": subprocess.BELOW_NORMAL_PRIORITY_CLASS} if os.name == "nt" else {}


def lychee(words, env, seconds):
    """The exit code and what was printed; None when it took too long."""
    p = subprocess.Popen([EXE, *words], cwd=ROOT, env=dict(os.environ, LYCHEE_HOST="127.0.0.1", **env), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace", **FLAGS)
    try:
        out, _ = p.communicate(timeout=seconds)
        return p.returncode, out
    except subprocess.TimeoutExpired:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
        p.kill()
        p.communicate()
        return None, ""


def probe(path, seconds, plain, env):
    """The stops as (first line, test block, whether it is shown without --all), and the time."""
    t0 = time.time()
    if plain:
        env = dict(env, LYCHEE_PROBE_PLAIN="1")
    _, out = lychee(["probe", "--all", "--for", str(seconds), path], env, seconds * 6 + 60)
    took = time.time() - t0
    stops = re.findall(r"^(\S+:\d+ [^\n]*)\n\n(test \".*?\n}\n)", out, re.M | re.S)
    return [(line, test, not re.search(DOUBT, line)) for line, test in stops], took, out


def put(path, text):
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--only", default="")
    a.add_argument("--seconds", type=int, default=10)
    a.add_argument("--ways", default="steered,random")
    a.add_argument("--fresh", type=int, default=0)
    a.add_argument("--seed", type=int, default=1)
    a.add_argument("--show", action="store_true")
    o = a.parse_args()
    work = os.path.join(ROOT, "target", "probe_plants")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    ways = o.ways.split(",")
    found = dict((w, 0) for w in ways)
    hidden = dict((w, 0) for w in ways)
    spent = dict((w, 0.0) for w in ways)
    count = 0
    for k, (name, old, new) in enumerate(fresh(o.fresh, o.seed) if o.fresh else PLANTS):
        if o.only not in name:
            continue
        count += 1
        library = name.startswith("std/")
        source = os.path.join(ROOT, name + (".lych" if library else ""))
        text = open(source, encoding="utf-8", newline="").read()
        if text.count(old) != 1:
            sys.exit(f"{name}: the text of mistake {k} stands {text.count(old)} times: {old!r}")
        copy = os.path.join(work, str(k))
        if library:
            shutil.copytree(os.path.join(ROOT, "std"), copy)
            target = os.path.join(copy, os.path.basename(source))
            path, std = "std/" + os.path.basename(name).split("_")[0], copy
        else:
            shutil.copytree(os.path.dirname(source), copy, ignore=shutil.ignore_patterns("*.py", "board", "browser", "public"))
            target = os.path.join(copy, os.path.basename(source))
            path, std = target, None
        after = text.replace(old, new)
        put(target, after)
        checked = os.path.join(work, f"check{k}.lych") if library else target
        env = {"LYCHEE_STD": std} if library else {}

        def tells(test):
            """The test passes without the mistake and fails with it."""
            for body, right in ((text, True), (after, False)):
                put(target, body)
                if library:
                    put(checked, f'import "{path}"\n\n{test}')
                else:
                    put(target, body + "\n" + test)
                name = json.loads(re.match(r'test (".*?[^\\]")', test).group(1).replace("\\$", "$"))
                code, _ = lychee(["test", checked, "--only", name], env, 10)
                put(target, after)
                if (code == 0) != right:
                    return False
            return True

        row = []
        for w in ways:
            stops, took, out = probe(path, o.seconds, w == "random", env)
            if o.show:
                print(out)
            spent[w] += took
            news = [s for s in stops if s[2] and tells(s[1])]
            held = [] if news else [s for s in stops if not s[2] and "only with very large" not in s[0] and tells(s[1])]
            found[w] += bool(news)
            hidden[w] += bool(held)
            row.append(f"{w}: {'found' if news else 'only with --all' if held else 'missed'} {took:.0f} s")
            if news or held:
                row.append((news or held)[0][0].replace(copy.replace("\\", "/"), "")[:120])
            elif " stops" not in out:
                row.append("NO RESULT " + out.strip()[:200])
        if o.fresh:
            row.append(repr(old.split("\n")[1].strip()[:70]))
        print(f"{k:2} {name}: {'; '.join(row)}", flush=True)
        shutil.rmtree(copy, ignore_errors=True)
    for w in ways:
        print(f"{w}: {found[w]} of {count} found, {hidden[w]} more only with --all, {spent[w]:.0f} s, {found[w] / max(spent[w], 1) * 60:.1f} a minute")


if __name__ == "__main__":
    main()
