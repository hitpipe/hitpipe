set -eu
export GOMAXPROCS=1 GODEBUG=asyncpreemptoff=1
bin=/out/$1
sha256sum "$bin"
qemu-x86_64 -g 1234 "$bin" &
child=$!
trap 'kill "$child" 2>/dev/null || true' EXIT
sleep .3
timeout 35 gdb-multiarch -nx -q -batch -iex 'set auto-load python-scripts off' "$bin" -x /out/observe.gdb
wait "$child"
trap - EXIT
