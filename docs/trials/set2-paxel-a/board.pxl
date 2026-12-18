import "std/http"
import "std/json"

enum State {
	Todo
	Doing
	Done
}

struct Task {
	id int
	title str
	state State
}

struct Board {
	tasks []Task
	next int
}

struct Reply {
	status int
	body str
}

fn state_name(s State) str {
	name := ""
	match s {
		Todo { name = "todo" }
		Doing { name = "doing" }
		Done { name = "done" }
	}
	return name
}

fn parse_state(s str) ?State {
	if s == "todo" {
		return Todo
	}
	if s == "doing" {
		return Doing
	}
	if s == "done" {
		return Done
	}
	return none
}

fn task_json(t Task) str {
	return "{\"id\": ${t.id}, \"title\": ${json_quote(t.title)}, \"state\": ${json_quote(state_name(t.state))}}"
}

fn err_json(msg str) str {
	return "{\"error\": ${json_quote(msg)}}"
}

fn json_str(doc Json, key str) str {
	if v := json_get(doc, key) {
		match v {
			JStr(s) { return s }
			else { return "" }
		}
	}
	return ""
}

fn create_task(b Board, body str) Reply {
	doc := json_parse(body) catch e {
		return Reply{status: 400, body: err_json("body must be JSON with a title")}
	}
	title := json_str(doc, "title")
	if trim(title) == "" {
		return Reply{status: 400, body: err_json("title is required")}
	}
	t := Task{id: b.next, title: title, state: Todo}
	b.next += 1
	append(b.tasks, t)
	return Reply{status: 201, body: task_json(t)}
}

fn list_body(b Board, filter bool, only State) str {
	parts := make([]str, 0)
	for t in b.tasks {
		if !filter || t.state == only {
			append(parts, task_json(t))
		}
	}
	return "[" + join(parts, ", ") + "]"
}

fn list_tasks(b Board, query str) Reply {
	if s := query_get(query, "state") {
		if only := parse_state(s) {
			return Reply{status: 200, body: list_body(b, true, only)}
		}
		return Reply{status: 400, body: err_json("unknown state")}
	}
	return Reply{status: 200, body: list_body(b, false, Todo)}
}

fn move_task(b Board, id int, to str) Reply {
	if s := parse_state(to) {
		for t in b.tasks {
			if t.id == id {
				t.state = s
				return Reply{status: 200, body: task_json(t)}
			}
		}
		return Reply{status: 404, body: err_json("task not found")}
	}
	return Reply{status: 400, body: err_json("unknown state")}
}

fn route(b Board, method str, path str, query str, body str) Reply {
	segs := split(path, "/")
	if path == "/tasks" && method == "GET" {
		return list_tasks(b, query)
	}
	if path == "/tasks" && method == "POST" {
		return create_task(b, body)
	}
	if len(segs) == 4 && segs[1] == "tasks" && segs[3] == "move" && method == "POST" {
		id := parse_int(segs[2]) or -1
		to := query_get(query, "to") or ""
		return move_task(b, id, to)
	}
	return Reply{status: 404, body: err_json("not found")}
}

fn main() ! {
	board := Board{tasks: make([]Task, 0), next: 1}
	server := http_listen(8131)?
	while true {
		conn := http_accept(server)?
		req := http_read(conn) catch e { continue }
		r := route(board, req.method, req.path, req.query, req.body)
		http_send(conn, r.status, "application/json", r.body)
	}
}
