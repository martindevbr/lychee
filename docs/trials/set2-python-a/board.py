"""In-memory task board served as a JSON HTTP API on port 8134."""

import json
import re
import threading
import unittest
import urllib.error
import urllib.request
from dataclasses import dataclass
from enum import Enum
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any, Optional
from urllib.parse import parse_qs, urlparse

PORT = 8134
MOVE_PATH = re.compile(r"/tasks/(\d+)/move")


class State(Enum):
    TODO = "todo"
    DOING = "doing"
    DONE = "done"


@dataclass
class Task:
    id: int
    title: str
    state: State

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "title": self.title, "state": self.state.value}


class TaskStore:
    def __init__(self) -> None:
        self._tasks: dict[int, Task] = {}
        self._next_id = 1
        self._lock = threading.Lock()

    def create(self, title: str) -> Task:
        with self._lock:
            task = Task(self._next_id, title, State.TODO)
            self._tasks[task.id] = task
            self._next_id += 1
            return task

    def list(self, state: Optional[State]) -> list[Task]:
        with self._lock:
            return [t for t in self._tasks.values() if state is None or t.state is state]

    def move(self, task_id: int, state: State) -> Optional[Task]:
        with self._lock:
            task = self._tasks.get(task_id)
            if task is not None:
                task.state = state
            return task


def _parse_state(value: str) -> Optional[State]:
    try:
        return State(value)
    except ValueError:
        return None


class TaskHandler(BaseHTTPRequestHandler):
    store: TaskStore  # set per server by make_server

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _send(self, status: int, payload: Any) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _error(self, status: int, message: str) -> None:
        self._send(status, {"error": message})

    def _body_object(self) -> Optional[dict[str, Any]]:
        """Read the JSON object body; send a 400 and return None when it is not one."""
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw)
        except ValueError:
            self._error(400, "body must be valid JSON")
            return None
        if not isinstance(data, dict):
            self._error(400, "body must be a JSON object")
            return None
        return data

    def do_GET(self) -> None:
        url = urlparse(self.path)
        if url.path != "/tasks":
            self._error(404, "not found")
            return
        params = parse_qs(url.query, keep_blank_values=True)
        state: Optional[State] = None
        if "state" in params:
            state = _parse_state(params["state"][0])
            if state is None:
                self._error(400, "unknown state")
                return
        self._send(200, [t.to_dict() for t in self.store.list(state)])

    def do_POST(self) -> None:
        url = urlparse(self.path)
        if url.path == "/tasks":
            data = self._body_object()
            if data is None:
                return
            title = data.get("title")
            if not isinstance(title, str) or not title.strip():
                self._error(400, "title is required")
                return
            self._send(201, self.store.create(title.strip()).to_dict())
            return
        match = MOVE_PATH.fullmatch(url.path)
        if match is None:
            self._error(404, "not found")
            return
        params = parse_qs(url.query, keep_blank_values=True)
        state = _parse_state(params.get("to", [""])[0])
        if state is None:
            self._error(400, "unknown state")
            return
        task = self.store.move(int(match.group(1)), state)
        if task is None:
            self._error(404, "task not found")
            return
        self._send(200, task.to_dict())

    def do_PUT(self) -> None:
        self._error(404, "not found")

    do_DELETE = do_PUT
    do_PATCH = do_PUT


def make_server(port: int) -> HTTPServer:
    store = TaskStore()
    handler = type("BoundTaskHandler", (TaskHandler,), {"store": store})
    return HTTPServer(("127.0.0.1", port), handler)


def main() -> None:
    server = make_server(PORT)
    print(f"listening on 127.0.0.1:{PORT}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


class BoardApiTests(unittest.TestCase):
    server: HTTPServer
    port: int

    @classmethod
    def setUpClass(cls) -> None:
        cls.server = make_server(0)
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def call(self, method: str, path: str, body: Optional[bytes] = None) -> tuple[int, Any]:
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=body, method=method)
        try:
            with urllib.request.urlopen(req) as resp:
                return resp.status, json.loads(resp.read())
        except urllib.error.HTTPError as err:
            return err.code, json.loads(err.read())

    def test_create_and_get(self) -> None:
        status, task = self.call("POST", "/tasks", b'{"title": "write"}')
        self.assertEqual(status, 201)
        self.assertEqual(task["state"], "todo")
        status, tasks = self.call("GET", "/tasks")
        self.assertEqual(status, 200)
        self.assertIn(task, tasks)

    def test_missing_or_empty_title(self) -> None:
        self.assertEqual(self.call("POST", "/tasks", b"{}")[0], 400)
        status, body = self.call("POST", "/tasks", b'{"title": "  "}')
        self.assertEqual(status, 400)
        self.assertIn("error", body)

    def test_invalid_json_body(self) -> None:
        status, body = self.call("POST", "/tasks", b"{nope")
        self.assertEqual(status, 400)
        self.assertIn("error", body)

    def test_filter_by_state(self) -> None:
        _, task = self.call("POST", "/tasks", b'{"title": "filter me"}')
        self.call("POST", f"/tasks/{task['id']}/move?to=done")
        status, done = self.call("GET", "/tasks?state=done")
        self.assertEqual(status, 200)
        self.assertTrue(all(t["state"] == "done" for t in done))
        self.assertIn(task["id"], [t["id"] for t in done])
        self.assertEqual(self.call("GET", "/tasks?state=bogus")[0], 400)

    def test_move(self) -> None:
        _, task = self.call("POST", "/tasks", b'{"title": "move me"}')
        status, moved = self.call("POST", f"/tasks/{task['id']}/move?to=doing")
        self.assertEqual(status, 200)
        self.assertEqual(moved["state"], "doing")

    def test_move_errors(self) -> None:
        _, task = self.call("POST", "/tasks", b'{"title": "errors"}')
        self.assertEqual(self.call("POST", "/tasks/999999/move?to=done")[0], 404)
        self.assertEqual(self.call("POST", f"/tasks/{task['id']}/move?to=nope")[0], 400)

    def test_unknown_route(self) -> None:
        self.assertEqual(self.call("GET", "/nothing")[0], 404)
        self.assertEqual(self.call("POST", "/tasks/1")[0], 404)


if __name__ == "__main__":
    main()
