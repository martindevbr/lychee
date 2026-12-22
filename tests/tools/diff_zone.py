"""Differential test of the zones, texts and sums of std/time against Python's
zoneinfo, datetime and email.utils.

    python tests/tools/diff_zone.py [--seed N] [--cases N] [--system]

Every zone of the database is tried at its changes, beside them and at random
times from 1800 to 9999. Both sides read the same files: those of Python's tzdata
package where it is installed, through TZDIR, or those of the system. With --system
Lychee takes the data of the system instead (ICU on Windows), whose version may be
another: the zones that differ are listed.
"""
import calendar
import datetime
import email.utils
import os
import random
import re
import zoneinfo

import lychdiff

PROGRAM = r'''
import "std/fs"
import "std/time"
''' + lychdiff.HEX_HELPERS + r'''
fn show(d Date) str {
	return "${date_iso(d)} ${d.weekday}"
}

fn read(s str) !Date {
	p := map(split(s, ","), x => parse_int(x) or 0)
	return date_from_unix(date_to_unix(Date{year: p[0], month: p[1], day: p[2], hour: p[3], minute: p[4], second: p[5]}))
}

fn answer(p []str, zones map[str]Zone) !str {
	op := p[0]
	if op == "iso" {
		ms := iso_to_unix_ms(unhex(p[1])) catch e { return "err" }
		return "${ms} ${iso_to_unix(unhex(p[1]))?}"
	}
	if op == "rfc" {
		t := rfc2822_to_unix(unhex(p[1])) catch e { return "err" }
		return "${t}"
	}
	if op == "days" { return show(date_add_days(read(p[1])?, parse_int(p[2])?)) }
	if op == "months" { return show(date_add_months(read(p[1])?, parse_int(p[2])?)) }
	if op == "between" {
		a := read(p[1])?
		b := read(p[2])?
		return "${days_between(a, b)} ${months_between(a, b)}"
	}
	if op == "week" {
		d := read(p[1])?
		w := iso_week(d)
		return "${w.year} ${w.week} ${day_of_year(d)} ${days_between(d, date_of_week(w.year, w.week, d.weekday))}"
	}
	if op == "format" {
		d := read(p[1])?
		s := date_format(d, "%d/%m/%Y %H:%M:%S")
		return "${date_parse(s, "%d/%m/%Y %H:%M:%S")? == d} ${date_format(d, "%Y-%m-%d|%y %B %b %A %a|%I:%M %p|%H.%S|%j|%%")}"
	}
	if !has(zones, p[1]) { zones[p[1]] = zone_load(p[1])? }
	z := zones[p[1]]
	if op == "at" {
		t := parse_int(p[2])?
		text := iso_text(t, z)
		mail := rfc2822_text(t, z)
		return "${zone_offset(z, t)} ${show(zone_date(z, t))} ${text} ${iso_to_unix(text)? == t} ${rfc2822_to_unix(mail)? == t} ${mail}"
	}
	d := read(p[2])?
	return "${zone_unix(z, d)} ${zone_times(z, d)}"
}

fn main() ! {
	zones := make(map[str]Zone)
	for line in split(read_file(args()[0])?, "\n") {
		println(answer(split(line, " "), zones) catch e { "error: ${e}" })
	}
}
'''

EPOCH = datetime.datetime(1970, 1, 1)
UTC = datetime.timezone.utc


def secs(dt):
    return int((dt - EPOCH).total_seconds())


def iso(dt):
    return dt.isoformat(timespec="seconds") + "Z %d" % ((dt.weekday() + 1) % 7)


def fields(dt):
    return "%d,%d,%d,%d,%d,%d" % (dt.year, dt.month, dt.day, dt.hour, dt.minute, dt.second)


def offset(z, t):
    return int((EPOCH + datetime.timedelta(seconds=t)).replace(tzinfo=UTC).astimezone(z).utcoffset().total_seconds())


def times(z, naive):
    """The answers of zone_unix and zone_times for a local time."""
    a, b = (int(naive.replace(tzinfo=z, fold=f).utcoffset().total_seconds()) for f in (0, 1))
    local = secs(naive)
    if a == b:
        return "%d [%d]" % (local - a, local - a)
    if offset(z, local - a) == a:
        return "%d [%d, %d]" % (local - a, local - a, local - b)
    return "%d []" % (local - a)


def add_months(dt, n):
    y, m = divmod(dt.year * 12 + dt.month - 1 + n, 12)
    return dt.replace(year=y, month=m + 1, day=min(dt.day, calendar.monthrange(y, m + 1)[1]))


def months_between(a, b):
    if b < a:
        return -months_between(b, a)
    n = 0
    n = (b.year - a.year) * 12 + b.month - a.month + 1
    while add_months(a, n) > b:
        n -= 1
    return n


ISO = re.compile(r"\d{4}(?P<d>-?)(?:\d\d(?P=d)\d\d|W\d\d(?P=d)\d)[T ]\d\d(?:(?P<c>:?)\d\d(?:(?P=c)\d\d)?)(?:[.,]\d+)?(Z|[+-]\d\d(?::\d\d(?::\d\d)?|\d\d)?)", re.ASCII)


def want_iso(s):
    if not ISO.fullmatch(s):
        return "err"
    # Python takes an offset of +00:75; ISO 8601 has no minute 75.
    if re.search(r"[+-]\d\d(:?[6-9]\d(:\d\d)?|:\d\d:[6-9]\d)$", s[10:], re.ASCII):
        return "err"
    # Python wants a fraction only after seconds; ISO 8601 allows one after minutes, which
    # iso_to_unix reads as a fraction of a second: not produced here.
    if s.startswith("0000"):
        return "year 0"
    try:
        dt = datetime.datetime.fromisoformat(re.sub(r"[.,](\d+)", lambda m: "." + (m.group(1) + "00000")[:6], s))
    except ValueError:
        return "err"
    ms = (dt - EPOCH.replace(tzinfo=UTC)) // datetime.timedelta(milliseconds=1)
    return "%d %d" % (ms, ms // 1000)


def damage(rng, s, alphabet):
    if rng.random() < 0.5:
        return s
    i = rng.randint(0, len(s) - 1)
    k = rng.randint(0, 3)
    if k == 0:
        return s[:i] + s[i + 1:]
    if k == 1:
        return s[:i] + rng.choice(alphabet) + s[i:]
    if k == 2:
        return s[:i] + rng.choice(alphabet) + s[i + 1:]
    return s[:i]


def main():
    p = lychdiff.parser(__doc__.split("\n")[0], 60000)
    p.add_argument("--system", action="store_true", help="Lychee uses the data of the system")
    args = p.parse_args()
    rng = random.Random(args.seed)
    rep = lychdiff.Report("std/time zones")
    if not args.system:
        try:
            import tzdata
            path = os.path.join(os.path.dirname(tzdata.__file__), "zoneinfo")
            os.environ["TZDIR"] = path.replace("\\", "/")
            zoneinfo.reset_tzpath([path])
        except ImportError:
            pass
    names = sorted(n for n in zoneinfo.available_timezones() if n not in ("localtime", "Factory") and not n.startswith(("right/", "posix/")))
    lines, want = [], []

    def add(line, answer):
        lines.append(line)
        want.append(answer)

    lo, hi = secs(datetime.datetime(1800, 1, 3)), secs(datetime.datetime(9999, 12, 30))
    for name in names:
        z = zoneinfo.ZoneInfo(name)
        # The changes, found by halving between samples.
        points = [secs(datetime.datetime(y, m, 1)) for y in list(range(1840, 2045)) + [2099, 2100, 2101, 2136, 2137, 2138, 2139, 2400, 5000, 9000] for m in (1, 4, 7, 10)]
        offs = [offset(z, t) for t in points]
        changes = []
        for i in range(len(points) - 1):
            a, b = points[i], points[i + 1]
            if offs[i] != offs[i + 1] and b - a < 9000000:
                while b - a > 1:
                    m = (a + b) // 2
                    if offset(z, m) == offs[i]:
                        a = m
                    else:
                        b = m
                changes.append(b)
        ts = [rng.randint(lo, hi) for _ in range(6)] + [rng.randint(-2**31, 2**32) for _ in range(6)]
        for c in changes if len(changes) < 12 else rng.sample(changes, 12) + changes[-4:]:
            ts += [c - 1, c, c + rng.choice([1, 1800, 3600, 7200])]
        for t in ts:
            off = offset(z, t)
            local = EPOCH + datetime.timedelta(seconds=t + off)
            text = "Z" if name == "UTC" else EPOCH.replace(tzinfo=datetime.timezone(datetime.timedelta(seconds=off))).isoformat()[19:]
            m = int(off / 60) * 60
            shown = (EPOCH + datetime.timedelta(seconds=t + m)).replace(tzinfo=datetime.timezone(datetime.timedelta(seconds=m)))
            add("at %s %d" % (name, t), "%d %s %s%s true true %s" % (off, iso(local), local.isoformat(timespec="seconds"), text, email.utils.format_datetime(shown)))
            for d in (local, local + datetime.timedelta(seconds=rng.choice([0, -1, 1, 600, -600, 3599, -3599, 3600, -3600, 5400, -7200, 86400]))):
                add("local %s %s" % (name, fields(d)), times(z, d))
    zone_lines = len(lines)

    day = lambda: EPOCH + datetime.timedelta(seconds=rng.randint(secs(datetime.datetime(1000, 1, 1)), secs(datetime.datetime(9000, 1, 1))))
    for _ in range(args.cases):
        a = day()
        if rng.random() < 0.3:
            a = a.replace(month=rng.choice([1, 2, 12]), day=rng.choice([1, 2, 3, 4, 28]))
        if rng.random() < 0.2:
            a += datetime.timedelta(days=calendar.monthrange(a.year, a.month)[1] - a.day)
        k = rng.randint(0, 9)
        if k == 0:
            n = rng.randint(-300000, 300000)
            add("days %s %d" % (fields(a), n), iso(a + datetime.timedelta(days=n)))
        elif k == 1:
            n = rng.choice([1, -1, 12, -12, rng.randint(-5000, 5000)])
            add("months %s %d" % (fields(a), n), iso(add_months(a, n)))
        elif k in (2, 3):
            b = day()
            if k == 3:
                b = add_months(a, rng.randint(-30, 30)) + datetime.timedelta(seconds=rng.choice([0, 1, -1, 86400, -86400, rng.randint(-9**7, 9**7)]))
            add("between %s %s" % (fields(a), fields(b)), "%d %d" % ((b.date() - a.date()).days, months_between(a, b)))
        elif k == 4:
            y, w, _ = a.isocalendar()
            add("week " + fields(a), "%d %d %d 0" % (y, w, a.timetuple().tm_yday))
        elif k == 5:
            add("format " + fields(a), "true " + a.strftime("%Y-%m-%d|" + "%02d" % (a.year % 100) + " %B %b %A %a|%I:%M %p|%H.%S|%j|%%"))
        elif k in (6, 7):
            s = rng.choice([a.strftime("%Y-%m-%dT%H:%M:%S"), a.strftime("%Y%m%dT%H%M%S"), a.strftime("%Y-%m-%d %H:%M"), a.strftime("%G-W%V-%uT%H:%M:%S"), a.strftime("%GW%V%uT%H%M")])
            if len(s.split("T" if "T" in s else " ")[1]) in (6, 8) and rng.random() < 0.5:
                s += rng.choice(".,") + str(rng.randint(0, 10**rng.randint(1, 8)))
            s += rng.choice(["Z", "Z", "+00:00", "-03:00", "+0530", "-11", "+05:45:12", "+23:59", "-24:00", ""])
            s = damage(rng, s, "0123456789-:TZW+., \xb2")
            if re.search(r"[T ](\d\d|\d\d:?\d\d)[.,]", s):
                continue
            add("iso " + lychdiff.hx(s), want_iso(s))
        else:
            zone = rng.choice(["GMT", "UT", "Z", "+0000", "-0300", "+0545", "EST", "pdt", "CDT"])
            s = a.strftime(rng.choice(["%a, %d %b %Y %H:%M:%S ", "%d %b %Y %H:%M:%S ", "%a, %d %b %Y %H:%M ", "%a,%d %b %Y %H:%M:%S "])) + zone
            if rng.random() < 0.3:
                s = s.replace(" ", rng.choice(["  ", "\r\n ", " (a (nested) comment) "]), 1) + " (x)"
            t = email.utils.parsedate_tz(re.sub(r"\((?:[^()]|\([^()]*\))*\)", " ", s))
            add("rfc " + lychdiff.hx(s), str(calendar.timegm(t[:6] + (0, 0, 0)) - (t[9] or 0)))
    got = lychdiff.run_lychee(args.lychee, "zone", PROGRAM, lines)
    # Python has no year 0.
    got = ["year 0" if w == "year 0" else g for g, w in zip(got, want)]
    shown = ["%s %r" % (s[:120], lychdiff.unhx(s.split(" ")[1])) if s.startswith(("iso", "rfc")) else s for s in lines]
    if args.system:
        bad = {}
        for s, g, w in zip(lines[:zone_lines], got, want):
            if g != w:
                bad.setdefault(s.split(" ")[1], []).append((s, g, w))
        print("%d of %d zones differ from the data of Python" % (len(bad), len(names)))
        for name, cases in bad.items():
            print("  %s: %d, such as %s\n     lychee: %s\n     python: %s" % ((name, len(cases)) + cases[0]))
        rep.note("zones are listed above, not counted")
        lychdiff.compare(rep, "texts and sums", shown[zone_lines:], got[zone_lines:], want[zone_lines:])
    else:
        rep.note("%d zones, %d cases of them" % (len(names), zone_lines))
        lychdiff.compare(rep, "time", shown, got, want)
    rep.finish()


if __name__ == "__main__":
    main()
