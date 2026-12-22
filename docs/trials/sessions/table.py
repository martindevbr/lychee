"""Summary of results.jsonl: python docs/trials/sessions/table.py [file ...]"""
import json
import os
import statistics as st
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    files = sys.argv[1:] or [os.path.join(HERE, "results.jsonl")]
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
    # Averages over the tasks, so that a task with more sessions does not weigh more.
    cost = {l: m([m([r["usd"] for r in rows if r["lang"] == l and r["task"] == t]) for t in tasks]) for l in langs}
    base = m([m([r["usd"] for r in rows if r["lang"].startswith("python") and r["task"] == t]) for t in tasks])
    if base:
        print("\nCost against Python, every task weighing the same: " + ", ".join(f"{l} {c / base:.2f}" for l, c in cost.items()))
    for r in rows:
        if r["bad"]:
            print(f"{r['lang']} {r['task']} {r['rep']}: {r['bad']}")
    if bad:
        print(len(bad), "sessions did not finish:", [r.get("error", "")[:60] for r in bad])


main()
