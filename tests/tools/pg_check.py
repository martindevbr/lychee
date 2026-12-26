"""std/postgres against a PostgreSQL server of its own (pg_server.py) and a false one. Linux.

    python3 tests/tools/pg_check.py                 about a minute
    python3 tests/tools/pg_check.py --check         the client in the interpreter that looks up every
                                                    access to memory
    python3 tests/tools/pg_check.py --only auth,values
    python3 tests/tools/pg_check.py --client PATH   tests/tools/pg_client.lych built before
    python3 tests/tools/pg_check.py --false-only    without PostgreSQL, on Windows too: the parts
                                                    with the false server (pg_false.py)

Every way of signing in, with and without TLS; each type compared with psql, extremes included;
many threads on one pool while the server is stopped and started; a false server whose answers
are cut after every byte, damaged, or lie in the proof of the password. Exit status 1 when a
check fails.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pg_false  # noqa: E402
import pg_server  # noqa: E402
from pg_false import T, check, client  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
EXE = ".exe" if os.name == "nt" else ""


def auth(s):
    ca = "sslrootcert=" + s.root
    full = "sslmode=verify-full&" + ca
    bad = [
        ("wrong password", s.url(password="nope"), "(28P01)"),
        ("no password", s.url(password=""), "the URL has none (28P01)"),
        ("MD5 not asked for", s.url("old"), "as an MD5 sum"),
        ("MD5 and only SCRAM allowed", s.url("old", "require_auth=scram-sha-256"), "as an MD5 sum"),
        ("clear password not asked for", s.url("plain"), "in the clear"),
        ("no question, and SCRAM required", s.url("open", "require_auth=scram-sha-256"), "without asking who we are"),
        ("SCRAM, and only MD5 allowed", s.url("app", "require_auth=md5"), "by SCRAM"),
        ("TLS only for this user", s.url("tls"), "(28000)"),
        ("an authority nobody knows", s.url("tls", "sslmode=require", "localhost"), "sslrootcert=FILE"),
        ("another host name", s.url("tls", full), "another host name"),
        ("binding without TLS", s.url("app", "channel_binding=require"), "needs TLS"),
        ("binding and MD5", s.url("old", full + "&channel_binding=require&require_auth=md5", "localhost"), "as an MD5 sum"),
        ("binding and no question", s.url("open", full + "&channel_binding=require", "localhost", ""), "asks for no password"),
        ("sslmode=prefer", s.url("app", "sslmode=prefer"), "allow and prefer are not there"),
        ("a setting that is none", s.url("app", "sslmod=disable"), "an unknown setting"),
    ]
    good = [
        ("SCRAM", s.url()),
        ("SCRAM over TLS, bound", s.url("tls", full + "&channel_binding=require", "localhost")),
        ("SCRAM over TLS, require", s.url("app", "sslmode=require&" + ca, "localhost")),
        ("MD5 when asked for", s.url("old", "require_auth=md5")),
        ("MD5 over TLS", s.url("old", full + "&require_auth=scram-sha-256,md5", "localhost")),
        ("clear when asked for", s.url("plain", "require_auth=password")),
        ("clear over TLS", s.url("plain", full + "&require_auth=password", "localhost")),
        ("no question", s.url("open", password="")),
    ]
    for name, url in good:
        code, out, err = client("hex", url, text="select 'x' as v\nselect ssl as v from pg_stat_ssl where pid = pg_backend_pid()")
        want = "true" if "sslrootcert" in url else "false"
        check(name, code == 0 and out == ["v=78", "v=" + want.encode().hex()], (out, err))
    for name, url, want in bad:
        code, out, err = client("hex", url, text="select 1")
        check(name, code == 1 and want in err, (out, err))
        check(name + ": no password in the message", "s3cret" not in err + str(out), err)


TYPES = {
    "bool": ["true", "false"],
    "int2": ["-32768", "32767", "0"],
    "int4": ["-2147483648", "2147483647"],
    "int8": ["-9223372036854775808", "9223372036854775807"],
    "oid": ["4294967295"],
    "float4": ["1.1", "-3.4028235e38", "1e-45", "NaN", "Infinity", "-Infinity", "-0"],
    "float8": ["0.1", "1.7976931348623157e308", "5e-324", "NaN", "Infinity", "-Infinity", "123456789012345678", "-0"],
    "numeric": ["0", "-0.00", "1.50", "NaN", "Infinity", "1e131071", "1e-16383", "9" * 3000 + "." + "7" * 3000],
    "text": ["", " ", "ação €uro 日本 \U0001f389", "it's \"quoted\" \\ and\ttabs", "NULL", "x" * 1000000],
    "varchar(5)": ["abc"],
    "char(5)": ["abc"],
    "name": ["abc"],
    "bytea": ["\\x", "\\x00ff80", "\\x" + bytes(range(256)).hex()],
    "date": ["2026-12-22", "4713-01-01 BC", "5874897-12-31", "infinity", "-infinity", "0001-01-01"],
    "time": ["00:00:00", "24:00:00", "12:34:56.789012"],
    "timetz": ["12:34:56.789012+05:30"],
    "timestamp": ["2026-12-22 15:04:05.123456", "4713-01-01 00:00:00 BC", "294276-12-31 23:59:59.999999", "infinity", "0001-01-01 00:00:00"],
    "timestamptz": ["2026-12-22 15:04:05.123456-03", "1969-12-31 23:59:59+00", "4713-01-02 00:00:00+00 BC", "294276-12-31 23:59:59+00", "-infinity"],
    "interval": ["1 year 2 mons -3 days 04:05:06.789", "0", "-178000000 years"],
    "uuid": ["a0eebc99-9c0b-4ef8-bb6d-6bb9bd380a11"],
    "json": ['{"a": [1, null, "x\\"y"], "a": 2}', "null"],
    "jsonb": ['{"a": [1, null, "x\\"y"]}', "1e5"],
    "inet": ["192.168.0.1/24", "::1/64"],
    "bit(3)": ["101"],
    "money": ["-92233720368547758.08"],
    "point": ["(1.5,-2)"],
    "int4range": ["[1,5)", "empty"],
    "tsvector": ["'a':1 'b':2"],
    "mood": ["fine", "so so"],
    "pair": ['(1,"a b")', "(,)"],
}
ARRAYS = [
    ("int4[]", "{}"), ("int4[]", "{1,NULL,-3}"), ("int8[]", "[0:1]={5,6}"), ("int2[]", "{{1,2},{3,4}}"),
    ("text[]", '{a,"b c","NULL",NULL,"","q\\"uote","back\\\\slash","{x}","a,b"}'), ("text[]", '{{"a"},{"b"}}'), ("varchar[]", "{ação,日本}"),
    ("bool[]", "{t,f,NULL}"), ("float8[]", "{0.1,NaN,-Infinity,1e300}"), ("numeric[]", "{1.50,NaN}"), ("float4[]", "{1.1}"),
    ("uuid[]", "{a0eebc99-9c0b-4ef8-bb6d-6bb9bd380a11}"), ("date[]", "{2026-12-22}"), ("timestamp[]", '{"2026-12-22 15:04:05"}'),
    ("timestamptz[]", '{"2026-12-22 15:04:05.5+00"}'), ("json[]", '{"{\\"a\\": 1}",NULL}'), ("jsonb[]", '{"[1, 2]"}'), ("bpchar[]", "{ab}"),
]
SETTINGS = "set timezone='UTC'; set datestyle='ISO, MDY'; set intervalstyle='postgres'; set extra_float_digits=1; "


def expected(kind, text):
    """What a program should get, from what psql prints."""
    if kind == "bool":
        text = {"t": "true", "f": "false"}[text]
    if kind == "bytea":
        return bytes.fromhex(text[2:]).hex()
    if kind.startswith("timestamp"):
        m = re.fullmatch(r"(\d{4}-\d\d-\d\d) (\d\d:\d\d:\d\d(?:\.\d+)?)([+-]\d\d)?", text)
        if m:
            text = m[1] + "T" + m[2] + (m[3] + ":00" if m[3] else "")
    return text.encode().hex()


def literal(text):
    return "'" + text.replace("'", "''") + "'"


def values(s):
    s.sql("create type mood as enum ('fine', 'so so'); create type pair as (a int, b text)", "shop")
    cases = [(k, v) for k, vs in TYPES.items() for v in vs]
    psql = {(k, v): s.sql_long(SETTINGS + "select %s::%s" % (literal(v), k), "shop")[:-1] for k, v in cases}
    code, out, err = client("hex", s.url(), text="\n".join("select convert_from('\\x%s', 'UTF8')::%s as v" % (v.encode().hex(), k) for k, v in cases))
    check("values: as many as asked", len(out) == len(cases), (len(out), len(cases), err))
    for (k, v), got in zip(cases, out):
        want = "v=" + expected(k, psql[k, v])
        check("%s %s" % (k, v[:40]), got == want, (got[:200], want[:200]))
    # The same as values that are sent, and shown by the server as text. There a bool is a word,
    # and a char(5) loses its spaces.
    for k, vs in TYPES.items():
        code, out, err = client("echo", s.url(), k, text="\n".join(v.encode().hex() for v in vs))
        words = {"t": "true", "f": "false"} if k == "bool" else {}
        want = [words.get(psql[k, v], psql[k, v]) for v in vs]
        if k.startswith("char"):
            want = [w.rstrip(" ") for w in want]
        check("%s sent" % k, out == [w.encode().hex() for w in want], (str(out)[:300], str(want)[:300], err))
    code, out, err = client("hex", s.url(), text="select null::int as a, null::text as b, '' as c")
    check("NULL is no entry", out == ["c="], out)
    # A Decimal, there and back.
    sums = ["12.50", "-0.05", "0.00", "100", "123456789012345678901234567890.123456789", "1e-20"]
    code, out, err = client("amounts", s.url(), text="\n".join(sums + ["NaN"]))
    plain = ["12.5", "-0.05", "0", "100", sums[4], "0.00000000000000000001"]
    check("numeric as a Decimal", out[:-1] == [p + " true true true" for p in plain] and "error: " in out[-1], (out, err))
    # Arrays against to_json of the server.
    code, out, err = client("hex", s.url(), text="\n".join("select %s::%s as v" % (literal(v), k) for k, v in ARRAYS))
    check("arrays: as many as asked", len(out) == len(ARRAYS), err)
    for (k, v), got in zip(ARRAYS, out):
        want = json.loads(s.sql_long(SETTINGS + "select to_json(%s::%s)" % (literal(v), k), "shop"), parse_float=str, parse_int=str)
        try:
            have = json.loads(bytes.fromhex(got[2:]), parse_float=str, parse_int=str)
        except ValueError:
            have = got
        check("%s %s" % (k, v), have == want, (have, want))


def refused(s):
    """Statements that fail leave the connection good for the next one."""
    s.sql("create table drain (a int); grant all on drain to public", "shop")
    asked = [
        ("select '{a,b'::int[] as v", "(22P02)"), ("select 1 as a, 2 as a", "(42701)"), ("copy nowhere to stdout", "(42P01)"),
        ("copy (select 1) to stdout", "(0A000)"), ("copy drain from stdin", "(0A000)"), ("select 1; select 2", "(42601)"),
        ("select 1/0", "(22012)"), ("begin", "(25001)"), ("select $1", "(08P01)"), ("", ""),
    ]
    text = "\n".join(q + "\nselect 5 as v" for q, _ in asked)
    code, out, err = client("hex", s.url(), text=text)
    check("as many answers as statements", len(out) == 2 * len(asked), (out, err))
    for (q, want), got, after in zip(asked, out[::2], out[1::2]):
        check("refused: " + q, want in got and after == "v=35", (got, after))


def storm(s):
    s.sql("create table accounts (id int primary key, sum int not null); insert into accounts select i, 100 from generate_series(1, 10) i; create table moves (who text primary key); grant all on accounts, moves to public", "shop")
    seconds, threads = (8, 4) if T.slow else (12, 24)
    done = []
    url = s.url("app", "pool=8&application_name=storm")
    t = threading.Thread(target=lambda: done.append(client("storm", url, threads, seconds, timeout=120)))
    t.start()
    time.sleep(2)
    end = time.time() + seconds - 5
    turns = 0
    while time.time() < end:
        if turns % 3 == 2:
            s.sql("select pg_terminate_backend(pid) from pg_stat_activity where application_name = 'storm'")
        else:
            s.stop(["fast", "immediate"][turns % 2])
            s.start()
        turns += 1
        time.sleep(1.2)
    t.join()
    code, out, err = done[0]
    check("the storm ends", code == 0 and len(out) == 2, (out, err))
    if code or len(out) != 2:
        return
    r = json.loads(out[0])
    total = int(s.sql("select sum(sum) from accounts", "shop"))
    moves = int(s.sql("select count(*) from moves", "shop"))
    check("no answer to the question of another", r["wrong"] == 0 and r["right"] > 100, r)
    check("transactions whole", total == 1000, total)
    check("as many as the program knows of", r["moved"] <= moves <= r["moved"] + r["unsure"], (r, moves))
    known = {"57014", "23505", "08006", "08001", "08007", "08003", "57P01", "57P02", "57P03", "40P01", "changed my mind", "53300", "25P02"}
    check("errors have codes", set(r["codes"]) <= known, r["codes"])
    check("no more connections than the pool", 1 <= int(out[1]) <= 8, out[1])
    print("storm: %d threads, %d answers, %d transactions, %d stops; errors %s" % (threads, r["right"], r["moved"], turns, r["codes"]))
    left = 1
    for _ in range(20):
        left = int(s.sql("select count(*) from pg_stat_activity where application_name = 'storm'"))
        if not left:
            break
        time.sleep(0.1)
    check("none is left after pg_close", left == 0, left)


REAL = {"auth": auth, "values": values, "refused": refused, "storm": storm}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--client")
    p.add_argument("--check", action="store_true")
    p.add_argument("--false-only", action="store_true")
    p.add_argument("--only", default="")
    p.add_argument("--lychee", default=os.path.join(ROOT, "target", "release", "lychee" + EXE))
    a = p.parse_args()
    T.env = dict(os.environ, LYCHEE_HOST="127.0.0.1")
    source = os.path.join(ROOT, "tests", "tools", "pg_client.lych")
    names = [n for n in a.only.split(",") if n] or list(REAL) + list(pg_false.PARTS)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        if a.check:
            T.env["LYCHEE_INTERP"] = "check"
            T.client = [os.path.abspath(a.lychee), "run", source]
            T.slow = True
        elif a.client:
            T.client = [os.path.abspath(a.client)]
        else:
            T.client = [os.path.join(tmp, "pg_client" + EXE)]
            subprocess.run([os.path.abspath(a.lychee), "build", source, "-o", T.client[0]], check=True, stdout=subprocess.DEVNULL)
        real = [n for n in names if n in REAL and not a.false_only]
        if real and not pg_server.programs():
            print("no PostgreSQL here: left out: " + ", ".join(real))
            real = []
        parts = [(n, REAL[n]) for n in real] + [(n, pg_false.PARTS[n]) for n in names if n in pg_false.PARTS]
        s = pg_server.Server() if real else None
        try:
            for n, f in parts:
                t = time.time()
                f(s)
                print("%s: %.1f s" % (n, time.time() - t), flush=True)
        finally:
            if s:
                s.close()
    print("%d checks, %d failed" % (T.checks, T.failures))
    return 1 if T.failures else 0


if __name__ == "__main__":
    sys.exit(main())
