#!/bin/bash
# In an empty Debian container. Volumes /pkg, /lab, /out.
set -euxo pipefail
date -u
uname -srm
cat /etc/debian_version
dpkg-query -W bash coreutils passwd util-linux tar gzip diffutils
groupadd hp-read
useradd -M -g hp-read -s /usr/sbin/nologin hp-run
useradd -M -g hp-read -s /usr/sbin/nologin hp-config
name=processing-1.0.1-linux-arm64
cd /pkg
sha256sum -c "$name.tar.gz.sha256"
test "$(sha256sum "$name.tar.gz"|cut -d' ' -f1)" = "$HASH"
tar xzf "$name.tar.gz" -C /tmp
cd /tmp
bash "$name/install.sh"
bin=/usr/local/lib/hitpipe/processing-contractcheck
cmp "$bin" "$name/processing-contractcheck"
cmp /usr/local/bin/hp-check "$name/hp-check"
sha256sum "$bin" /usr/local/bin/hp-check
runuser -u hp-run -- hp-check --version | grep -F "version=1.0.1 commit=$SOURCE dirty=false buildmode=release"
runuser -u hp-run -- hp-check --help
runuser -u hp-run -- hp-check | grep -Fx 'VALID FINANCIAL_ELIGIBILITY_ONLY'
cfg=/etc/hitpipe/output.conf
stat -c '%U:%G %a' "$cfg"
runuser -u hp-run -- test ! -w "$cfg"
runuser -u hp-config -- bash -c 'echo json > /etc/hitpipe/output.conf'
runuser -u hp-run -- hp-check | grep -Fx '{"status":"VALID","reason":"FINANCIAL_ELIGIBILITY_ONLY"}'
runuser -u hp-config -- bash -c 'echo text > /etc/hitpipe/output.conf'
cmp "$cfg" "$name/output.conf.default"
if [[ $1 == observe ]]; then
 python3 -V
 strace -V
 go version
 mkdir /tmp/work /tmp/work/testdata /tmp/proof
 cd /tmp/work
 ln -s /usr/local/share/hitpipe/valid.json testdata/valid.json
 ln -s "$bin" /tmp/check
 readlink -f /tmp/check
 chown hp-run /tmp/proof
 # Only redirect the output directory. Original test and checks remain intact.
 sed 's@/out@/tmp/proof@g' /lab/0302-pz07/check.py > verify.py
 runuser -u hp-run -- python3 verify.py after "$TAG" > /out/summary.log
 cat /out/summary.log
 cp /tmp/proof/* /out/
 mkdir /tmp/previous
 tar xzf "/base/$name.tar.gz" -C /tmp/previous
 ln -s "/tmp/previous/$name/processing-contractcheck" A
 ln -s "$bin" B
 ln -s testdata/valid.json valid.json
 ./A --version
 ./B --version
 sha256sum A B valid.json
 go build -trimpath -o measure /lab/0302-pz06/measure.go
 runuser -u hp-run -- ./measure > /out/rows.ndjson
 cd /out
 sed 's/A=4060506/A=eb10b6d/g;s/B=31522ae/B='"$TAG"'/g' /lab/0302-pz06/summary.py >/tmp/perf.py
 python3 /tmp/perf.py > performance.log
 tail -21 performance.log
fi
echo exit=0
