#!/usr/bin/env bash
set -euo pipefail
set -x

lab_root=$1
version=$2
prefix=$lab_root/$version/usr
bin=$prefix/lib/postgresql/18/bin
export LD_LIBRARY_PATH=$lab_root/libpq/root/usr/lib/x86_64-linux-gnu
work_dir=$(mktemp -d /tmp/hit172-pg.XXXXXXXX)
cluster=$work_dir/data
server_log=$work_dir/server.log

cleanup() {
    "$bin/pg_ctl" -D "$cluster" -w -m fast stop || true
    if [[ -f $server_log ]]; then
        cp "$server_log" "$lab_root/postgres-$version.server.log"
    fi
    rm -rf "$work_dir"
}
trap cleanup EXIT

cat /proc/net/dev
"$bin/postgres" --version
"$bin/initdb" -D "$cluster" -L "$prefix/share/postgresql/18" -U postgres -A trust --no-locale --encoding=UTF8 --no-sync
"$bin/pg_ctl" -D "$cluster" -w -l "$server_log" \
    -o '-h 127.0.0.1 -p 5432 -k /tmp -c shared_buffers=24MB -c max_connections=20 -c dynamic_shared_memory_type=mmap' start
"$bin/createdb" -h 127.0.0.1 -p 5432 -U postgres hit68_test_pr34
psql=("$bin/psql" -h 127.0.0.1 -p 5432 -U postgres -X -v ON_ERROR_STOP=1 -d hit68_test_pr34)
"${psql[@]}" -Atc "SELECT current_setting('server_version'), current_setting('server_version_num'), current_setting('fsync'), current_setting('full_page_writes'), current_setting('synchronous_commit');"
{
    cat <<'SQL'
CREATE ROLE hp_iam_app NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
CREATE ROLE hp_iam_worker NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
CREATE ROLE hp_iam_purge NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
SQL
    cat /fixture.sql
    cat <<'SQL'
CREATE ROLE hp_hit68_lookup LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS IN ROLE hp_iam_app;
ALTER ROLE hp_hit68_lookup SET default_transaction_read_only=on;
SQL
} | "${psql[@]}"
set +x
export HITPIPE_IAM_TEST_ADMIN_DSN='postgres://postgres@127.0.0.1:5432/hit68_test_pr34?sslmode=disable'
export HITPIPE_IAM_TEST_DSN='postgres://hp_hit68_lookup@127.0.0.1:5432/hit68_test_pr34?sslmode=disable'
set -x
"$lab_root/iam-pg-test" -test.v -test.count=1 -test.run='^TestPostgres'
