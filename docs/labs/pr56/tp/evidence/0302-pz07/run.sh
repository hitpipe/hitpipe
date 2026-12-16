#!/bin/bash
# From the repository root. Mode, code revision, new output directory.
set -euo pipefail
D=docs/labs/pr56/tp/evidence/0302-pz07
mode=$1
sha=$(git rev-parse "$2^{commit}")
mkdir "$3"
dest=$(cd "$3" && pwd)
exec >"$dest/run.log" 2>&1
set -x
date -u
git rev-parse HEAD
git status --short -- "$D"
echo "$sha"
image=${IMAGE:-hit166-observer:go1.27.2}
docker image inspect "$image" --format '{{.Id}}'
src=$(mktemp -d)
trap 'rm -rf "$src"' EXIT
git archive "$sha:services/processing" | tar -xf - -C "$src"
cp "$D/check.py" "$src/"
docker run --rm --network none -e GOMAXPROCS=2 -v "$src:/src:ro" -w /src -v "$dest:/out" "$image" bash -exc '
uname -srm
go version
python3 -V
strace -V
go build -trimpath -buildvcs=false -o /tmp/check ./cmd/processing-contractcheck
sha256sum /tmp/check testdata/valid.json check.py
python3 check.py "$1" "$2" > /out/summary.log
cat /out/summary.log
if [[ $1 == after ]]; then
 go test -v -count=1 ./internal/adapters/fixtures/input ./cmd/processing-contractcheck -run "Test(Preflight|FixtureBudget|ReadClosesAfterPartialReadError|StrictFixture|CLIConfiguration)"
fi' bash "$mode" "$sha"
echo exit=0
