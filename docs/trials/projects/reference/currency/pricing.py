"""What a rental costs."""
from model import Line, Money, Tier, total


def paid_days(days: int) -> int:
    return days // 7 * 5 + min(days % 7, 5)


def line_price(line: Line, start: int, end: int) -> Money:
    return Money({line.currency: line.units * line.rate * paid_days(end - start + 1)})


def rent_price(lines: list[Line], start: int, end: int) -> Money:
    return total(line_price(l, start, end) for l in lines)


def discount_percent(tier: Tier, price: int) -> int:
    percent = {Tier.BASIC: 0, Tier.SILVER: 5, Tier.GOLD: 10}[tier]
    if price >= 100000:
        percent += 5
    return percent


def discount(tier: Tier, price: Money) -> Money:
    return Money({k: (v * discount_percent(tier, v) + 50) // 100 for k, v in price.items()})


def late_fee(lines: list[Line], end: int, returned: int) -> Money:
    late = max(returned - end, 0)
    per_day = total(Money({l.currency: l.units * l.rate}) for l in lines)
    return Money({k: (v * late * 3 + 1) // 2 for k, v in per_day.items()})
