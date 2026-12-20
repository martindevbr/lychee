#!/bin/sh
# Runs the HTTP benchmark on Linux with the server and the load generator on separate cores.
#   sh run_linux.sh ./load name=command ...
# Environment: CONNS (64), SECS (10), SERVER_CPUS (0-3), LOAD_CPUS (4-11), URL_PATH (/).
load=$1
shift
for spec in "$@"; do
	name=${spec%%=*}
	cmd=${spec#*=}
	taskset -c "${SERVER_CPUS:-0-3}" $cmd 8080 > /dev/null 2>&1 &
	pid=$!
	sleep 1.5
	printf '%-10s ' "$name"
	taskset -c "${LOAD_CPUS:-4-11}" "$load" 127.0.0.1:8080 "${CONNS:-64}" "${SECS:-10}" "${URL_PATH:-/}"
	kill $pid
	wait $pid 2> /dev/null
	sleep 1
done
