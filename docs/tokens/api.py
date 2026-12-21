import json
import urllib.request
from collections import Counter

URL = "http://localhost:8080/repos/acme/app/issues"


def main():
    with urllib.request.urlopen(URL) as r:
        issues = json.load(r)
    per_label = Counter()
    comments = Counter()
    for it in issues:
        for l in it["labels"]:
            per_label[l["name"]] += 1
        comments[it["user"]["login"]] += it["comments"]
        if it.get("milestone") and it["milestone"]["title"] == "v1":
            print("v1:", it["title"])
    print(dict(per_label))
    print([u for u, _ in comments.most_common(3)])
    body = json.dumps({"title": "Crash on start", "labels": ["bug"]}).encode()
    req = urllib.request.Request(URL, data=body, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req) as r:
        created = json.load(r)
    print(f"created #{created['number']}")


main()
