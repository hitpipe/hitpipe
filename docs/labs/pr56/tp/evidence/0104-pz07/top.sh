set -eu
cd /out
cat profile.sha
go tool pprof -top -cum -nodecount=14 flow.test flow.pprof | sed 's@github.com/hitpipe/hitpipe/services/processing/@@g'
