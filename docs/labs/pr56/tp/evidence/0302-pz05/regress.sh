set -eu
docker run --rm --network none -v "$PWD/clean:/repo" -w /repo -e GOMAXPROCS=3 golang:1.27.2-bookworm bash -ec '
set -x
git rev-parse HEAD
git status --short
go version
python3 tools/pr12/workspace.py validate
python3 tools/pr12/test_workspace.py
python3 tools/pr12/workspace.py check processing --require
python3 tools/pr12/workspace.py smoke processing --require
cd services/processing
go test -race -count=1 ./...
go vet ./...
go build ./...'
