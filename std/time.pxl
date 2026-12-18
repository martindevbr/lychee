// Calendar dates in UTC, proleptic Gregorian calendar. import "std/time"

// A moment broken into calendar fields. month is 1..12, day is 1..31,
// weekday is 0 for Sunday up to 6 for Saturday.
struct Date {
	year int
	month int
	day int
	hour int
	minute int
	second int
	weekday int
}

// Division that rounds toward minus infinity, so negative times work.
fn __time_div(a int, b int) int {
	q := a / b
	if a % b != 0 && (a < 0) != (b < 0) { q -= 1 }
	return q
}

fn __time_mod(a int, b int) int {
	return a - __time_div(a, b) * b
}

// Days from 1970-01-01 to the given civil date. month may be outside 1..12.
fn __time_days(year int, month int, day int) int {
	y := year + __time_div(month - 1, 12)
	m := __time_mod(month - 1, 12) + 1
	if m <= 2 { y -= 1 }
	era := __time_div(y, 400)
	yoe := y - era * 400
	mp := m - 3
	if m <= 2 { mp = m + 9 }
	doy := (153 * mp + 2) / 5 + day - 1
	doe := yoe * 365 + yoe / 4 - yoe / 100 + doy
	return era * 146097 + doe - 719468
}

fn __time_pad(n int, width int) str {
	s := str(n)
	if n < 0 { return "-" + __time_pad(-n, width) }
	while len(s) < width { s = "0" + s }
	return s
}

// True for leap years: divisible by 4, except centuries not divisible by 400.
fn is_leap_year(year int) bool {
	return (year % 4 == 0 && year % 100 != 0) || year % 400 == 0
}

// Number of days in a month (1..12) of a year. Other months give 0.
fn days_in_month(year int, month int) int {
	if month == 2 {
		if is_leap_year(year) { return 29 }
		return 28
	}
	if month == 4 || month == 6 || month == 9 || month == 11 { return 30 }
	if month >= 1 && month <= 12 { return 31 }
	return 0
}

// "Sunday" for 0 up to "Saturday" for 6. Other values give "".
fn weekday_name(weekday int) str {
	names := ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
	if weekday < 0 || weekday > 6 { return "" }
	return names[weekday]
}

// "January" for 1 up to "December" for 12. Other values give "".
fn month_name(month int) str {
	names := ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
	if month < 1 || month > 12 { return "" }
	return names[month - 1]
}

// Breaks seconds since 1970-01-01 00:00:00 UTC into calendar fields. Negative times work.
fn date_from_unix(t int) Date {
	days := __time_div(t, 86400)
	rest := t - days * 86400
	z := days + 719468
	era := __time_div(z, 146097)
	doe := z - era * 146097
	yoe := (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365
	doy := doe - (365 * yoe + yoe / 4 - yoe / 100)
	mp := (5 * doy + 2) / 153
	day := doy - (153 * mp + 2) / 5 + 1
	month := mp + 3
	if mp >= 10 { month = mp - 9 }
	year := yoe + era * 400
	if month <= 2 { year += 1 }
	return Date{
		year: year,
		month: month,
		day: day,
		hour: rest / 3600,
		minute: (rest % 3600) / 60,
		second: rest % 60,
		weekday: __time_mod(days + 4, 7),
	}
}

// Seconds since 1970-01-01 00:00:00 UTC. The weekday field is ignored. Fields out of
// range carry over, so day 32 of January is February 1.
fn date_to_unix(d Date) int {
	return __time_days(d.year, d.month, d.day) * 86400 + d.hour * 3600 + d.minute * 60 + d.second
}

// Text such as 2026-12-18T20:43:56Z.
fn date_iso(d Date) str {
	return "${__time_pad(d.year, 4)}-${__time_pad(d.month, 2)}-${__time_pad(d.day, 2)}T${__time_pad(d.hour, 2)}:${__time_pad(d.minute, 2)}:${__time_pad(d.second, 2)}Z"
}

// Reads exactly `width` digits at position `at`, or -1.
fn __time_digits(s str, at int, width int) int {
	if at + width > len(s) { return -1 }
	n := 0
	for i in 0..width {
		c := s[at + i]
		if c < '0' || c > '9' { return -1 }
		n = n * 10 + (c - '0')
	}
	return n
}

// Parses 2026-12-18 or 2026-12-18T20:43:56 or 2026-12-18T20:43:56Z. A space may
// replace the T. Fields are checked: no month 13, no February 30, no hour 24.
fn date_parse_iso(s str) !Date {
	n := len(s)
	if n != 10 && n != 19 && n != 20 { fail "date: bad length in '${s}'" }
	year := __time_digits(s, 0, 4)
	month := __time_digits(s, 5, 2)
	day := __time_digits(s, 8, 2)
	if year < 0 || month < 0 || day < 0 || s[4] != '-' || s[7] != '-' { fail "date: expected YYYY-MM-DD in '${s}'" }
	if month < 1 || month > 12 { fail "date: month out of range in '${s}'" }
	if day < 1 || day > days_in_month(year, month) { fail "date: day out of range in '${s}'" }
	hour := 0
	minute := 0
	second := 0
	if n > 10 {
		if s[10] != 'T' && s[10] != ' ' { fail "date: expected T after the date in '${s}'" }
		hour = __time_digits(s, 11, 2)
		minute = __time_digits(s, 14, 2)
		second = __time_digits(s, 17, 2)
		if hour < 0 || minute < 0 || second < 0 || s[13] != ':' || s[16] != ':' { fail "date: expected HH:MM:SS in '${s}'" }
		if n == 20 && s[19] != 'Z' { fail "date: expected Z at the end of '${s}'" }
		if hour > 23 || minute > 59 || second > 59 { fail "date: time out of range in '${s}'" }
	}
	days := __time_days(year, month, day)
	return Date{year: year, month: month, day: day, hour: hour, minute: minute, second: second, weekday: __time_mod(days + 4, 7)}
}
