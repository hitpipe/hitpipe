#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
[[ $EUID == 0 && $(uname -m) == aarch64 ]] || { echo "Requires root and Linux arm64" >&2; exit 1; }
sha256sum -c SHA256SUMS
id hp-config >/dev/null
id hp-run >/dev/null
[[ " $(id -Gn hp-run) " == *" hp-read "* ]]
cfg=/etc/hitpipe/output.conf
[[ ! -L $cfg && ( ! -e $cfg || -f $cfg ) ]]
install -d -o root -g root -m 755 /usr/local/lib/hitpipe /usr/local/share/hitpipe
install -d -o root -g hp-read -m 750 /etc/hitpipe
if [[ ! -e $cfg ]]; then
    install -o hp-config -g hp-read -m 640 output.conf.default "$cfg"
else
    echo "Preserving $cfg"
fi
install -m 755 processing-contractcheck /usr/local/lib/hitpipe/
install -m 644 valid.json output.conf.default VERSION platform.lock INSTALL.md /usr/local/share/hitpipe/
install -m 755 hp-check /usr/local/bin/
hp-check --version
runuser -u hp-run -- hp-check
