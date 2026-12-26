#!/bin/sh
# Installs the latest Lychee release for the current user, on Linux, x86-64 or ARM64, and on macOS on Apple silicon:
#   curl -fsSL https://raw.githubusercontent.com/martindevbr/lychee/main/install.sh | sh
# The compiler goes to ~/.local/bin; LYCHEE_INSTALL_DIR chooses another directory.
# LYCHEE_RELEASE_URL downloads from another address that has the same files.
set -eu

base="${LYCHEE_RELEASE_URL:-https://github.com/martindevbr/lychee/releases/latest/download}"
base="${base%/}"
dir="${LYCHEE_INSTALL_DIR:-$HOME/.local/bin}"

fail() {
	echo "lychee: $1" >&2
	exit 1
}

case "$(uname -s)-$(uname -m)" in
	Linux-x86_64 | Linux-amd64) asset=lychee-linux-x86_64.tar.gz ;;
	Linux-aarch64 | Linux-arm64) asset=lychee-linux-arm64.tar.gz ;;
	Darwin-arm64) asset=lychee-macos-arm64.tar.gz ;;
	*) fail "there are releases for Linux on x86-64 and ARM64, macOS on Apple silicon and Windows on x86-64 only; elsewhere build from source (see the README)" ;;
esac

fetch() {
	if command -v curl > /dev/null 2>&1; then
		curl -fsSL -o "$2" "$1" || fail "cannot download $1"
	elif command -v wget > /dev/null 2>&1; then
		wget -q -O "$2" "$1" || fail "cannot download $1"
	else
		fail "install curl or wget first"
	fi
}

sum() {
	if command -v sha256sum > /dev/null 2>&1; then
		sha256sum "$1" | cut -d ' ' -f 1
	else
		shasum -a 256 "$1" | cut -d ' ' -f 1
	fi
}

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

# The file for macOS comes to a release a little later than the others, with its own sum.
sums=SHA256SUMS
if [ "$asset" = lychee-macos-arm64.tar.gz ]; then sums=SHA256SUMS-macos-arm64; fi
(fetch "$base/$sums" "$tmp/SHA256SUMS") || fail "the latest release has no $sums; if it is new, try again in an hour"
want="$(awk -v a="$asset" '{ f = $2; sub(/^\*/, "", f); if (f == a) { print tolower($1); exit } }' "$tmp/SHA256SUMS")"
[ -n "$want" ] || fail "$sums has no line for $asset"
fetch "$base/$asset" "$tmp/$asset"
got="$(sum "$tmp/$asset")"
[ "$got" = "$want" ] || fail "$asset has SHA-256 $got, but the release lists $want"

mkdir -p "$tmp/unpacked" "$dir"
tar -xzf "$tmp/$asset" -C "$tmp/unpacked"
# Written beside the old one and renamed over it, so a running lychee is never half replaced.
cp "$tmp/unpacked/lychee" "$dir/.lychee-new.$$"
chmod 755 "$dir/.lychee-new.$$"
mv -f "$dir/.lychee-new.$$" "$dir/lychee"
echo "installed $("$dir/lychee" version) in $dir/lychee"

case ":$PATH:" in
	*":$dir:"*) ;;
	*)
		profile=.profile
		[ "$(uname -s)" != Darwin ] || profile=.zprofile
		echo "$dir is not on your PATH; add it with: echo 'export PATH=\"$dir:\$PATH\"' >> ~/$profile"
		;;
esac
