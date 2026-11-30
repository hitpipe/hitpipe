#!/usr/bin/env bash
# Replay the SQL-facing part of CR-001 with two clean databases and no external network.
set -euo pipefail
evidence=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
root=$(cd "$evidence/../../../../../.." && pwd)
migration="$root/docs/labs/pr12/upstream/architecture/formal/sql/delivery.sql"

compare_version() (
  version=$1
  image="postgres:$version"
  docker image inspect "$image" --format '{{index .RepoDigests 0}}'
  container=$(docker run --detach --rm --network none --tmpfs /var/lib/postgresql \
    -e POSTGRES_HOST_AUTH_METHOD=trust "$image" postgres -c listen_addresses=)
  trap 'docker stop "$container" >/dev/null' EXIT
  for ((attempt=0; attempt<30; attempt++)); do
    setting=$(docker exec "$container" psql -X -U postgres -Atc 'SHOW server_version' 2>/dev/null || true)
    if [[ $setting == "$version"* ]]; then
      break
    fi
    sleep 1
  done
  [[ $setting == "$version"* ]]
  cat "$evidence/cr001-bootstrap.sql" "$migration" "$evidence/cr001-probe.sql" |
    docker exec -i "$container" psql -X -U postgres -v ON_ERROR_STOP=1
)

compare_version 18.6
compare_version 18.7
