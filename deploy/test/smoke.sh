#!/usr/bin/env bash
# Start the Docker Compose stack from scratch with the image folianto:dev and check that it
# works: first over HTTP, then over HTTPS with the self-signed certificate.
#
# Usage: deploy/test/smoke.sh          (build the image first: make image)
#
# Uses a temporary folder for configuration, data and backups and its own project name, so a
# running stack is not touched.
set -euo pipefail

DEPLOY=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
PORT=${SMOKE_PORT:-18000}
WORK=$(mktemp -d)
COMPOSE=(docker compose -f "$DEPLOY/compose.yaml" --env-file "$WORK/env" -p folianto-smoke)

cleanup() {
    "${COMPOSE[@]}" down --volumes >/dev/null 2>&1 || true
    # The files belong to the users in the containers, so a container removes them.
    docker run --rm -v "$WORK:/work" --entrypoint rm folianto:dev -rf /work/data /work/backups || true
    rm -rf "$WORK"
}
trap cleanup EXIT

fail() {
    echo "FAIL: $*" >&2
    "${COMPOSE[@]}" ps --all >&2
    "${COMPOSE[@]}" logs --tail 50 >&2
    exit 1
}
ok() { echo "ok: $*"; }

start() {
    "${COMPOSE[@]}" up --no-build --detach --wait --wait-timeout 180 "$@" || fail "the stack is not healthy"
}

# Every service has to keep running, not only to start.
all_running() {
    [ "$("${COMPOSE[@]}" ps --status running --services | sort | xargs)" = "app postgres worker" ]
}

mkdir "$WORK/data" "$WORK/backups"
cp -R "$DEPLOY/config" "$WORK/config"
# A password with characters that have a meaning in URLs, shells and env files.
cat >"$WORK/env" <<EOF
POSTGRES_USER=folianto
POSTGRES_PASSWORD='p@ss:w/rd%41 #?\$x'
POSTGRES_DB=folianto
FOLIANTO_PUBLISH_PORT=$PORT
CONFIG_DIR=$WORK/config
DATA_DIR=$WORK/data
BACKUP_DIR=$WORK/backups
EOF

start
ok "the stack is healthy"
curl -fsS "http://127.0.0.1:$PORT/api/v1/health" | grep -q '"ok"' || fail "health over HTTP"
curl -fsS "http://127.0.0.1:$PORT/" | grep -q '<title>Folianto</title>' || fail "web interface"
ok "the server answers over HTTP"
"${COMPOSE[@]}" exec -T worker folianto backup || fail "backup"
[ -n "$("${COMPOSE[@]}" exec -T worker sh -c 'ls /var/backups/folianto/*.dump')" ] || fail "no backup file"
ok "a backup was made"
all_running || fail "a service has stopped"
ok "the worker is running"

echo 'FOLIANTO_TLS_SELF_SIGNED=true' >>"$WORK/config/folianto/folianto.env"
start --force-recreate app worker
curl -fsSk "https://127.0.0.1:$PORT/api/v1/health" | grep -q '"ok"' || fail "health over HTTPS"
all_running || fail "a service has stopped"
ok "the stack is healthy with HTTPS"
echo "PASSED"
