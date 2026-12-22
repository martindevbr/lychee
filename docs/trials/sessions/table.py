"""Summary of results.jsonl: python docs/trials/sessions/table.py [file ...]"""
import json
import os
import random
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    # --by out compares tokens written instead of the price.
    by_what = "out" if "--by" in sys.argv and sys.argv.pop(sys.argv.index("--by") + 1) == "out" else "usd"
    files = [a for a in sys.argv[1:] if a != "--by"] or [os.path.join(HERE, "results.jsonl")]
    rows = [json.loads(l) for f in files for l in open(f, encoding="utf-8")]
    bad = [r for r in rows if "usd" not in r]
    rows = [r for r in rows if "usd" in r]
    m = lambda xs: st.mean(xs) if xs else 0
    print("| Task | Language | Sessions | Pass every hidden test | Cost, US cents | Tokens written | Tokens read, new | from cache | Tool calls | Program tokens |\n|---|---|---|---|---|---|---|---|---|---|")
    for r in rows:
        if r.get("setup"):
            r["lang"] += " (" + r["setup"] + ")"
    tasks = sorted({r["task"] for r in rows})
    langs = sorted({r["lang"] for r in rows})
    for t in tasks + [None]:
        for l in langs:
            x = [r for r in rows if r["lang"] == l and t in (None, r["task"])]
            if x:
                print(f"| {t or '**all**'} | {l} | {len(x)} | {sum(not r['bad'] for r in x)} | {100 * m([r['usd'] for r in x]):.2f} | {m([r['out'] for r in x]):,.0f} | {m([r['new'] for r in x]):,.0f} | {m([r['cached'] for r in x]):,.0f} | {m([r['calls'] for r in x]):.1f} | {m([r.get('program', 0) for r in x]):,.0f} |")
    # Averages over the tasks, so that a task with more sessions does not weigh more. The interval
    # is where 90 in 100 resamplings of the sessions of each task fall: how far chance alone goes.
    rng = random.Random(1)
    by = {(l, t): [r[by_what] for r in rows if r["lang"] == l and r["task"] == t] for l in langs for t in tasks}
    base = next((l for l in langs if l.startswith("python")), None)
    print("\n" + ("Cost" if by_what == "usd" else "Tokens written") + " against Python, over the tasks both have, every task weighing the same:")
    for l in langs if base else []:
        both = [t for t in tasks if by[l, t] and by[base, t]]
        cost = lambda x, pick: m([m(pick(by[x, t])) for t in both])
        again = lambda x: rng.choices(x, k=len(x))
        some = sorted(cost(l, again) / cost(base, again) for _ in range(4000)) if l != base else [1] * 4000
        print(f"- {l}: {cost(l, list) / cost(base, list):.2f} ({some[200]:.2f} to {some[3799]:.2f}), {len(both)} tasks; by task " + ", ".join(f"{t} {m(by[l, t]) / m(by[base, t]):.2f}" for t in both))
    for r in rows:
        if r["bad"]:
            print(f"{r['lang']} {r['task']} {r['rep']}: {r['bad']}")
    if bad:
        print(len(bad), "sessions did not finish:", [r.get("error", "")[:60] for r in bad])


main()
