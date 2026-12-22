"""Reading command lines and writing numbers, dates and tables."""
import datetime
import re
from dataclasses import dataclass, field

from model import Failure, Money

EPOCH = datetime.date(1970, 1, 1).toordinal()


@dataclass
class Args:
    """A command line: its words, and its options `key=value`."""
    words: list[str] = field(default_factory=list)
    options: dict[str, str] = field(default_factory=dict)


def parse_args(line: str) -> Args:
    """Splits at spaces. Double quotes keep spaces, anywhere in a word: name="Big saw"."""
    a = Args()
    word = ""
    quoted = False
    started = False
    for ch in line + " ":
        if ch == '"':
            quoted = not quoted
            started = True
        elif ch.isspace() and not quoted:
            if started:
                add_word(a, word)
            word = ""
            started = False
        else:
            word += ch
            started = True
    if quoted:
        raise Failure("a quote is not closed")
    return a


def add_word(a: Args, word: str) -> None:
    m = re.fullmatch(r"([A-Za-z]+)=(.*)", word, re.DOTALL)
    if m:
        a.options[m[1]] = m[2]
    else:
        a.words.append(word)


def check_args(a: Args, least: int, most: int, options: list[str], usage: str) -> None:
    """Fails when there are fewer words than the usage needs, or options it does not have."""
    if not least <= len(a.words) <= most or any(k not in options for k in a.options):
        raise Failure(f"usage: {usage}")


def parse_number(text: str, what: str) -> int:
    if not re.fullmatch(r"[0-9]{1,9}", text):
        raise Failure(f"bad {what} {text}")
    return int(text)


def parse_money(text: str) -> int:
    m = re.fullmatch(r"([0-9]{1,9})(?:\.([0-9]{1,2}))?", text)
    if not m:
        raise Failure(f"bad amount {text}")
    return int(m[1]) * 100 + int((m[2] or "").ljust(2, "0"))


def cents_text(cents: int) -> str:
    n = abs(cents)
    sign = "-" if cents < 0 else ""
    return f"{sign}{n // 100}.{n % 100:02d}"


def money(amount: Money) -> str:
    return " + ".join(cents_text(v) + ("" if k == "EUR" else f" {k}") for k, v in amount.parts()) or "0.00"


def parse_currency(text: str) -> str:
    if not re.fullmatch("[A-Z]{3}", text):
        raise Failure(f"bad currency {text}")
    return text


def parse_day(text: str) -> int:
    """The number of a day: 2026-01-01 is 20454."""
    try:
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text):
            raise ValueError
        return datetime.date.fromisoformat(text).toordinal() - EPOCH
    except ValueError:
        raise Failure(f"bad date {text}") from None


def day_text(day: int) -> str:
    return datetime.date.fromordinal(day + EPOCH).isoformat()


def table(rows: list[list[str]]) -> str:
    """Lines of cells in columns, two spaces apart, without spaces at the end of a line."""
    if not rows:
        return "nothing"
    widths = [max(len(cell) for cell in column) for column in zip(*rows)]
    return "\n".join("".join(cell.ljust(w + 2) for cell, w in zip(row, widths)).strip() for row in rows)
