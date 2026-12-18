struct Maze {
	grid []str
	rows int
	cols int
	sr int
	sc int
	er int
	ec int
}

struct Search {
	dist []int
	prev []int
}

fn parse_maze(text str) !Maze {
	grid := make([]str, 0)
	for l in split(text, "\n") {
		t := trim(l)
		if t != "" {
			append(grid, t)
		}
	}
	if len(grid) == 0 {
		fail "maze is empty"
	}
	cols := len(grid[0])
	for g in grid {
		if len(g) != cols {
			fail "maze lines have different lengths"
		}
	}
	m := Maze{grid: grid, rows: len(grid), cols: cols, sr: -1, sc: -1, er: -1, ec: -1}
	for r in 0..m.rows {
		for c in 0..m.cols {
			ch := grid[r][c]
			if ch == 'S' {
				m.sr = r
				m.sc = c
			}
			if ch == 'E' {
				m.er = r
				m.ec = c
			}
		}
	}
	if m.sr < 0 {
		fail "maze has no S"
	}
	if m.er < 0 {
		fail "maze has no E"
	}
	return m
}

fn search(m Maze) Search {
	n := m.rows * m.cols
	dist := make([]int, n)
	prev := make([]int, n)
	for i in 0..n {
		dist[i] = -1
		prev[i] = -1
	}
	start := m.sr * m.cols + m.sc
	dist[start] = 0
	queue := make([]int, 0)
	append(queue, start)
	head := 0
	dr := [-1, 1, 0, 0]
	dc := [0, 0, -1, 1]
	while head < len(queue) {
		cur := queue[head]
		head += 1
		r := cur / m.cols
		c := cur % m.cols
		for k in 0..4 {
			nr := r + dr[k]
			nc := c + dc[k]
			if nr < 0 || nc < 0 || nr >= m.rows || nc >= m.cols {
				continue
			}
			if m.grid[nr][nc] == '#' {
				continue
			}
			idx := nr * m.cols + nc
			if dist[idx] >= 0 {
				continue
			}
			dist[idx] = dist[cur] + 1
			prev[idx] = cur
			append(queue, idx)
		}
	}
	return Search{dist: dist, prev: prev}
}

fn shortest_len(text str) !int {
	m := parse_maze(text)?
	s := search(m)
	d := s.dist[m.er * m.cols + m.ec]
	if d < 0 {
		fail "no path from S to E"
	}
	return d
}

fn solve(text str) !str {
	m := parse_maze(text)?
	s := search(m)
	goal := m.er * m.cols + m.ec
	if s.dist[goal] < 0 {
		fail "no path from S to E"
	}
	on := make([]bool, m.rows * m.cols)
	cur := goal
	while cur >= 0 {
		on[cur] = true
		cur = s.prev[cur]
	}
	out := make([]str, 0)
	for r in 0..m.rows {
		line := ""
		for c in 0..m.cols {
			ch := m.grid[r][c]
			if ch == '.' && on[r * m.cols + c] {
				line += "*"
			} else {
				line += chr(ch)
			}
		}
		append(out, line)
	}
	return join(out, "\n")
}

fn error_of(text str) str {
	solve(text) catch e {
		return e
	}
	return ""
}

fn main() ! {
	maze := "S...#\n#.#..\n#...#\n..#.E"
	println(solve(maze)?)
	println("shortest: ${shortest_len(maze)?}")
}

test "shortest length" {
	assert shortest_len("S.#..\n..#.#\n#...#\n#.#.E")? == 7
}

test "solved maze marks one shortest path" {
	assert solve("S.#..\n..#.#\n#...#\n#.#.E")? == "S.#..\n**#.#\n#***#\n#.#*E"
}

test "straight corridor" {
	assert shortest_len("S...E")? == 4
}

test "no path" {
	assert contains(error_of("S#E"), "no path")
}

test "missing S" {
	assert contains(error_of("..E"), "no S")
}

test "missing E" {
	assert contains(error_of("S.."), "no E")
}

test "different line lengths" {
	assert contains(error_of("S..\n.E"), "different lengths")
}

test "empty maze" {
	assert contains(error_of("\n\n"), "empty")
}
