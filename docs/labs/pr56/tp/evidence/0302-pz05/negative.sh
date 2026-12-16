set -eu
docker run --rm --network none -v "$PWD/packages:/delivery:ro" debian:bookworm-slim@sha256:e67eeead736ff7bbe258ef088bff683635c561b1fcfefad0806c1df4ab49ce0e bash -ec 'cd /tmp; cp /delivery/* .; for file in *.tar.gz; do sha256sum -c "$file.sha256"; truncate -s -1 "$file"; rc=0; sha256sum -c "$file.sha256" || rc=$?; echo "truncated archive exit=$rc"; test "$rc" = 1; done'
