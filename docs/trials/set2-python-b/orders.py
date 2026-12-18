"""Summarize customer orders from JSON text."""

import json
import unittest
from typing import Any, Callable


class OrderError(ValueError):
    """Raised when the order input is invalid."""


def _ten_percent_off(total: float) -> float:
    return total * 0.9


def _five_off(total: float) -> float:
    return max(0.0, total - 5.0)


COUPONS: dict[str, Callable[[float], float]] = {
    "TEN": _ten_percent_off,
    "FIVEOFF": _five_off,
}


def _is_str(value: Any) -> bool:
    return isinstance(value, str)


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_num(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_list(value: Any) -> bool:
    return isinstance(value, list)


def _field(obj: dict[str, Any], key: str, check: Callable[[Any], bool], kind: str, where: str) -> Any:
    if key not in obj:
        raise OrderError(f"{where}: missing field '{key}'")
    if not check(obj[key]):
        raise OrderError(f"{where}: field '{key}' must be {kind}")
    return obj[key]


def parse_orders(text: str) -> list[dict[str, Any]]:
    """Parse and validate the JSON text of a list of orders."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise OrderError(f"invalid JSON: {exc.msg} at line {exc.lineno}") from exc
    if not isinstance(data, list):
        raise OrderError("top level must be a list of orders")
    for i, order in enumerate(data):
        where = f"order {i}"
        if not isinstance(order, dict):
            raise OrderError(f"{where}: must be an object")
        _field(order, "customer", _is_str, "a string", where)
        items = _field(order, "items", _is_list, "a list", where)
        for j, item in enumerate(items):
            item_where = f"{where}, item {j}"
            if not isinstance(item, dict):
                raise OrderError(f"{item_where}: must be an object")
            _field(item, "sku", _is_str, "a string", item_where)
            _field(item, "qty", _is_int, "an integer", item_where)
            _field(item, "price", _is_num, "a number", item_where)
        if "coupon" in order and not _is_str(order["coupon"]):
            raise OrderError(f"{where}: field 'coupon' must be a string")
    return data


def order_total(order: dict[str, Any]) -> float:
    """Return the total of one validated order with its coupon applied."""
    total = float(sum(item["qty"] * item["price"] for item in order["items"]))
    coupon = order.get("coupon")
    if coupon is not None:
        if coupon not in COUPONS:
            raise OrderError(f"unknown coupon '{coupon}' in order for '{order['customer']}'")
        total = COUPONS[coupon](total)
    return total


def summarize(text: str) -> str:
    """Return a JSON list of per-customer order counts and totals, highest total first."""
    orders = parse_orders(text)
    per_customer: dict[str, tuple[int, float]] = {}
    for order in orders:
        count, total = per_customer.get(order["customer"], (0, 0.0))
        per_customer[order["customer"]] = (count + 1, total + order_total(order))
    rows = [
        {"customer": name, "orders": count, "total": round(total, 2)}
        for name, (count, total) in per_customer.items()
    ]
    rows.sort(key=lambda row: (-row["total"], row["customer"]))
    return json.dumps(rows, indent=2)


SAMPLE = """[
  {"customer": "ana", "items": [{"sku": "A1", "qty": 2, "price": 9.5}], "coupon": "TEN"},
  {"customer": "bruno", "items": [{"sku": "B2", "qty": 1, "price": 20}], "coupon": "FIVEOFF"},
  {"customer": "ana", "items": [{"sku": "C3", "qty": 3, "price": 4}]},
  {"customer": "carla", "items": [{"sku": "A1", "qty": 1, "price": 15}]}
]"""


def main() -> None:
    print(summarize(SAMPLE))


class OrdersTests(unittest.TestCase):
    def test_happy_path_single_order(self) -> None:
        text = '[{"customer": "ana", "items": [{"sku": "A", "qty": 2, "price": 9.5}]}]'
        self.assertEqual(json.loads(summarize(text)), [{"customer": "ana", "orders": 1, "total": 19.0}])

    def test_ten_coupon(self) -> None:
        text = '[{"customer": "ana", "items": [{"sku": "A", "qty": 10, "price": 1}], "coupon": "TEN"}]'
        self.assertEqual(json.loads(summarize(text))[0]["total"], 9.0)

    def test_fiveoff_coupon(self) -> None:
        text = '[{"customer": "ana", "items": [{"sku": "A", "qty": 1, "price": 20}], "coupon": "FIVEOFF"}]'
        self.assertEqual(json.loads(summarize(text))[0]["total"], 15.0)

    def test_fiveoff_never_below_zero(self) -> None:
        text = '[{"customer": "ana", "items": [{"sku": "A", "qty": 1, "price": 3}], "coupon": "FIVEOFF"}]'
        self.assertEqual(json.loads(summarize(text))[0]["total"], 0.0)

    def test_sorting_ties_by_customer_name(self) -> None:
        text = (
            '[{"customer": "zoe", "items": [{"sku": "A", "qty": 1, "price": 10}]},'
            ' {"customer": "ben", "items": [{"sku": "A", "qty": 1, "price": 10}]}]'
        )
        names = [row["customer"] for row in json.loads(summarize(text))]
        self.assertEqual(names, ["ben", "zoe"])

    def test_groups_and_counts_orders(self) -> None:
        rows = json.loads(summarize(SAMPLE))
        self.assertEqual(rows[0], {"customer": "ana", "orders": 2, "total": 29.1})
        self.assertEqual([r["customer"] for r in rows], ["ana", "bruno", "carla"])

    def test_invalid_json(self) -> None:
        with self.assertRaisesRegex(OrderError, "invalid JSON"):
            summarize("[")

    def test_missing_field(self) -> None:
        with self.assertRaisesRegex(OrderError, "missing field 'customer'"):
            summarize('[{"items": []}]')

    def test_wrong_type(self) -> None:
        text = '[{"customer": "ana", "items": [{"sku": "A", "qty": "2", "price": 1}]}]'
        with self.assertRaisesRegex(OrderError, "field 'qty' must be an integer"):
            summarize(text)

    def test_unknown_coupon(self) -> None:
        text = '[{"customer": "ana", "items": [{"sku": "A", "qty": 1, "price": 1}], "coupon": "BOGUS"}]'
        with self.assertRaisesRegex(OrderError, "unknown coupon 'BOGUS'"):
            summarize(text)


if __name__ == "__main__":
    main()
