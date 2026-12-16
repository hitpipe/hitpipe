set -eux
date -u
cat /out/after.sha
GOARCH=amd64 CGO_ENABLED=0 go build -gcflags='all=-N -l' -o /out/after ./cmd/processing-contractcheck
sha256sum /out/after /out/{normal,equal,late,future}.json
python3 /out/cases.py compare
python3 /out/cases.py trace
go test -count=1 -v -run '^TestSessionTimeAtCollection$' ./internal/domain/eligibility
go test -count=1 -v -run '^TestTimelineTrace$' ./cmd/processing-contractcheck
go test -count=1 ./...
go test -race -count=1 ./...
go vet ./...
go build ./...
cd /repo
python3 tools/pr12/workspace.py validate
python3 tools/pr12/test_workspace.py
