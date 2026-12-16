set -eux
echo "$SOURCE_SHA"
date -u
go version
echo "GOMAXPROCS=$GOMAXPROCS CGO_ENABLED=$CGO_ENABLED"
cd cmd/processing-contractcheck
# A test-only copy of run, replacing only the reader (no production edits).
sed -n '1,/^)/p; /^func run(/,$p' main.go | sed '/"os"/d;s/func run(/func runCached(/;s/sourcefacts.File{Path: \*fixture}/cached{sourcefacts.File{Path: *fixture}}/' >/out/control.go
grep 'cached{' /out/control.go
echo '{"Replace":{"/src/cmd/processing-contractcheck/control_generated_test.go":"/out/control.go"}}' >/out/overlay.json
go test -c -tags=pz07control -overlay=/out/overlay.json -o /out/series.test .
sha256sum /out/series.test
go tool objdump -s 'processing-contractcheck.packedCount$' /out/series.test >/out/asm.txt
grep -E 'VCNT|V(UADDLV|ADDV)' /out/asm.txt
(
 while true; do
    date +%s.%N; cat /proc/loadavg; head -1 /proc/stat
    sleep 0.25
 done
) > /out/load.log &
child=$!
trap 'kill "$child" 2>/dev/null || true' EXIT
PZ07=1 /out/series.test -test.v -test.run '^Test(RefundLayouts|BatchSeries|ReuseSeries)$' >/out/series.log
date -u
