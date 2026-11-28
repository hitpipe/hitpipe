#!/bin/sh
set -eu
run() {
    printf '\nCOMMAND'
    printf ' [%s]' "$@"
    printf '\n'
    if "$@"; then result=0; else result=$?; fi
    printf 'EXIT %s\n' "$result"
    return "$result"
}
printf 'CODE_SHA %s\nPREDICTION_SHA %s\n' "$HIT167_SHA" "$HIT167_PREDICT"
printf 'UTC '; date -u +%FT%TZ
printf 'CWD '; pwd
printf 'IMAGE %s\n' "$HIT167_IMAGE"
printf 'HOST %s\n' "$HIT167_HOST"
run uname -smr
run go version
run go env GOOS GOARCH GOTOOLCHAIN CGO_ENABLED
run cat /sys/fs/cgroup/cpu.max /sys/fs/cgroup/cpuset.cpus.effective /sys/fs/cgroup/memory.max
run stat -f -c %T /tmp
run sha256sum testdata/valid.json
run go test -c -o /tmp/hit167-measure.test ./internal/experiments/execution
run sha256sum /tmp/hit167-measure.test
(
  cd internal/experiments/execution
  printf 'MEASUREMENT_CWD '; pwd
  run env HIT167_MEASURE=1 /tmp/hit167-measure.test -test.v -test.run '^TestMeasureExecution$'
) > /out/samples.log 2>&1
run go test -count=1 -v -tags hit167_race_demo ./internal/experiments/execution -run '^TestUnsafeSummaryExperiment$' > /out/race-frequency.log 2>&1
if run go test -race -count=1 -v -tags hit167_race_demo ./internal/experiments/execution -run '^TestUnsafeSummaryExperiment$' > /out/race-negative.log 2>&1; then
    echo 'The intentional race did not fail'; exit 1
fi
grep -q 'WARNING: DATA RACE' /out/race-negative.log
grep -q '^EXIT 1$' /out/race-negative.log
run go test -race -count=1 -v ./... > /out/go-race.log 2>&1
run go vet ./... > /out/go-vet.log 2>&1
run go build ./... > /out/go-build.log 2>&1
echo 'EXPERIMENT AND VERIFICATION COMPLETE'
