#!/bin/sh
# Builds the tool with a released lychee and puts it where all worktrees of this machine use it.
#
#   sh tools/check/install.sh LYCHEE HOME [LYCHEE_OF_LINUX]
#
# HOME is a directory of its own, such as target/check of the main worktree. The seeds, from
# which the compiler under test is built, are copies of the released ones.
set -eu
here="$(cd "$(dirname "$0")" && (pwd -W 2> /dev/null || pwd))"
mkdir -p "$2"
# For this user alone: whoever can write there starts programs in the user's name.
case "$1" in
*.exe) MSYS_NO_PATHCONV=1 icacls "$(cygpath -w "$2")" /inheritance:r /grant:r "$("$SYSTEMROOT/System32/whoami.exe" | tr -d '\r'):(OI)(CI)F" "*S-1-5-18:(OI)(CI)F" "*S-1-5-32-544:(OI)(CI)F" /q > /dev/null ;;
*) chmod 700 "$2" ;;
esac
mkdir -p "$2/bin" "$2/seed" "$2/queue" "$2/runs"
put() {
	# What is running can be renamed, not written over.
	if [ -e "$2" ]; then mv -f "$2" "$2.old.$$"; fi
	mv "$1" "$2"
	rm -f "$2".old.* 2> /dev/null || true
}
keep() { cmp -s "$1" "$2" || cp "$1" "$2"; }
"$1" build --target linux "$here/main_linux.lych" -o "$2/bin/new"
# Named by its content and never replaced: WSL runs a program that took the place of a running
# one with pages of the old, and it crashes.
name="check-linux-$(sha256sum "$2/bin/new" | cut -c1-12)"
if [ -e "$2/bin/$name" ]; then rm "$2/bin/new"; else mv "$2/bin/new" "$2/bin/$name"; fi
printf %s "$name" > "$2/bin/linux"
case "$1" in
*.exe)
	"$1" build "$here/main_windows.lych" -o "$2/bin/new.exe"
	put "$2/bin/new.exe" "$2/bin/check.exe"
	keep "$1" "$2/seed/lychee.exe"
	# Only for tasks in WSL.
	if [ -n "${3:-}" ]; then keep "$3" "$2/seed/lychee-linux"; fi
	;;
*)
	# The one for Windows too, for a CI that builds once for both.
	"$1" build --target windows "$here/main_windows.lych" -o "$2/bin/check.exe"
	keep "$1" "$2/seed/lychee-linux"
	ln -sf "$name" "$2/bin/check"
	;;
esac
