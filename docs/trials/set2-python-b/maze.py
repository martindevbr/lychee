"""Shortest path in a text maze, found with breadth-first search."""

import unittest
from collections import deque
from typing import Optional

Cell = tuple[int, int]
DIRECTIONS: tuple[tuple[int, int], ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))


class MazeError(ValueError):
    """Raised when the maze text is malformed or unsolvable."""


def _parse(text: str) -> tuple[list[list[str]], Cell, Cell]:
    lines = text.splitlines()
    if not lines:
        raise MazeError("maze is empty")
    width = len(lines[0])
    if any(len(line) != width for line in lines):
        raise MazeError("maze lines have different lengths")
    grid = [list(line) for line in lines]
    starts: list[Cell] = []
    ends: list[Cell] = []
    for r, row in enumerate(grid):
        for c, ch in enumerate(row):
            if ch == "S":
                starts.append((r, c))
            elif ch == "E":
                ends.append((r, c))
            elif ch not in "#.":
                raise MazeError(f"unknown character {ch!r} at line {r + 1}, column {c + 1}")
    if not starts:
        raise MazeError("maze has no S")
    if not ends:
        raise MazeError("maze has no E")
    if len(starts) > 1:
        raise MazeError("maze has more than one S")
    if len(ends) > 1:
        raise MazeError("maze has more than one E")
    return grid, starts[0], ends[0]


def _search(grid: list[list[str]], start: Cell, end: Cell) -> dict[Cell, Optional[Cell]]:
    """Breadth-first search; returns the parent map of every reached cell."""
    parent: dict[Cell, Optional[Cell]] = {start: None}
    queue: deque[Cell] = deque([start])
    while queue:
        r, c = queue.popleft()
        if (r, c) == end:
            break
        for dr, dc in DIRECTIONS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < len(grid) and 0 <= nc < len(grid[0]):
                if grid[nr][nc] != "#" and (nr, nc) not in parent:
                    parent[(nr, nc)] = (r, c)
                    queue.append((nr, nc))
    return parent


def _path(text: str) -> list[Cell]:
    grid, start, end = _parse(text)
    parent = _search(grid, start, end)
    if end not in parent:
        raise MazeError("no path from S to E")
    path: list[Cell] = []
    cell: Optional[Cell] = end
    while cell is not None:
        path.append(cell)
        cell = parent[cell]
    path.reverse()
    return path


def shortest_length(text: str) -> int:
    """Return the number of moves on a shortest path from S to E."""
    return len(_path(text)) - 1


def mark_path(text: str) -> str:
    """Return the maze text with the cells of one shortest path marked '*'."""
    path = _path(text)
    grid = [list(line) for line in text.splitlines()]
    for r, c in path[1:-1]:
        grid[r][c] = "*"
    return "\n".join("".join(row) for row in grid)


SAMPLE = """#########
#S..#...#
#.#.#.#.#
#.#...#E#
#########"""


def main() -> None:
    print(mark_path(SAMPLE))
    print(f"length: {shortest_length(SAMPLE)}")


class MazeTests(unittest.TestCase):
    def test_straight_corridor(self) -> None:
        self.assertEqual(shortest_length("S..E"), 3)

    def test_shortest_path_goes_down_first(self) -> None:
        maze = "S.#E\n..#.\n...."
        self.assertEqual(shortest_length(maze), 7)

    def test_marked_path_takes_short_route(self) -> None:
        marked = mark_path("S.#E\n..#.\n....")
        self.assertEqual(marked.count("*"), 6)
        self.assertEqual(marked.splitlines()[0], "S.#E")
        self.assertEqual(marked.splitlines()[1], "*.#*")

    def test_no_path(self) -> None:
        with self.assertRaisesRegex(MazeError, "no path"):
            shortest_length("S#E")

    def test_missing_s(self) -> None:
        with self.assertRaisesRegex(MazeError, "no S"):
            shortest_length("..E")

    def test_missing_e(self) -> None:
        with self.assertRaisesRegex(MazeError, "no E"):
            mark_path("S..")

    def test_different_line_lengths(self) -> None:
        with self.assertRaisesRegex(MazeError, "different lengths"):
            shortest_length("S..\n.E")

    def test_unknown_character(self) -> None:
        with self.assertRaisesRegex(MazeError, "unknown character 'x'"):
            shortest_length("S.xE")

    def test_empty_maze(self) -> None:
        with self.assertRaisesRegex(MazeError, "empty"):
            shortest_length("")


if __name__ == "__main__":
    main()
