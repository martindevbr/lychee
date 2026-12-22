"""Seasons, which make days dearer or cheaper."""
import re

from model import Failure, Season, Store
from text import Args, check_args, day_text, parse_day, table


def season_command(s: Store, a: Args) -> str:
    verb = a.words[1]
    if verb == "add":
        check_args(a, 6, 6, [], "season add NAME FROM TO PERCENT")
        name = a.words[2]
        start, end = parse_day(a.words[3]), parse_day(a.words[4])
        if end < start:
            raise Failure("the end is before the start")
        if not re.fullmatch("-?[0-9]{1,3}", a.words[5]) or not -90 <= int(a.words[5]) <= 500:
            raise Failure(f"bad percent {a.words[5]}")
        if any(x.name == name for x in s.seasons):
            raise Failure(f"season {name} exists")
        for x in s.seasons:
            if x.start <= end and start <= x.end:
                raise Failure(f"{name} overlaps {x.name}")
        s.seasons.append(Season(name, start, end, int(a.words[5])))
        s.seasons.sort(key=lambda x: x.start)
        return f"season {name}"
    if verb == "list":
        check_args(a, 2, 2, [], "season list")
        return table([[x.name, day_text(x.start), day_text(x.end), f"{x.percent}%"] for x in s.seasons])
    if verb == "drop":
        check_args(a, 3, 3, [], "season drop NAME")
        for x in s.seasons:
            if x.name == a.words[2]:
                s.seasons.remove(x)
                return f"dropped {x.name}"
        raise Failure(f"no season {a.words[2]}")
    raise Failure(f"unknown command season {verb}")
