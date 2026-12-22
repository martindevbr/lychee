"""The back office of a shop that rents things out. Reads one command per line from standard
input and prints an answer for each. README.md lists the commands."""
import sys

from billing import balance_command, invoice_command, invoices_command, pay_command, statement_command
from catalog import customer_command, item_command
from exchange import export_command, find_command, import_command
from model import Failure, Store, load_store, save_store
from rentals import cancel_command, extend_command, pickup_command, quote_command, rent_command, rental_command, return_command
from reports import report_command
from seasons import season_command
from stock import calendar_command, free_command
from text import Args, check_args, day_text, parse_args, parse_day

FIRST_DAY = "2026-01-01"  # The first day of a new file.


def today_command(s: Store, a: Args) -> str:
    """Days only go forward."""
    check_args(a, 1, 2, [], "today [DATE]")
    if len(a.words) == 2:
        day = parse_day(a.words[1])
        if day < s.today:
            raise Failure(f"today is {day_text(s.today)}")
        s.today = day
    return f"today is {day_text(s.today)}"


COMMANDS = {
    "today": today_command,
    "free": free_command,
    "calendar": calendar_command,
    "quote": quote_command,
    "rent": rent_command,
    "pickup": pickup_command,
    "extend": extend_command,
    "return": return_command,
    "cancel": cancel_command,
    "invoice": invoice_command,
    "invoices": invoices_command,
    "pay": pay_command,
    "balance": balance_command,
    "statement": statement_command,
    "export": export_command,
    "import": import_command,
    "find": find_command,
}

# These have a second word.
GROUPS = {
    "item": item_command,
    "customer": customer_command,
    "rental": rental_command,
    "report": report_command,
    "season": season_command,
}


def run_line(s: Store, line: str) -> str:
    a = parse_args(line)
    if not a.words:
        raise Failure("unknown command")
    c = a.words[0]
    if c in COMMANDS:
        return COMMANDS[c](s, a)
    if c in GROUPS and len(a.words) > 1:
        return GROUPS[c](s, a)
    raise Failure(f"unknown command {c}")


def main() -> None:
    path = sys.argv[1] if len(sys.argv) > 1 else "depot.json"
    try:
        s = load_store(path, parse_day(FIRST_DAY))
    except Failure as e:
        sys.exit(f"error: {e}")
    for line in sys.stdin:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        try:
            print(run_line(s, line))
        except Failure as e:
            print(f"error: {e}")
    save_store(s, path)


if __name__ == "__main__":
    main()
