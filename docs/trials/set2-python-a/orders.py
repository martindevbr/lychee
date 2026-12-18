"""Order totals per customer, with coupons, read from JSON text."""

import json
import unittest
from typing import Any, Callable


class OrderError(ValueError):
    """Raised when the order input is malformed."""


def _ten_percent_off(total: float) -> float:
    return total * 0.9


def _five_off(total: float) -> float:
    return max(0.0, total - 5.0)


COUPONS: dict[str, Callable[[float], float]] = {
    "TEN": _ten_percent_off,
    "FIVEOFF": _five_off,
}


def _field(obj: dict[str, Any], key: str, kind: Any, where: str) -> Any:
    if key not in obj:
        raise OrderError(f"{where}: missing field '{key}'")
    value = obj[key]
    if isinstance(value, bool) or not isinstance(value, kind):
        raise OrderError(f"{where}: field '{key}' has the wrong type")
    return value


def parse_orders(text: str) -> list[dict[str, Any]]:
    """Parse and validate the JSON text; raise OrderError on any problem."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise OrderError(f"invalid JSON: {exc.msg} at position {exc.pos}") from exc
    if not isinstance(data, list):
        raise OrderError("top level must be a list of orders")
    for index, order in enumerate(data):
        where = f"order {index}"
        if not isinstance(order, dict):
            raise OrderError(f"{where}: must be an object")
        _field(order, "customer", str, where)
        items = _field(order, "items", list, where)
        for j, item in enumerate(items):
            item_where = f"{where}, item {j}"
            if not isinstance(item, dict):
                raise OrderError(f"{item_where}: must be an object")
            _field(item, "sku", str, item_where)
            _field(item, "qty", int, item_where)
            _field(item, "price", (int, float), item_where)
        if "coupon" in order:
            _field(order, "coupon", str, where)
    return data


def order_total(order: dict[str, Any]) -> float:
    """Sum of qty * price, with the order's coupon applied if it has one."""
    subtotal = float(sum(item["qty"] * item["price"] for item in order["items"]))
    coupon = order.get("coupon")
    if coupon is None:
        return subtotal
    if coupon not in COUPONS:
        raise OrderError(f"unknown coupon '{coupon}'")
    return COUPONS[coupon](subtotal)


def summarize(text: str) -> str:
    """Return a JSON list of per-customer rows, sorted by total desc then name."""
    per_customer: dict[str, dict[str, Any]] = {}
    for order in parse_orders(text):
        name = order["customer"]
        entry = per_customer.setdefault(name, {"customer": name, "orders": 0, "total": 0.0})
        entry["orders"] += 1
        entry["total"] += order_total(order)
    rows = [
        {"customer": e["customer"], "orders": e["orders"], "total": round(e["total"], 2)}
        for e in per_customer.values()
    ]
    rows.sort(key=lambda r: (-r["total"], r["customer"]))
    return json.dumps(rows, indent=2)


SAMPLE = json.dumps([
    {"customer": "ana", "items": [{"sku": "A1", "qty": 2, "price": 9.5}], "coupon": "TEN"},
    {"customer": "bruno", "items": [{"sku": "B2", "qty": 1, "price": 20.0}]},
    {"customer": "ana", "items": [{"sku": "C3", "qty": 3, "price": 4.0}], "coupon": "FIVEOFF"},
    {"customer": "carla", "items": [{"sku": "D4", "qty": 1, "price": 5.0}], "coupon": "FIVEOFF"},
])


def main() -> None:
    print(summarize(SAMPLE))


class OrdersTests(unittest.TestCase):
    def test_happy_path_sample(self) -> None:
        rows = json.loads(summarize(SAMPLE))
        self.assertEqual(rows[0], {"customer": "ana", "orders": 2, "total": 24.1})
        self.assertEqual(rows[1], {"customer": "bruno", "orders": 1, "total": 20.0})
        self.assertEqual(rows[2], {"customer": "carla", "orders": 1, "total": 0.0})

    def test_ten_coupon(self) -> None:
        order = {"customer": "x", "items": [{"sku": "A", "qty": 2, "price": 10}], "coupon": "TEN"}
        self.assertAlmostEqual(order_total(order), 18.0)

    def test_fiveoff_coupon(self) -> None:
        order = {"customer": "x", "items": [{"sku": "A", "qty": 1, "price": 12}], "coupon": "FIVEOFF"}
        self.assertAlmostEqual(order_total(order), 7.0)

    def test_fiveoff_never_below_zero(self) -> None:
        order = {"customer": "x", "items": [{"sku": "A", "qty": 1, "price": 3}], "coupon": "FIVEOFF"}
        self.assertEqual(order_total(order), 0.0)

    def test_sorting_ties_by_customer_name(self) -> None:
        text = json.dumps([
            {"customer": "zoe", "items": [{"sku": "A", "qty": 1, "price": 10}]},
            {"customer": "bia", "items": [{"sku": "A", "qty": 1, "price": 10}]},
            {"customer": "meg", "items": [{"sku": "A", "qty": 2, "price": 10}]},
        ])
        names = [r["customer"] for r in json.loads(summarize(text))]
        self.assertEqual(names, ["meg", "bia", "zoe"])

    def test_error_invalid_json(self) -> None:
        with self.assertRaisesRegex(OrderError, "invalid JSON"):
            summarize("[{'customer': ")

    def test_error_missing_field(self) -> None:
        text = json.dumps([{"customer": "ana"}])
        with self.assertRaisesRegex(OrderError, "missing field 'items'"):
            summarize(text)

    def test_error_wrong_type(self) -> None:
        text = json.dumps([{"customer": "ana", "items": [{"sku": "A", "qty": "2", "price": 1}]}])
        with self.assertRaisesRegex(OrderError, "field 'qty' has the wrong type"):
            summarize(text)

    def test_error_unknown_coupon(self) -> None:
        text = json.dumps([{"customer": "ana", "items": [{"sku": "A", "qty": 1, "price": 1}], "coupon": "NOPE"}])
        with self.assertRaisesRegex(OrderError, "unknown coupon 'NOPE'"):
            summarize(text)


if __name__ == "__main__":
    main()
