// std/time. Run with: lychee test tests/time.ly
import "std/time"

// Checks a unix time against its ISO text and weekday, and the way back.
fn check(t int, iso str, weekday int) bool {
	d := date_from_unix(t)
	if date_iso(d) != iso { return false }
	if d.weekday != weekday { return false }
	if date_to_unix(d) != t { return false }
	back := date_parse_iso(iso) or d
	return back == d
}

fn fails(s str) bool {
	ok := true
	date_parse_iso(s) catch e { ok = false }
	return !ok
}

test "known moments" {
	assert check(0, "1970-01-01T00:00:00Z", 4)
	assert check(1797626636, "2026-12-18T20:43:56Z", 5)
	assert check(1700000000, "2023-11-14T22:13:20Z", 2)
	assert check(951782400, "2000-02-29T00:00:00Z", 2)
	assert check(1709208000, "2024-02-29T12:00:00Z", 4)
	assert check(4102444800, "2100-01-01T00:00:00Z", 5)
	assert check(253402300799, "9999-12-31T23:59:59Z", 5)
}

test "negative times" {
	assert check(-1, "1969-12-31T23:59:59Z", 3)
	assert check(-86400, "1969-12-31T00:00:00Z", 3)
	assert check(-2208988800, "1900-01-01T00:00:00Z", 1)
	assert check(-141850433, "1965-07-04T05:06:07Z", 0)
	assert check(-11670998400, "1600-02-29T00:00:00Z", 2)
	assert check(-62135596800, "0001-01-01T00:00:00Z", 1)
	d := date_from_unix(-1)
	assert d.year == 1969 && d.month == 12 && d.day == 31
	assert d.hour == 23 && d.minute == 59 && d.second == 59
}

test "every day round trips" {
	t := -3000000000
	count := 0
	while t < 3000000000 {
		d := date_from_unix(t)
		assert date_to_unix(d) == t
		assert d.month >= 1 && d.month <= 12 && d.day >= 1 && d.day <= days_in_month(d.year, d.month)
		count += 1
		t += 86400 * 37 + 12345
	}
	assert count > 1800
	// Consecutive days advance the weekday by one.
	prev := date_from_unix(-1000000 * 86400)
	for i in 1..2000 {
		cur := date_from_unix((i - 1000000) * 86400)
		assert cur.weekday == (prev.weekday + 1) % 7
		prev = cur
	}
}

test "leap years" {
	assert is_leap_year(2024)
	assert is_leap_year(2000)
	assert is_leap_year(1600)
	assert !is_leap_year(1900)
	assert !is_leap_year(2100)
	assert !is_leap_year(2023)
	assert is_leap_year(0)
	assert is_leap_year(-4)
	assert !is_leap_year(-100)
	assert days_in_month(2024, 2) == 29
	assert days_in_month(2023, 2) == 28
	assert days_in_month(2023, 1) == 31
	assert days_in_month(2023, 4) == 30
	assert days_in_month(2023, 11) == 30
	assert days_in_month(2023, 12) == 31
	assert days_in_month(2023, 0) == 0
	assert days_in_month(2023, 13) == 0
	total := 0
	for m in 1..13 { total += days_in_month(2023, m) }
	assert total == 365
	total = 0
	for m in 1..13 { total += days_in_month(2024, m) }
	assert total == 366
}

test "names" {
	assert weekday_name(0) == "Sunday"
	assert weekday_name(6) == "Saturday"
	assert weekday_name(7) == ""
	assert weekday_name(-1) == ""
	assert month_name(1) == "January"
	assert month_name(12) == "December"
	assert month_name(0) == ""
	assert month_name(13) == ""
	assert weekday_name(date_from_unix(1797626636).weekday) == "Friday"
	assert month_name(date_from_unix(1797626636).month) == "December"
}

test "carry over in date_to_unix" {
	jan32 := Date{year: 2023, month: 1, day: 32, hour: 0, minute: 0, second: 0, weekday: 0}
	feb1 := Date{year: 2023, month: 2, day: 1, hour: 0, minute: 0, second: 0, weekday: 0}
	assert date_to_unix(jan32) == date_to_unix(feb1)
	m13 := Date{year: 2022, month: 13, day: 5, hour: 25, minute: 61, second: 61, weekday: 0}
	jan := Date{year: 2023, month: 1, day: 6, hour: 2, minute: 2, second: 1, weekday: 0}
	assert date_to_unix(m13) == date_to_unix(jan)
	m0 := Date{year: 2023, month: 0, day: 1, hour: 0, minute: 0, second: 0, weekday: 0}
	dec := Date{year: 2022, month: 12, day: 1, hour: 0, minute: 0, second: 0, weekday: 0}
	assert date_to_unix(m0) == date_to_unix(dec)
}

test "parse" {
	d := date_parse_iso("2026-12-18T20:43:56Z")?
	assert d.year == 2026 && d.month == 12 && d.day == 18
	assert d.hour == 20 && d.minute == 43 && d.second == 56
	assert d.weekday == 5
	assert date_to_unix(d) == 1797626636
	assert date_to_unix(date_parse_iso("2026-12-18T20:43:56")?) == 1797626636
	assert date_to_unix(date_parse_iso("2026-12-18 20:43:56")?) == 1797626636
	day := date_parse_iso("2000-02-29")?
	assert day.hour == 0 && day.minute == 0 && day.second == 0
	assert date_iso(day) == "2000-02-29T00:00:00Z"
	assert date_iso(date_parse_iso("0001-01-01")?) == "0001-01-01T00:00:00Z"
	assert date_parse_iso("1970-01-01")?.weekday == 4
	assert date_to_unix(date_parse_iso("1970-01-01T00:00:00Z")?) == 0
	assert date_to_unix(date_parse_iso("1969-12-31T23:59:59Z")?) == -1
}

test "parse errors" {
	assert fails("")
	assert fails("2026")
	assert fails("2026-12")
	assert fails("2026-12-1")
	assert fails("2026-13-01")
	assert fails("2026-00-10")
	assert fails("2026-12-00")
	assert fails("2026-12-32")
	assert fails("2023-02-29")
	assert fails("2023-04-31")
	assert fails("2026/12/18")
	assert fails("2026-12-18X20:43:56Z")
	assert fails("2026-12-18T24:00:00Z")
	assert fails("2026-12-18T20:60:00Z")
	assert fails("2026-12-18T20:43:60Z")
	assert fails("2026-12-18T20:43")
	assert fails("2026-12-18T20-43-56Z")
	assert fails("2026-12-18T20:43:56Q")
	assert fails("2026-12-18T20:43:56Zjunk")
	assert fails("abcd-ef-gh")
	assert fails("20x6-12-18")
	assert !fails("2024-02-29")
	msg := ""
	date_parse_iso("2023-02-29") catch e { msg = e }
	assert starts_with(msg, "date: day out of range")
}

test "iso output pads fields" {
	d := Date{year: 5, month: 3, day: 9, hour: 7, minute: 8, second: 9, weekday: 0}
	assert date_iso(d) == "0005-03-09T07:08:09Z"
}

test "time frees its memory" {
	before := live_objects()
	for i in 0..300 {
		d := date_from_unix(i * 1000003 - 100000000)
		s := date_iso(d)
		back := date_parse_iso(s)?
		assert date_to_unix(back) == i * 1000003 - 100000000
		assert len(weekday_name(d.weekday)) > 0 && len(month_name(d.month)) > 0
	}
	assert live_objects() == before
}
