# N sequential GET requests with http.client, keeping the connection open when the server
# allows it. python docs/bench/http_get.py 8099 10000
import http.client, sys, time

port, n = int(sys.argv[1]), int(sys.argv[2])
t = time.perf_counter()
conn = http.client.HTTPConnection("127.0.0.1", port)
total = 0
for i in range(n):
    conn.request("GET", "/")
    r = conn.getresponse()
    total += len(r.read())
    if r.getheader("connection", "").lower() == "close":
        conn.close()
        conn = http.client.HTTPConnection("127.0.0.1", port)
ms = (time.perf_counter() - t) * 1000
print(f"{n} requests, {total} bytes, {ms:.0f} ms, {ms * 1000 / n:.1f} us per request")
