"""Command-line to-do list. Data is kept in todos.json in the current directory."""
import json
import os
import re
import sys

DATA_FILE = "todos.json"
USAGE = "usage: python main.py add TEXT | list | done N | rm N | find WORD"

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")


def usage():
    print(USAGE, file=sys.stderr)
    sys.exit(2)


def fail(message):
    print(f"error: {message}", file=sys.stderr)
    sys.exit(1)


def load():
    if not os.path.exists(DATA_FILE):
        return {"next": 1, "tasks": []}
    with open(DATA_FILE, encoding="utf-8") as f:
        return json.load(f)


def save(data):
    tmp = DATA_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, DATA_FILE)


def format_task(task):
    mark = "x" if task["done"] else " "
    return f"[{mark}] {task['id']} {task['text']}"


def parse_number(text):
    if not re.fullmatch(r"[0-9]+", text):
        usage()
    return int(text)


def main(argv):
    if not argv:
        usage()
    cmd, args = argv[0], argv[1:]

    if cmd == "add":
        if len(args) != 1 or args[0] == "":
            usage()
        data = load()
        number = data["next"]
        data["tasks"].append({"id": number, "text": args[0], "done": False})
        data["next"] = number + 1
        save(data)
        print(number)

    elif cmd == "list":
        if args:
            usage()
        for task in load()["tasks"]:
            print(format_task(task))

    elif cmd in ("done", "rm"):
        if len(args) != 1:
            usage()
        number = parse_number(args[0])
        data = load()
        task = next((t for t in data["tasks"] if t["id"] == number), None)
        if task is None:
            fail(f"no task {number}")
        if cmd == "done":
            task["done"] = True
        else:
            data["tasks"].remove(task)
        save(data)

    elif cmd == "find":
        if len(args) != 1 or args[0] == "":
            usage()
        word = args[0].casefold()
        for task in load()["tasks"]:
            if word in task["text"].casefold():
                print(format_task(task))

    else:
        usage()


if __name__ == "__main__":
    main(sys.argv[1:])
