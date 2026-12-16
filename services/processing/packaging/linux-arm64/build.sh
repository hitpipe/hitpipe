#!/bin/bash
# Called from the repository root in the pinned Linux builder.
set -euo pipefail
export GOTOOLCHAIN=local GOOS=linux GOARCH=arm64 CGO_ENABLED=0
export LC_ALL=C
umask 022
git config --global --add safe.directory /src
[[ -z $(git status --porcelain) ]] || { echo 'Dirty source' >&2; exit 1; }
sha=$(git log -1 --format=%H -- services/processing)
[[ -n $sha ]]
git diff --exit-code "$sha" HEAD -- services/processing
cd services/processing
p=packaging/linux-arm64
[[ $(go env GOVERSION) == "go$(sed -n 's/^go=//p' "$p/platform.lock")" ]]
echo "head=$(git rev-parse HEAD) source=$sha target=$GOOS/$GOARCH"
go version
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
for version in 1.0.0 1.0.1; do
    name=processing-$version-linux-arm64
    d=$work/$name
    mkdir "$d"
    cp "$p"/{install.sh,hp-check,INSTALL.md,platform.lock,output.conf.default} testdata/valid.json "$d"
    printf 'version=%s\nsource=%s\n' "$version" "$sha" >"$d/VERSION"
    if [[ $version == 1.0.1 ]]; then
        sed -i '/^# HELP$/cif [[ $# == 1 \&\& $1 == --help ]]; then echo "hp-check [--version|--help]"; exit 0; fi' "$d/hp-check"
    fi
    go build -buildvcs=false -trimpath -ldflags "-s -w -X main.version=$version -X main.commit=$sha -X main.dirty=false -X main.buildMode=release" -o "$d/processing-contractcheck" ./cmd/processing-contractcheck
    go version -m "$d/processing-contractcheck"
    (cd "$d"; chmod 644 ./*; chmod 755 install.sh hp-check processing-contractcheck
     bash -n hp-check; bash -n install.sh; sha256sum ./* >SHA256SUMS; sha256sum -c SHA256SUMS)
    tar --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner -C "$work" -cf - "$name" | gzip -n >"/out/$name.tar.gz"
    (cd /out; sha256sum "$name.tar.gz" >"$name.tar.gz.sha256"; sha256sum -c "$name.tar.gz.sha256"; cat "$name.tar.gz.sha256")
done
