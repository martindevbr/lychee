"""In-memory task board exposed as a JSON HTTP API."""

import json
from dataclasses import dataclass
from enum import Enum
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any, Optional
from urllib.parse import parse_qs, urlparse

PORT = 8135


class State(str, Enum):
    TODO = "todo"
    DOING = "doing"
    DONE = "done"


@dataclass
class Task:
    id: int
    title: str
    state: State

    def to_json(self) -> dict[str, Any]:
        return {"id": self.id, "title": self.title, "state": self.state.value}


TASKS: dict[int, Task] = {}
NEXT_ID = 1


def create_task(title: str) -> Task:
    global NEXT_ID
    task = Task(NEXT_ID, title, State.TODO)
    TASKS[task.id] = task
    NEXT_ID += 1
    return task


def parse_state(value: Optional[str]) -> Optional[State]:
    try:
        return State(value)
    except ValueError:
        return None


class BoardHandler(BaseHTTPRequestHandler):
    def _send(self, status: int, body: Any) -> None:
        data = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _error(self, status: int, message: str) -> None:
        self._send(status, {"error": message})

    def _read_json(self) -> Any:
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length)
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None

    def do_GET(self) -> None:
        url = urlparse(self.path)
        if url.path != "/tasks":
            self._error(404, "not found")
            return
        query = parse_qs(url.query)
        tasks = list(TASKS.values())
        if "state" in query:
            state = parse_state(query["state"][0])
            if state is None:
                self._error(400, "unknown state")
                return
            tasks = [task for task in tasks if task.state is state]
        self._send(200, [task.to_json() for task in tasks])

    def do_POST(self) -> None:
        url = urlparse(self.path)
        if url.path == "/tasks":
            body = self._read_json()
            title = body.get("title") if isinstance(body, dict) else None
            if not isinstance(title, str) or not title.strip():
                self._error(400, "title must be a non-empty string")
                return
            self._send(201, create_task(title.strip()).to_json())
            return
        parts = url.path.split("/")
        if len(parts) == 4 and parts[1] == "tasks" and parts[3] == "move":
            state = parse_state(parse_qs(url.query).get("to", [None])[0])
            if state is None:
                self._error(400, "unknown state")
                return
            if not parts[2].isdigit() or int(parts[2]) not in TASKS:
                self._error(404, "task not found")
                return
            task = TASKS[int(parts[2])]
            task.state = state
            self._send(200, task.to_json())
            return
        self._error(404, "not found")

    def log_message(self, format: str, *args: Any) -> None:
        pass


def main() -> None:
    server = HTTPServer(("127.0.0.1", PORT), BoardHandler)
    server.serve_forever()


if __name__ == "__main__":
    main()
