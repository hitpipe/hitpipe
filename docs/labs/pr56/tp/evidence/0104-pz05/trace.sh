set -eu
binary=$1
script=$2
export GOMAXPROCS=1 GODEBUG=asyncpreemptoff=1
qemu-x86_64 -g 1234 "/out/$binary" --fixture /out/bad.json --format json &
child=$!
trap 'kill "$child" 2>/dev/null || true' EXIT
sleep .2
timeout 25 gdb-multiarch -nx -q -batch "/out/$binary" -ex 'set pagination off' -ex 'set architecture i386:x86-64' -ex 'target remote :1234' -ex 'handle SIGURG nostop noprint pass' -x "/out/$script"
wait "$child"
