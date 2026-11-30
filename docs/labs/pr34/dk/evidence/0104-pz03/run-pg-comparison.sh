#!/usr/bin/env bash
set -euo pipefail

scratch=$(realpath "${1:?directory of the extracted PostgreSQL packages}")
sql=$(realpath "${2:?path to the pinned IAM synthetic SQL fixture}")
logdir=$(realpath "${3:?directory for authentic run logs}")
sha256sum "$sql"
cd "$scratch"
sha256sum postgresql*.deb libpq/*.deb
for version in 18.6 18.7; do
    (
        set -x
        bwrap --unshare-net --unshare-pid --die-with-parent --clearenv \
            --setenv PATH /usr/bin:/bin --setenv LANG C.UTF-8 \
            --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib64 /lib64 \
            --ro-bind /etc/passwd /etc/passwd --ro-bind /etc/group /etc/group \
            --ro-bind /etc/ld.so.cache /etc/ld.so.cache \
            --dev /dev --proc /proc --tmpfs /tmp --bind "$scratch" "$scratch" \
            --ro-bind "$sql" /fixture.sql --chdir /tmp \
            /usr/bin/bash "$scratch/run-pg-version.sh" "$scratch" "$version"
    ) 2>&1 | tee "$logdir/postgres-$version.log"
done
