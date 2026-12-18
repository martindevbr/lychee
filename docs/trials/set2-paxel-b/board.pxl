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

struct Store {
	tasks []Task
	next int
}

struct Reply {
	status int
	body str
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
	return "?"
}

fn reply(status int, body str) Reply {
	return Reply{status: status, body: body}
}

fn err(status int, msg str) Reply {
	return Reply{status: status, body: "{\"error\": " + json_quote(msg) + "}"}
}

fn task_json(t Task) str {
	return "{\"id\": ${t.id}, \"title\": " + json_quote(t.title) + ", \"state\": \"" + state_name(t.state) + "\"}"
}

fn list_json(store Store, filter str) str {
	out := ""
	for t in store.tasks {
		if filter != "" && state_name(t.state) != filter { continue }
		if out != "" { out += ", " }
		out += task_json(t)
	}
	return "[" + out + "]"
}

fn create(store Store, body str) Reply {
	j := json_parse(body) or JNull
	title := ""
	if v := json_get(j, "title") {
		match v {
			JStr(s) { title = s }
			else { }
		}
	}
	if trim(title) == "" { return err(400, "title is required") }
	t := Task{id: store.next, title: title, state: Todo}
	store.next += 1
	append(store.tasks, t)
	return reply(201, task_json(t))
}

fn move(store Store, idtext str, query str) Reply {
	to := query_get(query, "to") or ""
	st := parse_state(to)
	if st == none { return err(400, "unknown state: ${to}") }
	id := parse_int(idtext) or -1
	for i in 0..len(store.tasks) {
		if store.tasks[i].id == id {
			store.tasks[i].state = st or Todo
			return reply(200, task_json(store.tasks[i]))
		}
	}
	return err(404, "no task with id ${idtext}")
}

fn route(store Store, method str, path str, query str, body str) Reply {
	parts := split(path, "/")
	if path == "/tasks" && method == "POST" { return create(store, body) }
	if path == "/tasks" && method == "GET" {
		if q := query_get(query, "state") {
			if parse_state(q) == none { return err(400, "unknown state: ${q}") }
			return reply(200, list_json(store, q))
		}
		return reply(200, list_json(store, ""))
	}
	if method == "POST" && len(parts) == 4 && parts[1] == "tasks" && parts[3] == "move" {
		return move(store, parts[2], query)
	}
	return err(404, "not found")
}

fn main() ! {
	server := http_listen(8132)?
	store := Store{tasks: make([]Task, 0), next: 1}
	while true {
		conn := http_accept(server)?
		req := http_read(conn) catch e { continue }
		r := route(store, req.method, req.path, req.query, req.body)
		http_send(conn, r.status, "application/json", r.body)
	}
}
