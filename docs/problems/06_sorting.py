"""Sorting with ties: by score (highest first) then name, a stable sort by team, and ranks."""
from collections import namedtuple

Player = namedtuple("Player", "id name score team", defaults=(0, "", 0, 0))


def next_seed(s):
    return (s * 1103515245 + 12345) % 2147483648


def by_score_then_name(ps):
    ps.sort(key=lambda p: (-p.score, p.name))


def ranks(scores):
    """Equal scores share a rank and the next rank skips: 1, 2, 2, 4."""
    out = []
    for i, s in enumerate(scores):
        out.append(out[-1] if i > 0 and s == scores[i - 1] else i + 1)
    return out


def checksum(ps):
    return sum(i * p.id for i, p in enumerate(ps, 1))


def show(p):
    return f"{p.name} {p.score} team {p.team}"


def test_score_then_name():
    ps = [Player(name="bo", score=5), Player(name="al", score=5), Player(name="cy", score=9)]
    by_score_then_name(ps)
    assert [p.name for p in ps] == ["cy", "al", "bo"]


def test_stable():
    ps = [Player(1, team=2), Player(2, team=1), Player(3, team=2), Player(4, team=1)]
    ps.sort(key=lambda p: p.team)
    assert [p.id for p in ps] == [2, 4, 1, 3]


def test_ranks():
    assert ranks([9, 7, 7, 7, 3, 3, 1]) == [1, 2, 2, 2, 5, 5, 7]
    assert ranks([]) == []


if __name__ == "__main__":
    s = 7
    ps = []
    for i in range(50000):
        a = next_seed(s)
        b = next_seed(a)
        s = next_seed(b)
        ps.append(Player(i, f"p{(a >> 16) % 5000}", (b >> 16) % 1000, (s >> 16) % 8))

    by_score_then_name(ps)
    print("by score, then name:")
    for p in ps[:5]:
        print(f"  {show(p)}")
    print(f"  checksum {checksum(ps)}")

    r = ranks([p.score for p in ps])
    print("ranks:")
    for i in (0, 1, 2, 3, 4, 5, 6, 1000, 49999):
        print(f"  {r[i]} {show(ps[i])}")
    print(f"  sum {sum(r)}")

    ps.sort(key=lambda p: p.team)
    print("by team, keeping the order inside each team:")
    for p in ps[:5]:
        print(f"  {show(p)}")
    print(f"  checksum {checksum(ps)}")
