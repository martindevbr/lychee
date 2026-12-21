"""lcm of 1..40, and a list of fractions reduced and added exactly."""
import math
from fractions import Fraction


def show(f):
    return f"{f.numerator}/{f.denominator}"


def lcm_upto(n):
    return math.lcm(*range(1, n + 1))


def test_fractions():
    assert Fraction(6, 8) == Fraction(3, 4)
    assert Fraction(1, 2) + Fraction(1, 3) == Fraction(5, 6)
    assert Fraction(1, 6) + Fraction(1, 3) == Fraction(1, 2)
    assert show(Fraction(10, 5)) == "2/1"


def test_lcm():
    assert lcm_upto(10) == 2520
    assert math.gcd(84, 36) == 12


if __name__ == "__main__":
    print(f"lcm of 1..40: {lcm_upto(40)}")
    fracs = [Fraction((i * 37 + 11) % 97 + 1, (i * i * 7 + 3) % 23 + 2) for i in range(1, 31)]
    print("first:", " ".join(map(show, fracs[:8])))
    print(f"sum of {len(fracs)} fractions: {show(sum(fracs))}")
