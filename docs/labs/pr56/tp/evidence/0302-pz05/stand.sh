#!/bin/bash
set -euo pipefail
export LC_ALL=C
cfg=/etc/hitpipe/output.conf
exe=/usr/local/lib/hitpipe/processing-contractcheck
text='VALID FINANCIAL_ELIGIBILITY_ONLY'
json='{"status":"VALID","reason":"FINANCIAL_ELIGIBILITY_ONLY"}'
operator(){ runuser -u hp-run -- hp-check "$@"; }
configure(){ runuser -u hp-config -- bash -c 'printf "%s\n" "$1" > /etc/hitpipe/output.conf' _ "$1"; }
check(){
    local v
    v=$(operator)
    echo "hp-run stdout=$v exit=0"
    [[ $v == "$1" ]]
}
deny(){
    local rc=0
    echo "$1: open for append $2"
    runuser -u "$1" -- bash -c ': >> "$1"' _ "$2" || rc=$?
    echo "exit=$rc"
    [[ $rc == 1 ]]
}
peer(){
    stat -c '%n %U:%G %a' /usr/local/bin /usr/local/share
    echo "PATH=$PATH"
    command -v busybox
    sha256sum /usr/local/bin/busybox /usr/local/share/busybox/applets.txt
    busybox > /tmp/peer.usage; head -1 /tmp/peer.usage
    busybox printf 'peer OK\n'
}
install_version(){
    local name=processing-$1-linux-arm64
    cd /delivery
    sha256sum -c "$name.tar.gz.sha256"
    tar -xzf "$name.tar.gz"
    bash "$name/install.sh"
    operator --version | grep -F "version=$1 "
}
case "$1" in
clean)
    date -u
    hostname
    cat /etc/debian_version; uname -smr
    dpkg-query -W bash coreutils tar gzip util-linux passwd diffutils
    for cmd in go gcc git hp-check processing-contractcheck; do
        if command -v "$cmd"; then exit 1; fi
        echo "$cmd absent"
    done
    for path in /etc/hitpipe /usr/local/lib/hitpipe /usr/local/share/hitpipe /src /repo; do
        test ! -e "$path"; echo "$path absent"
    done
    groupadd hp-read
    useradd -M -g hp-read -s /usr/sbin/nologin hp-run
    useradd -M -g hp-read -s /usr/sbin/nologin hp-config
    install -m755 /peer /usr/local/bin/busybox
    install -d /usr/local/share/busybox
    busybox --list >/usr/local/share/busybox/applets.txt
    peer | tee /tmp/peer.before
    ls -A /usr/local/bin >/tmp/bin.before
    ls -A /usr/local/share >/tmp/share.before
    ;;
install)
    hostname; echo 'install from /delivery without sources'
    install_version 1.0.0
    check "$text"
    ;;
rights)
    id hp-run
    id hp-config
    stat -c '%n %U:%G %a' "$cfg" "$exe" /etc/hitpipe
    check "$text"
    deny hp-run "$cfg"
    configure text
    echo 'hp-config wrote text to output.conf exit=0'
    deny hp-config "$exe"
    ;;
peer)
    hostname
    peer | tee /tmp/peer.after
    cmp /tmp/peer.before /tmp/peer.after
    echo 'BusyBox, directory modes and PATH match'
    for d in bin share; do
        ls -A "/usr/local/$d" >"/tmp/$d.after"
        diff -u "/tmp/$d.before" "/tmp/$d.after" || test $? = 1
        new=hp-check
        if [[ $d == share ]]; then new=hitpipe; fi
        echo "$new" >>"/tmp/$d.expected.add"
        sort "/tmp/$d.before" "/tmp/$d.expected.add" | cmp - "/tmp/$d.after"
    done
    check "$text"
    ;;
fault)
    operator --version
    echo 'baseline: text'
    check "$text"
    configure xml
    echo "hp-config wrote xml, hp-run runs hp-check"
    rc=0; operator >/tmp/fault.out 2>/tmp/fault.err || rc=$?
    cat /tmp/fault.err
    echo "exit=$rc stdout_bytes=$(wc -c </tmp/fault.out)"
    [[ $rc == 2 && ! -s /tmp/fault.out ]]
    [[ $(cat /tmp/fault.err) == 'CONFIG_INVALID file=/etc/hitpipe/output.conf expected=text|json' ]]
    configure text
    check "$text"
    ;;
config)
    operator --version
    check "$text"
    sha256sum "$exe" >/tmp/exe.sha
    echo 'hp-config: text -> json'
    configure json
    check "$json"
    sha256sum -c /tmp/exe.sha
    cp -p "$cfg" /root/pre-update
    stat -c '%U:%G %a' "$cfg" >/tmp/mode
    sha256sum "$cfg"
    ;;
upgrade)
    operator --version
    sha256sum "$cfg"
    install_version 1.0.1
    operator --help
    cmp /root/pre-update "$cfg"
    stat -c '%U:%G %a' "$cfg" | cmp /tmp/mode -
    stat -c '%n %U:%G %a' "$cfg"
    sha256sum "$cfg"
    check "$json"
    ;;
restore)
    operator --version
    install -d -m700 /root/backup
    cp -p "$cfg" /root/backup/output.conf
    echo 'Backup and initial state'
    sha256sum "$cfg" /root/backup/output.conf
    check "$json"
    configure text
    echo 'Changed'
    sha256sum "$cfg"
    if cmp -s /root/backup/output.conf "$cfg"; then exit 1; fi
    check "$text"
    cp -p /root/backup/output.conf "$cfg"
    echo 'Restored'
    sha256sum "$cfg"
    cmp /root/backup/output.conf "$cfg"
    stat -c '%U:%G %a' "$cfg" | cmp /tmp/mode -
    echo 'cmp exit=0; owner and mode match'
    check "$json"
    ;;
*) exit 2 ;;
esac
