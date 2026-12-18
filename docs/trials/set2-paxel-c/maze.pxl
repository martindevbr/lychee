struct Route {
	lines []str
	cols int
	start int
	goal int
	dist int
	prev []int
}

fn validate(text str) ![]str {
	lines := split(text, "\n")
	for l in lines {
		if len(l) != len(lines[0]) { fail "maze lines have different lengths" }
	}
	has_s := false
	has_e := false
	for l in lines {
		if contains(l, "S") { has_s = true }
		if contains(l, "E") { has_e = true }
	}
	if !has_s { fail "maze has no S" }
	if !has_e { fail "maze has no E" }
	return lines
}

fn route(text str) !Route {
	lines := validate(text)?
	rows := len(lines)
	cols := len(lines[0])
	n := rows * cols
	start := -1
	goal := -1
	for r in 0..rows {
		for c in 0..cols {
			if lines[r][c] == 'S' { start = r * cols + c }
			if lines[r][c] == 'E' { goal = r * cols + c }
		}
	}
	dist := make([]int, n)
	prev := make([]int, n)
	for i in 0..n {
		dist[i] = -1
		prev[i] = -1
	}
	queue := make([]int, 0)
	append(queue, start)
	dist[start] = 0
	head := 0
	while head < len(queue) {
		cur := queue[head]
		head += 1
		r := cur / cols
		c := cur % cols
		for k in 0..4 {
			nr := r
			nc := c
			if k == 0 { nr = r - 1 } else if k == 1 { nr = r + 1 } else if k == 2 { nc = c - 1 } else { nc = c + 1 }
			if nr < 0 || nr >= rows || nc < 0 || nc >= cols { continue }
			if lines[nr][nc] == '#' { continue }
			nxt := nr * cols + nc
			if dist[nxt] >= 0 { continue }
			dist[nxt] = dist[cur] + 1
			prev[nxt] = cur
			append(queue, nxt)
		}
	}
	return Route{lines: lines, cols: cols, start: start, goal: goal, dist: dist[goal], prev: prev}
}

fn shortest(text str) !int {
	rt := route(text)?
	if rt.dist < 0 { fail "no path from S to E" }
	return rt.dist
}

fn solve(text str) !str {
	rt := route(text)?
	if rt.dist < 0 { fail "no path from S to E" }
	n := len(rt.lines) * rt.cols
	on := make([]bool, n)
	cur := rt.goal
	while cur != rt.start {
		cur = rt.prev[cur]
		if cur != rt.start { on[cur] = true }
	}
	out := ""
	for r in 0..len(rt.lines) {
		if r > 0 { out += "\n" }
		for c in 0..rt.cols {
			ch := rt.lines[r][c]
			if on[r * rt.cols + c] { ch = '*' }
			out += chr(ch)
		}
	}
	return out
}

fn err_of(text str) str {
	shortest(text) catch e { return e }
	return ""
}

fn main() ! {
	maze := "S#..\n.#.#\n...E"
	println(shortest(maze)?)
	println(solve(maze)?)
}

test "straight path" {
	assert shortest("S.E")? == 2
}

test "dead end to the right is skipped" {
	assert shortest("S.#\n.##\n..E")? == 4
}

test "path goes down first" {
	assert shortest("S#..\n.#.#\n...E")? == 5
}

test "solved path is marked" {
	assert solve("S#..\n.#.#\n...E")? == "S#..\n*#.#\n***E"
}

test "solved straight path" {
	assert solve("S.E")? == "S*E"
}

test "no path" {
	assert contains(err_of("S#E"), "no path from S to E")
}

test "solve reports no path" {
	msg := ""
	solve("S#E") catch e { msg = e }
	assert contains(msg, "no path")
}

test "missing S" {
	assert contains(err_of("..E"), "maze has no S")
}

test "missing E" {
	assert contains(err_of("S.."), "maze has no E")
}

test "different lengths" {
	assert contains(err_of("S.\n..E"), "different lengths")
}
