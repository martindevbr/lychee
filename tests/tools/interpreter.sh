#!/bin/sh
# What the interpreter checks, on Linux: the suites give there what they give as machine code,
# every access to memory is inside its block, broken input for every parser included, and
# secrets decide no branch and no address (docs/PLAYGROUND.md, "Checking memory").
#
#   sh tests/tools/interpreter.sh [target/release/lychee]

set -eu
root="$(cd "$(dirname "$0")/../.." && pwd)"
lychee="${1:-$root/target/release/lychee}"
case "$lychee" in
	/*) ;;
	*) lychee="$PWD/$lychee" ;;
esac
cd "$root"
export LYCHEE_HOST=127.0.0.1
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

# A compiler that does not know LYCHEE_INTERP runs the machine code, and all of this would pass
# without checking anything. With LYCHEE_EXE that shows: only machine code becomes a file.
LYCHEE_INTERP=1 LYCHEE_EXE="$work/native" "$lychee" run examples/hello.lych > /dev/null
if [ -e "$work/native" ]; then
	echo "$lychee has no interpreter: LYCHEE_INTERP=1 ran machine code" >&2
	exit 1
fi

step() { echo "== $1"; }

step "the suites that need neither the network nor other programs"
for t in algorithms args big bools checks closures collections compress core crypto csv db decimal encoding functions generics habits hash json large lists math memory modules numbers optnum regex template template_ctx text text_case time time_zone types url values x509 zip; do
	LYCHEE_INTERP=1 "$lychee" test "tests/$t.lych"
done

step "every suite with each access to memory checked"
"$lychee" run tests/tools/memory_check.lych "$lychee"
for f in tests/*.lych compiler/ir_tests.lych compiler/lsp_tests.lych compiler/interp_tests.lych; do
	echo "$f"
	LYCHEE_INTERP=check "$lychee" test "$f"
done

step "broken input for every parser"
"$lychee" run tests/tools/fuzz_parsers.lych --seed 12 --cases 80 "$lychee"

step "certificates and TLS 1.3, and damaged handshakes"
python3 tests/tools/tls_rules.py --check "$lychee"
python3 tests/tools/fuzz_tls.py --seed 12 --cases 60 "$lychee"
python3 tests/tools/tls_check.py --check --cases 100 --seed 12

step "secrets decide no branch and no address"
"$lychee" run tests/tools/constant_time.lych "$lychee"

# What a program prints and how it ends, whichever way that is, with a variable set or without.
ended() {
	code=0
	(cd "$work" && env ${2:+"$2"} timeout -s KILL 60 "$lychee" run "$root/$1" < /dev/null 2>&1) || code=$?
	echo "exit $code"
}

step "the examples of the playground"
for f in site/examples/*.lych; do
	case "$f" in *mistakes*) continue ;; esac
	echo "$f"
	native="$(ended "$f")"
	interp="$(ended "$f" LYCHEE_INTERP=1)"
	if [ "$native" != "$interp" ]; then
		echo "$f: the interpreter and the native program differ"
		printf '%s\n--- interpreter\n%s\n' "$native" "$interp"
		exit 1
	fi
done

step "random float programs, native against the interpreter"
"$lychee" run tests/tools/fuzz_floats.lych --seed 12 --programs 80
