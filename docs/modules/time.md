# std/time

```
struct Date { year int, month int, day int, hour int, minute int, second int, weekday int }
```

`weekday` is 0 for Sunday up to 6 for Saturday. All times are UTC in the proleptic Gregorian calendar.

```
unix_ms() int                           milliseconds since 1970 now; unix_time() of the core gives seconds
date_from_unix(t int) Date              seconds since 1970-01-01; negative values work
date_to_unix(d Date) int                ignores weekday; fields out of range carry over
date_iso(d Date) str                    2026-12-18T20:43:56Z
date_parse_iso(s str) !Date             2026-12-18, 2026-12-18T20:43:56 or with a final Z; a space may replace T; fields are checked
weekday_name(weekday int) str           "Sunday" to "Saturday", "" when out of range
month_name(month int) str               "January" to "December", "" when out of range
days_in_month(year int, month int) int  0 when month is not 1..12
is_leap_year(year int) bool
```

Every int is a valid time: `date_from_unix` works from the lowest int (year -292277022657) to the highest (year 292277026596), and `date_to_unix` gives the same number back. Years before 1 are counted the astronomical way, so year 0 is the year before year 1 and is a leap year. `date_iso` writes years with at least four digits, `-0001` for a negative year and five or more digits after 9999; `date_parse_iso` reads only the four-digit forms above, year `0000` included. In `date_to_unix` a month outside 1..12 moves the year, and a day, hour, minute or second outside its range, negative ones included, moves the date by that much. When the moment does not fit in 64 bits, or the time of day alone does not, the program stops with an integer overflow; it never returns a wrapped number.

`tests/tools/diff_time.py` compares all of this with Python's `datetime` on random and edge inputs.
