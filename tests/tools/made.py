"""Writes the programs that chip.py or wasm.py would run for a file, both sides, and runs none.

    python tests/tools/made.py chip|wasm FILE DIR

tools/check asks for them: when they are byte for byte those of a run that passed, that result
holds. Exit status 1 when one of them cannot be built.
"""
import os
import re
import subprocess
import sys

import wasm


def main():
    kind, path, out = sys.argv[1:]
    with open(os.path.join(wasm.ROOT, path), encoding="utf-8", newline="") as f:
        src = f.read().replace("\r\n", "\n")
    test = re.search(r"^fn main\(", src, re.M) is None
    target = {"chip": "esp32c3", "wasm": "wasm"}[kind]
    env = {**wasm.ENV, "LYCHEE_OPT": ""}

    def make(target, use, exe):
        words = ["test", *target, use] if test else ["build", *target, use, "-o", exe]
        return subprocess.run([wasm.lyc() if target else wasm.LYCHEE, *words], cwd=wasm.ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", env={**env, "LYCHEE_EXE": exe} if test else env)

    other = os.path.join(out, "other." + ("bin" if kind == "chip" else "wasm"))
    use, r = path, make(["--target", target], path, other)
    if " E051 " in r.stderr and test:
        # The parts of a suite that the target lacks are left out, as chip.py and wasm.py do.
        src, _ = wasm.without(src, [int(m) for m in re.findall(re.escape(path) + r":(\d+):\d+ E051", r.stderr)])
        use = os.path.join(os.path.dirname(path), "%s_part_%s" % (kind, os.path.basename(path))).replace("\\", "/")
        with open(os.path.join(wasm.ROOT, use), "w", encoding="utf-8", newline="\n") as f:
            f.write(src)
        r = make(["--target", target], use, other)
    n = make([], use, os.path.join(out, "native.exe"))
    if use != path:
        os.remove(os.path.join(wasm.ROOT, use))
    print((r.stderr + n.stderr)[:2000])
    sys.exit(1 if r.returncode or n.returncode else 0)


if __name__ == "__main__":
    main()
