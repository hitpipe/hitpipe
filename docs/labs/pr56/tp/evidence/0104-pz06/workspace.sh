#!/bin/bash
set -eu
sha=$(cat docs/labs/pr56/tp/evidence/0104-pz06/after.sha)
w=$(mktemp -d)
git init -q "$w"
git -C "$w" fetch --quiet --depth=1 "$(git rev-parse --show-toplevel)" "$sha"
git -C "$w" checkout -q --detach FETCH_HEAD
docker run --rm --network none -v "$w:/repo" -w /repo -e GOMAXPROCS=3 tp-debug06 bash -ec '
set -x
git rev-parse HEAD
git status --short
python3 tools/pr12/workspace.py check processing --require
python3 tools/pr12/workspace.py smoke processing --require'
