#!/bin/bash
set -eu
sha=$(cat docs/labs/pr56/tp/evidence/0104-pz07/measure.sha)
w=$(mktemp -d)
git init -q "$w"
git -C "$w" fetch --quiet --depth=1 "$(git rev-parse --show-toplevel)" "$sha"
git -C "$w" checkout -q --detach FETCH_HEAD
docker run --rm --network none -v "$w:/repo" -w /repo -e GOMAXPROCS=3 golang:1.27.2-bookworm bash -ec '
set -x
git rev-parse HEAD
git status --short
python3 tools/pr12/workspace.py validate
python3 tools/pr12/test_workspace.py
python3 tools/pr12/workspace.py check processing --require
python3 tools/pr12/workspace.py smoke processing --require'
