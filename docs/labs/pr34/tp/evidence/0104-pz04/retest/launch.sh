#!/bin/sh
set -eu
rr=$(cd "$(dirname "$0")" && pwd)
out="$rr/linux"
image=sha256:7c462f56edc026ed75719fa4b890bc792e14541bdb75e78dc4548add5eb9c744
top -l 180 -s 1 -n 0 -stats cpu > "$rr/host-top-raw.log" 2>&1 &
monitor=$!
trap 'kill "$monitor" 2>/dev/null || true' EXIT
{
  printf 'HOST_SAMPLE_COMMAND %s\n' 'top -l 180 -s 1 -n 0 -stats cpu'
  printf 'HOST_POWERSOURCE '; pmset -g batt | awk '/drawing from/{print;exit}'
  printf 'HOST_COMMAND %s\n' 'docker run --rm --network none --mount type=bind,source=services/processing,target=/src,readonly --mount type=bind,source=linux,target=/out --mount type=bind,source=re-review,target=/protocol,readonly --tmpfs /tmp:rw,exec,size=134217728 -w /src -e GOTOOLCHAIN=local -e GOMAXPROCS=10 -e HIT167_SHA -e HIT167_PROTOCOL -e HIT167_IMAGE -e HIT167_HOST IMAGE sh /protocol/linux-retest.sh'
  if docker run --rm --network none --mount "type=bind,source=$PWD/services/processing,target=/src,readonly"     --mount "type=bind,source=$out,target=/out" --mount "type=bind,source=$rr,target=/protocol,readonly"     --tmpfs /tmp:rw,exec,size=134217728 -w /src -e GOTOOLCHAIN=local -e GOMAXPROCS=10     -e "HIT167_SHA=$(git rev-parse HEAD)" -e "HIT167_PROTOCOL=$(git rev-parse HEAD^)" -e "HIT167_IMAGE=$image"     -e "HIT167_HOST=$(uname -sm), macOS $(sw_vers -productVersion), $(sysctl -n hw.model), logical CPUs $(sysctl -n hw.logicalcpu), RAM $(sysctl -n hw.memsize) bytes"     "$image" sh /protocol/linux-retest.sh
  then rc=0; else rc=$?; fi
  printf 'DOCKER_EXIT %s\n' "$rc"
} > "$out/run.log" 2>&1
kill "$monitor" 2>/dev/null || true
wait "$monitor" 2>/dev/null || true
trap - EXIT
{ printf 'Host local time Europe/Moscow; includes the Linux VM\n'; awk '/^[0-9][0-9][0-9][0-9]\/|^Load Avg:|^CPU usage:/ {sub(/[[:blank:]]+$/,"");print}' "$rr/host-top-raw.log"; } > "$out/host-load.log"
tail -14 "$out/run.log"
exit "$rc"
