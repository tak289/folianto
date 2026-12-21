#!/bin/sh
# Runs after removal. User data stays in PostgreSQL; the system user is kept, as is common
# practice, so that files owned by it never end up with a reused user id.
set -e

if [ -d /run/systemd/system ]; then
    systemctl daemon-reload || true
fi

if [ "$1" = "purge" ]; then
    rm -rf /var/lib/folianto
fi
