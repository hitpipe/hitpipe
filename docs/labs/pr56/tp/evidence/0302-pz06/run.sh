#!/bin/bash
# Run from repository root with both source commits available.
set -euo pipefail
D=docs/labs/pr56/tp/evidence/0302-pz06
out=${1:?new result directory}
mkdir "$out"
out=$(cd "$out" && pwd)
exec >"$out/run.log" 2>&1
set -x
date -u
git rev-parse HEAD
git status --short -- "$D" services/processing
docker version --format '{{.Server.Version}}'
A=4060506b40f19683b99682781f182016226efcad
B=31522ae7b9a9ec772d0977879cf59031380f966f
git merge-base --is-ancestor "$A" "$B"
git diff "$A" "$B" -- services/processing/internal/adapters/fixtures/input/input.go
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
for v in A B; do
 mkdir "$tmp/$v"
 git archive "${!v}:services/processing" | tar -xf - -C "$tmp/$v"
done
cp "$D"/{measure.go,summary.py} "$tmp/"
docker run --rm --platform linux/arm64 --network none --cpus=2 --memory=512m --memory-swap=512m --pids-limit=512 -e CGO_ENABLED=0 -e GOMAXPROCS=2 -v "$tmp:/src:ro" -v "$out:/out" -w /tmp golang:1.27.2-bookworm@sha256:5cf287a799e6b94384bad13d16b14904c531f51ba65792237e122ce42b392f61 bash -exc '
uname -srm
go version
python3 -V
cat /sys/fs/cgroup/{cpu.max,memory.max,pids.max}
for v in A B; do
 (cd /src/$v && go build -trimpath -buildvcs=false -o /tmp/$v ./cmd/processing-contractcheck && go test -count=1 -v ./internal/domain/eligibility -run "^TestDeterminismAndOwnership$")
done
cmp /src/{A,B}/testdata/valid.json
cp /src/B/testdata/valid.json .
go build -trimpath -o measure /src/measure.go
sha256sum A B measure valid.json > /out/inputs.sha256
cat /out/inputs.sha256
date -u
cat /proc/loadavg
./measure > /out/rows.ndjson
cat /proc/loadavg
date -u
sha256sum -c /out/inputs.sha256
cd /out
python3 /src/summary.py > summary.log
cat summary.log'
echo exit=0
