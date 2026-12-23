"""The report of replay.py: which recorded errors today's compiler still gives, and their price."""
import collections
import json
import re

from replay import diags, names, steps

# Prices of the model in units of one token written: read new, read from the cache.
NEW, CACHED = 0.4, 0.02


def words(text):
    return len(re.findall(r"\w+|[^\w\s]", text)) if text else 0


def messages(path):
    """For each message of the model: tokens written, read new, read from the cache. The transcript
    has the tokens of reasoning; those of texts and calls are counted and then scaled so that all
    messages together give the total of the session."""
    out, last, total = collections.OrderedDict(), 0, None
    for line in open(path, encoding="utf-8"):
        m = json.loads(line)
        if m.get("subtype") == "thinking_tokens":
            last = m["estimated_tokens"]
        elif m["type"] == "assistant":
            e = out.setdefault(m["message"]["id"], [0, 0, 0, 0])
            u = m["message"]["usage"]
            e[2], e[3] = u["cache_creation_input_tokens"] + u["input_tokens"], u["cache_read_input_tokens"]
            e[0], last = e[0] + last, 0
            for x in m["message"]["content"]:
                e[1] += words(x.get("text", "")) + (words(json.dumps(x["input"], ensure_ascii=False)) + 20 if x["type"] == "tool_use" else 0)
        elif m["type"] == "result":
            u = m["modelUsage"].values()
            total = (sum(x["outputTokens"] for x in u), sum(x.get("thinkingTokens") or 0 for x in u))
    think, text = sum(e[0] for e in out.values()), sum(e[1] for e in out.values())
    a = total[1] / think if total and think else 1
    b = (total[0] - total[1]) / text if total and text else 1
    return {k: (e[0] * a + e[1] * b, e[2], e[3]) for k, e in out.items()}


def price(m):
    return m[0] + NEW * m[1] + CACHED * m[2]


def shape(msg):
    """A message without the names in it, so that the same error of two programs is one kind."""
    return re.sub(r"\d+", "N", re.sub(r"'[^']*'|`[^`]*`", "'..'", msg))


def load(files, answers):
    today = collections.defaultdict(dict)
    for line in open(answers, encoding="utf-8"):
        r = json.loads(line)
        today[r["session"]][r["step"]] = r
    rows = []
    for path in files:
        base, task = names(path)
        ss, ms = steps(path), messages(path)
        order = list(ms)
        calls = [k for k in sorted(today[base]) if "lost" not in today[base][k]]
        for n, k in enumerate(calls):
            r = today[base][k]
            then = sorted(set(diags(ss[k][2])))
            now = sorted({d for c in r["calls"] for d in diags(c["said"])})
            # From this answer to the next call of the compiler, which is written with it.
            a = order.index(ss[k][4])
            b = order.index(ss[calls[n + 1]][4]) if n + 1 < len(calls) else len(order) - 1
            cost = [ms[x] for x in order[a + 1:b + 1]]
            rows.append({"session": base, "task": task, "step": k, "then": then, "now": now, "cost": sum(map(price, cost)), "out": sum(c[0] for c in cost), "rounds": len(cost), "shown": ss[k][2], "out_now": r.get("out", ""), "compiled": bool(r["calls"])})
        total = [sum(x[j] for x in ms.values()) for j in range(3)]
        rows.append({"session": base, "task": task, "total": total, "price": price(total), "rounds": len(ms)})
    return rows


def failing(calls, whole):
    """Tests that failed in the session: what the first of them says today."""
    line = lambda text: (re.findall(r"(?m)^FAIL .*", text.replace("\r", "")) or [""])[0]
    here = lambda said: bool(re.search(r"\.lych:\d+", said))
    rows = [(r, line(r["shown"]), line(r["out_now"])) for r in calls if line(r["shown"]) and r["compiled"]]
    told = lambda rs: f"{len(rs)} ({sum(r['cost'] for r, *_ in rs):,.0f}, {100 * sum(r['cost'] for r, *_ in rs) / whole:.1f}%)"
    print("\nCalls that ended with a failing test, with the price of what followed and its part of all sessions:")
    print(f"- all: {told(rows)}")
    print(f"- without a line then: {told([x for x in rows if not here(x[1])])}; still without one: {told([x for x in rows if not here(x[1]) and x[2] and not here(x[2])])}")
    print(f"- today the test passes or fails for another reason: {told([x for x in rows if re.sub(r', at .*', '', x[2]) != x[1]])}")


def report(files, answers):
    rows = load(files, answers)
    sessions = [r for r in rows if "total" in r]
    calls = [r for r in rows if "total" not in r]
    bad = [r for r in calls if r["then"]]
    whole = sum(s["price"] for s in sessions)
    print(f"{len(sessions)} sessions, {len(calls)} calls of the compiler, {len(bad)} answered with errors, {len({r['session'] for r in bad})} sessions with at least one")
    gone = [r for r in bad if not r["now"] and r["compiled"]]
    odd = [r for r in bad if not r["compiled"]]
    part = [r for r in bad if r["now"] and not set(shape(d[3]) for d in r["then"]) & set(shape(d[3]) for d in r["now"])]
    new = [r for r in calls if r["now"] and not r["then"]]
    print("\n| Answers with errors | Calls | Rounds behind them | Tokens written | Price, in tokens written | Of all sessions |\n|---|---|---|---|---|---|")
    for name, rs in (("all", bad), ("compile today", gone), ("other errors today", part), ("the program could not be checked again", odd), ("refused today, not then", new)):
        print(f"| {name} | {len(rs)} | {sum(r['rounds'] for r in rs)} | {sum(r['out'] for r in rs):,.0f} | {sum(r['cost'] for r in rs):,.0f} | {100 * sum(r['cost'] for r in rs) / whole:.1f}% |")
    failing(calls, whole)
    kinds = collections.defaultdict(lambda: collections.Counter())
    example = {}
    for r in bad:
        left = {(d[0], d[1], d[3]) for d in r["now"]}
        spots = {(d[0], d[1]) for d in r["now"]}
        for d in r["then"]:
            k = d[2] + " " + shape(d[3])
            state = "same" if (d[0], d[1], d[3]) in left and d in r["now"] else "new text" if (d[0], d[1]) in spots else "gone"
            kinds[k][state] += 1
            kinds[k]["price"] += r["cost"] / len(r["then"])
            if state != "gone":
                kinds[k]["left"] += r["cost"] / len(r["then"])
            example.setdefault(k, (r["session"], r["step"], d))
    print("\n| Error | Times | Gone today | Other text today | Same | Price | Price of what remains |\n|---|---|---|---|---|---|---|")
    for k, c in sorted(kinds.items(), key=lambda x: -x[1]["left"]):
        print(f"| {k[:110]} | {c['gone'] + c['new text'] + c['same']} | {c['gone']} | {c['new text']} | {c['same']} | {c['price']:,.0f} | {c['left']:,.0f} |")
    if new:
        print("\nRefused today, not then:")
        for r in new:
            print(f"- {r['session']} {r['step']}: {r['now'][0][0]}:{r['now'][0][1]} {r['now'][0][2]} {r['now'][0][3]}")
