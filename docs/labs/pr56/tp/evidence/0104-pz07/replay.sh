#!/bin/bash
set -eu
lab=docs/labs/pr56/tp/evidence/0104-pz07
(cd "$lab" && shasum -a 256 -c SHA256SUMS)
w=$(mktemp -d)
echo "Output $w/out"
mkdir "$w/out"
cp "$lab"/*.sh "$lab"/*.sha "$lab"/summary.py "$w/out/"
for phase in profile measure; do
    sha=$(cat "$lab/$phase.sha")
    mkdir "$w/$phase"
    git archive "$sha" services/processing | tar -xf - -C "$w/$phase"
    docker run --rm --network none -v "$w/$phase/services/processing:/src:ro" -v "$w/out:/out" -w /src -e CGO_ENABLED=0 -e GOMAXPROCS=1 -e SOURCE_SHA="$sha" golang:1.27.2-bookworm bash -ec '
      test "$(go env GOARCH)" = arm64
      bash /out/"$1".sh
      if [ "$1" = profile ]; then
        bash /out/top.sh
      else
        go tool objdump -s "processing-contractcheck.TestBatchSeries.func[1-7]$" /out/series.test > /out/loops.txt
        bash /out/check.sh
      fi' bash "$phase"
done
python3 "$w/out/summary.py"
