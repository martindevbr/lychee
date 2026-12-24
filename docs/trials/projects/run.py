"""Sessions that change an existing program of about 1,200 lines, in Lychee and in Python.

    python docs/trials/projects/run.py --reps 3 [--model haiku] [--tasks damage,bugs] [--langs lychee,python,skill]

`depot` has the program twice, with the same files, functions, commands, README and tests. A
session gets a copy, one of the tasks of tasks.py, and the same words in both languages but for
the name of the language and its commands. `skill` is Lychee with SKILLS/lychee in the prompt.
The hidden checks of judge.py then look at what is new and at what must not have changed. The
rows have the fields of docs/trials/sessions/run.py, so its table.py reads them.
"""
import argparse
import concurrent.futures
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(1, os.path.join(HERE, "..", "sessions"))
import importlib.util

spec = importlib.util.spec_from_file_location("sessions_run", os.path.join(HERE, "..", "sessions", "run.py"))
sessions = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sessions)
import judge
import tasks

LYCHEE = sessions.LYCHEE
SEEN = "a small compiled language that you have not seen before: run `lychee spec` first and read it."
LANGS = {
    "lychee": "The program is written in Lychee, " + SEEN + " `lychee run main.lych [FILE]` runs the program, `lychee test main.lych` its tests, and `lychee summary FILE` prints the types and signatures of a file without the bodies.",
    "python": "The program is written in Python 3 with the standard library. `python main.py [FILE]` runs the program and `python -m pytest -q` its tests.",
}


def words(lang, work):
    if lang != "skill":
        return LANGS[lang]
    shutil.copytree(sessions.SKILL_DIR, os.path.join(work, "skills", "lychee"))
    with open(os.path.join(sessions.SKILL_DIR, "SKILL.md"), encoding="utf-8") as f:
        text = f.read().split("---\n", 2)[2].strip()
    return LANGS["lychee"].replace(", " + SEEN, ".") + "\n\nThis skill applies; its files are in skills/lychee.\n\n<skill name=\"lychee\">\n" + text + "\n</skill>"


def build(source, exe):
    return subprocess.run([LYCHEE, "build", source, "-o", exe], capture_output=True).returncode == 0


def session(lang, task, rep, model, setup, keep):
    d = tempfile.mkdtemp(prefix=f"trial-{lang}-{task}-")
    tools, work = os.path.join(d, "bin"), os.path.join(d, "work")
    os.mkdir(tools)
    shutil.copy(LYCHEE, os.path.join(tools, "lychee" + sessions.EXE))
    base = "python" if lang == "python" else "lychee"
    shutil.copytree(os.path.join(HERE, "depot", base), work, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
    if task == "bugs":
        for name, right, wrong in tasks.BUGS[base]:
            path = os.path.join(work, name)
            with open(path, encoding="utf-8") as f:
                text = f.read()
            assert text.count(right) == 1, (name, right)
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(text.replace(right, wrong))
    prompt = tasks.TASKS[task] + "\n\n" + tasks.COMMON.strip() + "\n\n" + words(lang, work)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "LYCHEE", "ZAPHEXOR"))}
    env.update(LYCHEE_HOST="127.0.0.1", PATH=tools + os.pathsep + env["PATH"], PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", PYTEST_ADDOPTS="-p no:cacheprovider")
    cmd = [shutil.which("claude"), "-p", prompt, "--model", model, "--system-prompt", sessions.SYSTEM.replace("{dir}", work.replace(os.sep, "/")), "--setting-sources", "project", "--strict-mcp-config", "--disable-slash-commands",
           "--tools", "Bash,Read,Write,Edit", "--allowedTools", "Bash,Read,Write,Edit",
           "--disallowedTools", "Bash(taskkill *),Bash(pkill *),Bash(killall *),Bash(*Stop-Process*),Bash(*taskkill*),Bash(*pkill*),Bash(*killall*)", "--no-session-persistence", "--output-format", "stream-json", "--verbose"]
    row = {"setup": setup, "lang": lang, "task": task, "rep": rep, "model": model, "lychee": subprocess.run([LYCHEE, "version"], capture_output=True, text=True).stdout.split()[-1]}
    t0 = time.time()
    try:
        p = sessions.run_all(cmd, work, env, 1800)
    except subprocess.TimeoutExpired:
        return {**row, "error": "time"}
    if keep:
        raw = os.path.join(sessions.ROOT, "target", "projects")
        os.makedirs(raw, exist_ok=True)
        name = "-".join(x for x in (setup, model, lang, task, str(rep)) if x)
        with open(os.path.join(raw, name + ".jsonl"), "wb") as f:
            f.write(p.stdout)
        shutil.copytree(work, os.path.join(raw, name), dirs_exist_ok=True, ignore=shutil.ignore_patterns("skills", "__pycache__"))
    calls = failed = 0
    end = None
    for line in p.stdout.decode("utf-8", "replace").splitlines():
        try:
            m = json.loads(line)
        except ValueError:
            continue
        content = m["message"].get("content") if isinstance(m.get("message"), dict) else None
        for c in content if isinstance(content, list) else []:
            calls += c.get("type") == "tool_use"
            failed += c.get("type") == "tool_result" and bool(c.get("is_error"))
        if m.get("type") == "result":
            end = m
    if not end:
        return {**row, "error": (p.stderr or p.stdout).decode("utf-8", "replace")[-300:]}
    u = lambda k: sum(m.get(k) or 0 for m in end["modelUsage"].values())
    row.update(turns=end["num_turns"], calls=calls, failed_calls=failed, seconds=round(time.time() - t0), out=u("outputTokens"), think=u("thinkingTokens"), new=u("inputTokens") + u("cacheCreationInputTokens"), cached=u("cacheReadInputTokens"), usd=round(end["total_cost_usd"], 5), result=end.get("subtype"))
    row["errors"] = sessions.tries.errors(p.stdout.decode("utf-8", "replace"))
    old = [sys.executable, os.path.join(HERE, "depot", "python", "main.py")]
    if base == "lychee":
        exe, before = os.path.join(d, "main" + sessions.EXE), os.path.join(d, "before" + sessions.EXE)
        build(os.path.join(HERE, "depot", "lychee", "main.lych"), before)
        built = build(os.path.join(work, "main.lych"), exe)
        own = subprocess.run([LYCHEE, "test", "main.lych"], cwd=work, capture_output=True, timeout=300).returncode == 0
        verdict = judge.judge(task, [exe], [before]) if built else None
    else:
        own = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"], cwd=work, capture_output=True, timeout=300, env=env).returncode == 0
        verdict = judge.judge(task, [sys.executable, os.path.join(work, "main.py")], old)
    if verdict:
        row.update(verdict, own_tests=own, bad=verdict["missing"] + ["old: " + x for x in verdict["regressions"]])
    else:
        row.update(own_tests=False, bad=["does not compile"])
    shutil.rmtree(d, ignore_errors=True)
    return row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=1)
    ap.add_argument("--first", type=int, default=1, help="number of the first repetition")
    ap.add_argument("--model", default="haiku")
    ap.add_argument("--tasks", default=",".join(tasks.TASKS))
    ap.add_argument("--langs", default="lychee,python")
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--out", default=os.path.join(HERE, "results.jsonl"))
    ap.add_argument("--setup", default="", help="a name for what is being tried, kept in every row")
    ap.add_argument("--keep", action="store_true", help="leave transcripts and finished programs in target/projects")
    a = ap.parse_args()
    jobs = [(l, t, r, a.model, a.setup, a.keep) for r in range(a.first, a.first + a.reps) for t in a.tasks.split(",") for l in a.langs.split(",")]
    with concurrent.futures.ThreadPoolExecutor(a.jobs) as ex, open(a.out, "a", encoding="utf-8", newline="\n") as f:
        for row in ex.map(lambda j: session(*j), jobs):
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            f.flush()
            print(json.dumps(row, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
