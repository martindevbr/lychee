# The same as https_get.lych with Python's ssl module (OpenSSL) and http.client, opening a
# connection per request as the server closes it. python3 docs/bench/https_get.py URL N
import http.client, ssl, sys, time, urllib.parse

u = urllib.parse.urlparse(sys.argv[1])
n = int(sys.argv[2])
ctx = ssl.create_default_context()
ctx.minimum_version = ssl.TLSVersion.TLSv1_3
t = time.perf_counter()
total = 0
for i in range(n):
    c = http.client.HTTPSConnection(u.hostname, u.port, context=ctx)
    c.request("GET", u.path or "/")
    total += len(c.getresponse().read())
    c.close()
ms = (time.perf_counter() - t) * 1000
print(f"{n} requests, {total} bytes, {ms:.0f} ms, {ms / n:.2f} ms per request, {total / 1048576 / (ms / 1000):.1f} MB/s")
