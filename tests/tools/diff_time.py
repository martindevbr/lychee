"""Differential test of std/time against Python's datetime.

    python tests/tools/diff_time.py [--seed N] [--cases N]

Inside years 1..9999 the oracle is datetime itself. Outside (year 0, negative
years, year 10000 and later, up to the ends of the 64-bit range) the oracle is
datetime moved by whole 400-year cycles of 146097 days, which the Gregorian
calendar repeats exactly. date_parse_iso is compared with a strict reading of
the documented forms (YYYY-MM-DD, with THH:MM:SS or a space, and a final Z),
not with datetime.fromisoformat, which accepts many more forms.
"""
import datetime
import random
import re

import lychdiff

PROGRAM = r'''
import "std/fs"
import "std/time"
''' + lychdiff.HEX_HELPERS + r'''
fn fields(d Date) str {
	return "${d.year} ${d.month} ${d.day} ${d.hour} ${d.minute} ${d.second} ${d.weekday}"
}

fn from_unix(t int) int {
	d := date_from_unix(t)
	println("${fields(d)} ${date_iso(d)} ${date_to_unix(d)}")
	return 0
}

fn to_unix(p []int) int {
	println(date_to_unix(Date{year: p[0], month: p[1], day: p[2], hour: p[3], minute: p[4], second: p[5], weekday: 99}))
	return 0
}

fn main() ! {
	for line in split(read_file(args()[0])?, "\n") {
		p := split(line, " ")
		if p[0] == "u" {
			e := __try(from_unix, parse_int(p[1])?)
			if e != "" { println("TRAP") }
		} else if p[0] == "d" {
			v := make([]int, 0)
			for i in 1..7 { append(v, parse_int(p[i])?) }
			e := __try(to_unix, v)
			if e != "" { println("TRAP") }
		} else if p[0] == "m" {
			y := parse_int(p[1])?
			m := parse_int(p[2])?
			println("${days_in_month(y, m)} ${is_leap_year(y)}")
		} else if p[0] == "p" {
			text := unhex(p[1])
			d := date_parse_iso(text) catch e {
				println("err")
				continue
			}
			println("ok ${fields(d)}")
		}
	}
}
'''

EPOCH_ORD = datetime.date(1970, 1, 1).toordinal()
CYCLE = 146097
I64_MIN = -(1 << 63)
I64_MAX = (1 << 63) - 1


def civil(days):
    """(year, month, day, weekday with Sunday 0) of a day number since 1970, any size."""
    o = days + EPOCH_ORD
    k = 0
    if o < 1 or o > 3652059:
        k = (o - 400 * 365) // CYCLE
        o -= k * CYCLE
    d = datetime.date.fromordinal(o)
    return d.year + 400 * k, d.month, d.day, (d.weekday() + 1) % 7


def days_of(year, month, day):
    """Day number since 1970 of a date; month and day may be out of range and carry."""
    y = year + (month - 1) // 12
    m = (month - 1) % 12 + 1
    k = (y - 2000) // 400
    y -= 400 * k
    return datetime.date(y, m, 1).toordinal() - EPOCH_ORD + k * CYCLE + day - 1


def pad(n, w):
    return ("-" if n < 0 else "") + str(abs(n)).rjust(w, "0")


def want_from_unix(t):
    days, rest = divmod(t, 86400)
    y, m, d, wd = civil(days)
    hh, mm, ss = rest // 3600, rest % 3600 // 60, rest % 60
    iso = "%s-%s-%sT%02d:%02d:%02dZ" % (pad(y, 4), pad(m, 2), pad(d, 2), hh, mm, ss)
    return "%d %d %d %d %d %d %d %s %d" % (y, m, d, hh, mm, ss, wd, iso, t)


def want_to_unix(v):
    y, mo, d, hh, mi, ss = v
    r = days_of(y, mo, d) * 86400 + hh * 3600 + mi * 60 + ss
    if r < I64_MIN or r > I64_MAX:
        return "TRAP"
    # The moment fits, but the time of day alone does not: documented as an overflow too.
    part = 0
    for x in (hh * 3600, mi * 60, ss):
        part += x
        if abs(x) > I64_MAX or abs(part) > I64_MAX - 86400:
            return "TRAP or " + str(r)
    return str(r)


def is_leap(y):
    return (y % 4 == 0 and y % 100 != 0) or y % 400 == 0


def dim(y, m):
    if m < 1 or m > 12:
        return 0
    if m == 2:
        return 29 if is_leap(y) else 28
    return 30 if m in (4, 6, 9, 11) else 31


ISO = re.compile(r"(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2}):(\d{2})Z?)?", re.ASCII | re.DOTALL)


def want_parse(text):
    m = ISO.fullmatch(text)
    if not m:
        return "err"
    y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    hh, mi, ss = (int(m.group(i)) if m.group(i) else 0 for i in (4, 5, 6))
    if mo < 1 or mo > 12 or d < 1 or d > dim(y, mo) or hh > 23 or mi > 59 or ss > 59:
        return "err"
    wd = civil(days_of(y, mo, d))[3]
    return "ok %d %d %d %d %d %d %d" % (y, mo, d, hh, mi, ss, wd)


def main():
    args = lychdiff.parser(__doc__.split("\n")[0], 100000).parse_args()
    rng = random.Random(args.seed)
    rep = lychdiff.Report("std/time")
    lo = -62135596800  # 0001-01-01T00:00:00
    hi = 253402300799  # 9999-12-31T23:59:59

    def unix_of(y, m, d, hh=0, mi=0, ss=0):
        return days_of(y, m, d) * 86400 + hh * 3600 + mi * 60 + ss

    # date_from_unix, date_iso and the way back, inside the range of datetime.
    ts = [0, -1, 1, 86399, 86400, -86400, -86401, lo, lo + 1, hi, hi - 1, 2**31 - 1, 2**31, 2**31 + 1, 2**32, -2**31, -2**31 - 1]
    for y in (1, 4, 100, 400, 1582, 1600, 1700, 1800, 1900, 1904, 1969, 1970, 1972, 1999, 2000, 2001, 2024, 2038, 2100, 2400, 9996, 9999):
        for m in range(1, 13):
            last = dim(y, m)
            for d in (1, 2, 28, last - 1, last):
                if d <= last:
                    ts += [unix_of(y, m, d), unix_of(y, m, d, 23, 59, 59), unix_of(y, m, d, 12, 30, 30)]
    ts = [t for t in ts if lo <= t <= hi]
    ts += [rng.randint(lo, hi) for _ in range(args.cases)]
    ts += [rng.randint(-2**33, 2**33) for _ in range(args.cases // 10)]
    for t in ts:
        # Inside the range the oracle is datetime alone, with no cycle shifting.
        dt = datetime.datetime(1970, 1, 1) + datetime.timedelta(seconds=t)
        assert want_from_unix(t).split(" ")[7] == dt.strftime("%Y-%m-%dT%H:%M:%SZ").rjust(20, "0"), t
        assert int(want_from_unix(t).split(" ")[6]) == (dt.weekday() + 1) % 7
    got = lychdiff.run_lychee(args.lychee, "time_unix", PROGRAM, ["u %d" % t for t in ts])
    lychdiff.compare(rep, "date_from_unix in years 1..9999", ts, got, [want_from_unix(t) for t in ts])

    # Outside the range of datetime: year 0, negative years, year 10000 and later, huge ints.
    far = [lo - 1, lo - 86400, lo - 366 * 86400, lo - 367 * 86400, hi + 1, hi + 86400, I64_MAX, I64_MAX - 1, I64_MIN, I64_MIN + 1, I64_MIN + 86399, I64_MIN + 86400, I64_MIN + 200000]
    far += [unix_of(y, m, d) + s for y in (0, -1, -4, -100, -400, -401, 10000, 10001, 12000, 100000, -100000) for m, d in ((1, 1), (2, 28), (3, 1), (12, 31)) for s in (0, -1, 86399)]
    for bits in range(34, 64):
        far += [rng.randint(-(1 << bits), 1 << bits) for _ in range(args.cases // 100)]
    far = [max(I64_MIN, min(I64_MAX, t)) for t in far]
    got = lychdiff.run_lychee(args.lychee, "time_far", PROGRAM, ["u %d" % t for t in far])
    lychdiff.compare(rep, "date_from_unix on any int", far, got, [want_from_unix(t) for t in far])

    # date_to_unix: fields out of range carry over; a result outside 64 bits stops the program.
    ds = []
    for _ in range(args.cases // 2):
        v = [rng.randint(1, 9999), rng.randint(1, 12), rng.randint(1, 28), rng.randint(0, 23), rng.randint(0, 59), rng.randint(0, 59)]
        kind = rng.randint(0, 9)
        if kind < 6:
            i = rng.randint(0, 5)
            v[i] = rng.choice([0, -1, 13, 24, 25, 29, 30, 31, 32, 60, 61, 366, -366, 1000, -1000, rng.randint(-100000, 100000)])
        elif kind < 8:
            for i in range(6):
                if rng.random() < 0.5:
                    v[i] = rng.randint(-5000, 5000)
        elif kind < 9:
            i = rng.randint(0, 5)
            v[i] = rng.choice([1, -1]) * (1 << rng.randint(20, 62)) + rng.randint(-5, 5)
        else:
            i = rng.randint(0, 5)
            v[i] = rng.choice([I64_MAX, I64_MIN, I64_MAX - 1, I64_MIN + 1, 292277026596, 292277026597, -292277022657, -292277022658])
        ds.append(v)
    ds += [[1970, 1, 32, 0, 0, 0], [1970, 13, 1, 0, 0, 0], [1970, 0, 1, 0, 0, 0], [1970, 1, 0, 0, 0, 0], [1970, -11, 1, 0, 0, 0], [2024, 2, 30, 0, 0, 0], [2023, 2, 29, 24, 60, 60],
           [292277026596, 12, 4, 15, 30, 7], [292277026596, 12, 4, 15, 30, 8], [-292277022657, 1, 27, 8, 29, 52], [-292277022657, 1, 27, 8, 29, 51],
           [50556219209863, 1, 1, 0, 0, 0], [50539024859646600, 1, 1, 0, 0, 0], [50539024859646601, 1, 1, 0, 0, 0], [1970, 1, I64_MAX, 0, 0, 0], [1970, I64_MAX, 1, 0, 0, 0], [1970, I64_MIN, 1, 0, 0, 0], [I64_MIN, 1, 1, 0, 0, 0]]
    # Years whose day count wraps around 2^64 to something small: the result must not be a quiet wrong number.
    for k in range(1, 40):
        y = k * (1 << 64) * 400 // CYCLE
        for dy in (-2, -1, 0, 1, 2):
            if abs(y + dy) <= I64_MAX:
                ds.append([y + dy, 1, 1, 0, 0, 0])
    got = lychdiff.run_lychee(args.lychee, "time_to", PROGRAM, ["d " + " ".join(map(str, v)) for v in ds])
    want = [want_to_unix(v) for v in ds]
    want = [g if w.startswith("TRAP or ") and g in w.split(" or ") else w for g, w in zip(got, want)]
    lychdiff.compare(rep, "date_to_unix", ds, got, want)

    # days_in_month and is_leap_year, any year.
    ms = [(y, m) for y in list(range(-810, 2810)) + [9999, 10000, 100000, -100000, 400000000, I64_MAX, I64_MIN] for m in range(-1, 15)]
    got = lychdiff.run_lychee(args.lychee, "time_month", PROGRAM, ["m %d %d" % p for p in ms])
    lychdiff.compare(rep, "days_in_month, is_leap_year", ms, got, ["%d %s" % (dim(y, m), "true" if is_leap(y) else "false") for y, m in ms])
    for y in range(1, 10000):
        assert is_leap(y) == ((datetime.date(y, 3, 1) - datetime.date(y, 2, 28)).days == 2)

    # date_parse_iso: the documented forms, and damaged text.
    texts = ["", "2026-12-18", "2026-12-18T20:43:56", "2026-12-18T20:43:56Z", "2026-12-18 20:43:56", "2026-12-18 20:43:56Z", "0000-01-01", "0000-02-29", "0001-01-01", "9999-12-31T23:59:59Z",
             "2023-02-29", "2024-02-29", "1900-02-29", "2000-02-29", "2100-02-29", "2026-13-01", "2026-00-10", "2026-01-00", "2026-01-32", "2026-04-31", "2026-12-18T24:00:00", "2026-12-18T23:60:00",
             "2026-12-18T23:59:60", "2026-12-18t20:43:56", "2026-12-18T20:43:56z", "2026-12-18T20:43:56+", "2026-12-18T20:43", "2026-12-18T", "20261218", "2026-1-18", "+026-12-18", "-026-12-18",
             " 2026-12-18", "2026-12-18 ", "2026-12-18\n", "2026/12/18", "2026-12-18T20-43-56", "2026-12-18T20:43:56.5", "2026-12-18T20:43:5Z", "2026-12-1 T20:43:56", "2026-W01-1", "2026-12-18T+1:43:56",
             "2026-12-18T 1:43:56", "2026-12-\xb28", "\x002026-12-18", "2026-12-18T20:43:56ZZ", "10000-01-01"]
    alphabet = "0123456789-:TZ tz+./\x00\n\xb2"
    for _ in range(args.cases // 2):
        t = rng.randint(lo, hi)
        dt = datetime.datetime(1970, 1, 1) + datetime.timedelta(seconds=t)
        s = dt.strftime("%Y-%m-%dT%H:%M:%SZ").rjust(20, "0")
        s = rng.choice([s, s[:19], s[:10], s[:10] + " " + s[11:], s[:10] + " " + s[11:19]])
        kind = rng.randint(0, 9)
        if kind >= 4:
            i = rng.randint(0, len(s) - 1)
            if kind == 4:
                s = s[:i] + s[i + 1:]
            elif kind == 5:
                s = s[:i] + rng.choice(alphabet) + s[i:]
            elif kind == 6:
                s = s[:rng.randint(0, len(s))]
            elif kind == 7:
                s = s[:i] + rng.choice("0123456789") + s[i + 1:]
            else:
                s = s[:i] + rng.choice(alphabet) + s[i + 1:]
        texts.append(s)
    got = lychdiff.run_lychee(args.lychee, "time_parse", PROGRAM, ["p " + lychdiff.hx(s) for s in texts])
    lychdiff.compare(rep, "date_parse_iso", [repr(s) for s in texts], got, [want_parse(s) for s in texts])
    rep.note("date_parse_iso accepts year 0000 (datetime starts at year 1) and only the forms listed in docs/MODULES.md")
    rep.finish()


if __name__ == "__main__":
    main()
