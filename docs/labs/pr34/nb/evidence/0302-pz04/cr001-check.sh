#!/bin/sh
set -eu
root=$(git rev-parse --show-toplevel)
cd "$root"
printf '%s\n' 'CR-001: PostgreSQL 18.7, durability settings, Intake schema and ordinary rollback/visibility'
sh docs/labs/pr34/nb/evidence/0104-pz03/postgres-check.sh
