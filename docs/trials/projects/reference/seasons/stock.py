"""How many units of an item are free."""
from model import Failure, Item, Rental, State, Store, find_item
from text import Args, check_args, day_text, parse_day, parse_number, table


def holds(s: Store, r: Rental, day: int) -> bool:
    """Whether the rental holds its units on this day. Units that are late stay out until they
    come back, so a rental that is out holds them up to today at least."""
    if r.state == State.BOOKED:
        return r.start <= day <= r.end
    if r.state == State.OUT:
        return r.start <= day <= max(r.end, s.today)
    return False


def units_in(r: Rental, code: str) -> int:
    return sum(l.units for l in r.lines if l.code == code)


def held_units(s: Store, code: str, day: int, but: int) -> int:
    """Units held on a day by all rentals but the one with the number `but`."""
    return sum(units_in(r, code) for r in s.rentals if r.id != but and holds(s, r, day))


def free_units(s: Store, it: Item, start: int, end: int, but: int) -> int:
    """The fewest free units on any day from start to end."""
    return min(it.units - held_units(s, it.code, day, but) for day in range(start, end + 1))


def free_command(s: Store, a: Args) -> str:
    check_args(a, 4, 4, [], "free CODE FROM TO")
    it = find_item(s, a.words[1])
    start = parse_day(a.words[2])
    end = parse_day(a.words[3])
    if end < start:
        raise Failure("the end is before the start")
    return f"{max(free_units(s, it, start, end, 0), 0)} of {it.units} free"


def calendar_command(s: Store, a: Args) -> str:
    """One line per day: the free units and the rentals that hold the others."""
    check_args(a, 4, 4, [], "calendar CODE FROM DAYS")
    it = find_item(s, a.words[1])
    start = parse_day(a.words[2])
    days = parse_number(a.words[3], "number")
    if not 1 <= days <= 62:
        raise Failure(f"bad number {days}")
    rows = []
    for day in range(start, start + days):
        holders = [f"#{r.id}" for r in s.rentals if holds(s, r, day) and units_in(r, it.code) > 0]
        rows.append([day_text(day), str(it.units - held_units(s, it.code, day, 0)), " ".join(holders)])
    return table(rows)
