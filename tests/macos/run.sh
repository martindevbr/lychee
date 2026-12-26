#!/bin/sh
# Runs a program for macOS with a limit of time, and when a signal ended it says all that the system knows:
#   sh tests/macos/run.sh SECONDS program [arguments]
limit=$1
shift
# macOS has no `timeout`.
perl -e 'alarm shift; exec @ARGV or die "$!\n"' "$limit" "$@"
code=$?
if [ $code -gt 128 ]; then
	{
		echo "== $1 ended with signal $((code - 128))"
		file "$1"
		otool -l "$1" | head -150
		codesign -v --verbose=4 "$1"
		sleep 3
		new=$(ls -t "$HOME"/Library/Logs/DiagnosticReports/*.ips /Library/Logs/DiagnosticReports/*.ips 2> /dev/null | head -1)
		[ -n "$new" ] && head -c 12000 "$new"
		[ $code = 142 ] || perl -e 'alarm 90; exec @ARGV' lldb --batch -o run -o "register read" -o bt -o "disassemble --pc" -o "image list" -- "$@" < /dev/null
	} >&2 2>&1
fi
exit $code
