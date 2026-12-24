#!/bin/sh
# New HTTPS connections with RSA 2048 for the root and the server, on Linux, for one or more
# versions of Lychee in turns: the client fresh.lych against `openssl s_server`, then the server
# tests/tools/tls_server.lych with the client of the last version. TLS 1.3, X25519. The client
# checks two signatures for each connection, the server makes one.
#
#   sh docs/bench/https/rsa.sh "before/lychee target/release/lychee" [rounds] [requests]
set -e
export LYCHEE_HOST=127.0.0.1
root=$(cd "$(dirname "$0")/../../.." && pwd) rounds=${2:-9} requests=${3:-1000}
dir=$(mktemp -d)
all=""
for lychee in $1; do
	name=v$(echo $all | wc -w)
	"$lychee" build "$root/docs/bench/https/fresh.lych" -o "$dir/client-$name" > /dev/null
	"$lychee" build "$root/tests/tools/tls_server.lych" -o "$dir/server-$name" > /dev/null
	echo "$name = $lychee"
	all="$all $name" last=$name
done
cd "$dir"
openssl req -x509 -newkey rsa:2048 -nodes -keyout ca.key -out ca.pem -days 2 -subj /CN=BenchRoot -addext keyUsage=critical,keyCertSign,cRLSign 2> /dev/null
openssl req -newkey rsa:2048 -nodes -keyout rsa.key -out rsa.csr -subj /CN=localhost 2> /dev/null
printf 'subjectAltName=DNS:localhost\nbasicConstraints=CA:FALSE\n' > ext.txt
openssl x509 -req -in rsa.csr -CA ca.pem -CAkey ca.key -CAcreateserial -out rsa.pem -days 2 -extfile ext.txt 2> /dev/null
echo hello > bench
export SSL_CERT_FILE="$dir/ca.pem"
trap 'kill $pids; rm -rf "$dir"' EXIT
pids=""
taskset -c 2 openssl s_server -quiet -accept 18500 -cert rsa.pem -key rsa.key -WWW -tls1_3 -groups X25519 > /dev/null 2>&1 &
pids="$pids $!"
port=18500
for name in $all; do
	port=$((port + 1))
	taskset -c 2 ./server-$name $port 0 rsa.pem rsa.key > /dev/null 2>&1 &
	pids="$pids $!"
done
sleep 1
for i in $(seq "$rounds"); do
	port=18500
	for name in $all; do
		echo "client $name, openssl s_server: $(taskset -c 4 ./client-$name https://localhost:18500/bench "$requests")"
	done
	for name in $all; do
		port=$((port + 1))
		echo "server $name: $(taskset -c 4 ./client-$last https://localhost:$port/bench "$requests")"
	done
done
