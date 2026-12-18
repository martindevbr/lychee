from dataclasses import dataclass

LIMIT = 3


@dataclass
class Item:
    name: str
    qty: int


def total(items: list[Item]) -> int:
    return sum(it.qty for it in items)


def find_item(items: list[Item], name: str) -> Item | None:
    for it in items:
        if it.name == name:
            return it
    return None


def parse_item(line: str) -> Item:
    parts = line.split("=")
    if len(parts) != 2:
        raise ValueError(f"bad line: {line}")
    return Item(name=parts[0].strip(), qty=int(parts[1].strip()))


def main() -> None:
    try:
        with open("stock.txt") as f:
            data = f.read()
    except OSError:
        data = "nuts=4\nbolts=9"
    items: list[Item] = []
    for line in data.split("\n"):
        try:
            items.append(parse_item(line))
        except ValueError as e:
            print(f"skipped: {e}")
            continue
    b = find_item(items, "bolts")
    if b is not None:
        print(f"bolts: {b.qty}")
    print(f"total={total(items)} over_limit={total(items) > LIMIT}")


def test_total() -> None:
    assert total([Item(name="a", qty=2), Item(name="b", qty=3)]) == 5
    assert parse_item("x = 7").qty == 7


if __name__ == "__main__":
    main()
