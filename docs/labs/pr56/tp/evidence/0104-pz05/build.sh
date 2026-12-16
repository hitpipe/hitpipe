set -ex
go version
go env GOARCH GOOS
uname -a
gdb-multiarch --version | head -1
qemu-x86_64 --version | head -1
go build -gcflags='all=-N -l' -o /out/debug ./cmd/processing-contractcheck
go build -trimpath -o /out/release ./cmd/processing-contractcheck
readelf -h /out/debug /out/release
