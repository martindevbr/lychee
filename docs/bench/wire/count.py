"""Tokens (o200k_base) of the two versions of the same editor routes. python docs/bench/wire/count.py"""
import os
import tiktoken

HERE = os.path.dirname(os.path.abspath(__file__))
E = tiktoken.get_encoding("o200k_base")


def n(*names):
    return sum(len(E.encode(open(os.path.join(HERE, x), encoding="utf-8").read())) for x in names)


rows = [("server", n("json_server.lych"), n("wire_server.lych")), ("client", n("json_client.lych"), n("wire_client.lych")), ("interface", 0, n("wire_api.lych"))]
rows.append(("both sides", sum(r[1] for r in rows), sum(r[2] for r in rows)))
rows.append(("with the types and the work", rows[3][1] + n("types.lych", "work.lych"), rows[3][2] + n("types.lych", "work.lych")))
for what, a, b in rows:
    print(f"{what:28} JSON {a:5}  wire {b:5}  {100 * (b - a) / a if a else 0:+.0f}%")
