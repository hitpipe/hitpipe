#!/bin/bash
set -eu
mkdir -p raw
target=debian:bookworm-slim@sha256:e67eeead736ff7bbe258ef088bff683635c561b1fcfefad0806c1df4ab49ce0e
peer=busybox:1.37.0-musl@sha256:ab3c17bffe320906cb217e1ef8d840a2c188a4a133b53216f6f10acb6360981d
p=$(docker create "$peer")
c=$(docker run -d --network none "$target" sleep infinity)
trap 'docker rm -f "$c" "$p" >/dev/null' EXIT
echo "$c"
docker inspect --format 'mounts={{json .Mounts}} network={{.HostConfig.NetworkMode}}' "$c"
docker cp "$p:/bin/busybox" - | docker cp - "$c:/tmp"
docker exec "$c" mv /tmp/busybox /peer
for stage in clean install rights peer fault config upgrade restore; do
    if [ "$stage" = install ]; then docker cp packages "$c:/delivery"; fi
    rc=0
    docker exec -i "$c" bash -s -- "$stage" <stand.sh >"raw/$stage.log" 2>&1 || rc=$?
    echo "stage=$stage exit=$rc" >>"raw/$stage.log"
    cat "raw/$stage.log"
    test "$rc" = 0
done
