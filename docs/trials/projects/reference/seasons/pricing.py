"""What a rental costs."""
from model import Line, Season, Tier


def day_price(seasons: list[Season], line: Line, day: int) -> int:
    percent = next((x.percent for x in seasons if x.start <= day <= x.end), 0)
    return (line.units * line.rate * (100 + percent) + 50) // 100


def line_price(seasons: list[Season], line: Line, start: int, end: int) -> int:
    total = 0
    for first in range(start, end + 1, 7):
        days = [day_price(seasons, line, d) for d in range(first, min(first + 7, end + 1))]
        total += sum(sorted(days, reverse=True)[:5])
    return total


def rent_price(seasons: list[Season], lines: list[Line], start: int, end: int) -> int:
    return sum(line_price(seasons, l, start, end) for l in lines)


def discount_percent(tier: Tier, price: int) -> int:
    percent = {Tier.BASIC: 0, Tier.SILVER: 5, Tier.GOLD: 10}[tier]
    if price >= 100000:
        percent += 5
    return percent


def discount(tier: Tier, price: int) -> int:
    return (price * discount_percent(tier, price) + 50) // 100


def late_fee(seasons: list[Season], lines: list[Line], end: int, returned: int) -> int:
    total = sum(day_price(seasons, l, d) for l in lines for d in range(end + 1, returned + 1))
    return (total * 3 + 1) // 2
