"""Run with: python -m pytest -q"""
import pytest

from billing import pay_command, status_text
from catalog import customer_command, item_command
from exchange import export_command, import_command
from main import FIRST_DAY, run_line
from model import Charge, Customer, Failure, Invoice, Item, Line, Rental, State, Store, Tier, find_customer, find_item, load_store, save_store
from pricing import discount, late_fee, paid_days, rent_price
from rentals import extend_command, pickup_command, rent_command, return_command
from reports import revenue, use_of_items
from stock import free_units
from text import Args, day_text, money, parse_args, parse_day, parse_money, table


def test_lookups(tmp_path):
    s = Store(1)
    s.items.append(Item("saw", "Saw", "tools", 500, 0, 2))
    s.customers.append(Customer(1, "Ann", None, Tier.GOLD))
    assert find_item(s, "saw").name == "Saw"
    assert find_customer(s, 1).tier == Tier.GOLD
    with pytest.raises(Failure, match="no item axe"):
        find_item(s, "axe")
    save_store(s, str(tmp_path / "s.json"))
    assert load_store(str(tmp_path / "s.json"), 1) == s


def test_command_lines():
    a = parse_args('item add "big saw" group=tools name="A b" =x')
    assert a.words == ["item", "add", "big saw", "=x"]
    assert a.options == {"group": "tools", "name": "A b"}
    assert parse_args('say ""').words == ["say", ""]


def test_money_and_days():
    assert [parse_money(t) for t in ("12.5", "7", "0.05")] == [1250, 700, 5]
    assert money(1205) == "12.05" and money(-5) == "-0.05"
    assert day_text(parse_day("2026-02-28") + 1) == "2026-03-01"
    for bad in ("1.234", "-1", "", "1."):
        with pytest.raises(Failure):
            parse_money(bad)


def test_tables():
    assert table([["a", "bcd"], ["efg", ""]]) == "a    bcd\nefg"
    assert table([]) == "nothing"


def test_weeks_are_cheaper():
    assert [paid_days(n) for n in (1, 5, 6, 7, 8, 14)] == [1, 5, 5, 5, 6, 10]
    assert rent_price([Line("a", 2, 100), Line("b", 1, 50)], 10, 12) == 750


def test_discounts_and_late_fees():
    assert discount(Tier.BASIC, 5000) == 0 and discount(Tier.SILVER, 5000) == 250 and discount(Tier.GOLD, 5) == 1
    assert discount(Tier.BASIC, 100000) == 5000 and discount(Tier.GOLD, 100000) == 15000
    lines = [Line("a", 1, 333)]
    assert [late_fee(lines, 10, day) for day in (10, 11, 8)] == [0, 500, 0]


def test_changing_an_item_is_all_or_nothing():
    s = Store(1)
    item_command(s, parse_args('item add saw "Big saw" rate=5 units=3'))
    with pytest.raises(Failure, match="bad number x"):
        item_command(s, parse_args("item set saw rate=9 units=x"))
    assert s.items == [Item("saw", "Big saw", "other", 500, 0, 3)]


def test_customers():
    s = Store(1)
    assert customer_command(s, parse_args("customer add Ann tier=gold email=a@x.io")) == "customer 1"
    assert customer_command(s, parse_args("customer set 1 email=")) == "customer 1"
    assert customer_command(s, parse_args("customer list")) == "1  Ann  gold  -"


def test_free_units():
    s = Store(10)
    saw = Item("saw", "", "", 1, 0, 3)
    s.items.append(saw)
    s.rentals.append(Rental(1, 1, 10, 12, [Line("saw", 2, 1)], State.BOOKED))
    s.rentals.append(Rental(2, 1, 5, 8, [Line("saw", 1, 1)], State.OUT))
    assert free_units(s, saw, 9, 9, 0) == 2
    assert free_units(s, saw, 9, 10, 0) == 0
    assert free_units(s, saw, 11, 13, 0) == 1
    assert free_units(s, saw, 11, 13, 1) == 3


@pytest.fixture
def shop():
    """A shop on day 100 with a booked rental of two saws for three days."""
    s = Store(100)
    s.items.append(Item("saw", "Saw", "tools", 1000, 5000, 2))
    s.customers.append(Customer(1, "Ann", None, Tier.SILVER))
    s.rentals.append(Rental(1, 1, 100, 102, [Line("saw", 2, 1000)], State.BOOKED))
    return s


def test_a_rental_from_booking_to_return(shop):
    assert pickup_command(shop, parse_args("pickup 1")) == "out, deposit 100.00"
    assert extend_command(shop, parse_args("extend 1 1970-04-14")) == "until 1970-04-14, 19.00 more"
    shop.today = 105
    return_command(shop, parse_args("return 1"))
    assert shop.rentals[0].state == State.RETURNED and shop.rentals[0].returned == 105
    assert [x.amount for x in shop.invoices[0].charges] == [8000, -400, 6000]


def test_nothing_free(shop):
    with pytest.raises(Failure, match="only 0 of saw free"):
        rent_command(shop, parse_args("rent 1 1970-04-12 1970-04-14 saw"))
    assert len(shop.rentals) == 1


def test_payments_cover_the_oldest_invoice_first():
    s = Store(30)
    s.customers.append(Customer(1, "Ann", None, Tier.BASIC))
    s.invoices.append(Invoice(1, 1, 0, 10, [Charge("x", "", 1000)]))
    s.invoices.append(Invoice(2, 1, 0, 20, [Charge("x", "", 500)]))
    assert [status_text(s, v) for v in s.invoices] == ["overdue 10.00", "open 5.00"]
    assert pay_command(s, parse_args("pay 1 12 method=card")) == "Ann owes 3.00"
    assert [status_text(s, v) for v in s.invoices] == ["paid", "open 3.00"]
    assert pay_command(s, parse_args("pay 1 4")) == "Ann has 1.00 to spare"


def test_revenue_by_group():
    s = Store(50)
    charges = [Charge("Saw x1", "tools", 1000), Charge("Tent x1", "camping", 3000), Charge("discount", "", -400)]
    s.invoices.append(Invoice(1, 1, 0, 40, charges))
    assert revenue(s, parse_args("report revenue 1970-02-01 1970-03-01")) == "camping    30.00\ntools      10.00\ndiscounts  -4.00\ntotal      36.00"
    assert revenue(s, parse_args("report revenue 1970-03-01 1970-03-01")) == "total  0.00"


def test_use_counts_the_days_inside_the_period():
    s = Store(20)
    s.items.append(Item("saw", "", "", 0, 0, 2))
    s.rentals.append(Rental(1, 1, 8, 11, [Line("saw", 1, 0)], State.RETURNED, returned=11))
    s.rentals.append(Rental(2, 1, 11, 12, [Line("saw", 1, 0)], State.CANCELLED))
    assert use_of_items(s, parse_args("report use 1970-01-11 1970-01-20")) == "saw  2 of 20  10%"


def test_a_bad_row_of_an_import_changes_nothing(tmp_path):
    path = tmp_path / "items.csv"
    s = Store(1)
    s.items.append(Item("saw", "Saw", "tools", 100, 0, 1))
    a = Args(["import", str(path)])
    path.write_text('code,name,group,rate,deposit,units\nsaw,"Saw, big",tools,2.5,0,4\naxe,Axe,tools,x,0,1\n')
    with pytest.raises(Failure, match="row 2: bad amount x"):
        import_command(s, a)
    assert s.items[0].rate == 100
    path.write_text('code,name,group,rate,deposit,units\nsaw,"Saw, big",tools,2.5,0,4\naxe,Axe,tools,1,0,1\n')
    assert import_command(s, a) == "1 added, 1 changed"
    assert export_command(s, parse_args("export items")) == 'code,name,group,rate,deposit,units\naxe,Axe,tools,1.00,0.00,1\nsaw,"Saw, big",tools,2.50,0.00,4'


def test_a_day_at_the_shop():
    s = Store(parse_day(FIRST_DAY))
    assert run_line(s, "item add saw Saw rate=10 units=2") == "item saw"
    assert run_line(s, "customer add Ann tier=gold") == "customer 1"
    assert run_line(s, "rent 1 2026-01-02 2026-01-03 saw:2") == "rental 1\nsaw x2 40.00\ndiscount 10% -4.00\ntotal 36.00"
    assert run_line(s, "today 2026-01-02") == "today is 2026-01-02"
    with pytest.raises(Failure, match="today is 2026-01-02"):
        run_line(s, "today 2026-01-01")
    with pytest.raises(Failure, match="unknown command fly"):
        run_line(s, "fly")
