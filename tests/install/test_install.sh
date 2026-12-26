#!/bin/sh
# Tests install.sh and `lychee upgrade` against a fake release served from a temporary
# directory by a local HTTP server (python3 -m http.server). Everything happens inside that
# directory; HOME and PATH are not changed.
#
#   sh tests/install/test_install.sh [target/release/lychee]

set -u
# The archive for this processor, as install.sh chooses it.
asset=lychee-linux-x86_64.tar.gz
case "$(uname -m)" in aarch64 | arm64) asset=lychee-linux-arm64.tar.gz ;; esac
[ "$(uname -s)" != Darwin ] || asset=lychee-macos-arm64.tar.gz
root="$(cd "$(dirname "$0")/../.." && pwd)"
exe="${1:-$root/target/release/lychee}"
case "$exe" in
	/*) ;;
	*) exe="$PWD/$exe" ;;
esac
work="$(mktemp -d)"
release="$work/release"
dir="$work/installed"
installed="$dir/lychee"
failures=0
server=

cleanup() {
	[ -n "$server" ] && kill "$server" 2> /dev/null
	rm -rf "$work"
}
trap cleanup EXIT

check() {
	if [ "$1" = 0 ]; then echo "ok   $2"; else echo "FAIL $2"; failures=$((failures + 1)); fi
}

hash() {
	if command -v sha256sum > /dev/null 2>&1; then sha256sum "$1"; else shasum -a 256 "$1"; fi | cut -d ' ' -f 1
}

sums=SHA256SUMS
[ "$asset" = lychee-macos-arm64.tar.gz ] && sums=SHA256SUMS-macos-arm64

sums() {
	printf "%s  $asset\n0000000000000000000000000000000000000000000000000000000000000000  lychee-windows-x86_64.zip\n" "$1" > "$release/$sums"
}

# A release whose lychee is the given compiler with $2 appended, so that each release is a
# different file that still runs. Prints the sum of that lychee.
release() {
	rm -rf "$work/pack"
	mkdir -p "$work/pack" "$release"
	cat "$exe" > "$work/pack/lychee"
	printf '%s' "$2" >> "$work/pack/lychee"
	chmod 755 "$work/pack/lychee"
	cp "$root/LICENSE" "$work/pack/"
	echo "Lychee $1" > "$work/pack/README.txt"
	tar -czf "$release/$asset" -C "$work/pack" lychee LICENSE README.txt
	echo "$1" > "$release/VERSION"
	sums "$(hash "$release/$asset")"
	hash "$work/pack/lychee"
}

port=$(python3 -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')
mkdir -p "$release"
python3 -m http.server "$port" --bind 127.0.0.1 --directory "$release" > /dev/null 2>&1 &
server=$!
url="http://127.0.0.1:$port"
i=0
while ! curl -fs "$url/" > /dev/null 2>&1 && [ $i -lt 50 ]; do
	sleep 0.2
	i=$((i + 1))
done

run_install() { LYCHEE_RELEASE_URL="$url" LYCHEE_INSTALL_DIR="$dir" sh "$root/install.sh"; }
upgrade() { LYCHEE_RELEASE_URL="$url" "$installed" upgrade "$@"; }

first=$(release 0.10.0 first)
run_install
check $? "install exits with 0"
[ "$(hash "$installed")" = "$first" ]
check $? "lychee is the released file"
[ -x "$installed" ] && "$installed" version | grep -q '^lychee '
check $? "the installed lychee runs"

second=$(release 0.10.0 second)
run_install > /dev/null
[ "$(hash "$installed")" = "$second" ]
check $? "a second install replaces lychee"

release 0.10.0 third > /dev/null
sums "$(printf 'ab%.0s' $(seq 32))"
run_install 2> /dev/null
[ $? != 0 ] && [ "$(hash "$installed")" = "$second" ]
check $? "install refuses an archive whose SHA-256 does not match"

current="$("$installed" version | sed 's/^lychee //')"
release "$current" same > /dev/null
upgrade | grep -q "is the latest release" && [ "$(hash "$installed")" = "$second" ]
check $? "upgrade does nothing when the release is the same version"

release 99.0.0 newer > /dev/null
sums "$(printf 'cd%.0s' $(seq 32))"
upgrade 2> /dev/null
[ $? != 0 ] && [ "$(hash "$installed")" = "$second" ]
check $? "upgrade refuses an archive whose SHA-256 does not match"

newer=$(release 99.0.0 newer)
upgrade
check $? "upgrade to a newer release exits with 0"
[ "$(hash "$installed")" = "$newer" ] && [ -x "$installed" ] && "$installed" version > /dev/null
check $? "upgrade replaces lychee and the new one runs"
[ -z "$(ls -A "$dir" | grep -v '^lychee$')" ]
check $? "upgrade leaves no other files beside lychee"

if [ $failures -gt 0 ]; then
	echo "$failures failed"
	exit 1
fi
echo "all passed"
