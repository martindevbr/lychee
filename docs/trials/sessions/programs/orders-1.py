import json
import sys


def fail(msg):
    print(msg, file=sys.stderr)
    sys.exit(1)


def is_int(x):
    return isinstance(x, int) and not isinstance(x, bool)


def order_value(order):
    """Return the value in cents of a valid order, or None if invalid."""
    items = order.get("items")
    if not isinstance(items, list) or len(items) == 0:
        return None
    subtotal = 0
    for item in items:
        if not isinstance(item, dict):
            return None
        qty = item.get("qty")
        price = item.get("price")
        if not is_int(qty) or qty < 1:
            return None
        if not is_int(price):
            return None
        subtotal += qty * price

    coupon = order.get("coupon")
    discount = 0
    if coupon == "TEN":
        discount = subtotal // 10
    elif coupon == "FIVE":
        discount = min(500, subtotal)
    return subtotal - discount


def main():
    try:
        data = json.load(sys.stdin)
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        fail("error: input is not valid JSON: %s" % e)

    if not isinstance(data, list):
        fail("error: input must be a JSON array of orders")
    for order in data:
        if not isinstance(order, dict):
            fail("error: every order must be a JSON object")

    total = 0
    invalid = []
    customers = {}

    for order in data:
        value = order_value(order)
        if value is None:
            invalid.append(order.get("id"))
            continue
        total += value
        customer = order.get("customer")
        name = customer.get("name") if isinstance(customer, dict) else None
        entry = customers.setdefault(name, {"name": name, "orders": 0, "spent": 0})
        entry["orders"] += 1
        entry["spent"] += value

    ordered = sorted(customers.values(), key=lambda c: (-c["spent"], str(c["name"])))

    result = {"total": total, "customers": ordered, "invalid": invalid}
    sys.stdout.write(json.dumps(result) + "\n")


if __name__ == "__main__":
    main()
