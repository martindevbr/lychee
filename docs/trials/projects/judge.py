"""Hidden checks of the depot tasks.

A finished program gets scripts of commands, and its answers are compared with those of the
reference (reference/TASK, in Python; for `bugs`, the program without the bugs). `new` are
checks of what the task asks for. `regressions` are kinds of commands, such as `report use`,
that answer wrong in scripts that use nothing new, where reference and original program agree.
"""
import os
import random
import re
import subprocess
import sys
import tempfile

import script

HERE = os.path.dirname(os.path.abspath(__file__))
ENV = {**os.environ, "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}
D = script.day


def run(cmd, d, lines, file="data.json"):
    """The answer to each command, found by a command between them that nobody knows."""
    text = "".join(f"{l}\nmark-{i}\n" for i, l in enumerate(lines))
    try:
        p = subprocess.run(cmd + [file], input=text.encode(), capture_output=True, timeout=60, cwd=d, env=ENV)
    except subprocess.TimeoutExpired:
        return ["(time)"] * len(lines)
    out = p.stdout.decode("utf-8", "replace").replace("\r\n", "\n")
    answers, at = [], 0
    for i in range(len(lines)):
        m = re.compile(rf"error: unknown command mark-{i}\n").search(out, at)
        if not m:
            return answers + ["(stopped)"] * (len(lines) - len(answers))
        # The text of a usage line is free; that it is one is not. "One more line at its end" of
        # an invoice was read as before the total and as after it: both are right.
        text = re.sub(r"(?m)^error: usage: .*$", "error: usage", out[at:m.start()])
        answers.append(re.sub(r"(?m)^(total .*)\n(damage(?:: .*)? [0-9.]+)$", r"\2\n\1", text))
        at = m.end()
    return answers


def kind(line):
    w = line.split() or ["(empty)"]
    return " ".join(w[:2]) if w[0] in ("item", "customer", "rental", "report", "export") else w[0]


SHOP = [
    'item add saw "Big saw" rate=20 group=tools deposit=50 units=3', "item add tent Tent rate=33.33 group=camping deposit=10 units=1",
    "item add kayak Kayak rate=45.5 group=water units=2", "customer add Ann", "customer add Bob tier=silver", 'customer add "Zoë Ås" tier=gold email=zoe@x.io',
]


def rented(c, what, start, end, back, extra=""):
    """A rental from booking to return; its number is counted by the caller."""
    return [f"today {D(start)}", f"rent {c} {D(start)} {D(end)} {what}", "pickup {n}", f"today {D(back)}", "return {n}" + extra]


def rentals(*rs):
    return [l.format(n=n) if "{n}" in l else l for n, r in enumerate(rs, 1) for l in rented(*r)]


def damage_checks():
    three = rentals((1, "saw", 0, 1, 1, " damage=30"), (1, "saw:2 tent", 2, 4, 5, ' damage=130.50 reason="bent blade"'), (1, "tent", 6, 6, 6, " damage=4"), (2, "saw", 7, 8, 8, " damage=0"), (2, "kayak", 8, 9, 9, " damage=5.5 reason=paddle"))
    gold = rentals(*[(3, "saw", i, i, i, " damage=1") for i in range(4)])
    return {
        "return with damage": SHOP + three[:5],
        "more than the deposit": SHOP + three[:10],
        "no damage": SHOP + three + ["rental show 4"],
        "payments of kind deposit": SHOP + three + ["statement 1", "statement 2", "export payments", "balance 1", "invoice 1", "invoice 2", "invoice 5", "invoices"],
        "method deposit stays unknown": SHOP + ["pay 1 5 method=deposit", "balance 1"],
        "rental show": SHOP + three + [f"rental show {n}" for n in range(1, 6)],
        "report revenue": SHOP + three + [f"report revenue {D(0)} {D(30)}", f"report revenue {D(8)} {D(8)}", "report month 2026-01"],
        "customer show": SHOP + three + ["customer show 1", "customer show 2", "customer show 3"],
        "export damages": SHOP + ["export damages"] + three + ["export damages", "export invoices"],
        "too much damage": SHOP + three + [f"rent 1 {D(10)} {D(11)} saw", f"rent 2 {D(10)} {D(11)} saw", "customer set 1 tier=gold", f"rent 1 {D(10)} {D(11)} saw", "customer set 1 tier=basic", "customer block 1", f"rent 1 {D(10)} {D(11)} saw", f"quote 1 {D(10)} {D(11)} saw"],
        "gold may": SHOP + gold + [f"rent 3 {D(10)} {D(11)} saw"],
        "bad amount changes nothing": SHOP + rentals((1, "saw", 0, 1, 1, " damage=x"), ) + ["rental show 1", "invoices", "return 1 damage=2", "invoices"],
        "reason alone": SHOP + rentals((1, "saw", 0, 1, 1, " reason=x"), ) + ["rental show 1"],
    }


def bug_checks():
    book = SHOP + [f"rent 1 {D(1)} {D(5)} tent"]
    late = SHOP + [f"rent 1 {D(0)} {D(2)} kayak:2", "pickup 1", f"today {D(4)}"]
    more = lambda c, end, to, back: SHOP + ["item add boat Boat rate=130", f"rent {c} {D(0)} {D(end)} saw:2 boat", "pickup 1", f"extend 1 {D(to)}", "rental show 1", f"today {D(back)}", "return 1"]
    return {
        "same day twice": book + [f"rent 2 {D(5)} {D(6)} tent", f"free tent {D(5)} {D(5)}", f"calendar tent {D(0)} 8"],
        "day after is free": book + [f"rent 2 {D(6)} {D(6)} tent"],
        "one day": SHOP + [f"rent 1 {D(1)} {D(1)} tent", f"rent 2 {D(1)} {D(1)} tent", f"calendar tent {D(1)} 1"],
        "late can extend": late + [f"extend 1 {D(6)}", "rental show 1", f"free kayak {D(4)} {D(7)}"],
        "late cannot when booked": late[:-2] + ["pickup 1", f"rent 2 {D(5)} {D(6)} kayak", f"today {D(4)}", f"extend 1 {D(6)}", f"extend 1 {D(4)}"],
        "extend over a week": more(1, 4, 9, 9), "extend into the large discount": more(2, 3, 12, 12), "extend a little": more(3, 1, 2, 2), "extend with free days": more(1, 5, 6, 8),
    }


def currency_checks():
    shop = SHOP + ["item add van Van rate=300 group=cars deposit=100 units=2 currency=USD", "item add bike Bike rate=7.77 group=cars deposit=5 units=9 currency=GBP"]
    three = rentals((3, "van:2 saw bike", 0, 2, 4), (1, "van", 5, 5, 5), (2, "bike:3 kayak", 6, 13, 13))
    pay = ["pay 3 10", "pay 3 100.5 currency=USD method=card note=part", "pay 3 9999 currency=USD", "pay 1 300 currency=USD"]
    return {
        "items": shop + ["item show van", "item show saw", "item list", "item set saw currency=SEK", "item show saw", "item set saw currency=usd", "item add x X rate=1 currency=EURO", "item show saw"],
        "quote": shop + [f"quote {c} {D(1)} {D(3)} saw van:2 bike" for c in (1, 2, 3)] + [f"quote 1 {D(1)} {D(2)} van"],
        "discount for each currency": shop + [f"quote {c} {D(1)} {D(5)} {w}" for c in (1, 3) for w in ("van", "van saw:3", "van:2 kayak:2 bike:2")],
        "rate of the booking": shop + [f"rent 1 {D(0)} {D(1)} van", "item set van currency=EUR rate=1", "rental show 1", f"extend 1 {D(2)}"],
        "deposits": shop + [f"rent 1 {D(0)} {D(3)} saw van:2 bike", f"rent 2 {D(0)} {D(3)} bike:2", "pickup 1", "pickup 2", "report deposits", "return 1", "report deposits"],
        "invoices": shop + three + ["invoice 1", "invoice 2", "invoice 3", "invoices", "export invoices", "export rentals"],
        "late fees": shop + three[:4] + ["report overdue", f"today {D(6)}", "report overdue", "return 1"],
        "payments": shop + three + ["balance 1", "balance 3"] + pay + ["invoice 1", "invoice 2", "invoices status=paid", "invoices status=open", "balance 1", "balance 3", "pay 1 5 currency=x", "export payments"],
        "statement": shop + three + pay[:2] + ["statement 3", "statement 1"],
        "overdue": shop + three + pay[:1] + [f"today {D(40)}", "report overdue", "invoices"],
        "reports": shop + three + [f"report revenue {D(0)} {D(30)}", f"report revenue {D(5)} {D(5)}", "report customers", "report customers 1", "report month 2026-01", "export customers"],
        "export and import": shop + ["export items", "import new.csv", "export items", "import old.csv", "export items", "import bad.csv", "item list"],
    }


def season_checks():
    s = ["season add summer 2026-01-10 2026-01-20 20", "season add quiet 2026-01-02 2026-01-05 -15"]
    q = lambda *ds: [f"quote {c} {D(a)} {D(b)} {w}" for a, b in ds for c, w in ((1, "tent"), (3, "saw:2 kayak"))]
    return {
        "commands": SHOP + s + ["season list", "season drop quiet", "season drop quiet", "season list", "season drop summer", "season list"],
        "errors": SHOP + s + ["season add summer 2026-03-01 2026-03-02 5", "season add x 2026-01-05 2026-01-12 5", "season add x 2026-02-05 2026-02-01 5", "season add x 2026-02-01 2026-02-02 501", "season add x 2026-02-01 2026-02-02 -91", "season add x 2026-02-01 2026-02-02 a", "season add y 2026-01-06 2026-01-09 500", "season add z 2026-01-21 2026-01-21 -90", "season list"],
        "days": SHOP + s + q((1, 1), (1, 3), (8, 10), (9, 9)),
        "weeks": SHOP + s + q((0, 6), (4, 10), (3, 16), (7, 12), (8, 14), (15, 27)),
        "no season, old prices": SHOP + q((0, 6), (4, 10), (0, 5), (3, 16)),
        "rounding": SHOP + ["item add nail Nail rate=0.05 units=9", "season add a 2026-01-01 2026-01-09 10", "season add b 2026-01-10 2026-01-19 -50"] + [f"quote 1 {D(d)} {D(d + n)} nail:{u}" for d in (1, 8, 9) for n in (0, 2) for u in (1, 3)],
        "rent and show": SHOP + s + [f"rent 2 {D(7)} {D(11)} saw tent", "rental show 1", "season drop summer", "rental show 1"],
        "extend": SHOP + s + [f"rent 3 {D(6)} {D(9)} saw:2", "pickup 1", f"extend 1 {D(12)}", f"extend 1 {D(22)}"],
        "late fee": SHOP + s + rentals((1, "kayak saw", 7, 8, 11)) + ["season drop summer", "invoice 1", "report month 2026-01"],
        "late fee so far": SHOP + s + rentals((2, "saw", 7, 8, 11))[:4] + ["report overdue", f"today {D(21)}", "report overdue", "return 1"],
        "invoice stays": SHOP + s + rentals((3, "kayak", 7, 12, 12)) + ["season add z 2026-01-21 2026-01-22 5", "season drop summer", "invoice 1", "rental show 1", "balance 3"],
    }


CHECKS = {"damage": damage_checks, "bugs": bug_checks, "currency": currency_checks, "seasons": season_checks}
HEAD = "code,name,group,rate,deposit,units"
FILES = {"new.csv": HEAD + ",currency\nvan,Van,cars,250,0,1,CHF\nrope,Rope,tools,1.5,0,20,EUR\n", "old.csv": HEAD + "\nrope,Rope 2,tools,1.5,0,20\n", "bad.csv": HEAD + ",currency\nvan,Van,cars,250,0,1,chf\n"}
# Commands whose answer a task changes on purpose, also without anything new in the script.
CHANGED = {"currency": ["export items"]}


def folder():
    d = tempfile.mkdtemp(prefix="depot-judge-")
    for name, text in FILES.items():
        with open(os.path.join(d, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    return d


def judge(task, cmd, old_cmd):
    """`cmd` runs the finished program, `old_cmd` the one the session started from without
    planted bugs, in the same language: it writes the data file that must still load."""
    base = [sys.executable, os.path.join(HERE, "depot", "python", "main.py")]
    ref = base if task == "bugs" else [sys.executable, os.path.join(HERE, "reference", task, "main.py")]
    new = []
    for name, lines in CHECKS[task]().items():
        if run(cmd, folder(), lines) != run(ref, folder(), lines):
            new.append(name)
    kinds, broken = set(), set()
    for seed in range(1000, 1024):
        lines = script.script(seed).splitlines()
        lines = [l for l in lines if kind(l) not in CHANGED.get(task, [])]
        want = run(base, folder(), lines)
        if want != run(ref, folder(), lines):
            raise AssertionError(f"reference of {task} differs from the original program in script {seed}")
        for l, a, b in zip(lines, want, run(cmd, folder(), lines)):
            kinds.add(kind(l))
            if a != b:
                broken.add(kind(l))
    # A file written before the change, read after it.
    lines = [l for l in script.script(2000, 120).splitlines() if kind(l) not in CHANGED.get(task, [])]
    d = folder()
    run(old_cmd, d, lines[:80])
    e = folder()
    run(base, e, lines[:80])
    if run(cmd, d, lines[80:]) != run(base, e, lines[80:]):
        broken.add("(old data file)")
    return {"missing": new, "of_new": len(CHECKS[task]()), "regressions": sorted(broken), "of_old": len(kinds) + 1}


if __name__ == "__main__":
    # The references against themselves, which also checks them against the original program.
    for t in CHECKS:
        c = [sys.executable, os.path.join(HERE, "depot", "python", "main.py")] if t == "bugs" else [sys.executable, os.path.join(HERE, "reference", t, "main.py")]
        old = [sys.executable, os.path.join(HERE, "depot", "python", "main.py")]
        print(t, judge(t, c, old), "original program:", judge(t, old, old)["missing"])
