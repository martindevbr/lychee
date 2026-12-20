// A JSON API with file storage: a small task tracker.
// Run: lychee run examples/api.ly [port]
//   curl localhost:8090/tasks
//   curl -X POST -d "{\"title\":\"write docs\"}" localhost:8090/tasks
//   curl -X POST localhost:8090/tasks/1/done
import "std/http"
import "std/json"
import "std/fs"

const DB = "tasks.json"

struct Task {
	id int
	title str
	done bool
}

fn to_json(t Task) Json {
	obj := make(map[str]Json)
	obj["id"] = JNum(float(t.id))
	obj["title"] = JStr(t.title)
	obj["done"] = JBool(t.done)
	return JObj(obj)
}

fn all_json(tasks []Task) str {
	items := make([]Json, 0)
	for t in tasks { append(items, to_json(t)) }
	return json_text(JList(items))
}

fn load() []Task {
	tasks := make([]Task, 0)
	doc := json_parse(read_file(DB) or "[]") or JList([])
	match doc {
		JList(items) {
			for it in items {
				match (json_get(it, "id") or JNull) {
					JNum(id) {
						title := ""
						match (json_get(it, "title") or JNull) {
							JStr(s) { title = s }
							else { }
						}
						append(tasks, Task{id: int(id), title: title, done: (json_get(it, "done") or JNull) == JBool(true)})
					}
					else { }
				}
			}
		}
		else { }
	}
	return tasks
}

fn new_title(body str) !str {
	match (json_get(json_parse(body)?, "title") or JNull) {
		JStr(s) {
			if len(trim(s)) > 0 { return trim(s) }
		}
		else { }
	}
	fail "the body needs a non-empty \"title\""
}

fn main() ! {
	port := 8090
	given := args()
	if len(given) > 0 { port = parse_int(given[0]) or 8090 }
	tasks := load()
	next := 1
	for t in tasks { next = max(next, t.id + 1) }
	server := http_listen(port)?
	println("tasks API on http://localhost:${port}/tasks")
	while true {
		conn := http_accept(server)?
		req := http_read(conn) catch e { continue }
		parts := split(req.path, "/")
		if req.path == "/tasks" && req.method == "GET" {
			http_json(conn, 200, all_json(tasks))
		} else if req.path == "/tasks" && req.method == "POST" {
			title := new_title(req.body) catch e {
				http_json(conn, 400, "{\"error\":${json_quote(e)}}")
				continue
			}
			t := Task{id: next, title: title}
			next += 1
			append(tasks, t)
			write_file(DB, all_json(tasks)) catch e { println("save failed: ${e}") }
			http_json(conn, 201, json_text(to_json(t)))
		} else if len(parts) == 4 && parts[1] == "tasks" && parts[3] == "done" && req.method == "POST" {
			id := parse_int(parts[2]) or 0
			found := false
			for t in tasks {
				if t.id == id {
					t.done = true
					found = true
				}
			}
			if found {
				write_file(DB, all_json(tasks)) catch e { println("save failed: ${e}") }
				http_json(conn, 200, "{\"ok\":true}")
			} else {
				http_json(conn, 404, "{\"error\":\"no such task\"}")
			}
		} else {
			http_json(conn, 404, "{\"error\":\"not found\"}")
		}
	}
}

test "tasks as json" {
	tasks := [Task{id: 1, title: "a \"b\""}, Task{id: 2, title: "c", done: true}]
	assert all_json(tasks) == "[{\"id\":1,\"title\":\"a \\\"b\\\"\",\"done\":false},{\"id\":2,\"title\":\"c\",\"done\":true}]"
	assert new_title("{\"title\": \" x \"}")? == "x"
	assert (new_title("{}") or "bad") == "bad"
	assert (new_title("not json") or "bad") == "bad"
}
