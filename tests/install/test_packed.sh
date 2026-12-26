#!/bin/sh
# Installs and upgrades from the very files of a release for macOS, on a Mac, before they are published:
# a folder with lychee-macos-arm64.tar.gz and SHA256SUMS-macos-arm64, served on 127.0.0.1.
#
#   sh tests/install/test_packed.sh dist bin/lychee-macos

set -u
root="$(cd "$(dirname "$0")/../.." && pwd)"
dist="$(cd "$1" && pwd)"
exe="$(cd "$(dirname "$2")" && pwd)/$(basename "$2")"
work="$(mktemp -d)"
failures=0
server=
trap '[ -n "$server" ] && kill "$server" 2> /dev/null; rm -rf "$work"' EXIT

check() {
	if [ "$1" = 0 ]; then echo "ok   $2"; else echo "FAIL $2"; failures=$((failures + 1)); fi
}

mkdir -p "$work/release" "$work/early"
cp "$dist/lychee-macos-arm64.tar.gz" "$dist/SHA256SUMS-macos-arm64" "$root/VERSION" "$work/release/"
# The same release before its file for macOS is there.
echo 99.0.0 > "$work/early/VERSION"
port=$(python3 -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')
python3 -m http.server "$port" --bind 127.0.0.1 --directory "$work" > /dev/null 2>&1 &
server=$!
url="http://127.0.0.1:$port"
i=0
while ! curl -fs "$url/" > /dev/null 2>&1 && [ $i -lt 50 ]; do
	sleep 0.2
	i=$((i + 1))
done
here="$work/installed/lychee"
install_from() { LYCHEE_RELEASE_URL="$url/$1" LYCHEE_INSTALL_DIR="$work/installed" sh "$root/install.sh"; }
upgrade_from() { from=$1; shift; LYCHEE_RELEASE_URL="$url/$from" "$here" upgrade "$@"; }

install_from release
check $? "install.sh installs the packed file"
cmp "$here" "$exe"
check $? "it is the compiler that was tested"
[ "$("$here" version)" = "lychee $(cat "$root/VERSION")" ]
check $? "it says the version of the release"
codesign -v --verbose=2 "$here"
check $? "its signature is good"
printf 'fn main() { println("hi") }\n' > "$work/hi.lych"
[ "$("$here" run "$work/hi.lych")" = hi ]
check $? "it compiles and runs a program"
upgrade_from release | grep -q "is the latest release"
check $? "upgrade does nothing at the same version"
upgrade_from release --force
check $? "upgrade --force exits with 0"
cmp "$here" "$exe" && "$here" version > /dev/null
check $? "and it is the same compiler again, which runs"
echo 99.0.0 > "$work/release/VERSION"
before=$(ls -i "$here")
upgrade_from release && [ "$(ls -i "$here")" != "$before" ] && cmp "$here" "$exe"
check $? "upgrade to a newer version replaces the file"
upgrade_from early 2> "$work/said"
[ $? = 1 ] && grep -q "has no file for macOS yet" "$work/said" && cmp "$here" "$exe"
check $? "a release without its file for macOS says so, and nothing changes"
install_from early 2> "$work/said"
[ $? = 1 ] && grep -q "try again in an hour" "$work/said" && cmp "$here" "$exe"
check $? "install.sh too"

if [ $failures -gt 0 ]; then
	echo "$failures failed"
	exit 1
fi
echo "all passed"
