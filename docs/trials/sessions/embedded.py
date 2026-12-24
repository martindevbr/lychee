"""Sessions of a coding agent that writes firmware for the ESP32-S3 in Lychee, judged in the simulator.

    python docs/trials/sessions/embedded.py --model claude-opus-4-8 --reps 3 [--tasks modbus,sensor,oven]

As run.py: `claude -p` in an empty directory, with none of the user's settings. The agent has no
board, only `lychee run --target esp32s3`, whose serial port is standard input and output. The
hidden tests run the finished program the same way and compare every line with a model in Python.
One JSON line a session goes to embedded.jsonl, the programs to programs/embedded-*.
"""
import argparse
import concurrent.futures
import json
import os
import random
import shutil
import subprocess
import tempfile
import time

import run
import tries

HERE = run.HERE
NOTE = """

Write it in Lychee, in the file main.lych. Lychee is a small compiled language that you have not seen before: run `lychee spec` first and read it; `lychee spec chip` and `lychee spec bus` describe pins and buses. The target is an ESP32-S3. No board is attached: `lychee run --target esp32s3 main.lych` runs the firmware in a simulator whose serial port is standard input and output."""

TASKS = {
    "modbus": """Write firmware for a device that speaks Modbus RTU over its serial port. For this test each frame is one line of hexadecimal digits, in either case, without spaces; the answer is one line of upper-case hexadecimal digits. The program ends at the line `end` or at the end of the input.
The device has the address 17 and 32 holding registers, 0 to 31, of 16 bits each. At the start register i holds i * 257.
The last two bytes of every frame are the CRC-16 of Modbus over all bytes before them (start 0xFFFF, polynomial 0xA001 reflected), low byte first. All other numbers of 16 bits are sent high byte first.
Functions: 03 read holding registers (first register, count 1 to 125); 06 write one register (register, value), answered with the same frame; 16 (hexadecimal 10) write several registers (first register, count 1 to 123, number of bytes, values), answered with address, function, first register, count and CRC.
A frame that is no valid hexadecimal, is shorter than 4 bytes, has a wrong CRC or another address gets no answer at all. A frame to the address 0 is a broadcast: writes are done, reads are not, and nothing is ever answered.
Errors are answered with address, function + 128, code and CRC: code 1 for any other function; code 3 when the length of the frame does not fit the function, a count is out of its range, or the number of bytes is not twice the count; code 2 when a register does not exist. Code 3 comes before code 2. A request with an error changes nothing.""",
    "sensor": """Write firmware that reads a BMP280, a sensor for temperature and air pressure on I2C at the address 0x76. The sensor is not here: a recording of the bus comes over the serial port and answers in its place (std/bus: the text of a tape). The first line of the input is a number N; all that follows is the text of the tape.
Do exactly these transfers, in this order: send D0 and read 1 byte in the same transfer, the chip id, which must be 0x58; send 88 and read 24 bytes, the calibration; write F4 27; then N times: send F3 and read 1 byte again and again until its bit 3 is 0, then send F7 and read 6 bytes, the raw values.
The calibration is twelve numbers of 16 bits, low byte first: T1 (unsigned), T2, T3 (signed), P1 (unsigned), P2 to P9 (signed). The raw values are pressure and then temperature, 20 bits each: a high byte, a middle byte, and the upper 4 bits of the third.
Compute both as the data sheet of the BMP280 does with integers: the temperature in hundredths of a degree with the formula of 32 bits, and the pressure with the formula of 64 bits, which gives Pa * 256 (0 when its divisor is 0). Shifts to the right keep the sign, divisions cut toward zero.
For each of the N readings print the temperature in degrees with two decimals, a space, and the pressure in Pa, rounded down to whole Pa, as in `25.08 100653`. A temperature between -1 and 0 is written like `-0.25`.
If the chip id is another one, print `wrong chip XX` with its two upper-case hexadecimal digits and end. If a transfer fails, print `sensor lost after K` with the number of readings printed so far and end. Both are normal ends of the program, not errors.""",
    "oven": """Write the firmware of an oven controller. Pin 4 drives the heater, pin 5 the fan, pin 6 an alarm. For this test, events come over the serial port, one a line, instead of from hardware, each with a time in milliseconds that never goes back: `T button 0|1` (the raw level of the start button, 1 is pressed), `T temp X` (a reading in tenths of a degree, a whole number, maybe negative), `T door 0|1` (1 is open), `T tick` (only time passes). The program ends at the end of the input. Ignore lines that are none of these.
Whenever a pin changes, set it with std/chip and print `T NAME on` or `T NAME off`, where NAME is heater, fan or alarm, and T is the time at which the change is due. When several change at the same T, print them in the order heater, fan, alarm. All are off at the start, the door is closed, the button is released and no temperature is known.
The button bounces: a level counts once it has stayed the same for 30 ms, that is at (time of its last change) + 30. Each press that counts switches between idle and running; a release does nothing.
Running, the heater goes on when the last temperature is below 1795 and off when it is above 1805, and keeps its state between; it is off while no temperature is known. The fan is on while running, and after that until 60000 ms have passed since running ended, or until the last temperature is below 500, whichever is first; when no temperature is known it counts as not below 500.
While the door is open the heater is off; the oven keeps running.
Fault: when running and no `temp` has come for 5000 ms (counted from the last reading or from the start of running, whichever is later), at exactly that time, or when a reading is above 2500 at any time, the oven stops running, the alarm goes on and stays on. In a fault presses do nothing until the last temperature is below 2000 and a press counts: that press clears the fault and the alarm, and the oven is idle. After a fault the fan runs on as after any end of running (if the oven was idle, a fault does not start the fan).
Things that are due between two events happen at their own time and are printed with it, before the event is dealt with. What is due at the same time as an event happens before that event.""",
}


# ---- models ----

def crc(b):
    c = 0xFFFF
    for x in b:
        c ^= x
        for _ in range(8):
            c = (c >> 1) ^ 0xA001 if c & 1 else c >> 1
    return bytes([c & 255, c >> 8])


def modbus(lines):
    regs, out = [i * 257 for i in range(32)], []
    for l in lines:
        if l == "end":
            break
        try:
            if any(c not in "0123456789abcdefABCDEF" for c in l):
                raise ValueError
            f = bytes.fromhex(l)
        except ValueError:
            continue
        if len(f) < 4 or crc(f[:-2]) != f[-2:] or f[0] not in (0, 17):
            continue
        fn, body = f[1], f[2:-2]
        w = lambda i: body[i] << 8 | body[i + 1]
        err, ans = 0, b""
        if fn == 3:
            if len(body) != 4 or not 1 <= w(2) <= 125:
                err = 3
            elif w(0) + w(2) > 32:
                err = 2
            else:
                ans = bytes([w(2) * 2]) + b"".join(regs[r].to_bytes(2, "big") for r in range(w(0), w(0) + w(2)))
        elif fn == 6:
            if len(body) != 4:
                err = 3
            elif w(0) > 31:
                err = 2
            else:
                regs[w(0)] = w(2)
                ans = body
        elif fn == 16:
            if len(body) < 5 or not 1 <= w(2) <= 123 or body[4] != 2 * w(2) or len(body) != 5 + body[4]:
                err = 3
            elif w(0) + w(2) > 32:
                err = 2
            else:
                for k in range(w(2)):
                    regs[w(0) + k] = w(5 + 2 * k)
                ans = body[:4]
        else:
            err = 1
        if f[0] == 0:
            continue
        a = bytes([17, fn + 128 & 255, err]) if err else bytes([17, fn]) + ans
        out.append((a + crc(a)).hex().upper())
    return out


def compensate(c, ap, at):
    cut = lambda a, b: abs(a) // abs(b) * (1 if (a < 0) == (b < 0) else -1)
    T1, T2, T3, P = c[0], c[1], c[2], [0] + c[3:]
    v1 = (((at >> 3) - (T1 << 1)) * T2) >> 11
    v2 = ((((at >> 4) - T1) * ((at >> 4) - T1) >> 12) * T3) >> 14
    fine = v1 + v2
    t = (fine * 5 + 128) >> 8
    v1 = fine - 128000
    v2 = v1 * v1 * P[6]
    v2 += (v1 * P[5]) << 17
    v2 += P[4] << 35
    v1 = ((v1 * v1 * P[3]) >> 8) + ((v1 * P[2]) << 12)
    v1 = (((1 << 47) + v1) * P[1]) >> 33
    if v1 == 0:
        return t, 0
    p = 1048576 - ap
    p = cut(((p << 31) - v2) * 3125, v1)
    v1 = (P[9] * (p >> 13) * (p >> 13)) >> 25
    v2 = (P[8] * p) >> 19
    return t, ((p + v1 + v2) >> 8) + (P[7] << 4)


# The example of the data sheet: 25.08 degrees and, computed with floats, 100653.27 Pa.
assert compensate([27504, 26435, -1000, 36477, -10685, 3024, 2855, 140, -7, 15500, -14600, 6000], 415148, 519888) == (2508, 25767233)


def sensor_case(r, kind):
    base = [27504, 26435, -1000, 36477, -10685, 3024, 2855, 140, -7, 15500, -14600, 6000]
    c = [x + r.randrange(-60, 61) if abs(x) > 1000 else x + r.randrange(-5, 6) for x in base]
    h = lambda b: " ".join("%02X" % x for x in b)
    n = r.randrange(1, 9)
    tape = ["# made for a test", "i2c 0x76 send D0 get " + ("58" if kind != "chip" else "60")]
    if kind == "chip":
        return "%d\n%s\n" % (n, "\n".join(tape)), ["wrong chip 60"]
    if kind == "divisor":
        c[3] = 0
    tape += ["i2c 0x76 send 88 get " + h(b"".join((x & 0xFFFF).to_bytes(2, "little") for x in c)), "i2c 0x76 send F4 27"]
    out, lost = [], r.randrange(n) if kind == "lost" else -1
    for k in range(n):
        for _ in range(r.randrange(4)):
            tape.append("i2c 0x76 send F3 get " + h([r.choice([8, 9, 0x0C])]))
        tape.append("i2c 0x76 send F3 get " + h([r.choice([0, 1, 4])]))
        if k == lost:
            tape.append("i2c 0x76 send F7 get fails I2C: nobody answers at address 0x76")
            out.append("sensor lost after %d" % k)
            break
        at = r.randrange(380000, 445000) if kind == "cold" else r.randrange(430000, 620000)
        ap = r.randrange(300000, 520000)
        tape.append("i2c 0x76 send F7 get " + h([ap >> 12, ap >> 4 & 255, (ap & 15) << 4, at >> 12, at >> 4 & 255, (at & 15) << 4]))
        t, p = compensate(c, ap, at)
        out.append("%s%d.%02d %d" % ("-" if t < 0 else "", abs(t) // 100, abs(t) % 100, p >> 8))
    return "%d\n%s\n" % (n, "\n".join(tape)), out


# The text of the task says that the heater "keeps its state between" 1795 and 1805, and not what that state is
# when the oven starts, or the door closes, with a temperature in between. Four readings: the state of the pin; or
# what the last reading outside of that range asked for, whether it came at any time, while running, or while running
# with the door closed. A program is right when one and the same reading fits all its cases. (Found when the first
# program of a session followed the second reading everywhere.)
READINGS = ["pin", "always", "running", "running, door closed"]


def oven(lines, reading="pin"):
    latch = False
    pins, out = {"heater": False, "fan": False, "alarm": False}, []
    raw = level = 0
    since = None
    running = fault = door = False
    temp, seen, ended = None, 0, None

    def show(t):
        nonlocal ended, latch
        if running:
            ended = None
        if ended is not None and (t >= ended + 60000 or temp is not None and temp < 500):
            ended = None
        heat = pins["heater"]
        if not running or door or temp is None:
            heat = False
        elif temp < 1795:
            heat = True
        elif temp > 1805:
            heat = False
        if reading != "pin":
            if temp is not None and (reading == "always" or running and (reading == "running" or not door)):
                latch = temp < 1795 or latch and temp <= 1805
            heat = latch and running and not door and temp is not None
        for name, v in (("heater", heat), ("fan", running or ended is not None), ("alarm", fault)):
            if pins[name] != v:
                pins[name] = v
                out.append("%d %s %s" % (t, name, "on" if v else "off"))

    def stop(t):
        nonlocal running, ended
        if running:
            running, ended = False, t

    def due(limit):
        nonlocal since, level, running, fault, seen
        while True:
            w = []
            if since is not None:
                w.append((since + 30, 0))
            if running:
                w.append((seen + 5000, 1))
            if ended is not None:
                w.append((ended + 60000, 2))
            w = [x for x in w if x[0] <= limit]
            if not w:
                return
            t, _ = min(w)
            for at, what in sorted(x for x in w if x[0] == t):
                if what == 0:
                    since = None
                    if raw != level:
                        level = raw
                        if level and fault:
                            if temp is not None and temp < 2000:
                                fault = False
                        elif level and running:
                            stop(t)
                        elif level:
                            running, seen = True, t
                elif what == 1 and running and seen + 5000 == t:
                    stop(t)
                    fault = True
            show(t)

    for l in lines:
        f = l.split(" ")
        if not (len(f) in (2, 3) and f[0].isdigit()):
            continue
        t = int(f[0])
        due(t)
        if f[1] == "button":
            if int(f[2]) != raw:
                raw, since = int(f[2]), t
        elif f[1] == "temp":
            temp, seen = int(f[2]), max(seen, t)
            if temp > 2500 and not fault:
                stop(t)
                fault = True
        elif f[1] == "door":
            door = f[2] == "1"
        show(t)
    return out


def oven_case(r):
    t, out, temp = 0, [], r.choice([200, 480, 1700])
    raw = 0
    for _ in range(r.randrange(20, 120)):
        t += r.choice([1, 7, 29, 30, 31, 200, 900, 1500, 2500, 4999, 5000, 5001]) if r.random() < 0.97 else r.choice([20000, 60000, 70000])
        x = r.random()
        if x < 0.25:
            for _ in range(r.randrange(0, 4) * 2 + 1):
                raw ^= 1
                out.append("%d button %d" % (t, raw))
                t += r.choice([1, 3, 12, 29])
        elif x < 0.75:
            temp += r.choice([-900, -300, -15, -5, 5, 15, 300, 600]) if r.random() < 0.6 else r.randrange(1780, 1821) - temp
            temp = max(-300, min(temp, 2700))
            out.append("%d temp %d" % (t, temp))
        elif x < 0.85:
            out.append("%d door %d" % (t, r.randrange(2)))
        elif x < 0.97:
            out.append("%d tick" % t)
        else:
            out.append(r.choice(["", "hello", "# note"]))
    out.append("%d tick" % (t + r.choice([10, 6000, 70000])))
    return out


def modbus_case(r):
    out = []
    for _ in range(40):
        a, fn = r.choice([17] * 8 + [0, 0, 5]), r.choice([3, 3, 3, 6, 6, 16, 16, 1, 0x2B, 0x90])
        reg = r.choice([0, 1, 5, 30, 31, 32, 300, r.randrange(32)])
        n = r.choice([1, 2, 3, 32, 0, 125, 126, 123, 124, r.randrange(1, 20)])
        b = lambda x: (x & 0xFFFF).to_bytes(2, "big")
        body = b(reg) + b(n)
        if fn == 6:
            body = b(reg) + b(r.randrange(65536))
        if fn == 16:
            k = n if r.random() < 0.85 else r.randrange(1, 5)
            body += bytes([2 * k & 255]) + bytes(r.randrange(256) for _ in range(2 * k))
        if r.random() < 0.08:
            body = body[:-1] if r.random() < 0.5 else body + b"\0"
        f = bytes([a, fn]) + body
        f += crc(f) if r.random() < 0.92 else b"\x12\x34"
        h = f.hex()
        h = r.choice([h, h.upper()])
        if r.random() < 0.04:
            h = r.choice(["", "1", "xyz", h[:-1], "11", h[:-1] + "g"])
        out.append(h)
    return out


def cases(task):
    r = random.Random(2026)
    if task == "modbus":
        for _ in range(12):
            x = modbus_case(r)
            yield "\n".join(x + (["end", "1103000000014 5"] if r.random() < 0.5 else [])) + "\n", modbus(x)
    if task == "sensor":
        for k in ["plain", "plain", "plain", "cold", "cold", "cold", "chip", "lost", "lost", "lost", "divisor", "plain"]:
            yield sensor_case(r, k)
    if task == "oven":
        for _ in range(30):
            x = oven_case(r)
            yield "\n".join(x) + "\n", oven(x)


def judge(task, main, d):
    if task == "oven":
        found = [judge_as(task, main, d, x) for x in READINGS]
        return min(found, key=len)
    return judge_as(task, main, d, "")


SAID = {}


def judge_as(task, main, d, reading):
    bad, env = [], dict(os.environ, LYCHEE_HOST="127.0.0.1")
    for i, (given, want) in enumerate(cases(task)):
        if reading:
            want = oven(given.rstrip("\n").split("\n"), reading)
        try:
            p = SAID.get((main, i)) or subprocess.run([run.LYCHEE, "run", "--target", "esp32s3", main], input=given.encode(), capture_output=True, timeout=120, cwd=d, env=env)
        except subprocess.TimeoutExpired:
            bad.append("%d: no end" % i)
            continue
        SAID[main, i] = p
        got = p.stdout.decode("utf-8", "replace").replace("\r", "").split("\n")
        while got and not got[-1].strip():
            got.pop()
        if p.returncode != 0 or got != want:
            k = next((k for k in range(max(len(got), len(want))) if got[k:k + 1] != want[k:k + 1]), -1)
            bad.append("%d: exit %d, line %d: %r, wanted %r" % (i, p.returncode, k, got[k:k + 1], want[k:k + 1]))
    return bad


def session(task, rep, model, effort):
    d = tempfile.mkdtemp(prefix="trial-chip-%s-" % task)
    work, tools = os.path.join(d, "work"), os.path.join(d, "bin")
    os.mkdir(work)
    os.mkdir(tools)
    shutil.copy(run.LYCHEE, os.path.join(tools, "lychee" + run.EXE))
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "LYCHEE", "ZAPHEXOR"))}
    env.update(LYCHEE_HOST="127.0.0.1", PATH=tools + os.pathsep + env["PATH"], PYTHONUTF8="1")
    cmd = [shutil.which("claude"), "-p", TASKS[task] + NOTE, "--model", model, "--system-prompt", run.SYSTEM.replace("{dir}", work.replace(os.sep, "/")), "--setting-sources", "project", "--strict-mcp-config", "--disable-slash-commands",
           "--tools", "Bash,Read,Write,Edit", "--allowedTools", "Bash,Read,Write,Edit", "--disallowedTools", "Bash(taskkill *),Bash(pkill *),Bash(killall *),Bash(*Stop-Process*),Bash(*taskkill*),Bash(*pkill*),Bash(*killall*)",
           "--max-budget-usd", "5", "--no-session-persistence", "--output-format", "stream-json", "--verbose"] + (["--effort", effort] if effort else [])
    row = {"target": "esp32s3", "lang": "lychee", "task": task, "rep": rep, "model": model, "lychee": subprocess.run([run.LYCHEE, "version"], capture_output=True, text=True).stdout.split()[-1]}
    t0 = time.time()
    try:
        p = run.run_all(cmd, work, env, 2400)
    except subprocess.TimeoutExpired:
        return {**row, "error": "time"}
    raw = os.path.join(run.ROOT, "target", "trials")
    os.makedirs(raw, exist_ok=True)
    with open(os.path.join(raw, "embedded-%s-%d.jsonl" % (task, rep)), "wb") as f:
        f.write(p.stdout)
    calls = failed = 0
    end = None
    for line in p.stdout.decode("utf-8", "replace").splitlines():
        try:
            m = json.loads(line)
        except ValueError:
            continue
        content = m["message"].get("content") if isinstance(m.get("message"), dict) else None
        for c in content if isinstance(content, list) else []:
            calls += c.get("type") == "tool_use"
            failed += c.get("type") == "tool_result" and bool(c.get("is_error"))
        if m.get("type") == "result":
            end = m
    if not end:
        return {**row, "error": (p.stderr or p.stdout).decode("utf-8", "replace")[-300:]}
    u = lambda k: sum(m.get(k) or 0 for m in end["modelUsage"].values())
    row.update(turns=end["num_turns"], calls=calls, failed_calls=failed, seconds=round(time.time() - t0), out=u("outputTokens"), think=u("thinkingTokens"), new=u("inputTokens") + u("cacheCreationInputTokens"), cached=u("cacheReadInputTokens"), usd=round(end["total_cost_usd"], 5), result=end.get("subtype"))
    row["errors"] = tries.errors(p.stdout.decode("utf-8", "replace"))
    main, row["bad"] = os.path.join(work, "main.lych"), ["no program"]
    if os.path.exists(main):
        import tiktoken
        row["program"] = len(tiktoken.get_encoding("o200k_base").encode(open(main, encoding="utf-8").read()))
        b = subprocess.run([run.LYCHEE, "build", "--target", "esp32s3", main, "-o", os.path.join(d, "fw.bin")], capture_output=True)
        row["bad"] = judge(task, main, d) if b.returncode == 0 else ["does not compile"]
        if b.returncode == 0:
            row["firmware"] = os.path.getsize(os.path.join(d, "fw.bin"))
        os.makedirs(run.PROGRAMS, exist_ok=True)
        shutil.copy(main, os.path.join(run.PROGRAMS, "embedded-%s-%d.lych" % (task, rep)))
    shutil.rmtree(d, ignore_errors=True)
    return row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--first", type=int, default=1)
    ap.add_argument("--model", required=True)
    ap.add_argument("--effort", default="")
    ap.add_argument("--tasks", default=",".join(TASKS))
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--judge", help="only judge this file, for the one task given")
    a = ap.parse_args()
    if a.judge:
        print(judge(a.tasks, os.path.abspath(a.judge), tempfile.gettempdir()) or "right")
        return
    todo = [(t, r) for r in range(a.first, a.first + a.reps) for t in a.tasks.split(",")]
    with concurrent.futures.ThreadPoolExecutor(a.jobs) as ex, open(os.path.join(HERE, "embedded.jsonl"), "a", encoding="utf-8", newline="\n") as f:
        for row in ex.map(lambda j: session(j[0], j[1], a.model, a.effort), todo):
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            f.flush()
            print(json.dumps(row, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
