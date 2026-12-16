#!/bin/bash
set -eu
lab=docs/labs/pr56/tp/evidence/0302-pz05
(cd "$lab" && shasum -a 256 -c SHA256SUMS)
w=$(mktemp -d)
echo "Working directory $w"
cp "$lab"/*.sh "$lab/source.sha" "$lab"/*.sha256 "$w/"
ln -s "$(git rev-parse --show-toplevel)" "$w/repo"
cd "$w"
mkdir -p raw
bash build-local.sh
for check in *.sha256; do cmp "$check" "packages/$check"; done
bash negative.sh
bash experiment.sh
bash regress.sh
