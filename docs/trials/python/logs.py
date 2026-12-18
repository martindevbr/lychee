from __future__ import annotations

import unittest
from collections.abc import Iterable
from dataclasses import dataclass
from fractions import Fraction

LEVELS: tuple[str, ...] = ("INFO", "WARN", "ERROR")


@dataclass(frozen=True)
class LogEntry:
    date: str
    level: str
    component: str
    duration_ms: int


class LogParseError(ValueError):
    pass


def parse_line(line: str) -> LogEntry:
    parts = line.split()
    if len(parts) != 4:
        raise LogParseError(f"expected 4 fields, got {len(parts)}: {line!r}")
    date, level, component, duration_text = parts
    if level not in LEVELS:
        raise LogParseError(f"unknown level {level!r} in {line!r}")
    try:
        duration = int(duration_text)
    except ValueError:
        raise LogParseError(f"non-numeric duration {duration_text!r} in {line!r}") from None
    return LogEntry(date, level, component, duration)


@dataclass
class Report:
    level_counts: dict[str, int]
    # component -> (line count, total duration, average duration with integer division)
    component_stats: dict[str, tuple[int, int, int]]
    malformed: int


def build_report(lines: Iterable[str]) -> Report:
    level_counts: dict[str, int] = {level: 0 for level in LEVELS}
    totals: dict[str, list[int]] = {}
    malformed = 0
    for line in lines:
        try:
            entry = parse_line(line)
        except LogParseError:
            malformed += 1
            continue
        level_counts[entry.level] += 1
        acc = totals.setdefault(entry.component, [0, 0])
        acc[0] += 1
        acc[1] += entry.duration_ms
    stats = {name: (count, total, total // count) for name, (count, total) in totals.items()}
    return Report(level_counts, stats, malformed)


def top_slowest_components(report: Report, n: int = 3) -> list[str]:
    def avg_key(item: tuple[str, tuple[int, int, int]]) -> tuple[Fraction, str]:
        name, (count, total, _) = item
        return (-Fraction(total, count), name)

    ranked = sorted(report.component_stats.items(), key=avg_key)
    return [name for name, _ in ranked[:n]]


def format_report(report: Report) -> str:
    lines = ["Lines per level:"]
    for level in LEVELS:
        lines.append(f"  {level}: {report.level_counts[level]}")
    lines.append("Per component (count, total ms, avg ms):")
    for name in sorted(report.component_stats):
        count, total, avg = report.component_stats[name]
        lines.append(f"  {name}: {count}, {total}, {avg}")
    lines.append(f"Malformed lines skipped: {report.malformed}")
    lines.append("Top 3 by average: " + ", ".join(top_slowest_components(report)))
    return "\n".join(lines)


SAMPLE: list[str] = [
    "2026-01-05 INFO db 350",
    "2026-01-05 ERROR db 120",
    "2026-01-05 WARN api 900",
    "2026-01-05 INFO cache 5",
    "2026-01-05 INFO api 100",
    "2026-01-05 DEBUG api 10",
    "2026-01-05 ERROR queue abc",
    "2026-01-06 INFO cache 7",
]


def main() -> None:
    print(format_report(build_report(SAMPLE)))


class ParseLineTests(unittest.TestCase):
    def test_parses_valid_line(self) -> None:
        entry = parse_line("2026-01-05 ERROR db 350")
        self.assertEqual(entry, LogEntry("2026-01-05", "ERROR", "db", 350))

    def test_wrong_field_count(self) -> None:
        with self.assertRaisesRegex(LogParseError, "expected 4 fields, got 3"):
            parse_line("2026-01-05 ERROR db")

    def test_non_numeric_duration(self) -> None:
        with self.assertRaisesRegex(LogParseError, "non-numeric duration 'abc'"):
            parse_line("2026-01-05 INFO db abc")

    def test_unknown_level(self) -> None:
        with self.assertRaisesRegex(LogParseError, "unknown level 'DEBUG'"):
            parse_line("2026-01-05 DEBUG db 5")


class ReportTests(unittest.TestCase):
    def test_counts_levels_and_skips_malformed(self) -> None:
        report = build_report(SAMPLE)
        self.assertEqual(report.level_counts, {"INFO": 4, "WARN": 1, "ERROR": 1})
        self.assertEqual(report.malformed, 2)

    def test_component_totals_and_integer_average(self) -> None:
        report = build_report(SAMPLE)
        self.assertEqual(report.component_stats["db"], (2, 470, 235))
        self.assertEqual(report.component_stats["api"], (2, 1000, 500))
        self.assertEqual(report.component_stats["cache"], (2, 12, 6))
        self.assertNotIn("queue", report.component_stats)

    def test_average_truncates(self) -> None:
        report = build_report(["2026-01-05 INFO x 1", "2026-01-05 INFO x 2"])
        self.assertEqual(report.component_stats["x"], (2, 3, 1))

    def test_top_three_ties_broken_by_name(self) -> None:
        lines = [
            "2026-01-05 INFO b 10",
            "2026-01-05 INFO a 10",
            "2026-01-05 INFO c 10",
            "2026-01-05 INFO d 1",
        ]
        self.assertEqual(top_slowest_components(build_report(lines)), ["a", "b", "c"])

    def test_top_three_on_sample(self) -> None:
        self.assertEqual(top_slowest_components(build_report(SAMPLE)), ["api", "db", "cache"])


if __name__ == "__main__":
    main()
