struct Grid {
	lines []str
	rows int
	cols int
	sr int
	sc int
	er int
	ec int
}

fn parse_maze(text str) !Grid {
	raw := split(text, "\n")
	lines := make([]str, 0)
	for l in raw {
		t := trim(l)
		if t != "" { append(lines, t) }
	}
	if len(lines) == 0 { fail "maze is empty" }
	cols := len(lines[0])
	sr := -1
	sc := -1
	er := -1
	ec := -1
	for r in 0..len(lines) {
		if len(lines[r]) != cols { fail "maze lines have different lengths" }
		for c in 0..cols {
			ch := lines[r][c]
			if ch == 'S' {
				sr = r
				sc = c
			}
			if ch == 'E' {
				er = r
				ec = c
			}
		}
	}
	if sr < 0 { fail "maze has no S" }
	if er < 0 { fail "maze has no E" }
	return Grid{lines: lines, rows: len(lines), cols: cols, sr: sr, sc: sc, er: er, ec: ec}
}

// breadth-first search; prev[i] is the cell before i on a shortest path, -1 when unreached
fn search(g Grid) []int {
	n := g.rows * g.cols
	prev := make([]int, n)
	for i in 0..n { prev[i] = -1 }
	start := g.sr * g.cols + g.sc
	prev[start] = start
	queue := make([]int, 0)
	append(queue, start)
	head := 0
	while head < len(queue) {
		cur := queue[head]
		head += 1
		r := cur / g.cols
		c := cur % g.cols
		for k in 0..4 {
			nr := r
			nc := c
			if k == 0 { nr = r - 1 }
			if k == 1 { nr = r + 1 }
			if k == 2 { nc = c - 1 }
			if k == 3 { nc = c + 1 }
			if nr < 0 || nr >= g.rows || nc < 0 || nc >= g.cols { continue }
			if g.lines[nr][nc] == '#' { continue }
			nxt := nr * g.cols + nc
			if prev[nxt] != -1 { continue }
			prev[nxt] = cur
			append(queue, nxt)
		}
	}
	return prev
}

fn shortest(text str) !int {
	g := parse_maze(text)?
	prev := search(g)
	goal := g.er * g.cols + g.ec
	start := g.sr * g.cols + g.sc
	if prev[goal] == -1 { fail "no path from S to E" }
	n := 0
	cur := goal
	while cur != start {
		cur = prev[cur]
		n += 1
	}
	return n
}

fn solved(text str) !str {
	g := parse_maze(text)?
	prev := search(g)
	goal := g.er * g.cols + g.ec
	start := g.sr * g.cols + g.sc
	if prev[goal] == -1 { fail "no path from S to E" }
	mark := make([]bool, g.rows * g.cols)
	cur := goal
	while cur != start {
		mark[cur] = true
		cur = prev[cur]
	}
	out := ""
	for r in 0..g.rows {
		if r > 0 { out += "\n" }
		for c in 0..g.cols {
			ch := g.lines[r][c]
			if ch == '.' && mark[r * g.cols + c] {
				out += "*"
			} else {
				out += chr(ch)
			}
		}
	}
	return out
}

fn shortest_error(text str) str {
	shortest(text) catch e { return e }
	return "none"
}

fn main() ! {
	maze := "S.....\n.####.\n..E...\n"
	println(shortest(maze)?)
	println(solved(maze)?)
}

test "straight line" {
	assert shortest("S.E")? == 2
}

test "shortest is not the first path found going right" {
	assert shortest("S.....\n.####.\n..E...")? == 4
}

test "solved maze marks the shortest path" {
	assert solved("S.....\n.####.\n..E...")? == "S.....\n*####.\n**E..."
}

test "no path" {
	assert shortest_error("S#E") == "no path from S to E"
}

test "missing S" {
	assert shortest_error("..E") == "maze has no S"
}

test "missing E" {
	assert shortest_error("S..") == "maze has no E"
}

test "lines of different lengths" {
	assert shortest_error("S..\n.E") == "maze lines have different lengths"
}
