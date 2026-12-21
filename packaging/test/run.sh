#!/usr/bin/env bash
# Test the packages in dist/ on each supported distribution, in containers.
#
# Usage: packaging/test/run.sh [DISTRO...]       DISTRO: debian, opensuse, arch (default: all)
#
# Starts a PostgreSQL container, then for each distribution a fresh container that installs
# the package, runs the application against the database, lints the package with the
# distribution's own tool, and removes it again. Set CONTAINER_ENGINE to use something other
# than podman (e.g. docker).
set -euo pipefail

REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
read -r -a ENGINE <<<"${CONTAINER_ENGINE:-podman}"
NAME=folianto-pkgtest
DB_PASSWORD=pkgtest

declare -A IMAGES=(
    [debian]=docker.io/library/debian:13-slim
    [opensuse]=registry.opensuse.org/opensuse/leap:16.0
    [arch]=docker.io/library/archlinux:latest
)
if [ $# -gt 0 ]; then DISTROS=("$@"); else DISTROS=(debian opensuse arch); fi

cleanup() {
    "${ENGINE[@]}" rm -f "$NAME-db" >/dev/null 2>&1 || true
    "${ENGINE[@]}" network rm "$NAME" >/dev/null 2>&1 || true
}
trap cleanup EXIT

ls "$REPO"/dist/folianto* >/dev/null || { echo "No packages in dist/; run packaging/build.sh first." >&2; exit 1; }

cleanup
"${ENGINE[@]}" network create "$NAME" >/dev/null
"${ENGINE[@]}" run -d --name "$NAME-db" --network "$NAME" -e POSTGRES_PASSWORD="$DB_PASSWORD" \
    docker.io/library/postgres:18-alpine >/dev/null
# Check over TCP: during initialisation the image runs a temporary server on the socket only.
until "${ENGINE[@]}" exec "$NAME-db" pg_isready -h 127.0.0.1 -U postgres -q; do sleep 1; done

declare -A RESULTS=()
for distro in "${DISTROS[@]}"; do
    image=${IMAGES[$distro]:?unknown distribution: $distro}
    echo "=== $distro ($image)"
    "${ENGINE[@]}" exec "$NAME-db" createdb -U postgres "folianto_$distro"
    if "${ENGINE[@]}" run --rm --network "$NAME" \
        -v "$REPO/dist:/dist:ro,z" -v "$REPO/packaging:/packaging:ro,z" \
        -e DATABASE_URL="postgresql+psycopg://postgres:$DB_PASSWORD@$NAME-db:5432/folianto_$distro" \
        "$image" sh /packaging/test/in-container.sh "$distro"; then
        RESULTS[$distro]=passed
    else
        RESULTS[$distro]=FAILED
    fi
done

echo "=== Summary"
status=0
for distro in "${DISTROS[@]}"; do
    printf '%-10s %s\n' "$distro" "${RESULTS[$distro]}"
    [ "${RESULTS[$distro]}" = passed ] || status=1
done
exit $status
