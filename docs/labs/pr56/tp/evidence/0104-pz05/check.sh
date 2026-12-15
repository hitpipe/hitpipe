set -ex
go version
go env GOOS GOARCH CGO_ENABLED
go test -exec=qemu-x86_64 -count=1 -run TestFixtureOffset -v ./internal/adapters/fixtures/input
go test -exec=qemu-x86_64 -count=1 ./...
go vet ./...
go build ./...
go build -gcflags='all=-N -l' -o /out/fixed ./cmd/processing-contractcheck
go build -trimpath -o /out/fixed-release ./cmd/processing-contractcheck
for exe in fixed fixed-release; do
 for trial in 1 2 3; do
  code=0
  qemu-x86_64 /out/$exe --fixture /out/bad.json --format json || code=$?
  test "$code" = 2
 done
 qemu-x86_64 /out/$exe --fixture testdata/valid.json --format json
 qemu-x86_64 /out/$exe --fixture testdata/refunded.json --format json
done
