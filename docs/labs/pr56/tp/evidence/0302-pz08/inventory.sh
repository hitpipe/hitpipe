#!/bin/bash
# Run in repository root. tag, package directory, result directory, scanner directory.
set -euo pipefail
tag=$1; pkg=$(cd "$2" && pwd); out=$(cd "$3" && pwd); tool=$(cd "$4" && pwd)
name=processing-1.0.1-linux-arm64
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
sha=$(git rev-parse "$tag^{commit}")
git archive "$sha:services/processing" | tar -xf - -C "$tmp"
image=$(sed -n 's/^builder=//p' "$tmp/packaging/linux-arm64/platform.lock")
exec >"$out/inventory.log" 2>&1
set -x
date -u
echo "$sha" "$image"
(cd "$pkg"; shasum -a 256 -c "$name.tar.gz.sha256")
tar xzf "$pkg/$name.tar.gz" -C "$tmp"
src=$(git log -1 --format=%H "$sha" -- services/processing)
test "$(sed -n 's/^source=//p' "$tmp/$name/VERSION")" = "$src"
git diff --exit-code "$src" "$sha" -- services/processing
docker run --network none --rm -v "$tmp:/src:ro" -w /src -v "$out:/out" -e CGO_ENABLED=0 "$image" bash -exc '
go version
bin=processing-1.0.1-linux-arm64/processing-contractcheck
go version -m "$bin" > /out/buildinfo.txt
cat /out/buildinfo.txt
grep -F "go$(sed -n s/^go=//p packaging/linux-arm64/platform.lock)" /out/buildinfo.txt
go list -deps -f "{{.ImportPath}} {{.Standard}}" ./cmd/processing-contractcheck > /out/imports.txt
go list -m all > /out/modules.txt
cd processing-1.0.1-linux-arm64
sha256sum -c SHA256SUMS
sha256sum * > /out/files.sha256
cat VERSION
./processing-contractcheck --version'
docker run --rm -v "$tmp/$name/processing-contractcheck:/bin/rc:ro" -v "$tool/govulncheck:/bin/check:ro" "$image" /bin/check -mode binary -json /bin/rc >"$out/scan.json"
echo exit=0
