# Prints why an app ended and the calls that led there, out of reports of macOS.   python3 crash.py FILE.ips...
import json
import sys

for path in sys.argv[1:]:
    with open(path) as f:
        f.readline()
        r = json.load(f)
    print(path, r.get("exception"), r.get("termination"), r.get("asi"))
    for t in r["threads"]:
        if not t.get("triggered"):
            continue
        for frame in t["frames"]:
            image = r["usedImages"][frame["imageIndex"]]
            print("  ", image.get("name"), frame.get("symbol"), frame.get("symbolLocation", frame["imageOffset"]))
