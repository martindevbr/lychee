"""Random command scripts for the depot programs: mostly sensible commands, some wrong."""
import datetime
import random

ITEMS = ["saw", "drill", "tent", "kayak", "stove"]
DAY0 = datetime.date(2026, 1, 1)


def day(n):
    return (DAY0 + datetime.timedelta(n)).isoformat()


def script(seed, lines=70, exports=True):
    r = random.Random(seed)
    now = 0
    out = []
    for k, c in enumerate(ITEMS):
        out.append(f'item add {c} "{c.title()} {r.choice(["big", "small", "Größe"])}" rate={r.randint(100, 9000) / 100:.2f} group={["tools", "tools", "camping", "water", "camping"][k]} deposit={r.randint(0, 90)} units={r.randint(1, 4)}')
    for n in ("Ann", "Bob", "Zoë Ås", "Dee"):
        out.append(f'customer add "{n}" tier={r.choice(["basic", "silver", "gold"])}' + (f" email={n[:3].lower()}@x.io" if r.random() < .6 else ""))
    rentals = 0
    kinds = ["rent"] * 9 + ["pickup"] * 8 + ["return"] * 7 + ["today"] * 8 + ["extend"] * 3 + ["cancel", "pay", "pay", "pay", "pay", "free", "calendar", "quote", "rshow", "rlist", "invoice", "invoices", "balance", "statement", "revenue", "use", "best", "overdue", "deposits", "month", "find", "ishow", "ilist", "iset", "cset", "clist", "cshow", "block", "bad"] + (["export"] * 2 if exports else [])
    for _ in range(lines):
        k = r.choice(kinds)
        c = r.randint(1, 4)
        i = r.choice(ITEMS)
        rid = r.randint(max(1, rentals - 5), max(1, rentals))
        a = now + r.randint(0, 4)
        b = a + r.choice([0, 1, 2, 3, 6, 7, 9, 16])
        p = max(0, now - r.randint(0, 40))
        if k in ("rent", "quote"):
            what = " ".join(f"{x}:{r.randint(1, 3)}" if r.random() < .6 else x for x in r.sample(ITEMS, r.randint(1, 3)))
            out.append(f"{k} {c} {day(a)} {day(b)} {what}")
            rentals += k == "rent"
        elif k in ("pickup", "return", "cancel"):
            out.append(f"{k} {rid}")
        elif k == "today":
            now += r.choice([0, 1, 1, 2, 3, 5, 12])
            out.append(f"today {day(now)}")
        elif k == "extend":
            out.append(f"extend {rid} {day(b)}")
        elif k == "pay":
            out.append(f"pay {c} {r.randint(1, 30000) / 100:.2f}" + r.choice(["", " method=card", ' method=transfer note="part, one"', " method=gold"]))
        elif k == "free":
            out.append(f"free {i} {day(a)} {day(b)}")
        elif k == "calendar":
            out.append(f"calendar {i} {day(p)} {r.randint(1, 12)}")
        elif k == "rshow":
            out.append(f"rental show {rid}")
        elif k == "rlist":
            out.append("rental list" + r.choice(["", " state=out", " state=returned", f" customer={c}", f" item={i} state=booked"]))
        elif k == "invoice":
            out.append(f"invoice {r.randint(1, 4)}")
        elif k == "invoices":
            out.append("invoices" + r.choice(["", " status=open", " status=paid", f" customer={c}"]))
        elif k in ("balance", "statement"):
            out.append(f"{k} {c}")
        elif k in ("revenue", "use"):
            out.append(f"report {k} {day(p)} {day(now + r.randint(0, 9))}")
        elif k == "best":
            out.append("report customers" + r.choice(["", " 2"]))
        elif k in ("overdue", "deposits"):
            out.append(f"report {k}")
        elif k == "month":
            out.append(f"report month {day(p)[:7]}")
        elif k == "find":
            out.append("find " + r.choice(["o", "BIG", "tools sa", "@x.io", "zoë", "nope"]))
        elif k == "ishow":
            out.append(f"item show {i}")
        elif k == "ilist":
            out.append("item list" + r.choice(["", " group=tools"]))
        elif k == "iset":
            out.append(f"item set {i} " + r.choice(["rate=12.5", "units=3", "deposit=20", 'name="New, name"', "rate=x", "colour=red"]))
        elif k == "cset":
            out.append(f"customer set {c} " + r.choice(["tier=gold", "tier=basic", "email=", "email=new@y.org", "tier=iron"]))
        elif k == "clist":
            out.append("customer list" + r.choice(["", " tier=gold"]))
        elif k == "cshow":
            out.append(f"customer show {c}")
        elif k == "block":
            out.append(f"customer {r.choice(['block', 'unblock', 'unblock'])} {c}")
        elif k == "export":
            out.append("export " + r.choice(["items", "customers", "rentals", "invoices", "payments"]))
        else:
            out.append(r.choice(["fly", "rent 1", "item", "rent 9 2026-01-01 2026-01-02 saw", "rent 1 2026-02-30 2026-03-01 saw", 'say "x', "invoice 99", "rental show x", "report", "pay 1 -5", "quote 1 2026-03-05 2026-03-01 saw", "quote 1 2026-03-05 2026-03-06 saw saw", "today 2020-01-01", "export all", "item drop saw", "# note", ""]))
    return "\n".join(out) + "\n"
