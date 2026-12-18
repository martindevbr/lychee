from __future__ import annotations

import unittest
from collections.abc import Iterable
from dataclasses import dataclass, field

LEVELS: tuple[str, ...] = ("INFO", "WARN", "ERROR")


class LogParseError(ValueError):
    """Raised when a log line is malformed."""


@dataclass(frozen=True)
class LogLine:
    date: str
    level: str
    component: str
    duration_ms: int


@dataclass
class ComponentStats:
    count: int = 0
    total: int = 0

    @property
    def average(self) -> int:
        return self.total // self.count if self.count else 0


@dataclass
class Report:
    level_counts: dict[str, int] = field(default_factory=dict)
    components: dict[str, ComponentStats] = field(default_factory=dict)
    malformed: int = 0


def parse_line(line: str) -> LogLine:
    parts = line.split()
    if len(parts) != 4:
        raise LogParseError(f"expected 4 fields, got {len(parts)}: {line!r}")
    date, level, component, duration = parts
    if level not in LEVELS:
        raise LogParseError(f"unknown level {level!r}: {line!r}")
    try:
        duration_ms = int(duration)
    except ValueError:
        raise LogParseError(f"non-numeric duration {duration!r}: {line!r}") from None
    return LogLine(date, level, component, duration_ms)


def build_report(lines: Iterable[str]) -> Report:
    report = Report(level_counts={lvl: 0 for lvl in LEVELS})
    for line in lines:
        try:
            entry = parse_line(line)
        except LogParseError:
            report.malformed += 1
            continue
        report.level_counts[entry.level] += 1
        stats = report.components.setdefault(entry.component, ComponentStats())
        stats.count += 1
        stats.total += entry.duration_ms
    return report


def top_slowest(report: Report, n: int = 3) -> list[str]:
    """Names of the n components with the highest average, ties broken by name."""
    ranked = sorted(report.components.items(), key=lambda kv: (-kv[1].average, kv[0]))
    return [name for name, _ in ranked[:n]]


def format_report(report: Report) -> str:
    out = ["Lines per level:"]
    for lvl in LEVELS:
        out.append(f"  {lvl}: {report.level_counts[lvl]}")
    out.append("Components (count, total ms, avg ms):")
    for name in sorted(report.components):
        stats = report.components[name]
        out.append(f"  {name}: {stats.count}, {stats.total}, {stats.average}")
    out.append(f"Malformed lines skipped: {report.malformed}")
    return "\n".join(out)


SAMPLE: list[str] = [
    "2026-01-05 INFO db 120",
    "2026-01-05 ERROR db 350",
    "2026-01-05 WARN api 80",
    "2026-01-05 INFO api 90",
    "2026-01-05 INFO cache 5",
    "2026-01-05 FATAL web 10",
    "2026-01-05 INFO web abc",
    "2026-01-06 WARN web 300",
]


class LogsTests(unittest.TestCase):
    def test_parse_valid_line(self) -> None:
        self.assertEqual(
            parse_line("2026-01-05 ERROR db 350"),
            LogLine("2026-01-05", "ERROR", "db", 350),
        )

    def test_wrong_field_count(self) -> None:
        with self.assertRaisesRegex(LogParseError, "expected 4 fields, got 3"):
            parse_line("2026-01-05 ERROR db")

    def test_non_numeric_duration(self) -> None:
        with self.assertRaisesRegex(LogParseError, "non-numeric duration 'abc'"):
            parse_line("2026-01-05 INFO web abc")

    def test_unknown_level(self) -> None:
        with self.assertRaisesRegex(LogParseError, "unknown level 'FATAL'"):
            parse_line("2026-01-05 FATAL web 10")

    def test_report_counts_and_skips_malformed(self) -> None:
        report = build_report(SAMPLE)
        self.assertEqual(report.level_counts, {"INFO": 3, "WARN": 2, "ERROR": 1})
        self.assertEqual(report.malformed, 2)
        self.assertEqual(report.components["db"].count, 2)
        self.assertEqual(report.components["web"].count, 1)

    def test_average_uses_integer_division(self) -> None:
        report = build_report(["2026-01-05 INFO x 10", "2026-01-05 INFO x 5"])
        self.assertEqual(report.components["x"].total, 15)
        self.assertEqual(report.components["x"].average, 7)

    def test_top_slowest_ties_by_name(self) -> None:
        lines = [
            "2026-01-05 INFO b 100",
            "2026-01-05 INFO a 100",
            "2026-01-05 INFO c 100",
            "2026-01-05 INFO d 1",
        ]
        self.assertEqual(top_slowest(build_report(lines)), ["a", "b", "c"])

    def test_top_slowest_highest_first(self) -> None:
        report = build_report(SAMPLE)
        self.assertEqual(top_slowest(report), ["web", "db", "api"])


def main() -> None:
    print(format_report(build_report(SAMPLE)))


if __name__ == "__main__":
    main()
