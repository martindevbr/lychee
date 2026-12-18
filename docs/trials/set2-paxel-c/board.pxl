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

fn parse_state(s str) ?State {
	if s == "todo" { return Todo }
	if s == "doing" { return Doing }
	if s == "done" { return Done }
	return none
}

fn state_name(s State) str {
	match s {
		Todo { return "todo" }
		Doing { return "doing" }
		Done { return "done" }
	}
	return ""
}

fn task_json(t Task) str {
	return "{\"id\": " + str(t.id) + ", \"title\": " + json_quote(t.title) + ", \"state\": \"" + state_name(t.state) + "\"}"
}

fn err_json(msg str) str {
	return "{\"error\": " + json_quote(msg) + "}"
}

fn list_json(tasks []Task) str {
	out := "["
	for i, t in tasks {
		if i > 0 { out += ", " }
		out += task_json(t)
	}
	return out + "]"
}

fn by_state(tasks []Task, want State) []Task {
	out := make([]Task, 0)
	for t in tasks {
		if t.state == want { append(out, t) }
	}
	return out
}

fn handle(conn int, req Request, tasks []Task) []Task {
	parts := split(req.path, "/")
	if req.method == "POST" && req.path == "/tasks" {
		doc := json_parse(req.body) catch e {
			http_json(conn, 400, err_json("body must be JSON"))
			return tasks
		}
		title := ""
		if v := json_get(doc, "title") {
			match v {
				JStr(s) { title = s }
				else { }
			}
		}
		if title == "" {
			http_json(conn, 400, err_json("title is required"))
			return tasks
		}
		t := Task{id: len(tasks) + 1, title: title, state: Todo}
		append(tasks, t)
		http_json(conn, 201, task_json(t))
		return tasks
	}
	if req.method == "GET" && req.path == "/tasks" {
		if st := query_get(req.query, "state") {
			if want := parse_state(st) {
				http_json(conn, 200, list_json(by_state(tasks, want)))
			} else {
				http_json(conn, 400, err_json("unknown state"))
			}
			return tasks
		}
		http_json(conn, 200, list_json(tasks))
		return tasks
	}
	if req.method == "POST" && len(parts) == 4 && parts[1] == "tasks" && parts[3] == "move" {
		id := parse_int(parts[2]) catch e {
			http_json(conn, 404, err_json("no such task"))
			return tasks
		}
		if id < 1 || id > len(tasks) {
			http_json(conn, 404, err_json("no such task"))
			return tasks
		}
		to := query_get(req.query, "to") or ""
		st := parse_state(to) or Todo
		if !(to == "todo" || to == "doing" || to == "done") {
			http_json(conn, 400, err_json("unknown state"))
			return tasks
		}
		t := tasks[id - 1]
		t.state = st
		http_json(conn, 200, task_json(t))
		return tasks
	}
	http_json(conn, 404, err_json("not found"))
	return tasks
}

fn main() ! {
	server := http_listen(8133)?
	tasks := make([]Task, 0)
	while true {
		conn := http_accept(server)?
		req := http_read(conn) catch e { continue }
		tasks = handle(conn, req, tasks)
	}
}
