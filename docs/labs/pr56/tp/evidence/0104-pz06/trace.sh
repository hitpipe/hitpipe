set -eu
cd /out
export GOMAXPROCS=1 GODEBUG=asyncpreemptoff=1
qemu-x86_64 -g 1234 ./before --fixture "$1.json" --format json &
child=$!
trap 'kill "$child" 2>/dev/null || true' EXIT
sleep .3
timeout 15 gdb-multiarch -nx -q -batch -iex 'set auto-load python-scripts off' ./before -x session.gdb
wait "$child"
trap - EXIT
