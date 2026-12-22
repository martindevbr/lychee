#!/bin/sh
# Runs tasks and waits for them, for a machine that does nothing else, such as one of a CI.
#
#   sh tools/check/run.sh CHECK [arguments of `check start`]
set -u
check="$1"
shift
said="$("$check" start --fresh "$@")" || exit 1
echo "$said"
id="$(echo "$said" | cut -d ' ' -f 2)"
code=3
while [ "$code" = 3 ]; do
	"$check" wait "$id" --for 60
	code=$?
	# A failure is told when it happens; the others go on.
	[ "$code" = 3 ] || "$check" status "$id"
done
exit "$code"
