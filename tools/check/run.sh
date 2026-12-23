#!/bin/sh
# Runs tasks and waits for them, for a machine that does nothing else, such as one of a CI.
#
#   sh tools/check/run.sh CHECK [arguments of `check start`]
set -u
check="$1"
shift
said="$("$check" start --fresh "$@")" || exit 1
echo "$said"
id="$(echo "$said" | sed -n 's/^run \([0-9]*\) started.*/\1/p')"
code=3
while [ "$code" = 3 ]; do
	# A failure is told when it happens; the others go on.
	"$check" wait "$id" --for 60
	code=$?
done
# On GitHub each task that did not pass is a line of the summary, by its name.
if [ -n "${GITHUB_ACTIONS:-}" ]; then
	runs="$(dirname "$(dirname "$check")")/runs/$id"
	"$check" status "$id" > "$runs/said.txt"
	sed -n 's/^\(FAILED\|KILLED\) \([^ ]*\) (\([^)]*\)): \(.*\)/::error title=\2::\1 on \3: \4/p; s/^\(NO RESULT\|NO PLAN\|BLOCKED\|FAILED\|KILLED\)[,:]* \([a-z].*\)/::error title=the run::\1 \2/p' "$runs/said.txt"
	echo "::group::Every task with its time in milliseconds"
	sed 's/,"note":""}/}/' "$runs"/out-*.txt
	echo "::endgroup::"
fi
exit "$code"
