"""Shortest path in a text maze (breadth-first search)."""

import unittest
from collections import deque
from typing import Optional

Cell = tuple[int, int]
MOVES: tuple[tuple[int, int], ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))


class MazeError(ValueError):
    """Raised when the maze text is malformed or has no solution."""


def _parse(text: str) -> tuple[list[str], Cell, Cell]:
    lines = [line.rstrip("\r") for line in text.splitlines() if line.strip()]
    if not lines:
        raise MazeError("maze is empty")
    width = len(lines[0])
    if any(len(line) != width for line in lines):
        raise MazeError("lines have different lengths")
    starts: list[Cell] = []
    ends: list[Cell] = []
    for r, row in enumerate(lines):
        for c, ch in enumerate(row):
            if ch not in "#.SE":
                raise MazeError(f"unknown character '{ch}' at row {r}, column {c}")
            if ch == "S":
                starts.append((r, c))
            elif ch == "E":
                ends.append((r, c))
    if not starts:
        raise MazeError("maze has no S (start)")
    if len(starts) > 1:
        raise MazeError("maze has more than one S (start)")
    if not ends:
        raise MazeError("maze has no E (end)")
    if len(ends) > 1:
        raise MazeError("maze has more than one E (end)")
    return lines, starts[0], ends[0]


def _search(lines: list[str], start: Cell, end: Cell) -> Optional[dict[Cell, Optional[Cell]]]:
    """Breadth-first search; returns the parent map if E is reachable, else None."""
    parent: dict[Cell, Optional[Cell]] = {start: None}
    queue: deque[Cell] = deque([start])
    while queue:
        current = queue.popleft()
        if current == end:
            return parent
        r, c = current
        for dr, dc in MOVES:
            nr, nc = r + dr, c + dc
            if 0 <= nr < len(lines) and 0 <= nc < len(lines[0]):
                if lines[nr][nc] != "#" and (nr, nc) not in parent:
                    parent[(nr, nc)] = current
                    queue.append((nr, nc))
    return None


def _path(parent: dict[Cell, Optional[Cell]], end: Cell) -> list[Cell]:
    """Cells from S to E (both included), following the parent links back from E."""
    cells: list[Cell] = []
    node: Optional[Cell] = end
    while node is not None:
        cells.append(node)
        node = parent[node]
    cells.reverse()
    return cells


def shortest_path_length(text: str) -> int:
    """Number of moves on a shortest path from S to E."""
    lines, start, end = _parse(text)
    parent = _search(lines, start, end)
    if parent is None:
        raise MazeError("no path from S to E")
    return len(_path(parent, end)) - 1


def solve(text: str) -> str:
    """Return the maze text with the cells of one shortest path marked '*'."""
    lines, start, end = _parse(text)
    parent = _search(lines, start, end)
    if parent is None:
        raise MazeError("no path from S to E")
    grid = [list(row) for row in lines]
    for r, c in _path(parent, end):
        if grid[r][c] == ".":
            grid[r][c] = "*"
    return "\n".join("".join(row) for row in grid)


SAMPLE = """\
#########
#S..#...#
#.#.#.#.#
#.#...#.#
#.#####.#
#......E#
#########"""


def main() -> None:
    print(solve(SAMPLE))
    print("moves:", shortest_path_length(SAMPLE))


class MazeTests(unittest.TestCase):
    def test_sample_length(self) -> None:
        self.assertEqual(shortest_path_length(SAMPLE), 10)

    def test_solve_marks_path(self) -> None:
        solved = solve(SAMPLE)
        self.assertEqual(solved.count("*"), 9)
        self.assertEqual(solved.count("S"), 1)
        self.assertEqual(solved.count("E"), 1)

    def test_first_found_by_going_right_is_not_shortest(self) -> None:
        maze = "\n".join([
            "S..#E",
            ".#.#.",
            ".#...",
        ])
        # Going right then down the left wall-free column is blocked at (0,3); the route is 8 moves.
        self.assertEqual(shortest_path_length(maze), 8)

    def test_no_path(self) -> None:
        maze = "\n".join(["S#E", "###"])
        with self.assertRaisesRegex(MazeError, "no path"):
            shortest_path_length(maze)
        with self.assertRaisesRegex(MazeError, "no path"):
            solve(maze)

    def test_missing_s(self) -> None:
        with self.assertRaisesRegex(MazeError, "no S"):
            shortest_path_length("..E")

    def test_missing_e(self) -> None:
        with self.assertRaisesRegex(MazeError, "no E"):
            shortest_path_length("S..")

    def test_different_line_lengths(self) -> None:
        with self.assertRaisesRegex(MazeError, "different lengths"):
            shortest_path_length("S.E\n..")

    def test_unknown_character(self) -> None:
        with self.assertRaisesRegex(MazeError, "unknown character"):
            solve("S?E")

    def test_empty_maze(self) -> None:
        with self.assertRaisesRegex(MazeError, "empty"):
            shortest_path_length("   \n  ")


if __name__ == "__main__":
    main()
