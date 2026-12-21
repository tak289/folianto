#!/bin/sh
# Runs before removal (deb: "remove"/"upgrade", rpm: remaining instances, pacman: pre_remove).
set -e

# Remove byte code compiled by postinstall.sh, as it does not belong to the package.
RUNTIME=/usr/lib/folianto/python
if [ -e "$RUNTIME/.bytecode-compiled" ]; then
    find "$RUNTIME" -name __pycache__ -type d -prune -exec rm -rf {} +
    rm -f "$RUNTIME/.bytecode-compiled"
fi

case "$1" in
    upgrade | 1) exit 0 ;; # upgrade: the new version restarts the services
esac

if [ -d /run/systemd/system ]; then
    systemctl --no-reload disable --now folianto.service folianto-worker.service >/dev/null 2>&1 || true
fi
