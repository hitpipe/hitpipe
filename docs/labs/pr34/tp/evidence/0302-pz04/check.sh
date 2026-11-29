#!/bin/sh
set -eu
run() {
  printf '\nCOMMAND'; printf ' [%s]' "$@"; printf '\n'
  if "$@"; then rc=0; else rc=$?; fi
  printf 'EXIT %s\n' "$rc"
  return "$rc"
}
printf 'SOURCE %s\nBASELINE %s\nCONTROL %s\nPROTOCOL %s\nIMAGE %s\n' "$SOURCE" "$BASELINE" "$CONTROL" "$PROTOCOL" "$IMAGE"
date -u +%FT%TZ
run uname -smr
run go version
run strace -V
run sha256sum /src/testdata/valid.json

(
  cd /baseline
  printf 'CWD %s\nSOURCE %s\n' "$PWD" "$BASELINE"
  run go test -count=1 -v ./internal/adapters/fixtures/input
) > /out/baseline.log 2>&1

(
  cd /control
  printf 'CWD %s\nSOURCE %s\n' "$PWD" "$CONTROL"
  run go version
  run go test -count=1 -v ./internal/adapters/fixtures/input -run '^TestReadClosesAfterPartialReadError$'
) > /out/regression-before.log 2>&1 && exit 1
grep -q 'fixture descriptor still open after partial read failure' /out/regression-before.log
grep -q '^EXIT 1$' /out/regression-before.log

(
  cd /src
  printf 'CWD %s\nSOURCE %s\n' "$PWD" "$SOURCE"
  run go version
  run go test -count=1 -v ./internal/adapters/fixtures/input -run '^TestReadClosesAfterPartialReadError$'
) > /out/regression-after.log 2>&1

cd /src
run go test -c -o /tmp/hit168-input.test ./internal/adapters/fixtures/input
run sha256sum /tmp/hit168-input.test
(
  cd /src/internal/adapters/fixtures/input
  printf 'CWD %s\nSOURCE %s\n' "$PWD" "$SOURCE"
  run strace -f -ttt -yy -s 64 -e trace=openat,read,close,readlinkat,getdents64,newfstatat,fstat -o /out/lifecycle.trace /tmp/hit168-input.test -test.v -test.run '^TestFixtureResourceLifecycleLinux$'
) > /out/lifecycle.log 2>&1
run go test -count=1 -v ./internal/adapters/intake/sourcefacts > /out/fast-sourcefacts.log 2>&1
run go test -count=1 -v ./internal/adapters/fixtures/input -run '^(TestReadClosesAfterPartialReadError|TestFixtureResourceLifecycleLinux)$' > /out/fast-fixtures.log 2>&1
run go test -race -count=1 -v ./... > /out/go-race.log 2>&1
run go vet ./... > /out/go-vet.log 2>&1
run go build ./... > /out/go-build.log 2>&1
printf 'HIT-168 checks complete\n'
