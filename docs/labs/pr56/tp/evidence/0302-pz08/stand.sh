#!/bin/bash
# From the repository root. Tag, candidate package folder, PZ6 package folder, new result directory.
set -euo pipefail
D=docs/labs/pr56/tp/evidence
tag=$1
sha=$(git rev-parse "$tag^{commit}")
source=$(git log -1 --format=%H "$sha" -- services/processing)
pkg=$(cd "$2" && pwd)
base=$(cd "$3" && pwd)
mkdir "$4"
out=$(cd "$4" && pwd)
hash=$(cut -d' ' -f1 "$D/0302-pz08/raw/${tag##*-}/processing-1.0.1-linux-arm64.tar.gz.sha256")
for mode in slim observe; do
 image=$(git show "$sha:services/processing/packaging/linux-arm64/platform.lock"|sed -n 's/^target=//p')
 if [[ $mode == observe ]];then image=${OBSERVER:-hit166-observer:go1.27.2};fi
 (
 set -ex
 docker image inspect "$image" --format '{{.Id}}'
 docker run --rm --network none --cpus=2 --memory=512m --memory-swap=512m --pids-limit=512 -e GOMAXPROCS=2 -e SOURCE="$source" -e TAG="$tag" -e HASH="$hash" -v "$pkg:/pkg:ro" -v "$base:/base:ro" -v "$PWD/$D:/lab:ro" -v "$out:/out" "$image" bash /lab/0302-pz08/install-test.sh "$mode"
 ) >"$out/$mode.log" 2>&1
done
