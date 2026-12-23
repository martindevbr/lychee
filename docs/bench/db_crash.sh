#!/bin/bash
# Kills the writer of db_crash.lych at random moments and checks the database after each kill.
# Usage: lychee build docs/bench/db_crash.lych -o db_crash.exe
#        bash docs/bench/db_crash.sh ./db_crash.exe /tmp/crash.db 200 [threads]
exe=$1
db=$2
rounds=$3
rm -f "$db" "$db-wal"
i=0
while [ $i -lt $rounds ]; do
	ms=$(( (RANDOM % 900) + 100 ))
	timeout -s KILL "0.$(printf '%03d' $ms)" "$exe" write "$db" $4
	code=$?
	# 137: killed. Anything else is an error that the writer found itself.
	[ $code -ne 137 ] && [ $code -ne 124 ] && { echo "the writer ended with $code"; exit 1; }
	# A process killed inside a sync dies when the call returns: wait for its lock to go.
	tries=0
	while true; do
		out=$("$exe" check "$db" 2>&1)
		case "$out" in
			*"cannot open"*) tries=$((tries + 1)); [ $tries -gt 200 ] && break; sleep 0.02 ;;
			*) break ;;
		esac
	done
	echo "$out"
	case "$out" in
		ok*) ;;
		*) echo "FAILED after round $i"; exit 1 ;;
	esac
	i=$((i + 1))
done
echo "all $rounds rounds passed"
