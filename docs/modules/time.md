# std/time

A moment is an int, seconds since 1970-01-01 00:00:00 UTC, the same everywhere; adding seconds to it is adding a duration. A `Date` is what a calendar and a clock show, in the proleptic Gregorian calendar, and carries no zone.

```
struct Date { year int, month int, day int, hour int, minute int, second int, weekday int }      weekday 0 is Sunday
struct Zone                             the offsets of a place over time

unix_ms() int                           milliseconds since 1970 now; unix_time() of the core gives seconds
date_from_unix(t int) Date              the Date in UTC; negative values work
date_to_unix(d Date) int                and back; ignores weekday; fields out of range carry over
date_new(year, month, day) Date         with its weekday; values out of range carry over

zone_load(name str) !Zone               "America/Sao_Paulo", from the data of the system
zone_local() !Zone                      the zone of this computer: the variable TZ, or the system's settings
zone_fixed(seconds int) Zone            a constant offset: zone_fixed(-10800) is -03:00, zone_fixed(0) is UTC
zone_rule(rule str) !Zone               a rule as in the variable TZ: "EST5EDT,M3.2.0,M11.1.0"
zone_parse(data str) !Zone              a compiled zone file (TZif), such as those of /usr/share/zoneinfo
zone_date(z, t int) Date                what clocks in the zone show at t
zone_unix(z, d Date) int                when they show d
zone_times(z, d Date) []int             every time when they show d: none, one or two
zone_offset(z, t int) int               seconds east of UTC at t

date_add_seconds(d, n)  date_add_days(d, n)  date_add_months(d, n)      a new Date; the day is cut to the length of the month
days_between(a, b) int                  calendar days from a to b
months_between(a, b) int                whole months from a to b; / 12 for an age
day_of_year(d) int   weekday_of(year, month, day) int
iso_week(d) IsoWeek                     struct IsoWeek { year int, week int }
date_of_week(year, week, weekday) Date  the day of an ISO week

iso_text(t, z) str                      2026-12-18T17:43:56-03:00; Z for UTC. iso_text_ms(ms, z) with milliseconds
iso_to_unix(s) !int                     needs an offset or Z; also 20261218T204356Z and 2026-W51-5T20:43Z. iso_to_unix_ms(s) keeps milliseconds
rfc2822_text(t, z) str                  Fri, 18 Dec 2026 17:43:56 -0300
rfc2822_to_unix(s) !int                 also the Date of HTTP, years of two digits, EST and its like, comments
date_format(d, pattern) str             date_format(d, "%d/%m/%Y %H:%M"); %Y %y %m %B %b %d %H %I %p %M %S %A %a %j %z %%
date_parse(s, pattern) !Date            the same letters, of these: %Y %m %b %d %H %M %S %z %%; with %z it is the moment in UTC
date_iso(d Date) str                    2026-12-18T20:43:56Z
date_parse_iso(s str) !Date             2026-12-18, 2026-12-18T20:43:56 or with a final Z; a space may replace T; fields are checked
weekday_name(weekday int) str           "Sunday" to "Saturday", "" when out of range
month_name(month int) str               "January" to "December", "" when out of range
days_in_month(year int, month int) int  0 when month is not 1..12
is_leap_year(year int) bool
```

```
import "std/time"

fn main() ! {
	z := zone_load("America/Sao_Paulo")?
	d := zone_date(z, unix_time())
	println(date_format(d, "%d/%m/%Y %H:%M"))
	tomorrow := zone_unix(z, date_add_days(d, 1))      // the same time of day, 23, 24 or 25 hours later
	println(iso_text(tomorrow, z))
}
```

**When clocks change.** An hour that clocks go through twice gives its first time in `zone_unix`; one that they skip is read with the offset before the change, so 02:30 becomes 03:30. Python does the same (`fold=0`). `zone_times` tells the cases apart.

**Where the data comes from.**

| | |
|---|---|
| Linux | the files of `/usr/share/zoneinfo`, package `tzdata`. Small container images leave it out: install it there |
| Windows | the ICU library of the system (Windows 10 1703 and Server 2019, or later) has the history. Its data can be years old, 2022g on an updated Windows 11 of 2026, so for the years after it the registry is asked, which Windows Update keeps current. That works for places whose rules are those of a Windows zone; others keep the old rules, and in December 2026 that gave [a wrong hour for 17 of 597 names](../measurements/exact-numbers.md), Vancouver and Winnipeg among them |
| WebAssembly | files, for a program that is given a directory with them; a browser has none |
| chips | none: a program that calls `zone_load` does not compile |
| the variable `TZDIR` | a directory with zone files, taken first on every system |

Without data `zone_load` fails and says so, `zone_load("UTC")`, `zone_fixed` and `zone_rule` work, and a program can carry the file of its zone: `zone_parse(embed("Sao_Paulo"))?`. On Windows that, or `TZDIR`, is also the way to be sure of the latest rules. A `Zone` is about 100 to 500 ints: load it once. Rules repeat for ever after the last year of the data. Files that count leap seconds (`right/`) are refused.

Every int is a valid time: `date_from_unix` works from the lowest int (year -292277022657) to the highest (year 292277026596), and `date_to_unix` gives the same number back. Years before 1 are counted the astronomical way, so year 0 is the year before year 1 and is a leap year. `date_iso` writes years with at least four digits, `-0001` for a negative year and five or more digits after 9999; `date_parse_iso` reads only the four-digit forms above, year `0000` included. In `date_to_unix` a month outside 1..12 moves the year, and a day, hour, minute or second outside its range, negative ones included, moves the date by that much. When the moment does not fit in 64 bits, or the time of day alone does not, the program stops with an integer overflow; it never returns a wrapped number.

`tests/tools/diff_time.py` compares the calendar with Python's `datetime` on random and edge inputs, and `tests/tools/diff_zone.py` every zone, the texts and the sums with `zoneinfo`, `datetime` and `email.utils`; with `--system` it lists the zones where the data of the system says something else.
