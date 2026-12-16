set -eux
date -u
echo "$SOURCE_SHA"
uname -srm
go version
go env GOOS GOARCH CGO_ENABLED
nproc
cat /sys/fs/cgroup/cpu.max
head -8 /proc/cpuinfo
sha256sum testdata/{valid,refunded}.json
cd cmd/processing-contractcheck
go test -c -o /out/flow.test .
sha256sum /out/flow.test
PZ07=1 /out/flow.test -test.run '^TestOrderFlow$' -test.v -test.cpuprofile=/out/flow.pprof
go tool pprof -top -cum -nodecount=50 /out/flow.test /out/flow.pprof > /out/cum.txt
go tool pprof -top -nodecount=30 /out/flow.test /out/flow.pprof > /out/flat.txt
go tool pprof -list='main.run|processing-contractcheck.run' /out/flow.test /out/flow.pprof > /out/lines.txt
