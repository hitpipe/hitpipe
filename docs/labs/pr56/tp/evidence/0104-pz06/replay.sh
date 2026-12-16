#!/bin/bash
set -eu
lab=docs/labs/pr56/tp/evidence/0104-pz06
w=$(mktemp -d)
echo "Temporary outputs $w"
mkdir "$w/out"
cp "$lab"/*.{sha,sh,py,gdb} "$w/out/"
docker build -t tp-debug06 - < "$lab/Dockerfile"
for version in before red after; do
    sha=$(cat "$lab/$version.sha")
    echo "$version $sha"
    mkdir "$w/$version"
    git archive "$sha" | tar -xf - -C "$w/$version"
    docker run --rm --network none -e GOMAXPROCS=3 -v "$w/$version:/repo" -v "$w/out:/out" -w /repo/services/processing tp-debug06 bash -ec '
    set -x
    case "$1" in
      before)
        go build -gcflags="all=-N -l" -o /out/base ./cmd/processing-contractcheck
        python3 /out/probe.py
        GOARCH=amd64 CGO_ENABLED=0 go build -gcflags="all=-N -l" -o /out/before ./cmd/processing-contractcheck
        bash /out/pre.sh
        bash /out/show.sh 1
        bash /out/show.sh 2
        ;;
      red)
        rc=0
        go test -count=1 -v -run "^TestSessionTimeAtCollection$" ./internal/domain/eligibility || rc=$?
        test "$rc" = 1
        ;;
      after)
        bash /out/post.sh
        bash /out/show.sh 3
        bash /out/show.sh 4
        ;;
    esac' bash "$version"
done
for name in normal equal late future; do cmp "$lab/$name.json" "$w/out/$name.json"; done
