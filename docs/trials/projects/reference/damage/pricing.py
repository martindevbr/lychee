"""What a rental costs."""
from model import Line, Tier


def paid_days(days: int) -> int:
    """A full week costs five days."""
    return days // 7 * 5 + min(days % 7, 5)


def line_price(line: Line, start: int, end: int) -> int:
    return line.units * line.rate * paid_days(end - start + 1)


def rent_price(lines: list[Line], start: int, end: int) -> int:
    return sum(line_price(l, start, end) for l in lines)


def discount_percent(tier: Tier, price: int) -> int:
    """Percent off for a customer; large rentals get 5 more."""
    percent = {Tier.BASIC: 0, Tier.SILVER: 5, Tier.GOLD: 10}[tier]
    if price >= 100000:
        percent += 5
    return percent


def discount(tier: Tier, price: int) -> int:
    """Rounded half up to a cent."""
    return (price * discount_percent(tier, price) + 50) // 100


def late_fee(lines: list[Line], end: int, returned: int) -> int:
    """Each day after the end costs one and a half days, without a discount."""
    late = max(returned - end, 0)
    per_day = sum(l.units * l.rate for l in lines)
    return (per_day * late * 3 + 1) // 2
