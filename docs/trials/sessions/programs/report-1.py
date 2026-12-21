import re
import sys
import datetime
from fractions import Fraction

LEVELS = ["DEBUG", "INFO", "WARN", "ERROR"]
DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
DURATION_RE = re.compile(r"[0-9]+")


def valid_date(text):
    if not DATE_RE.fullmatch(text):
        return False
    try:
        datetime.date.fromisoformat(text)
    except ValueError:
        return False
    return True


def format_average(total, count):
    # Exact average rounded half-up to two decimals, using integer arithmetic.
    cents = (total * 100 * 2 + count) // (2 * count)
    return f"{cents // 100}.{cents % 100:02d}"


def main():
    invalid = 0
    level_counts = {level: 0 for level in LEVELS}
    # component -> [count, total]
    components = {}

    for raw in sys.stdin:
        line = raw.rstrip("\r\n")
        if line == "":
            continue

        fields = line.split(" ")
        if len(fields) != 4:
            invalid += 1
            continue

        date, level, component, duration = fields
        if (
            not valid_date(date)
            or level not in level_counts
            or component == ""
            or not DURATION_RE.fullmatch(duration)
        ):
            invalid += 1
            continue

        ms = int(duration)
        level_counts[level] += 1
        entry = components.setdefault(component, [0, 0])
        entry[0] += 1
        entry[1] += ms

    out = [f"invalid {invalid}"]

    for level in LEVELS:
        if level_counts[level] > 0:
            out.append(f"{level} {level_counts[level]}")

    rows = []
    for name, (count, total) in components.items():
        avg = Fraction(total, count)
        rows.append((avg, name, count, total))
    rows.sort(key=lambda r: (-r[0], r[1]))

    for avg, name, count, total in rows:
        out.append(f"{name} {count} {total} {format_average(total, count)}")

    sys.stdout.write("\n".join(out) + "\n")


if __name__ == "__main__":
    main()
