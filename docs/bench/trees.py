# The same work as trees.lych. A leaf is None. python trees.py
class Node:
    __slots__ = ("left", "right")

    def __init__(self, left, right):
        self.left = left
        self.right = right


def make_tree(d):
    if d == 0:
        return None
    return Node(make_tree(d - 1), make_tree(d - 1))


def count(t):
    if t is None:
        return 1
    return 1 + count(t.left) + count(t.right)


def main():
    total = 0
    for _ in range(40):
        t = make_tree(16)
        total += count(t)
    print(total)


main()
