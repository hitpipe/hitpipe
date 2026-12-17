#!/bin/sh
set -eu
ref=838e8b17e6bf8e6a392b154370948f7685a25d9e
image=docker.io/library/postgres:18.7-alpine@sha256:75dcac3dfb1cd01ca3536910bbc84128759362f8b118bf8c55b38a94f68f3b73
base=services/intake
container=$(docker run -d --rm --network none -e POSTGRES_HOST_AUTH_METHOD=trust "$image" -c listen_addresses=)
trap 'docker stop "$container" >/dev/null' EXIT
tries=0
# A transient server started by the image entrypoint can answer pg_isready.
# Wait for the eventual server that will remain after initialization.
until docker exec "$container" sh -c '[ "$(cat /proc/1/comm)" = postgres ] && pg_isready -q -U postgres'; do
    tries=$((tries + 1))
    if [ "$tries" -ge 45 ]; then docker logs "$container"; exit 1; fi
    sleep 1
done
psql_exec() { docker exec -i "$container" psql -X -q -v ON_ERROR_STOP=1 "$@"; }
printf 'image=%s\nmigration_source=%s\n' "$image" "$ref"
config=$(psql_exec -U postgres -d postgres -At -c 'SHOW server_version; SHOW fsync; SHOW full_page_writes; SHOW synchronous_commit;')
printf 'server_version\nfsync\nfull_page_writes\nsynchronous_commit\n%s\n' "$config"
test "$config" = "$(printf '18.7\non\non\non')"
# Avoid a pipeline hiding a Git extraction error.
bootstrap=$(git show "$ref:$base/tests/postgres/bootstrap.sql")
migration=$(git show "$ref:$base/migrations/0001_intake.sql")
printf '%s\n' "$bootstrap" | psql_exec -U postgres -d postgres
printf '%s\n' "$migration" | psql_exec -U hp_intake_migrator -d intake_test
version=$(psql_exec -U hp_intake_app -d intake_test -Atc 'SELECT version FROM hp_intake.schema_version')
printf 'schema_version=%s\n' "$version"
test "$version" = 1

psql_exec -U hp_intake_app -d intake_test <<'SQL'
BEGIN;
SET LOCAL hp.workspace_id = '11111111-1111-4111-8111-111111111111';
INSERT INTO hp_intake.ingress_quota(workspace_id,signal_count,serialized_bytes)
VALUES ('11111111-1111-4111-8111-111111111111',1,22);
COMMIT;
BEGIN;
SET LOCAL hp.workspace_id = '22222222-2222-4222-8222-222222222222';
INSERT INTO hp_intake.ingress_quota(workspace_id,signal_count,serialized_bytes)
VALUES ('22222222-2222-4222-8222-222222222222',2,44);
COMMIT;
BEGIN;
SET LOCAL hp.workspace_id = '11111111-1111-4111-8111-111111111111';
UPDATE hp_intake.ingress_quota SET signal_count=9;
ROLLBACK;
SQL
visible() {
    psql_exec -U hp_intake_app -d intake_test -At <<SQL
BEGIN;
SET LOCAL hp.workspace_id = '$1';
SELECT workspace_id,signal_count,serialized_bytes FROM hp_intake.ingress_quota ORDER BY workspace_id;
COMMIT;
SQL
}
a=$(visible 11111111-1111-4111-8111-111111111111)
b=$(visible 22222222-2222-4222-8222-222222222222)
printf 'tenant_a_after_rollback=%s\ntenant_b=%s\n' "$a" "$b"
test "$a" = '11111111-1111-4111-8111-111111111111|1|22'
test "$b" = '22222222-2222-4222-8222-222222222222|2|44'
unset_scope=$(psql_exec -U hp_intake_app -d intake_test -Atc 'SELECT count(*) FROM hp_intake.ingress_quota')
printf 'visible_without_scope=%s\n' "$unset_scope"
test "$unset_scope" = 0
printf '%s\n' 'exit=0'
