"""Parse and report on log lines of the form: DATE LEVEL COMPONENT DURATION_MS."""

from __future__ import annotations

import unittest
from dataclasses import dataclass
from typing import Iterable

LEVELS: frozenset[str] = frozenset({"INFO", "WARN", "ERROR"})


class LogParseError(ValueError):
    """Raised when a log line is malformed."""


@dataclass(frozen=True)
class LogEntry:
    date: str
    level: str
    component: str
    duration_ms: int


def parse_line(line: str) -> LogEntry:
    """Parse one log line into a LogEntry. Raises LogParseError on malformed input."""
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
class ComponentStats:
    count: int = 0
    total: int = 0

    @property
    def average(self) -> int:
        return self.total // self.count if self.count else 0


@dataclass
class Report:
    level_counts: dict[str, int]
    components: dict[str, ComponentStats]
    malformed: int


def build_report(lines: Iterable[str]) -> Report:
    """Summarise lines by level and component, counting and skipping malformed lines."""
    level_counts: dict[str, int] = {level: 0 for level in sorted(LEVELS)}
    components: dict[str, ComponentStats] = {}
    malformed = 0
    for line in lines:
        try:
            entry = parse_line(line)
        except LogParseError:
            malformed += 1
            continue
        level_counts[entry.level] += 1
        stats = components.setdefault(entry.component, ComponentStats())
        stats.count += 1
        stats.total += entry.duration_ms
    return Report(level_counts, components, malformed)


def top_slowest_components(report: Report, n: int = 3) -> list[str]:
    """Names of the n components with the highest average duration, highest first, ties by name."""
    ranked = sorted(report.components.items(), key=lambda item: (-item[1].average, item[0]))
    return [name for name, _ in ranked[:n]]


def format_report(report: Report) -> str:
    out: list[str] = ["Lines per level:"]
    for level, count in report.level_counts.items():
        out.append(f"  {level}: {count}")
    out.append("Components (count, total ms, avg ms):")
    for name in sorted(report.components):
        stats = report.components[name]
        out.append(f"  {name}: count={stats.count} total={stats.total} avg={stats.average}")
    out.append(f"Malformed lines skipped: {report.malformed}")
    out.append("Top 3 slowest by average: " + ", ".join(top_slowest_components(report)))
    return "\n".join(out)


SAMPLE: list[str] = [
    "2026-01-05 INFO web 120",
    "2026-01-05 ERROR db 350",
    "2026-01-05 WARN cache 40",
    "2026-01-05 INFO web 80",
    "2026-01-05 INFO auth 999",
    "2026-01-05 DEBUG db 5",
    "2026-01-05 ERROR db abc",
    "2026-01-05 WARN queue 300 extra",
]


def main() -> None:
    print(format_report(build_report(SAMPLE)))


class LogsTests(unittest.TestCase):
    def test_parse_valid_line(self) -> None:
        entry = parse_line("2026-01-05 ERROR db 350")
        self.assertEqual(entry, LogEntry("2026-01-05", "ERROR", "db", 350))

    def test_parse_wrong_field_count(self) -> None:
        with self.assertRaisesRegex(LogParseError, "expected 4 fields"):
            parse_line("2026-01-05 ERROR db")

    def test_parse_non_numeric_duration(self) -> None:
        with self.assertRaisesRegex(LogParseError, "non-numeric duration"):
            parse_line("2026-01-05 INFO web fast")

    def test_parse_unknown_level(self) -> None:
        with self.assertRaisesRegex(LogParseError, "unknown level 'DEBUG'"):
            parse_line("2026-01-05 DEBUG web 3")

    def test_report_counts_and_skips_malformed(self) -> None:
        report = build_report(SAMPLE)
        self.assertEqual(report.level_counts, {"ERROR": 1, "INFO": 3, "WARN": 1})
        self.assertEqual(report.malformed, 3)
        self.assertEqual(report.components["db"].count, 1)
        self.assertEqual(report.components["db"].total, 350)

    def test_average_uses_integer_division(self) -> None:
        report = build_report(["2026-01-05 INFO web 10", "2026-01-05 INFO web 5"])
        self.assertEqual(report.components["web"].average, 7)

    def test_top_three_ties_broken_by_name(self) -> None:
        lines = [
            "2026-01-05 INFO b 100",
            "2026-01-05 INFO a 100",
            "2026-01-05 INFO c 100",
            "2026-01-05 INFO d 10",
        ]
        self.assertEqual(top_slowest_components(build_report(lines)), ["a", "b", "c"])

    def test_top_three_highest_first(self) -> None:
        self.assertEqual(top_slowest_components(build_report(SAMPLE)), ["auth", "db", "web"])


if __name__ == "__main__":
    main()
    unittest.main(argv=["logs.py"], exit=False)
