#!/bin/sh
set -eu
name=hit166-cr001-postgres-187
image=postgres@sha256:64c8b0d31e4ab6ea665e8426ea406a94bf52de3c05b3a4a8bf713704eefa9328
docker run --rm -d --name "$name" --network none -e POSTGRES_HOST_AUTH_METHOD=trust "$image" -c listen_addresses=''
trap 'docker stop "$name" >/dev/null' EXIT
for attempt in $(seq 1 40); do
    if docker exec "$name" pg_isready -h /var/run/postgresql -U postgres >/dev/null 2>&1; then
        if docker exec "$name" psql -X -h /var/run/postgresql -U postgres -Atqc 'select 1' >/dev/null 2>&1; then break; fi
    fi
    sleep 1
done
docker exec "$name" psql -X -h /var/run/postgresql -U postgres -v ON_ERROR_STOP=1 -Atc "
select version();
select current_setting('server_version_num');
select current_setting('fsync'), current_setting('full_page_writes'), current_setting('synchronous_commit');
begin;
create temporary table hit166_cr001_probe(k int);
insert into hit166_cr001_probe values (1);
select count(*) from hit166_cr001_probe;
rollback;
select to_regclass('pg_temp.hit166_cr001_probe') is null;"
