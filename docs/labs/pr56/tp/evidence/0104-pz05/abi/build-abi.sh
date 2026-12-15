set -eux
date -u
echo "$SOURCE_SHA"
go version
$CC --version
qemu-x86_64 --version
go env GOARCH GOOS CGO_ENABLED CC
pkg=./cmd/refund-count-lab
for mode in debug release; do
    if [ "$mode" = debug ]; then
        export CGO_CFLAGS="-O0 -g"
        flags='-gcflags=all=-N -l'
    else
        export CGO_CFLAGS="-O2 -g -DNDEBUG"
        flags=-trimpath
    fi
    go build -x -work "$flags" -ldflags='-linkmode=external -extldflags=-static' -o /out/$mode "$pkg" 2>/out/$mode.build
    grep -E ' -c count.S|/link .*refund-count-lab' /out/$mode.build
    sha256sum /out/$mode
    x86_64-linux-gnu-objdump -dl -Mintel --disassemble=inspect_refunds /out/$mode
    x86_64-linux-gnu-objdump -d -Mintel --disassemble=count_refunds /out/$mode
    qemu-x86_64 /out/$mode
    go test -exec=qemu-x86_64 -count=1 -v "$flags" "$pkg"
done
go test -exec=qemu-x86_64 -count=1 ./...
go vet ./...
go build ./...
