#!/bin/sh
# Builds the tool with a released lychee and puts it where all worktrees of this machine use it.
#
#   sh tools/check/install.sh LYCHEE HOME [LYCHEE_OF_LINUX]
#
# HOME is a directory of its own, such as target/check of the main worktree. The seeds, from
# which the compiler under test is built, are copies of the released ones.
set -eu
here="$(cd "$(dirname "$0")" && (pwd -W 2> /dev/null || pwd))"
mkdir -p "$2/bin" "$2/seed" "$2/queue" "$2/runs"
put() {
	# What is running can be renamed, not written over.
	if [ -e "$2" ]; then mv -f "$2" "$2.old.$$"; fi
	mv "$1" "$2"
	rm -f "$2".old.* 2> /dev/null || true
}
"$1" build --target linux "$here/main_linux.lych" -o "$2/bin/new"
put "$2/bin/new" "$2/bin/check-linux"
case "$1" in
*.exe)
	"$1" build "$here/main_windows.lych" -o "$2/bin/new.exe"
	put "$2/bin/new.exe" "$2/bin/check.exe"
	cp "$1" "$2/seed/lychee.exe"
	cp "${3:?the lychee of the same release for Linux}" "$2/seed/lychee-linux"
	;;
*) cp "$1" "$2/seed/lychee-linux" ;;
esac
