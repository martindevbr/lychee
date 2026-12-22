#!/bin/bash
# The https server of Lychee against nginx (OpenSSL) on Linux: new connections per second with
# full handshakes, requests per second on kept connections, and the speed of a large file, each
# with the processor time that the server used, which other programs on the machine disturb
# less. The server has processors SERVER_CPUS (0,1: one core with two threads) and the load the
# others; ab (apache2-utils) makes the load, several at once, since each is one thread.
#
#   lychee build --target linux tests/tools/tls_server.lych -o /tmp/tls_server
#   bash docs/bench/https/run_linux.sh /tmp/tls_server CERT.pem KEY.pem
#
# Both use TLS 1.3 with TLS_AES_128_GCM_SHA256, X25519 and the same P-256 certificate, on
# 127.0.0.1. Prints one line per server and round.
export LYCHEE_HOST=127.0.0.1
server=$(realpath "$1") cert=$(realpath "$2") key=$(realpath "$3")
dir=$(mktemp -d)
cd "$dir" || exit 1
head -c 200000000 /dev/urandom > big.bin
cat > nginx.conf <<END
worker_processes 2;
pid $dir/nginx.pid;
error_log $dir/error.log;
daemon off;
events { worker_connections 4096; }
http {
	access_log off;
	keepalive_requests 1000000000;
	sendfile on;
	server {
		listen 127.0.0.1:18445 ssl reuseport backlog=4096;
		ssl_certificate $cert;
		ssl_certificate_key $key;
		ssl_protocols TLSv1.3;
		ssl_conf_command Ciphersuites TLS_AES_128_GCM_SHA256;
		ssl_ecdh_curve X25519;
		location = /bench { default_type text/plain; return 200 "hello"; }
		location = /file { alias $dir/big.bin; }
	}
}
END
cpus=${SERVER_CPUS:-0,1}
load=${LOAD_CPUS:-2-11}
many() { # requests per ab, options
	n=$1
	shift
	for _ in 1 2 3 4 5 6; do taskset -c $load ab -q -f TLS1.3 -Z TLS_AES_128_GCM_SHA256 -n $n -c 16 "$@" 2>/dev/null | awk '/Requests per second/ {print $4} /Failed requests/ && $3 != 0 {print "FAILED " $3 > "/dev/stderr"}' & done | awk '{s += $1} END {printf "%.0f", s}'
}
file() {
	t0=$(date +%s%N)
	for _ in 1 2 3 4; do taskset -c $load curl -sk --tls13-ciphers TLS_AES_128_GCM_SHA256 "https://127.0.0.1:$1/file" -o /dev/null & done
	wait $(jobs -p | grep -v "^$pid$")
	echo $((800000 / (($(date +%s%N) - t0) / 1000000)))
}
used() { # processor time of the server and its workers, in ticks of 10 ms
	cat /proc/$pid/stat $(pgrep -P $pid | sed 's|.*|/proc/&/stat|') 2>/dev/null | sed 's/.*) //' | awk '{s += $12 + $13} END {print s}'
}
for round in $(seq ${ROUNDS:-3}); do
	for who in lychee nginx; do
		if [ $who = lychee ]; then
			port=18444
			taskset -c $cpus "$server" $port 0 "$cert" "$key" > log 2>&1 &
		else
			port=18445
			taskset -c $cpus nginx -e "$dir/error.log" -c "$dir/nginx.conf" > log 2>&1 &
		fi
		pid=$!
		sleep 1
		a=$(used)
		h=$(many 5000 https://127.0.0.1:$port/bench)
		b=$(used)
		r=$(many 200000 -k https://127.0.0.1:$port/bench)
		c=$(used)
		f=$(file $port)
		d=$(used)
		# 30,000 connections, 1,200,000 requests and 800 MB, in microseconds of the processor.
		echo "$who: $h handshakes/s ($(((b - a) / 3)) us each), $r requests/s ($(((c - b) * 10 / 1200)).$(((c - b) * 100 / 1200 % 10)) us each), $f MB/s ($(((d - c) * 10000 / 800)) us per MB)"
		kill $pid
		wait $pid 2>/dev/null
		sleep 1
	done
done
cat error.log 2>/dev/null | grep -v notice | head -5
rm -rf "$dir"
